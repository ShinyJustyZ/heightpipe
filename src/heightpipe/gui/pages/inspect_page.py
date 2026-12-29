"""Wizard page 2: source inspection summary, one-click fixes and DEM preparation."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from heightpipe.core.errors import HeightPipeError
from heightpipe.gui.formatting import (
    fixes_overview,
    inspection_file_rows,
    inspection_takeaway,
    prepared_details_text,
    prepared_details_truncated,
    prepared_stats,
    summarize_inspection,
    summarize_prepared,
)
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.footprint_view import FootprintView
from heightpipe.gui.widgets.stat_chips import StatChips
from heightpipe.gui.widgets.status_pill import StatusBanner, StatusPillDelegate
from heightpipe.gui.widgets.wrapping import relayout, scroll_into_view
from heightpipe.gui.workers import (
    TaskController,
    WorkerOutcome,
    format_progress,
    inspect_task,
    prepare_bar_percent,
    prepare_task,
)
from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.source_footprint import (
    compute_source_footprints,
    format_footprint_caption,
)

LIDAR_ENGINE_ITEMS = (
    ("laspy — classified points (default)", "laspy"),
    ("CloudCompare QCSF — cloth filter", "cloudcompare-csf"),
    ("PDAL CSF — cloth filter", "pdal-csf"),
)
MAX_INSPECTION_ROWS = 200
ISSUES_COLUMN_WIDTH = 210


class InspectPage(WizardPage):
    """Shows what was found, lets the user set fixes, then runs the prepare stage."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.controller = TaskController(self)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_outcome)
        self._inspected_source: str | None = None
        self._fix_error: str | None = None
        self._busy = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        title = QLabel("2 · Inspect & fixes")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Check the source files, apply optional fixes on working copies only if something "
            "is wrong, then build the DEM that will be tiled. Your source files are never modified."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)

        self.status_label = StatusBanner("Waiting for a source folder…")
        layout.addWidget(self.status_label)

        self.inspect_row = QWidget()
        inspect_row = QHBoxLayout(self.inspect_row)
        inspect_row.setContentsMargins(0, 0, 0, 0)
        self.inspect_busy_label = QLabel("Inspecting files…")
        self.inspect_busy_label.setObjectName("statusLabel")
        self.inspect_bar = QProgressBar()
        self.inspect_bar.setRange(0, 0)
        self.inspect_bar.setTextVisible(False)
        self.inspect_bar.setMaximumWidth(220)
        inspect_row.addWidget(self.inspect_busy_label)
        inspect_row.addWidget(self.inspect_bar)
        inspect_row.addStretch(1)
        self.inspect_row.setVisible(False)
        layout.addWidget(self.inspect_row)

        summary_group = QGroupBox("Source summary")
        summary_layout = QVBoxLayout(summary_group)
        summary_layout.setSpacing(4)
        self.summary_headline = QLabel("—")
        self.summary_headline.setObjectName("headlineLabel")
        self.summary_headline.setWordWrap(True)
        summary_layout.addWidget(self.summary_headline)
        self.summary_label = QLabel("—")
        self.summary_label.setObjectName("detailLabel")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        summary_layout.addWidget(self.summary_label)
        layout.addWidget(summary_group)

        files_group = QGroupBox("Files")
        files_layout = QVBoxLayout(files_group)
        self.files_table = QTableWidget(0, 3)
        self.files_table.setHorizontalHeaderLabels(["File", "Details", "Issues"])
        self.files_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.files_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.files_table.setShowGrid(False)
        self.files_table.verticalHeader().setVisible(False)
        self.files_table.verticalHeader().setDefaultSectionSize(30)
        header = self.files_table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.files_table.setColumnWidth(0, 180)
        self.files_table.setColumnWidth(2, ISSUES_COLUMN_WIDTH)
        self.files_table.setFixedHeight(86)
        self.files_table.setItemDelegateForColumn(
            2, StatusPillDelegate(self.files_table, kind="files")
        )
        files_layout.addWidget(self.files_table)
        layout.addWidget(files_group)

        self.footprint_view = FootprintView()

        fixes_group = QGroupBox("Optional fixes (only if something is wrong)")
        fixes_layout = QVBoxLayout(fixes_group)
        fixes_intro = QLabel(
            "These are optional. Any fix is applied to working copies — your source files "
            "are never modified. If nothing is wrong, just prepare the DEM below."
        )
        fixes_intro.setObjectName("hintLabel")
        fixes_intro.setWordWrap(True)
        fixes_layout.addWidget(fixes_intro)
        self.fixes_summary_label = QLabel("—")
        self.fixes_summary_label.setObjectName("statusLabel")
        self.fixes_summary_label.setWordWrap(True)
        fixes_layout.addWidget(self.fixes_summary_label)
        fixes_form = QFormLayout()
        fixes_layout.addLayout(fixes_form)
        self._fixes_form = fixes_form
        self.epsg_edit = QLineEdit()
        self.epsg_edit.setPlaceholderText("e.g. 25833")
        self.crs_hint = QLabel()
        self.crs_hint.setObjectName("hintLabel")
        self.crs_hint.setWordWrap(True)
        crs_box = QWidget()
        crs_row = QVBoxLayout(crs_box)
        crs_row.setContentsMargins(0, 0, 0, 0)
        crs_row.addWidget(self.epsg_edit)
        crs_row.addWidget(self.crs_hint)
        fixes_form.addRow("EPSG code:", crs_box)

        self.nodata_edit = QLineEdit()
        self.nodata_edit.setPlaceholderText("e.g. -32768")
        self.button_nd = QPushButton("Use -32768")
        self.button_nd.clicked.connect(lambda: self.nodata_edit.setText("-32768"))
        self.button_clear = QPushButton("Clear")
        self.button_clear.clicked.connect(self.nodata_edit.clear)
        nodata_box = QWidget()
        nodata_row = QHBoxLayout(nodata_box)
        nodata_row.setContentsMargins(0, 0, 0, 0)
        nodata_row.addWidget(self.nodata_edit, 1)
        nodata_row.addWidget(self.button_nd)
        nodata_row.addWidget(self.button_clear)
        fixes_form.addRow("NoData override:", nodata_box)
        self._crs_row_widget = crs_box
        self._nodata_row_widget = nodata_box

        self.feet_check = QCheckBox("Convert heights from feet to metres (optional, × 0.3048)")
        self.feet_check.setToolTip(
            "Convert elevations from feet to metres (multiply by 0.3048) for the elevation "
            "range and summary stats."
        )
        fixes_form.addRow("", self.feet_check)
        self.flip_hint = QLabel()
        self.flip_hint.setObjectName("hintLabel")
        self.flip_hint.setWordWrap(True)
        fixes_form.addRow("", self.flip_hint)
        layout.addWidget(fixes_group)

        self.lidar_group = QGroupBox("LiDAR to DEM")
        lidar_form = QFormLayout(self.lidar_group)
        self.lidar_classes_edit = QLineEdit("2")
        self.lidar_classes_edit.setPlaceholderText("2  or  2,5  or  1-2")
        lidar_form.addRow("Ground classification:", self.lidar_classes_edit)
        self.lidar_engine_combo = QComboBox()
        for label, value in LIDAR_ENGINE_ITEMS:
            self.lidar_engine_combo.addItem(label, value)
        lidar_form.addRow("Engine:", self.lidar_engine_combo)
        self.grid_step_spin = QDoubleSpinBox()
        self.grid_step_spin.setRange(0.05, 1000.0)
        self.grid_step_spin.setDecimals(3)
        self.grid_step_spin.setSingleStep(0.5)
        self.grid_step_spin.setValue(1.0)
        lidar_form.addRow("DEM cell size (CRS units):", self.grid_step_spin)
        self.cell_stat_combo = QComboBox()
        self.cell_stat_combo.addItem("min — lowest point per cell", "min")
        self.cell_stat_combo.addItem("avg — mean of points per cell", "avg")
        lidar_form.addRow("Cell value:", self.cell_stat_combo)
        self.fill_combo = QComboBox()
        self.fill_combo.addItem("NoData — leave empty cells empty", "nodata")
        self.fill_combo.addItem("Nearest neighbour — fill up to 2 cells", "nearest")
        lidar_form.addRow("Empty cells:", self.fill_combo)
        lidar_hint = QLabel(
            "Classified clouds (engine laspy) keep only the selected ASPRS classes; ground is "
            "class 2. CloudCompare / PDAL cloth filters are optional external tools for "
            "unclassified clouds."
        )
        lidar_hint.setObjectName("hintLabel")
        lidar_hint.setWordWrap(True)
        lidar_form.addRow("", lidar_hint)
        layout.addWidget(self.lidar_group)

        action_row = QHBoxLayout()
        self.prepare_button = QPushButton("Prepare DEM with these fixes")
        self.prepare_button.setObjectName("primaryButton")
        self.prepare_button.clicked.connect(self._start_prepare)
        action_row.addWidget(self.prepare_button)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self._cancel_task)
        self.cancel_button.setVisible(False)
        action_row.addWidget(self.cancel_button)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setMaximumWidth(220)
        self.progress_bar.setVisible(False)
        action_row.addWidget(self.progress_bar)
        action_row.addStretch(1)
        layout.addLayout(action_row)

        self.result_group = QGroupBox("Prepared DEM")
        result_layout = QVBoxLayout(self.result_group)
        result_layout.setSpacing(6)
        self.result_stats = StatChips()
        result_layout.addWidget(self.result_stats)
        self.result_label = QLabel("—")
        self.result_label.setObjectName("detailLabel")
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        result_layout.addWidget(self.result_label)
        self.details_button = QPushButton("Show full details…")
        self.details_button.clicked.connect(self._show_prepared_details)
        self.details_button.setVisible(False)
        result_layout.addWidget(self.details_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.result_group.setVisible(False)
        layout.addWidget(self.result_group)
        layout.addStretch(1)
        self._set_busy(False)

    # ------------------------------------------------------------------ state sync
    def refresh(self) -> None:
        inspection = self.state.inspection
        if inspection is None:
            self._inspected_source = None
            self._populate_empty()
            return
        self._populate_from_inspection(inspection)
        self._sync_fields_from_state()
        self._show_prepared()

    def _populate_empty(self) -> None:
        busy_text = "Inspecting…" if self.controller.is_running else "—"
        self.summary_headline.setText(busy_text)
        self.summary_label.setText(busy_text)
        self.files_table.setRowCount(0)
        self.files_table.setFixedHeight(86)
        self.result_stats.clear()
        self.result_group.setVisible(False)
        self.lidar_group.setVisible(False)
        self.crs_hint.setText("")
        self.flip_hint.setText("")
        self.fixes_summary_label.setText("—")
        self._fixes_form.setRowVisible(self._crs_row_widget, False)
        self._fixes_form.setRowVisible(self._nodata_row_widget, False)
        self._fixes_form.setRowVisible(self.flip_hint, False)
        self.footprint_view.set_footprints(())
        self._set_map_caption("")
        self._sync_fix_enabled()

    def _sync_fix_enabled(self) -> None:
        inspection = self.state.inspection
        idle = not self._busy
        overview = fixes_overview(inspection) if inspection is not None else None
        epsg_on = bool(idle and overview is not None and overview.needs_epsg)
        nodata_on = bool(idle and overview is not None and overview.needs_nodata)
        self.epsg_edit.setEnabled(epsg_on)
        self.nodata_edit.setEnabled(nodata_on)
        self.button_nd.setEnabled(nodata_on)
        self.button_clear.setEnabled(nodata_on)
        self.feet_check.setEnabled(bool(idle and overview is not None and overview.has_raster))
        self.lidar_group.setEnabled(bool(idle and overview is not None))
        self.prepare_button.setEnabled(bool(idle and overview is not None))

    def _populate_from_inspection(self, inspection: InputInspection) -> None:
        self.summary_headline.setText(inspection_takeaway(inspection))
        self.summary_label.setText(summarize_inspection(inspection))
        rows = inspection_file_rows(inspection, limit=MAX_INSPECTION_ROWS)
        self.files_table.blockSignals(True)
        self.files_table.setUpdatesEnabled(False)
        try:
            self.files_table.clearContents()
            self.files_table.setRowCount(len(rows))
            for row_index, (name, details, issues) in enumerate(rows):
                for col, text in enumerate((name, details, issues)):
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    if col == 1:
                        item.setForeground(QColor("#64748b"))
                    self.files_table.setItem(row_index, col, item)
        finally:
            self.files_table.setUpdatesEnabled(True)
            self.files_table.blockSignals(False)
        header_height = max(34, self.files_table.horizontalHeader().sizeHint().height())
        row_height = max(30, self.files_table.verticalHeader().defaultSectionSize())
        table_height = header_height + max(1, len(rows)) * row_height + 12
        self.files_table.setFixedHeight(max(92, min(240, table_height)))
        overview = fixes_overview(inspection)
        self.fixes_summary_label.setText(overview.summary)
        self._fixes_form.setRowVisible(self._crs_row_widget, overview.needs_epsg)
        self._fixes_form.setRowVisible(self._nodata_row_widget, overview.needs_nodata)
        self._fixes_form.setRowVisible(self.flip_hint, overview.flipped > 0)
        if overview.needs_epsg:
            self.crs_hint.setText(
                "CRS is missing or inconsistent — enter the EPSG code (e.g. 25833 for UTM 33N). "
                "It is written to working copies only."
            )
        else:
            self.crs_hint.setText("")
            self.epsg_edit.clear()
        if overview.needs_nodata:
            self.nodata_edit.setPlaceholderText("e.g. -32768")
        else:
            self.nodata_edit.clear()
        if overview.flipped:
            self.flip_hint.setText(
                f"{overview.flipped} raster(s) have a positive N-S pixel size (flipped); they are "
                "corrected automatically on working copies."
            )
        else:
            self.flip_hint.setText("")
        self._sync_fix_enabled()
        has_lidar = inspection.lidar is not None
        self.lidar_group.setVisible(has_lidar)
        if has_lidar and inspection.lidar is not None:
            histograms = [inspection.histogram_for(info.path) for info in inspection.lidar.files]
            ground = sum(hist.count(2) for hist in histograms if hist is not None)
            total = sum(hist.total for hist in histograms if hist is not None)
            self.prepare_button.setToolTip(
                f"Class 2 (ground) points in the source: {ground} of {total}. "
                "Change the ground classification field to use other codes."
            )
        footprints = compute_source_footprints(inspection)
        self.footprint_view.set_footprints(footprints)
        self._set_map_caption(format_footprint_caption(footprints) if footprints else "")
        if footprints:
            relayout(self)

    def _sync_fields_from_state(self) -> None:
        self.epsg_edit.setText(str(self.state.epsg) if self.state.epsg else "")
        self.nodata_edit.setText(
            f"{self.state.nodata_value:g}" if self.state.nodata_value is not None else ""
        )
        self.feet_check.setChecked(bool(self.state.feet_to_metres))
        self.lidar_classes_edit.setText(self.state.lidar_selection_text or "2")
        index = self.lidar_engine_combo.findData(self.state.lidar_engine)
        if index >= 0:
            self.lidar_engine_combo.setCurrentIndex(index)
        self.grid_step_spin.setValue(float(self.state.lidar_grid_step))
        index = self.cell_stat_combo.findData(self.state.lidar_cell_stat)
        if index >= 0:
            self.cell_stat_combo.setCurrentIndex(index)
        index = self.fill_combo.findData(self.state.lidar_fill)
        if index >= 0:
            self.fill_combo.setCurrentIndex(index)

    def _show_prepared(self) -> None:
        prepared = self.state.prepared
        if prepared is None:
            self.result_stats.clear()
            self.details_button.setVisible(False)
            self.result_group.setVisible(False)
            return
        self.result_stats.set_stats(prepared_stats(prepared))
        self.result_label.setText(summarize_prepared(prepared))
        self.details_button.setVisible(prepared_details_truncated(prepared))
        self.result_group.setVisible(True)

    def _show_prepared_details(self) -> None:
        prepared = self.state.prepared
        if prepared is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Prepared DEM — full details")
        dialog.resize(640, 480)
        dialog_layout = QVBoxLayout(dialog)
        text_edit = QPlainTextEdit()
        text_edit.setReadOnly(True)
        text_edit.setPlainText(prepared_details_text(prepared))
        dialog_layout.addWidget(text_edit)
        close_button = QPushButton("Close")
        close_button.clicked.connect(dialog.accept)
        dialog_layout.addWidget(close_button, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.exec()

    # ------------------------------------------------------------------ task lifecycle
    def on_enter(self) -> None:
        super().on_enter()
        source = self.state.source_dir
        if source is None:
            self._populate_empty()
            return
        if self.state.inspection is not None:
            self._inspected_source = str(source)
            return
        if self.controller.is_running:
            return
        key = str(source)
        self._inspected_source = key
        self._start_inspect(key, with_histograms=True)

    def _start_inspect(self, source_key: str, *, with_histograms: bool) -> None:
        self._populate_empty()
        self.fixes_summary_label.setText("Inspecting source files — please wait…")
        self._set_status("Inspecting source folder…", "info")
        self._set_busy(True, inspecting=True)
        self.controller.start(
            lambda progress, cancel: inspect_task(
                source_key,
                with_histograms=with_histograms,
                progress=progress,
                cancel_token=cancel,
            ),
            "inspect",
        )

    def _start_prepare(self) -> None:
        if self.controller.is_running:
            return
        error = self._validate_for_prepare()
        if error is not None:
            QMessageBox.warning(self, "Cannot prepare DEM", error)
            return
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setVisible(True)
        self._set_status("Preparing DEM…", "info")
        self._set_busy(True)
        try:
            request = self.state.prepare_request()
        except (HeightPipeError, ValueError) as exc:
            self._set_busy(False)
            QMessageBox.warning(self, "Cannot prepare DEM", str(exc))
            return
        self.controller.start(
            lambda progress, cancel: prepare_task(request, progress=progress, cancel_token=cancel),
            "prepare",
        )

    def _cancel_task(self) -> None:
        if self.controller.is_running:
            self.controller.cancel()
            self.cancel_button.setEnabled(False)
            self._set_status("Cancelling… waiting for the task to stop.", "warning")

    def _on_progress(self, event: object) -> None:
        stage = getattr(event, "stage", "")
        if stage == "prepare":
            percent = prepare_bar_percent(event)
            if percent is not None:
                self.progress_bar.setValue(min(99, percent))
        elif stage == "inspect" and self.controller.is_running:
            self.inspect_busy_label.setText(format_progress(event))
        self._set_status(format_progress(event), "info")

    def _on_outcome(self, outcome: WorkerOutcome) -> None:
        self._set_busy(False)
        if outcome.kind == "inspect":
            self._handle_inspect_outcome(outcome)
        elif outcome.kind == "prepare":
            self._handle_prepare_outcome(outcome)

    def _handle_inspect_outcome(self, outcome: WorkerOutcome) -> None:
        if outcome.cancelled:
            self._set_status("Inspection cancelled.", "warning")
            self.fixes_summary_label.setText("—")
            return
        if not outcome.ok:
            self._inspected_source = None
            self.state.inspection = None
            self.summary_headline.setText("—")
            self.summary_label.setText("—")
            self.fixes_summary_label.setText("—")
            self._set_status(f"Inspection failed: {outcome.error}", "error")
            QMessageBox.warning(self, "Inspection failed", outcome.error or "Unknown error")
            return
        inspection = outcome.payload["inspection"]
        self.state.inspection = inspection
        self.state.epsg = None
        self.state.nodata_value = None
        self.state.prepared = None
        self._populate_from_inspection(inspection)
        self._show_prepared()
        self._set_status(
            "✓ Inspection complete — review the optional fixes, then prepare the DEM.", "ok"
        )
        self.changed.emit()

    def _handle_prepare_outcome(self, outcome: WorkerOutcome) -> None:
        if outcome.cancelled:
            self._set_status("Preparation cancelled. No DEM was written.", "warning")
            self.changed.emit()
            return
        if not outcome.ok:
            self._set_status(f"Preparation failed: {outcome.error}", "error")
            QMessageBox.warning(self, "Preparation failed", outcome.error or "Unknown error")
            self.changed.emit()
            return
        prepared = outcome.payload["result"]
        self.state.prepared = prepared
        self.state.zoom = prepared.zoom
        self.progress_bar.setValue(100)
        self._show_prepared()
        self._set_status("✓ Ready — DEM prepared. Click Next to choose zoom and format.", "ok")
        QTimer.singleShot(0, lambda: scroll_into_view(self.result_group))
        self.changed.emit()

    def _set_status(self, text: str, tone: str = "neutral") -> None:
        self.status_label.set_banner(text, tone)

    def _set_busy(self, busy: bool, *, inspecting: bool = False) -> None:
        self._busy = bool(busy)
        self.inspect_row.setVisible(bool(busy) and inspecting)
        self.cancel_button.setVisible(bool(busy))
        self.cancel_button.setEnabled(bool(busy))
        if not busy:
            self.progress_bar.setVisible(False)
        self._sync_fix_enabled()
        self.busy_changed.emit(busy)

    # ------------------------------------------------------------------ validation
    def apply(self) -> None:
        """Copy fix fields and LiDAR options into the shared wizard state."""
        self._fix_error = None
        epsg_text = self.epsg_edit.text().strip()
        if epsg_text:
            if not epsg_text.isdigit() or int(epsg_text) <= 0:
                self._fix_error = "EPSG must be a positive integer, e.g. 25833."
                return
            self.state.epsg = int(epsg_text)
        else:
            self.state.epsg = None
        nodata_text = self.nodata_edit.text().strip()
        self.state.nodata_value = None
        if nodata_text:
            try:
                self.state.nodata_value = float(nodata_text)
            except ValueError:
                self._fix_error = f"NoData override must be a number, got {nodata_text!r}."
                return
        self.state.feet_to_metres = self.feet_check.isChecked()
        if self.state.has_lidar():
            self.state.lidar_selection_text = self.lidar_classes_edit.text().strip() or "2"
            self.state.lidar_engine = str(self.lidar_engine_combo.currentData() or "laspy")
            self.state.lidar_grid_step = float(self.grid_step_spin.value())
            self.state.lidar_cell_stat = str(self.cell_stat_combo.currentData() or "min")
            self.state.lidar_fill = str(self.fill_combo.currentData() or "nodata")

    def _validate_for_prepare(self) -> str | None:
        self.apply()
        if self._fix_error:
            return self._fix_error
        inspection = self.state.inspection
        if inspection is None:
            return "The source folder has not been inspected yet."
        needs_epsg = inspection.has_missing_crs or not inspection.crs_consistent
        if needs_epsg and self.state.epsg is None:
            return (
                "This source has no usable CRS — enter the EPSG code (e.g. 25833 for UTM "
                "33N). It is assigned to working copies only."
            )
        if self.state.has_lidar():
            try:
                self.state.lidar_options()
            except HeightPipeError as exc:
                return str(exc)
        return None

    def validate(self) -> str | None:
        error = self._validate_for_prepare()
        if error is not None:
            return error
        if self.controller.is_running:
            return "Inspection or preparation is still running — wait for it to finish."
        if self.state.prepared is None:
            return (
                "Click 'Prepare DEM with these fixes' first: the DEM must be built before "
                "choosing zoom and format."
            )
        return None

    def on_leave(self) -> bool:
        self.apply()
        return True

    def shutdown(self) -> None:
        if self.controller.is_running:
            self.controller.cancel()
            self.controller.wait(10000)
