"""Offscreen Qt tests for KI-19/KI-23 map pane, KI-20 opacity/contrast, KI-21 large plans."""

from __future__ import annotations

import os
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.config import settings as settings_io  # noqa: E402
from heightpipe.config.settings import Settings  # noqa: E402
from heightpipe.core.models import Bounds  # noqa: E402
from heightpipe.gui.main_window import MainWindow  # noqa: E402
from heightpipe.gui.pages.verify_page import VerifyPage  # noqa: E402
from heightpipe.gui.state import WizardState  # noqa: E402
from heightpipe.gui.widgets.map_pane import MapPane  # noqa: E402
from heightpipe.gui.widgets.map_view import MapView  # noqa: E402
from heightpipe.pipeline.planning import build_tile_plan  # noqa: E402
from heightpipe.pipeline.preview_stage import (  # noqa: E402
    TileMapEntry,
    build_planned_map_model,
    build_status_map_model,
)
from heightpipe.pipeline.verify_checks import VerifyReport  # noqa: E402
from heightpipe.pipeline.verify_tiles import TileVerifyResult  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _prepared(bounds: Bounds, zoom: int = 10):
    return SimpleNamespace(
        bounds=bounds,
        resolution_m=2.0,
        suggested_zoom=zoom,
        zoom=zoom,
        dem_vrt=Path("dem.vrt"),
        name="Demo",
        source_dir=Path("."),
        work_dir=Path("."),
        dem_dir=Path("."),
        org_vrt=Path("org.vrt"),
        dataset_json=Path("dataset.json"),
        working_files=(),
        crs_epsg=4326,
        elevation=None,
        fixes={},
        warnings=(),
        files=(),
        lidar_files=(),
        lidar_rasters=(),
    )


def _viewport(width: int, height: int):
    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    zoom = 14
    plan = build_tile_plan(bounds, zoom)
    tiles = [
        TileVerifyResult(
            rel=f"{zoom}/{x}/{y}.png",
            x=x,
            y=y,
            status="ok" if (x + y) % 2 == 0 else "corrupt",
            reason="bad png" if (x + y) % 2 else "",
            total_pixels=10,
            nodata_pixels=0,
        )
        for x, y in plan.iter_tiles()
    ]
    report = VerifyReport(
        ok=False,
        dataset_dir=Path("out/Demo"),
        zoom=zoom,
        format_name="png",
        expected_tiles=len(tiles),
        actual_tiles=len(tiles),
        bounds_ok=True,
        bounds_text=bounds.format_bounds_txt(),
        tiles=tiles,
        issues=["1 corrupt tile(s) failed decode"],
    )
    state = WizardState(settings=Settings(basemap_enabled=False))
    state.name = "Demo"
    state.prepared = _prepared(bounds, zoom)
    state.zoom = zoom
    return state, report, plan


def test_main_window_map_pane_is_persistent_splitter_and_switches_views(qapp, tmp_path):
    win = MainWindow(settings=Settings(basemap_enabled=False))
    win.resize(1000, 900)
    win.show()
    qapp.processEvents()
    try:
        assert win.splitter.widget(0) is win.stack
        assert win.splitter.widget(1) is win.map_pane
        sizes = win.splitter.sizes()
        assert sizes[0] > sizes[1] > 0
        assert 0.33 <= sizes[1] / sum(sizes) <= 0.47
        assert win.map_pane.active_view() is None
        assert win.map_pane.stack.currentWidget() is win.map_pane.empty_widget
        # Source placeholder -> Inspect footprint map -> Zoom planned map -> Preview map.
        win._go_to(1)  # noqa: SLF001
        qapp.processEvents()
        assert win.map_pane.active_view() is win.inspect_page.footprint_view
        win._go_to(2)  # noqa: SLF001
        qapp.processEvents()
        assert win.map_pane.active_view() is win.zoom_page.map_view
        assert win.zoom_page.map_view.height() > 300
        assert win.zoom_page.map_view.maximumHeight() > 1000
        win._go_to(3)  # noqa: SLF001 - Run step has its own post-run map view
        qapp.processEvents()
        assert win.map_pane.active_view() is win.run_page.map_view
        assert win.map_pane.title_label.text() == "Tile map after run"
        win._go_to(4)  # noqa: SLF001
        qapp.processEvents()
        assert win.map_pane.active_view() is win.preview_page.map_view
        win._go_to(5)  # noqa: SLF001
        qapp.processEvents()
        assert win.map_pane.active_view() is win.verify_page.map_view
        # The LiDAR step is auto-skipped for pure rasters (6 visible steps here).
        assert len(win._visible_pages()) == 6  # noqa: SLF001
    finally:
        win.close()


