"""QApplication bootstrap and styling for the HeightPipe PySide6 GUI."""

from __future__ import annotations

import logging
import sys
from collections.abc import Sequence

from heightpipe.config import settings as settings_io
from heightpipe.config.settings import Settings
from heightpipe.core.errors import ConfigError

logger = logging.getLogger(__name__)

STYLESHEET = """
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
            margin-top: 10px; padding: 8px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px;
                   color: #16324f; background-color: transparent; font-weight: 700; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {
    background-color: #ffffff; border: 1px solid #c3cbd6; border-radius: 4px;
    padding: 4px 6px; min-height: 20px;
    selection-background-color: #cfe0f3; selection-color: #16324f; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background-color: #eef1f5; color: #6b7785; border-color: #d7dde5; }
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
QComboBox::drop-down { subcontrol-origin: border; subcontrol-position: top right;
                       width: 22px; border-left: 1px solid #d7dde5; }
QComboBox::down-arrow {
    width: 0px; height: 0px; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-top: 5px solid #4a5568; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    width: 0px; height: 0px; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-bottom: 5px solid #4a5568; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    width: 0px; height: 0px; border-left: 4px solid transparent;
    border-right: 4px solid transparent; border-top: 5px solid #4a5568; }
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled,
QDoubleSpinBox::up-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {
    border-bottom-color: #a8b2bf; border-top-color: #a8b2bf; }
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
"""


def create_app(argv: Sequence[str] | None = None):
    """Return the (single) QApplication, styled and named."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    existing = QApplication.instance()
    if existing is not None:
        return existing
    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName("HeightPipe")
    app.setOrganizationName("HeightPipe")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)
    return app


def main(argv: Sequence[str] | None = None) -> int:
    """Launch the HeightPipe desktop GUI; returns the Qt event-loop exit code."""
    try:
        import PySide6  # noqa: F401
    except ImportError:
        print(
            "error: the HeightPipe GUI requires PySide6 — install it with "
            '`uv pip install -e ".[gui]"` (or use the headless CLI: '
            "python -m heightpipe.cli --help)",
            file=sys.stderr,
        )
        return 1
    from heightpipe.gui.main_window import MainWindow

    app = create_app(argv)
    load_error: str | None = None
    try:
        settings = settings_io.load()
    except ConfigError as exc:
        load_error = str(exc)
        settings = Settings()
    window = MainWindow(settings=settings)
    window.show()
    if load_error:
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning(
            window,
            "Settings not loaded",
            f"Could not load your settings file:\n{load_error}\n\nDefault settings are used.",
        )
    return int(app.exec())
