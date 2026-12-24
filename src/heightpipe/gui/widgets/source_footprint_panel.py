"""Compact pre-run source footprint map panel (caption + map + basemap toggle)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heightpipe.gui.widgets.map_view import FootprintView
from heightpipe.pipeline.source_footprint import (
    SourceFootprint,
    format_footprint_caption,
)


class SourceFootprintPanel(QGroupBox):
    """Shows the per-file WGS84 footprint of the inspected source files before processing."""

    basemapToggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Source footprint map (WGS84)", parent)
        layout = QVBoxLayout(self)
        self.map_view = FootprintView()
        layout.addWidget(self.map_view)
        self.caption_label = QLabel(format_footprint_caption(()))
        self.caption_label.setObjectName("hintLabel")
        self.caption_label.setWordWrap(True)
        self.caption_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.caption_label)
        controls = QHBoxLayout()
        self.basemap_check = QCheckBox("Basemap (OpenStreetMap)")
        self.basemap_check.setToolTip(
            "Show OpenStreetMap tiles under the footprint/grid (cached locally; falls back to a "
            "plain grid when offline)."
        )
        self.basemap_check.toggled.connect(self._on_basemap_toggled)
        self.reset_button = QPushButton("Reset map view (R)")
        self.reset_button.clicked.connect(self._reset_view)
        controls.addWidget(self.basemap_check)
        controls.addWidget(self.reset_button)
        controls.addStretch(1)
        layout.addLayout(controls)

    def _reset_view(self) -> None:
        self.map_view.fit_view()

    def _on_basemap_toggled(self, checked: bool) -> None:
        self.map_view.set_basemap(bool(checked))
        self.basemapToggled.emit(bool(checked))

    def clear(self) -> None:
        """Show the empty-state message and caption."""
        self.map_view.set_footprints(())
        self.caption_label.setText(format_footprint_caption(()))

    def set_footprints(
        self, footprints: tuple[SourceFootprint, ...] | list[SourceFootprint], *, basemap: bool
    ) -> None:
        """Update the footprint outlines, caption and basemap state."""
        items = tuple(footprints)
        self.map_view.set_footprints(items)
        self.caption_label.setText(format_footprint_caption(items))
        self._set_basemap_checked(basemap)
        self.map_view.set_basemap(bool(basemap))

    def _set_basemap_checked(self, checked: bool) -> None:
        self.basemap_check.blockSignals(True)
        self.basemap_check.setChecked(bool(checked))
        self.basemap_check.blockSignals(False)


__all__ = ["SourceFootprintPanel"]
