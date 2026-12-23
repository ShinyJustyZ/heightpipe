"""Vertical-flip detection and correction tests."""

import numpy as np
import pytest

from heightpipe.core.errors import GeoError
from heightpipe.geo.fix_flip import ensure_north_up, fix_flip, needs_flip
from heightpipe.geo.inspect import inspect_raster


def _read_band(gdal, path):
    ds = gdal.Open(str(path))
    try:
        return ds.GetRasterBand(1).ReadAsArray()
    finally:
        ds = None


def test_needs_flip_reflects_pixel_size_sign(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    normal = make_geotiff(tmp_path / "ok.tif", ramp(2, 2))
    flipped = make_geotiff(
        tmp_path / "flip.tif",
        ramp(2, 2),
        geotransform=(-500.0, 250.0, 0.0, -500.0, 0.0, 250.0),
    )
    assert needs_flip(inspect_raster(normal, compute_stats=False)) is False
    assert needs_flip(inspect_raster(flipped, compute_stats=False)) is True


def test_fix_flip_writes_north_up_copy_and_keeps_source(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    from osgeo import gdal

    data = ramp(4, 4, start=10.0)
    source = make_geotiff(
        tmp_path / "flip.tif",
        data,
        nodata=-9999.0,
        geotransform=(-500.0, 250.0, 0.0, -500.0, 0.0, 250.0),
    )
    before = source.read_bytes()
    dst = tmp_path / "work" / "north_up.tif"
    returned = fix_flip(source, dst)
    assert returned == dst and dst.is_file()
    assert source.read_bytes() == before
    assert inspect_raster(source, compute_stats=False).flipped is True
    info = inspect_raster(dst, compute_stats=False)
    assert info.flipped is False and info.pixel_size_y < 0
    assert info.nodata == pytest.approx(-9999.0)
    assert info.epsg == 3857
    out = _read_band(gdal, dst)
    assert out.shape == data.shape
    np.testing.assert_allclose(out, data[::-1, :], atol=1e-4)
    assert list(tmp_path.glob("work/.*.tmp*")) == []


def test_fix_flip_refuses_in_place(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "flip.tif", ramp(2, 2))
    with pytest.raises(GeoError, match="refusing to modify the source"):
        fix_flip(source, source)


def test_ensure_north_up_copies_when_not_flipped(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "ok.tif", ramp(3, 3), nodata=-9999.0)
    dst = tmp_path / "copy.tif"
    result = ensure_north_up(source, dst, flipped=False)
    assert result == dst and dst.is_file() and dst != source
    assert inspect_raster(dst, compute_stats=False).flipped is False
    assert inspect_raster(dst, compute_stats=False).nodata == pytest.approx(-9999.0)


def test_ensure_north_up_flips_when_flipped(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(
        tmp_path / "flip.tif",
        ramp(3, 3),
        geotransform=(-500.0, 100.0, 0.0, -500.0, 0.0, 100.0),
    )
    dst = tmp_path / "fixed.tif"
    result = ensure_north_up(source, dst, flipped=True)
    assert result == dst and inspect_raster(dst, compute_stats=False).flipped is False
