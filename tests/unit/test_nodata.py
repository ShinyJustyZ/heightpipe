"""NoData detection and working-copy mutation tests."""

from dataclasses import replace

import pytest

from heightpipe.core.errors import GeoError
from heightpipe.geo.inspect import inspect_raster
from heightpipe.geo.nodata import needs_nodata_fix, nodata_issue, set_nodata


def test_nodata_issue_detects_missing_value(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "src.tif", ramp(4, 4))
    info = inspect_raster(path, compute_stats=False)
    assert nodata_issue(info) == "missing"
    assert needs_nodata_fix(info) is True


def test_nodata_issue_accepts_defined_value(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "src.tif", ramp(4, 4), nodata=-9999.0)
    info = inspect_raster(path, compute_stats=False)
    assert nodata_issue(info) is None
    assert needs_nodata_fix(info) is False


def test_nodata_issue_flags_nan_on_integer_and_non_finite(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    path = make_geotiff(tmp_path / "int.tif", ramp(2, 2), dtype="int16", nodata=0.0)
    info = inspect_raster(path, compute_stats=False)
    assert nodata_issue(replace(info, nodata=float("nan"), dtype="Int16")) == "nan_on_integer"
    assert nodata_issue(replace(info, nodata=float("nan"), dtype="Float32")) is None
    assert nodata_issue(replace(info, nodata=float("inf"))) == "non_finite"


def test_set_nodata_writes_working_copy_only(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(4, 4))
    before = source.read_bytes()
    dst = tmp_path / "fixed" / "src_nd.tif"
    returned = set_nodata(source, dst, -9999.0)
    assert returned == dst and dst.is_file()
    assert source.read_bytes() == before
    assert inspect_raster(source, compute_stats=False).nodata is None
    assert inspect_raster(dst, compute_stats=False).nodata == pytest.approx(-9999.0)


def test_set_nodata_refuses_in_place(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(2, 2))
    with pytest.raises(GeoError, match="refusing to modify the source"):
        set_nodata(source, source, 0.0)


def test_set_nodata_rejects_invalid_values_and_bands(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(2, 2))
    with pytest.raises(ValueError, match="finite or NaN"):
        set_nodata(source, tmp_path / "a.tif", float("inf"))
    with pytest.raises(ValueError, match="must be a number"):
        set_nodata(source, tmp_path / "b.tif", True)  # type: ignore[arg-type]
    with pytest.raises(GeoError, match="band 2 does not exist"):
        set_nodata(source, tmp_path / "c.tif", 0.0, bands=[2])
