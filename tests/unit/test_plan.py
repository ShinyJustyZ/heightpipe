"""Tile plan math tests."""

import pytest

from heightpipe.core.errors import TilingError
from heightpipe.core.models import Bounds, TileRange
from heightpipe.tiling.plan import bounds_to_mercator, lonlat_to_mercator, plan_tiles


def test_lonlat_to_mercator_known_points():
    x, y = lonlat_to_mercator(0.0, 0.0)
    assert x == 0.0 and y == pytest.approx(0.0, abs=1e-9)
    x, y = lonlat_to_mercator(180.0, 0.0)
    assert x == pytest.approx(20037508.342789244)
    x, y = lonlat_to_mercator(0.0, 85.0511287798066)
    assert y == pytest.approx(20037508.342789244, abs=1e-3)


def test_bounds_to_mercator_orders_extent():
    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    x0, y0, x1, y1 = bounds_to_mercator(bounds)
    assert x0 < x1 and y0 < y1


def test_plan_tiles_covers_bounds_at_zoom():
    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    plan = plan_tiles(bounds, 8)
    assert isinstance(plan.tile_range, TileRange)
    assert plan.tile_range.zoom == 8
    assert plan.tile_count == plan.tile_range.tile_count
    assert plan.tile_count >= 1
    xs = [t[0] for t in plan.iter_tiles()]
    ys = [t[1] for t in plan.iter_tiles()]
    assert min(xs) == plan.tile_range.min_x and max(xs) == plan.tile_range.max_x
    assert min(ys) == plan.tile_range.min_y and max(ys) == plan.tile_range.max_y
    assert plan.to_dict()["tile_count"] == plan.tile_count


def test_plan_tiles_rejects_bad_zoom():
    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    for zoom in (-1, 23, 1.5, True):
        with pytest.raises(TilingError, match="zoom"):
            plan_tiles(bounds, zoom)  # type: ignore[arg-type]
