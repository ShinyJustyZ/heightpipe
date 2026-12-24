"""Offscreen theme-widget regressions: popup sizing (KI-27) and 34px spin boxes (KI-28)."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from heightpipe.gui.theme import apply_theme  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    apply_theme(app)
    yield app
    app.setStyleSheet("")
    app.setStyle("Fusion")


def _make_combo(items: list[str]) -> QComboBox:
    combo = QComboBox()
    for text in items:
        combo.addItem(text)
    return combo


def _show_popup_state(combo: QComboBox, dialog: QDialog, qapp) -> tuple[int, int, int, int, bool]:
    dialog.move(80, 80)
    dialog.show()
    qapp.processEvents()
    combo.showPopup()
    qapp.processEvents()
    view = combo.view()
    container = view.parentWidget()
    visible_scrollers = [
        child.isVisible()
        for child in container.findChildren(QWidget)
        if "Scroller" in child.metaObject().className()
    ]
    state = (
        container.height(),
        view.viewport().height(),
        view.sizeHintForRow(0),
        combo.count(),
        any(visible_scrollers),
    )
    combo.hidePopup()
    dialog.close()
    qapp.processEvents()
    return state


@pytest.mark.parametrize("wrapped_in_scroll", [False, True])
def test_combo_popup_fits_items_without_phantom_scroller_rows(qapp, wrapped_in_scroll):
    """KI-27: popup height matches real rows, no bottom scroller or empty entry area."""
    for labels in (
        ["Terrarium PNG (default)", "QET1 — opt-in compact binary"],
        ["Full — checks + sampling", "Fast — checks only", "Skip — no verification"],
        ["near", "bilinear", "cubic", "lanczos", "average"],
    ):
        combo = _make_combo(labels)
        dialog = QDialog()
        if wrapped_in_scroll:
            root = QVBoxLayout(dialog)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            content = QWidget()
            content_layout = QVBoxLayout(content)
            form = QFormLayout()
            form.addRow("Output format:", combo)
            content_layout.addLayout(form)
            scroll.setWidget(content)
            root.addWidget(scroll)
        else:
            form = QFormLayout(dialog)
            form.addRow("Output format:", combo)
        container_h, viewport_h, row_h, count, any_scroller = _show_popup_state(combo, dialog, qapp)
        assert not any_scroller, f"phantom scroller visible for {len(labels)} item(s)"
        assert viewport_h >= row_h * count, "popup viewport clips real rows"
        assert container_h >= row_h * count, "popup container is smaller than its rows"


def test_combo_popup_still_scrolls_when_list_exceeds_max_visible_items(qapp):
    combo = _make_combo([f"Item {index}" for index in range(12)])
    dialog = QDialog()
    form = QFormLayout(dialog)
    form.addRow("Many:", combo)
    dialog.show()
    qapp.processEvents()
    combo.showPopup()
    qapp.processEvents()
    view = combo.view()
    try:
        assert view.verticalScrollBar().maximum() > 0
    finally:
        combo.hidePopup()
        dialog.close()
        qapp.processEvents()


def test_theme_disables_fusion_combo_menu_popup_mode(qapp):
    assert qapp.style().styleHint(QStyle.StyleHint.SH_ComboBox_Popup) == 0


def test_spin_boxes_are_34px_in_normal_focus_and_disabled_states(qapp):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    normal = QSpinBox()
    normal.setRange(1, 1000)
    normal.setValue(42)
    double = QDoubleSpinBox()
    disabled = QSpinBox()
    disabled.setValue(7)
    disabled.setEnabled(False)
    line_edit = QLineEdit("text")
    for child in (normal, double, disabled, line_edit):
        layout.addWidget(child)
    widget.resize(300, 220)
    widget.show()
    qapp.processEvents()
    normal.setFocus()
    qapp.processEvents()
    try:
        assert [child.height() for child in (normal, double, disabled, line_edit)] == [34] * 4
        assert not widget.grab().isNull()
    finally:
        widget.close()
