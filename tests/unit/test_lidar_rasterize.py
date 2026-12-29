"""LiDAR rasterization tests: grid math, min/avg cells, GeoTIFF output, selection errors."""

import importlib.util

import numpy as np
import pytest

from heightpipe.core.errors import LidarError
from heightpipe.geo.inspect import inspect_raster
from heightpipe.lidar.classification import ClassSelection
from heightpipe.lidar.options import RasterizeParams
from heightpipe.lidar.rasterize import (
    CellAccumulator,
    build_grid,
    describe_geotiff,
    grid_spec_for_bounds,
    rasterize_las,
    read_geotiff_grid,
    write_geotiff,
)

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("laspy") is None, reason="laspy not installed"),
    pytest.mark.skipif(
        importlib.util.find_spec("osgeo") is None, reason="GDAL Python bindings not installed"
    ),
]


def test_grid_spec_snaps_outward_and_computes_bounds():
    spec = grid_spec_for_bounds(10.2, 20.3, 12.4, 22.1, 1.0)
    assert (spec.origin_x, spec.origin_y) == (10.0, 23.0)
    assert (spec.width, spec.height) == (3, 3)
    assert spec.bounds == pytest.approx((10.0, 20.0, 13.0, 23.0))
    assert spec.geotransform() == (10.0, 1.0, 0.0, 23.0, 0.0, -1.0)
    half = grid_spec_for_bounds(0.0, 0.0, 5.0, 5.0, 0.5)
    assert (half.width, half.height) == (10, 10)
    with pytest.raises(LidarError, match="grid_step"):
        grid_spec_for_bounds(0, 0, 1, 1, 0)
    with pytest.raises(LidarError, match="invalid LiDAR bounds"):
        grid_spec_for_bounds(2, 2, 1, 1, 1.0)


def test_build_grid_min_and_avg_per_cell():
    x = np.array([0.2, 0.7, 0.4, 1.5, 1.2])
    y = np.array([0.2, 0.3, 0.6, 0.5, 0.4])
    z = np.array([10.0, 12.0, 11.0, 20.0, 24.0])
    min_grid = build_grid(x, y, z, RasterizeParams(grid_step=1.0, cell_stat="min"))
    assert min_grid.spec.width == 2 and min_grid.spec.height == 1
    assert min_grid.data[0, 0] == pytest.approx(10.0)
    assert min_grid.data[0, 1] == pytest.approx(20.0)
    assert min_grid.filled_cells == 2 and min_grid.point_count == 5
    assert min_grid.valid_mask().tolist() == [[True, True]]
    avg_grid = build_grid(x, y, z, RasterizeParams(grid_step=1.0, cell_stat="avg"))
    assert avg_grid.data[0, 0] == pytest.approx(11.0)
    assert avg_grid.data[0, 1] == pytest.approx(22.0)
    assert avg_grid.value_range() == pytest.approx((11.0, 22.0))


def test_build_grid_crops_to_valid_extent_and_fills_nearest():
    x = np.array([0.5, 2.5])
    y = np.array([0.5, 0.5])
    z = np.array([100.0, 102.0])
    params = RasterizeParams(grid_step=1.0, cell_stat="min")
    grid = build_grid(x, y, z, params, bounds=(0.0, 0.0, 3.0, 1.0))
    assert grid.spec.width == 3 and grid.spec.height == 1
    assert grid.data.tolist() == [[100.0, -32768.0, 102.0]]
    assert grid.filled_cells == 2 and grid.valid_fraction == pytest.approx(2 / 3)
    filled = build_grid(
        x, y, z, RasterizeParams(grid_step=1.0, cell_stat="min", empty_fill="nearest")
    )
    assert filled.data.tolist() == [[100.0, 100.0, 102.0]]
    assert filled.filled_cells == 3


def test_build_grid_requires_valid_points():
    empty = np.array([np.nan, np.inf])
    with pytest.raises(LidarError, match="no valid points"):
        build_grid(empty, empty, empty, RasterizeParams())


def test_cell_accumulator_rejects_unknown_stat():
    spec = grid_spec_for_bounds(0, 0, 1, 1, 1.0)
    with pytest.raises(LidarError, match="cell_stat"):
        CellAccumulator(spec, "max")


def test_lidar_grid_memory_guard_gives_actionable_error():
    spec = grid_spec_for_bounds(0.0, 0.0, 100_000.0, 100_000.0, 1.0)
    with pytest.raises(LidarError, match="--lidar-grid-step") as excinfo:
        CellAccumulator(spec, "min")
    message = str(excinfo.value)
    assert "would need about" in message and "split" in message
    with pytest.raises(LidarError, match="--lidar-grid-step"):
        build_grid(
            np.array([1.0]),
            np.array([1.0]),
            np.array([1.0]),
            RasterizeParams(grid_step=1.0),
            bounds=(0.0, 0.0, 100_000.0, 100_000.0),
        )
    small = grid_spec_for_bounds(0.0, 0.0, 16.0, 16.0, 1.0)
    with pytest.raises(LidarError, match="budget"):
        CellAccumulator(small, "min", memory_budget_bytes=128)
    acc = CellAccumulator(small, "min", memory_budget_bytes=4096)
    assert acc.point_count == 0


