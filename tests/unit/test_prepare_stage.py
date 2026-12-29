"""Prepare-stage tests on synthetic rasters (fixes on copies, VRT, bounds, zoom, CLI)."""

import importlib.util
import json

import numpy as np
import pytest

from heightpipe import cli
from heightpipe.core.errors import CancelledError, GeoError, MissingCRSError
from heightpipe.core.events import CancelToken
from heightpipe.geo.inspect import inspect_raster
from heightpipe.geo.vrt import read_vrt_nodata
from heightpipe.pipeline.prepare_stage import PrepareResult, prepare_dataset
from heightpipe.util.jsonio import read_json

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("osgeo") is None,
    reason="GDAL Python bindings (osgeo) not installed",
)


def _grid_source(make_geotiff, tmp_path, *, epsg=4326, nodata=-9999.0, data=None):
    arr = np.arange(100, 200, dtype="float32").reshape(10, 10) if data is None else data
    return make_geotiff(
        tmp_path / "src" / "dem.tif",
        arr,
        epsg=epsg,
        nodata=nodata,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )


def test_prepare_happy_path_writes_work_set(make_geotiff, tmp_path):
    source = _grid_source(make_geotiff, tmp_path)
    before = source.read_bytes()
    work = tmp_path / "work"
    result = prepare_dataset(tmp_path / "src", work, name="demo")
    assert isinstance(result, PrepareResult)
    assert result.name == "demo"
    assert result.crs_epsg == 4326
    assert result.dem_vrt.is_file() and result.org_vrt.is_file()
    assert result.dataset_json == work.resolve() / "dataset.json"
    assert result.working_files == (source,)
    assert result.fixes == {"projection": 0, "flip": 0, "nodata": 0}
    assert result.warnings == ()
    assert source.read_bytes() == before
    assert list((tmp_path / "src").iterdir()) == [source]
    assert result.bounds.min_x == pytest.approx(11.8, abs=0.01)
    assert result.bounds.max_x == pytest.approx(11.9, abs=0.01)
    assert result.bounds.min_z == pytest.approx(57.7, abs=0.01)
    assert result.bounds.max_z == pytest.approx(57.8, abs=0.01)
    assert result.zoom == result.suggested_zoom
    assert 5 <= result.zoom <= 9
    assert result.resolution_m > 0
    assert result.elevation is not None
    assert (result.elevation.min_value, result.elevation.max_value) == (100, 199)
    assert read_vrt_nodata(result.dem_vrt) is not None
    payload = read_json(result.dataset_json)
    assert payload["name"] == "demo"
    assert payload["crs_epsg"] == 4326
    assert payload["bounds"] == result.bounds.as_dict()
    assert payload["zoom"] == result.zoom and payload["suggested_zoom"] == result.suggested_zoom
    assert payload["elevation"] == {"min_value": 100, "max_value": 199}
    assert len(payload["files"]) == 1
    assert result.to_stage_result().ok is True


def test_prepare_missing_crs_asks_for_epsg_then_fixes_copy(make_geotiff, tmp_path):
    source = _grid_source(make_geotiff, tmp_path, epsg=None)
    before = source.read_bytes()
    work = tmp_path / "work"
    with pytest.raises(MissingCRSError, match="no CRS found"):
        prepare_dataset(tmp_path / "src", work)
    assert not (work / "dataset.json").exists()
    result = prepare_dataset(tmp_path / "src", work, epsg=4326)
    assert result.crs_epsg == 4326
    assert result.fixes["projection"] == 1
    assert len(result.working_files) == 1
    fixed = result.working_files[0]
    assert fixed != source and fixed.is_file()
    assert "fixed" in fixed.parts
    assert inspect_raster(source, compute_stats=False).crs_present is False
    assert source.read_bytes() == before
    assert inspect_raster(fixed, compute_stats=False).epsg == 4326


def test_prepare_epsg_conflict_raises(make_geotiff, ramp, tmp_path):
    make_geotiff(tmp_path / "src" / "a.tif", ramp(2, 2), epsg=3857)
    make_geotiff(tmp_path / "src" / "b.tif", ramp(2, 2), epsg=4326)
    with pytest.raises(GeoError, match="conflicts with the requested EPSG"):
        prepare_dataset(tmp_path / "src", tmp_path / "work", epsg=4326)


def test_prepare_flipped_raster_is_corrected_on_copy(make_geotiff, tmp_path):
    arr = np.arange(100, 116, dtype="float32").reshape(4, 4)
    source = make_geotiff(
        tmp_path / "src" / "flip.tif",
        arr,
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, 0.01),
    )
    before = source.read_bytes()
    result = prepare_dataset(tmp_path / "src", tmp_path / "work")
    assert result.fixes["flip"] == 1
    assert source.read_bytes() == before
    assert inspect_raster(source, compute_stats=False).flipped is True
    fixed = result.working_files[0]
    assert fixed != source
    assert inspect_raster(fixed, compute_stats=False).flipped is False
    assert result.bounds.min_z == pytest.approx(57.8, abs=1e-3)
    assert result.bounds.max_z == pytest.approx(57.84, abs=1e-3)


