"""Wizard page 3: zoom selection, tile count, estimated size and output format."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from heightpipe.config import defaults
from heightpipe.config import settings as settings_io
from heightpipe.core.errors import HeightPipeError
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.map_view import MapView
from heightpipe.gui.widgets.wrapping import relayout
from heightpipe.pipeline.planning import PlanEstimate, build_tile_plan, estimate_plan
from heightpipe.pipeline.preview_stage import build_preview_model
from heightpipe.pipeline.source_footprint import SourceFootprint, compute_source_footprints
from heightpipe.util.humanize import format_bytes


class ZoomPage(WizardPage):
    """Auto-suggested zoom with tile-count/size estimates and PNG/QET1 selection."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self._estimate: PlanEstimate | None = None
        self._error: str | None = None
        self._updating = False
        self._qet1_available = settings_io.qet1_available()
        self._footprints: tuple[SourceFootprint, ...] = ()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        title = QLabel("3 · Zoom & format")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "The zoom closest to the DEM resolution is preselected. Lower zooms mean fewer, "
            "lighter tiles; higher zooms keep more detail."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)

        self.prepared_label = QLabel("No DEM prepared yet.")
        self.prepared_label.setObjectName("hintLabel")
        self.prepared_label.setWordWrap(True)
        layout.addWidget(self.prepared_label)

        zoom_group = QGroupBox("Zoom")
        zoom_form = QFormLayout(zoom_group)
        self.zoom_spin = QSpinBox()
        self.zoom_spin.setRange(0, 22)
        self.zoom_spin.valueChanged.connect(self._on_zoom_changed)
        self.suggested_button = QPushButton("Use suggested")
        self.suggested_button.clicked.connect(self._use_suggested)
        zoom_row = QHBoxLayout()
        zoom_row.addWidget(self.zoom_spin)
        zoom_row.addWidget(self.suggested_button)
        zoom_row.addStretch(1)
        zoom_form.addRow("Zoom level:", zoom_row)
        self.suggested_label = QLabel("—")
        self.suggested_label.setObjectName("hintLabel")
        zoom_form.addRow("", self.suggested_label)
        layout.addWidget(zoom_group)

        estimate_group = QGroupBox("Plan estimate")
        estimate_form = QFormLayout(estimate_group)
        self.tiles_label = QLabel("—")
        self.resolution_label = QLabel("—")
        self.size_label = QLabel("—")
        self.tiles_label.setWordWrap(True)
        self.resolution_label.setWordWrap(True)
        self.size_label.setWordWrap(True)
        self.size_hint = QLabel(
            "Rough estimate before tiling: PNG ≈ 28 KB per tile, QET1 ≈ 9 KB per tile."
        )
        self.size_hint.setObjectName("hintLabel")
        self.size_hint.setWordWrap(True)
        estimate_form.addRow("Tiles:", self.tiles_label)
        estimate_form.addRow("Ground resolution:", self.resolution_label)
        estimate_form.addRow("Estimated output size:", self.size_label)
        estimate_form.addRow("", self.size_hint)
        layout.addWidget(estimate_group)

        map_group = QGroupBox("Planned map (before run)")
        map_layout = QVBoxLayout(map_group)
        self.map_view = MapView()
        self.map_view.setMinimumHeight(220)
        map_layout.addWidget(self.map_view)
        self.map_caption_label = QLabel("—")
        self.map_caption_label.setObjectName("hintLabel")
        self.map_caption_label.setWordWrap(True)
        self.map_caption_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        map_layout.addWidget(self.map_caption_label)
        map_controls = QHBoxLayout()
        self.basemap_check = QCheckBox("Basemap (OpenStreetMap)")
        self.basemap_check.setToolTip(
            "Show OpenStreetMap tiles under the planned tile grid and source footprint (cached "
            "locally; falls back to a plain grid when offline)."
        )
        self.basemap_check.toggled.connect(self._on_basemap_toggled)
        self.map_reset_button = QPushButton("Reset map view (R)")
        self.map_reset_button.clicked.connect(lambda: self.map_view.fit_view())
        map_controls.addWidget(self.basemap_check)
        map_controls.addWidget(self.map_reset_button)
        map_controls.addStretch(1)
        map_layout.addLayout(map_controls)
        layout.addWidget(map_group)

        format_group = QGroupBox("Output format")
        format_layout = QVBoxLayout(format_group)
        self.png_radio = QRadioButton("Terrarium PNG — default RGBA tiles (256×256, XYZ)")
        self.qet1_radio = QRadioButton("QET1 — opt-in compact binary tiles (int16 deltas)")
        self.format_group = QButtonGroup(self)
        self.format_group.addButton(self.png_radio)
        self.format_group.addButton(self.qet1_radio)
        format_layout.addWidget(self.png_radio)
        format_layout.addWidget(self.qet1_radio)
        self.qet1_note = QLabel()
        self.qet1_note.setObjectName("hintLabel")
        self.qet1_note.setWordWrap(True)
        format_layout.addWidget(self.qet1_note)

        qet1_row = QHBoxLayout()
        qet1_row.addWidget(QLabel("QET1 scale:"))
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(1, 1000)
        self.scale_spin.valueChanged.connect(self._on_qet1_changed)
        qet1_row.addWidget(self.scale_spin)
        qet1_row.addSpacing(16)
        qet1_row.addWidget(QLabel("zstd level:"))
        self.zstd_spin = QSpinBox()
        self.zstd_spin.setRange(defaults.ZSTD_LEVEL_MIN, defaults.ZSTD_LEVEL_MAX)
        self.zstd_spin.valueChanged.connect(self._on_qet1_changed)
        qet1_row.addWidget(self.zstd_spin)
        qet1_row.addStretch(1)
        format_layout.addLayout(qet1_row)
        self.precision_label = QLabel()
        self.precision_label.setObjectName("hintLabel")
        self.precision_label.setWordWrap(True)
        format_layout.addWidget(self.precision_label)
        if not self._qet1_available:
            self.qet1_radio.setEnabled(False)
            self.qet1_radio.setToolTip(
                "QET1 needs the optional 'zstandard' package — install with "
                '`uv pip install -e ".[qet1]"`'
            )
        self.png_radio.toggled.connect(self._on_format_changed)
        layout.addWidget(format_group)

        output_group = QGroupBox("Output layout")
        output_layout = QVBoxLayout(output_group)
        self.output_label = QLabel("—")
        self.output_label.setWordWrap(True)
        self.output_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        output_layout.addWidget(self.output_label)
        layout.addWidget(output_group)

        self.error_label = QLabel("")
        self.error_label.setObjectName("errorLabel")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        layout.addStretch(1)

    # ------------------------------------------------------------------ state
    def refresh(self) -> None:
        prepared = self.state.prepared
        self._updating = True
        if prepared is None:
            self.prepared_label.setText("No DEM prepared yet — go back to step 2 and prepare one.")
            self.zoom_spin.setEnabled(False)
            self.suggested_button.setEnabled(False)
            self.png_radio.setEnabled(False)
            self.qet1_radio.setEnabled(False)
            self._estimate = None
            self._error = "Prepare the DEM on the previous page first."
            self._show_estimate_error()
            self.map_view.set_model(None)
            self.map_caption_label.setText("—")
            self._updating = False
            return
        self._footprints = compute_source_footprints(
            self.state.inspection, fallback=prepared.bounds
        )
        self.basemap_check.blockSignals(True)
        self.basemap_check.setChecked(bool(self.state.settings.basemap_enabled))
        self.basemap_check.blockSignals(False)
        self.map_view.set_basemap(bool(self.state.settings.basemap_enabled))
        self.zoom_spin.setEnabled(True)
        self.suggested_button.setEnabled(True)
        self.png_radio.setEnabled(True)
        self.qet1_radio.setEnabled(self._qet1_available)
        self.prepared_label.setText(
            f"Bounds: {prepared.bounds.format_bounds_txt()}\n"
            f"DEM resolution: {prepared.resolution_m:.3f} m/px  ·  "
            f"auto-suggested zoom: {prepared.suggested_zoom}"
        )
        self.suggested_label.setText(
            f"Auto-suggested zoom: {prepared.suggested_zoom} (closest to the DEM resolution)"
        )
        zoom = self.state.zoom if self.state.zoom is not None else prepared.suggested_zoom
        self.zoom_spin.setValue(max(0, min(22, int(zoom))))
        fmt = self.state.settings.output_format
        if fmt == "qet1" and not self._qet1_available:
            fmt = "png"
        self.png_radio.setChecked(fmt == "png")
        self.qet1_radio.setChecked(fmt == "qet1")
        self.scale_spin.setValue(int(self.state.settings.qet1_scale))
        self.zstd_spin.setValue(int(self.state.settings.zstd_level))
        self._updating = False
        self._sync_qet1_controls()
        self._recompute()

    def _current_format(self) -> str:
        if self.qet1_radio.isChecked() and self._qet1_available:
            return "qet1"
        return "png"

    def _sync_qet1_controls(self) -> None:
        qet1 = self._current_format() == "qet1"
        self.scale_spin.setEnabled(qet1)
        self.zstd_spin.setEnabled(qet1)
        scale = int(self.scale_spin.value())
        precision = 1.0 / scale
        limit = defaults.QET1_MAX_ABS / scale
        self.precision_label.setText(
            f"Scale {scale}: precision {precision:g} m, representable range ±{limit:.2f} m. "
            "Tiles outside ±32767 quantized units are rejected and reported."
        )
        if not self._qet1_available:
            self.qet1_note.setText(
                "QET1 is disabled because 'zstandard' is not installed. PNG output is unaffected."
            )
        elif qet1:
            self.qet1_note.setText(
                "QET1 will be written as <zoom>/<x>/<y>.qet1. One format per output folder — "
                "never mix QET1 and PNG in the same dataset folder."
            )
        else:
            self.qet1_note.setText(
                "PNG is the default Terrarium format: <zoom>/<x>/<y>.png with alpha 0 = NoData."
            )

    def _recompute(self) -> None:
        prepared = self.state.prepared
        if prepared is None:
            return
        fmt = self._current_format()
        zoom = int(self.zoom_spin.value())
        try:
            estimate = estimate_plan(prepared.bounds, zoom, fmt)
        except (HeightPipeError, ValueError) as exc:
            self._estimate = None
            self._error = str(exc)
            self._show_estimate_error()
            self.changed.emit()
            return
        self._estimate = estimate
        self._error = None
        self.error_label.setText("")
        self.tiles_label.setText(
            f"{estimate.tile_count} tiles  ({estimate.columns} × {estimate.rows} tile grid)"
        )
        self.resolution_label.setText(
            f"{estimate.ground_resolution_m:.3f} m per screen pixel  ·  "
            f"tile span {estimate.tile_span_m:.1f} m"
        )
        self.size_label.setText(
            f"{format_bytes(estimate.estimated_bytes)}  ({fmt.upper()}, rough estimate)"
        )
        ext = "qet1" if fmt == "qet1" else "png"
        name = self.state.name or "<dataset>"
        dataset = Path(self.state.output_root) / name
        self.output_label.setText(
            f"bounds.txt → {dataset / 'bounds.txt'}\n"
            f"tiles → {dataset / str(zoom) / '<x>' / f'<y>.{ext}'}"
        )
        self.state.zoom = zoom
        self.state.settings = replace(
            self.state.settings,
            output_format=fmt,
            qet1_scale=int(self.scale_spin.value()),
            zstd_level=int(self.zstd_spin.value()),
        )
        self._update_planned_map(prepared.bounds, zoom, fmt)
        self.changed.emit()

    def _update_planned_map(self, bounds, zoom: int, fmt: str) -> None:
        try:
            plan = build_tile_plan(bounds, zoom)
            model = build_preview_model(self.state.dataset_dir(), plan, fmt)
        except (HeightPipeError, ValueError) as exc:
            self.map_view.set_model(None)
            self.map_caption_label.setText(f"Planned map unavailable: {exc}")
            return
        self.map_view.set_model(model, footprints=self._footprints, planned=True)
        footprint_text = ""
        if self._footprints:
            names = ", ".join(item.label for item in self._footprints[:4])
            if len(self._footprints) > 4:
                names += f", … (+{len(self._footprints) - 4} more)"
            footprint_text = f"\nSource files: {len(self._footprints)} — {names}"
        self.map_caption_label.setText(
            f"Planned tile grid at zoom {zoom}: {plan.tile_count} tiles "
            f"({plan.tile_range.columns} × {plan.tile_range.rows}) · "
            f"Bounds (WGS84): {plan.bounds.format_bounds_txt()}{footprint_text}"
        )
        relayout(self)

    def _on_basemap_toggled(self, checked: bool) -> None:
        self.state.settings = replace(self.state.settings, basemap_enabled=bool(checked))
        self.map_view.set_basemap(bool(checked))

    def _show_estimate_error(self) -> None:
        self.tiles_label.setText("—")
        self.resolution_label.setText("—")
        self.size_label.setText("—")
        self.output_label.setText("—")
        self.error_label.setText(self._error or "")

    # ------------------------------------------------------------------ slots
    def _on_zoom_changed(self, _value: int) -> None:
        if not self._updating:
            self._recompute()

    def _use_suggested(self) -> None:
        prepared = self.state.prepared
        if prepared is not None:
            self.zoom_spin.setValue(int(prepared.suggested_zoom))

    def _on_format_changed(self, *_args: object) -> None:
        if self._updating:
            return
        self._sync_qet1_controls()
        self._recompute()

    def _on_qet1_changed(self, *_args: object) -> None:
        if self._updating:
            return
        self._sync_qet1_controls()
        self._recompute()

    # ------------------------------------------------------------------ wizard hooks
    def validate(self) -> str | None:
        if self.state.prepared is None:
            return "Prepare the DEM on the previous page first."
        if self._error is not None:
            return self._error
        if self._estimate is None:
            return "The tile plan could not be computed for this zoom; pick another zoom."
        return None

    def shutdown(self) -> None:
        return None
