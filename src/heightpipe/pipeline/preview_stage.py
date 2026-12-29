"""Tile-map preview model: ready/empty/overflow/failed/missing cells over a tile plan."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import HALF_CIRCUMFERENCE
from heightpipe.core.events import CancelToken
from heightpipe.core.models import OutputFormat
from heightpipe.core.paths import tile_path
from heightpipe.geo.zoom import resolution_at_zoom, tile_span
from heightpipe.pipeline.verify_layout import scan_layout
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.ranges import CompactRows
from heightpipe.tiling.state import TileState, load_dataset_state

STATUS_READY = "ready"
STATUS_EMPTY = "empty"
STATUS_OVERFLOW = "overflow"
STATUS_FAILED = "failed"
STATUS_MISSING = "missing"

STATUS_LABELS = {
    STATUS_READY: "ready",
    STATUS_EMPTY: "empty (skipped)",
    STATUS_OVERFLOW: "overflow (rejected)",
    STATUS_FAILED: "failed",
    STATUS_MISSING: "missing",
    "ok": "OK",
    "corrupt": "corrupt",
    "unexpected": "unexpected",
    "skipped_empty": "skipped empty",
}


@dataclass(frozen=True)
class TileMapEntry:
    """Preview map status for one planned tile."""

    x: int
    y: int
    status: str
    path: Path | None = None
    reason: str = ""
    min_elevation: float | None = None
    max_elevation: float | None = None
    size_bytes: int = 0

    @property
    def label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def elevation_range(self) -> tuple[float, float] | None:
        if self.min_elevation is None or self.max_elevation is None:
            return None
        return self.min_elevation, self.max_elevation

    def to_dict(self) -> dict[str, Any]:
        return {
            "x": self.x,
            "y": self.y,
            "status": self.status,
            "path": str(self.path) if self.path is not None else None,
            "reason": self.reason,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
            "size_bytes": self.size_bytes,
        }


@dataclass(frozen=True)
class DatasetPreviewModel:
    """Everything the preview page/map needs for one dataset zoom/format.

    Explicit `entries` models (verify/report maps) keep an O(1) index; disk-built models are
    compact (per-row x-ranges + capped failure details) with O(1) status lookup, no per-tile
    records for OK/ready or missing tiles.
    """

    dataset_dir: Path
    plan: TilePlan
    format_name: str
    entries: tuple[TileMapEntry, ...] = ()
    counts: dict[str, int] = field(default_factory=dict)
    bounds_fraction: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    ground_resolution_m: float = 0.0
    unexpected_count: int = 0
    compact: bool = False
    ready: CompactRows | None = field(default=None, repr=False, compare=False)
    empty: CompactRows | None = field(default=None, repr=False, compare=False)
    failures: dict[tuple[int, int], dict[str, Any]] = field(
        default_factory=dict, repr=False, compare=False
    )
    _by_tile: dict[tuple[int, int], TileMapEntry] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )

    def __post_init__(self) -> None:
        if self.entries:
            object.__setattr__(self, "_by_tile", {(item.x, item.y): item for item in self.entries})

    @property
    def zoom(self) -> int:
        return self.plan.zoom

    @property
    def bounds_text(self) -> str:
        return self.plan.bounds.format_bounds_txt()

    @property
    def total_tiles(self) -> int:
        if self.compact:
            return self.plan.tile_count
        return len(self.entries)

    def contains(self, x: int, y: int) -> bool:
        """Cheap membership test for a planned map cell (no enumerating entries)."""
        tr = self.plan.tile_range
        if not (tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y):
            return False
        if self.compact:
            return True
        return (x, y) in self._by_tile

    def status_at(self, x: int, y: int) -> str | None:
        """O(1) status lookup for painting/hover (never stats a tile on disk)."""
        if not self.compact:
            entry = self._by_tile.get((x, y))
            return entry.status if entry is not None else None
        return self._compact_status(x, y)

    def _compact_status(self, x: int, y: int) -> str | None:
        tr = self.plan.tile_range
        if not (tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y):
            return None
        if self.ready is not None and self.ready.contains(y, x):
            return STATUS_READY
        failure = self.failures.get((x, y))
        if failure is not None:
            kind = str(failure.get("kind", "error"))
            return STATUS_OVERFLOW if kind == "overflow" else STATUS_FAILED
        if self.empty is not None and self.empty.contains(y, x):
            return STATUS_EMPTY
        return STATUS_MISSING

    def _failure_entry(self, x: int, y: int, failure: dict[str, Any]) -> TileMapEntry:
        kind = str(failure.get("kind", "error"))
        status = STATUS_OVERFLOW if kind == "overflow" else STATUS_FAILED
        low = failure.get("min_elevation")
        high = failure.get("max_elevation")
        return TileMapEntry(
            x=x,
            y=y,
            status=status,
            path=tile_path(
                self.dataset_dir, self.plan.zoom, x, y, format_extension(self.format_name)
            ),
            reason=str(failure.get("reason", "")),
            min_elevation=float(low) if low is not None else None,
            max_elevation=float(high) if high is not None else None,
        )

    def entry(self, x: int, y: int) -> TileMapEntry | None:
        """Look up one planned tile's preview status in O(1) (lazy stat only for ready)."""
        if not self.compact:
            return self._by_tile.get((x, y))
        status = self._compact_status(x, y)
        if status is None:
            return None
        ext = format_extension(self.format_name)
        path = tile_path(self.dataset_dir, self.plan.zoom, x, y, ext)
        if status == STATUS_READY:
            size = 0
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            return TileMapEntry(x=x, y=y, status=status, path=path, size_bytes=size)
        if status in (STATUS_FAILED, STATUS_OVERFLOW):
            failure = self.failures.get((x, y), {})
            return self._failure_entry(x, y, failure)
        if status == STATUS_EMPTY:
            return TileMapEntry(x=x, y=y, status=status, reason="all pixels are NoData")
        return TileMapEntry(x=x, y=y, status=status, path=path, reason="tile not on disk")

    def first_entry(self, status: str) -> TileMapEntry | None:
        """First row-major tile with the given status without enumerating the whole model."""
        if not self.compact:
            for entry in self.entries:
                if entry.status == status:
                    return entry
            return None
        if status == STATUS_READY and self.ready is not None:
            for y, start, _end in self.ready.iter_ranges():
                return self.entry(start, y)
            return None
        if status in (STATUS_OVERFLOW, STATUS_FAILED):
            wanted = status
            for (x, y), failure in self.failures.items():
                kind = str(failure.get("kind", "error"))
                if (STATUS_OVERFLOW if kind == "overflow" else STATUS_FAILED) == wanted:
                    entry = self.entry(x, y)
                    if entry is not None and entry.status == wanted:
                        return entry
            return None
        if status == STATUS_EMPTY and self.empty is not None:
            tr = self.plan.tile_range
            for y, start, end in self.empty.iter_ranges(tr.min_x, tr.max_x, tr.min_y, tr.max_y):
                for x in range(start, end + 1):
                    if self._compact_status(x, y) == STATUS_EMPTY:
                        return self.entry(x, y)
            return None
        if status == STATUS_MISSING:
            tr = self.plan.tile_range
            for y in range(tr.min_y, tr.max_y + 1):
                for x in range(tr.min_x, tr.max_x + 1):
                    if self._compact_status(x, y) == STATUS_MISSING:
                        return self.entry(x, y)
        return None

    def iter_entries_by_status(self, *statuses: str) -> Iterator[TileMapEntry]:
        """Iterate matching entries lazily (row-major for compact models)."""
        wanted = set(statuses)
        if not self.compact:
            return (item for item in self.entries if item.status in wanted)
        tr = self.plan.tile_range

        def generate() -> Iterator[TileMapEntry]:
            for y in range(tr.min_y, tr.max_y + 1):
                for x in range(tr.min_x, tr.max_x + 1):
                    status = self._compact_status(x, y)
                    if status in wanted:
                        entry = self.entry(x, y)
                        if entry is not None:
                            yield entry

        return generate()

    def entries_by_status(self, *statuses: str) -> list[TileMapEntry]:
        """Return matching entries as a list (use iter_entries_by_status for huge models)."""
        return list(self.iter_entries_by_status(*statuses))

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_dir": str(self.dataset_dir),
            "plan": self.plan.to_dict(),
            "format": self.format_name,
            "counts": dict(self.counts),
            "bounds_fraction": list(self.bounds_fraction),
            "ground_resolution_m": self.ground_resolution_m,
            "unexpected_count": self.unexpected_count,
            "entry_count": self.total_tiles,
            "entries": [] if self.compact else [entry.to_dict() for entry in self.entries],
        }