def test_write_and_read_geotiff_roundtrip(tmp_path):
    grid = build_grid(
        np.array([500000.5, 500001.5]),
        np.array([6500000.5, 6500000.5]),
        np.array([10.0, 12.0]),
        RasterizeParams(grid_step=1.0),
    )
    target = write_geotiff(tmp_path / "dem.tif", grid, epsg=25833)
    assert target.is_file()
    info = inspect_raster(target)
    assert info.epsg == 25833 and info.nodata == pytest.approx(-32768.0)
    assert info.width == 2 and info.height == 1
    loaded = read_geotiff_grid(target)
    assert loaded.data.tolist() == grid.data.tolist()
    assert loaded.spec.origin_x == pytest.approx(500000.0)
    summary = describe_geotiff(target, nodata=-32768.0, cell_stat="min")
    assert summary.filled_cells == 2
    assert (summary.min_z, summary.max_z) == pytest.approx((10.0, 12.0))


def test_describe_geotiff_uses_windowed_reads_not_full_grid_load(tmp_path, monkeypatch):
    from heightpipe.lidar import geotiff

    data = np.array([[10.0, 12.0], [7.5, -32768.0]], dtype=np.float32)
    grid = build_grid(
        np.array([0.5, 1.5, 0.5]),
        np.array([1.5, 1.5, 0.5]),
        np.array([10.0, 12.0, 7.5]),
        RasterizeParams(grid_step=1.0),
    )
    target = write_geotiff(tmp_path / "external.tif", grid, epsg=25833)
    assert grid.data.tolist() == data.tolist()
    monkeypatch.setattr(geotiff, "_BLOCK_TARGET_PIXELS", 1, raising=True)

    def fail_full_read(*_args, **_kwargs):
        raise AssertionError("describe_geotiff must not load the whole grid")

    monkeypatch.setattr(geotiff, "read_geotiff_grid", fail_full_read)
    summary = describe_geotiff(target, nodata=-32768.0, cell_stat="min")
    assert summary.filled_cells == 3
    assert (summary.min_z, summary.max_z) == pytest.approx((7.5, 12.0))
    assert summary.spec.width == 2 and summary.spec.height == 2
    assert summary.spec.origin_x == pytest.approx(0.0)
    loaded = read_geotiff_grid(target)
    assert loaded.data.tolist() == data.tolist()
    assert loaded.filled_cells == 3


def test_rasterize_las_uses_only_selected_classes(make_las, tmp_path):
    xs = [500000.5 + i for i in range(4)] + [500000.5 + i for i in range(4)]
    ys = [6500000.5] * 8
    zs = [10.0, 11.0, 12.0, 13.0, 99.0, 98.0, 97.0, 96.0]
    classes = [2, 2, 2, 2, 5, 5, 6, 6]
    source = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes, epsg=25833)
    before = source.read_bytes()
    out = tmp_path / "lidar" / "0000_cloud.tif"
    result = rasterize_las(
        source,
        out,
        selection=ClassSelection.ground(),
        params=RasterizeParams(grid_step=1.0, cell_stat="min"),
        epsg=25833,
        chunk_size=3,
    )
    assert result.path == out and out.is_file()
    assert result.point_count == 4 and result.filled_cells == 4
    assert (result.min_z, result.max_z) == pytest.approx((10.0, 13.0))
    assert result.spec.width == 4 and result.spec.height == 1
    assert source.read_bytes() == before
    loaded = read_geotiff_grid(out)
    assert loaded.data[0].tolist() == pytest.approx([10.0, 11.0, 12.0, 13.0])
    info = inspect_raster(out)
    assert info.epsg == 25833 and info.nodata == pytest.approx(-32768.0)
    assert info.pixel_size_y == pytest.approx(-1.0)


def test_rasterize_las_avg_stat_and_no_match_error(make_las, tmp_path):
    xs = [500000.2, 500000.8, 500001.5]
    ys = [6500000.2, 6500000.7, 6500000.5]
    zs = [10.0, 14.0, 20.0]
    classes = [2, 2, 2]
    source = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    result = rasterize_las(
        source,
        tmp_path / "avg.tif",
        selection=ClassSelection.ground(),
        params=RasterizeParams(grid_step=1.0, cell_stat="avg"),
    )
    loaded = read_geotiff_grid(result.path)
    assert loaded.data[0].tolist() == pytest.approx([12.0, 20.0])

    with pytest.raises(LidarError, match="available classes: 2 ground: 3"):
        rasterize_las(
            source,
            tmp_path / "none.tif",
            selection=ClassSelection.from_codes([5]),
            params=RasterizeParams(),
        )
    assert not (tmp_path / "none.tif").exists()


def test_rasterize_las_unknown_epsg_still_writes_unprojected(make_las, tmp_path):
    source = make_las(tmp_path / "noc.las", [0.5, 1.5], [0.5, 0.5], [5.0, 6.0])
    result = rasterize_las(
        source,
        tmp_path / "plain.tif",
        selection=ClassSelection.ground(),
        params=RasterizeParams(grid_step=1.0),
    )
    assert inspect_raster(result.path, compute_stats=False).crs_present is False
