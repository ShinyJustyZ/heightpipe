"""Compact stat-chip strip: bold headline numbers on top, muted labels below."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget


class StatChips(QWidget):
    """Horizontal strip of small stat tiles built from (value, label) pairs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._chips: list[QFrame] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def set_stats(self, stats: Sequence[tuple[str, str]]) -> None:
        """Replace the current chips with new (value, label) tiles."""
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._chips.clear()
        items = [(str(value), str(label)) for value, label in stats]
        if not items:
            self._layout.addStretch(1)
            return
        for value, label in items:
            chip = QFrame()
            chip.setObjectName("statChip")
            chip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            column = QVBoxLayout(chip)
            column.setContentsMargins(10, 7, 10, 7)
            column.setSpacing(1)
            value_label = QLabel(value)
            value_label.setObjectName("statValue")
            text_label = QLabel(label)
            text_label.setObjectName("statLabel")
            text_label.setWordWrap(True)
            column.addWidget(value_label)
            column.addWidget(text_label)
            self._layout.addWidget(chip, 1)
            self._chips.append(chip)

    def clear(self) -> None:
        self.set_stats(())

    def count(self) -> int:
        return len(self._chips)


__all__ = ["StatChips"]
