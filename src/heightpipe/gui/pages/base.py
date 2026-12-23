"""Common base class for the wizard pages (state access, validation hooks, signals)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from heightpipe.gui.state import WizardState


class WizardPage(QWidget):
    """One step of the wizard; MainWindow drives refresh/validate/on_enter/on_leave."""

    changed = Signal()
    busy_changed = Signal(bool)

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state

    def refresh(self) -> None:
        """Reload widgets from the shared wizard state."""

    def apply(self) -> None:
        """Copy widget values into the shared wizard state before validation."""

    def validate(self) -> str | None:
        """Return an error message when the page is not ready to advance, else None."""
        return None

    def on_enter(self) -> None:
        """Called when the page becomes the current page."""
        self.refresh()

    def on_leave(self) -> bool:
        """Called before leaving the page; return False to stay."""
        return True

    def shutdown(self) -> None:
        """Cancel background work and release threads on window close."""
