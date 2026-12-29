"""Offscreen Qt widget tests: verify table (KI-13/14), TaskController, map canvas, profile hover."""

from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.config.settings import Settings  # noqa: E402
from heightpipe.core.models import Bounds, ProgressEvent  # noqa: E402
from heightpipe.gui.pages.verify_page import VerifyPage  # noqa: E402
from heightpipe.gui.state import WizardState  # noqa: E402
from heightpipe.gui.workers import TaskController, WorkerOutcome  # noqa: E402
from heightpipe.pipeline.planning import build_tile_plan  # noqa: E402
from heightpipe.pipeline.preview_stage import build_preview_model  # noqa: E402
from heightpipe.pipeline.source_footprint import SourceFootprint  # noqa: E402
from heightpipe.pipeline.verify_checks import VerifyReport  # noqa: E402
from heightpipe.pipeline.verify_tiles import TileVerifyResult  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _mouse_event(kind: QEvent.Type, x: float, y: float, button, buttons) -> QMouseEvent:
    pos = QPointF(x, y)
    return QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)


# --------------------------------------------------------------------------- verify page


def _report_with_tiles(tiles: list[TileVerifyResult]) -> VerifyReport:
    ok = all(tile.status == "ok" for tile in tiles)
    return VerifyReport(
        ok=ok,
        dataset_dir=Path("out/demo"),
        zoom=16,
        format_name="png",
        expected_tiles=len(tiles),
        actual_tiles=sum(1 for tile in tiles if tile.status == "ok"),
        bounds_ok=True,
        bounds_text="minX: 11.8, minZ: 57.7, maxX: 12.0, maxZ: 57.8",
        tiles=tiles,
        issues=[] if ok else ["issues"],
    )


def _large_report(count: int = 5500) -> VerifyReport:
    tiles = [
        TileVerifyResult(
            rel=f"16/{34000 + index // 40}/{19000 + index % 40}.png",
            x=34000 + index // 40,
            y=19000 + index % 40,
            status="ok",
            total_pixels=65536,
            nodata_pixels=2000,
            min_elevation=10.0,
            max_elevation=20.0,
            source_max_error=0.0039,
        )
        for index in range(count)
    ]
    return _report_with_tiles(tiles)


def test_verify_page_repeated_report_refresh_is_fast(qapp):
    """KI-14 regression: refilling the 5500-row table must not freeze the GUI thread."""
    page = VerifyPage(WizardState(settings=Settings()))
    page.resize(980, 860)
    page.show()
    qapp.processEvents()
    report = _large_report()
    try:
        for _round in range(3):
            started = time.perf_counter()
            page._show_report(report)  # noqa: SLF001
            qapp.processEvents()
            elapsed = time.perf_counter() - started
            assert elapsed < 3.0, f"verify table refresh took {elapsed:.2f}s"
            assert page.table_model.rowCount() == 5500
        assert page.table_model.text_at(0, 1) == "OK"
        assert not page.controller.is_running
    finally:
        page.close()


