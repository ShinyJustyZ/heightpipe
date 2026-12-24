"""Robustness / edge-case tests: missing GDAL, corrupt sources, output errors, long names."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from heightpipe import cli
from heightpipe.config.settings import Settings
from heightpipe.core.errors import GeoError, HeightPipeError, TilingError
from heightpipe.core.paths import MAX_DATASET_NAME_LENGTH, validate_dataset_name
from heightpipe.pipeline.orchestrator import ensure_output_root, run_pipeline
from heightpipe.util.atomic import atomic_write_bytes, atomic_write_text


def test_missing_gdal_gives_readable_install_hint(monkeypatch):
    from heightpipe.geo import gdal_env

    monkeypatch.setitem(sys.modules, "osgeo", None)
    monkeypatch.setitem(sys.modules, "osgeo.gdal", None)
    monkeypatch.setitem(sys.modules, "osgeo.osr", None)
    with pytest.raises(GeoError, match="GDAL Python bindings are not available"):
        gdal_env.get_gdal()
    with pytest.raises(GeoError, match="geospatial-wheels|gdal"):
        gdal_env.get_osr()


def test_corrupt_raster_source_reports_path_and_cli_error(tmp_path, capsys):
    pytest.importorskip("osgeo")
    from heightpipe.pipeline.inspect_stage import inspect_inputs

    source = tmp_path / "broken_source"
    source.mkdir()
    bad = source / "dem.tif"
    bad.write_bytes(b"this is not a geotiff")
    with pytest.raises(GeoError) as excinfo:
        inspect_inputs(source)
    assert "dem.tif" in str(excinfo.value)
    rc = cli.main(["inspect", "--source", str(source)])
    captured = capsys.readouterr()
    assert rc == 1 and "error:" in captured.err and "dem.tif" in captured.err
    rc = cli.main(["run", "--source", str(source), "--out", str(tmp_path / "out")])
    assert rc == 1
    assert "error:" in capsys.readouterr().err


def test_dataset_name_length_limit():
    longest = "a" * MAX_DATASET_NAME_LENGTH
    assert validate_dataset_name(longest) == longest
    with pytest.raises(ValueError, match="too long"):
        validate_dataset_name("a" * (MAX_DATASET_NAME_LENGTH + 1))


def test_output_root_is_a_file_raises_clear_tiling_error(tmp_path, make_geotiff):
    pytest.importorskip("osgeo")
    blocker = tmp_path / "not_a_folder"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(TilingError, match="not a folder"):
        ensure_output_root(blocker)
    source = tmp_path / "src"
    make_geotiff(
        source / "dem.tif",
        [[1.0, 2.0], [3.0, 4.0]],
        epsg=4326,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    with pytest.raises(HeightPipeError, match="cannot prepare working folder"):
        run_pipeline(source, blocker, None, Settings(workers=1), name="Demo", zoom=8)


def test_prepare_reports_unwritable_work_path_as_geo_error(tmp_path, make_geotiff):
    pytest.importorskip("osgeo")
    from heightpipe.pipeline.prepare_stage import prepare_dataset

    source = tmp_path / "src"
    make_geotiff(
        source / "dem.tif",
        [[1.0, 2.0], [3.0, 4.0]],
        epsg=4326,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    work_file = tmp_path / "work_file"
    work_file.write_text("x", encoding="utf-8")
    with pytest.raises(GeoError, match="cannot prepare working folder"):
        prepare_dataset(source, work_file, name="Demo")


@pytest.mark.skipif(os.name == "nt", reason="Windows ignores the read-only folder bit for writes")
def test_read_only_output_root_reports_clear_error(tmp_path, make_geotiff):
    pytest.importorskip("osgeo")
    out = tmp_path / "readonly_out"
    out.mkdir()
    os.chmod(out, 0o500)
    try:
        with pytest.raises(TilingError, match="not writable"):
            ensure_output_root(out)
    finally:
        os.chmod(out, 0o700)


def test_atomic_write_handles_long_target_names_and_cleans_temp(tmp_path):
    long_name = ("tile_" + "x" * 140) + ".png"
    target = tmp_path / long_name
    atomic_write_bytes(target, b"data")
    assert target.read_bytes() == b"data"
    assert [p.name for p in tmp_path.iterdir()] == [long_name]

    # Failed replace must not leave the short temp file behind.
    def boom(_src, _dst):
        raise OSError("disk full")

    original = os.replace
    os.replace = boom
    try:
        with pytest.raises(OSError, match="disk full"):
            atomic_write_text(target, "new")
    finally:
        os.replace = original
    assert target.read_bytes() == b"data"
    assert [p.name for p in tmp_path.iterdir()] == [long_name]
    assert all(not name.startswith(".hp_tmp_") for name in os.listdir(tmp_path))


def test_verify_missing_bounds_file_is_reported(tmp_path):
    from heightpipe.core.models import Bounds, TileRange
    from heightpipe.pipeline.verify_stage import verify_dataset
    from heightpipe.tiling.plan import TilePlan

    plan = TilePlan(
        zoom=1, bounds=Bounds(11.8, 57.7, 12.0, 57.8), tile_range=TileRange(1, 0, 1, 0, 0)
    )
    report = verify_dataset(tmp_path / "missing_ds", plan, "png", Settings(resolution=16))
    assert not report.ok
    assert not report.bounds_ok
    assert any("bounds.txt is missing" in issue for issue in report.issues)
    assert any("zoom folder is missing" in issue for issue in report.issues)
    assert report.missing and report.tiles
    assert Path(report.dataset_dir) == tmp_path / "missing_ds"
