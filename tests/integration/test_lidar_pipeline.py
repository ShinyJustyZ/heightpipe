"""End-to-end LiDAR tests: synthetic classified LAS -> prepare DEM -> tiles + bounds + verify."""

import importlib.util
import json

import pytest

from heightpipe import cli
from heightpipe.config.settings import Settings
from heightpipe.core.errors import ExternalToolError, MissingCRSError
from heightpipe.geo.inspect import inspect_raster
from heightpipe.lidar import cloudcompare, pdal_ground
from heightpipe.lidar.options import CsfParams, LidarOptions, RasterizeParams
from heightpipe.pipeline.orchestrator import run_pipeline
from heightpipe.pipeline.prepare_stage import prepare_dataset
from heightpipe.util.jsonio import read_json

pytestmark = [
    pytest.mark.skipif(importlib.util.find_spec("laspy") is None, reason="laspy not installed"),
    pytest.mark.skipif(
        importlib.util.find_spec("osgeo") is None, reason="GDAL Python bindings not installed"
    ),
]


def _write_cloud(make_las, folder, *, epsg=25833, size=24):
    """Grid of ground points (class 2) plus higher vegetation/building points (class 5)."""
    xs, ys, zs, classes = [], [], [], []
    for row in range(size):
        for col in range(size):
            x = 500000.5 + col
            y = 6700000.5 + row
            xs.append(x)
            ys.append(y)
            zs.append(100.0 + row * 0.5 + col * 0.25)
            classes.append(2)
            if (row + col) % 4 == 0:
                xs.append(x)
                ys.append(y)
                zs.append(180.0 + row * 0.1)
                classes.append(5)
    return make_las(folder / "cloud.las", xs, ys, zs, classification=classes, epsg=epsg)


def test_prepare_lidar_extracts_ground_dem_and_leaves_source_untouched(make_las, tmp_path):
    source_dir = tmp_path / "lidar_src"
    cloud = _write_cloud(make_las, source_dir)
    before = cloud.read_bytes()
    work = tmp_path / "work"

    result = prepare_dataset(source_dir, work, name="lidar", zoom=15)

    assert result.crs_epsg == 25833
    assert len(result.lidar_files) == 1 and result.lidar_files[0].point_count == 576 + 144
    assert len(result.lidar_rasters) == 1
    raster = result.lidar_rasters[0]
    assert raster.path.is_file() and raster.path.parent.name == "lidar"
    assert raster.spec.width == 24 and raster.spec.height == 24
    assert raster.filled_cells == 576
    assert (raster.min_z, raster.max_z) == pytest.approx((100.0, 100.0 + 23 * 0.5 + 23 * 0.25))
    assert result.elevation is not None
    assert (result.elevation.min_value, result.elevation.max_value) == (100, 118)
    assert inspect_raster(raster.path).epsg == 25833
    assert result.working_files == (raster.path,)
    assert len(result.files) == 1 and result.files[0].path == raster.path
    assert result.org_vrt.is_file() and result.dem_vrt.is_file()
    assert result.zoom == 15
    assert cloud.read_bytes() == before
    assert [p.name for p in source_dir.iterdir()] == ["cloud.las"]
    payload = read_json(result.dataset_json)
    assert len(payload["lidar_files"]) == 1 and len(payload["lidar_rasters"]) == 1
    assert payload["lidar_rasters"][0]["filled_cells"] == 576
    assert payload["lidar_files"][0]["point_count"] == 720