def format_extension(format_name: str) -> str:
    """Return '.png' or '.qet1' for a validated format output name."""
    return OutputFormat(str(format_name).lower().lstrip(".")).extension


def _state_for(
    state: TileState | None, dataset_dir: Path, zoom: int, format_name: str
) -> TileState | None:
    if state is None:
        state = load_dataset_state(dataset_dir)
    if state is None:
        return None
    if state.zoom != zoom or state.format != format_name:
        return None
    return state


def bounds_fraction_for_plan(plan: TilePlan) -> tuple[float, float, float, float]:
    """Fraction of the plan's tile-grid rect covered by the dataset bounds (overlay)."""
    span = tile_span(plan.zoom)
    tr = plan.tile_range
    grid_x0 = -HALF_CIRCUMFERENCE + tr.min_x * span
    grid_x1 = -HALF_CIRCUMFERENCE + (tr.max_x + 1) * span
    grid_ymax = HALF_CIRCUMFERENCE - tr.min_y * span
    grid_ymin = HALF_CIRCUMFERENCE - (tr.max_y + 1) * span
    min_x, min_y, max_x, max_y = plan.mercator_bounds
    fx0 = (min_x - grid_x0) / (grid_x1 - grid_x0)
    fx1 = (max_x - grid_x0) / (grid_x1 - grid_x0)
    fy0 = (grid_ymax - max_y) / (grid_ymax - grid_ymin)
    fy1 = (grid_ymax - min_y) / (grid_ymax - grid_ymin)
    values = (fx0, fy0, fx1, fy1)
    return tuple(max(0.0, min(1.0, float(value))) for value in values)


