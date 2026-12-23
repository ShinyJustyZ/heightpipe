"""Zoom-level math: ground resolution at a zoom and the closest zoom for a DEM."""

from __future__ import annotations

import math

from heightpipe.config.defaults import (
    HALF_CIRCUMFERENCE,
    MAX_MERCATOR_LAT,
    ZOOM_RESOLUTION_BASE,
)

MIN_ZOOM = 0
MAX_ZOOM = 22


def clamp_latitude(latitude: float) -> float:
    """Clamp a latitude to the web-mercator limit."""
    return max(-MAX_MERCATOR_LAT, min(MAX_MERCATOR_LAT, latitude))


def resolution_at_zoom(zoom: int, latitude: float = 0.0) -> float:
    """Ground resolution in metres per pixel at zoom and latitude."""
    if zoom < MIN_ZOOM:
        raise ValueError(f"zoom must be >= {MIN_ZOOM}, got {zoom}")
    return ZOOM_RESOLUTION_BASE * math.cos(math.radians(clamp_latitude(latitude))) / (2**zoom)


def tile_span(zoom: int) -> float:
    """Web-mercator width (EPSG:3857 metres) of one tile at zoom."""
    if zoom < MIN_ZOOM:
        raise ValueError(f"zoom must be >= {MIN_ZOOM}, got {zoom}")
    return 2.0 * HALF_CIRCUMFERENCE / (2**zoom)


def mercator_pixel_size(zoom: int, resolution: int = 256) -> float:
    """Pixel size in EPSG:3857 metres for a tile of resolution pixels at zoom."""
    if resolution < 1:
        raise ValueError(f"resolution must be >= 1, got {resolution}")
    return tile_span(zoom) / resolution


def suggest_zoom(
    resolution_m: float,
    latitude: float = 0.0,
    *,
    min_zoom: int = MIN_ZOOM,
    max_zoom: int = MAX_ZOOM,
) -> int:
    """Return the zoom whose ground resolution is closest to resolution_m at latitude."""
    if not math.isfinite(resolution_m) or resolution_m <= 0:
        raise ValueError(f"resolution must be a positive finite number, got {resolution_m!r}")
    if min_zoom > max_zoom:
        raise ValueError(f"min_zoom ({min_zoom}) must be <= max_zoom ({max_zoom})")
    if min_zoom < MIN_ZOOM or max_zoom > MAX_ZOOM:
        raise ValueError(f"zoom bounds must lie within {MIN_ZOOM}..{MAX_ZOOM}")
    base = ZOOM_RESOLUTION_BASE * math.cos(math.radians(clamp_latitude(latitude)))
    exact = math.log2(base / resolution_m)
    lower = max(min_zoom, min(max_zoom, math.floor(exact)))
    upper = max(min_zoom, min(max_zoom, lower + 1))
    if lower == upper:
        return lower
    lower_error = abs(math.log(resolution_at_zoom(lower, latitude) / resolution_m))
    upper_error = abs(math.log(resolution_at_zoom(upper, latitude) / resolution_m))
    return lower if lower_error <= upper_error else upper


def resolutions_in_range(min_zoom: int, max_zoom: int, latitude: float = 0.0) -> dict[int, float]:
    """Return {zoom: resolution_m} for every zoom in the inclusive range."""
    return {z: resolution_at_zoom(z, latitude) for z in range(min_zoom, max_zoom + 1)}