def test_map_pane_toolbar_opacity_updates_views_and_emits(qapp):
    pane = MapPane()
    view = MapView()
    pane.register_view("preview", view)
    pane.show_view("preview", "Dataset map")
    events: list[int] = []
    pane.opacityChanged.connect(events.append)
    pane.set_opacity(25)
    assert pane.opacity_label.text() == "25%"
    assert view.basemap_opacity == pytest.approx(0.25)
    assert events == []
    pane.opacity_slider.setValue(40)
    assert events == [40]
    assert pane.opacity_label.text() == "40%"
    assert view.basemap_opacity == pytest.approx(0.4)
    view.set_basemap_opacity(2.0)
    assert view.basemap_opacity == 1.0
    view.set_basemap_opacity(-1.0)
    assert view.basemap_opacity == 0.0
    tile_events: list[int] = []
    pane.tileOpacityChanged.connect(tile_events.append)
    pane.set_tile_opacity(30)
    assert pane.tile_opacity_label.text() == "30%"
    assert view.tile_opacity == pytest.approx(0.3)
    assert tile_events == []
    pane.tile_opacity_slider.setValue(55)
    assert tile_events == [55]
    assert pane.tile_opacity_label.text() == "55%"
    assert view.tile_opacity == pytest.approx(0.55)
    assert view._cell_color("ready").alpha() == round(255 * 0.55)  # noqa: SLF001
    pane.close()


