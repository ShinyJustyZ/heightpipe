"""Slim top stepper: pill steps under the header with done/active/upcoming states."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget


class WizardStepper(QFrame):
    """Pill-style progress bar showing every wizard step at a glance."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stepperWrap")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(24, 6, 24, 6)
        self._layout.setSpacing(6)
        self._layout.addStretch(1)

    def set_state(self, labels: Sequence[str], current_index: int) -> None:
        """Rebuild the pills for the visible wizard steps and highlight the active one."""
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        names = [str(label) for label in labels]
        current = max(0, min(len(names) - 1, int(current_index)))
        self._layout.addStretch(1)
        for position, label in enumerate(names):
            if position < current:
                state = "done"
                text = f"✓ {position + 1} {label}"
            elif position == current:
                state = "active"
                text = f"{position + 1} {label}"
            else:
                state = "todo"
                text = f"{position + 1} {label}"
            pill = QLabel(text)
            pill.setObjectName("stepPill")
            pill.setProperty("state", state)
            self._layout.addWidget(pill)
            if position < len(names) - 1:
                arrow = QLabel("›")
                arrow.setObjectName("stepArrow")
                self._layout.addWidget(arrow)
        self._layout.addStretch(1)


__all__ = ["WizardStepper"]
