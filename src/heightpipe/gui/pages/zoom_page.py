"""Wizard page 3: zoom selection, tile count, estimated size and output format."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QButtonGroup,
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
from heightpipe.gui.format_choices import (
    FORMAT_CHOICES,
    QET1_INSTALL_HINT,
    choice_for,
    visible_format_choices,
)
from heightpipe.gui.formatting import format_pixel_resolution, plan_estimate_stats
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.format_card import FormatCard
from heightpipe.gui.widgets.map_view import MapView
from heightpipe.gui.widgets.stat_chips import StatChips
from heightpipe.pipeline.planning import PlanEstimate, build_tile_plan, estimate_plan
from heightpipe.pipeline.preview_stage import build_planned_map_model
from heightpipe.pipeline.source_footprint import SourceFootprint, compute_source_footprints


class ZoomPage(WizardPage):
    """Auto-suggested zoom with tile-count/size estimates and extensible format cards."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self._estimate: PlanEstimate | None = None
        self._error: str | None = None
        self._updating = False
        self._qet1_available = settings_io.qet1_available()
        self._footprints: tuple[SourceFootprint, ...] = ()
        self._visible_keys: set[str] = set()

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
        estimate_layout = QVBoxLayout(estimate_group)
        estimate_layout.setSpacing(6)
        self.estimate_stats = StatChips()
        estimate_layout.addWidget(self.estimate_stats)
        self.resolution_label = QLabel("—")
        self.resolution_label.setObjectName("detailLabel")
        self.resolution_label.setWordWrap(True)
        estimate_layout.addWidget(self.resolution_label)
        self.size_hint = QLabel("")
        self.size_hint.setObjectName("hintLabel")
        self.size_hint.setWordWrap(True)
        estimate_layout.addWidget(self.size_hint)
        layout.addWidget(estimate_group)

        format_group = QGroupBox("Output format")
        format_layout = QVBoxLayout(format_group)
        format_layout.setSpacing(8)
        self.format_group = QButtonGroup(self)
        self._format_radios: dict[str, QRadioButton] = {}
        self._format_cards: dict[str, FormatCard] = {}
        for choice in FORMAT_CHOICES:
            radio = QRadioButton(choice.title)
            card = FormatCard(radio, choice.tag, choice.description)
            radio.toggled.connect(self._on_format_changed)
            self.format_group.addButton(radio)
            self._format_radios[choice.key] = radio
            self._format_cards[choice.key] = card
            format_layout.addWidget(card)
        self.png_radio = self._format_radios["png"]
        self.png_card = self._format_cards["png"]
        self.qet1_radio = self._format_radios.get("qet1")
        self.qet1_card = self._format_cards.get("qet1")

        self.qet1_controls = QWidget()
        qet1_row = QHBoxLayout(self.qet1_controls)
        qet1_row.setContentsMargins(0, 0, 0, 0)
        qet1_row.addWidget(QLabel("QET1 scale:"))
        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(1, 1000)
        self.scale_spin.valueChanged.connect(self._on_format_parameter_changed)
        qet1_row.addWidget(self.scale_spin)
        qet1_row.addSpacing(16)
        qet1_row.addWidget(QLabel("zstd level:"))
        self.zstd_spin = QSpinBox()
        self.zstd_spin.setRange(defaults.ZSTD_LEVEL_MIN, defaults.ZSTD_LEVEL_MAX)
        self.zstd_spin.valueChanged.connect(self._on_format_parameter_changed)
        qet1_row.addWidget(self.zstd_spin)
        qet1_row.addStretch(1)
        format_layout.addWidget(self.qet1_controls)
        self.precision_label = QLabel("")
        self.precision_label.setObjectName("hintLabel")
        self.precision_label.setWordWrap(True)
        format_layout.addWidget(self.precision_label)
        self.format_note = QLabel("")
        self.format_note.setObjectName("hintLabel")
        self.format_note.setWordWrap(True)
        format_layout.addWidget(self.format_note)
        self.qet1_note = self.format_note
        layout.addWidget(format_group)
        self.map_view = MapView()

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

    # ------------------------------------------------------------------ format visibility
    def _visible_choices(self):
        return visible_format_choices(
            show_advanced=bool(self.state.settings.show_advanced_qet1),
            qet1_available=self._qet1_available,
        )

    def _sync_format_visibility(self):
        choices = self._visible_choices()
        self._visible_keys = {choice.key for choice in choices}
        for key, card in self._format_cards.items():
            card.setVisible(key in self._visible_keys)
        for key, radio in self._format_radios.items():
            radio.setEnabled(key in self._visible_keys)
            self._format_cards[key].sync_state()
        hints = ", ".join(choice.size_hint for choice in choices)
        self.size_hint.setText(f"Rough estimate before tiling: {hints}.")
        return choices

    # ------------------------------------------------------------------ state
    def refresh(self) -> None:
        prepared = self.state.prepared
        self._updating = True
        self._sync_format_visibility()
        if prepared is None:
            self.prepared_label.setText("No DEM prepared yet — go back to step 2 and prepare one.")
            self.zoom_spin.setEnabled(False)
            self.suggested_button.setEnabled(False)
            for radio, card in zip(
                self._format_radios.values(), self._format_cards.values(), strict=True
            ):
                radio.setEnabled(False)
                card.sync_state()
            self.png_radio.setChecked(True)
            self._estimate = None
            self._error = "Prepare the DEM on the previous page first."
            self._show_estimate_error()
            self.map_view.set_model(None)
            self._set_map_caption("")
            self._updating = False
            self._sync_format_controls("png")
            self._refresh_layout()
            return
        self._footprints = compute_source_footprints(
            self.state.inspection, fallback=prepared.bounds
        )
        self.zoom_spin.setEnabled(True)
        self.suggested_button.setEnabled(True)
        self.prepared_label.setText(
            f"Bounds: {prepared.bounds.format_bounds_txt()}\n"
            f"DEM resolution: {prepared.resolution_m:.2f} m/px  ·  "
            f"auto-suggested zoom: {prepared.suggested_zoom}"
        )
        self.suggested_label.setText(
            f"Auto-suggested zoom: {prepared.suggested_zoom} (closest to the DEM resolution)"
        )
        zoom = self.state.zoom if self.state.zoom is not None else prepared.suggested_zoom
        self.zoom_spin.setValue(max(0, min(22, int(zoom))))
        fmt = self.state.settings.effective_output_format(available=self._qet1_available)
        if fmt not in self._visible_keys:
            fmt = "png"
        self.png_radio.setChecked(fmt == "png")
        for key in self._visible_keys:
            if key != "png":
                self._format_radios[key].setChecked(fmt == key)
        self.scale_spin.setValue(int(self.state.settings.qet1_scale))
        self.zstd_spin.setValue(int(self.state.settings.zstd_level))
        self._updating = False
        self._sync_format_controls(fmt)
        self._recompute()
        self._refresh_layout()

    def _current_format(self) -> str:
        for choice in self._visible_choices():
            if self._format_radios[choice.key].isChecked():
                return choice.key
        return "png"

    def _sync_format_controls(self, fmt: str | None = None) -> None:
        fmt = fmt or self._current_format()
        qet1_selected = fmt == "qet1"
        self.qet1_controls.setVisible(qet1_selected)
        self.scale_spin.setEnabled(qet1_selected)
        self.zstd_spin.setEnabled(qet1_selected)
        self.precision_label.setVisible(qet1_selected)
        if qet1_selected:
            scale = int(self.scale_spin.value())
            precision = 1.0 / scale
            limit = defaults.QET1_MAX_ABS / scale
            self.precision_label.setText(
                f"Elevation step: {precision:.4g} m · Max height range: ±{int(limit):,} m "
                "(int16 quantization; tiles outside the range are rejected and reported)."
            )
        else:
            self.precision_label.setText("")
        choice = choice_for(fmt)
        note = choice.selected_note
        if (
            not qet1_selected
            and self.state.settings.show_advanced_qet1
            and not self._qet1_available
        ):
            note = f"{note} {QET1_INSTALL_HINT}"
        self.format_note.setText(note)
        self.format_note.setVisible(bool(note))

    def _refresh_layout(self) -> None:
        """Let the surrounding scroll area pick up changed card/control heights."""
        layout = self.layout()
        if layout is not None:
            layout.invalidate()
        self.updateGeometry()
        QTimer.singleShot(0, self._apply_layout_update)

    def _apply_layout_update(self) -> None:
        self.updateGeometry()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        """Height-for-width aware minimum so wrapped format cards scroll instead of clipping."""
        base = super().minimumSizeHint()
        layout = self.layout()
        if layout is not None and layout.hasHeightForWidth():
            width = max(self.width(), base.width())
            needed = int(layout.totalHeightForWidth(width))
            return QSize(base.width(), max(base.height(), needed))
        return base

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        QTimer.singleShot(0, self._apply_layout_update)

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
        self.estimate_stats.set_stats(plan_estimate_stats(estimate, fmt))
        resolution = format_pixel_resolution(
            estimate.ground_resolution_m, getattr(prepared, "resolution_m", None)
        )
        self.resolution_label.setText(f"{resolution}  ·  tile span {estimate.tile_span_m:.1f} m")
        ext = choice_for(fmt).extension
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
            model = build_planned_map_model(plan, fmt)
        except (HeightPipeError, ValueError) as exc:
            self.map_view.set_model(None)
            self._set_map_caption(f"Planned map unavailable: {exc}")
            return
        self.map_view.set_model(model, footprints=self._footprints, planned=True)
        footprint_text = ""
        if self._footprints:
            names = ", ".join(item.label for item in self._footprints[:4])
            if len(self._footprints) > 4:
                names += f", … (+{len(self._footprints) - 4} more)"
            footprint_text = f"\nSource files: {len(self._footprints)} — {names}"
        self._set_map_caption(
            f"Planned tile grid at zoom {zoom}: {plan.tile_count} tiles "
            f"({plan.tile_range.columns} × {plan.tile_range.rows}) · "
            f"Bounds (WGS84): {plan.bounds.format_bounds_txt()}{footprint_text}"
        )

    def _show_estimate_error(self) -> None:
        self.estimate_stats.set_stats(
            [
                ("—", "Planned tiles"),
                ("—", "Tile grid"),
                ("—", "Per pixel"),
                ("—", "Estimated size"),
            ]
        )
        self.resolution_label.setText("—")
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
        self._sync_format_controls()
        self._recompute()
        self._refresh_layout()

    def _on_format_parameter_changed(self, *_args: object) -> None:
        if self._updating:
            return
        self._sync_format_controls()
        self._recompute()
        self._refresh_layout()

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
