"""Non-GUI tests for the GUI worker bridge: request payloads, task outcomes, formatting."""

from pathlib import Path

from heightpipe.config.settings import Settings
from heightpipe.core.events import CancelToken
from heightpipe.core.models import Bounds, ProgressEvent
from heightpipe.geo.inspect import DatasetInspection, RasterInfo
from heightpipe.gui.state import WizardState
from heightpipe.gui.workers import (
    PrepareRequest,
    RunRequest,
    WorkerOutcome,
    eta_text,
    format_progress,
    inspect_task,
    overall_percent,
    prepare_bar_percent,
    prepare_task,
    progress_percent,
    run_task,
    stage_label,
)
from heightpipe.lidar.classification import ClassSelection
from heightpipe.lidar.options import LidarOptions, RasterizeParams
from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.prepare_stage import PrepareResult


def _sample_run_request(tmp_path: Path) -> RunRequest:
    lidar = LidarOptions(
        selection=ClassSelection.from_codes([2, 5]),
        raster=RasterizeParams(grid_step=0.5, cell_stat="avg"),
        engine="cloudcompare-csf",
        cloudcompare_filter_min=1.5,
        cloudcompare_filter_max=2.0,
    )
    return RunRequest(
        source_dir=tmp_path / "src",
        out_root=tmp_path / "out",
        work_dir=None,
        name="demo",
        settings=Settings(output_format="qet1", qet1_scale=10, zstd_level=5, workers=2),
        epsg=25833,
        nodata_value=-32767.0,
        feet_to_metres=True,
        zoom=14,
        lidar_options=lidar,
        resume=True,
    )


def test_run_request_payload_roundtrip(tmp_path):
    request = _sample_run_request(tmp_path)
    payload = request.to_payload()
    assert payload["kind"] == "run"
    assert payload["settings"]["output_format"] == "qet1"
    assert payload["lidar_options"]["selection"]["codes"] == [2, 5]
    assert payload["lidar_options"]["engine"] == "cloudcompare-csf"
    restored = RunRequest.from_payload(payload)
    assert restored == request
    assert restored.with_resume(False).resume is False
    assert restored.resume is True
    assert restored.resolved_work_dir() == (tmp_path / "out" / ".heightpipe" / "demo")
    explicit = RunRequest(
        source_dir=request.source_dir,
        out_root=request.out_root,
        work_dir=tmp_path / "work",
        name="demo",
        settings=request.settings,
    )
    assert explicit.resolved_work_dir() == tmp_path / "work"


def test_prepare_request_from_run_request_and_roundtrip(tmp_path):
    request = _sample_run_request(tmp_path)
    prep = request.prepare_request()
    assert isinstance(prep, PrepareRequest)
    assert prep.work_dir == request.resolved_work_dir()
    assert prep.zoom == 14 and prep.epsg == 25833
    assert prep.lidar_options == request.lidar_options
    payload = prep.to_payload()
    assert payload["kind"] == "prepare"
    assert PrepareRequest.from_payload(payload) == prep


def test_worker_outcome_summary_payload():
    outcome = WorkerOutcome(
        kind="run",
        ok=False,
        error="boom",
        payload={"result": object(), "summary": {"ok": False, "messages": ["boom"]}},
    )
    payload = outcome.to_payload()
    assert payload == {
        "kind": "run",
        "ok": False,
        "cancelled": False,
        "error": "boom",
        "summary": {"ok": False, "messages": ["boom"]},
    }
    assert "result" not in payload


