"""QApplication bootstrap and styling for the HeightPipe PySide6 GUI."""

from __future__ import annotations

import logging
import sys
from collections.abc import Sequence

from heightpipe.config import settings as settings_io
from heightpipe.config.settings import Settings
from heightpipe.core.errors import ConfigError
from heightpipe.gui.theme import apply_theme

logger = logging.getLogger(__name__)


def create_app(argv: Sequence[str] | None = None):
    """Return the (single) QApplication, styled and named."""
    from PySide6.QtWidgets import QApplication

    existing = QApplication.instance()
    if existing is not None:
        return existing
    app = QApplication(list(argv) if argv is not None else sys.argv)
    app.setApplicationName("HeightPipe")
    app.setOrganizationName("HeightPipe")
    apply_theme(app)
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
