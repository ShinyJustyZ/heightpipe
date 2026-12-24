"""Wizard page: verification report, per-tile error browser and copyable bounds."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from heightpipe.gui.controllers.verify_controller import (
    BROWSER_FILTERS,
    TileBrowserRow,
    bounds_display_text,
    build_browser_rows,
    filter_browser_rows,
    format_report_summary,
    report_stats,
    sort_browser_rows,
    verify_inputs_from_state,
    verify_task,
)
from heightpipe.gui.controllers.verify_map import build_verify_map_model, verify_map_caption
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.map_view import MapView
from heightpipe.gui.widgets.stat_chips import StatChips
from heightpipe.gui.widgets.status_pill import StatusBanner, StatusPillDelegate
from heightpipe.gui.widgets.wrapping import relayout
from heightpipe.gui.workers import TaskController, WorkerOutcome, format_progress, progress_percent
from heightpipe.pipeline.verify_stage import VerifyReport

# Column order of the per-tile browser table and its pure sort keys.
TABLE_SORT_KEYS = ("rel", "status", "source_error", "qet1_error", "nodata", "elevation", "reason")
# Fixed widths avoid QHeaderView.ResizeToContents recomputing size hints for every cell,
# which froze the GUI for minutes when refilling thousands of tile rows (KI-14).
TABLE_COLUMN_WIDTHS = (170, 104, 136, 144, 86, 140, 220)


def _status_text(status: str) -> str:
    return "OK" if status == "ok" else status.replace("_", " ")


class VerifyPage(WizardPage):
    """Shows the latest verification report, a filterable tile browser and copyable bounds."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.controller = TaskController(self)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_outcome)
        self._report: VerifyReport | None = None
        self._rows: list[TileBrowserRow] = []
        self._displayed_rows: list[TileBrowserRow] = []
        self._sort_column = "status"
        self._sort_descending = False
        self._copied_timer = QTimer(self)
        self._copied_timer.setSingleShot(True)
        self._copied_timer.setInterval(2200)
        self.map_view = MapView()
        self.map_view.tileClicked.connect(self._on_tile_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        title = QLabel("6 · Verify report")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Checks the output layout, bounds.txt, expected/missing/corrupt tiles and every "
            "decoded tile's NoData and source error. Browse per-tile records below and copy "
            "bounds.txt for Terra++ / TerraPlusMinus."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)

        controls = QHBoxLayout()
        self.run_button = QPushButton("Run verification again")
        self.run_button.setObjectName("primaryButton")
        self.run_button.clicked.connect(self._run_verify)
        self.open_folder_button = QPushButton("Open output folder")
        self.open_folder_button.setToolTip(
            "Open the dataset output folder (bounds.txt + tile zoom folders) in the system "
            "file manager."
        )
        self.open_folder_button.clicked.connect(self._open_output_folder)
        self.verify_progress = QProgressBar()
        self.verify_progress.setRange(0, 100)
        self.verify_progress.setValue(0)
        self.verify_progress.setFormat("%p%")
        self.verify_progress.setMaximumWidth(180)
        self.verify_progress.setVisible(False)
        self.status_label = StatusBanner("No verification report yet.")
        controls.addWidget(self.run_button)
        controls.addWidget(self.open_folder_button)
        controls.addWidget(self.verify_progress)
        controls.addWidget(self.status_label, 1)
        layout.addLayout(controls)

        report_group = QGroupBox("Report")
        report_layout = QVBoxLayout(report_group)
        report_layout.setSpacing(6)
        self.report_stats = StatChips()
        report_layout.addWidget(self.report_stats)
        self.summary_label = QLabel(
            "Run the pipeline, then verify its output — or click Run verification."
        )
        self.summary_label.setObjectName("detailLabel")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        report_layout.addWidget(self.summary_label)
        layout.addWidget(report_group)

        bounds_group = QGroupBox("Copy bounds for Terra++ / TerraPlusMinus")
        bounds_group.setObjectName("boundsCard")
        bounds_layout = QHBoxLayout(bounds_group)
        self.bounds_edit = QLineEdit()
        self.bounds_edit.setReadOnly(True)
        self.bounds_edit.setPlaceholderText("bounds.txt contents appear here")
        self.copy_button = QPushButton("Copy bounds")
        self.copy_button.clicked.connect(self._copy_bounds)
        self.copied_label = QLabel("Copied!")
        self.copied_label.setObjectName("copiedLabel")
        self.copied_label.setVisible(False)
        self._copied_timer.timeout.connect(self.copied_label.hide)
        bounds_layout.addWidget(self.bounds_edit, 1)
        bounds_layout.addWidget(self.copy_button)
        bounds_layout.addWidget(self.copied_label)
        layout.addWidget(bounds_group)

        browser_group = QGroupBox("Per-tile error browser")
        browser_layout = QVBoxLayout(browser_group)
        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Show:"))
        self.filter_combo = QComboBox()
        for key, label in BROWSER_FILTERS:
            self.filter_combo.addItem(label, key)
        self.filter_combo.currentIndexChanged.connect(self._apply_filter)
        self.count_label = QLabel("No tile records yet.")
        self.count_label.setObjectName("hintLabel")
        filter_row.addWidget(self.filter_combo)
        filter_row.addWidget(self.count_label, 1)
        browser_layout.addLayout(filter_row)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            [
                "Tile",
                "Status",
                "Source error (m)",
                "QET1 grid error (m)",
                "NoData %",
                "Elevation range (m)",
                "Details",
            ]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setItemDelegateForColumn(1, StatusPillDelegate(self.table))
        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        for column, width in enumerate(TABLE_COLUMN_WIDTHS):
            self.table.setColumnWidth(column, width)
        header.setSortIndicator(1, Qt.SortOrder.AscendingOrder)
        header.sectionClicked.connect(self._on_header_clicked)
        self.table.setMinimumHeight(240)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        browser_layout.addWidget(self.table)
        sort_hint = QLabel(
            "Click a column header to sort (Status ascending lists OK tiles first; click again "
            "to reverse). Use the filter to show only OK tiles. Selecting a row highlights the "
            "tile on the map; clicking a tile selects its row."
        )
        sort_hint.setObjectName("hintLabel")
        sort_hint.setWordWrap(True)
        browser_layout.addWidget(sort_hint)
        self.legend_label = QLabel(
            '<span style="color:#1f7a4d">■</span> OK &nbsp; '
            '<span style="color:#dc2626">■</span> corrupt &nbsp; '
            '<span style="color:#eab308">■</span> missing &nbsp; '
            '<span style="color:#9333ea">■</span> unexpected &nbsp; '
            '<span style="color:#64748b">■</span> skipped empty'
        )
        self.legend_label.setTextFormat(Qt.TextFormat.RichText)
        self.legend_label.setObjectName("hintLabel")
        self.legend_label.setWordWrap(True)
        browser_layout.addWidget(self.legend_label)
        self.row_detail_label = QLabel("Select a tile row to inspect its full path and reason.")
        self.row_detail_label.setObjectName("hintLabel")
        self.row_detail_label.setWordWrap(True)
        self.row_detail_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        browser_layout.addWidget(self.row_detail_label)
        layout.addWidget(browser_group)
        layout.addStretch(1)
        self._sync_precision_column(None)
        self._sync_buttons(busy=False)

    # ------------------------------------------------------------------ state
    def _sync_precision_column(self, report: VerifyReport | None) -> None:
        """Show the QET1 precision column only for QET1 output (PNG mode has no relic)."""
        fmt = report.format_name if report is not None else self.state.active_format()
        show = fmt == "qet1"
        self.table.setColumnHidden(3, not show)
        header_item = self.table.horizontalHeaderItem(3)
        if header_item is not None:
            header_item.setText("QET1 grid error (m)" if show else "Tile format precision (m)")

    def _current_job(self):
        return verify_inputs_from_state(self.state)

    def refresh(self) -> None:
        self._sync_buttons(busy=self.controller.is_running)
        report = self.state.verify_report
        if report is None and self.state.last_run is not None:
            report = getattr(self.state.last_run, "verify", None)
        self._sync_precision_column(report)
        job = self._current_job()
        plan = job.plan if job is not None else None
        bounds_text = bounds_display_text(report, plan)
        self.bounds_edit.setText(bounds_text)
        self.bounds_edit.setCursorPosition(0)
        self.bounds_edit.setToolTip(bounds_text)
        self.copy_button.setEnabled(bool(bounds_text))
        if report is None:
            self._report = None
            self._rows = []
            self._displayed_rows = []
            last_run = self.state.last_run
            if last_run is not None and getattr(last_run, "verify_mode", "full") == "skip":
                message = (
                    "Verification was skipped for the last run (verify_mode=skip). The tiles "
                    "and bounds.txt were written — click Run verification again to check them "
                    "now (full check, including source error sampling)."
                )
            else:
                message = (
                    "No verification report yet. Run the pipeline on step 4, then verify its "
                    "output — or click Run verification if the tiles already exist."
                )
            self.report_stats.clear()
            self.summary_label.setText(message)
            self.table.setRowCount(0)
            self.count_label.setText("No tile records yet.")
            self.row_detail_label.setText("")
            self.copied_label.setVisible(False)
            self.map_view.set_model(None)
            self._set_map_caption("")
            self.status_label.set_banner(
                "Ready to verify." if job else "No prepared dataset to verify yet.",
                "neutral" if job else "warning",
            )
            self._sync_buttons(busy=self.controller.is_running)
            relayout(self)
            return
        self._show_report(report)

    def _show_map(self, report: VerifyReport) -> None:
        job = self._current_job()
        plan = job.plan if job is not None else None
        if plan is None:
            self.map_view.set_model(None)
            self._set_map_caption("")
            return
        model = build_verify_map_model(report, plan)
        self.map_view.set_model(model, self.map_view.selected())
        self._set_map_caption(verify_map_caption(report))

    def _show_report(self, report: VerifyReport) -> None:
        self._report = report
        self._sync_precision_column(report)
        self.report_stats.set_stats(report_stats(report))
        self.summary_label.setText(format_report_summary(report, None))
        self.copied_label.setVisible(False)
        if not self.controller.is_running:
            if report.ok:
                self.status_label.set_banner("✓ Verified OK", "ok")
            else:
                self.status_label.set_banner(
                    "Verification failed — review the issues below.", "error"
                )
        self._show_map(report)
        self._rows = build_browser_rows(report)
        issues = [row for row in self._rows if row.status not in ("ok", "skipped_empty")]
        preferred = "issues" if issues else "all"
        index = self.filter_combo.findData(preferred)
        if index >= 0 and self.filter_combo.currentIndex() != index:
            self.filter_combo.blockSignals(True)
            self.filter_combo.setCurrentIndex(index)
            self.filter_combo.blockSignals(False)
        self._apply_filter()
        bounds_text = bounds_display_text(
            report, self._current_job().plan if self._current_job() else None
        )
        self.bounds_edit.setText(bounds_text)
        self.bounds_edit.setCursorPosition(0)
        self.bounds_edit.setToolTip(bounds_text)
        self.copy_button.setEnabled(bool(bounds_text))
        self._sync_buttons(busy=self.controller.is_running)
        relayout(self)

    def _on_header_clicked(self, section: int) -> None:
        if not 0 <= section < len(TABLE_SORT_KEYS):
            return
        column = TABLE_SORT_KEYS[section]
        if column == self._sort_column:
            self._sort_descending = not self._sort_descending
        else:
            self._sort_column = column
            self._sort_descending = False
        order = (
            Qt.SortOrder.DescendingOrder if self._sort_descending else Qt.SortOrder.AscendingOrder
        )
        self.table.horizontalHeader().setSortIndicator(section, order)
        self._apply_filter()

    def _apply_filter(self, *_args: object) -> None:
        key = str(self.filter_combo.currentData() or "all")
        rows = filter_browser_rows(self._rows, key)
        rows = sort_browser_rows(rows, self._sort_column, descending=self._sort_descending)
        self._displayed_rows = rows
        self.count_label.setText(f"Showing {len(rows)} of {len(self._rows)} tile records")
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        try:
            self.table.setRowCount(len(rows))
            for row_index, row in enumerate(rows):
                values = [
                    row.rel,
                    _status_text(row.status),
                    f"{row.source_max_error:.4f}" if row.source_max_error is not None else "—",
                    f"{row.qet1_grid_error:.6f}" if row.qet1_grid_error is not None else "—",
                    (
                        f"{row.nodata_fraction * 100:.1f}%"
                        if row.nodata_fraction is not None
                        else "—"
                    ),
                    (
                        f"{row.min_elevation:.2f}..{row.max_elevation:.2f}"
                        if row.min_elevation is not None and row.max_elevation is not None
                        else "—"
                    ),
                    row.reason or _status_text(row.status),
                ]
                for col, text in enumerate(values):
                    item = QTableWidgetItem(text)
                    item.setToolTip(text)
                    self.table.setItem(row_index, col, item)
        finally:
            self.table.blockSignals(False)
            self.table.setUpdatesEnabled(True)
        self.row_detail_label.setText("Select a tile row to inspect its full path and reason.")
        self.map_view.set_selected(None)

    def _on_row_selected(self) -> None:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            self.map_view.set_selected(None)
            return
        row_index = selected[0].row()
        rows = self._displayed_rows
        if 0 <= row_index < len(rows):
            row = rows[row_index]
            detail = f"{row.rel} — {_status_text(row.status)}"
            if row.reason:
                detail += f"\n{row.reason}"
            self.row_detail_label.setText(detail)
            if row.x is not None and row.y is not None:
                self.map_view.set_selected((row.x, row.y))
                self.map_view.ensure_tile_visible(row.x, row.y)

    def _on_tile_clicked(self, x: int, y: int) -> None:
        """Select (and scroll to) the row matching a tile clicked on the map."""
        match = next(
            (row for row in self._displayed_rows if row.x == x and row.y == y),
            None,
        )
        if match is None:
            match = next((row for row in self._rows if row.x == x and row.y == y), None)
            if match is None:
                return
            index = self.filter_combo.findData("all")
            if index >= 0 and self.filter_combo.currentIndex() != index:
                self.filter_combo.blockSignals(True)
                self.filter_combo.setCurrentIndex(index)
                self.filter_combo.blockSignals(False)
                self._apply_filter()
        row_index = next(
            (index for index, row in enumerate(self._displayed_rows) if row is match),
            None,
        )
        if row_index is None:
            return
        self.table.selectRow(row_index)
        item = self.table.item(row_index, 0)
        if item is not None:
            self.table.scrollToItem(item)
        self.table.setFocus()

    def _copy_bounds(self) -> None:
        text = self.bounds_edit.text().strip()
        if not text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.copied_label.setText("✓ Copied!")
            self.copied_label.setVisible(True)
            self._copied_timer.start()

    def _output_folder(self) -> Path | None:
        if self._report is not None:
            return Path(self._report.dataset_dir)
        job = self._current_job()
        return Path(job.dataset_dir) if job is not None else None

    def _open_output_folder(self) -> None:
        folder = self._output_folder()
        if folder is None or not folder.is_dir():
            QMessageBox.warning(
                self,
                "Open output folder",
                "The output folder does not exist yet. Run the pipeline first.",
            )
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.warning(
                self, "Open output folder", f"Could not open the output folder:\n{folder}"
            )

    # ------------------------------------------------------------------ verify job
    def _sync_buttons(self, *, busy: bool) -> None:
        job = self._current_job()
        self.run_button.setEnabled(not busy and job is not None)
        folder = self._output_folder()
        self.open_folder_button.setEnabled(folder is not None and folder.is_dir())
        self.verify_progress.setVisible(busy)
        self.filter_combo.setEnabled(not busy)

    def _run_verify(self) -> None:
        if self.controller.is_running:
            return
        job = self._current_job()
        if job is None:
            QMessageBox.warning(
                self, "Cannot verify", "Prepare a DEM and run the pipeline before verifying."
            )
            return
        self.verify_progress.setValue(0)
        self.status_label.set_banner("Starting verification…", "info")
        self._sync_buttons(busy=True)
        self.busy_changed.emit(True)
        self.controller.start(
            lambda progress, cancel: verify_task(job, progress=progress, cancel_token=cancel),
            "verify",
        )

    def _on_progress(self, event: object) -> None:
        if event.total > 0:
            self.verify_progress.setValue(progress_percent(event))
        self.status_label.set_banner(format_progress(event), "info")

    def _on_outcome(self, outcome: WorkerOutcome) -> None:
        self._sync_buttons(busy=False)
        self.busy_changed.emit(False)
        if outcome.cancelled:
            self.status_label.set_banner("Verification cancelled.", "warning")
            return
        if not outcome.ok:
            self.status_label.set_banner(f"Verification failed: {outcome.error}", "error")
            QMessageBox.warning(self, "Verification failed", outcome.error or "Unknown error")
            self.changed.emit()
            return
        report = outcome.payload["report"]
        self.state.verify_report = report
        self._show_report(report)
        if report.ok:
            self.status_label.set_banner("✓ Verified OK", "ok")
        else:
            self.status_label.set_banner("Verification failed — review the issues below.", "error")
        self.changed.emit()

    # ------------------------------------------------------------------ wizard hooks
    def validate(self) -> str | None:
        return None

    def shutdown(self) -> None:
        if self.controller.is_running:
            self.controller.cancel()
            self.controller.wait(10000)
