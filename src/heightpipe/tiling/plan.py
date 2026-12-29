"""Tile-grid planning from WGS84 bounds and a web-mercator zoom level."""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from heightpipe.config.defaults import HALF_CIRCUMFERENCE
from heightpipe.core.errors import TilingError
from heightpipe.core.models import Bounds, TileRange
from heightpipe.geo.footprint import tile_range_for_mercator_bounds
from heightpipe.geo.zoom import clamp_latitude, tile_span


def lonlat_to_mercator(lon: float, lat: float) -> tuple[float, float]:
    """Convert WGS84 degrees to EPSG:3857 metres (latitude clamped to mercator limits)."""
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError(f"coordinates must be finite, got lon={lon}, lat={lat}")
    lat = clamp_latitude(lat)
    x = lon * HALF_CIRCUMFERENCE / 180.0
    y = HALF_CIRCUMFERENCE / math.pi * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2))
    return x, y


def bounds_to_mercator(bounds: Bounds) -> tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y) in EPSG:3857 for WGS84 bounds."""
    x0, y0 = lonlat_to_mercator(bounds.min_x, bounds.min_z)
    x1, y1 = lonlat_to_mercator(bounds.max_x, bounds.max_z)
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


@dataclass(frozen=True)
class TilePlan:
    """Inclusive x/y tile range at one zoom covering a dataset bounds."""

    zoom: int
    bounds: Bounds
    tile_range: TileRange

    @property
    def tile_count(self) -> int:
        return self.tile_range.tile_count

    @property
    def mercator_bounds(self) -> tuple[float, float, float, float]:
        return bounds_to_mercator(self.bounds)

    def iter_tiles(self) -> Iterator[tuple[int, int]]:
        """Yield the tiles lazily in row-major order (no full list is materialised)."""
        return self.tile_range.iter_xy()

    def to_dict(self) -> dict[str, Any]:
        return {
            "zoom": self.zoom,
            "bounds": self.bounds.as_dict(),
            "min_x": self.tile_range.min_x,
            "max_x": self.tile_range.max_x,
            "min_y": self.tile_range.min_y,
            "max_y": self.tile_range.max_y,
            "tile_count": self.tile_count,
        }


def plan_tiles(bounds: Bounds, zoom: int) -> TilePlan:
    """Build the tile plan for bounds at zoom; raise TilingError when no tile is covered."""
    if not isinstance(zoom, int) or isinstance(zoom, bool) or zoom < 0 or zoom > 22:
        raise TilingError(f"zoom must be an integer in 0..22, got {zoom!r}")
    min_x, min_y, max_x, max_y = bounds_to_mercator(bounds)
    if max_x <= min_x or max_y <= min_y:
        raise TilingError(
            f"bounds collapse to an empty mercator extent: {bounds.format_bounds_txt()}"
        )
    try:
        tile_range = tile_range_for_mercator_bounds(min_x, min_y, max_x, max_y, zoom)
    except ValueError as exc:
        raise TilingError(f"cannot plan tiles for zoom {zoom}: {exc}") from exc
    if tile_range.tile_count <= 0:
        raise TilingError(f"tile plan is empty for bounds at zoom {zoom}")
    return TilePlan(zoom=zoom, bounds=bounds, tile_range=tile_range)


def tile_mercator_bounds(zoom: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y) of tile (x, y) in EPSG:3857, unclipped."""
    limit = 2**zoom - 1
    if not (0 <= x <= limit and 0 <= y <= limit):
        raise TilingError(f"tile ({x}, {y}) is outside the grid at zoom {zoom}")
    span = tile_span(zoom)
    min_x = -HALF_CIRCUMFERENCE + x * span
    max_y = HALF_CIRCUMFERENCE - y * span
    return min_x, max_y - span, min_x + span, max_y
