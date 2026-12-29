"""KI-29 regressions: QET1 hidden behind Settings opt-in, PNG fallback, no QET1 relics."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.config import settings as settings_io  # noqa: E402
from heightpipe.config.settings import Settings  # noqa: E402
from heightpipe.core.models import Bounds  # noqa: E402
from heightpipe.gui.format_choices import (  # noqa: E402
    FORMAT_CHOICES,
    QET1_ADVANCED_HINT,
    choice_for,
    visible_format_choices,
)
from heightpipe.gui.pages.run_page import RunPage  # noqa: E402
from heightpipe.gui.pages.verify_page import VerifyPage  # noqa: E402
from heightpipe.gui.pages.zoom_page import ZoomPage  # noqa: E402
from heightpipe.gui.settings_dialog import SettingsDialog  # noqa: E402
from heightpipe.gui.state import WizardState  # noqa: E402
from heightpipe.pipeline.verify_checks import VerifyReport  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _prepared() -> SimpleNamespace:
    return SimpleNamespace(
        bounds=Bounds(10.0, 59.0, 10.1, 59.1),
        resolution_m=2.0,
        suggested_zoom=12,
        zoom=12,
        dem_vrt=Path("dem.vrt"),
    )


def _zoom_page(qapp, settings: Settings, tmp_path: Path):
    state = WizardState(settings=settings)
    state.prepared = _prepared()
    state.source_dir = tmp_path / "src"
    state.name = "Demo"
    state.output_root = tmp_path / "out"
    page = ZoomPage(state)
    page.resize(720, 720)
    page.show()
    page.refresh()
    qapp.processEvents()
    return state, page


def test_format_catalog_is_extensible_and_clarifies_png_vs_qet1():
    keys = [choice.key for choice in FORMAT_CHOICES]
    assert keys[:2] == ["png", "qet1"]
    png = choice_for("png")
    qet1 = choice_for("qet1")
    assert "standard T+" in png.tag
    assert "natively supported" in png.description.lower()
    assert "TerraPlusMinus" in png.description
    assert qet1.advanced and "Custom loader" in qet1.tag
    assert "Shiny" in qet1.description and "official T+- builds" in qet1.description
    assert "custom loader" in QET1_ADVANCED_HINT.lower()
    assert "Shiny" in QET1_ADVANCED_HINT and "official TerraPlusMinus" in QET1_ADVANCED_HINT


def test_visible_format_choices_hide_advanced_qet1_by_default():
    default = visible_format_choices(show_advanced=False, qet1_available=True)
    assert [choice.key for choice in default] == ["png"]
    opted_in = visible_format_choices(show_advanced=True, qet1_available=True)
    assert [choice.key for choice in opted_in] == ["png", "qet1"]
    unavailable = visible_format_choices(show_advanced=True, qet1_available=False)
    assert [choice.key for choice in unavailable] == ["png"]


def test_settings_dialog_hides_qet1_until_opt_in_and_persists_it(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("HEIGHTPIPE_CONFIG_DIR", str(tmp_path / "cfg"))
    dialog = SettingsDialog(Settings())
    dialog.show()
    qapp.processEvents()
    try:
        assert [dialog.format_combo.itemData(i) for i in range(dialog.format_combo.count())] == [
            "png"
        ]
        assert "QET1" not in dialog.format_hint.text() or "standard T+" in dialog.format_hint.text()
        assert "QET1" not in dialog.format_hint.text()
        assert not dialog.scale_spin.isVisible() and not dialog.zstd_spin.isVisible()
        assert not dialog.qet1_note.isVisible()
        assert "Shiny" in dialog.advanced_hint.text()
        assert "custom loader" in dialog.advanced_hint.text().lower()

        dialog.advanced_check.setChecked(True)
        qapp.processEvents()
        assert [dialog.format_combo.itemData(i) for i in range(dialog.format_combo.count())] == [
            "png",
            "qet1",
        ]
        assert not dialog.scale_spin.isVisible()
        dialog.format_combo.setCurrentIndex(dialog.format_combo.findData("qet1"))
        qapp.processEvents()
        assert dialog.scale_spin.isVisible() and dialog.zstd_spin.isVisible()
        assert "Shiny" in dialog.format_hint.text()
        dialog._accept()  # noqa: SLF001
        result = dialog.result_settings
        assert result is not None
        assert result.output_format == "qet1" and result.show_advanced_qet1 is True
        saved = settings_io.load(tmp_path / "cfg" / "settings.json")
        assert saved.output_format == "qet1" and saved.show_advanced_qet1 is True
    finally:
        dialog.close()

    reopened = SettingsDialog(saved)
    reopened.show()
    qapp.processEvents()
    try:
        assert reopened.advanced_check.isChecked()
        assert reopened.format_combo.currentData() == "qet1"
        assert reopened.scale_spin.isVisible()
        reopened.advanced_check.setChecked(False)
        qapp.processEvents()
        assert [
            reopened.format_combo.itemData(i) for i in range(reopened.format_combo.count())
        ] == ["png"]
        assert not reopened.scale_spin.isVisible() and not reopened.qet1_note.isVisible()
        assert "QET1" not in reopened.format_hint.text()
        reopened._accept()  # noqa: SLF001
        result = reopened.result_settings
        assert result is not None
        assert result.output_format == "png" and result.show_advanced_qet1 is False
        saved_after = settings_io.load(tmp_path / "cfg" / "settings.json")
        assert saved_after.output_format == "png" and saved_after.show_advanced_qet1 is False
    finally:
        reopened.close()


def test_settings_dialog_old_qet1_without_opt_in_falls_back_to_png(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("HEIGHTPIPE_CONFIG_DIR", str(tmp_path / "cfg"))
    dialog = SettingsDialog(Settings(output_format="qet1", show_advanced_qet1=False))
    try:
        assert dialog.format_combo.currentData() == "png"
        assert dialog.format_combo.count() == 1
        built = dialog._build_settings()  # noqa: SLF001
        assert built.output_format == "png" and built.show_advanced_qet1 is False
    finally:
        dialog.close()


def test_settings_dialog_hides_qet1_when_optional_dependency_is_missing(qapp, monkeypatch):
    monkeypatch.setattr(settings_io, "qet1_available", lambda: False)
    dialog = SettingsDialog(Settings(show_advanced_qet1=True, output_format="qet1"))
    dialog.show()
    qapp.processEvents()
    try:
        assert dialog.format_combo.currentData() == "png"
        assert [dialog.format_combo.itemData(i) for i in range(dialog.format_combo.count())] == [
            "png"
        ]
        assert not dialog.scale_spin.isVisible() and not dialog.zstd_spin.isVisible()
        assert "zstandard" in dialog.qet1_note.text()
        assert "QET1" not in dialog.format_hint.text()
        assert dialog._build_settings().output_format == "png"  # noqa: SLF001
    finally:
        dialog.close()


def test_zoom_page_png_only_has_no_qet1_relics(qapp, tmp_path):
    state, page = _zoom_page(qapp, Settings(basemap_enabled=False, output_format="qet1"), tmp_path)
    try:
        assert not page.qet1_card.isVisible()
        assert not page.qet1_controls.isVisible()
        assert not page.precision_label.isVisible()
        assert "QET1" not in page.size_hint.text()
        assert "qet1" not in page.output_label.text().lower()
        assert page.output_label.text().endswith("<y>.png")
        assert "QET1" not in page.format_note.text()
        assert "standard T+" in page.png_card.tag_label.text()
        assert state.settings.output_format == "png"
        request = state.run_request()
        assert request.settings.output_format == "png"
    finally:
        page.close()


def test_zoom_page_opted_in_qet1_shows_advanced_badge_and_controls(qapp, tmp_path):
    state, page = _zoom_page(
        qapp,
        Settings(basemap_enabled=False, show_advanced_qet1=True, output_format="qet1"),
        tmp_path,
    )
    try:
        assert page.qet1_card.isVisible() and page.qet1_radio.isChecked()
        assert page.qet1_controls.isVisible()
        assert page.scale_spin.isEnabled() and page.zstd_spin.isEnabled()
        assert page.precision_label.isVisible()
        assert "Elevation step: 0.25 m" in page.precision_label.text()
        assert "Advanced" in page.qet1_card.tag_label.text()
        assert "Custom loader" in page.qet1_card.tag_label.text()
        assert "Shiny" in page.format_note.text()
        assert "official TerraPlusMinus" in page.format_note.text()
        assert "QET1" in page.size_hint.text()
        assert page.output_label.text().endswith("<y>.qet1")
        assert state.settings.output_format == "qet1"

        page.png_radio.setChecked(True)
        qapp.processEvents()
        assert page._current_format() == "png"  # noqa: SLF001
        assert not page.qet1_controls.isVisible()
        assert not page.precision_label.isVisible()
        assert "QET1" not in page.format_note.text()
        assert page.output_label.text().endswith("<y>.png")
        assert state.settings.output_format == "png"
    finally:
        page.close()


def test_png_only_wizard_pages_have_no_visible_qet1_relics(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("HEIGHTPIPE_CONFIG_DIR", str(tmp_path / "cfg"))
    from heightpipe.gui.main_window import MainWindow

    window = MainWindow(
        settings=Settings(basemap_enabled=False, output_format="qet1", verify_mode="fast")
    )
    window.show()
    qapp.processEvents()
    try:
        assert (
            "QET1" not in window.windowTitle() and "QET1" not in window.statusBar().currentMessage()
        )
        assert window.state.settings.output_format == "png"
        assert not window.zoom_page.qet1_card.isVisible()
        window.run_page.refresh()
        qapp.processEvents()
        assert "QET1" not in window.run_page.verify_mode_hint.text()
        window.verify_page.refresh()
        qapp.processEvents()
        assert window.verify_page.table.isColumnHidden(3)
        header = window.verify_page.table_model.headerData(3, Qt.Orientation.Horizontal)
        assert header is not None and "QET1" not in header
    finally:
        window.close()


def test_zoom_page_scroll_area_keeps_advanced_cards_full_height(qapp, tmp_path, monkeypatch):
    import time

    monkeypatch.setenv("HEIGHTPIPE_CONFIG_DIR", str(tmp_path / "cfg"))
    from heightpipe.gui.main_window import MainWindow

    window = MainWindow(
        settings=Settings(basemap_enabled=False, show_advanced_qet1=True, output_format="qet1")
    )
    window.resize(1000, 900)
    window.show()
    qapp.processEvents()
    window.state.prepared = _prepared()
    window.state.source_dir = tmp_path / "src"
    window.state.name = "Demo"
    window.state.output_root = tmp_path / "out"
    try:
        window._go_to(2)  # noqa: SLF001 - zoom page (no LiDAR step)
        for _ in range(6):
            qapp.processEvents()
            time.sleep(0.01)
        page = window.zoom_page
        assert page.qet1_card.isVisible() and page.png_card.isVisible()
        for key, card in page._format_cards.items():
            needed = card.layout().totalHeightForWidth(card.width())
            assert card.height() >= needed, f"{key} card clipped: {card.height()} < {needed}"
    finally:
        window.close()


def test_verify_page_shows_qet1_precision_column_only_for_qet1_reports(qapp):
    page = VerifyPage(WizardState(settings=Settings()))
    page.show()
    qapp.processEvents()
    try:
        png_report = VerifyReport(
            ok=True,
            dataset_dir=Path("out/demo"),
            zoom=1,
            format_name="png",
            expected_tiles=0,
            actual_tiles=0,
        )
        page._show_report(png_report)  # noqa: SLF001
        assert page.table.isColumnHidden(3)
        assert "QET1" not in page.table_model.headerData(3, Qt.Orientation.Horizontal)
        qet1_report = VerifyReport(
            ok=True,
            dataset_dir=Path("out/demo"),
            zoom=1,
            format_name="qet1",
            expected_tiles=0,
            actual_tiles=0,
        )
        page._show_report(qet1_report)  # noqa: SLF001
        assert not page.table.isColumnHidden(3)
        assert "QET1" in page.table_model.headerData(3, Qt.Orientation.Horizontal)
    finally:
        page.close()


def test_run_page_fast_hint_has_no_qet1_word_in_png_mode(qapp, tmp_path):
    state = WizardState(settings=Settings(verify_mode="fast", output_format="qet1"))
    state.prepared = _prepared()
    state.source_dir = tmp_path / "src"
    state.name = "Demo"
    state.output_root = tmp_path / "out"
    page = RunPage(state)
    try:
        page.refresh()
        assert page.verify_mode_combo.currentData() == "fast"
        assert "QET1" not in page.verify_mode_hint.text()
        state.settings = Settings(verify_mode="fast", show_advanced_qet1=True, output_format="qet1")
        page.refresh()
        assert "QET1 precision" in page.verify_mode_hint.text()
    finally:
        page.close()