def test_verify_page_sorting_and_ok_filter(qapp):
    page = VerifyPage(WizardState(settings=Settings()))
    page.resize(900, 700)
    page.show()
    qapp.processEvents()
    tiles = [
        TileVerifyResult(
            "16/1/0.png",
            1,
            0,
            "ok",
            total_pixels=10,
            nodata_pixels=0,
            min_elevation=1.0,
            max_elevation=2.0,
            source_max_error=0.01,
        ),
        TileVerifyResult("16/2/0.png", 2, 0, "corrupt", reason="bad png"),
        TileVerifyResult("16/3/0.png", 3, 0, "missing", reason="expected tile is missing"),
    ]
    report = _report_with_tiles(tiles)
    try:
        page._show_report(report)  # noqa: SLF001 - issues exist -> filter defaults to issues
        page.filter_combo.setCurrentIndex(page.filter_combo.findData("all"))
        qapp.processEvents()
        # Default sort is status ascending: OK tiles first, issues last.
        assert [row.status for row in page._displayed_rows] == ["ok", "corrupt", "missing"]
        assert page.table_model.text_at(0, 1) == "OK"
        # Clicking the Status header once toggles to descending (issues first).
        page._on_header_clicked(1)  # noqa: SLF001
        assert page._displayed_rows[0].status in ("corrupt", "missing")
        assert page._displayed_rows[-1].status == "ok"
        assert page.table_model.text_at(page.table_model.rowCount() - 1, 1) == "OK"
        page._on_header_clicked(1)  # noqa: SLF001 - back to ascending
        assert page._displayed_rows[0].status == "ok"
        # Filtering to OK tiles only.
        page.filter_combo.setCurrentIndex(page.filter_combo.findData("ok"))
        qapp.processEvents()
        assert page.table_model.rowCount() == 1
        assert page.table_model.text_at(0, 0) == "16/1/0.png"
        assert "Showing 1 of 3" in page.count_label.text()
        # Clicking another column header (Tile) switches the sort column.
        page.filter_combo.setCurrentIndex(page.filter_combo.findData("all"))
        page._on_header_clicked(0)  # noqa: SLF001
        assert page._sort_column == "rel" and not page._sort_descending
        assert [row.rel for row in page._displayed_rows] == [
            "16/1/0.png",
            "16/2/0.png",
            "16/3/0.png",
        ]
    finally:
        page.close()


# --------------------------------------------------------------------------- TaskController


def _pump_until(qapp, predicate, timeout_s: float = 10.0) -> bool:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    qapp.processEvents()
    return predicate()


def test_task_controller_repeated_runs_finish_without_blocking(qapp):
    controller = TaskController()
    finished: list[WorkerOutcome] = []
    progress: list[ProgressEvent] = []
    controller.progress.connect(progress.append)
    controller.finished.connect(finished.append)

    def task(report, cancel):
        report(ProgressEvent(stage="verify", done=1, total=2, message="working"))
        report(ProgressEvent(stage="verify", done=2, total=2, message="done"))
        return WorkerOutcome(kind="test", ok=True, payload={"summary": {"ok": True}})

    started = time.perf_counter()
    for round_index in range(3):
        assert not controller.is_running
        controller.start(task, "test")
        target = round_index + 1
        assert _pump_until(qapp, lambda n=target: len(finished) == n)
        assert not controller.is_running
        assert finished[-1].ok and finished[-1].kind == "test"
    assert time.perf_counter() - started < 5.0
    assert len(progress) == 6
    assert [event.message for event in progress[:2]] == ["working", "done"]


def test_task_controller_rejects_overlap_and_honours_cancel(qapp):
    controller = TaskController()
    outcomes: list[WorkerOutcome] = []
    controller.finished.connect(outcomes.append)

    def slow_task(report, cancel):
        deadline = time.perf_counter() + 5.0
        while not cancel.is_cancelled and time.perf_counter() < deadline:
            time.sleep(0.005)
        if cancel.is_cancelled:
            return WorkerOutcome(kind="slow", ok=False, cancelled=True, error="cancelled")
        return WorkerOutcome(kind="slow", ok=True)

    controller.start(slow_task, "slow")
    with pytest.raises(RuntimeError):
        controller.start(slow_task, "slow")
    assert _pump_until(qapp, lambda: True, timeout_s=0.01)
    controller.cancel()
    assert _pump_until(qapp, lambda: len(outcomes) == 1)
    assert outcomes[0].cancelled and not controller.is_running


# --------------------------------------------------------------------------- settings / run page


