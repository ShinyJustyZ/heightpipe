"""Common base class for the wizard pages (state access, validation hooks, signals)."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QWidget

from heightpipe.gui.state import WizardState


class WizardPage(QWidget):
    """One step of the wizard; MainWindow drives refresh/validate/on_enter/on_leave."""

    changed = Signal()
    busy_changed = Signal(bool)
    map_caption_changed = Signal(str)

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._map_caption = ""

    def map_caption(self) -> str:
        """Caption shown under this page's side map in the persistent map pane."""
        return self._map_caption

    def _set_map_caption(self, text: str) -> None:
        self._map_caption = text
        self.map_caption_changed.emit(text)

    def set_step_heading(self, text: str) -> None:
        """Update the page's visible title (step numbers change when LiDAR is skipped)."""
        label = self.findChild(QLabel, "pageTitle")
        if label is not None:
            label.setText(text)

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
