"""LiDAR discovery and LAS header metadata tests (synthetic LAS files in tmp_path)."""

import importlib.util

import pytest

from heightpipe.core.errors import LidarError
from heightpipe.lidar.discover import (
    LidarInfo,
    discover_lidar,
    inspect_las,
    inspect_lidar_source,
)

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("laspy") is None, reason="laspy not installed"
)
needs_gdal = pytest.mark.skipif(
    importlib.util.find_spec("osgeo") is None, reason="GDAL Python bindings not installed"
)


def _grid_points(n: int = 4, step: float = 10.0, base: float = 100.0):
    xs, ys, zs = [], [], []
    for row in range(n):
        for col in range(n):
            xs.append(500000.0 + col * step)
            ys.append(6500000.0 + row * step)
            zs.append(base + row + col * 0.5)
    return xs, ys, zs


def test_discover_lidar_recursive_case_insensitive(tmp_path):
    (tmp_path / "a.las").write_bytes(b"x")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "b.LAZ").write_bytes(b"x")
    (tmp_path / "nested" / "deep").mkdir()
    (tmp_path / "nested" / "deep" / "c.Las").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")
    found = discover_lidar(tmp_path)
    assert [p.name for p in found] == ["a.las", "b.LAZ", "c.Las"]


def test_discover_lidar_rejects_missing_and_file_paths(tmp_path):
    with pytest.raises(LidarError, match="does not exist"):
        discover_lidar(tmp_path / "missing")
    plain = tmp_path / "plain.txt"
    plain.write_text("x", encoding="utf-8")
    with pytest.raises(LidarError, match="not a folder"):
        discover_lidar(plain)


def test_discover_lidar_empty_folder_returns_empty(tmp_path):
    assert discover_lidar(tmp_path) == []


def test_inspect_las_reads_header_without_crs(make_las, tmp_path):
    xs, ys, zs = _grid_points()
    path = make_las(tmp_path / "cloud.las", xs, ys, zs)
    info = inspect_las(path)
    assert isinstance(info, LidarInfo)
    assert info.path == path
    assert info.point_count == 16
    assert (info.min_x, info.max_x) == pytest.approx((500000.0, 500030.0))
    assert (info.min_y, info.max_y) == pytest.approx((6500000.0, 6500030.0))
    assert (info.min_z, info.max_z) == pytest.approx((100.0, 104.5))
    assert info.crs_present is False and info.epsg is None
    assert info.point_format == 3 and info.version == "1.2"
    assert info.file_size == path.stat().st_size
    assert info.center == pytest.approx((500015.0, 6500015.0))
    payload = info.to_dict()
    assert payload["point_count"] == 16 and payload["extent"][0] == 500000.0
    assert payload["epsg"] is None and payload["crs_present"] is False


@needs_gdal
def test_inspect_las_resolves_epsg_from_wkt_vlr(make_las, tmp_path):
    xs, ys, zs = _grid_points(2)
    path = make_las(tmp_path / "geo.las", xs, ys, zs, epsg=25833)
    info = inspect_las(path)
    assert info.crs_present is True
    assert info.epsg == 25833
    assert info.wkt is not None and "UTM" in info.wkt


def test_inspect_las_corrupt_and_wrong_suffix_raise(tmp_path):
    bad = tmp_path / "bad.las"
    bad.write_bytes(b"not a las file")
    with pytest.raises(LidarError, match="cannot read LiDAR header"):
        inspect_las(bad)
    other = tmp_path / "cloud.txt"
    other.write_text("x", encoding="utf-8")
    with pytest.raises(LidarError, match="not a LAS/LAZ file"):
        inspect_las(other)
    with pytest.raises(LidarError, match="does not exist"):
        inspect_las(tmp_path / "missing.las")


@needs_gdal
def test_inspect_lidar_source_aggregates_files(make_las, tmp_path):
    xs, ys, zs = _grid_points(2)
    make_las(tmp_path / "west.las", xs, ys, zs, epsg=25833)
    make_las(tmp_path / "sub" / "east.las", [v + 30 for v in xs], ys, zs, epsg=25833)
    result = inspect_lidar_source(tmp_path)
    assert len(result.files) == 2
    assert result.total_points == 8
    assert result.common_epsg == 25833
    assert result.crs_consistent is True
    assert result.has_missing_crs is False
    assert result.extent == pytest.approx((500000.0, 6500000.0, 500040.0, 6500010.0))
    assert (result.min_z, result.max_z) == pytest.approx((100.0, 101.5))
    payload = result.to_dict()
    assert payload["file_count"] == 2 and payload["total_points"] == 8
    assert payload["common_epsg"] == 25833


def test_inspect_lidar_source_flags_missing_and_mixed_crs(make_las, tmp_path):
    xs, ys, zs = _grid_points(1)
    make_las(tmp_path / "a.las", xs, ys, zs)
    make_las(tmp_path / "b.las", xs, ys, zs)
    result = inspect_lidar_source(tmp_path)
    assert result.common_epsg is None
    assert result.crs_consistent is False
    assert result.has_missing_crs is True


def test_inspect_lidar_source_no_files_raises(tmp_path):
    with pytest.raises(LidarError, match="no LiDAR files"):
        inspect_lidar_source(tmp_path)


def test_laz_roundtrip_if_backend_available(make_las, tmp_path):
    if not (importlib.util.find_spec("lazrs") or importlib.util.find_spec("laszip")):
        pytest.skip("no LAZ backend installed")
    xs, ys, zs = _grid_points(2)
    las = make_las(tmp_path / "cloud.las", xs, ys, zs)
    target = tmp_path / "cloud.laz"
    import laspy

    with laspy.open(str(las)) as reader:
        data = reader.read()
    data.write(str(target))
    info = inspect_las(target)
    assert info.point_count == 4 and info.path.suffix == ".laz"