def test_settings_dialog_roundtrip_verify_mode_basemap_and_lidar_config(
    qapp, tmp_path, monkeypatch
):
    from heightpipe.config.settings import load
    from heightpipe.gui.settings_dialog import SettingsDialog

    monkeypatch.setenv("HEIGHTPIPE_CONFIG_DIR", str(tmp_path / "cfg"))
    lidar_config = {"engine": "laspy", "selection_text": "2", "scene": "SLOPE"}
    initial = Settings(
        output_format="qet1",
        show_advanced_qet1=True,
        verify_mode="fast",
        basemap_enabled=False,
        lidar_config=lidar_config,
    )
    dialog = SettingsDialog(initial)
    try:
        assert dialog.advanced_check.isChecked()
        assert dialog.format_combo.currentData() == "qet1"
        assert dialog.scale_spin.isVisible() or not dialog.isVisible()
        assert dialog.verify_combo.currentData() == "fast"
        assert not dialog.basemap_check.isChecked()
        assert "Tile precision is unchanged" in dialog.zstd_hint.text()
        assert "zstd level 1" in dialog.zstd_hint.toolTip()
        assert "Full compares each tile" in dialog.verify_hint.text()
        assert "Slowest" not in dialog.verify_hint.text()
        assert "bounds.txt" in dialog.verify_combo.toolTip()
        dialog.verify_combo.setCurrentIndex(dialog.verify_combo.findData("skip"))
        dialog.basemap_check.setChecked(True)
        dialog.tile_url_edit.setText("https://tiles.example.org/{z}/{x}/{y}.png")
        dialog.attribution_edit.setText("© Example Maps")
        dialog.attribution_url_edit.setText("https://example.org/copyright")
        dialog.issue_url_edit.setText("https://example.org/issues")
        dialog._accept()  # noqa: SLF001
        result = dialog.result_settings
        assert result is not None
        assert result.output_format == "qet1" and result.show_advanced_qet1 is True
        assert result.verify_mode == "skip" and result.basemap_enabled is True
        assert result.basemap_tile_url == "https://tiles.example.org/{z}/{x}/{y}.png"
        assert result.basemap_attribution == "© Example Maps"
        assert result.basemap_attribution_url == "https://example.org/copyright"
        assert result.basemap_issue_url == "https://example.org/issues"
        assert result.lidar_config == lidar_config
        saved = load(tmp_path / "cfg" / "settings.json")
        assert saved.verify_mode == "skip" and saved.basemap_enabled is True
        assert saved.basemap_tile_url == result.basemap_tile_url
        assert saved.basemap_attribution == "© Example Maps"
        assert saved.basemap_issue_url == "https://example.org/issues"
    finally:
        dialog.close()


def test_run_page_verify_mode_combo_updates_settings(qapp):
    from heightpipe.gui.pages.run_page import RunPage

    state = WizardState(settings=Settings())
    page = RunPage(state)
    try:
        page.refresh()
        assert page.verify_mode_combo.currentData() == "full"
        page.verify_mode_combo.setCurrentIndex(page.verify_mode_combo.findData("skip"))
        assert state.settings.verify_mode == "skip"
        assert "no automatic verification" in page.verify_mode_hint.text().lower()
        page.verify_mode_combo.setCurrentIndex(page.verify_mode_combo.findData("fast"))
        assert state.settings.verify_mode == "fast"
        assert "source" in page.verify_mode_hint.text().lower()
    finally:
        page.close()


# --------------------------------------------------------------------------- map + profile


