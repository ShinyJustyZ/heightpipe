"""Tile grid math and raster footprint tests."""

import math

import pytest

from heightpipe.config.defaults import HALF_CIRCUMFERENCE
from heightpipe.core.errors import MissingCRSError
from heightpipe.core.models import TileRange
from heightpipe.geo import crs, footprint


def test_tile_index_at_origin_and_quadrants():
    assert footprint.tile_index(0.0, 0.0, 0) == (0, 0)
    half = HALF_CIRCUMFERENCE
    assert footprint.tile_index(1.0, 1.0, 1) == (1, 0)
    assert footprint.tile_index(-1.0, -1.0, 1) == (0, 1)
    assert footprint.tile_index(-1.0, 1.0, 1) == (0, 0)
    assert footprint.tile_index(1.0, -1.0, 1) == (1, 1)
    assert footprint.tile_index(0.0, 0.0, 2) == (2, 2)
    assert half > 0


def test_tile_index_rejects_outside_points():
    with pytest.raises(ValueError):
        footprint.tile_index(HALF_CIRCUMFERENCE + 1, 0.0, 0)
    with pytest.raises(ValueError):
        footprint.tile_index(0.0, -HALF_CIRCUMFERENCE - 1, 0)


def test_tile_bounds_mercator_zooms():
    min_x, min_y, max_x, max_y = footprint.tile_bounds_mercator(0, 0, 0)
    assert min_x == pytest.approx(-HALF_CIRCUMFERENCE)
    assert max_x == pytest.approx(HALF_CIRCUMFERENCE)
    assert min_y == pytest.approx(-HALF_CIRCUMFERENCE)
    assert max_y == pytest.approx(HALF_CIRCUMFERENCE)
    z2 = footprint.tile_bounds_mercator(2, 1, 2)
    span = HALF_CIRCUMFERENCE / 2
    assert z2 == pytest.approx((-span, -span, 0.0, 0.0))
    with pytest.raises(ValueError):
        footprint.tile_bounds_mercator(1, 2, 0)


def test_tile_range_extent_across_equator_origin():
    tile_range = footprint.tile_range_for_mercator_bounds(-100.0, -100.0, 100.0, 100.0, 1)
    assert tile_range == TileRange(zoom=1, min_x=0, max_x=1, min_y=0, max_y=1)
    assert tile_range.tile_count == 4


def test_tile_range_exact_tile_boundaries_count_once():
    half = HALF_CIRCUMFERENCE
    # At zoom 1, [0, HALF] x [0, HALF] is exactly tile (1, 0).
    tile_range = footprint.tile_range_for_mercator_bounds(0.0, 0.0, half, half, 1)
    assert tile_range == TileRange(zoom=1, min_x=1, max_x=1, min_y=0, max_y=0)


def test_tile_range_inside_single_tile():
    tile_range = footprint.tile_range_for_mercator_bounds(10.0, 10.0, 20.0, 20.0, 4)
    assert tile_range.tile_count == 1
    assert tile_range.min_x == tile_range.max_x
    assert tile_range.min_y == tile_range.max_y


def test_tile_range_rejects_bad_extents():
    with pytest.raises(ValueError):
        footprint.tile_range_for_mercator_bounds(10, 10, 10, 20, 4)
    with pytest.raises(ValueError):
        footprint.tile_range_for_mercator_bounds(10, 20, 20, 10, 4)
    with pytest.raises(ValueError):
        footprint.tile_range_for_mercator_bounds(1e12, 1e12, 1e12 + 1, 1e12 + 1, 2)


def test_extent_from_geotransform():
    extent = footprint.extent_from_geotransform((-500.0, 10.0, 0.0, 500.0, 0.0, -10.0), 100, 50)
    assert extent == (-500.0, 0.0, 500.0, 500.0)


def test_wgs84_bounds_from_3857_raster(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(
        tmp_path / "merc.tif",
        [[1.0, 2.0], [3.0, 4.0]],
        epsg=3857,
        geotransform=(1_000_000.0, 500.0, 0.0, 2_000_000.0, 0.0, -500.0),
    )
    bounds = footprint.wgs84_bounds_from_raster(path)
    expected_x0, expected_y0 = crs.transform_point(1_000_000.0, 1_999_000.0, 3857, 4326)
    expected_x1, expected_y1 = crs.transform_point(1_001_000.0, 2_000_000.0, 3857, 4326)
    assert bounds.min_x == pytest.approx(expected_x0, abs=1e-5)
    assert bounds.max_x == pytest.approx(expected_x1, abs=1e-5)
    assert bounds.min_z == pytest.approx(expected_y0, abs=1e-5)
    assert bounds.max_z == pytest.approx(expected_y1, abs=1e-5)
    assert math.isfinite(bounds.min_z) and bounds.min_z < bounds.max_z


def test_wgs84_bounds_from_raster_without_crs_raises(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "nocrs.tif", [[1.0, 2.0], [3.0, 4.0]], epsg=None)
    with pytest.raises(MissingCRSError, match="no CRS found"):
        footprint.wgs84_bounds_from_raster(path)
