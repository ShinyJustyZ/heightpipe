"""Per-tile verification helpers: decode one tile, compare with source, build browser records."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.config.settings import Settings
from heightpipe.core.errors import HeightPipeError
from heightpipe.formats.base import TileFormat
from heightpipe.formats.qet1 import read_header
from heightpipe.tiling.sampler import TileSampler

STATUS_OK = "ok"
STATUS_CORRUPT = "corrupt"
STATUS_MISSING = "missing"
STATUS_UNEXPECTED = "unexpected"
STATUS_SKIPPED_EMPTY = "skipped_empty"


@dataclass(frozen=True)
class TileVerifyResult:
    """Per-tile verification record used for summaries and the GUI error browser."""

    rel: str
    x: int | None
    y: int | None
    status: str
    reason: str = ""
    nodata_pixels: int = 0
    total_pixels: int = 0
    min_elevation: float | None = None
    max_elevation: float | None = None
    source_max_error: float | None = None
    qet1_grid_error: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "rel": self.rel,
            "x": self.x,
            "y": self.y,
            "status": self.status,
            "reason": self.reason,
            "nodata_pixels": self.nodata_pixels,
            "total_pixels": self.total_pixels,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
            "source_max_error": self.source_max_error,
            "qet1_grid_error": self.qet1_grid_error,
        }


def tile_coords(rel: str) -> tuple[int | None, int | None]:
    """Extract (x, y) from a relative tile path like '16/34567/21456.png'."""
    parts = Path(rel).with_suffix("").parts
    if len(parts) < 2:
        return None, None
    try:
        return int(parts[-2]), int(parts[-1])
    except ValueError:
        return None, None


def missing_result(rel: str, status: str = STATUS_MISSING, reason: str = "") -> TileVerifyResult:
    """Create a missing/skipped-empty browser record for rel."""
    x, y = tile_coords(rel)
    return TileVerifyResult(rel=rel, x=x, y=y, status=status, reason=reason)


def unexpected_result(rel: str) -> TileVerifyResult:
    """Create an unexpected-tile browser record for rel."""
    x, y = tile_coords(rel)
    return TileVerifyResult(
        rel=rel, x=x, y=y, status=STATUS_UNEXPECTED, reason="tile is outside the expected plan"
    )


def inspect_tile(
    tile: Path,
    rel: str,
    fmt: TileFormat,
    settings: Settings,
    sampler: TileSampler | None = None,
    *,
    zoom: int | None = None,
) -> TileVerifyResult:
    """Decode one tile and compare it with the source sampler; never raises for tile problems."""
    x, y = tile_coords(rel)
    if fmt.name == "qet1":
        try:
            header = read_header(tile)
        except (HeightPipeError, OSError, ValueError) as exc:
            return TileVerifyResult(rel, x, y, STATUS_CORRUPT, reason=str(exc))
        if header.scale != settings.qet1_scale:
            return TileVerifyResult(
                rel,
                x,
                y,
                STATUS_CORRUPT,
                reason=f"QET1 scale {header.scale} != expected {settings.qet1_scale}",
            )
    try:
        elev, mask = fmt.decode(tile)
    except (HeightPipeError, OSError, ValueError) as exc:
        return TileVerifyResult(rel, x, y, STATUS_CORRUPT, reason=str(exc))
    expected_shape = (settings.resolution, settings.resolution)
    if elev.shape != expected_shape or mask.shape != expected_shape:
        return TileVerifyResult(rel, x, y, STATUS_CORRUPT, reason=f"unexpected shape {elev.shape}")
    total_pixels = int(mask.size)
    nodata_pixels = int(mask.sum())
    valid = ~mask & np.isfinite(elev)
    low = high = None
    if np.any(valid):
        values = elev[valid]
        low, high = float(values.min()), float(values.max())
    grid_err = None
    if fmt.name == "qet1" and np.any(valid):
        scale = float(settings.qet1_scale)
        scaled = elev[valid] * scale
        grid_err = float(np.max(np.abs(scaled - np.rint(scaled))) / scale)
    source_err = None
    if sampler is not None and np.any(valid) and x is not None and y is not None:
        tile_zoom = zoom if zoom is not None else settings_zoom(rel)
        try:
            sample = sampler.read_tile(tile_zoom, x, y)
        except (HeightPipeError, ValueError, IndexError):
            sample = None
        if sample is not None:
            both = valid & ~sample.nodata & np.isfinite(sample.elev)
            if np.any(both):
                source_err = float(np.max(np.abs(elev[both] - sample.elev[both])))
    return TileVerifyResult(
        rel=rel,
        x=x,
        y=y,
        status=STATUS_OK,
        nodata_pixels=nodata_pixels,
        total_pixels=total_pixels,
        min_elevation=low,
        max_elevation=high,
        source_max_error=source_err,
        qet1_grid_error=grid_err,
    )


def settings_zoom(rel: str) -> int:
    """Extract zoom level from a relative path like '16/x/y.png'."""
    parts = Path(rel).parts
    try:
        return int(parts[0])
    except (ValueError, IndexError):
        return 0