def test_progress_helpers_and_weighting():
    event = ProgressEvent(stage="tile", done=50, total=100, message="tile 59342/27918")
    assert stage_label("tile") == "Tiling"
    assert stage_label("lidar") == "LiDAR"
    assert stage_label("custom_stage") == "Custom_Stage"
    assert progress_percent(event) == 50
    assert overall_percent(event) == 15 + 39
    assert overall_percent(ProgressEvent(stage="prepare", done=3, total=6, message="")) == 8
    assert overall_percent(ProgressEvent(stage="lidar", done=1, total=2, message="")) == 8
    assert overall_percent(ProgressEvent(stage="run", done=1, total=4, message="")) == 15
    assert overall_percent(ProgressEvent(stage="run", done=2, total=4, message="")) == 94
    assert overall_percent(ProgressEvent(stage="run", done=3, total=4, message="")) == 97
    assert overall_percent(ProgressEvent(stage="run", done=4, total=4, message="")) == 100
    assert overall_percent(ProgressEvent(stage="verify", done=0, total=4, message="")) == 93
    assert overall_percent(ProgressEvent(stage="verify", done=2, total=4, message="")) == 97
    assert overall_percent(ProgressEvent(stage="verify", done=4, total=4, message="")) == 100
    assert format_progress(event) == "Tiling 50% — tile x=59342, y=27918"
    assert (
        format_progress(ProgressEvent(stage="run", done=1, total=4, message="tile"))
        == "Run 25% — tile"
    )
    assert eta_text(10, 20, 5.0) == "5.0s"
    assert eta_text(0, 20, 5.0) == "--"
    assert eta_text(20, 20, 5.0) == "0s"


def test_inspect_task_reports_error_without_raising(tmp_path):
    outcome = inspect_task(tmp_path / "missing")
    assert outcome.kind == "inspect" and outcome.ok is False
    assert outcome.error is not None and "does not exist" in outcome.error
    assert outcome.payload == {}


def test_inspect_task_success_and_cancel(make_las, tmp_path):
    make_las(
        tmp_path / "cloud.las",
        [0.5, 1.5, 2.5],
        [0.5, 0.5, 0.5],
        [10.0, 11.0, 12.0],
        classification=[2, 2, 5],
    )
    outcome = inspect_task(tmp_path, with_histograms=True)
    assert outcome.ok is True and outcome.kind == "inspect"
    inspection = outcome.payload["inspection"]
    assert inspection.kind == "lidar" and inspection.lidar.total_points == 3
    assert inspection.histogram_for(tmp_path / "cloud.las").count(2) == 2
    assert outcome.payload["summary"]["kind"] == "lidar"
    token = CancelToken()
    token.cancel()
    cancelled = inspect_task(tmp_path, cancel_token=token)
    assert cancelled.ok is False and cancelled.cancelled is True


def test_prepare_and_run_tasks_turn_errors_into_outcomes(tmp_path):
    prep_request = PrepareRequest(
        source_dir=tmp_path / "missing", work_dir=tmp_path / "work", name="demo"
    )
    prep_outcome = prepare_task(prep_request)
    assert prep_outcome.kind == "prepare" and prep_outcome.ok is False
    assert "does not exist" in prep_outcome.error

    run_request = RunRequest(
        source_dir=tmp_path / "missing",
        out_root=tmp_path / "out",
        work_dir=None,
        name="demo",
        settings=Settings(),
    )
    run_outcome = run_task(run_request)
    assert run_outcome.kind == "run" and run_outcome.ok is False
    assert "does not exist" in run_outcome.error

    token = CancelToken()
    token.cancel()
    cancelled = run_task(run_request, cancel_token=token)
    assert cancelled.cancelled is True and cancelled.ok is False
    assert not (tmp_path / "out").exists()


def test_wizard_state_builds_requests(tmp_path):
    state = WizardState()
    state.source_dir = tmp_path / "src"
    state.output_root = tmp_path / "out"
    state.name = "demo"
    state.settings = Settings(workers=3)
    assert state.work_dir() == tmp_path / "out" / ".heightpipe" / "demo"
    assert state.dataset_dir() == tmp_path / "out" / "demo"
    assert state.lidar_options() is None
    state.lidar_selection_text = "2,5"
    state.lidar_grid_step = 0.5
    state.lidar_cell_stat = "avg"
    state.lidar_fill = "nearest"
    # lidar options are only built when an inspection with LiDAR is present
    state.inspection = type("Inspection", (), {"lidar": object()})()
    options = state.lidar_options()
    assert options is not None and options.selection.codes == (2, 5)
    assert options.raster.grid_step == 0.5 and options.raster.cell_stat == "avg"
    prep = state.prepare_request()
    assert prep.lidar_options == options and prep.zoom is None
    state.zoom = 13
    run = state.run_request(resume=True)
    assert run.zoom == 13 and run.resume is True and run.out_root == tmp_path / "out"
    assert run.lidar_options == options
    state.inspection = None
    state.prepared = object()
    state.zoom = 15
    state.invalidate_after_source_change()
    assert state.inspection is None and state.prepared is None and state.zoom is None


