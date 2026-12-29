"""Wizard page 4: run the pipeline with progress, ETA, failures, log, cancel and resume."""

from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heightpipe.core.errors import HeightPipeError
from heightpipe.gui.formatting import dataset_has_tiles, run_result_stats, summarize_run_result
from heightpipe.gui.map_model_loader import MapModelLoader
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.map_view import MapView
from heightpipe.gui.widgets.stat_chips import StatChips
from heightpipe.gui.widgets.status_pill import StatusBanner
from heightpipe.gui.widgets.wrapping import scroll_into_view
from heightpipe.gui.workers import (
    TaskController,
    WorkerOutcome,
    eta_text,
    format_progress,
    overall_percent,
    run_task,
    stage_label,
)
from heightpipe.pipeline.planning import check_plan_preflight, estimate_plan
from heightpipe.pipeline.preview_stage import DatasetPreviewModel
from heightpipe.pipeline.source_footprint import compute_source_footprints
from heightpipe.util.humanize import format_bytes, format_duration


class RunPage(WizardPage):
    """Starts the background run, shows progress/ETA/failures/log and supports cancel/resume."""

    debug_toggled = Signal(bool)

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.controller = TaskController(self)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_outcome)
        self.map_loader = MapModelLoader(self)
        self.map_loader.model_ready.connect(self._on_map_model)
        self.map_loader.failed.connect(self._on_map_failed)
        self._started_at: float | None = None
        self._tile_started_at: float | None = None
        self._last_tile_done = 0
        self._last_tile_total = 0
        self._percent = 0
        self._last_stage: str | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self._update_clock)
        self.map_view = MapView()
        self.map_view.set_empty_text("No tile map yet — complete the run to see the tile map.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        title = QLabel("4 · Run")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Runs prepare → tile → bounds.txt → verify in the background. The window stays "
            "responsive; Cancel stops cooperatively and keeps valid tiles for Resume."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)

        self.plan_label = QLabel("—")
        self.plan_label.setObjectName("hintLabel")
        self.plan_label.setWordWrap(True)
        layout.addWidget(self.plan_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%p%")
        layout.addWidget(self.progress_bar)

        self.status_label = StatusBanner("Ready to run.")
        layout.addWidget(self.status_label)

        clock_row = QHBoxLayout()
        self.elapsed_label = QLabel("Elapsed: 0.0s")
        self.eta_label = QLabel("ETA: --")
        self.stats_label = QLabel("")
        clock_row.addWidget(self.elapsed_label)
        clock_row.addSpacing(18)
        clock_row.addWidget(self.eta_label)
        clock_row.addSpacing(18)
        clock_row.addWidget(self.stats_label)
        clock_row.addStretch(1)
        layout.addLayout(clock_row)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("Start run")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setToolTip(
            "Start run: renders every planned tile fresh (overwrites existing tiles)."
        )
        self.start_button.clicked.connect(lambda: self._start(resume=False))
        self.resume_button = QPushButton("Resume interrupted run")
        self.resume_button.setToolTip(
            "Resume interrupted run: keeps existing valid tiles and only renders missing or "
            "invalid ones (same as CLI --resume)."
        )
        self.resume_button.clicked.connect(lambda: self._start(resume=True))
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self._cancel)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.resume_button)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.resume_hint = QLabel(
            "Start run renders every tile fresh. Resume interrupted run keeps existing valid "
            "tiles and only renders missing or invalid ones — it becomes available once this "
            "output folder contains tiles."
        )
        self.resume_hint.setObjectName("hintLabel")
        self.resume_hint.setWordWrap(True)
        layout.addWidget(self.resume_hint)

        verify_group = QGroupBox("Post-run verification")
        verify_layout = QVBoxLayout(verify_group)
        verify_row = QHBoxLayout()
        verify_row.addWidget(QLabel("After tiling:"))
        self.verify_mode_combo = QComboBox()
        self.verify_mode_combo.addItem(
            "Full — bounds/layout/decode + source error sampling (default)", "full"
        )
        self.verify_mode_combo.addItem(
            "Fast — bounds/layout/decode/NoData, no source sampling", "fast"
        )
        self.verify_mode_combo.addItem("Skip — no automatic verification", "skip")
        self.verify_mode_combo.currentIndexChanged.connect(self._on_verify_mode_changed)
        verify_row.addWidget(self.verify_mode_combo, 1)
        verify_layout.addLayout(verify_row)
        self.verify_mode_hint = QLabel()
        self.verify_mode_hint.setObjectName("hintLabel")
        self.verify_mode_hint.setWordWrap(True)
        verify_layout.addWidget(self.verify_mode_hint)
        layout.addWidget(verify_group)
        self._updating_verify_mode = False

        self.result_group = QGroupBox("Result")
        result_layout = QVBoxLayout(self.result_group)
        result_layout.setSpacing(6)
        self.result_stats = StatChips()
        result_layout.addWidget(self.result_stats)
        self.result_label = QLabel("—")
        self.result_label.setObjectName("detailLabel")
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        result_layout.addWidget(self.result_label)
        result_actions = QHBoxLayout()
        self.open_folder_button = QPushButton("Open output folder")
        self.open_folder_button.setToolTip(
            "Open the dataset output folder (bounds.txt + tile zoom folders) in the system "
            "file manager."
        )
        self.open_folder_button.clicked.connect(self._open_output_folder)
        result_actions.addWidget(self.open_folder_button)
        result_actions.addStretch(1)
        result_layout.addLayout(result_actions)
        self.result_group.setVisible(False)
        layout.addWidget(self.result_group)

        failures_group = QGroupBox("Failures")
        failures_layout = QVBoxLayout(failures_group)
        self.failures_view = QPlainTextEdit()
        self.failures_view.setReadOnly(True)
        self.failures_view.setFixedHeight(54)
        self.failures_view.setPlaceholderText("Failed tiles (overflow / read errors) appear here.")
        failures_layout.addWidget(self.failures_view)
        layout.addWidget(failures_group)

        log_group = QGroupBox("Log")
        log_layout = QVBoxLayout(log_group)
        log_controls = QHBoxLayout()
        self.debug_check = QCheckBox("Debug log (verbose, e.g. one line per verified tile)")
        self.debug_check.setToolTip(
            "Show DEBUG-level messages in the log pane while tasks run. Useful for seeing "
            "exactly what verification is doing."
        )
        self.debug_check.toggled.connect(self.debug_toggled.emit)
        log_controls.addStretch(1)
        log_controls.addWidget(self.debug_check)
        log_layout.addLayout(log_controls)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFixedHeight(155)
        self.log_view.setObjectName("logView")
        log_layout.addWidget(self.log_view)
        layout.addWidget(log_group)
        self._sync_buttons(running=False)

    # ------------------------------------------------------------------ state
    def refresh(self) -> None:
        prepared = self.state.prepared
        if prepared is None or self.state.source_dir is None:
            self.plan_label.setText("No prepared DEM — complete the previous steps first.")
            self._sync_buttons(running=self.controller.is_running)
            self._sync_map()
            return
        fmt = self.state.active_format()
        zoom = self.state.zoom if self.state.zoom is not None else prepared.zoom
        try:
            estimate = estimate_plan(prepared.bounds, zoom, fmt)
            tiles = (
                f"{estimate.tile_count} planned tiles • ~{format_bytes(estimate.estimated_bytes)}"
            )
        except (HeightPipeError, ValueError):
            tiles = "tile plan unavailable"
        self.plan_label.setText(
            f"Source: {self.state.source_dir}\n"
            f"Output: {self.state.output_root / self.state.name}\n"
            f"Format: {fmt.upper()}  ·  Zoom: {zoom}  ·  {tiles}  ·  "
            f"Workers: {self.state.settings.workers or 'auto'}"
        )
        self._sync_verify_mode()
        self._sync_buttons(running=self.controller.is_running)
        self._sync_result_folder_button()
        self._sync_map()

    def _result_folder(self) -> Path | None:
        last = self.state.last_run
        if last is not None and getattr(last, "dataset_dir", None) is not None:
            return Path(last.dataset_dir)
        return None

    def _sync_result_folder_button(self) -> None:
        folder = self._result_folder()
        self.open_folder_button.setEnabled(folder is not None and folder.is_dir())

    def _open_output_folder(self) -> None:
        folder = self._result_folder()
        if folder is None or not folder.is_dir():
            QMessageBox.warning(
                self,
                "Open output folder",
                "The output folder does not exist yet. Complete a run first.",
            )
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.warning(
                self, "Open output folder", f"Could not open the output folder:\n{folder}"
            )

    def _sync_map(self) -> None:
        """Show the completed run's tile map in the side pane (built off the GUI thread, KI-25)."""
        last = self.state.last_run
        if last is None or getattr(last, "dry_run", False):
            self.map_loader.cancel_clear()
            self.map_view.set_model(None)
            self._set_map_caption("Tile map appears here after the run finishes.")
            return
        try:
            fmt = (
                last.tiling.format_name
                if getattr(last, "tiling", None) is not None
                else self.state.active_format()
            )
            self.map_view.set_model(None)
            self._set_map_caption("Building tile map…")
            self.map_loader.request(last.dataset_dir, last.plan, fmt)
        except (HeightPipeError, OSError, ValueError) as exc:
            self.map_view.set_model(None)
            self._set_map_caption(f"Tile map unavailable: {exc}")

    def _on_map_failed(self, message: str) -> None:
        self.map_view.set_model(None)
        self._set_map_caption(f"Tile map unavailable: {message}")

    def _on_map_model(self, model: DatasetPreviewModel | None) -> None:
        if model is None:
            return
        last = self.state.last_run
        if last is None:
            return
        footprints = compute_source_footprints(self.state.inspection, fallback=last.plan.bounds)
        self.map_view.set_model(model, footprints=footprints)
        self._set_map_caption(
            f"Run complete — tile map at zoom {model.zoom}: "
            f"{model.counts.get('ready', 0)} tiles on disk, "
            f"{model.counts.get('empty', 0)} empty skipped, "
            f"{model.counts.get('overflow', 0)} overflow, "
            f"{model.counts.get('failed', 0)} failed"
        )

    def _sync_verify_mode(self) -> None:
        """Reflect state.settings.verify_mode in the combo and its inline explanation."""
        mode = self.state.settings.verify_mode
        self._updating_verify_mode = True
        index = self.verify_mode_combo.findData(mode)
        if index >= 0:
            self.verify_mode_combo.setCurrentIndex(index)
        self._updating_verify_mode = False
        precision_note = " and QET1 precision" if self.state.active_format() == "qet1" else ""
        hints = {
            "full": "Full (default, same as before): checks bounds.txt, expected/missing/"
            "corrupt tiles, decodes every tile, then samples the source DEM to report each "
            "tile's elevation round-trip error. Slowest.",
            "fast": "Fast: checks bounds.txt, layout, decodes every tile and reports NoData %"
            f"{precision_note}, but skips the slow source-DEM sampling (no round-trip error).",
            "skip": "Skip: writes tiles + bounds.txt with no automatic verification. Run it "
            "later on the Verify report page (Run verification again) or with the verify "
            "command.",
        }
        self.verify_mode_hint.setText(hints.get(mode, hints["full"]))

    def _on_verify_mode_changed(self, *_args: object) -> None:
        if self._updating_verify_mode:
            return
        mode = str(self.verify_mode_combo.currentData() or "full")
        self.state.settings = replace(self.state.settings, verify_mode=mode)
        self._sync_verify_mode()

    def on_enter(self) -> None:
        super().on_enter()
        if not self.controller.is_running and self.state.last_run is None:
            self.status_label.set_banner("Ready to run.", "neutral")
            self.progress_bar.setValue(self._percent)
            self.elapsed_label.setText("Elapsed: 0.0s")
            self.eta_label.setText("ETA: --")

    def _existing_tiles(self) -> bool:
        prepared = self.state.prepared
        zoom = self.state.zoom
        if zoom is None and prepared is not None:
            zoom = prepared.zoom
        try:
            return dataset_has_tiles(self.state.dataset_dir(), zoom)
        except (ValueError, OSError):
            return False

    def _sync_buttons(self, *, running: bool) -> None:
        ready = self.state.prepared is not None and self.state.source_dir is not None
        self.start_button.setEnabled(ready and not running)
        self.resume_button.setEnabled(ready and not running and self._existing_tiles())
        self.cancel_button.setEnabled(running)

    # ------------------------------------------------------------------ run lifecycle
    def _start(self, *, resume: bool) -> None:
        if self.controller.is_running:
            return
        try:
            request = self.state.run_request(resume=resume)
        except (HeightPipeError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot start run", str(exc))
            return
        prepared = self.state.prepared
        use_prepared = (
            prepared if prepared is not None and self.state.zoom in (None, prepared.zoom) else None
        )
        if prepared is not None:
            plan_zoom = self.state.zoom if self.state.zoom is not None else prepared.zoom
            try:
                preflight = check_plan_preflight(
                    self.state.output_root,
                    prepared.bounds,
                    int(plan_zoom),
                    self.state.active_format(),
                )
            except (HeightPipeError, ValueError):
                preflight = None
            if preflight is not None and preflight.needs_force:
                answer = QMessageBox.question(
                    self,
                    "Large tile plan — continue?",
                    f"{preflight.summary_text()}\n\n"
                    + "\n".join(f"• {reason}" for reason in preflight.reasons())
                    + "\n\nThis may take a long time or fill the output volume. Continue anyway?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
                request = replace(request, force=True)
        if use_prepared is None:
            self._log_gui("Zoom changed since prepare — the DEM will be prepared again.")
        self.progress_bar.setValue(0)
        self._percent = 0
        self.failures_view.clear()
        self.result_stats.clear()
        self.result_group.setVisible(False)
        self.open_folder_button.setEnabled(False)
        self.state.last_run = None
        self.state.verify_report = None
        self.state.preview_tile = None
        self._started_at = time.monotonic()
        self._tile_started_at = None
        self._last_tile_done = 0
        self._last_tile_total = 0
        self._last_stage = None
        self._sync_map()
        self.status_label.set_banner("Starting…", "info")
        self._log_gui(
            f"Starting run: {request.name} ({request.settings.output_format.upper()}, "
            f"zoom {request.zoom}, resume={resume})"
        )
        self._sync_buttons(running=True)
        self.busy_changed.emit(True)
        self.timer.start()
        self.controller.start(
            lambda progress, cancel: run_task(
                request, prepared=use_prepared, progress=progress, cancel_token=cancel
            ),
            "run",
        )

    def _cancel(self) -> None:
        if self.controller.is_running:
            self.controller.cancel()
            self.status_label.set_banner("Cancelling… waiting for workers to stop.", "warning")
            self.cancel_button.setEnabled(False)

    def _on_progress(self, event: object) -> None:
        self._percent = max(self._percent, overall_percent(event))
        self.progress_bar.setValue(self._percent)
        self.status_label.set_banner(format_progress(event), "info")
        if event.stage != self._last_stage:
            self._last_stage = event.stage
            self._log_gui(f"{stage_label(event.stage)} — {format_progress(event)}")
        if event.stage == "tile":
            if self._tile_started_at is None:
                self._tile_started_at = time.monotonic()
            self._last_tile_done, self._last_tile_total = event.done, event.total
            self.stats_label.setText(f"Tiles: {event.done}/{event.total}")
        self._update_clock()

    def _update_clock(self) -> None:
        if self._started_at is None:
            return
        now = time.monotonic()
        self.elapsed_label.setText(f"Elapsed: {format_duration(now - self._started_at)}")
        if self._tile_started_at is not None and self._last_tile_total > 0:
            eta = eta_text(self._last_tile_done, self._last_tile_total, now - self._tile_started_at)
            self.eta_label.setText(f"ETA: {eta}")
        else:
            self.eta_label.setText("ETA: --")

    def _on_outcome(self, outcome: WorkerOutcome) -> None:
        self.timer.stop()
        self._update_clock()
        self.busy_changed.emit(False)
        self._sync_buttons(running=False)
        if outcome.cancelled:
            self.status_label.set_banner(
                "Run cancelled — valid tiles already written are kept. Use Resume to continue.",
                "warning",
            )
            self._log_gui("Run cancelled by user.")
            self._show_failures_from_summary(outcome.payload.get("summary"))
            self._sync_map()
            self.changed.emit()
            return
        result = outcome.payload.get("result")
        if result is not None:
            self.state.last_run = result
            self.state.verify_report = result.verify
        if not outcome.ok:
            self.status_label.set_banner("Run failed — review the error below.", "error")
            self._log_gui(f"Run failed: {outcome.error}")
            self.result_stats.clear()
            self.result_group.setVisible(True)
            self.result_label.setText(f"Run failed:\n{outcome.error}")
            self._sync_result_folder_button()
            self._show_failures_from_summary(outcome.payload.get("summary"))
            QTimer.singleShot(0, lambda: scroll_into_view(self.result_group))
            QMessageBox.warning(self, "Run failed", outcome.error or "Unknown error")
            self._sync_map()
            self.changed.emit()
            return
        summary = outcome.payload.get("summary", {})
        self.progress_bar.setValue(100)
        self._percent = 100
        verify_ok = result is not None and result.verify is not None and result.verify.ok
        verify_mode = getattr(result, "verify_mode", "full")
        if result is not None and result.verify is None and verify_mode == "skip":
            self.status_label.set_banner(
                "Run complete — verification skipped; verify later on the Verify report page.",
                "info",
            )
        elif verify_ok:
            suffix = " (fast mode)" if verify_mode == "fast" else ""
            self.status_label.set_banner(f"✓ Verified OK — run complete{suffix}.", "ok")
        else:
            self.status_label.set_banner(
                "Run complete — review the result and issues below.", "warning"
            )
        if result is not None:
            result_fmt = (
                result.tiling.format_name
                if getattr(result, "tiling", None) is not None
                else self.state.active_format()
            )
            text = summarize_run_result(result, result_fmt)
            self.result_stats.set_stats(run_result_stats(result))
        else:
            text = "Run complete."
            self.result_stats.clear()
        self.result_label.setText(text)
        self.result_group.setVisible(True)
        self._sync_result_folder_button()
        self._show_failures_from_summary(summary)
        QTimer.singleShot(0, lambda: scroll_into_view(self.result_group))
        self._log_gui("Run complete.")
        self._sync_map()
        self.changed.emit()

    def _show_failures_from_summary(self, summary: object) -> None:
        if not isinstance(summary, dict):
            return
        tiling = summary.get("tiling")
        failures = tiling.get("failures", []) if isinstance(tiling, dict) else []
        lines = [
            f"{item.get('x')}/{item.get('y')}: {item.get('reason', item.get('error_kind', ''))}"
            for item in failures
            if isinstance(item, dict)
        ]
        if lines:
            self.failures_view.setPlainText("\n".join(lines))

    def append_log(self, line: str) -> None:
        """Append a timestamped log line from the background logger sink."""
        self.log_view.appendPlainText(line)

    def _log_gui(self, message: str) -> None:
        self.log_view.appendPlainText(f"{time.strftime('%H:%M:%S')} INFO: {message}")

    def validate(self) -> str | None:
        if self.state.prepared is None:
            return "Prepare a DEM first."
        if self.state.last_run is None:
            return (
                "Click Start to tile the dataset first — Preview & map and Verify report "
                "open after a run."
            )
        if self.state.last_run.dry_run:
            return "The last run was a dry run; start a real run before previewing or verifying."
        return None

    def shutdown(self) -> None:
        self.timer.stop()
        self.map_loader.shutdown()
        if self.controller.is_running:
            self.controller.cancel()
            self.controller.wait(10000)
