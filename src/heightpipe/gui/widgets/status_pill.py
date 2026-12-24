"""Status pills/banners: soft green/amber/red badges for tables and page outcomes."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QStyle, QStyledItemDelegate

# tone -> (background, foreground, border)
PILL_COLORS = {
    "ok": ("#dcfce7", "#166534", "#86efac"),
    "warning": ("#fef3c7", "#92400e", "#fcd34d"),
    "error": ("#fee2e2", "#b91c1c", "#fca5a5"),
    "neutral": ("#f1f5f9", "#475569", "#cbd5e1"),
    "purple": ("#f3e8ff", "#7e22ce", "#d8b4fe"),
}


def pill_tone(text: str, *, kind: str = "verify") -> str | None:
    """Map a status/issue label to a pill tone (None = leave as plain text)."""
    value = str(text or "").strip()
    lowered = value.lower()
    if value == "OK":
        return "ok"
    if kind == "files":
        if any(word in lowered for word in ("no crs", "missing", "unknown", "error")):
            return "error"
        if "flipped" in lowered:
            return "warning"
        return None
    if lowered in ("corrupt", "failed"):
        return "error"
    if lowered == "missing":
        return "warning"
    if lowered == "unexpected":
        return "purple"
    if lowered in ("skipped empty", "skipped_empty"):
        return "neutral"
    return None


def pill_text(text: str) -> str:
    """Display text inside the pill (check mark for clean OK rows)."""
    return "✓ OK" if str(text).strip() == "OK" else str(text).strip()


class StatusPillDelegate(QStyledItemDelegate):
    """Paint a rounded soft-colored pill for status/issue cells (no cell widgets)."""

    def __init__(self, parent=None, *, kind: str = "verify") -> None:
        super().__init__(parent)
        self._kind = kind

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor("#e0ecfb"))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(option.rect, QColor("#f8fafc"))
        text = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        tone = pill_tone(text, kind=self._kind)
        if tone is None:
            painter.setPen(QColor("#475569"))
            painter.setFont(option.font)
            painter.drawText(
                option.rect.adjusted(8, 0, -8, 0),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                text,
            )
            painter.restore()
            return
        background, foreground, border = PILL_COLORS[tone]
        shown = pill_text(text)
        metrics = option.fontMetrics
        width = metrics.horizontalAdvance(shown) + 18
        width = min(width, max(12, option.rect.width() - 10))
        height = min(22, max(14, option.rect.height() - 6))
        rect = QRectF(
            option.rect.left() + 5,
            option.rect.top() + (option.rect.height() - height) / 2.0,
            width,
            height,
        )
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(background))
        painter.drawRoundedRect(rect, height / 2.0, height / 2.0)
        painter.setPen(QColor(foreground))
        font = option.font
        font.setBold(True)
        painter.setFont(font)
        elided = metrics.elidedText(
            shown, Qt.TextElideMode.ElideRight, max(1, int(rect.width()) - 12)
        )
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, elided)
        painter.restore()


class StatusBanner(QLabel):
    """Soft colored outcome banner used at the top of the inspect, run and verify pages."""

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("statusBanner")
        self.setWordWrap(True)
        self.setProperty("tone", "neutral")

    def set_tone(self, tone: str) -> None:
        tone = tone if tone in ("ok", "warning", "error", "info", "neutral") else "neutral"
        if self.property("tone") != tone:
            self.setProperty("tone", tone)
            self.style().unpolish(self)
            self.style().polish(self)

    def set_banner(self, text: str, tone: str = "neutral") -> None:
        self.setText(text)
        self.set_tone(tone)


__all__ = [
    "PILL_COLORS",
    "StatusBanner",
    "StatusPillDelegate",
    "pill_text",
    "pill_tone",
]
