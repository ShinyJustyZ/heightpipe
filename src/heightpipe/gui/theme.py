"""Light Fusion theme: complete palette, stylesheet and small SVG assets for the GUI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

ASSET_DIR = Path(__file__).resolve().parent / "assets"

_QSS_TEMPLATE = """
QMainWindow, QDialog { background-color: #f3f6fa; }
QWidget { color: #1e293b; }
QScrollArea { background-color: transparent; border: none; }
QScrollArea > QWidget#qt_scrollarea_viewport { background-color: transparent; }
QScrollArea QWidget#pageRoot { background-color: transparent; }
QWidget#appHeader { background-color: #16324f; }
QLabel#appTitle { color: #ffffff; background-color: transparent; font-size: 17pt;
                  font-weight: 700; }
QLabel#appSubtitle { color: #c9d6e8; background-color: transparent; }
QLabel#pageTitle { color: #16324f; background-color: transparent; font-size: 15pt;
                   font-weight: 700; }
QLabel#pageIntro { color: #4a5568; background-color: transparent; }
QLabel#hintLabel { color: #64748b; background-color: transparent; font-size: 9pt; }
QLabel#headlineLabel { color: #16324f; background-color: transparent; font-size: 11pt;
                       font-weight: 600; }
QLabel#detailLabel { color: #64748b; background-color: transparent; }
QLabel#copiedLabel { color: #166534; background-color: transparent; font-weight: 700; }
QLabel#errorLabel { color: #b42318; background-color: transparent; font-weight: 600; }
QGroupBox QLabel { background-color: transparent; }
QGroupBox QCheckBox, QGroupBox QRadioButton { background-color: transparent; }

/* cards sit on the cool-grey canvas */
QGroupBox { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px;
            margin-top: 0px; padding: 26px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: border; subcontrol-position: top left; left: 12px;
                   top: 7px; padding: 0px 2px; color: #16324f; background-color: transparent;
                   font-weight: 700; }
QGroupBox#boundsCard { background-color: #f8fbff; border: 1px solid #93c5fd; }
QGroupBox#boundsCard::title { color: #1d63b8; }

