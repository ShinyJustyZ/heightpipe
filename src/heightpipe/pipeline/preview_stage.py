"""Tile-map preview model: ready/empty/overflow/failed/missing cells over a tile plan."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import HALF_CIRCUMFERENCE
from heightpipe.core.models import OutputFormat
from heightpipe.core.paths import tile_path, zoom_dir
from heightpipe.geo.zoom import resolution_at_zoom, tile_span
from heightpipe.tiling.plan import TilePlan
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
    """Everything the preview page/map needs for one dataset zoom/format."""

    dataset_dir: Path
    plan: TilePlan
    format_name: str
    entries: tuple[TileMapEntry, ...]
    counts: dict[str, int]
    bounds_fraction: tuple[float, float, float, float]
    ground_resolution_m: float
    unexpected_count: int = 0
    _by_tile: dict[tuple[int, int], TileMapEntry] = field(
        init=False, repr=False, compare=False, default_factory=dict
    )

    def __post_init__(self) -> None:
        object.__setattr__(self, "_by_tile", {(item.x, item.y): item for item in self.entries})

    @property
    def zoom(self) -> int:
        return self.plan.zoom

    @property
    def bounds_text(self) -> str:
        return self.plan.bounds.format_bounds_txt()

    @property
    def total_tiles(self) -> int:
        return len(self.entries)

    def entry(self, x: int, y: int) -> TileMapEntry | None:
        """Look up one planned tile's preview status in O(1)."""
        return self._by_tile.get((x, y))

    def entries_by_status(self, *statuses: str) -> list[TileMapEntry]:
        """Return entries matching any of the given status names, row-major."""
        wanted = set(statuses)
        return [item for item in self.entries if item.status in wanted]

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_dir": str(self.dataset_dir),
            "plan": self.plan.to_dict(),
            "format": self.format_name,
            "counts": dict(self.counts),
            "bounds_fraction": list(self.bounds_fraction),
            "ground_resolution_m": self.ground_resolution_m,
            "unexpected_count": self.unexpected_count,
            "entries": [entry.to_dict() for entry in self.entries],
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


def _entry_for(
    dataset_dir: Path,
    plan: TilePlan,
    ext: str,
    state: TileState | None,
    failures: dict[tuple[int, int], dict[str, Any]],
    x: int,
    y: int,
) -> TileMapEntry:
    path = tile_path(dataset_dir, plan.zoom, x, y, ext)
    if path.is_file():
        return TileMapEntry(
            x=x, y=y, status=STATUS_READY, path=path, size_bytes=path.stat().st_size
        )
    failure = failures.get((x, y))
    if failure is not None:
        kind = str(failure.get("kind", "error"))
        status = STATUS_OVERFLOW if kind == "overflow" else STATUS_FAILED
        low = failure.get("min_elevation")
        high = failure.get("max_elevation")
        return TileMapEntry(
            x=x,
            y=y,
            status=status,
            path=path,
            reason=str(failure.get("reason", "")),
            min_elevation=float(low) if low is not None else None,
            max_elevation=float(high) if high is not None else None,
        )
    if state is not None and state.is_empty(x, y):
        return TileMapEntry(x=x, y=y, status=STATUS_EMPTY, reason="all pixels are NoData")
    return TileMapEntry(x=x, y=y, status=STATUS_MISSING, path=path, reason="tile not on disk")


def _is_expected_tile(dataset_dir: Path, plan: TilePlan, ext: str, file: Path) -> bool:
    """Cheap arithmetic membership test (no full-plan expected-path set)."""
    try:
        rel = file.relative_to(dataset_dir)
    except ValueError:
        return False
    if len(rel.parts) != 3 or rel.parts[0] != str(plan.zoom) or rel.suffix.lower() != ext:
        return False
    try:
        x = int(rel.parts[1])
        y = int(file.stem)
    except ValueError:
        return False
    tr = plan.tile_range
    return tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y


def build_preview_model(
    dataset_dir: Path | str,
    plan: TilePlan,
    format_name: str,
    *,
    state: TileState | None = None,
) -> DatasetPreviewModel:
    """Inspect the output folder + tiling state and map every planned tile to a preview status."""
    ds = Path(dataset_dir)
    fmt_name = str(format_name).lower().lstrip(".")
    ext = format_extension(fmt_name)
    effective_state = _state_for(state, ds, plan.zoom, fmt_name)
    failures = _failure_map(effective_state)
    entries = tuple(
        _entry_for(ds, plan, ext, effective_state, failures, x, y) for x, y in plan.iter_tiles()
    )
    counts = {
        STATUS_READY: 0,
        STATUS_EMPTY: 0,
        STATUS_OVERFLOW: 0,
        STATUS_FAILED: 0,
        STATUS_MISSING: 0,
    }
    for entry in entries:
        counts[entry.status] = counts.get(entry.status, 0) + 1
    root = zoom_dir(ds, plan.zoom)
    unexpected = 0
    if root.is_dir():
        for file in root.rglob(f"*{ext}"):
            if file.is_file() and not _is_expected_tile(ds, plan, ext, file):
                unexpected += 1
    center_lat = (plan.bounds.min_z + plan.bounds.max_z) / 2.0
    resolution = resolution_at_zoom(plan.zoom, center_lat)
    return DatasetPreviewModel(
        dataset_dir=ds,
        plan=plan,
        format_name=fmt_name,
        entries=entries,
        counts=counts,
        bounds_fraction=bounds_fraction_for_plan(plan),
        ground_resolution_m=float(resolution) if resolution > 0 else 0.0,
        unexpected_count=unexpected,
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
        tr = self.plan.tile_range
        if tr.min_x <= x <= tr.max_x and tr.min_y <= y <= tr.max_y:
            return TileMapEntry(
                x=x, y=y, status=STATUS_MISSING, reason="planned tile (not run yet)"
            )
        return None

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