def test_run_pipeline_lidar_end_to_end_png_and_qet1(make_las, tmp_path):
    source_dir = tmp_path / "lidar_src"
    _write_cloud(make_las, source_dir)
    work = tmp_path / "work"
    prepared = prepare_dataset(source_dir, work, name="lidar", zoom=15)
    out = tmp_path / "out"

    png = run_pipeline(
        source_dir,
        out,
        None,
        Settings(output_format="png", workers=1),
        name="lidar",
        prepared=prepared,
    )
    assert png.ok is True, png.messages
    assert png.bounds_file is not None and png.bounds_file.is_file()
    assert png.tiling is not None and png.tiling.stats.tiles_written >= 1
    assert png.tiling.stats.tiles_failed == 0
    assert png.verify is not None and png.verify.ok is True
    zoom_dir = out / "lidar" / "15"
    tiles = list(zoom_dir.rglob("*.png"))
    assert tiles, "expected PNG tiles in <out>/lidar/15/<x>/<y>.png"
    assert not list(zoom_dir.rglob("*.qet1"))

    qet1 = run_pipeline(
        source_dir,
        out,
        None,
        Settings(output_format="qet1", workers=1, qet1_scale=4),
        name="lidarq",
        prepared=prepared,
    )
    assert qet1.ok is True, qet1.messages
    assert qet1.verify is not None and qet1.verify.ok is True
    assert qet1.verify.qet1_max_error is not None and qet1.verify.qet1_max_error <= 0.25
    assert list((out / "lidarq" / "15").rglob("*.qet1"))
    assert not list((out / "lidarq" / "15").rglob("*.png"))


def test_cli_run_lidar_end_to_end_json(make_las, tmp_path, capsys):
    source_dir = tmp_path / "lidar_src"
    # UTM coordinates with a tiny 12x12 m footprint keep the tile count at 1-2 tiles.
    xs, ys, zs, classes = [], [], [], []
    for row in range(12):
        for col in range(12):
            xs.append(500000.5 + col)
            ys.append(6700000.5 + row)
            zs.append(100.0 + row * 0.25)
            classes.append(2)
    make_las(source_dir / "cloud.las", xs, ys, zs, classification=classes, epsg=25833)
    out = tmp_path / "out"
    args = [
        "run",
        "--source",
        str(source_dir),
        "--out",
        str(out),
        "--name",
        "cliLidar",
        "--format",
        "png",
        "--zoom",
        "15",
        "--workers",
        "1",
        "--json",
    ]
    assert cli.main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["prepare"]["lidar_rasters"][0]["filled_cells"] == 144
    assert payload["plan"]["tile_count"] >= 1
    assert payload["verify"]["ok"] is True
    assert (out / "cliLidar" / "bounds.txt").is_file()


