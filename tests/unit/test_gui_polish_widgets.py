"""Offscreen tests for the GUI polish widgets: chips, stepper, format cards, pills, legend."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QButtonGroup,
    QLabel,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
)

from heightpipe.gui.widgets.elevation_legend import ElevationLegend  # noqa: E402
from heightpipe.gui.widgets.format_card import FormatCard  # noqa: E402
from heightpipe.gui.widgets.stat_chips import StatChips  # noqa: E402
from heightpipe.gui.widgets.status_pill import (  # noqa: E402
    StatusPillDelegate,
    pill_text,
    pill_tone,
)
from heightpipe.gui.widgets.stepper import WizardStepper  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_format_card_is_clickable_and_tracks_selection(qapp):
    first = QRadioButton("Terrarium PNG")
    second = QRadioButton("QET1 Binary")
    group = QButtonGroup()
    group.addButton(first)
    group.addButton(second)
    first.setChecked(True)
    card_first = FormatCard(first, "Default", "Standard image tiles.")
    card_second = FormatCard(second, "Compact", "Smaller files.")
    card_first.resize(300, 70)
    card_second.resize(300, 70)
    card_first.show()
    card_second.show()
    qapp.processEvents()
    assert card_first.property("selected") == "true"
    assert card_second.property("selected") == "false"
    QTest.mouseClick(card_second, Qt.MouseButton.LeftButton, pos=QPoint(8, 8))
    qapp.processEvents()
    assert second.isChecked() and not first.isChecked()
    assert card_second.property("selected") == "true"
    assert card_first.property("selected") == "false"
    second.setEnabled(False)
    card_second.sync_state()
    assert card_second.property("disabled") == "true"
    first.setChecked(True)
    QTest.mouseClick(card_second, Qt.MouseButton.LeftButton, pos=QPoint(8, 8))
    assert first.isChecked()
    card_first.close()
    card_second.close()


def test_stat_chips_build_and_clear(qapp):
    chips = StatChips()
    chips.set_stats([("4,703", "Tiles created"), ("37.7 MB", "Output size")])
    qapp.processEvents()
    assert chips.count() == 2
    values = {label.text() for label in chips.findChildren(QLabel, "statValue")}
    labels = {label.text() for label in chips.findChildren(QLabel, "statLabel")}
    assert values == {"4,703", "37.7 MB"}
    assert labels == {"Tiles created", "Output size"}
    chips.clear()
    assert chips.count() == 0
    chips.close()


def test_stepper_marks_done_active_and_todo(qapp):
    stepper = WizardStepper()
    labels = ["Source", "Inspect", "Format", "Run", "Preview", "Verify"]
    stepper.set_state(labels, 2)
    qapp.processEvents()
    pills = stepper.findChildren(QLabel, "stepPill")
    assert [pill.text() for pill in pills] == [
        "✓ 1 Source",
        "✓ 2 Inspect",
        "3 Format",
        "4 Run",
        "5 Preview",
        "6 Verify",
    ]
    assert [pill.property("state") for pill in pills] == [
        "done",
        "done",
        "active",
        "todo",
        "todo",
        "todo",
    ]
    arrows = stepper.findChildren(QLabel, "stepArrow")
    assert len(arrows) == 5
    stepper.set_state(labels, 4)
    qapp.processEvents()
    assert len(stepper.findChildren(QLabel, "stepPill")) == 6
    assert stepper.findChildren(QLabel, "stepPill")[3].text() == "✓ 4 Run"
    assert stepper.findChildren(QLabel, "stepPill")[4].property("state") == "active"
    stepper.close()


def test_status_pill_mapping_and_delegate_paints(qapp):
    assert pill_tone("OK") == "ok"
    assert pill_tone("OK", kind="files") == "ok"
    assert pill_text("OK") == "✓ OK"
    assert pill_tone("corrupt") == "error"
    assert pill_tone("missing") == "warning"
    assert pill_tone("unexpected") == "purple"
    assert pill_tone("skipped empty") == "neutral"
    assert pill_tone("no CRS", kind="files") == "error"
    assert pill_tone("flipped — fixed on working copy", kind="files") == "warning"
    table = QTableWidget(2, 1)
    table.setItem(0, 0, QTableWidgetItem("OK"))
    table.setItem(1, 0, QTableWidgetItem("corrupt"))
    table.setItemDelegate(StatusPillDelegate(table))
    table.resize(160, 90)
    table.show()
    qapp.processEvents()
    assert not table.grab().isNull()
    table.close()


def test_elevation_legend_paints_with_and_without_range(qapp):
    legend = ElevationLegend()
    legend.resize(260, 38)
    legend.show()
    legend.set_range(-0.7, 121.2)
    qapp.processEvents()
    assert not legend.grab().isNull()
    legend.set_range(None, None)
    assert not legend.grab().isNull()
    legend.close()


def test_run_page_result_has_open_output_folder_button(qapp, tmp_path, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    from heightpipe.config.settings import Settings
    from heightpipe.gui.pages.run_page import RunPage
    from heightpipe.gui.state import WizardState

    state = WizardState(settings=Settings(basemap_enabled=False))
    page = RunPage(state)
    dataset_dir = tmp_path / "Demo"
    dataset_dir.mkdir()
    state.last_run = SimpleNamespace(dataset_dir=dataset_dir, dry_run=False)
    page._sync_result_folder_button()  # noqa: SLF001
    assert page.open_folder_button.isEnabled()
    opened: list[Path] = []
    monkeypatch.setattr(
        QDesktopServices,
        "openUrl",
        lambda url: (opened.append(Path(url.toLocalFile())), True)[1],
    )
    page.open_folder_button.click()
    assert opened == [dataset_dir]
    state.last_run = SimpleNamespace(dataset_dir=tmp_path / "missing", dry_run=False)
    page._sync_result_folder_button()  # noqa: SLF001
    assert not page.open_folder_button.isEnabled()
    page.close()


def test_verify_page_copy_bounds_shows_inline_confirmation(qapp):
    from heightpipe.config.settings import Settings
    from heightpipe.gui.pages.verify_page import VerifyPage
    from heightpipe.gui.state import WizardState
    from heightpipe.pipeline.verify_checks import VerifyReport

    page = VerifyPage(WizardState(settings=Settings()))
    page.show()
    qapp.processEvents()
    report = VerifyReport(
        ok=True,
        dataset_dir=Path("out/demo"),
        zoom=16,
        format_name="png",
        expected_tiles=0,
        actual_tiles=0,
        bounds_ok=True,
        bounds_text="minX: 11.8, minZ: 57.7, maxX: 12.0, maxZ: 57.8",
    )
    try:
        page._show_report(report)  # noqa: SLF001
        qapp.processEvents()
        assert not page.copied_label.isVisible()
        page.copy_button.click()
        qapp.processEvents()
        assert page.copied_label.isVisible()
        assert "Copied" in page.copied_label.text()
        assert isinstance(page.table.itemDelegateForColumn(1), StatusPillDelegate)
    finally:
        page.close()