def test_prepare_bar_percent_never_reaches_100_from_live_progress():
    assert prepare_bar_percent(ProgressEvent("lidar", 1, 2, "rasterizing")) is None
    assert prepare_bar_percent(ProgressEvent("inspect", 1, 2, "inspecting")) is None
    assert prepare_bar_percent(ProgressEvent("prepare", 0, 10, "")) == 0
    assert prepare_bar_percent(ProgressEvent("prepare", 5, 10, "")) == 50
    assert prepare_bar_percent(ProgressEvent("prepare", 10, 10, "prepare complete")) == 99
    assert prepare_bar_percent(ProgressEvent("prepare", 99, 1, "")) == 99
    assert (
        format_progress(ProgressEvent("prepare", 10, 10, "prepare complete"))
        == "Prepare 100% — prepare complete"
    )


def _big_raster_inspection(tmp_path, count=3200):
    base = RasterInfo(
        path=tmp_path / "dem_0000.tif",
        driver="GTiff",
        width=2,
        height=2,
        bands=1,
        dtype="Float32",
        crs_present=True,
        epsg=4326,
        pixel_size_x=0.01,
        pixel_size_y=-0.01,
        flipped=False,
        nodata=-9999.0,
        min_value=1.0,
        max_value=2.0,
        extent=(11.0, 59.0, 11.1, 59.1),
    )
    files = tuple(
        RasterInfo(**{**base.__dict__, "path": tmp_path / f"dem_{index:04d}.tif"})
        for index in range(count)
    )
    dataset = DatasetInspection(
        source_dir=tmp_path,
        files=files,
        common_epsg=4326,
        crs_consistent=True,
        has_missing_crs=False,
        resolution=0.01,
        extent=(11.0, 59.0, 11.1, 59.1),
        min_value=1.0,
        max_value=2.0,
    )
    return InputInspection(source_dir=tmp_path, raster=dataset, lidar=None, footprints_ready=True)


def test_large_inspection_summary_is_lightweight(tmp_path):
    inspection = _big_raster_inspection(tmp_path)
    summary = inspection.to_summary_dict()
    assert summary["file_count"] == 3200
    assert summary["files_total"] == 3200 and summary["files_truncated"] is True
    assert len(summary["files"]) == 20
    assert summary["files"][0]["path"].endswith("dem_0000.tif")
    assert "lidar" not in summary


def test_large_prepare_summary_is_lightweight(tmp_path):
    class _RasterStub:
        def to_dict(self):
            return {"path": "x.tif"}

    rasters = tuple(_RasterStub() for _ in range(3200))
    result = PrepareResult(
        name="demo",
        source_dir=tmp_path / "src",
        work_dir=tmp_path / "work",
        dem_dir=tmp_path / "work" / "dem",
        org_vrt=tmp_path / "work" / "org.vrt",
        dem_vrt=tmp_path / "work" / "dem.vrt",
        dataset_json=tmp_path / "work" / "dataset.json",
        working_files=(tmp_path / "a.tif",),
        crs_epsg=4326,
        bounds=Bounds(11.0, 59.0, 11.1, 59.1),
        zoom=14,
        suggested_zoom=14,
        resolution_m=1.0,
        elevation=None,
        fixes={"flip": 1},
        warnings=tuple(f"w{index}" for index in range(50)),
        files=rasters,  # type: ignore[arg-type]
        lidar_files=(),
        lidar_rasters=(),
    )
    summary = result.to_summary_dict()
    assert summary["dataset_json"] == str(result.dataset_json)
    assert summary["files_total"] == 3200 and len(summary["files"]) == 20
    assert summary["working_files_total"] == 1
    assert len(summary["warnings"]) == 20 and summary["warnings_total"] == 50
    assert summary["summary_truncated"] is True
    assert len(result.to_dict()["files"]) == 3200


def test_run_request_force_flag_roundtrips(tmp_path):
    request = RunRequest(
        source_dir=tmp_path / "src",
        out_root=tmp_path / "out",
        work_dir=None,
        name="demo",
        settings=Settings(),
        force=True,
    )
    payload = request.to_payload()
    assert payload["force"] is True
    assert RunRequest.from_payload(payload) == request
    assert RunRequest.from_payload({**payload, "force": False}).force is False
