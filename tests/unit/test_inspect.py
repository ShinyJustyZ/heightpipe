"""Raster inspection tests on synthetic GeoTIFF fixtures."""

import pytest

from heightpipe.core.errors import GeoError
from heightpipe.geo.inspect import RasterInfo, discover_rasters, inspect_raster, inspect_source


def test_inspect_raster_fields(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "dem.tif", ramp(8, 8), epsg=3857, nodata=-9999.0)
    info = inspect_raster(path)
    assert isinstance(info, RasterInfo)
    assert info.path == path
    assert info.width == 8 and info.height == 8 and info.bands == 1
    assert info.dtype == "Float32"
    assert info.crs_present is True and info.epsg == 3857
    assert info.pixel_size_x == pytest.approx(125.0)
    assert info.pixel_size_y == pytest.approx(-125.0)
    assert info.flipped is False
    assert info.nodata == pytest.approx(-9999.0)
    assert info.min_value == pytest.approx(100.0)
    assert info.max_value == pytest.approx(163.0)
    payload = info.to_dict()
    assert payload["epsg"] == 3857 and payload["flipped"] is False


def test_inspect_raster_detects_positive_ns_pixel_size(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(
        tmp_path / "flipped.tif",
        ramp(4, 4),
        epsg=3857,
        geotransform=(-500.0, 250.0, 0.0, -500.0, 0.0, 250.0),
        nodata=-9999,
    )
    info = inspect_raster(path)
    assert info.pixel_size_y == pytest.approx(250.0)
    assert info.flipped is True
    assert info.nodata == pytest.approx(-9999.0)


def test_inspect_raster_missing_crs_and_nodata(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "nocrs.tif", ramp(4, 4), epsg=None)
    info = inspect_raster(path, compute_stats=False)
    assert info.crs_present is False and info.epsg is None
    assert info.nodata is None
    assert info.min_value is None and info.max_value is None


def test_inspect_raster_missing_file_raises(tmp_path):
    pytest.importorskip("osgeo.gdal")
    with pytest.raises(GeoError, match="cannot open raster"):
        inspect_raster(tmp_path / "missing.tif")


def test_discover_rasters_recursive_case_insensitive(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    make_geotiff(tmp_path / "a.tif", ramp(2, 2))
    make_geotiff(tmp_path / "nested" / "b.TIFF", ramp(2, 2))
    make_geotiff(tmp_path / "nested" / "deep" / "c.img", ramp(2, 2))
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")
    found = discover_rasters(tmp_path)
    assert [p.name for p in found] == ["a.tif", "b.TIFF", "c.img"]
    assert discover_rasters(tmp_path / "nested")[0].name == "b.TIFF"


def test_discover_rasters_rejects_missing_and_file_paths(tmp_path):
    with pytest.raises(GeoError, match="does not exist"):
        discover_rasters(tmp_path / "missing")
    file_path = tmp_path / "plain.txt"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(GeoError, match="not a folder"):
        discover_rasters(file_path)


def test_inspect_source_aggregates_multiple_files(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    make_geotiff(
        tmp_path / "west.tif",
        ramp(4, 4, start=50.0),
        epsg=3857,
        geotransform=(-1000.0, 100.0, 0.0, 0.0, 0.0, -100.0),
        nodata=-9999,
    )
    make_geotiff(
        tmp_path / "east.tif",
        ramp(4, 4, start=200.0),
        epsg=3857,
        geotransform=(0.0, 200.0, 0.0, 500.0, 0.0, -200.0),
        nodata=-9999,
    )
    result = inspect_source(tmp_path)
    assert len(result.files) == 2
    assert result.common_epsg == 3857
    assert result.crs_consistent is True
    assert result.has_missing_crs is False
    assert result.resolution == pytest.approx(100.0)
    assert result.extent == pytest.approx((-1000.0, -400.0, 800.0, 500.0))
    assert result.min_value == pytest.approx(50.0)
    assert result.max_value == pytest.approx(215.0)
    data = result.to_dict()
    assert data["file_count"] == 2 and len(data["files"]) == 2


def test_inspect_source_flags_missing_and_mixed_crs(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    make_geotiff(tmp_path / "a.tif", ramp(2, 2), epsg=3857)
    make_geotiff(tmp_path / "b.tif", ramp(2, 2), epsg=4326)
    result = inspect_source(tmp_path, compute_stats=False)
    assert result.common_epsg is None
    assert result.crs_consistent is False
    assert result.has_missing_crs is False
    make_geotiff(tmp_path / "c.tif", ramp(2, 2), epsg=None)
    result2 = inspect_source(tmp_path, compute_stats=False)
    assert result2.has_missing_crs is True
    assert result2.crs_consistent is False


def test_inspect_source_no_rasters_raises(tmp_path):
    pytest.importorskip("osgeo.gdal")
    with pytest.raises(GeoError, match="no raster files"):
        inspect_source(tmp_path)
