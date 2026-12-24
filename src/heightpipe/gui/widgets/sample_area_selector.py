"""LiDAR sample-area selector: source file, size, named center/corner presets and custom center."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from heightpipe.pipeline.tuning_stage import SampleAreaPreset, sample_area_presets


class SampleAreaSelector(QGroupBox):
    """Selects the LiDAR file and rectangular sample area used for before/after tuning."""

    selectionChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Sample area selector", parent)
        self._updating = False
        self._presets: tuple[SampleAreaPreset, ...] = ()
        self._extents: dict[str, tuple[float, float, float, float]] = {}
        form = QFormLayout(self)
        self.source_combo = QComboBox()
        self.source_combo.currentIndexChanged.connect(self._refresh_presets)
        form.addRow("LiDAR file:", self.source_combo)
        self.size_spin = QDoubleSpinBox()
        self.size_spin.setRange(4.0, 5000.0)
        self.size_spin.setDecimals(1)
        self.size_spin.setSingleStep(25.0)
        self.size_spin.setValue(200.0)
        self.size_spin.setSuffix(" m")
        self.size_spin.valueChanged.connect(self._refresh_presets)
        form.addRow("Sample size:", self.size_spin)
        self.preset_combo = QComboBox()
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        form.addRow("Sample tile area:", self.preset_combo)
        coords_row = QHBoxLayout()
        self.center_x_spin = QDoubleSpinBox()
        self.center_x_spin.setRange(-1e9, 1e9)
        self.center_x_spin.setDecimals(2)
        self.center_y_spin = QDoubleSpinBox()
        self.center_y_spin.setRange(-1e9, 1e9)
        self.center_y_spin.setDecimals(2)
        coords_row.addWidget(QLabel("X:"))
        coords_row.addWidget(self.center_x_spin, 1)
        coords_row.addWidget(QLabel("Y:"))
        coords_row.addWidget(self.center_y_spin, 1)
        self.custom_center_row = QWidget()
        self.custom_center_row.setLayout(coords_row)
        form.addRow("Custom center:", self.custom_center_row)
        hint = QLabel(
            "Presets clamp a square sample tile inside the selected file's LiDAR bounds; "
            "Custom uses the X/Y center in source CRS units."
        )
        hint.setObjectName("hintLabel")
        hint.setWordWrap(True)
        form.addRow("", hint)
        self._refresh_presets()

    def set_sources(
        self,
        sources: Sequence[tuple[Path, str, tuple[float, float, float, float]]],
    ) -> None:
        """Populate selectable LiDAR files as (path, label, extent) tuples."""
        current = self.source_combo.currentData()
        self._extents = {str(path): tuple(extent) for path, _label, extent in sources}
        self._updating = True
        self.source_combo.clear()
        for path, label, _extent in sources:
            self.source_combo.addItem(label, str(path))
        if current is not None:
            index = self.source_combo.findData(str(current))
            if index >= 0:
                self.source_combo.setCurrentIndex(index)
        self._updating = False
        self._refresh_presets()

    def _selected_extent(self) -> tuple[float, float, float, float] | None:
        key = str(self.source_combo.currentData() or "")
        return self._extents.get(key)

    def _refresh_presets(self, *_args: object) -> None:
        if self._updating:
            return
        extent = self._selected_extent()
        if extent is None:
            return
        size_m = float(self.size_spin.value())
        self._presets = sample_area_presets(extent, size_m=size_m)
        previous = self.preset_combo.currentData() if self.preset_combo.count() else "center"
        self._updating = True
        self.preset_combo.clear()
        for preset in self._presets:
            self.preset_combo.addItem(
                f"{preset.label} — center ({preset.center[0]:.1f}, {preset.center[1]:.1f})",
                preset.key,
            )
        self.preset_combo.addItem("Custom center (X/Y below)", "custom")
        index = self.preset_combo.findData(previous)
        if index < 0:
            index = self.preset_combo.findData("center")
        self.preset_combo.setCurrentIndex(max(0, index))
        if previous != "custom" and previous not in [p.key for p in self._presets]:
            center = (
                self._presets[0].center
                if self._presets
                else (
                    (extent[0] + extent[2]) / 2.0,
                    (extent[1] + extent[3]) / 2.0,
                )
            )
            self.center_x_spin.setValue(center[0])
            self.center_y_spin.setValue(center[1])
        self._updating = False
        self._on_preset_changed(notify=False)

    def _on_preset_changed(self, *_args: object, notify: bool = True) -> None:
        key = str(self.preset_combo.currentData() or "center")
        custom = key == "custom"
        self.custom_center_row.setVisible(custom)
        if not custom and self._presets and not self._updating:
            for preset in self._presets:
                if preset.key == key:
                    self.center_x_spin.setValue(preset.center[0])
                    self.center_y_spin.setValue(preset.center[1])
                    break
        if notify:
            self.selectionChanged.emit()

    def source_path(self) -> Path | None:
        data = self.source_combo.currentData()
        return Path(str(data)) if data else None

    def size_m(self) -> float:
        return float(self.size_spin.value())

    def center(self) -> tuple[float, float] | None:
        key = str(self.preset_combo.currentData() or "center")
        if key == "custom":
            return float(self.center_x_spin.value()), float(self.center_y_spin.value())
        for preset in self._presets:
            if preset.key == key:
                return preset.center
        return None
