"""Qt-free GUI controller tests: preview map helpers, verify browser, LiDAR request helpers."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from heightpipe.config.settings import Settings
from heightpipe.core.events import CancelToken
from heightpipe.core.models import Bounds, TileRange
from heightpipe.formats.registry import get_format
from heightpipe.gui.controllers.lidar_controller import (
    aggregated_histogram_rows,
    checked_codes_from_text,
    format_tuning_summary,
    make_tuning_request,
    selection_text_from_codes,
    tuning_task,
)
from heightpipe.gui.controllers.preview_controller import (
    default_preview_tile,
    format_entry_details,
    format_preview_summary,
    format_tile_details,
)
from heightpipe.gui.controllers.verify_controller import (
    VerifyJob,
    bounds_display_text,
    build_browser_rows,
    filter_browser_rows,
    format_browser_count,
    format_detail_note,
    format_report_summary,
    ok_tile_count,
    report_stats,
    sort_browser_rows,
    verify_inputs_from_state,
    verify_task,
)
from heightpipe.gui.state import WizardState
from heightpipe.lidar.classification import ClassificationHistogram
from heightpipe.lidar.discover import LidarDiscovery, LidarInfo
from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.preview_stage import build_preview_model
from heightpipe.pipeline.verify_stage import VerifyReport
from heightpipe.pipeline.verify_tiles import TileVerifyResult
from heightpipe.preview.tiles import load_tile
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.state import fresh_state, save_state, state_path


def _plan() -> TilePlan:
    return TilePlan(
        zoom=1,
        bounds=Bounds(11.8, 57.7, 12.0, 57.8),
        tile_range=TileRange(1, 0, 1, 0, 0),
    )


def test_preview_controller_summarizes_statuses_and_overflow():
    model = SimpleNamespace(
        dataset_dir=Path("out/demo"),
        format_name="qet1",
        zoom=1,
        total_tiles=2,
        ground_resolution_m=2.5,
        bounds_text="minX: 1, minZ: 2, maxX: 3, maxZ: 4",
        counts={"ready": 0, "empty": 0, "overflow": 1, "failed": 0, "missing": 0},
        unexpected_count=0,
        entries=[
            SimpleNamespace(
                x=0,
                y=0,
                status="overflow",
                label="overflow (rejected)",
                reason="too high",
                elevation_range=(9000.0, 9500.0),
                min_elevation=9000.0,
                max_elevation=9500.0,
                path=None,
            ),
            SimpleNamespace(
                x=0,
                y=1,
                status="ready",
                label="ready",
                reason="",
                elevation_range=None,
                min_elevation=None,
                max_elevation=None,
                path=Path("tile.png"),
            ),
        ],
    )
    model.entries_by_status = lambda *statuses: [
        entry for entry in model.entries if entry.status in statuses
    ]
    assert default_preview_tile(model) == (0, 1)
    only_overflow = SimpleNamespace(**{**model.__dict__, "entries": [model.entries[0]]})
    only_overflow.entries_by_status = lambda *statuses: [
        entry for entry in only_overflow.entries if entry.status in statuses
    ]
    assert default_preview_tile(only_overflow) == (0, 0)
    text = format_preview_summary(model)
    assert "Format: QET1" in text and "Ground resolution: 2.500" in text
    assert "overflow rejected: 1" in text and "9000.00..9500.00 m" in text
    assert "Bounds (WGS84): minX: 1" in text
    detail = format_entry_details(model.entries[0])
    assert "overflow (rejected)" in detail and "Elevation range: 9000.000..9500.000 m" in detail
    assert "not written" in detail


def test_preview_controller_uses_real_preview_model_and_tile_details(tmp_path):
    plan = _plan()
    ds = tmp_path / "demo"
    settings = Settings(resolution=8)
    elev = np.arange(64, dtype=np.float64).reshape(8, 8)
    nodata = np.zeros((8, 8), dtype=bool)
    nodata[0, 0] = True
    get_format("png").encode(elev, nodata, ds / "1" / "0" / "0.png", settings)
    state = fresh_state(1, "png", 4, 8, 1)
    save_state(state_path(ds), state)
    model = build_preview_model(ds, plan, "png")
    assert default_preview_tile(model) == (0, 0)
    summary = format_preview_summary(model)
    assert "Tiles on disk: 1" in summary and "Planned tiles: 2" in summary
    assert "missing: 1" in summary
    tile = load_tile(ds / "1" / "0" / "0.png")
    details = format_tile_details(tile)
    assert "PNG" in details and "8×8" in details and "NoData 1/64" in details
    assert "1/256 m" in details


def _report() -> VerifyReport:
    tiles = [
        TileVerifyResult(
            "1/0/0.png",
            0,
            0,
            "ok",
            nodata_pixels=25,
            total_pixels=100,
            min_elevation=1.0,
            max_elevation=2.0,
            source_max_error=0.003,
        ),
        TileVerifyResult(
            "1/1/0.png",
            1,
            0,
            "ok",
            nodata_pixels=20,
            total_pixels=100,
            min_elevation=1.5,
            max_elevation=3.0,
            source_max_error=0.002,
        ),
        TileVerifyResult(
            "1/2/0.png",
            2,
            0,
            "ok",
            nodata_pixels=30,
            total_pixels=100,
            min_elevation=0.5,
            max_elevation=3.5,
            source_max_error=0.120,
        ),
        TileVerifyResult("1/3/0.png", 3, 0, "corrupt", reason="bad png"),
        TileVerifyResult("1/4/0.png", 4, 0, "missing", reason="expected tile is missing"),
        TileVerifyResult("1/5/0.png", 5, 0, "skipped_empty", reason="all-NoData tile skipped"),
        TileVerifyResult("1/6/0.png", 6, 0, "unexpected", reason="outside plan"),
    ]
    return VerifyReport(
        ok=False,
        dataset_dir=Path("out/Demo"),
        zoom=1,
        format_name="png",
        expected_tiles=5,
        actual_tiles=4,
        skipped_empty=1,
        missing=["1/4/0.png"],
        unexpected=["1/6/0.png"],
        corrupt=[{"path": "1/3/0.png", "reason": "bad png"}],
        bounds_ok=True,
        bounds_text="minX: 11.8, minZ: 57.7, maxX: 12.0, maxZ: 57.8",
        nodata_pixels=75,
        total_pixels=300,
        nodata_fraction=0.25,
        min_elevation=0.5,
        max_elevation=3.5,
        source_max_error=0.120,
        tiles=tiles,
        issues=["1 expected tile(s) are missing", "1 corrupt tile(s) failed decode"],
    )


def test_verify_controller_browser_rows_filters_and_summary():
    report = _report()
    rows = build_browser_rows(report)
    assert [row.status for row in rows[:4]] == ["corrupt", "missing", "unexpected", "ok"]
    assert rows[0].rel == "1/3/0.png" and rows[0].reason == "bad png"
    assert filter_browser_rows(rows, "issues") == rows[:3]
    assert [row.status for row in filter_browser_rows(rows, "corrupt")] == ["corrupt"]
    assert [row.rel for row in filter_browser_rows(rows, "missing")] == ["1/4/0.png"]
    assert [row.rel for row in filter_browser_rows(rows, "skipped_empty")] == ["1/5/0.png"]
    error_rows = filter_browser_rows(rows, "error")
    assert [row.rel for row in error_rows] == ["1/2/0.png"]
    assert filter_browser_rows(rows, "error", error_threshold=0.2) == []
    assert len(filter_browser_rows(rows, "all")) == 7
    summary = format_report_summary(report)
    assert (
        "Verification: FAILED" in summary and "Source round-trip max error: 0.120000 m" in summary
    )
    assert "Bounds: OK" in summary and "Empty / NoData area: 25.0%" in summary
    assert "1 corrupt tile(s)" in summary
    assert report_stats(report) == [
        ("3", "Tiles OK"),
        ("3", "Issues"),
        ("1", "Empty skipped"),
        ("25.0%", "NoData area"),
    ]
    assert bounds_display_text(report, _plan()) == report.bounds_text
    assert "Report detail: Issues only" in summary
    note = format_detail_note(report)
    assert "Verify report detail setting: Issues only" in note
    assert "Counted in the summary and map: 3 OK tiles" in note
    assert "Change it in Settings (Ctrl+,)" in note
    assert "Showing 0 stored report records" in format_browser_count(report, 0, 0)
    assert "3 OK tiles" in format_browser_count(report, 0, 0)
    assert "Showing 1 of 3 stored report records" in format_browser_count(report, 1, 3)
    assert bounds_display_text(
        VerifyReport(
            ok=True,
            dataset_dir=Path("x"),
            zoom=1,
            format_name="png",
            expected_tiles=0,
            actual_tiles=0,
        ),
        _plan(),
    ).startswith("minX: 11.8")


def test_verify_controller_ok_filter_and_sorting():
    report = _report()
    rows = build_browser_rows(report)
    assert [row.rel for row in filter_browser_rows(rows, "ok")] == [
        "1/0/0.png",
        "1/1/0.png",
        "1/2/0.png",
    ]
    assert ok_tile_count(report) == 3
    assert "OK 3" in format_report_summary(report)

    # Status ascending puts OK tiles first, then skipped-empty, then issues (stable order).
    ascending = sort_browser_rows(rows, "status")
    assert [row.status for row in ascending] == [
        "ok",
        "ok",
        "ok",
        "skipped_empty",
        "corrupt",
        "missing",
        "unexpected",
    ]
    descending = sort_browser_rows(rows, "status", descending=True)
    assert [row.status for row in descending][:3] == ["unexpected", "missing", "corrupt"]
    # Sorting by OK count / status is stable (equal keys keep the input order).
    assert [row.rel for row in sort_browser_rows(rows, "status")[:3]] == [
        "1/0/0.png",
        "1/1/0.png",
        "1/2/0.png",
    ]

    by_error = sort_browser_rows(rows, "source_error", descending=True)
    assert [row.source_max_error for row in by_error[:4]] == [0.12, 0.003, 0.002, None]
    assert [row.rel for row in by_error[3:]] == [
        "1/3/0.png",
        "1/4/0.png",
        "1/6/0.png",
        "1/5/0.png",
    ]
    by_tile = sort_browser_rows(rows, "rel")
    assert [row.rel for row in by_tile] == sorted(row.rel for row in rows)
    by_nodata = sort_browser_rows(rows, "nodata")
    assert by_nodata[3].status == "corrupt"  # missing numeric values always sort last
    assert by_nodata[-1].status == "skipped_empty"
    assert sort_browser_rows(rows, "unknown") == rows
    # Round-trip: descending then descending again reproduces ascending for non-null keys.
    assert [row.rel for row in sort_browser_rows(by_tile, "rel", descending=True)] == list(
        reversed([row.rel for row in by_tile])
    )


def test_verify_map_caption_does_not_double_count_skipped_empty():
    from heightpipe.gui.controllers.verify_map import verify_map_caption

    report = _report()
    caption = verify_map_caption(report)
    assert "skipped empty 1" in caption and "skipped empty 2" not in caption
    assert "OK 3" in caption and "corrupt 1" in caption and "missing 1" in caption
    assert "unexpected 1" in caption


def test_verify_controller_fallback_rows_and_task(tmp_path):
    legacy = VerifyReport(
        ok=False,
        dataset_dir=Path("x"),
        zoom=1,
        format_name="png",
        expected_tiles=1,
        actual_tiles=0,
        corrupt=[{"path": "a.png", "reason": "bad"}],
        missing=["b.png"],
    )
    rows = build_browser_rows(legacy)
    assert {(row.rel, row.status) for row in rows} == {("a.png", "corrupt"), ("b.png", "missing")}
    plan = _plan()
    job = VerifyJob(
        dataset_dir=tmp_path / "none", plan=plan, format_name="png", settings=Settings(resolution=8)
    )
    events = []
    outcome = verify_task(job, progress=events.append)
    assert outcome.kind == "verify" and outcome.ok is True
    assert outcome.payload["report"].ok is False
    assert any(event.stage == "verify" for event in events)
    token = CancelToken()
    token.cancel()
    cancelled = verify_task(job, cancel_token=token)
    assert cancelled.cancelled is True and cancelled.ok is False
    state = SimpleNamespace(
        prepared=SimpleNamespace(bounds=Bounds(11.8, 57.7, 12.0, 57.8), dem_vrt=Path("dem.vrt")),
        zoom=1,
        settings=Settings(resolution=8),
        last_run=None,
        dataset_dir=lambda: tmp_path / "out" / "Demo",
    )
    job2 = verify_inputs_from_state(state)
    assert job2 is not None and job2.plan.zoom == 1 and job2.source_path == Path("dem.vrt")
    state.last_run = SimpleNamespace(
        dataset_dir=tmp_path / "out2", plan=plan, tiling=SimpleNamespace(format_name="qet1")
    )
    state.prepared = None
    job3 = verify_inputs_from_state(state)
    assert job3 is not None and job3.format_name == "qet1" and job3.source_path is None
    state.last_run = None
    assert verify_inputs_from_state(state) is None


class _LidarFixture:
    def __init__(self, tmp_path: Path) -> None:
        self.path = tmp_path / "cloud.las"
        info = LidarInfo(
            path=self.path,
            point_count=10,
            min_x=500000.0,
            min_y=6500000.0,
            min_z=0.0,
            max_x=500010.0,
            max_y=6500010.0,
            max_z=20.0,
            epsg=25833,
            crs_present=True,
            wkt="PROJCS[]",
            point_format=3,
            version="1.2",
            file_size=100,
        )
        self.discovery = LidarDiscovery(
            source_dir=tmp_path,
            files=(info,),
            total_points=10,
            common_epsg=25833,
            crs_consistent=True,
            has_missing_crs=False,
            extent=(500000.0, 6500000.0, 500010.0, 6500010.0),
            min_z=0.0,
            max_z=20.0,
        )
        self.hist_a = ClassificationHistogram.from_array([2, 2, 5])
        self.hist_b = ClassificationHistogram.from_array([2, 6])
        self.inspection = InputInspection(
            source_dir=tmp_path,
            raster=None,
            lidar=self.discovery,
            histograms=((self.path, self.hist_a), (tmp_path / "b.las", self.hist_b)),
        )


def test_lidar_controller_histogram_selection_and_request(tmp_path):
    fixture = _LidarFixture(tmp_path)
    rows = aggregated_histogram_rows(fixture.inspection)
    assert [(row["code"], row["name"], row["count"]) for row in rows] == [
        (2, "ground", 3),
        (5, "high vegetation", 1),
        (6, "building", 1),
    ]
    assert rows[0]["fraction"] == pytest.approx(0.6)
    assert aggregated_histogram_rows(None) == []
    assert selection_text_from_codes([5, 2, 5]) == "2,5"
    assert checked_codes_from_text("1-3") == {1, 2, 3}
    assert checked_codes_from_text("2,5") == {2, 5}
    assert checked_codes_from_text("bad") == set()
    fixture.path.write_bytes(b"placeholder")
    request = make_tuning_request(
        source_path=fixture.path,
        selection_text="2,5",
        engine="laspy",
        scene="RELIEF",
        cloth_resolution=0.75,
        class_threshold=0.3,
        grid_step=0.5,
        cell_stat="avg",
        empty_fill="nearest",
        size_m=50.0,
        center=(500005.0, 6500005.0),
        epsg=25833,
    )
    assert request.selection.codes == (2, 5) and request.csf.scene == "RELIEF"
    assert request.size_m == 50.0 and request.center == (500005.0, 6500005.0)
    with pytest.raises(Exception, match="classification"):
        make_tuning_request(
            source_path=fixture.path,
            selection_text="bad",
            engine="laspy",
            scene="SLOPE",
            cloth_resolution=0.5,
            class_threshold=0.5,
            grid_step=1.0,
            cell_stat="min",
            empty_fill="nodata",
            size_m=50.0,
            center=None,
            epsg=None,
        )
    missing_request = replace(
        make_tuning_request(
            source_path=fixture.path,
            selection_text="2",
            engine="laspy",
            scene="SLOPE",
            cloth_resolution=0.5,
            class_threshold=0.5,
            grid_step=1.0,
            cell_stat="min",
            empty_fill="nodata",
            size_m=10.0,
            center=None,
            epsg=None,
        ),
        source_path=tmp_path / "missing.las",
    )
    outcome = tuning_task(missing_request)
    assert outcome.kind == "tuning" and outcome.ok is False and "does not exist" in outcome.error
    token = CancelToken()
    token.cancel()
    cancelled = tuning_task(missing_request, cancel_token=token)
    assert cancelled.cancelled is True and cancelled.ok is False


def test_lidar_controller_summary_and_wizard_lidar_config_persistence(tmp_path):
    before_grid = SimpleNamespace(value_range=lambda: (100.0, 130.5))
    after_grid = SimpleNamespace(value_range=lambda: (100.0, 101.5))
    result = SimpleNamespace(
        request=SimpleNamespace(engine="laspy"),
        area=SimpleNamespace(width=8.0, height=8.0, center=(5.0, 6.0)),
        sample_points=50,
        total_in_area=50,
        before=SimpleNamespace(filtered_points=50, grid=before_grid),
        after=SimpleNamespace(ok=True, filtered_points=20, grid=after_grid),
    )
    text = format_tuning_summary(result)
    assert "Sample area: 8×8 m" in text and "Before (all points): 50 points" in text
    assert "After (laspy): 20 points" in text and "100.00..101.50 m" in text
    failed = SimpleNamespace(**{**result.__dict__, "error": "tool missing"})
    failed.after = SimpleNamespace(ok=False, grid=None, error="tool missing")
    assert "failed: tool missing" in format_tuning_summary(failed)

    config = {
        "engine": "cloudcompare-csf",
        "selection_text": "2,5",
        "scene": "RELIEF",
        "cloth_resolution": 0.75,
        "class_threshold": 0.3,
        "grid_step": 0.5,
        "cell_stat": "avg",
        "empty_fill": "nearest",
    }
    state = WizardState(settings=Settings(lidar_config=config))
    assert state.lidar_engine == "cloudcompare-csf"
    assert state.lidar_selection_text == "2,5" and state.lidar_csf_scene == "RELIEF"
    assert state.lidar_csf_cloth_resolution == 0.75
    assert state.lidar_grid_step == 0.5 and state.lidar_cell_stat == "avg"
    state.inspection = SimpleNamespace(lidar=object())
    options = state.lidar_options()
    assert options is not None and options.csf.scene == "RELIEF"
    assert options.selection.codes == (2, 5)
    updated = state.accept_lidar_config({**config, "engine": "pdal-csf"})
    assert updated.lidar_config["engine"] == "pdal-csf"
    assert state.settings.lidar_config["engine"] == "pdal-csf"
    assert state.lidar_config_dict()["scene"] == "RELIEF"
