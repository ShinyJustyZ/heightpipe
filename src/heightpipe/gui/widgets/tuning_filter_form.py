"""LiDAR tuning picker: classification histogram, class selection and CSF filter parameters."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from heightpipe.gui.controllers.lidar_controller import (
    checked_codes_from_text,
    selection_text_from_codes,
)
from heightpipe.gui.widgets.classification_picker import ClassificationPicker

ENGINE_ITEMS = (
    ("laspy — classified points (pick ground classes)", "laspy"),
    ("CloudCompare QCSF — cloth filter (external tool)", "cloudcompare-csf"),
    ("PDAL CSF — cloth filter (external tool)", "pdal-csf"),
)
SCENE_ITEMS = ("SLOPE", "RELIEF", "FLAT")


class TuningFilterForm(QWidget):
    """Classification histogram picker plus ground-filter engine/CSF parameter controls."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._updating = False
        self._running = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        picker_group = QGroupBox("Classification histogram — ground class picker")
        picker_layout = QVBoxLayout(picker_group)
        self.picker = ClassificationPicker()
        self.picker.codesChanged.connect(self._on_codes_checked)
        picker_layout.addWidget(self.picker)
        selection_row = QHBoxLayout()
        selection_row.addWidget(QLabel("Selected classes:"))
        self.selection_edit = QLineEdit("2")
        self.selection_edit.setPlaceholderText("e.g. 2  or  2,5  or  1-2")
        self.selection_edit.editingFinished.connect(self._sync_checks_from_text)
        selection_row.addWidget(self.selection_edit, 1)
        picker_layout.addLayout(selection_row)
        picker_hint = QLabel(
            "Tick histogram rows or type codes/ranges. Class 2 is ASPRS ground; unclassified "
            "clouds usually need a cloth filter (CloudCompare QCSF or PDAL CSF)."
        )
        picker_hint.setObjectName("hintLabel")
        picker_hint.setWordWrap(True)
        picker_layout.addWidget(picker_hint)
        layout.addWidget(picker_group)

        params_group = QGroupBox("Ground filter parameters")
        params_form = QFormLayout(params_group)
        self.engine_combo = QComboBox()
        for label, value in ENGINE_ITEMS:
            self.engine_combo.addItem(label, value)
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        params_form.addRow("Filter engine:", self.engine_combo)
        self.scene_combo = QComboBox()
        for scene in SCENE_ITEMS:
            self.scene_combo.addItem(scene, scene)
        params_form.addRow("CSF scene:", self.scene_combo)
        self.cloth_spin = QDoubleSpinBox()
        self.cloth_spin.setRange(0.05, 50.0)
        self.cloth_spin.setDecimals(3)
        self.cloth_spin.setSingleStep(0.1)
        self.cloth_spin.setValue(0.5)
        self.cloth_spin.setSuffix(" m")
        params_form.addRow("Cloth resolution:", self.cloth_spin)
        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.01, 50.0)
        self.threshold_spin.setDecimals(3)
        self.threshold_spin.setSingleStep(0.05)
        self.threshold_spin.setValue(0.5)
        self.threshold_spin.setSuffix(" m")
        params_form.addRow("Classification threshold:", self.threshold_spin)
        layout.addWidget(params_group)

    def load_values(
        self,
        rows: Sequence[dict[str, Any]],
        *,
        selection_text: str,
        engine: str,
        scene: str,
        cloth_resolution: float,
        class_threshold: float,
    ) -> None:
        """Populate histogram, selection and filter controls from saved/current state."""
        self._updating = True
        self.picker.set_rows(rows, checked_codes=checked_codes_from_text(selection_text))
        self.selection_edit.setText(selection_text or "2")
        self._set_combo_data(self.engine_combo, engine, fallback="laspy")
        self._set_combo_data(self.scene_combo, scene, fallback="SLOPE")
        self.cloth_spin.setValue(float(cloth_resolution))
        self.threshold_spin.setValue(float(class_threshold))
        self._updating = False
        self._sync_engine_controls()

    @staticmethod
    def _set_combo_data(combo: QComboBox, value: object, *, fallback: str) -> None:
        index = combo.findData(value)
        if index < 0:
            index = combo.findData(fallback)
        combo.setCurrentIndex(max(0, index))

    def set_running(self, running: bool) -> None:
        self._running = bool(running)
        self._sync_engine_controls()

    def _sync_engine_controls(self) -> None:
        engine = self.engine()
        class_mode = engine == "laspy" and not self._running
        csf_mode = engine != "laspy" and not self._running
        self.picker.setEnabled(class_mode)
        self.selection_edit.setEnabled(class_mode)
        self.scene_combo.setEnabled(csf_mode)
        self.cloth_spin.setEnabled(csf_mode)
        self.threshold_spin.setEnabled(csf_mode)
        self.engine_combo.setEnabled(not self._running)

    def _on_codes_checked(self, codes: object) -> None:
        if self._updating:
            return
        text = selection_text_from_codes(list(codes)) if codes else ""
        self.selection_edit.setText(text)

    def _sync_checks_from_text(self) -> None:
        if self._updating:
            return
        self.picker.set_checked_codes(checked_codes_from_text(self.selection_edit.text().strip()))

    def _on_engine_changed(self, *_args: object) -> None:
        self._sync_engine_controls()

    def engine(self) -> str:
        return str(self.engine_combo.currentData() or "laspy")

    def selection_text(self) -> str:
        return self.selection_edit.text().strip() or "2"

    def scene(self) -> str:
        return str(self.scene_combo.currentData() or "SLOPE")

    def cloth_resolution(self) -> float:
        return float(self.cloth_spin.value())

    def class_threshold(self) -> float:
        return float(self.threshold_spin.value())
