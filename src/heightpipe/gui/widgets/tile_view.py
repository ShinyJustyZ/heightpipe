"""Zoomable/pannable tile preview widget with NoData highlighting and drag-drawn profiles."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.preview.colormap import DEFAULT_NODATA_COLOR
from heightpipe.preview.hillshade import hillshade_rgba, render_preview


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class TileView(QWidget):
    """Displays one RGBA preview; wheel zooms, right/middle-drag pans, left-drag draws a profile."""

    profileDrawn = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(220, 200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._image: QImage | None = None
        self._image_size: tuple[int, int] = (0, 0)
        self._elev: np.ndarray | None = None
        self._nodata: np.ndarray | None = None
        self._hillshade_only = False
        self._cell_size = 1.0
        self._vmin: float | None = None
        self._vmax: float | None = None
        self._highlight_nodata = True
        self._fit_mode = True
        self._scale = 1.0
        self._offset = QPointF(0.0, 0.0)
        self._message_title = "Select a tile on the map to preview it."
        self._message_detail = ""
        self._profile_start: tuple[float, float] | None = None
        self._profile_end: tuple[float, float] | None = None
        self._hover_point: tuple[float, float] | None = None
        self._drag_mode: str | None = None
        self._drag_start: tuple[float, float] | None = None
        self._drag_current: tuple[float, float] | None = None
        self._last_mouse = QPointF()

    # ------------------------------------------------------------------ content
    def set_array(
        self,
        elev: np.ndarray,
        nodata: np.ndarray,
        *,
        cell_size: float = 1.0,
        vmin: float | None = None,
        vmax: float | None = None,
        hillshade_only: bool = False,
    ) -> None:
        """Render an elevation grid (NoData highlighted) and reset zoom/pan."""
        self._elev = np.asarray(elev, dtype=np.float64).copy()
        self._nodata = np.asarray(nodata, dtype=bool).copy()
        self._cell_size = float(cell_size)
        self._vmin = vmin
        self._vmax = vmax
        self._hillshade_only = bool(hillshade_only)
        self._profile_start = None
        self._profile_end = None
        self._hover_point = None
        self._render_current()
        self.reset_view()

    def _render_current(self) -> None:
        if self._elev is None or self._nodata is None:
            return
        color = DEFAULT_NODATA_COLOR if self._highlight_nodata else None
        if self._hillshade_only:
            rgba = hillshade_rgba(
                self._elev,
                self._nodata,
                cell_size=self._cell_size,
                nodata_color=color,
            )
        else:
            rgba = render_preview(
                self._elev,
                self._nodata,
                cell_size=self._cell_size,
                vmin=self._vmin,
                vmax=self._vmax,
                nodata_color=color,
            )
        self._set_rgba(rgba)

    def _set_rgba(self, rgba: np.ndarray) -> None:
        arr = np.ascontiguousarray(rgba, dtype=np.uint8)
        height, width = arr.shape[:2]
        image = QImage(arr.data, width, height, 4 * width, QImage.Format.Format_RGBA8888)
        self._image = image.copy()
        self._image_size = (width, height)
        self._message_title = ""
        self._message_detail = ""
        if self._fit_mode:
            self._fit_to_widget()
        self.update()

    def set_highlight_nodata(self, enabled: bool) -> None:
        """Toggle magenta NoData highlighting for the current elevation grid."""
        self._highlight_nodata = bool(enabled)
        self._render_current()
        self.update()

    def show_message(self, title: str, detail: str = "") -> None:
        """Replace the image with a centered status/error message (e.g. overflow tile)."""
        self._image = None
        self._image_size = (0, 0)
        self._elev = None
        self._nodata = None
        self._profile_start = None
        self._profile_end = None
        self._hover_point = None
        self._message_title = title
        self._message_detail = detail
        self.update()

    def clear(self, message: str = "Select a tile on the map to preview it.") -> None:
        """Clear the preview and show a neutral placeholder message."""
        self.show_message(message, "")

    def set_profile_line(
        self, start: tuple[float, float] | None, end: tuple[float, float] | None = None
    ) -> None:
        """Draw a persistent profile line between image-space (col, row) coordinates."""
        self._profile_start = start
        self._profile_end = end
        self.update()

    def set_hover_point(self, point: tuple[float, float] | None) -> None:
        """Draw a marker at an image-space (col, row) point (profile hover sync), or clear it."""
        point = (float(point[0]), float(point[1])) if point is not None else None
        if point == self._hover_point:
            return
        self._hover_point = point
        self.update()

    @property
    def has_image(self) -> bool:
        return self._image is not None

    # ------------------------------------------------------------------ view transform
    def reset_view(self) -> None:
        """Fit the image inside the widget and return to auto-fit mode."""
        self._fit_mode = True
        self._fit_to_widget()
        self.update()

    def _fit_to_widget(self) -> None:
        if self._image is None:
            return
        width, height = self._image_size
        margin = 8.0
        avail_w = max(1.0, self.width() - 2.0 * margin)
        avail_h = max(1.0, self.height() - 2.0 * margin)
        self._scale = min(avail_w / max(1, width), avail_h / max(1, height))
        self._offset = QPointF(
            (self.width() - width * self._scale) / 2.0,
            (self.height() - height * self._scale) / 2.0,
        )

    def _clampped_offset(self, offset: QPointF) -> QPointF:
        if self._image is None:
            return offset
        width, height = self._image_size
        img_w, img_h = width * self._scale, height * self._scale
        keep = 40.0
        min_x = keep - img_w
        max_x = self.width() - keep
        min_y = keep - img_h
        max_y = self.height() - keep
        x = _clamp(offset.x(), min_x, max_x) if img_w > keep else offset.x()
        y = _clamp(offset.y(), min_y, max_y) if img_h > keep else offset.y()
        return QPointF(x, y)

    def _widget_to_image(self, pos: QPointF) -> tuple[float, float]:
        width, height = self._image_size
        x = (pos.x() - self._offset.x()) / self._scale
        y = (pos.y() - self._offset.y()) / self._scale
        return _clamp(x, 0.0, max(0, width - 1)), _clamp(y, 0.0, max(0, height - 1))

    def _image_to_widget(self, point: tuple[float, float]) -> QPointF:
        return QPointF(
            self._offset.x() + point[0] * self._scale,
            self._offset.y() + point[1] * self._scale,
        )

    # ------------------------------------------------------------------ events
    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        if self._fit_mode:
            self._fit_to_widget()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._image is None:
            return
        if self._fit_mode:
            self._fit_to_widget()
        delta = event.angleDelta().y() or event.angleDelta().x()
        if delta == 0:
            return
        cursor = event.position()
        img_x, img_y = self._widget_to_image(cursor)
        factor = 1.25 if delta > 0 else 0.8
        new_scale = _clamp(self._scale * factor, 0.2, 64.0)
        self._scale = new_scale
        self._fit_mode = False
        offset = QPointF(cursor.x() - img_x * new_scale, cursor.y() - img_y * new_scale)
        self._offset = self._clampped_offset(offset)
        self.update()
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._image is None:
            return
        button = event.button()
        if button == Qt.MouseButton.LeftButton:
            self._drag_mode = "profile"
            self._drag_start = self._widget_to_image(event.position())
            self._drag_current = self._drag_start
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif button in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._drag_mode = "pan"
            self._last_mouse = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            return
        event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag_mode == "pan":
            if self._fit_mode:
                self._fit_to_widget()
                self._fit_mode = False
            delta = event.position() - self._last_mouse
            self._last_mouse = event.position()
            self._offset = self._clampped_offset(self._offset + delta)
            self.update()
            event.accept()
            return
        if self._drag_mode == "profile":
            self._drag_current = self._widget_to_image(event.position())
            self.update()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag_mode == "profile" and self._drag_start and self._drag_current:
            start_widget = self._image_to_widget(self._drag_start)
            end_widget = self._image_to_widget(self._drag_current)
            distance = (end_widget - start_widget).manhattanLength()
            if distance >= 3.0:
                self._profile_start = self._drag_start
                self._profile_end = self._drag_current
                self.profileDrawn.emit((self._drag_start, self._drag_current))
        self._drag_mode = None
        self._drag_start = None
        self._drag_current = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_R and self._image is not None:
            self.reset_view()
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rounded = QPainterPath()
        rounded.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10.0, 10.0)
        painter.setClipPath(rounded)
        painter.fillRect(self.rect(), QColor("#111827"))
        if self._image is None:
            flags_center = (
                Qt.AlignmentFlag.AlignHCenter.value
                | Qt.AlignmentFlag.AlignTop.value
                | Qt.TextFlag.TextWordWrap.value
            )
            outer = QRectF(18, 24, max(10, self.width() - 36), max(10, self.height() - 48))
            title_h = max(26.0, min(70.0, outer.height() * 0.28))
            is_error = any(
                word in self._message_title.lower()
                for word in ("cannot", "failed", "overflow", "rejected", "error", "no tiles")
            )
            painter.setPen(QColor("#fca5a5" if is_error else "#e2e8f0"))
            painter.drawText(
                QRectF(outer.left(), outer.top(), outer.width(), title_h),
                flags_center,
                self._message_title,
            )
            if self._message_detail:
                painter.setPen(QColor("#cbd5e1"))
                top = outer.top() + title_h + 8.0
                detail_rect = QRectF(
                    outer.left(), top, outer.width(), max(10.0, outer.bottom() - top)
                )
                painter.drawText(detail_rect, flags_center, self._message_detail)
            painter.setClipping(False)
            painter.setPen(QPen(QColor("#1f2937"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rounded.boundingRect(), 10.0, 10.0)
            painter.end()
            return
        width, height = self._image_size
        target = QRectF(
            self._offset.x(), self._offset.y(), width * self._scale, height * self._scale
        )
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self._scale < 1.5)
        painter.drawImage(target, self._image)
        painter.setPen(QPen(QColor("#334155"), 1))
        painter.drawRect(target)
        line_end = self._drag_current if self._drag_mode == "profile" else self._profile_end
        line_start = self._drag_start if self._drag_mode == "profile" else self._profile_start
        if line_start is not None and line_end is not None:
            p1 = self._image_to_widget(line_start)
            p2 = self._image_to_widget(line_end)
            painter.setPen(QPen(QColor("#00e5ff"), 2))
            painter.drawLine(p1, p2)
            painter.setBrush(QColor("#fde047"))
            painter.setPen(QPen(QColor("#0f172a"), 1))
            for point in (p1, p2):
                painter.drawEllipse(point, 3.5, 3.5)
        if self._hover_point is not None:
            hover = self._image_to_widget(self._hover_point)
            painter.setPen(QPen(QColor("#ffffff"), 2))
            painter.setBrush(QColor("#f97316"))
            painter.drawEllipse(hover, 5.0, 5.0)
            painter.setPen(QPen(QColor("#f97316"), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(hover, 9.0, 9.0)
        painter.end()
