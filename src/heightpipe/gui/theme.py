"""Light Fusion theme: complete palette, stylesheet and small SVG assets for the GUI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

ASSET_DIR = Path(__file__).resolve().parent / "assets"

_QSS_TEMPLATE = """
QMainWindow, QDialog { background-color: #f5f7fa; }
QWidget { color: #1f2933; }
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
QLabel#hintLabel { color: #5b6b7c; background-color: transparent; font-size: 9pt; }
QGroupBox QLabel { background-color: transparent; }
QGroupBox QCheckBox, QGroupBox QRadioButton { background-color: transparent; }
QLabel#errorLabel { color: #b42318; background-color: transparent; font-weight: 600; }
QLabel#statusLabel { color: #16324f; background-color: transparent; font-weight: 600; }
QLabel#statusLabel[tone="error"] { color: #b42318; }
QLabel#statusLabel[tone="ok"] { color: #1a7f37; }
QGroupBox { background-color: #ffffff; border: 1px solid #d7dde5; border-radius: 6px;
            margin-top: 0px; padding: 26px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: border; subcontrol-position: top left; left: 12px;
                   top: 7px; padding: 0px 2px; color: #16324f; background-color: transparent;
                   font-weight: 700; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {
    background-color: #ffffff; border: 1px solid #c3cbd6; border-radius: 4px;
    padding: 4px 6px; min-height: 20px;
    selection-background-color: #cfe0f3; selection-color: #16324f; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background-color: #eef1f5; color: #6b7785; border-color: #d7dde5; }
QPlainTextEdit:disabled { background-color: #eef1f5; color: #6b7785; }
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border; subcontrol-position: top right; width: 18px;
    border-left: 1px solid #d7dde5; border-top-right-radius: 4px; background-color: #f5f7fa; }
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; subcontrol-position: bottom right; width: 18px;
    border-left: 1px solid #d7dde5; border-bottom-right-radius: 4px; background-color: #f5f7fa; }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #e3eaf3; }
QSpinBox::up-button:disabled, QSpinBox::down-button:disabled,
QDoubleSpinBox::up-button:disabled, QDoubleSpinBox::down-button:disabled {
    background-color: #eef1f5; }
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
                       width: 22px; border-left: 1px solid #d7dde5; }
QComboBox::down-arrow { image: url("@ASSETS@/down_arrow.svg"); width: 10px; height: 10px; }
QComboBox::down-arrow:disabled { image: url("@ASSETS@/down_arrow_disabled.svg"); }
QComboBox QAbstractItemView {
    background-color: #ffffff; color: #1f2933; border: 1px solid #b9c3d0;
    selection-background-color: #2a5687; selection-color: #ffffff; outline: 0; padding: 2px; }
QComboBox QAbstractItemView::item {
    background-color: #ffffff; color: #1f2933; padding: 4px 8px; min-height: 20px; }
QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected { background-color: #2a5687; color: #ffffff; }
QComboBox QAbstractItemView::item:disabled { background-color: #f5f7fa; color: #8a97a6; }
QCheckBox::indicator, QRadioButton::indicator { width: 16px; height: 16px; }
QCheckBox::indicator { border: 1px solid #7b8794; border-radius: 3px;
                       background-color: #ffffff; }
QCheckBox::indicator:hover { border-color: #1f5f99; }
QCheckBox::indicator:checked { background-color: #1f5f99; border-color: #1f5f99;
                               image: url("@ASSETS@/check.svg"); }
QCheckBox::indicator:disabled { background-color: #eef1f5; border-color: #c3cbd6; }
QRadioButton::indicator { border: 1px solid #7b8794; border-radius: 9px;
                          background-color: #ffffff; }
QRadioButton::indicator:hover { border-color: #1f5f99; }
QRadioButton::indicator:checked { background-color: #1f5f99; border-color: #1f5f99;
                                  image: url("@ASSETS@/radio_dot.svg"); }
QRadioButton::indicator:disabled { background-color: #eef1f5; border-color: #c3cbd6; }
QTableWidget { background-color: #ffffff; border: 1px solid #d7dde5; border-radius: 0px;
               gridline-color: #e5e9ef; }
QHeaderView::section { background-color: #eef1f5; color: #334155; border: none;
                       border-bottom: 1px solid #d7dde5; padding: 5px 6px; font-weight: 600; }
QTableCornerButton::section { background-color: #eef1f5; border: none; }
QPushButton { background-color: #ffffff; border: 1px solid #b9c3d0; border-radius: 5px;
              padding: 6px 14px; min-height: 20px; }
QPushButton:hover { background-color: #eef3f9; border-color: #8aa4c4; }
QPushButton:pressed { background-color: #dfe8f2; }
QPushButton:disabled { color: #9aa5b1; background-color: #eef1f5; border-color: #d7dde5; }
QPushButton#primaryButton { background-color: #1f5f99; color: #ffffff;
                            border-color: #1f5f99; font-weight: 600; }
QPushButton#primaryButton:hover { background-color: #184c7a; }
QPushButton#primaryButton:disabled { background-color: #a9bfd4; border-color: #a9bfd4;
                                     color: #f4f7fa; }
QProgressBar { border: 1px solid #c3cbd6; border-radius: 5px; background-color: #ffffff;
               text-align: center; min-height: 20px; }
QProgressBar::chunk { background-color: #2f7fc1; border-radius: 4px; }
QFrame#mapPane { background-color: #ffffff; border: 1px solid #d7dde5; border-radius: 6px; }
QLabel#mapTitle { color: #16324f; background-color: transparent; font-size: 12pt;
                  font-weight: 700; }
QWidget#mapEmpty { background-color: #0f172a; border-radius: 4px; }
QLabel#mapEmptyLabel { color: #cbd5e1; background-color: transparent; font-size: 10pt; }
QWidget#navBar { background-color: #e9edf2; border-top: 1px solid #d7dde5; }
QLabel#stepLabel { color: #4a5568; background-color: transparent; font-weight: 600; }
QPlainTextEdit#logView { font-family: Consolas, "Courier New", monospace; font-size: 9pt; }
QMenuBar { background-color: #16324f; color: #ffffff; }
QMenuBar::item { color: #ffffff; background-color: transparent; padding: 4px 10px; }
QMenuBar::item:selected { background-color: #2a5687; }
QMenuBar::item:pressed { background-color: #1b3f63; }
QMenu { background-color: #ffffff; color: #1f2933; border: 1px solid #b9c3d0; padding: 4px 0; }
QMenu::item { padding: 6px 28px 6px 22px; background-color: transparent; color: #1f2933; }
QMenu::item:selected { background-color: #2a5687; color: #ffffff; }
QMenu::item:disabled { color: #8a97a6; }
QMenu::separator { height: 1px; background-color: #d7dde5; margin: 4px 8px; }
QStatusBar { background-color: #e9edf2; color: #4a5568; border-top: 1px solid #d7dde5; }
QStatusBar QLabel { background-color: transparent; color: #4a5568; }
QToolTip { background-color: #16324f; color: #ffffff; border: 1px solid #16324f;
           padding: 4px 6px; }
QMessageBox { background-color: #f5f7fa; }
QMessageBox QLabel { color: #1f2933; background-color: transparent; }
QScrollBar:vertical { background-color: #eef1f5; width: 12px; margin: 0px; }
QScrollBar::handle:vertical { background-color: #b9c3d0; min-height: 24px;
                              border-radius: 5px; margin: 2px; }
QScrollBar::handle:vertical:hover { background-color: #8aa4c4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background-color: #eef1f5; height: 12px; margin: 0px; }
QScrollBar::handle:horizontal { background-color: #b9c3d0; min-width: 24px;
                                border-radius: 5px; margin: 2px; }
QScrollBar::handle:horizontal:hover { background-color: #8aa4c4; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QAbstractScrollArea::corner { background-color: #eef1f5; }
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
        QPalette.ColorRole.Window: "#f5f7fa",
        QPalette.ColorRole.WindowText: "#1f2933",
        QPalette.ColorRole.Base: "#ffffff",
        QPalette.ColorRole.AlternateBase: "#eef1f5",
        QPalette.ColorRole.Text: "#1f2933",
        QPalette.ColorRole.Button: "#ffffff",
        QPalette.ColorRole.ButtonText: "#1f2933",
        QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.ToolTipBase: "#16324f",
        QPalette.ColorRole.ToolTipText: "#ffffff",
        QPalette.ColorRole.PlaceholderText: "#7b8794",
        QPalette.ColorRole.Highlight: "#2a5687",
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.Link: "#1f5f99",
        QPalette.ColorRole.LinkVisited: "#6b4fa3",
        QPalette.ColorRole.Light: "#ffffff",
        QPalette.ColorRole.Midlight: "#e9edf2",
        QPalette.ColorRole.Mid: "#c3cbd6",
        QPalette.ColorRole.Dark: "#8a97a6",
        QPalette.ColorRole.Shadow: "#5b6b7c",
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    disabled = {
        QPalette.ColorRole.WindowText: "#8a97a6",
        QPalette.ColorRole.Text: "#8a97a6",
        QPalette.ColorRole.ButtonText: "#8a97a6",
        QPalette.ColorRole.Base: "#eef1f5",
        QPalette.ColorRole.Button: "#eef1f5",
        QPalette.ColorRole.Highlight: "#c3cbd6",
        QPalette.ColorRole.HighlightedText: "#f4f7fa",
        QPalette.ColorRole.PlaceholderText: "#a8b2bf",
    }
    for role, value in disabled.items():
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(value))
    return palette


def apply_theme(app: Any) -> None:
    """Force Fusion + light palette + stylesheet so light and dark OS modes look the same."""
    from PySide6.QtGui import QFont

    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)


__all__ = ["ASSET_DIR", "STYLESHEET", "apply_theme", "build_palette", "build_stylesheet"]
