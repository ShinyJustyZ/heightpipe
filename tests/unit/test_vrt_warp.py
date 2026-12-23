"""VRT building and web-mercator warp tests."""

import math

import numpy as np
import pytest

from heightpipe.core.errors import GeoError
from heightpipe.geo.inspect import inspect_raster
from heightpipe.geo.vrt import build_source_vrt, read_vrt_nodata
from heightpipe.geo.warp import warp_to_mercator


def _make_two_tiles(make_geotiff, tmp_path):
    west = make_geotiff(
        tmp_path / "west.tif",
        [[1.0, 2.0], [3.0, 4.0]],
        epsg=3857,
        nodata=-9999.0,
        geotransform=(-200.0, 100.0, 0.0, 200.0, 0.0, -100.0),
    )
    east = make_geotiff(
        tmp_path / "east.tif",
        [[5.0, 6.0], [7.0, 8.0]],
        epsg=3857,
        nodata=-9999.0,
        geotransform=(0.0, 100.0, 0.0, 200.0, 0.0, -100.0),
    )
    return west, east


def test_build_source_vrt_mosaics_tiles(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    from osgeo import gdal

    west, east = _make_two_tiles(make_geotiff, tmp_path)
    vrt = build_source_vrt(tmp_path / "dem" / "org_source.vrt", [west, east])
    assert vrt.is_file()
    assert read_vrt_nodata(vrt) == pytest.approx(-9999.0)
    ds = gdal.Open(str(vrt), gdal.GA_ReadOnly)
    try:
        assert ds.RasterXSize == 4 and ds.RasterYSize == 2
        assert ds.GetProjectionRef()
        arr = ds.GetRasterBand(1).ReadAsArray()
    finally:
        ds = None
    np.testing.assert_allclose(arr, [[1.0, 2.0, 5.0, 6.0], [3.0, 4.0, 7.0, 8.0]], atol=1e-4)


def test_build_source_vrt_manual_nodata(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(3, 3))
    vrt = build_source_vrt(tmp_path / "v.vrt", [source], manual_nodata=0.0)
    assert read_vrt_nodata(vrt) == pytest.approx(0.0)


def test_build_source_vrt_falls_back_to_nan_nodata(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(3, 3))
    vrt = build_source_vrt(tmp_path / "v.vrt", [source])
    nodata = read_vrt_nodata(vrt)
    assert nodata is not None and math.isnan(nodata)


def test_build_source_vrt_without_sources_raises(tmp_path):
    pytest.importorskip("osgeo.gdal")
    with pytest.raises(GeoError, match="without source rasters"):
        build_source_vrt(tmp_path / "v.vrt", [])


def test_warp_to_mercator_outputs_3857_vrt(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(
        tmp_path / "geo.tif",
        np.arange(100, dtype="float32").reshape(10, 10),
        epsg=4326,
        nodata=-9999.0,
        geotransform=(10.0, 0.01, 0.0, 60.0, 0.0, -0.01),
    )
    org = build_source_vrt(tmp_path / "org.vrt", [source])
    warped = warp_to_mercator(org, tmp_path / "dem" / "source_3857.vrt")
    assert warped.is_file() and warped.suffix == ".vrt"
    info = inspect_raster(warped, compute_stats=False)
    assert info.epsg == 3857 and info.crs_present is True
    assert info.pixel_size_y < 0
    assert info.width > 0 and info.height > 0
    assert list(tmp_path.glob("dem/.*warp*")) == []


def test_warp_to_mercator_can_output_geotiff(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    west, east = _make_two_tiles(make_geotiff, tmp_path)
    org = build_source_vrt(tmp_path / "org.vrt", [west, east])
    warped = warp_to_mercator(org, tmp_path / "out.tif")
    info = inspect_raster(warped, compute_stats=False)
    assert info.driver == "GTiff" and info.epsg == 3857
    assert info.width == 4 and info.height == 2


def test_warp_rejects_bad_arguments(make_geotiff, tmp_path):
    pytest.importorskip("osgeo.gdal")
    west, _ = _make_two_tiles(make_geotiff, tmp_path)
    org = build_source_vrt(tmp_path / "org.vrt", [west])
    with pytest.raises(ValueError, match="must be .vrt or .tif"):
        warp_to_mercator(org, tmp_path / "out.png")
    with pytest.raises(ValueError, match="target_resolution must be positive"):
        warp_to_mercator(org, tmp_path / "out.vrt", target_resolution=0)
