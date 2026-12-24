"""Decode PNG/QET1 tiles for preview and report per-tile elevation, NoData and precision stats."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.core.errors import FormatError
from heightpipe.formats.qet1 import read_header
from heightpipe.formats.registry import get_format
from heightpipe.preview.hillshade import render_preview


@dataclass(frozen=True)
class TileStatsSummary:
    """Statistics over one decoded tile."""

    total_pixels: int
    nodata_pixels: int
    nodata_fraction: float
    min_elevation: float | None
    max_elevation: float | None
    mean_elevation: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_pixels": self.total_pixels,
            "nodata_pixels": self.nodata_pixels,
            "nodata_fraction": self.nodata_fraction,
            "min_elevation": self.min_elevation,
            "max_elevation": self.max_elevation,
            "mean_elevation": self.mean_elevation,
        }


@dataclass(frozen=True)
class TilePreview:
    """Decoded tile elevation grid plus preview-friendly statistics and precision metadata."""

    path: Path
    format_name: str
    elev: np.ndarray
    nodata: np.ndarray
    stats: TileStatsSummary
    size_bytes: int = 0
    qet1_scale: int | None = None
    qet1_error_limit: float | None = None
    qet1_grid_error: float | None = None

    @property
    def width(self) -> int:
        return int(self.elev.shape[1])

    @property
    def height(self) -> int:
        return int(self.elev.shape[0])

    @property
    def valid_range(self) -> tuple[float, float] | None:
        if self.stats.min_elevation is None or self.stats.max_elevation is None:
            return None
        return self.stats.min_elevation, self.stats.max_elevation

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "format": self.format_name,
            "width": self.width,
            "height": self.height,
            "size_bytes": self.size_bytes,
            "qet1_scale": self.qet1_scale,
            "qet1_error_limit": self.qet1_error_limit,
            "qet1_grid_error": self.qet1_grid_error,
            **self.stats.to_dict(),
        }


def format_from_path(path: Path | str) -> str:
    """Infer 'png' or 'qet1' from a tile file suffix."""
    suffix = Path(path).suffix.lower()
    if suffix == ".png":
        return "png"
    if suffix == ".qet1":
        return "qet1"
    raise FormatError(
        f"unsupported preview tile extension {suffix!r} in {path}; expected .png/.qet1"
    )


def summarize_tile_arrays(elev: np.ndarray, nodata: np.ndarray) -> TileStatsSummary:
    """Compute NoData fraction and valid elevation statistics for a decoded tile."""
    arr = np.asarray(elev, dtype=np.float64)
    mask = np.asarray(nodata, dtype=bool)
    if arr.ndim != 2 or mask.shape != arr.shape:
        raise ValueError(f"elevation/nodata shapes do not match: {arr.shape} vs {mask.shape}")
    total = int(mask.size)
    nodata_count = int(mask.sum())
    valid = ~mask & np.isfinite(arr)
    if np.any(valid):
        values = arr[valid]
        low = float(values.min())
        high = float(values.max())
        mean = float(values.mean())
    else:
        low = high = mean = None
    return TileStatsSummary(
        total_pixels=total,
        nodata_pixels=nodata_count,
        nodata_fraction=(nodata_count / total) if total else 0.0,
        min_elevation=low,
        max_elevation=high,
        mean_elevation=mean,
    )


def load_tile(path: Path | str, *, format_name: str | None = None) -> TilePreview:
    """Decode one PNG or QET1 tile and return elevation, NoData mask and stats."""
    source = Path(path)
    chosen = format_name.lower().lstrip(".") if format_name else format_from_path(source)
    fmt = get_format(chosen)
    elev, nodata = fmt.decode(source)
    stats = summarize_tile_arrays(elev, nodata)
    size = source.stat().st_size if source.is_file() else 0
    scale = limit = grid_error = None
    if chosen == "qet1":
        header = read_header(source)
        scale = header.scale
        limit = 1.0 / float(header.scale)
        valid = ~nodata & np.isfinite(elev)
        if np.any(valid):
            scaled = elev[valid] * float(scale)
            grid_error = float(np.max(np.abs(scaled - np.rint(scaled))) / float(scale))
    return TilePreview(
        path=source,
        format_name=chosen,
        elev=np.asarray(elev, dtype=np.float64),
        nodata=np.asarray(nodata, dtype=bool),
        stats=stats,
        size_bytes=size,
        qet1_scale=scale,
        qet1_error_limit=limit,
        qet1_grid_error=grid_error,
    )


def render_tile_preview(
    tile: TilePreview,
    *,
    nodata_color: tuple[int, int, int, int] | None = (230, 45, 160, 190),
) -> np.ndarray:
    """Render a decoded tile with elevation colors and hillshade."""
    return render_preview(
        tile.elev,
        tile.nodata,
        vmin=tile.stats.min_elevation,
        vmax=tile.stats.max_elevation,
        nodata_color=nodata_color,
    )