def test_cli_run_laz_classified_fast_verify_end_to_end(make_las, tmp_path, capsys):
    """KI-15 synthetic coverage: compressed classified LAZ -> DEM -> PNG tiles + bounds."""
    source_dir = tmp_path / "laz_src"
    xs, ys, zs, classes = [], [], [], []
    for row in range(10):
        for col in range(10):
            xs.append(500000.5 + col)
            ys.append(6700000.5 + row)
            zs.append(50.0 + row * 0.2)
            classes.append(2)
            if (row + col) % 5 == 0:
                xs.append(500000.5 + col)
                ys.append(6700000.5 + row)
                zs.append(80.0)
                classes.append(5)
    path = make_las(source_dir / "cloud.laz", xs, ys, zs, classification=classes, epsg=25833)
    assert path.suffix == ".laz" and path.stat().st_size > 0
    assert cli.main(["inspect", "--source", str(source_dir), "--json"]) == 0
    inspected = json.loads(capsys.readouterr().out)
    assert inspected["kind"] == "lidar"
    assert inspected["lidar"]["total_points"] == len(xs)

    out = tmp_path / "out"
    rc = cli.main(
        [
            "run",
            "--source",
            str(source_dir),
            "--out",
            str(out),
            "--name",
            "laz",
            "--format",
            "png",
            "--zoom",
            "15",
            "--workers",
            "1",
            "--verify-mode",
            "fast",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert rc == 0 and payload["ok"] is True
    assert payload["verify_mode"] == "fast"
    assert payload["verify"]["ok"] is True
    assert payload["verify"]["source_max_error"] is None
    assert payload["prepare"]["lidar_rasters"][0]["filled_cells"] == 100
    assert (out / "laz" / "bounds.txt").is_file()
    assert list((out / "laz" / "15").rglob("*.png"))
    # Ground-only default selection ignores the higher class-5 points (80 m outliers).
    assert payload["prepare"]["elevation"]["max_value"] < 60.0


def test_cli_prepare_lidar_codes_and_conflicting_flags(make_las, tmp_path, capsys):
    source_dir = tmp_path / "lidar_src"
    _write_cloud(make_las, source_dir)

    work_veg = tmp_path / "work_veg"
    args = [
        "prepare",
        "--source",
        str(source_dir),
        "--work",
        str(work_veg),
        "--lidar-codes",
        "5",
        "--json",
    ]
    assert cli.main(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["lidar_rasters"][0]["point_count"] == 144
    assert payload["lidar_rasters"][0]["min_z"] >= 180.0

    bad = ["prepare", "--source", str(source_dir), "--work", str(tmp_path / "w2")]
    assert cli.main([*bad, "--lidar-codes", "9"]) == cli.EXIT_ERROR
    error = capsys.readouterr().err
    assert "no points in" in error and "available classes" in error
    assert "2 ground: 576" in error

    work_range = tmp_path / "work_range"
    assert cli.main([*bad[:4], str(work_range), "--lidar-range", "1-2", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["lidar_rasters"][0]["point_count"] == 576

    mixed = [*bad[:4], str(tmp_path / "w3"), "--lidar-codes", "1", "--lidar-range", "1-2"]
    assert cli.main(mixed) == cli.EXIT_ERROR
    assert "either --lidar-codes or --lidar-range" in capsys.readouterr().err


def test_prepare_lidar_missing_crs_requires_epsg_then_override(make_las, tmp_path):
    source_dir = tmp_path / "lidar_src"
    xs = [500000.5 + col for col in range(4) for _ in range(4)]
    ys = [6700000.5 + row for _ in range(4) for row in range(4)]
    zs = [100.0 + i for i in range(16)]
    make_las(source_dir / "noc.las", xs, ys, zs)
    work = tmp_path / "work"
    with pytest.raises(MissingCRSError, match="no CRS found"):
        prepare_dataset(source_dir, work)
    assert not (work / "dataset.json").exists()

    fixed = prepare_dataset(source_dir, work, epsg=25833, zoom=15)
    assert fixed.crs_epsg == 25833
    assert inspect_raster(fixed.lidar_rasters[0].path).epsg == 25833
    assert fixed.dem_vrt.is_file()


def test_prepare_lidar_external_engines_report_missing_binaries(make_las, tmp_path, monkeypatch):
    source_dir = tmp_path / "lidar_src"
    xs = [500000.5 + col for col in range(3) for _ in range(3)]
    ys = [6700000.5 + row for _ in range(3) for row in range(3)]
    zs = [100.0 + i for i in range(9)]
    make_las(source_dir / "cloud.las", xs, ys, zs, epsg=25833)
    monkeypatch.delenv(cloudcompare.ENV_VAR, raising=False)
    monkeypatch.delenv(pdal_ground.ENV_VAR, raising=False)
    monkeypatch.setattr(cloudcompare.shutil, "which", lambda _name: None)
    monkeypatch.setattr(pdal_ground.shutil, "which", lambda _name: None)

    with pytest.raises(ExternalToolError, match="CloudCompare is not installed"):
        prepare_dataset(
            source_dir,
            tmp_path / "w_cc",
            zoom=15,
            lidar_options=LidarOptions(engine="cloudcompare-csf", csf=CsfParams()),
        )
    with pytest.raises(ExternalToolError, match="PDAL is not installed"):
        prepare_dataset(
            source_dir,
            tmp_path / "w_pdal",
            zoom=15,
            lidar_options=LidarOptions(engine="pdal-csf"),
        )


def test_prepare_lidar_grid_options_and_cell_stat(make_las, tmp_path):
    xs, ys, zs, classes = [], [], [], []
    for row in range(4):
        for col in range(4):
            for dz in (0.0, 2.0):
                xs.append(500000.2 + col)
                ys.append(6700000.2 + row)
                zs.append(10.0 + dz)
                classes.append(2)
    # duplicate ground points in the same cell are needed to exercise avg/min difference
    make_las(tmp_path / "src" / "c.las", xs, ys, zs, classification=classes, epsg=25833)
    options = LidarOptions(raster=RasterizeParams(grid_step=2.0, cell_stat="avg"), engine="laspy")
    result = prepare_dataset(
        tmp_path / "src", tmp_path / "work", epsg=None, zoom=15, lidar_options=options
    )
    raster = result.lidar_rasters[0]
    assert raster.cell_stat == "avg" and raster.spec.grid_step == 2.0
    assert raster.point_count == 32
    assert (raster.min_z, raster.max_z) == pytest.approx((11.0, 11.0))
