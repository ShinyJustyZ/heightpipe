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
QMainWindow, QWidget { background: #f5f7fa; color: #1f2933; }
QWidget#appHeader { background: #16324f; }
QLabel#appTitle { color: #ffffff; font-size: 17pt; font-weight: 700; }
QLabel#appSubtitle { color: #c9d6e8; }
QLabel#pageTitle { font-size: 15pt; font-weight: 700; color: #16324f; }
QLabel#pageIntro { color: #4a5568; }
QLabel#hintLabel { color: #5b6b7c; font-size: 9pt; }
QLabel#errorLabel { color: #b42318; font-weight: 600; }
QLabel#statusLabel { color: #16324f; font-weight: 600; }
QLabel#statusLabel[tone="error"] { color: #b42318; }
QLabel#statusLabel[tone="ok"] { color: #1a7f37; }
QGroupBox { background: #ffffff; border: 1px solid #d7dde5; border-radius: 6px;
            margin-top: 12px; padding: 10px 10px 8px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px;
                   color: #16324f; font-weight: 700; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTableWidget {
    background: #ffffff; border: 1px solid #c3cbd6; border-radius: 4px;
    padding: 4px 6px; selection-background-color: #cfe0f3; selection-color: #16324f; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {
    background: #eef1f5; color: #8a97a6; }
QPushButton { background: #ffffff; border: 1px solid #b9c3d0; border-radius: 5px;
              padding: 6px 14px; }
QPushButton:hover { background: #eef3f9; border-color: #8aa4c4; }
QPushButton:disabled { color: #9aa5b1; background: #eef1f5; border-color: #d7dde5; }
QPushButton#primaryButton { background: #1f5f99; color: #ffffff;
                            border-color: #1f5f99; font-weight: 600; }
QPushButton#primaryButton:hover { background: #184c7a; }
QPushButton#primaryButton:disabled { background: #a9bfd4; border-color: #a9bfd4; }
QProgressBar { border: 1px solid #c3cbd6; border-radius: 5px; background: #ffffff;
               text-align: center; min-height: 20px; }
QProgressBar::chunk { background: #2f7fc1; border-radius: 4px; }
QWidget#navBar { background: #e9edf2; border-top: 1px solid #d7dde5; }
QLabel#stepLabel { color: #4a5568; font-weight: 600; }
QPlainTextEdit#logView { font-family: Consolas, "Courier New", monospace; font-size: 9pt; }
QMenuBar { background: #16324f; color: #ffffff; }
QMenuBar::item { color: #ffffff; background: transparent; padding: 4px 10px; }
QMenuBar::item:selected { background: #2a5687; }
QStatusBar { background: #e9edf2; color: #4a5568; }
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
    app.setApplicationDisplayName("HeightPipe")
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
