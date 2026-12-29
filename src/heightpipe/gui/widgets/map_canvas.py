"""Interactive map canvas base: world-space pan/zoom, optional basemap and offline fallback."""

from __future__ import annotations

import contextlib

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from heightpipe.gui import basemap
from heightpipe.gui.widgets.basemap_store import BasemapTileStore, shared_basemap_store
from heightpipe.gui.widgets.map_attribution import MapAttribution
from heightpipe.gui.widgets.map_context_menu import show_coordinate_menu

BACKDROP = QColor("#0f172a")
FALLBACK_GRID = QColor("#1e293b")
DRAG_THRESHOLD = 4.0


class MapCanvas(QWidget):
    """Pan/zoom map canvas in normalised Web-Mercator coordinates with an optional basemap.

    Subclasses provide `_has_content`, `paint_overlay` and optionally `_on_click`/`_on_hover`.
    Wheel zooms around the cursor, any-button drag pans, a plain left click emits `_on_click`,
    right click copies coordinates, and R resets the view to fit. When basemap tiles are
    unavailable (offline, cache empty) a plain dark grid is painted instead and tile load
    errors are silently ignored.
    """

    viewChanged = Signal()
    coordinatesCopied = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.transform = basemap.ViewTransform()
        self._fit_bounds: tuple[float, float, float, float] | None = None
        self._fit_mode = True
        self._basemap_enabled = False
        self._basemap_opacity = 0.65
        self._store: BasemapTileStore | None = None
        self._tiles_drawn = False
        self._attribution = basemap.BASEMAP_ATTRIBUTION
        self._attribution_url = basemap.BASEMAP_ATTRIBUTION_URL
        self._issue_url = basemap.BASEMAP_ISSUE_URL
        self._attribution_overlay = MapAttribution(self)
        self._drag_button: Qt.MouseButton | None = None
        self._drag_origin = QPointF()
        self._drag_last = QPointF()
        self._dragging = False

    # ------------------------------------------------------------------ view transform
    def set_fit_bounds(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """World-space rect the view fits when `fit_view` is called."""
        self._fit_bounds = (float(x0), float(y0), float(x1), float(y1))

    def fit_view(self) -> None:
        """Fit the configured bounds inside the widget (the 'reset view' action)."""
        self.transform.width = float(max(1, self.width()))
        self.transform.height = float(max(1, self.height()))
        if self._fit_bounds is not None:
            self.transform.fit(*self._fit_bounds)
        self._fit_mode = True
        self.update()

    def is_fit_mode(self) -> bool:
        return self._fit_mode

    # ------------------------------------------------------------------ basemap
    def set_basemap(self, enabled: bool, store: BasemapTileStore | None = None) -> None:
        """Enable/disable the tile basemap layer (uses a lazily created shared store)."""
        enabled = bool(enabled)
        if enabled:
            if store is None:
                store = shared_basemap_store()
            if self._store is not store:
                if self._store is not None:
                    with contextlib.suppress(RuntimeError, TypeError):
                        self._store.tileReady.disconnect(self._on_tile_ready)
                self._store = store
                self._store.tileReady.connect(self._on_tile_ready)
        self._basemap_enabled = enabled
        if not enabled:
            self._attribution_overlay.hide()
        self.update()

    @property
    def basemap_enabled(self) -> bool:
        return self._basemap_enabled

    def set_basemap_opacity(self, opacity: float) -> None:
        """Set the basemap layer opacity in [0, 1] (attribution stays fully visible)."""
        self._basemap_opacity = max(0.0, min(1.0, float(opacity)))
        self.update()

    @property
    def basemap_opacity(self) -> float:
        return self._basemap_opacity

    @property
    def basemap_store(self) -> BasemapTileStore | None:
        return self._store if self._basemap_enabled else None

    @property
    def attribution_overlay(self) -> MapAttribution:
        """The clickable credit overlay child widget (for layout/tests)."""
        return self._attribution_overlay

    def set_attribution(self, text: str, attribution_url: str = "", issue_url: str = "") -> None:
        """Set provider credit text and links shown with the basemap layer."""
        self._attribution = str(text)
        self._attribution_url = str(attribution_url)
        self._issue_url = str(issue_url)
        self._sync_attribution()
        self.update()

    def attribution_reserved_height(self) -> int:
        """Height occupied by the attribution overlay (used to keep the hint clear of it)."""
        if not self._attribution_overlay.isVisible():
            return 0
        return self._attribution_overlay.height() + 8

    def _on_tile_ready(self) -> None:
        self.update()

    # ------------------------------------------------------------------ subclass hooks
    def _has_content(self) -> bool:
        return True

    def paint_empty(self, painter: QPainter) -> None:
        """Override to draw a placeholder when `_has_content` is False."""

    def paint_overlay(self, painter: QPainter) -> None:
        """Override to draw content on top of the basemap."""

    def _on_click(self, _pos: QPointF) -> None:
        """Left click without dragging."""

    def _on_hover(self, _pos: QPointF) -> None:
        """Mouse moved without a button held."""

    # ------------------------------------------------------------------ events
    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.transform.width = float(max(1, self.width()))
        self.transform.height = float(max(1, self.height()))
        if self._fit_mode:
            self.fit_view()
        self._sync_attribution()

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self._has_content():
            return
        delta = event.angleDelta().y() or event.angleDelta().x()
        if delta == 0:
            return
        pos = event.position()
        self.transform.width = float(max(1, self.width()))
        self.transform.height = float(max(1, self.height()))
        self.transform.zoom_at(pos.x(), pos.y(), 1.25 if delta > 0 else 0.8)
        self._fit_mode = False
        self.update()
        self.viewChanged.emit()
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not self._has_content():
            super().mousePressEvent(event)
            return
        if event.button() in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.MiddleButton,
        ):
            self._drag_button = event.button()
            self._drag_origin = event.position()
            self._drag_last = event.position()
            self._dragging = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag_button is not None:
            pos = event.position()
            if not self._dragging:
                moved = (pos - self._drag_origin).manhattanLength()
                if moved >= DRAG_THRESHOLD:
                    self._dragging = True
                    self._fit_mode = False
                    self.setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._dragging:
                delta = pos - self._drag_last
                self._drag_last = pos
                self.transform.pan_pixels(delta.x(), delta.y())
                self.update()
                self.viewChanged.emit()
            event.accept()
            return
        self._on_hover(event.position())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._drag_button is not None and event.button() == self._drag_button:
            button = self._drag_button
            dragging = self._dragging
            self._drag_button = None
            self._dragging = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            if not dragging and button == Qt.MouseButton.LeftButton:
                self._on_click(event.position())
            elif not dragging and button == Qt.MouseButton.RightButton:
                message = show_coordinate_menu(
                    self.transform,
                    event.position(),
                    self,
                    self.mapToGlobal(event.position().toPoint()),
                )
                if message:
                    self.coordinatesCopied.emit(message)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_R and self._has_content():
            self.fit_view()
            event.accept()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), BACKDROP)
        if self._has_content():
            self._tiles_drawn = False
            self._paint_basemap(painter)
            self.paint_overlay(painter)
        else:
            self.paint_empty(painter)
        painter.end()
        self._sync_attribution()

    def _paint_basemap(self, painter: QPainter) -> None:
        store = self.basemap_store
        if store is None:
            return
        zoom = basemap.pick_tile_zoom(self.transform.scale)
        x0, y0, x1, y1 = self.transform.visible_world()
        tiles = basemap.visible_tiles(zoom, x0, y0, x1, y1)
        if not tiles:
            return
        self._paint_fallback_grid(painter, zoom, tiles)
        painter.save()
        painter.setOpacity(self._basemap_opacity)
        try:
            for tx, ty in tiles:
                pm = store.pixmap(zoom, tx, ty)
                if pm is None or pm.isNull():
                    continue
                wx0, wy0, wx1, wy1 = basemap.tile_world_rect(zoom, tx, ty)
                sx0, sy0 = self.transform.world_to_screen(wx0, wy0)
                sx1, sy1 = self.transform.world_to_screen(wx1, wy1)
                target = QRectF(sx0, sy0, sx1 - sx0, sy1 - sy0)
                painter.drawPixmap(target, pm, QRectF(pm.rect()))
                self._tiles_drawn = True
        finally:
            painter.restore()

    def _paint_fallback_grid(
        self, painter: QPainter, zoom: int, tiles: list[tuple[int, int]]
    ) -> None:
        """Plain grid drawn under/placeholder for basemap tiles (works fully offline)."""
        painter.setPen(QPen(FALLBACK_GRID, 1.0))
        for tx, ty in tiles:
            wx0, wy0, wx1, wy1 = basemap.tile_world_rect(zoom, tx, ty)
            sx0, sy0 = self.transform.world_to_screen(wx0, wy0)
            sx1, sy1 = self.transform.world_to_screen(wx1, wy1)
            painter.drawRect(QRectF(sx0, sy0, sx1 - sx0, sy1 - sy0))

    def _sync_attribution(self) -> None:
        overlay = self._attribution_overlay
        if not self._basemap_enabled or not self._has_content():
            overlay.hide()
            return
        if self._tiles_drawn:
            overlay.set_credits(self._attribution, self._attribution_url, self._issue_url)
        else:
            overlay.set_offline()
        overlay.place(self.width(), self.height())


__all__ = ["MapCanvas"]
