"""Splitter with a subtle 1px divider line and a small centered grip pill on hover."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSplitter, QSplitterHandle


class GripHandle(QSplitterHandle):
    """Custom horizontal splitter handle: thin line plus centered pill highlight."""

    def __init__(self, orientation: Qt.Orientation, parent: QSplitter) -> None:
        super().__init__(orientation, parent)
        self._hover = False
        self.setMouseTracking(True)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        mid_x = self.width() / 2.0
        line_color = QColor("#93c5fd") if self._hover else QColor("#e2e8f0")
        painter.setPen(line_color)
        painter.drawLine(int(mid_x), 0, int(mid_x), self.height())
        pill_w, pill_h = 4.0, 44.0
        top = max(12.0, (self.height() - pill_h) / 2.0)
        pill = QRectF(mid_x - pill_w / 2.0, top, pill_w, pill_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#60a5fa") if self._hover else QColor("#cbd5e1"))
        painter.drawRoundedRect(pill, pill_w / 2.0, pill_w / 2.0)
        painter.end()


class StyledSplitter(QSplitter):
    """QSplitter variant using GripHandle for the horizontal form/map divider."""

    def createHandle(self) -> QSplitterHandle:  # noqa: N802 - Qt override
        return GripHandle(self.orientation(), self)


__all__ = ["GripHandle", "StyledSplitter"]
