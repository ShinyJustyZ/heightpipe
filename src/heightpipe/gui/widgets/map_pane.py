"""Persistent side map pane: stacked page maps, basemap toggle, caption and empty state."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class EmptyMapArt(QWidget):
    """Subtle grid + map-pin illustration for the empty map placeholder."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(118)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(240, 118)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = min(230.0, max(160.0, self.width() - 24.0))
        left = (self.width() - width) / 2.0
        top = 8.0
        height = 88.0
        plate = QRectF(left, top, width, height)
        clip = QPainterPath()
        clip.addRoundedRect(plate, 10.0, 10.0)
        painter.setClipPath(clip)
        painter.fillRect(plate, QColor("#f8fafc"))
        painter.setPen(QPen(QColor("#dbe4ee"), 1))
        for index in range(1, 8):
            x = plate.left() + plate.width() * index / 8.0
            painter.drawLine(QPointF(x, plate.top()), QPointF(x, plate.bottom()))
        for index in range(1, 4):
            y = plate.top() + plate.height() * index / 4.0
            painter.drawLine(QPointF(plate.left(), y), QPointF(plate.right(), y))
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#cbd5e1"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(plate, 10.0, 10.0)
        cx, cy = plate.center().x(), plate.top() + 34.0
        painter.setPen(QPen(QColor("#93c5fd"), 1.5))
        painter.setBrush(QColor("#dbeafe"))
        painter.drawEllipse(QPointF(cx, cy), 19.0, 19.0)
        pin = QPainterPath()
        pin.moveTo(cx, cy - 12.0)
        pin.cubicTo(cx + 11.0, cy - 2.0, cx + 9.0, cy + 11.0, cx, cy + 16.0)
        pin.cubicTo(cx - 9.0, cy + 11.0, cx - 11.0, cy - 2.0, cx, cy - 12.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#1d63b8"))
        painter.drawPath(pin)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QPointF(cx, cy - 2.0), 4.2, 4.2)
        painter.end()


