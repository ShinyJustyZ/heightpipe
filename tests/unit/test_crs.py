"""CRS helper tests: EPSG lookup, projection copies, coordinate transforms."""

import pytest

from heightpipe.core.errors import GeoError, MissingCRSError
from heightpipe.geo import crs


def test_epsg_from_wkt_roundtrip():
    pytest.importorskip("osgeo.osr")
    for epsg in (4326, 3857, 32633):
        assert crs.epsg_from_wkt(crs.wkt_for_epsg(epsg)) == epsg


def test_epsg_from_wkt_empty_or_garbage_returns_none():
    pytest.importorskip("osgeo.osr")
    assert crs.epsg_from_wkt(None) is None
    assert crs.epsg_from_wkt("   ") is None
    assert crs.epsg_from_wkt("definitely not WKT") is None


def test_raster_crs_present_and_missing(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    with_crs = make_geotiff(tmp_path / "with.tif", ramp(2, 2), epsg=3857)
    without = make_geotiff(tmp_path / "without.tif", ramp(2, 2), epsg=None)
    present, epsg, wkt = crs.raster_crs(with_crs)
    assert present is True and epsg == 3857 and "PROJCS" in wkt
    assert crs.raster_crs(without) == (False, None, None)


def test_set_projection_writes_copy_and_leaves_source_untouched(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(4, 4), epsg=None)
    before = source.read_bytes()
    dst = tmp_path / "work" / "fixed.tif"
    returned = crs.set_projection(source, dst, 4326)
    assert returned == dst and dst.is_file()
    assert source.read_bytes() == before
    assert crs.raster_crs(source)[0] is False
    assert crs.raster_crs(dst) == (True, 4326, crs.wkt_for_epsg(4326))


def test_set_projection_refuses_in_place(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(2, 2), epsg=None)
    with pytest.raises(GeoError, match="refusing to modify the source"):
        crs.set_projection(source, source, 4326)


def test_set_projection_rejects_unknown_epsg(make_geotiff, ramp, tmp_path):
    pytest.importorskip("osgeo.gdal")
    source = make_geotiff(tmp_path / "src.tif", ramp(2, 2), epsg=None)
    with pytest.raises(GeoError, match="unknown EPSG"):
        crs.set_projection(source, tmp_path / "out.tif", 999999)


def test_transform_point_known_values():
    pytest.importorskip("osgeo.osr")
    x, y = crs.transform_point(0.0, 0.0, 4326, 3857)
    assert x == pytest.approx(0.0, abs=1e-6) and y == pytest.approx(0.0, abs=1e-6)
    x, y = crs.transform_point(0.0, 60.0, 4326, 3857)
    assert x == pytest.approx(0.0, abs=1e-6)
    assert y == pytest.approx(8399737.889, abs=1.0)
    lon, lat = crs.transform_point(x, y, 3857, 4326)
    assert lon == pytest.approx(0.0, abs=1e-7) and lat == pytest.approx(60.0, abs=1e-7)


def test_transform_bounds_stays_within_corner_envelope():
    pytest.importorskip("osgeo.osr")
    minx, miny, maxx, maxy = crs.transform_bounds(10.0, 55.0, 12.0, 58.0, 4326, 3857)
    assert minx < maxx and miny < maxy
    x0, y0 = crs.transform_point(10.0, 55.0, 4326, 3857)
    x1, y1 = crs.transform_point(12.0, 58.0, 4326, 3857)
    assert minx == pytest.approx(x0) and maxx == pytest.approx(x1)
    assert miny == pytest.approx(y0) and maxy == pytest.approx(y1)


def test_require_epsg_raises_missing_crs_error(tmp_path):
    with pytest.raises(MissingCRSError, match="no CRS found in"):
        crs.require_epsg(None, tmp_path / "a.tif")
    assert crs.require_epsg(3857, tmp_path / "a.tif") == 3857
