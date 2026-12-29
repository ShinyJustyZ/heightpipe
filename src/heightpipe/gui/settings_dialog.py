"""Settings dialog: formats (advanced QET1 opt-in), QET1 params, verification and map options."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from heightpipe.config import defaults
from heightpipe.config import settings as settings_io
from heightpipe.config.settings import Settings
from heightpipe.core.errors import ConfigError, HeightPipeError
from heightpipe.gui.format_choices import (
    QET1_ADVANCED_HINT,
    QET1_INSTALL_HINT,
    visible_format_choices,
)
from heightpipe.gui.widgets.wrapping import apply_wrapping_label_policy

VERIFY_MODE_ITEMS = (
    ("Full — checks + source sampling (default)", "full"),
    ("Fast — checks only (no source sampling)", "fast"),
    ("Skip — no automatic verification", "skip"),
)
ZSTD_HINT = defaults.DEFAULT_ZSTD_HINT
ZSTD_SHORT = (
    "Lower zstd levels tile faster; higher levels make smaller files. Tile precision is unchanged."
)
VERIFY_HINT = (
    "Full checks bounds.txt, expected/missing/corrupt tiles, decodes every tile and compares "
    "each tile's elevations with the source DEM. Fast skips the slow source comparison. Skip "
    "writes tiles + bounds.txt and leaves verification to the Verify report page "
    "(Run verification again) or the verify command."
)
VERIFY_SHORT = (
    "Full compares each tile with the source DEM (slowest); Fast skips that check; Skip "
    "verifies later on the Verify report page."
)
VERIFY_DETAIL_ITEMS = (
    ("Issues only — aggregates + capped issue records (default)", "issues"),
    ("Issues + OK tile sample — up to 100 OK records", "sample"),
    ("Full record list — every decoded tile", "full"),
)
BASEMAP_HINT = (
    "Optional; toggle it and adjust the basemap opacity on the map pane. Tiles are fetched "
    "asynchronously and cached in the user config folder; cache headers are honoured and "
    "expired tiles are revalidated. Without network the fallback is a plain dark grid."
)
BASEMAP_PROVIDER_HINT = (
    "The tile URL template must contain {z}, {x} and {y}. Cached tiles are kept in a separate "
    "folder per provider host. The attribution text/link and optional report-an-issue link are "
    "shown under every map; leave a link empty to show plain text or hide that link."
)
PNG_FORMAT_HINT = (
    "PNG stores 1/256 m Terrarium elevations and works with standard TerraPlusMinus, "
    "TerraPlusPlus and other tools."
)
QET1_FORMAT_HINT = (
    "QET1 stores quantized int16 deltas for Shiny's custom-loader T+- builds; it is not "
    "readable by official TerraPlusMinus builds."
)


class SettingsDialog(QDialog):
    """Edit and persist user settings (advanced QET1 opt-in, verification, workers, map)."""

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("HeightPipe Settings")
        self.setMinimumWidth(520)
        self._initial = settings
        self._new_settings: Settings | None = None
        self._qet1_available = settings_io.qet1_available()
        self._advanced = bool(settings.show_advanced_qet1)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setObjectName("settingsScroll")
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(4, 4, 10, 4)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._form = form

        self.format_combo = QComboBox()
        form.addRow("Output format:", self.format_combo)
        self.format_hint = self._hint("")
        form.addRow("", self.format_hint)

        self.advanced_check = QCheckBox("Show advanced QET1 format (custom loader required)")
        self.advanced_check.setToolTip(QET1_ADVANCED_HINT)
        self.advanced_check.setChecked(self._advanced)
        self.advanced_check.toggled.connect(self._on_advanced_toggled)
        form.addRow("Advanced formats:", self.advanced_check)
        self.advanced_hint = self._hint(QET1_ADVANCED_HINT)
        self.advanced_hint.setToolTip(QET1_ADVANCED_HINT)
        form.addRow("", self.advanced_hint)

        self.scale_spin = QSpinBox()
        self.scale_spin.setRange(1, 1000)
        self.scale_spin.setValue(int(settings.qet1_scale))
        form.addRow("QET1 scale (1/scale m):", self.scale_spin)
        self.scale_hint = self._hint("")
        form.addRow("", self.scale_hint)

        self.zstd_spin = QSpinBox()
        self.zstd_spin.setRange(defaults.ZSTD_LEVEL_MIN, defaults.ZSTD_LEVEL_MAX)
        self.zstd_spin.setValue(int(settings.zstd_level))
        self.zstd_spin.setToolTip(ZSTD_HINT)
        form.addRow("QET1 zstd level:", self.zstd_spin)
        self.zstd_hint = self._hint(ZSTD_SHORT)
        self.zstd_hint.setToolTip(ZSTD_HINT)
        form.addRow("", self.zstd_hint)

        self.verify_combo = QComboBox()
        self.verify_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.verify_combo.setMinimumContentsLength(30)
        for label, value in VERIFY_MODE_ITEMS:
            self.verify_combo.addItem(label, value)
        verify_index = self.verify_combo.findData(settings.verify_mode)
        self.verify_combo.setCurrentIndex(max(0, verify_index))
        self.verify_combo.setToolTip(
            VERIFY_HINT + " The Verify report page can still verify the output later in full mode."
        )
        form.addRow("Post-run verification:", self.verify_combo)
        self.verify_hint = self._hint(VERIFY_SHORT)
        self.verify_hint.setToolTip(self.verify_combo.toolTip())
        form.addRow("", self.verify_hint)

        self.verify_detail_combo = QComboBox()
        for label, value in VERIFY_DETAIL_ITEMS:
            self.verify_detail_combo.addItem(label, value)
        detail_index = self.verify_detail_combo.findData(settings.verify_detail)
        self.verify_detail_combo.setCurrentIndex(max(0, detail_index))
        self.verify_detail_combo.setToolTip(
            "Controls how much per-tile detail the verification report keeps. All modes compute "
            "the same aggregate counts, NoData % and elevation range."
        )
        form.addRow("Verify report detail:", self.verify_detail_combo)

        self.workers_spin = QSpinBox()
        self.workers_spin.setRange(0, 256)
        self.workers_spin.setSpecialValueText("Auto (all CPUs)")
        self.workers_spin.setValue(int(settings.workers) if settings.workers is not None else 0)
        form.addRow("Worker processes:", self.workers_spin)

        self.resampling_combo = QComboBox()
        for name in defaults.ALLOWED_RESAMPLING:
            self.resampling_combo.addItem(name, name)
        index = self.resampling_combo.findData(settings.resampling)
        if index >= 0:
            self.resampling_combo.setCurrentIndex(index)
        form.addRow("Tile resampling:", self.resampling_combo)

        self.basemap_check = QCheckBox(
            "Show online basemap (OpenStreetMap by default) in map views"
        )
        self.basemap_check.setChecked(bool(settings.basemap_enabled))
        self.basemap_check.setToolTip(
            "Map views draw online tiles underneath the tile grid/source footprint (cached "
            "locally, clickable attribution shown). When offline they fall back to a plain grid; "
            "HEIGHTPIPE_BASEMAP=off disables fetching entirely."
        )
        form.addRow("Map basemap:", self.basemap_check)
        self.basemap_hint = self._hint(BASEMAP_HINT)
        form.addRow("", self.basemap_hint)

        self.tile_url_edit = QLineEdit(settings.basemap_tile_url)
        form.addRow("Basemap tile URL:", self.tile_url_edit)
        self.attribution_edit = QLineEdit(settings.basemap_attribution)
        form.addRow("Attribution text:", self.attribution_edit)
        self.attribution_url_edit = QLineEdit(settings.basemap_attribution_url)
        form.addRow("Attribution link:", self.attribution_url_edit)
        self.issue_url_edit = QLineEdit(settings.basemap_issue_url)
        form.addRow("Report map issue link:", self.issue_url_edit)
        self.basemap_provider_hint = self._hint(BASEMAP_PROVIDER_HINT)
        form.addRow("", self.basemap_provider_hint)

        content_layout.addLayout(form)
        self.qet1_note = self._hint("")
        content_layout.addWidget(self.qet1_note)
        content_layout.addStretch(1)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        selected = settings.effective_output_format(available=self._qet1_available)
        self._populate_formats(selected)
        self.format_combo.currentIndexChanged.connect(self._sync_enabled)
        self.scale_spin.valueChanged.connect(self._update_scale_hint)
        self._sync_enabled()
        apply_wrapping_label_policy(self)
        content_height = content.sizeHint().height()
        self.resize(600, min(720, max(440, content_height + 110)))

    @staticmethod
    def _hint(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("hintLabel")
        label.setWordWrap(True)
        return label

    @property
    def result_settings(self) -> Settings | None:
        """The saved settings after OK, or None if the dialog was cancelled."""
        return self._new_settings

    def _populate_formats(self, selected: str) -> None:
        choices = visible_format_choices(
            show_advanced=self._advanced, qet1_available=self._qet1_available
        )
        self.format_combo.blockSignals(True)
        self.format_combo.clear()
        for choice in choices:
            self.format_combo.addItem(choice.combo_label, choice.key)
        index = self.format_combo.findData(selected)
        self.format_combo.setCurrentIndex(index if index >= 0 else 0)
        self.format_combo.blockSignals(False)

    def _on_advanced_toggled(self, checked: bool) -> None:
        self._advanced = bool(checked)
        current = str(self.format_combo.currentData() or "png")
        target = current if self._advanced else "png"
        self._populate_formats(target)
        self._sync_enabled()

    def _set_row_visible(self, widget: QWidget, visible: bool) -> None:
        self._form.setRowVisible(widget, visible)

    def _update_scale_hint(self, value: int | None = None) -> None:
        scale = int(value if value is not None else self.scale_spin.value())
        precision = 1.0 / scale
        limit = defaults.QET1_MAX_ABS / scale
        self.scale_hint.setText(
            f"Precision {precision:g} m; representable range ±{limit:.2f} m. "
            "Tiles with higher elevations are rejected (use a lower scale)."
        )

    def _sync_enabled(self, *_args: object) -> None:
        qet1_selected = (
            self.format_combo.currentData() == "qet1" and self._advanced and self._qet1_available
        )
        self.scale_spin.setEnabled(qet1_selected)
        self.zstd_spin.setEnabled(qet1_selected)
        for widget in (self.scale_spin, self.scale_hint, self.zstd_spin, self.zstd_hint):
            self._set_row_visible(widget, qet1_selected)
        if qet1_selected:
            self._update_scale_hint()
            self.format_hint.setText(QET1_FORMAT_HINT)
        else:
            self.format_hint.setText(PNG_FORMAT_HINT)
        self._sync_qet1_note(qet1_selected)

    def _sync_qet1_note(self, qet1_selected: bool) -> None:
        if not self._advanced:
            self.qet1_note.setText("")
            self.qet1_note.setVisible(False)
            return
        if not self._qet1_available:
            text = QET1_INSTALL_HINT
        elif qet1_selected:
            text = (
                "QET1 is opt-in per output folder: tiles are written as <y>.qet1 and never "
                "mixed with PNG tiles in the same dataset folder."
            )
        else:
            text = (
                "Advanced QET1 format is enabled above; choose QET1 as output format to use it. "
                "PNG remains the safe default."
            )
        self.qet1_note.setText(text)
        self.qet1_note.setVisible(True)

    def _build_settings(self) -> Settings:
        workers_value = int(self.workers_spin.value())
        show_advanced = bool(self.advanced_check.isChecked())
        selected = str(self.format_combo.currentData() or "png")
        if not show_advanced or not self._qet1_available:
            selected = "png"
        return replace(
            self._initial,
            output_format=selected,
            show_advanced_qet1=show_advanced,
            qet1_scale=int(self.scale_spin.value()),
            zstd_level=int(self.zstd_spin.value()),
            resampling=str(self.resampling_combo.currentData() or defaults.DEFAULT_RESAMPLING),
            workers=None if workers_value == 0 else workers_value,
            verify_mode=str(self.verify_combo.currentData() or defaults.DEFAULT_VERIFY_MODE),
            verify_detail=str(
                self.verify_detail_combo.currentData() or defaults.DEFAULT_VERIFY_DETAIL
            ),
            basemap_enabled=bool(self.basemap_check.isChecked()),
            basemap_tile_url=self.tile_url_edit.text().strip(),
            basemap_attribution=self.attribution_edit.text().strip(),
            basemap_attribution_url=self.attribution_url_edit.text().strip(),
            basemap_issue_url=self.issue_url_edit.text().strip(),
        )

    def _accept(self) -> None:
        try:
            new_settings = self._build_settings()
            new_settings.validate()
            settings_io.save(None, new_settings)
        except (ConfigError, HeightPipeError, OSError, ValueError) as exc:
            QMessageBox.warning(
                self,
                "Settings not saved",
                f"Could not save settings:\n{exc}\n\nFix the value and try again.",
            )
            return
        self._new_settings = new_settings
        self.accept()