def test_main_window_persists_basemap_toggle_and_opacity(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv(settings_io.CONFIG_DIR_ENV, str(tmp_path / "cfg"))
    win = MainWindow(settings=Settings(basemap_enabled=False, basemap_opacity=0.65))
    try:
        win.map_pane.basemap_check.setChecked(True)
        win.map_pane.opacity_slider.setValue(30)
        win.map_pane.tile_opacity_slider.setValue(45)
        assert win.state.settings.basemap_enabled is True
        assert win.state.settings.basemap_opacity == pytest.approx(0.3)
        assert win.state.settings.tile_opacity == pytest.approx(0.45)
        win._save_settings()  # noqa: SLF001 - simulate debounce timer firing
        saved = settings_io.load(tmp_path / "cfg" / "settings.json")
        assert saved.basemap_enabled is True
        assert saved.basemap_opacity == pytest.approx(0.3)
        assert saved.tile_opacity == pytest.approx(0.45)
    finally:
        win.close()


def test_verify_page_map_linked_to_table_rows_and_tiles(qapp):
    state, report, _plan = _viewport(800, 700)
    page = VerifyPage(state)
    page.resize(900, 700)
    page.show()
    qapp.processEvents()
    try:
        page._show_report(report)  # noqa: SLF001
        qapp.processEvents()
        assert page.map_view._model is not None  # noqa: SLF001
        assert "Verify tile map" in page.map_caption()
        page.table.selectRow(0)
        qapp.processEvents()
        first = page._displayed_rows[0]  # noqa: SLF001
        assert page.map_view.selected() == (first.x, first.y)
        # Clicking a tile on the map selects and reveals its browser row.
        target = page._displayed_rows[-1]  # noqa: SLF001
        page._on_tile_clicked(target.x, target.y)  # noqa: SLF001
        qapp.processEvents()
        selected_rows = page.table.selectionModel().selectedRows()
        assert selected_rows and selected_rows[0].row() == len(page._displayed_rows) - 1
        assert page.map_view.selected() == (target.x, target.y)
        # A tile hidden by the current filter switches back to All tile records.
        page.filter_combo.setCurrentIndex(page.filter_combo.findData("issues"))
        qapp.processEvents()
        ok_row = next(row for row in page._rows if row.status == "ok")
        page._on_tile_clicked(ok_row.x, ok_row.y)  # noqa: SLF001
        qapp.processEvents()
        assert page.filter_combo.currentData() == "all"
        assert page.map_view.selected() == (ok_row.x, ok_row.y)
    finally:
        page.close()


def test_verify_page_open_output_folder_button(qapp, tmp_path, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    state, report, _plan = _viewport(800, 700)
    dataset_dir = tmp_path / "Demo"
    dataset_dir.mkdir()
    report = replace(report, dataset_dir=dataset_dir)
    page = VerifyPage(state)
    page.show()
    qapp.processEvents()
    opened: list[Path] = []
    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        lambda url: (opened.append(Path(url.toLocalFile())), True)[1],
    )
    try:
        page._show_report(report)  # noqa: SLF001
        qapp.processEvents()
        assert page.open_folder_button.isEnabled()
        page.open_folder_button.click()
        assert opened == [dataset_dir]
        # Missing folder: button disabled and no external window is opened.
        report_missing = replace(report, dataset_dir=tmp_path / "missing")
        page._show_report(report_missing)  # noqa: SLF001
        qapp.processEvents()
        assert not page.open_folder_button.isEnabled()
        assert opened == [dataset_dir]
    finally:
        page.close()


def test_run_page_shows_tile_map_after_completion(qapp, tmp_path):
    from heightpipe.gui.pages.run_page import RunPage

    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    plan = build_tile_plan(bounds, 14)
    state = WizardState(settings=Settings(basemap_enabled=False))
    state.name = "Demo"
    state.source_dir = Path(".")
    state.prepared = _prepared(bounds, 14)
    state.zoom = 14
    page = RunPage(state)
    page.resize(800, 700)
    page.show()
    qapp.processEvents()
    try:
        page.refresh()
        assert page.map_view._model is None  # noqa: SLF001
        assert "after the run finishes" in page.map_caption()
        state.last_run = SimpleNamespace(
            ok=True,
            dry_run=False,
            plan=plan,
            dataset_dir=tmp_path / "Demo",
            tiling=SimpleNamespace(format_name="png"),
            verify_mode="skip",
        )
        page.refresh()
        deadline = time.perf_counter() + 5.0
        while page.map_view._model is None and time.perf_counter() < deadline:  # noqa: SLF001
            qapp.processEvents()
            time.sleep(0.005)
        qapp.processEvents()
        assert page.map_view._model is not None  # noqa: SLF001
        assert page.map_caption().startswith("Run complete")
        assert page.map_view._model.plan.zoom == 14  # noqa: SLF001
    finally:
        page.close()


def test_planned_map_model_for_huge_plan_renders_fast_without_enumerating_tiles(qapp, monkeypatch):
    bounds = Bounds(10.0, 59.0, 10.5, 59.5)
    plan = build_tile_plan(bounds, 22)
    assert plan.tile_count > 1_000_000

    def _forbidden(self):
        raise AssertionError("iter_tiles must not be called for huge planned maps")

    monkeypatch.setattr(type(plan), "iter_tiles", _forbidden)
    started = time.perf_counter()
    model = build_planned_map_model(plan, "png")
    assert time.perf_counter() - started < 0.2
    assert model.entries == () and model.total_tiles == plan.tile_count
    view = MapView()
    view.resize(360, 600)
    view.show()
    qapp.processEvents()
    try:
        started = time.perf_counter()
        view.set_model(model, planned=True)
        qapp.processEvents()
        pixmap = view.grab()
        assert not pixmap.isNull()
        assert time.perf_counter() - started < 1.0
        assert view.selected() is None
    finally:
        view.close()


def test_zoom_page_high_zoom_recompute_does_not_enumerate_tiles(qapp, monkeypatch):
    from heightpipe.gui.pages.zoom_page import ZoomPage
    from heightpipe.tiling.plan import TilePlan

    bounds = Bounds(10.0, 59.0, 10.5, 59.5)
    state = WizardState(settings=Settings(basemap_enabled=False))
    state.prepared = _prepared(bounds, 22)
    state.zoom = 22
    page = ZoomPage(state)
    page.resize(800, 700)
    page.show()
    qapp.processEvents()
    try:

        def _forbidden(self):
            raise AssertionError("iter_tiles must not be called by the Step 3 plan map")

        monkeypatch.setattr(TilePlan, "iter_tiles", _forbidden)
        started = time.perf_counter()
        page.refresh()
        qapp.processEvents()
        assert time.perf_counter() - started < 0.5
        assert page.map_view._model is not None  # noqa: SLF001
        assert page.map_view._model.total_tiles > 1_000_000  # noqa: SLF001
        assert page.validate() is None
    finally:
        page.close()


def test_map_view_renders_thousands_of_entries_zoomed_out_fast(qapp):
    plan = build_tile_plan(Bounds(10.0, 59.0, 10.1, 59.1), 17)
    entries = [
        TileMapEntry(x=x, y=y, status="ok" if (x + y) % 3 else "corrupt")
        for x, y in plan.iter_tiles()
    ]
    model = build_status_map_model(Path("out/Demo"), plan, "png", entries)
    view = MapView()
    view.resize(360, 420)
    view.show()
    qapp.processEvents()
    try:
        view.set_model(model)
        view.transform.scale = 64.0  # far out: cells become sub-pixel
        qapp.processEvents()
        started = time.perf_counter()
        assert not view.grab().isNull()
        assert time.perf_counter() - started < 1.0
    finally:
        view.close()
