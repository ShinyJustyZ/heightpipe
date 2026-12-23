"""Web-mercator tile grid math and WGS84 footprint helpers for rasters."""

from __future__ import annotations

import math
from pathlib import Path

from heightpipe.config.defaults import HALF_CIRCUMFERENCE
from heightpipe.core.errors import GeoError
from heightpipe.core.models import Bounds, TileRange
from heightpipe.geo import crs
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.zoom import tile_span


def max_tile_index(zoom: int) -> int:
    """Largest valid XYZ tile index at zoom (2**zoom - 1)."""
    if zoom < 0:
        raise ValueError(f"zoom must be >= 0, got {zoom}")
    return 2**zoom - 1


def tile_index(mercator_x: float, mercator_y: float, zoom: int) -> tuple[int, int]:
    """Return the XYZ tile (x, y) containing a web-mercator point (y grows southward)."""
    span = tile_span(zoom)
    limit = max_tile_index(zoom)
    x = math.floor((mercator_x + HALF_CIRCUMFERENCE) / span)
    y = math.floor((HALF_CIRCUMFERENCE - mercator_y) / span)
    if not (0 <= x <= limit and 0 <= y <= limit):
        raise ValueError(
            f"mercator point ({mercator_x}, {mercator_y}) is outside the tile grid at zoom {zoom}"
        )
    return x, y


def tile_bounds_mercator(zoom: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y) of tile (x, y) in EPSG:3857 metres."""
    limit = max_tile_index(zoom)
    if not (0 <= x <= limit and 0 <= y <= limit):
        raise ValueError(f"tile ({x}, {y}) out of range at zoom {zoom}")
    span = tile_span(zoom)
    min_x = -HALF_CIRCUMFERENCE + x * span
    max_x = min_x + span
    max_y = HALF_CIRCUMFERENCE - y * span
    min_y = max_y - span
    return min_x, min_y, max_x, max_y


def tile_range_for_mercator_bounds(
    min_x: float, min_y: float, max_x: float, max_y: float, zoom: int
) -> TileRange:
    """Return the inclusive tile range covering a half-open mercator extent."""
    if max_x <= min_x or max_y <= min_y:
        raise ValueError(
            f"extent must have positive area, got x {min_x}..{max_x}, y {min_y}..{max_y}"
        )
    span = tile_span(zoom)
    limit = max_tile_index(zoom)
    # Sample interior points on the max_x / min_y edges: a point exactly on a tile
    # boundary belongs to the tile to the east/above, so step back one ULP in tile space.
    x_high = (max_x + HALF_CIRCUMFERENCE) / span
    y_high = (HALF_CIRCUMFERENCE - min_y) / span
    x_min = math.floor((min_x + HALF_CIRCUMFERENCE) / span)
    x_max = math.floor(math.nextafter(x_high, -math.inf))
    y_min = math.floor((HALF_CIRCUMFERENCE - max_y) / span)
    y_max = math.floor(math.nextafter(y_high, -math.inf))
    x_min, x_max = max(0, x_min), min(limit, x_max)
    y_min, y_max = max(0, y_min), min(limit, y_max)
    if x_min > x_max or y_min > y_max:
        raise ValueError(f"extent falls outside the web-mercator tile grid at zoom {zoom}")
    return TileRange(zoom=zoom, min_x=x_min, max_x=x_max, min_y=y_min, max_y=y_max)


def extent_from_geotransform(
    geotransform: tuple[float, ...], width: int, height: int
) -> tuple[float, float, float, float]:
    """Return (min_x, min_y, max_x, max_y) of a north-up raster in its native CRS."""
    ulx, xres, xskew, uly, yskew, yres = geotransform
    corners = [
        (ulx + col * xres + row * xskew, uly + col * yskew + row * yres)
        for col, row in ((0, 0), (width, 0), (0, height), (width, height))
    ]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    return min(xs), min(ys), max(xs), max(ys)


def _collect_pairs(node, out: list[tuple[float, float]]) -> None:
    if (
        isinstance(node, (list, tuple))
        and len(node) >= 2
        and all(isinstance(v, (int, float)) for v in node[:2])
    ):
        out.append((float(node[0]), float(node[1])))
        return
    if isinstance(node, (list, tuple)):
        for child in node:
            _collect_pairs(child, out)


def wgs84_bounds_from_raster(path: Path | str) -> Bounds:
    """Compute WGS84 bounds of a raster via GDAL's wgs84Extent (fallback: transform corners)."""
    gdal = get_gdal()
    source = Path(path)
    try:
        ds = gdal.Open(str(source), gdal.GA_ReadOnly)
    except RuntimeError as exc:
        raise GeoError(f"cannot open raster {source}: {exc}") from exc
    if ds is None:
        raise GeoError(f"cannot open raster {source}: GDAL returned no dataset")
    try:
        info = gdal.Info(ds, format="json")
        extent = (info or {}).get("wgs84Extent")
        if extent and extent.get("coordinates"):
            pairs: list[tuple[float, float]] = []
            _collect_pairs(extent["coordinates"], pairs)
            if pairs:
                xs = [p[0] for p in pairs]
                ys = [p[1] for p in pairs]
                return Bounds(min(xs), min(ys), max(xs), max(ys))
        gt = ds.GetGeoTransform()
        _, epsg, _ = crs.raster_crs(source)
        epsg = crs.require_epsg(epsg, source)
        minx, miny, maxx, maxy = extent_from_geotransform(gt, ds.RasterXSize, ds.RasterYSize)
        tx0, ty0, tx1, ty1 = crs.transform_bounds(minx, miny, maxx, maxy, epsg, 4326)
        return Bounds(tx0, ty0, tx1, ty1)
    finally:
        ds = None