class MapPane(QFrame):
    """Right-hand map pane shared by the wizard pages (one stacked view per page)."""

    basemapToggled = Signal(bool)
    opacityChanged = Signal(int)
    tileOpacityChanged = Signal(int)
    coordinatesCopied = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("mapPane")
        self.setMinimumWidth(300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        self.title_label = QLabel("Map")
        self.title_label.setObjectName("mapTitle")
        layout.addWidget(self.title_label)

        self.stack = QStackedWidget()
        self.stack.setObjectName("mapStack")
        self.empty_widget = QWidget()
        self.empty_widget.setObjectName("mapEmpty")
        empty_layout = QVBoxLayout(self.empty_widget)
        empty_layout.setContentsMargins(20, 20, 20, 20)
        empty_layout.setSpacing(10)
        self.empty_art = EmptyMapArt()
        empty_layout.addStretch(1)
        empty_layout.addWidget(self.empty_art, 0, Qt.AlignmentFlag.AlignHCenter)
        self.empty_label = QLabel("")
        self.empty_label.setObjectName("mapEmptyLabel")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setWordWrap(True)
        empty_layout.addWidget(self.empty_label)
        empty_layout.addStretch(1)
        self.stack.addWidget(self.empty_widget)
        layout.addWidget(self.stack, 1)

        toolbar = QHBoxLayout()
        self.basemap_check = QCheckBox("Basemap (OpenStreetMap)")
        self.basemap_check.setToolTip(
            "Show OpenStreetMap tiles under the map (cached locally; falls back to a plain "
            "grid when offline)."
        )
        self.basemap_check.toggled.connect(self._on_basemap_toggled)
        self.reset_button = QPushButton("Reset view (R)")
        self.reset_button.clicked.connect(self.reset_current_view)
        toolbar.addWidget(self.basemap_check)
        toolbar.addStretch(1)
        toolbar.addWidget(self.reset_button)
        layout.addLayout(toolbar)

        opacity_row = QHBoxLayout()
        opacity_title = QLabel("Basemap opacity:")
        opacity_title.setObjectName("hintLabel")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(65)
        self.opacity_slider.setToolTip(
            "Opacity of the OpenStreetMap basemap layer (65% default). "
            "The attribution stays visible at every setting."
        )
        self.opacity_slider.setMinimumWidth(90)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        self.opacity_label = QLabel("65%")
        self.opacity_label.setObjectName("hintLabel")
        self.opacity_label.setMinimumWidth(34)
        self.opacity_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        opacity_row.addWidget(opacity_title)
        opacity_row.addWidget(self.opacity_slider, 1)
        opacity_row.addWidget(self.opacity_label)
        layout.addLayout(opacity_row)

        tile_row = QHBoxLayout()
        tile_title = QLabel("Tile opacity:")
        tile_title.setObjectName("hintLabel")
        self.tile_opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.tile_opacity_slider.setRange(0, 100)
        self.tile_opacity_slider.setValue(75)
        self.tile_opacity_slider.setToolTip(
            "Opacity of the tile-status squares (75% default). Lower it to see the basemap "
            "through the tile grid; the grid outline stays visible."
        )
        self.tile_opacity_slider.setMinimumWidth(90)
        self.tile_opacity_slider.valueChanged.connect(self._on_tile_opacity_changed)
        self.tile_opacity_label = QLabel("75%")
        self.tile_opacity_label.setObjectName("hintLabel")
        self.tile_opacity_label.setMinimumWidth(34)
        self.tile_opacity_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        tile_row.addWidget(tile_title)
        tile_row.addWidget(self.tile_opacity_slider, 1)
        tile_row.addWidget(self.tile_opacity_label)
        layout.addLayout(tile_row)

        self.caption_label = QLabel("")
        self.caption_label.setObjectName("hintLabel")
        self.caption_label.setWordWrap(True)
        self.caption_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.caption_label.setVisible(False)
        layout.addWidget(self.caption_label)

        self._views: dict[str, QWidget] = {}
        self._basemap_store = None

    # ------------------------------------------------------------------ views
    def register_view(self, key: str, view: QWidget) -> None:
        """Add one page's map view to the pane stack."""
        if key in self._views:
            raise ValueError(f"map view {key!r} is already registered")
        self._views[key] = view
        self.stack.addWidget(view)
        copied = getattr(view, "coordinatesCopied", None)
        if copied is not None:
            copied.connect(self.coordinatesCopied.emit)

    def show_view(self, key: str, title: str | None = None) -> None:
        """Show a registered page map view."""
        view = self._views.get(key)
        if view is None:
            raise KeyError(f"unknown map view: {key!r}")
        self.stack.setCurrentWidget(view)
        if title is not None:
            self.title_label.setText(title)
        self.reset_button.setEnabled(True)

    def show_empty(self, message: str, title: str | None = None) -> None:
        """Show a centered placeholder instead of a map view."""
        self.empty_label.setText(message)
        self.stack.setCurrentWidget(self.empty_widget)
        if title is not None:
            self.title_label.setText(title)
        self.reset_button.setEnabled(False)

    def active_view(self) -> QWidget | None:
        """The map view currently on screen, or None for the placeholder."""
        current = self.stack.currentWidget()
        return None if current is self.empty_widget else current

    def reset_current_view(self) -> None:
        view = self.active_view()
        fit = getattr(view, "fit_view", None)
        if callable(fit):
            fit()

    def set_caption(self, text: str) -> None:
        """Set the caption under the active map (hidden when empty)."""
        self.caption_label.setText(text)
        self.caption_label.setVisible(bool(text))

    # ------------------------------------------------------------------ basemap
    def _on_basemap_toggled(self, checked: bool) -> None:
        self.apply_basemap(bool(checked))
        self.basemapToggled.emit(bool(checked))

    def apply_basemap(self, enabled: bool, store=None) -> None:
        """Apply the basemap toggle (and optional store) to every registered view."""
        if store is not None:
            self._basemap_store = store
        self.basemap_check.blockSignals(True)
        self.basemap_check.setChecked(bool(enabled))
        self.basemap_check.blockSignals(False)
        for view in self._views.values():
            set_basemap = getattr(view, "set_basemap", None)
            if callable(set_basemap):
                if self._basemap_store is None:
                    set_basemap(bool(enabled))
                else:
                    set_basemap(bool(enabled), self._basemap_store)

    def apply_attribution(self, text: str, attribution_url: str = "", issue_url: str = "") -> None:
        """Apply provider credit text/links to every registered map view."""
        for view in self._views.values():
            setter = getattr(view, "set_attribution", None)
            if callable(setter):
                setter(text, attribution_url, issue_url)

    def _on_opacity_changed(self, value: int) -> None:
        self._apply_opacity(value)
        self.opacityChanged.emit(int(value))

    def set_opacity(self, value: int) -> None:
        """Programmatically set the basemap opacity slider (0..100) without emitting."""
        percent = max(0, min(100, int(round(value))))
        self.opacity_slider.blockSignals(True)
        self.opacity_slider.setValue(percent)
        self.opacity_slider.blockSignals(False)
        self._apply_opacity(percent)

    def _apply_opacity(self, percent: int) -> None:
        self.opacity_label.setText(f"{int(percent)}%")
        for view in self._views.values():
            set_opacity = getattr(view, "set_basemap_opacity", None)
            if callable(set_opacity):
                set_opacity(float(percent) / 100.0)

    def _on_tile_opacity_changed(self, value: int) -> None:
        self._apply_tile_opacity(int(value))
        self.tileOpacityChanged.emit(int(value))

    def set_tile_opacity(self, value: int) -> None:
        """Programmatically set the tile opacity slider (0..100) without emitting."""
        percent = max(0, min(100, int(round(value))))
        self.tile_opacity_slider.blockSignals(True)
        self.tile_opacity_slider.setValue(percent)
        self.tile_opacity_slider.blockSignals(False)
        self._apply_tile_opacity(percent)

    def _apply_tile_opacity(self, percent: int) -> None:
        self.tile_opacity_label.setText(f"{int(percent)}%")
        for view in self._views.values():
            set_opacity = getattr(view, "set_tile_opacity", None)
            if callable(set_opacity):
                set_opacity(float(percent) / 100.0)


__all__ = ["EmptyMapArt", "MapPane"]