/* inputs and dropdowns: 34px tall, rounded, blue focus border */
QLineEdit, QComboBox, QPlainTextEdit {
    background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px;
    padding: 5px 8px; min-height: 22px;
    selection-background-color: #dbeafe; selection-color: #16324f; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
    border: 2px solid #2563eb; padding: 4px 7px; }
QLineEdit:disabled, QComboBox:disabled {
    background-color: #f1f5f9; color: #64748b; border-color: #e2e8f0; }
QPlainTextEdit:disabled { background-color: #f1f5f9; color: #64748b; }

/* spin boxes: 34px tall; arrow boxes own the rounded outer right corners */
QSpinBox, QDoubleSpinBox {
    background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px;
    padding: 5px 28px 5px 8px; min-height: 20px; max-height: 20px;
    selection-background-color: #dbeafe; selection-color: #16324f; }
QSpinBox:focus, QDoubleSpinBox:focus {
    border: 2px solid #2563eb; padding: 4px 27px 4px 7px;
    min-height: 20px; max-height: 20px; }
QSpinBox:disabled, QDoubleSpinBox:disabled {
    background-color: #f1f5f9; color: #64748b; border-color: #e2e8f0; }
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border; subcontrol-position: top right; width: 20px;
    border: none; border-left: 1px solid #e2e8f0; border-bottom: 1px solid #e2e8f0;
    border-top-right-radius: 5px; background-color: #f8fafc; margin: 1px 1px 0px 0px; }
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; subcontrol-position: bottom right; width: 20px;
    border: none; border-left: 1px solid #e2e8f0;
    border-bottom-right-radius: 5px; background-color: #f8fafc; margin: 0px 1px 1px 0px; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #e8f0fb; }
QSpinBox::up-button:disabled, QSpinBox::down-button:disabled,
QDoubleSpinBox::up-button:disabled, QDoubleSpinBox::down-button:disabled {
    background-color: #f1f5f9; }
QSpinBox:focus::up-button, QDoubleSpinBox:focus::up-button {
    margin: 2px 2px 0px 0px; border-top-right-radius: 4px; }
QSpinBox:focus::down-button, QDoubleSpinBox:focus::down-button {
    margin: 0px 2px 2px 0px; border-bottom-right-radius: 4px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("@ASSETS@/up_arrow.svg"); width: 10px; height: 10px; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("@ASSETS@/down_arrow.svg"); width: 10px; height: 10px; }
QSpinBox::up-arrow:disabled, QSpinBox::up-arrow:off,
QDoubleSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:off {
    image: url("@ASSETS@/up_arrow_disabled.svg"); }
QSpinBox::down-arrow:disabled, QSpinBox::down-arrow:off,
QDoubleSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:off {
    image: url("@ASSETS@/down_arrow_disabled.svg"); }
QComboBox::drop-down { subcontrol-origin: border; subcontrol-position: top right;
                       width: 26px; border-left: 1px solid #e2e8f0; }
QComboBox::down-arrow { image: url("@ASSETS@/down_arrow.svg"); width: 10px; height: 10px; }
QComboBox::down-arrow:disabled { image: url("@ASSETS@/down_arrow_disabled.svg"); }
QComboBox QAbstractItemView {
    background-color: #ffffff; color: #1e293b; border: 1px solid #cbd5e1;
    selection-background-color: #1d63b8; selection-color: #ffffff; outline: 0; padding: 3px; }
QComboBox QAbstractItemView::item {
    background-color: #ffffff; color: #1e293b; padding: 6px 8px; min-height: 20px; }
QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected { background-color: #1d63b8; color: #ffffff; }
QComboBox QAbstractItemView::item:disabled { background-color: #f1f5f9; color: #94a3b8; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QCheckBox::indicator { border: 1px solid #94a3b8; border-radius: 4px;
                       background-color: #ffffff; }
QCheckBox::indicator:hover { border-color: #1d63b8; }
QCheckBox::indicator:checked { background-color: #1d63b8; border-color: #1d63b8;
                               image: url("@ASSETS@/check.svg"); }
QCheckBox::indicator:disabled { background-color: #f1f5f9; border-color: #cbd5e1; }
QRadioButton::indicator { border: 1px solid #94a3b8; border-radius: 9px;
                          background-color: #ffffff; }
QRadioButton::indicator:hover { border-color: #1d63b8; }
QRadioButton::indicator:checked { background-color: #1d63b8; border-color: #1d63b8;
                                  image: url("@ASSETS@/radio_dot.svg"); }
QRadioButton::indicator:disabled { background-color: #f1f5f9; border-color: #cbd5e1; }

/* tables */
QTableWidget { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 6px;
               gridline-color: #eef2f7; }
QTableWidget::item { padding: 4px 8px; }
QHeaderView::section { background-color: #f1f5f9; color: #334155; border: none;
                       border-bottom: 1px solid #e2e8f0; padding: 8px 12px; font-weight: 600; }
QTableCornerButton::section { background-color: #f1f5f9; border: none; }

/* buttons */
QPushButton { background-color: #ffffff; color: #1e293b; border: 1px solid #cbd5e1;
              border-radius: 6px; padding: 6px 14px; min-height: 22px; font-weight: 500; }
QPushButton:hover { background-color: #f1f5f9; border-color: #94a3b8; }
QPushButton:pressed { background-color: #e2e8f0; }
QPushButton:disabled { color: #94a3b8; background-color: #f1f5f9; border-color: #e2e8f0; }
QPushButton#primaryButton { background-color: #1d63b8; color: #ffffff;
                            border: 1px solid #1d63b8; font-weight: 600; }
QPushButton#primaryButton:hover { background-color: #17549e; border-color: #17549e; }
QPushButton#primaryButton:pressed { background-color: #12457f; border-color: #12457f; }
QPushButton#primaryButton:disabled { background-color: #b6cdea; border-color: #b6cdea;
                                     color: #f8fafc; }
QProgressBar { border: 1px solid #dbe3ec; border-radius: 6px; background-color: #ffffff;
               text-align: center; min-height: 20px; }
QProgressBar::chunk { background-color: #1d63b8; border-radius: 5px; }

/* sliders: slim 4px track, blue fill up to a round thumb */
QSlider { min-height: 18px; }
QSlider::groove:horizontal { height: 4px; background-color: #cbd5e1; border-radius: 2px; }
QSlider::sub-page:horizontal { background-color: #1d63b8; border-radius: 2px; }
QSlider::handle:horizontal { background-color: #ffffff; border: 2px solid #1d63b8;
                             width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }
QSlider::handle:horizontal:hover { background-color: #eff6ff; }
QSlider::add-page:horizontal:disabled { background-color: #e2e8f0; }
QSlider::sub-page:horizontal:disabled { background-color: #93c5fd; }
QSlider::handle:horizontal:disabled { border-color: #93c5fd; background-color: #f8fafc; }

/* map pane and cards */
QFrame#mapPane { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; }
QLabel#mapTitle { color: #16324f; background-color: transparent; font-size: 12pt;
                  font-weight: 700; }
QWidget#mapEmpty { background-color: #eef2f6; border: 1px solid #e2e8f0; border-radius: 8px; }
QWidget#mapEmpty QLabel { background-color: transparent; }
QLabel#mapEmptyLabel { color: #64748b; background-color: transparent; font-size: 10pt; }
QSplitter { background-color: transparent; }
QSplitter::handle { background-color: transparent; }

/* top stepper */
QFrame#stepperWrap { background-color: #ffffff; border: none;
                     border-bottom: 1px solid #e2e8f0; }
QLabel#stepPill { color: #64748b; background-color: transparent; border-radius: 11px;
                  padding: 3px 10px; font-size: 9pt; font-weight: 600; }
QLabel#stepPill[state="done"] { color: #1d63b8; background-color: #e8f1fc; }
QLabel#stepPill[state="active"] { color: #ffffff; background-color: #1d63b8; }
QLabel#stepPill[state="todo"] { color: #94a3b8; }
QLabel#stepArrow { color: #94a3b8; background-color: transparent; }

/* outcome banner */
QLabel#statusBanner { border-radius: 8px; padding: 8px 12px; font-weight: 600; }
QLabel#statusBanner[tone="neutral"] { color: #475569; background-color: #f1f5f9;
                                      border: 1px solid #e2e8f0; }
QLabel#statusBanner[tone="info"] { color: #1e40af; background-color: #eff6ff;
                                   border: 1px solid #bfdbfe; }
QLabel#statusBanner[tone="ok"] { color: #166534; background-color: #ecfdf5;
                                 border: 1px solid #a7f3d0; }
QLabel#statusBanner[tone="warning"] { color: #92400e; background-color: #fffbeb;
                                      border: 1px solid #fde68a; }
QLabel#statusBanner[tone="error"] { color: #b91c1c; background-color: #fef2f2;
                                    border: 1px solid #fecaca; }

/* stat chips */
QFrame#statChip { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; }
QLabel#statValue { color: #0f2942; background-color: transparent; font-size: 12pt;
                   font-weight: 700; }
QLabel#statLabel { color: #64748b; background-color: transparent; font-size: 8pt;
                   font-weight: 600; }

/* format cards */
QFrame#formatCard { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; }
QFrame#formatCard:hover { border-color: #93c5fd; background-color: #f8fbff; }
QFrame#formatCard[selected="true"] { border: 2px solid #1d63b8; background-color: #eff6ff; }
QFrame#formatCard[disabled="true"] { background-color: #f1f5f9; border-color: #e2e8f0; }
QFrame#formatCard QLabel { background-color: transparent; }
QRadioButton#formatRadio { color: #16324f; font-weight: 700; }
QLabel#formatTag { color: #1d63b8; font-size: 8pt; font-weight: 700; }
QLabel#formatDesc { color: #64748b; font-size: 9pt; }

/* bottom nav and status bar */
QWidget#navBar { background-color: #ffffff; border-top: 1px solid #e2e8f0; }
QPlainTextEdit#logView { font-family: Consolas, "Courier New", monospace; font-size: 9pt; }
QMenuBar { background-color: #16324f; color: #ffffff; }
QMenuBar::item { color: #ffffff; background-color: transparent; padding: 4px 10px; }
QMenuBar::item:selected { background-color: #2a5687; }
QMenuBar::item:pressed { background-color: #1b3f63; }
QMenu { background-color: #ffffff; color: #1e293b; border: 1px solid #cbd5e1; padding: 4px 0; }
QMenu::item { padding: 6px 28px 6px 22px; background-color: transparent; color: #1e293b; }
QMenu::item:selected { background-color: #1d63b8; color: #ffffff; }
QMenu::item:disabled { color: #94a3b8; }
QMenu::separator { height: 1px; background-color: #e2e8f0; margin: 4px 8px; }
QStatusBar { background-color: #eef2f7; color: #64748b; border-top: 1px solid #e2e8f0; }
QStatusBar QLabel { background-color: transparent; color: #64748b; }
QToolTip { background-color: #16324f; color: #ffffff; border: 1px solid #16324f;
           padding: 4px 6px; }
QMessageBox { background-color: #f3f6fa; }
QMessageBox QLabel { color: #1e293b; background-color: transparent; }
QScrollBar:vertical { background-color: #eef2f7; width: 12px; margin: 0px; }
QScrollBar::handle:vertical { background-color: #cbd5e1; min-height: 24px;
                              border-radius: 5px; margin: 2px; }
QScrollBar::handle:vertical:hover { background-color: #94a3b8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background-color: #eef2f7; height: 12px; margin: 0px; }
QScrollBar::handle:horizontal { background-color: #cbd5e1; min-width: 24px;
                                border-radius: 5px; margin: 2px; }
QScrollBar::handle:horizontal:hover { background-color: #94a3b8; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QAbstractScrollArea::corner { background-color: #eef2f7; }
"""


def build_stylesheet(asset_dir: Path | str | None = None) -> str:
    """Return the application stylesheet with SVG icon URLs resolved to asset_dir."""
    directory = Path(asset_dir) if asset_dir is not None else ASSET_DIR
    return _QSS_TEMPLATE.replace("@ASSETS@", directory.as_posix())


STYLESHEET = build_stylesheet()


def build_palette() -> Any:
    """Return a complete light QPalette so native popups ignore the OS dark palette."""
    from PySide6.QtGui import QColor, QPalette

    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: "#f3f6fa",
        QPalette.ColorRole.WindowText: "#1e293b",
        QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.AlternateBase: "#f1f5f9",
        QPalette.ColorRole.Text: "#1e293b",
        QPalette.ColorRole.Button: "#ffffff",
        QPalette.ColorRole.ButtonText: "#1e293b",
        QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: "#16324f",
        QPalette.ColorRole.ToolTipText: "#ffffff",
        QPalette.ColorRole.PlaceholderText: "#94a3b8",
        QPalette.ColorRole.Highlight: "#1d63b8",
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.Link: "#1d63b8",
        QPalette.ColorRole.LinkVisited: "#1d63b8",
        QPalette.ColorRole.Light: "#ffffff",
        QPalette.ColorRole.Midlight: "#eef2f7",
        QPalette.ColorRole.Mid: "#cbd5e1",
        QPalette.ColorRole.Dark: "#94a3b8",
        QPalette.ColorRole.Shadow: "#64748b",
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    disabled = {
        QPalette.ColorRole.WindowText: "#94a3b8",
        QPalette.ColorRole.Text: "#94a3b8",
        QPalette.ColorRole.ButtonText: "#94a3b8",
        QPalette.ColorRole.Base: "#f1f5f9",
        QPalette.ColorRole.Button: "#f1f5f9",
        QPalette.ColorRole.Highlight: "#cbd5e1",
        QPalette.ColorRole.HighlightedText: "#f8fafc",
        QPalette.ColorRole.PlaceholderText: "#a8b2bf",
    }
    for role, value in disabled.items():
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(value))
    return palette


def build_style() -> Any:
    """Return Fusion with the combo-menu popup mode disabled (KI-27 list sizing fix)."""
    from PySide6.QtWidgets import QProxyStyle, QStyle, QStyleFactory

    class HeightPipeStyle(QProxyStyle):
        """Never let Fusion treat combo popups as menus with phantom scroll rows."""

        def __init__(self) -> None:
            super().__init__(QStyleFactory.create("Fusion"))

        def styleHint(self, hint, option=None, widget=None, returnData=None):  # noqa: N802
            if hint == QStyle.StyleHint.SH_ComboBox_Popup:
                return 0
            return super().styleHint(hint, option, widget, returnData)

    return HeightPipeStyle()


def apply_theme(app: Any) -> None:
    """Force Fusion + light palette + stylesheet so light and dark OS modes look the same."""
    from PySide6.QtGui import QFont

    app.setStyle(build_style())
    app.setPalette(build_palette())
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)


__all__ = [
    "ASSET_DIR",
    "STYLESHEET",
    "apply_theme",
    "build_palette",
    "build_style",
    "build_stylesheet",
]