def test_prepare_missing_nodata_warns_and_manual_value_fixes_copy(make_geotiff, tmp_path):
    source = _grid_source(make_geotiff, tmp_path, nodata=None)
    work = tmp_path / "work"
    result = prepare_dataset(tmp_path / "src", work)
    assert result.fixes["nodata"] == 0
    assert result.working_files == (source,)
    assert any("NoData is missing" in w for w in result.warnings)
    assert result.org_vrt.is_file()

    work2 = tmp_path / "work2"
    fixed_result = prepare_dataset(tmp_path / "src", work2, nodata_value=-9999.0)
    assert fixed_result.fixes["nodata"] == 1
    assert fixed_result.warnings == ()
    fixed = fixed_result.working_files[0]
    assert fixed != source
    assert inspect_raster(fixed, compute_stats=False).nodata == pytest.approx(-9999.0)
    assert read_vrt_nodata(fixed_result.org_vrt) == pytest.approx(-9999.0)


def test_prepare_feet_conversion_and_zoom_override(make_geotiff, tmp_path):
    data = np.array([[100.0, 200.0], [300.0, 400.0]], dtype="float32")
    arr = np.full((8, 8), 100.0, dtype="float32")
    arr[0, 0], arr[-1, -1] = data[0, 1], data[1, 1]
    _grid_source(make_geotiff, tmp_path, data=arr, nodata=-9999.0)
    result = prepare_dataset(tmp_path / "src", tmp_path / "work", feet_to_metres=True, zoom=4)
    assert result.zoom == 4
    assert result.suggested_zoom != 4
    assert result.elevation is not None
    assert result.elevation.min_value == 30
    assert result.elevation.max_value == 122


def test_prepare_rerun_resets_own_dem_but_refuses_foreign_folder(make_geotiff, tmp_path):
    _grid_source(make_geotiff, tmp_path)
    work = tmp_path / "work"
    first = prepare_dataset(tmp_path / "src", work, name="a")
    second = prepare_dataset(tmp_path / "src", work, name="b")
    assert first.dataset_json == second.dataset_json
    assert read_json(second.dataset_json)["name"] == "b"
    foreign_work = tmp_path / "foreign"
    (foreign_work / "dem").mkdir(parents=True)
    (foreign_work / "dem" / "user_file.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(GeoError, match="refusing to clear existing folder"):
        prepare_dataset(tmp_path / "src", foreign_work)
    assert (foreign_work / "dem" / "user_file.txt").is_file()


def test_prepare_emits_progress_and_honours_cancel(make_geotiff, tmp_path):
    _grid_source(make_geotiff, tmp_path)
    events = []
    result = prepare_dataset(tmp_path / "src", tmp_path / "work", progress=events.append)
    assert events[-1].stage == "prepare"
    assert events[-1].done == events[-1].total and events[-1].total > 6
    assert events[-1].message == "prepare complete"
    prepare_events = [event for event in events if event.stage == "prepare"]
    assert all(b.done >= a.done for a, b in zip(prepare_events, prepare_events[1:], strict=False))
    assert result.name == "src"

    token = CancelToken()
    token.cancel()
    cancel_work = tmp_path / "cancelled"
    with pytest.raises(CancelledError):
        prepare_dataset(tmp_path / "src", cancel_work, cancel_token=token)
    assert not cancel_work.exists()


def test_cli_inspect_and_prepare_json_and_human(make_geotiff, tmp_path, capsys):
    _grid_source(make_geotiff, tmp_path)
    source = str(tmp_path / "src")
    work = str(tmp_path / "work")

    assert cli.main(["inspect", "--source", source, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["file_count"] == 1 and payload["common_epsg"] == 4326

    assert cli.main(["inspect", "--source", source]) == 0
    human = capsys.readouterr().out
    assert "files: 1" in human and "crs: EPSG:4326" in human

    prepare_args = ["prepare", "--source", source, "--work", work, "--name", "demo", "--json"]
    assert cli.main(prepare_args) == 0
    prepared = json.loads(capsys.readouterr().out)
    assert prepared["name"] == "demo" and prepared["zoom"] == prepared["suggested_zoom"]

    assert cli.main(["prepare", "--source", source, "--work", work, "--name", "demo"]) == 0
    summary = capsys.readouterr().out
    assert "dataset: demo" in summary
    assert "bounds (WGS84): minX: 11.8" in summary
    assert "zoom:" in summary


def test_cli_reports_missing_crs_as_error(make_geotiff, tmp_path, capsys):
    _grid_source(make_geotiff, tmp_path, epsg=None)
    code = cli.main(["prepare", "--source", str(tmp_path / "src"), "--work", str(tmp_path / "w")])
    assert code == cli.EXIT_ERROR
    assert "no CRS found" in capsys.readouterr().err


def test_cli_inspect_reports_no_rasters(make_geotiff, tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    assert cli.main(["inspect", "--source", str(tmp_path / "empty")]) == cli.EXIT_ERROR
    assert "no raster files" in capsys.readouterr().err


def test_prepare_stage_result_to_dict_roundtrip(make_geotiff, tmp_path):
    _grid_source(make_geotiff, tmp_path)
    result = prepare_dataset(tmp_path / "src", tmp_path / "work")
    stage = result.to_stage_result()
    assert stage.stage == "prepare" and stage.ok is True
    assert stage.data == result.to_dict()
    assert stage.data["dem_vrt"] == str(result.dem_vrt)