def _failure_map(state: TileState | None) -> dict[tuple[int, int], dict[str, Any]]:
    if state is None:
        return {}
    return {
        (int(item.get("x", -1)), int(item.get("y", -1))): item
        for item in state.failures
        if isinstance(item, dict)
    }


def _subtract_blocks(
    intervals: list[tuple[int, int]], blocks: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Return intervals minus blocked inclusive ranges."""
    result = intervals
    for block_start, block_end in blocks:
        next_result: list[tuple[int, int]] = []
        for start, end in result:
            if block_end < start or block_start > end:
                next_result.append((start, end))
                continue
            if start < block_start:
                next_result.append((start, block_start - 1))
            if block_end < end:
                next_result.append((block_end + 1, end))
        result = next_result
        if not result:
            break
    return result


def _effective_empty_count(
    empty: CompactRows,
    ready: CompactRows,
    failures: dict[tuple[int, int], dict[str, Any]],
    plan: TilePlan,
) -> int:
    """Count empty tiles not overridden by a ready tile or a recorded failure (precedence)."""
    tr = plan.tile_range
    failure_by_row: dict[int, list[int]] = {}
    for x, y in failures:
        if tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y and not ready.contains(y, x):
            failure_by_row.setdefault(y, []).append(x)
    total = 0
    for y, start, end in empty.iter_ranges(tr.min_x, tr.max_x, tr.min_y, tr.max_y):
        blocks: list[tuple[int, int]] = []
        for r_start, r_end in ready.rows.get(y, []):
            lo, hi = max(r_start, start), min(r_end, end)
            if lo <= hi:
                blocks.append((lo, hi))
        for x in failure_by_row.get(y, []):
            if start <= x <= end:
                blocks.append((x, x))
        remaining = _subtract_blocks([(start, end)], blocks)
        total += sum(hi - lo + 1 for lo, hi in remaining)
    return total


def build_preview_model(
    dataset_dir: Path | str,
    plan: TilePlan,
    format_name: str,
    *,
    state: TileState | None = None,
    cancel_token: CancelToken | None = None,
) -> DatasetPreviewModel:
    """Scan the output folder once + compact state to build a flat-memory preview model."""
    ds = Path(dataset_dir)
    fmt_name = str(format_name).lower().lstrip(".")
    ext = format_extension(fmt_name)
    effective_state = _state_for(state, ds, plan.zoom, fmt_name)
    cancel_check = cancel_token.raise_if_cancelled if cancel_token is not None else None
    scan = scan_layout(
        ds,
        plan.zoom,
        ext,
        plan,
        unexpected_limit=0,
        cancel_check=cancel_check,
    )
    ready = scan.present
    empty = (
        CompactRows(effective_state.empty_rows) if effective_state is not None else CompactRows()
    )
    failures = _failure_map(effective_state)
    tr = plan.tile_range
    overflow = failed = 0
    kept_failures: dict[tuple[int, int], dict[str, Any]] = {}
    for (x, y), failure in failures.items():
        if not (tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y):
            continue
        if ready.contains(y, x):
            continue
        kind = str(failure.get("kind", "error"))
        if kind == "overflow":
            overflow += 1
        else:
            failed += 1
        kept_failures[(x, y)] = failure
    ready_count = ready.count()
    empty_count = _effective_empty_count(empty, ready, kept_failures, plan)
    missing_count = max(0, plan.tile_count - ready_count - overflow - failed - empty_count)
    counts = {
        STATUS_READY: ready_count,
        STATUS_EMPTY: empty_count,
        STATUS_OVERFLOW: overflow,
        STATUS_FAILED: failed,
        STATUS_MISSING: missing_count,
    }
    center_lat = (plan.bounds.min_z + plan.bounds.max_z) / 2.0
    resolution = resolution_at_zoom(plan.zoom, center_lat)
    return DatasetPreviewModel(
        dataset_dir=ds,
        plan=plan,
        format_name=fmt_name,
        counts=counts,
        bounds_fraction=bounds_fraction_for_plan(plan),
        ground_resolution_m=float(resolution) if resolution > 0 else 0.0,
        unexpected_count=scan.unexpected_count,
        compact=True,
        ready=ready,
        empty=empty,
        failures=kept_failures,
    )


@dataclass(frozen=True)
class PlannedGridModel:
    """Uniform planned tile-grid map model (no per-tile entries; safe for huge plans)."""

    plan: TilePlan
    format_name: str
    bounds_fraction: tuple[float, float, float, float]
    ground_resolution_m: float
    counts: dict[str, int]
    entries: tuple[TileMapEntry, ...] = ()

    @property
    def zoom(self) -> int:
        return self.plan.zoom

    @property
    def bounds_text(self) -> str:
        return self.plan.bounds.format_bounds_txt()

    @property
    def total_tiles(self) -> int:
        return self.plan.tile_count

    def entry(self, x: int, y: int) -> TileMapEntry | None:
        if self.status_at(x, y) is None:
            return None
        return TileMapEntry(x=x, y=y, status=STATUS_MISSING, reason="planned tile (not run yet)")

    def status_at(self, x: int, y: int) -> str | None:
        tr = self.plan.tile_range
        if tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y:
            return STATUS_MISSING
        return None

    def contains(self, x: int, y: int) -> bool:
        return self.status_at(x, y) is not None

    def entries_by_status(self, *statuses: str) -> Iterator[TileMapEntry]:
        if STATUS_MISSING in statuses:
            return (
                TileMapEntry(x=x, y=y, status=STATUS_MISSING) for x, y in self.plan.iter_tiles()
            )
        return iter(())


def build_planned_map_model(plan: TilePlan, format_name: str = "png") -> PlannedGridModel:
    """Cheap planned map model: uniform planned colour, O(1) regardless of tile count."""
    center_lat = (plan.bounds.min_z + plan.bounds.max_z) / 2.0
    resolution = resolution_at_zoom(plan.zoom, center_lat)
    return PlannedGridModel(
        plan=plan,
        format_name=str(format_name).lower().lstrip("."),
        bounds_fraction=bounds_fraction_for_plan(plan),
        ground_resolution_m=float(resolution) if resolution > 0 else 0.0,
        counts={STATUS_MISSING: plan.tile_count},
    )


def build_status_map_model(
    dataset_dir: Path | str,
    plan: TilePlan,
    format_name: str,
    entries: list[TileMapEntry] | tuple[TileMapEntry, ...],
    *,
    unexpected_count: int = 0,
) -> DatasetPreviewModel:
    """Build a preview model from pre-classified entries (e.g. a verify report)."""
    items = tuple(entries)
    counts: dict[str, int] = {status: 0 for status in STATUS_LABELS}
    for entry in items:
        counts[entry.status] = counts.get(entry.status, 0) + 1
    center_lat = (plan.bounds.min_z + plan.bounds.max_z) / 2.0
    resolution = resolution_at_zoom(plan.zoom, center_lat)
    return DatasetPreviewModel(
        dataset_dir=Path(dataset_dir),
        plan=plan,
        format_name=str(format_name).lower().lstrip("."),
        entries=items,
        counts=counts,
        bounds_fraction=bounds_fraction_for_plan(plan),
        ground_resolution_m=float(resolution) if resolution > 0 else 0.0,
        unexpected_count=unexpected_count,
    )


__all__ = [
    "DatasetPreviewModel",
    "STATUS_EMPTY",
    "STATUS_FAILED",
    "STATUS_LABELS",
    "STATUS_MISSING",
    "STATUS_OVERFLOW",
    "STATUS_READY",
    "PlannedGridModel",
    "TileMapEntry",
    "bounds_fraction_for_plan",
    "build_planned_map_model",
    "build_preview_model",
    "build_status_map_model",
    "format_extension",
]