def test_map_view_fit_click_zoom_pan_and_basemap(qapp, tmp_path):
    from PIL import Image

    from heightpipe.gui import basemap
    from heightpipe.gui.widgets.basemap_store import BasemapTileStore
    from heightpipe.gui.widgets.map_view import FootprintView, MapView

    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    plan = build_tile_plan(bounds, 4)
    model = build_preview_model(tmp_path / "ds", plan, "png")
    footprint = SourceFootprint(
        label="dem.tif", path=tmp_path / "dem.tif", bounds=bounds, kind="raster", epsg=4326
    )
    view = MapView()
    view.resize(640, 260)
    view.show()
    view.set_model(model, footprints=(footprint,), planned=True)
    qapp.processEvents()
    assert view.is_fit_mode()
    clicked: list[tuple[int, int]] = []
    view.tileClicked.connect(lambda x, y: clicked.append((x, y)))
    tr = plan.tile_range
    cell_world = ((tr.min_x + 0.5) / 2**plan.zoom, (tr.min_y + 0.5) / 2**plan.zoom)
    screen = view.transform.world_to_screen(*cell_world)
    view._on_click(QPointF(*screen))  # noqa: SLF001
    assert clicked and clicked[0] == (tr.min_x, tr.min_y)

    # Wheel zoom leaves fit mode; drag pans instead of clicking.
    wheel = QWheelEvent(
        QPointF(*screen),
        QPointF(*screen),
        QPoint(0, 0),
        QPoint(0, 120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    view.wheelEvent(wheel)
    assert not view.is_fit_mode()
    centre_before = (view.transform.center_x, view.transform.center_y)
    view.mousePressEvent(
        _mouse_event(
            QEvent.Type.MouseButtonPress,
            200.0,
            100.0,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
        )
    )
    view.mouseMoveEvent(
        _mouse_event(
            QEvent.Type.MouseMove,
            240.0,
            120.0,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
        )
    )
    view.mouseReleaseEvent(
        _mouse_event(
            QEvent.Type.MouseButtonRelease,
            240.0,
            120.0,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
        )
    )
    assert (view.transform.center_x, view.transform.center_y) != centre_before
    view.fit_view()
    assert view.is_fit_mode()

    # Offline basemap store: serves a cached tile from disk, never fetches when disabled.
    tile_path = basemap.cache_path(tmp_path / "cache", 1, 0, 0)
    tile_path.parent.mkdir(parents=True)
    Image.new("RGB", (256, 256), (12, 34, 56)).save(tile_path, format="PNG")
    store = BasemapTileStore(tmp_path / "cache", online=False)
    assert not store.online
    cached = store.pixmap(1, 0, 0)
    assert cached is not None and cached.width() == 256
    assert store.pixmap(1, 1, 0) is None
    view.set_basemap(True, store)
    view.grab()
    view.set_basemap(False)
    view.grab()
    view.close()

    footprint_view = FootprintView()
    footprint_view.resize(500, 190)
    footprint_view.show()
    footprint_view.set_footprints([footprint])
    qapp.processEvents()
    assert not footprint_view.grab().isNull()
    footprint_view.set_footprints([])
    assert not footprint_view.grab().isNull()
    footprint_view.close()


def test_profile_chart_hover_sync_and_tile_marker(qapp):
    from heightpipe.gui.widgets.profile_chart import ProfileChart
    from heightpipe.gui.widgets.tile_view import TileView
    from heightpipe.preview.profile import sample_profile

    elev = np.arange(16.0).reshape(4, 4)
    profile = sample_profile(elev, start=(0.0, 1.0), end=(3.0, 1.0), cell_size=2.0)
    chart = ProfileChart()
    chart.resize(640, 220)
    chart.show()
    qapp.processEvents()
    events: list[object] = []
    chart.hovered.connect(events.append)
    chart.set_series([("Elevation", profile, "#1f5f99")])
    plot = chart._plot_rect()  # noqa: SLF001
    x = plot.left() + plot.width() * 0.5
    y = plot.center().y()
    chart.mouseMoveEvent(
        _mouse_event(QEvent.Type.MouseMove, x, y, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton)
    )
    qapp.processEvents()
    assert events and events[-1] is not None
    assert abs(float(events[-1]) - profile.length_m / 2.0) < 0.2
    assert chart.hover_distance is not None
    assert not chart.grab().isNull()
    chart.leaveEvent(QEvent(QEvent.Type.Leave))
    assert events[-1] is None
    chart.clear()
    chart.close()

    tile_view = TileView()
    tile_view.resize(300, 260)
    tile_view.set_array(elev, np.zeros((4, 4), dtype=bool), cell_size=2.0)
    tile_view.set_hover_point((1.5, 2.5))
    assert not tile_view.grab().isNull()
    tile_view.set_hover_point(None)
    assert not tile_view.grab().isNull()
    tile_view.close()


# --------------------------------------------------------------------------- Stage 1 inspect page


def _inspection_3200(tmp_path: Path):
    from heightpipe.geo.inspect import DatasetInspection, RasterInfo
    from heightpipe.pipeline.inspect_stage import InputInspection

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
        for index in range(3200)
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
    return InputInspection(
        source_dir=tmp_path, raster=dataset, lidar=None, footprints=(), footprints_ready=True
    )


def test_inspect_page_large_outcome_is_capped_fast_and_fixed_width(qapp, tmp_path):
    from PySide6.QtWidgets import QHeaderView

    from heightpipe.gui.pages.inspect_page import InspectPage

    inspection = _inspection_3200(tmp_path)
    page = InspectPage(WizardState())
    page.resize(900, 700)
    started = time.perf_counter()
    page._on_outcome(  # noqa: SLF001
        WorkerOutcome(
            kind="inspect",
            ok=True,
            payload={"inspection": inspection, "summary": inspection.to_summary_dict()},
        )
    )
    elapsed = time.perf_counter() - started
    qapp.processEvents()
    try:
        assert elapsed < 0.75, f"outcome handling took {elapsed:.3f}s"
        assert page.files_table.rowCount() == 201
        assert page.files_table.item(200, 0).text() == "… and 3000 more files"
        header = page.files_table.horizontalHeader()
        assert header.sectionResizeMode(2) == QHeaderView.ResizeMode.Fixed
        assert page.files_table.columnWidth(2) == 210
        assert page.files_table.rowCount() < 1 + 3200
    finally:
        page.close()


def test_inspect_page_3200_rows_keeps_gui_heartbeat_under_250ms(qapp, tmp_path):
    from heightpipe.gui.pages.inspect_page import InspectPage

    inspection = _inspection_3200(tmp_path)
    page = InspectPage(WizardState())
    page.resize(900, 700)
    page.show()
    qapp.processEvents()
    beat = {"last": time.perf_counter(), "gaps": []}
    timer = QTimer(page)
    timer.setInterval(5)

    def tick() -> None:
        now = time.perf_counter()
        beat["gaps"].append(now - beat["last"])
        beat["last"] = now

    timer.timeout.connect(tick)
    timer.start()
    try:
        for _ in range(5):
            qapp.processEvents()
            time.sleep(0.01)
        page._on_outcome(  # noqa: SLF001
            WorkerOutcome(
                kind="inspect",
                ok=True,
                payload={"inspection": inspection, "summary": inspection.to_summary_dict()},
            )
        )
        for _ in range(10):
            qapp.processEvents()
            time.sleep(0.005)
        assert beat["gaps"], "heartbeat timer never fired"
        assert max(beat["gaps"]) < 0.25, f"max GUI heartbeat gap {max(beat['gaps']):.3f}s"
        assert page.files_table.rowCount() == 201
    finally:
        timer.stop()
        page.close()


def test_inspect_page_progress_never_100_before_outcome_and_cancel_re_enables(
    qapp, tmp_path, monkeypatch
):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QMessageBox

    from heightpipe.gui.pages.inspect_page import InspectPage

    state = WizardState()
    state.inspection = _inspection_3200(tmp_path)
    page = InspectPage(state)
    page.progress_bar.setValue(0)
    page._on_progress(ProgressEvent("lidar", 10, 10, "rasterized x.las"))  # noqa: SLF001
    assert page.progress_bar.value() == 0
    page._on_progress(ProgressEvent("prepare", 100, 100, "prepare complete"))  # noqa: SLF001
    assert page.progress_bar.value() == 99

    bounds = SimpleNamespace(format_bounds_txt=lambda: "minX: 1.0, minZ: 2.0, maxX: 3.0, maxZ: 4.0")
    prepared = SimpleNamespace(
        bounds=bounds,
        suggested_zoom=14,
        resolution_m=1.0,
        elevation=None,
        fixes={},
        lidar_rasters=(),
        lidar_files=(),
        warnings=(),
        work_dir=tmp_path / "work",
        zoom=14,
    )
    page._handle_prepare_outcome(  # noqa: SLF001
        WorkerOutcome(kind="prepare", ok=True, payload={"result": prepared})
    )
    assert page.progress_bar.value() == 100

    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: None)
    page._set_busy(True)  # noqa: SLF001
    assert not page.cancel_button.isHidden() and page.cancel_button.isEnabled()
    page._cancel_task()  # noqa: SLF001
    page._on_outcome(  # noqa: SLF001
        WorkerOutcome(kind="prepare", ok=False, cancelled=True, error="cancelled")
    )
    assert not page._busy  # noqa: SLF001
    assert page.cancel_button.isHidden()
    assert page.prepare_button.isEnabled()
    page.close()


def test_inspect_page_cancel_stops_running_task(qapp, tmp_path):
    from heightpipe.gui.pages.inspect_page import InspectPage

    state = WizardState()
    state.inspection = _inspection_3200(tmp_path)
    page = InspectPage(state)
    outcomes: list[WorkerOutcome] = []
    page.controller.finished.connect(outcomes.append)

    def slow_task(report, cancel):
        deadline = time.perf_counter() + 5.0
        while not cancel.is_cancelled and time.perf_counter() < deadline:
            report(ProgressEvent("prepare", 1, 100, "working copy 1/100: a.tif"))
            time.sleep(0.01)
        return WorkerOutcome(kind="prepare", ok=False, cancelled=True, error="cancelled")

    page._set_busy(True)  # noqa: SLF001
    page.controller.start(slow_task, "prepare")
    assert _pump_until(qapp, lambda: page.progress_bar.value() > 0)
    started = time.perf_counter()
    page._cancel_task()  # noqa: SLF001
    assert _pump_until(qapp, lambda: len(outcomes) == 1, timeout_s=2.0)
    assert time.perf_counter() - started < 2.0
    qapp.processEvents()
    assert outcomes[0].cancelled and not page._busy  # noqa: SLF001
    page.close()


def test_task_controller_watchdog_delivers_error_once_when_thread_ends(qapp, monkeypatch):
    import heightpipe.gui.workers as workers_mod

    outcome = WorkerOutcome(kind="x", ok=True)
    monkeypatch.setattr(workers_mod._TaskWorker, "run", lambda self: None)
    controller = TaskController()
    outcomes: list[WorkerOutcome] = []
    controller.finished.connect(outcomes.append)
    controller.start(lambda report, cancel: outcome, "prepare")
    assert controller._thread is not None  # noqa: SLF001
    controller._thread.quit()  # noqa: SLF001 - worker ends without emitting finished
    assert _pump_until(qapp, lambda: len(outcomes) == 1)
    assert outcomes[0].ok is False and outcomes[0].kind == "prepare"
    assert "without delivering a result" in (outcomes[0].error or "")
    assert not controller.is_running
    # Late/duplicate completion calls must not deliver a second outcome.
    controller._on_finished(outcome)  # noqa: SLF001
    qapp.processEvents()
    assert len(outcomes) == 1


def test_run_page_preflight_confirmation_no_aborts_start(qapp, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QMessageBox

    import heightpipe.gui.pages.run_page as run_page_mod
    from heightpipe.core.models import Bounds
    from heightpipe.gui.pages.run_page import RunPage

    state = WizardState(settings=Settings(basemap_enabled=False))
    state.source_dir = tmp_path / "src"
    state.output_root = tmp_path / "out"
    state.name = "Demo"
    state.zoom = 14
    state.prepared = SimpleNamespace(bounds=Bounds(11.0, 57.0, 11.2, 57.1), zoom=14)
    page = RunPage(state)
    report = SimpleNamespace(
        needs_force=True,
        summary_text=lambda: "preflight estimate: huge",
        reasons=lambda: ["too many tiles"],
    )
    monkeypatch.setattr(run_page_mod, "check_plan_preflight", lambda *args, **kwargs: report)
    asked = []
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda *args, **kwargs: (asked.append(True), QMessageBox.StandardButton.No)[1],
    )
    page._start(resume=False)  # noqa: SLF001
    assert asked == [True]
    assert not page.controller.is_running
    page.close()
