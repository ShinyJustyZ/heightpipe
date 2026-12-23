"""Verify a tiled dataset: layout, bounds, tile counts, decode checks and error report."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.config.settings import Settings
from heightpipe.core.errors import HeightPipeError
from heightpipe.core.paths import bounds_path, zoom_dir
from heightpipe.formats.base import TileFormat
from heightpipe.formats.qet1 import read_header
from heightpipe.formats.registry import get_format
from heightpipe.pipeline.bounds_out import bounds_match, parse_bounds_txt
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


def _decode_tile(
    tile: Path,
    rel: str,
    fmt: TileFormat,
    settings: Settings,
    sampler: TileSampler | None,
    report: VerifyReport,
    max_error_box: list[float],
) -> None:
    if report.format_name == "qet1":
        try:
            header = read_header(tile)
        except (HeightPipeError, OSError, ValueError) as exc:
            report.corrupt.append({"path": rel, "reason": str(exc)})
            return
        if header.scale != settings.qet1_scale:
            report.corrupt.append(
                {
                    "path": rel,
                    "reason": f"QET1 scale {header.scale} != expected {settings.qet1_scale}",
                }
            )
            return
    try:
        elev, mask = fmt.decode(tile)
    except (HeightPipeError, OSError, ValueError) as exc:
        report.corrupt.append({"path": rel, "reason": str(exc)})
        return
    expected_shape = (settings.resolution, settings.resolution)
    if elev.shape != expected_shape or mask.shape != expected_shape:
        report.corrupt.append({"path": rel, "reason": f"unexpected shape {elev.shape}"})
        return
    report.total_pixels += int(mask.size)
    report.nodata_pixels += int(mask.sum())
    valid = ~mask & np.isfinite(elev)
    if np.any(valid):
        values = elev[valid]
        low, high = float(values.min()), float(values.max())
        report.min_elevation = (
            low if report.min_elevation is None else min(report.min_elevation, low)
        )
        report.max_elevation = (
            high if report.max_elevation is None else max(report.max_elevation, high)
        )
    if report.format_name == "qet1" and np.any(valid):
        scale = float(settings.qet1_scale)
        grid_err = float(np.max(np.abs(elev[valid] * scale - np.rint(elev[valid] * scale))) / scale)
        report.qet1_max_error = (
            grid_err if report.qet1_max_error is None else max(report.qet1_max_error, grid_err)
        )
    if sampler is not None and np.any(valid):
        parts = Path(rel).with_suffix("").parts
        try:
            x, y = int(parts[-2]), int(parts[-1])
            sample = sampler.read_tile(report.zoom, x, y)
        except (HeightPipeError, ValueError, IndexError):
            return
        both = valid & ~sample.nodata & np.isfinite(sample.elev)
        if np.any(both):
            err = float(np.max(np.abs(elev[both] - sample.elev[both])))
            max_error_box[0] = max(max_error_box[0], err)


def _tile_xy(rel: str) -> tuple[int, int]:
    parts = Path(rel).with_suffix("").parts
    return int(parts[-2]), int(parts[-1])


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
        try:
            x, y = _tile_xy(rel)
        except (ValueError, IndexError):
            remaining.append(rel)
            continue
        if sampler is not None:
            try:
                sample = sampler.read_tile(zoom, x, y)
            except (HeightPipeError, ValueError):
                remaining.append(rel)
                continue
            if sample.is_empty:
                skipped += 1
                continue
        elif f"{x}/{y}" in known_empty:
            skipped += 1
            continue
        remaining.append(rel)
    report.skipped_empty = skipped
    report.missing = remaining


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
    sampler: TileSampler | None = None
    max_error_box = [0.0]
    ordered: list[str] = []
    if source_path is not None:
        sampler = TileSampler(source_path, settings)
    try:
        candidates = sorted(set(expected) - set(actual))
        _split_missing(candidates, zoom, ds, sampler, report)
        if report.missing:
            report.issues.append(f"{len(report.missing)} expected tile(s) are missing")
        ordered = [rel for rel in sorted(actual) if rel in expected]
        for rel in ordered:
            _decode_tile(actual[rel], rel, fmt, settings, sampler, report, max_error_box)
    finally:
        if sampler is not None:
            sampler.close()
    if report.total_pixels:
        report.nodata_fraction = report.nodata_pixels / report.total_pixels
    if report.corrupt:
        report.issues.append(f"{len(report.corrupt)} corrupt tile(s) failed decode")
    if source_path is not None:
        report.source_max_error = max_error_box[0] if ordered else None
        if report.format_name == "qet1":
            report.qet1_max_error = report.source_max_error
        if (
            report.source_max_error is not None
            and report.qet1_error_limit is not None
            and report.source_max_error > report.qet1_error_limit + TOLERANCE_MARGIN
        ):
            report.issues.append(
                f"QET1 source round-trip max error {report.source_max_error:.6f} m exceeds "
                f"limit {report.qet1_error_limit:.4f} m"
            )
    report.ok = not report.issues
    return report
