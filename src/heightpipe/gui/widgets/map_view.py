"""Tile-grid map widget: status colors, bounds overlay and clickable tile cells."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.pipeline.preview_stage import (
    STATUS_EMPTY,
    STATUS_FAILED,
    STATUS_MISSING,
    STATUS_OVERFLOW,
    STATUS_READY,
    DatasetPreviewModel,
)

STATUS_COLORS = {
    STATUS_READY: QColor("#2f7fc1"),
    STATUS_EMPTY: QColor("#94a3b8"),
    STATUS_OVERFLOW: QColor("#dc2626"),
    STATUS_FAILED: QColor("#b45309"),
    STATUS_MISSING: QColor("#eab308"),
}


class MapView(QWidget):
    """Paints the planned tile grid, dataset bounds outline and emits tile clicks."""

    tileClicked = Signal(int, int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(190)
        self.setMaximumHeight(280)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model: DatasetPreviewModel | None = None
        self._selected: tuple[int, int] | None = None
        self._grid_rect = QRectF()
        self._cell_w = 1.0
        self._cell_h = 1.0
        self._by_tile: dict[tuple[int, int], object] = {}

    def set_model(
        self,
        model: DatasetPreviewModel | None,
        selected: tuple[int, int] | None = None,
    ) -> None:
        """Display a preview model and select a tile (if present in the plan)."""
        self._model = model
        self._selected = selected
        self._by_tile = {(entry.x, entry.y): entry for entry in model.entries} if model else {}
        self.update()

    def set_selected(self, selected: tuple[int, int] | None) -> None:
        """Highlight one tile cell."""
        self._selected = selected
        self.update()

    def _layout_grid(self) -> None:
        if self._model is None:
            self._grid_rect = QRectF()
            return
        tr = self._model.plan.tile_range
        cols, rows = tr.columns, tr.rows
        margin = 12.0
        avail_w = max(1.0, self.width() - 2.0 * margin)
        avail_h = max(1.0, self.height() - 2.0 * margin)
        cell = min(avail_w / cols, avail_h / rows)
        grid_w, grid_h = cols * cell, rows * cell
        left = (self.width() - grid_w) / 2.0
        top = (self.height() - grid_h) / 2.0
        self._grid_rect = QRectF(left, top, grid_w, grid_h)
        self._cell_w = cell
        self._cell_h = cell

    def _cell_at(self, pos: QPointF) -> tuple[int, int] | None:
        if self._model is None or self._grid_rect.isEmpty():
            return None
        if not self._grid_rect.contains(pos):
            return None
        tr = self._model.plan.tile_range
        col = int(math.floor((pos.x() - self._grid_rect.left()) / self._cell_w))
        row = int(math.floor((pos.y() - self._grid_rect.top()) / self._cell_h))
        col = max(0, min(tr.columns - 1, col))
        row = max(0, min(tr.rows - 1, row))
        return tr.min_x + col, tr.min_y + row

    def _tile_rect(self, x: int, y: int) -> QRectF:
        tr = self._model.plan.tile_range
        col, row = x - tr.min_x, y - tr.min_y
        return QRectF(
            self._grid_rect.left() + col * self._cell_w,
            self._grid_rect.top() + row * self._cell_h,
            self._cell_w,
            self._cell_h,
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            cell = self._cell_at(event.position())
            if cell is not None:
                self._selected = cell
                self.tileClicked.emit(cell[0], cell[1])
                self.update()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        cell = self._cell_at(event.position())
        if cell is None or self._model is None:
            self.setToolTip("")
        else:
            entry = self._by_tile.get(cell)
            if entry is not None:
                span = ""
                if entry.elevation_range is not None:
                    span = f" · z {entry.min_elevation:.2f}..{entry.max_elevation:.2f} m"
                self.setToolTip(f"Tile x={entry.x}, y={entry.y} — {entry.label}{span}")
        super().mouseMoveEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0f172a"))
        if self._model is None:
            painter.setPen(QColor("#cbd5e1"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "No tile map yet — run tiling or adjust the plan.",
            )
            painter.end()
            return
        self._layout_grid()
        tr = self._model.plan.tile_range
        draw_grid = self._cell_w >= 3.0
        grid_pen = QPen(QColor("#334155"), 0.5)
        if draw_grid:
            painter.setPen(grid_pen)
        for entry in self._model.entries:
            rect = self._tile_rect(entry.x, entry.y)
            painter.fillRect(rect, STATUS_COLORS.get(entry.status, QColor("#64748b")))
            if draw_grid:
                painter.drawRect(rect)
        fx0, fy0, fx1, fy1 = self._model.bounds_fraction
        overlay = QRectF(
            self._grid_rect.left() + fx0 * self._grid_rect.width(),
            self._grid_rect.top() + fy0 * self._grid_rect.height(),
            (fx1 - fx0) * self._grid_rect.width(),
            (fy1 - fy0) * self._grid_rect.height(),
        )
        painter.setPen(QPen(QColor("#fbbf24"), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(overlay)
        if self._selected is not None:
            sx, sy = self._selected
            if tr.min_x <= sx <= tr.max_x and tr.min_y <= sy <= tr.max_y:
                selected_rect = self._tile_rect(sx, sy).adjusted(
                    -1.5 if self._cell_w >= 4 else 0,
                    -1.5 if self._cell_h >= 4 else 0,
                    1.5 if self._cell_w >= 4 else 1,
                    1.5 if self._cell_h >= 4 else 1,
                )
                painter.setPen(QPen(QColor("#ffffff"), 2))
                painter.drawRect(selected_rect)
        painter.end()
