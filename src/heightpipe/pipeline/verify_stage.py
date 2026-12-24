"""Verify a tiled dataset: layout, bounds, tile counts, decode checks and error report."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.config.settings import Settings
from heightpipe.core.errors import HeightPipeError
from heightpipe.core.paths import bounds_path, zoom_dir
from heightpipe.formats.base import TileFormat
from heightpipe.formats.registry import get_format
from heightpipe.pipeline.bounds_out import bounds_match, parse_bounds_txt
from heightpipe.pipeline.verify_tiles import (
    STATUS_OK,
    STATUS_SKIPPED_EMPTY,
    TileVerifyResult,
    inspect_tile,
    missing_result,
    tile_coords,
    unexpected_result,
)
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.sampler import TileSampler
from heightpipe.tiling.state import load_state, state_path

TOLERANCE_MARGIN = 0.001


@dataclass
class VerifyReport:
    """Verification outcome for one dataset zoom folder."""

    ok: bool
    dataset_dir: Path
    zoom: int
    format_name: str
    expected_tiles: int
    actual_tiles: int
    skipped_empty: int = 0
    missing: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    corrupt: list[dict[str, str]] = field(default_factory=list)
    bounds_ok: bool = False
    bounds_text: str = ""
    nodata_pixels: int = 0
    total_pixels: int = 0
    nodata_fraction: float = 0.0
    min_elevation: float | None = None
    max_elevation: float | None = None
    source_max_error: float | None = None
    qet1_max_error: float | None = None
    qet1_error_limit: float | None = None
    tiles: list[TileVerifyResult] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "dataset_dir": str(self.dataset_dir),
            "zoom": self.zoom,
            "format": self.format_name,
            "expected_tiles": self.expected_tiles,
            "actual_tiles": self.actual_tiles,
            "skipped_empty": self.skipped_empty,
            "missing": list(self.missing),
            "unexpected": list(self.unexpected),
            "corrupt": list(self.corrupt),
            "bounds_ok": self.bounds_ok,
            "bounds_text": self.bounds_text,
            "nodata_pixels": self.nodata_pixels,
            "total_pixels": self.total_pixels,
            "nodata_fraction": self.nodata_fraction,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
            "source_max_error": self.source_max_error,
            "qet1_max_error": self.qet1_max_error,
            "qet1_error_limit": self.qet1_error_limit,
            "tiles": [tile.to_dict() for tile in self.tiles],
            "issues": list(self.issues),
        }


def _check_bounds(report: VerifyReport, expected_bounds: Any, dataset_dir: Path) -> None:
    path = bounds_path(dataset_dir)
    if not path.is_file():
        report.issues.append(f"bounds.txt is missing at {path}")
        return
    try:
        report.bounds_text = path.read_text(encoding="utf-8-sig").strip()
        parsed = parse_bounds_txt(path)
    except (HeightPipeError, OSError, UnicodeDecodeError) as exc:
        report.issues.append(f"bounds.txt is unreadable: {exc}")
        return
    if bounds_match(parsed, expected_bounds):
        report.bounds_ok = True
    else:
        report.issues.append(f"bounds.txt does not match expected bounds: {report.bounds_text}")


def _split_missing(
    candidates: list[str],
    zoom: int,
    dataset_dir: Path,
    sampler: TileSampler | None,
    report: VerifyReport,
) -> None:
    """Separate expected all-NoData skipped tiles (state or source) from real gaps."""
    state = load_state(state_path(dataset_dir))
    known_empty = set(state.empty_tiles) if state is not None else set()
    remaining: list[str] = []
    skipped = 0
    for rel in candidates:
        x, y = tile_coords(rel)
        if x is None or y is None:
            remaining.append(rel)
            report.tiles.append(missing_result(rel, reason="malformed tile path"))
            continue
        is_empty = False
        if sampler is not None:
            try:
                sample = sampler.read_tile(zoom, x, y)
                is_empty = sample.is_empty
            except (HeightPipeError, ValueError):
                is_empty = False
        elif f"{x}/{y}" in known_empty:
            is_empty = True
        if is_empty:
            skipped += 1
            report.tiles.append(
                missing_result(rel, STATUS_SKIPPED_EMPTY, "all-NoData tile skipped by design")
            )
        else:
            remaining.append(rel)
            report.tiles.append(missing_result(rel, reason="expected tile is missing"))
    report.skipped_empty = skipped
    report.missing = remaining


def _aggregate(report: VerifyReport, result: TileVerifyResult) -> None:
    """Fold one decoded tile result into the report-level totals."""
    if result.status != STATUS_OK:
        report.corrupt.append({"path": result.rel, "reason": result.reason})
        return
    report.total_pixels += result.total_pixels
    report.nodata_pixels += result.nodata_pixels
    if result.min_elevation is not None:
        report.min_elevation = (
            result.min_elevation
            if report.min_elevation is None
            else min(report.min_elevation, result.min_elevation)
        )
    if result.max_elevation is not None:
        report.max_elevation = (
            result.max_elevation
            if report.max_elevation is None
            else max(report.max_elevation, result.max_elevation)
        )
    if report.format_name == "qet1" and result.qet1_grid_error is not None:
        report.qet1_max_error = (
            result.qet1_grid_error
            if report.qet1_max_error is None
            else max(report.qet1_max_error, result.qet1_grid_error)
        )


def _check_tiles(
    report: VerifyReport,
    expected: dict[str, tuple[int, int]],
    actual: dict[str, Path],
    fmt: TileFormat,
    settings: Settings,
    sampler: TileSampler | None,
) -> None:
    max_error = 0.0
    decoded_any = False
    candidates = sorted(set(expected) - set(actual))
    _split_missing(candidates, report.zoom, report.dataset_dir, sampler, report)
    if report.missing:
        report.issues.append(f"{len(report.missing)} expected tile(s) are missing")
    for rel in sorted(actual):
        if rel not in expected:
            continue
        result = inspect_tile(actual[rel], rel, fmt, settings, sampler)
        report.tiles.append(result)
        if result.status == STATUS_OK:
            decoded_any = True
            if result.source_max_error is not None:
                max_error = max(max_error, result.source_max_error)
        _aggregate(report, result)
    if report.total_pixels:
        report.nodata_fraction = report.nodata_pixels / report.total_pixels
    if report.corrupt:
        report.issues.append(f"{len(report.corrupt)} corrupt tile(s) failed decode")
    if sampler is not None:
        report.source_max_error = max_error if decoded_any else None
        if report.format_name == "qet1":
            report.qet1_max_error = report.source_max_error
        limit = report.qet1_error_limit
        if (
            report.source_max_error is not None
            and limit is not None
            and report.source_max_error > limit + TOLERANCE_MARGIN
        ):
            report.issues.append(
                f"QET1 source round-trip max error {report.source_max_error:.6f} m exceeds "
                f"limit {limit:.4f} m"
            )


def verify_dataset(
    dataset_dir: Path | str,
    plan: TilePlan,
    format_name: str,
    settings: Settings,
    *,
    source_path: Path | str | None = None,
) -> VerifyReport:
    """Verify bounds, layout and every tile in dataset_dir; returns a VerifyReport."""
    ds = Path(dataset_dir)
    fmt = get_format(format_name)
    zoom = plan.zoom
    expected = {
        f"{zoom}/{x}/{y}{fmt.ext}": (x, y)
        for y in range(plan.tile_range.min_y, plan.tile_range.max_y + 1)
        for x in range(plan.tile_range.min_x, plan.tile_range.max_x + 1)
    }
    report = VerifyReport(
        ok=False,
        dataset_dir=ds,
        zoom=zoom,
        format_name=format_name,
        expected_tiles=len(expected),
        actual_tiles=0,
    )
    if format_name == "qet1":
        report.qet1_error_limit = 1.0 / float(settings.qet1_scale)
    _check_bounds(report, plan.bounds, ds)
    root = zoom_dir(ds, zoom)
    if not root.is_dir():
        report.issues.append(f"zoom folder is missing: {root}")
        report.missing = sorted(expected)
        report.tiles = [
            missing_result(rel, reason="zoom folder is missing") for rel in report.missing
        ]
        report.ok = False
        return report
    other_ext = ".qet1" if fmt.ext == ".png" else ".png"
    other = sorted(p for p in root.rglob(f"*{other_ext}") if p.is_file())
    if other:
        report.issues.append(f"zoom folder contains {len(other)} tile(s) of another format")
    actual_paths = sorted(p for p in root.rglob(f"*{fmt.ext}") if p.is_file())
    actual = {p.relative_to(ds).as_posix(): p for p in actual_paths}
    report.actual_tiles = len(actual)
    report.unexpected = sorted(set(actual) - set(expected))
    if report.unexpected:
        report.issues.append(f"{len(report.unexpected)} unexpected tile(s) found")
        report.tiles.extend(unexpected_result(rel) for rel in report.unexpected)
    sampler: TileSampler | None = None
    if source_path is not None:
        sampler = TileSampler(source_path, settings)
    try:
        _check_tiles(report, expected, actual, fmt, settings, sampler)
    finally:
        if sampler is not None:
            sampler.close()
    report.ok = not report.issues
    return report
