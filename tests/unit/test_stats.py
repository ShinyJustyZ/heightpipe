"""Elevation statistics tests (floor/ceil, feet conversion, empty files)."""

import pytest

from heightpipe.geo.stats import (
    ElevationRange,
    dataset_elevation_range,
    raster_elevation_range,
)


def test_raster_elevation_range_floors_min_and_ceils_max(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "r.tif", [[10.7, -3.2], [20.1, -9999.0]], nodata=-9999.0)
    assert raster_elevation_range(path) == ElevationRange(min_value=-4, max_value=21)


def test_raster_elevation_range_feet_to_metres(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "ft.tif", [[2.0, 1000.0], [500.0, 0.0]], nodata=-9999.0)
    result = raster_elevation_range(path, feet_to_metres=True)
    assert result == ElevationRange(min_value=0, max_value=305)


def test_raster_elevation_range_all_nodata_returns_none(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "empty.tif", [[-9999.0, -9999.0]], nodata=-9999.0)
    assert raster_elevation_range(path) is None


def test_dataset_elevation_range_aggregates_and_skips_empty(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    low = make_geotiff(tmp_path / "low.tif", ramp(2, 2, start=0.0), nodata=-9999.0)
    high = make_geotiff(tmp_path / "high.tif", ramp(2, 2, start=10.2), nodata=-9999.0)
    empty = make_geotiff(tmp_path / "empty.tif", [[-9999.0]], nodata=-9999.0)
    result = dataset_elevation_range([low, high, empty])
    assert result == ElevationRange(min_value=0, max_value=14)


def test_dataset_elevation_range_no_valid_rasters_returns_none():
    assert dataset_elevation_range([]) is None


def test_raster_elevation_range_missing_file_raises(tmp_path):
    pytest.importorskip("osgeo.gdal")
    from heightpipe.core.errors import GeoError

    with pytest.raises(GeoError, match="cannot open raster"):
        raster_elevation_range(tmp_path / "missing.tif")


def test_elevation_range_to_dict():
    assert ElevationRange(-5, 10).to_dict() == {"min_value": -5, "max_value": 10}
