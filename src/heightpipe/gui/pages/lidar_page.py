"""Wizard page (LiDAR only): tuning form, sample run controls and before/after results."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heightpipe.config import settings as settings_io
from heightpipe.core.errors import HeightPipeError
from heightpipe.gui.controllers.lidar_controller import (
    aggregated_histogram_rows,
    make_tuning_request,
    tuning_task,
)
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.sample_area_selector import SampleAreaSelector
from heightpipe.gui.widgets.tuning_filter_form import TuningFilterForm
from heightpipe.gui.widgets.tuning_result_panel import TuningResultPanel
from heightpipe.gui.widgets.wrapping import relayout, scroll_into_view
from heightpipe.gui.workers import TaskController, WorkerOutcome, format_progress, progress_percent


class LidarPage(WizardPage):
    """Tune a ground filter on a sample area with before/after hillshade and profile."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self.controller = TaskController(self)
        self.controller.progress.connect(self._on_progress)
        self.controller.finished.connect(self._on_outcome)
        self._result_selection_text = "2"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)
        title = QLabel("3 · LiDAR tuning")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Optional LiDAR stage: inspect the classification histogram, choose ground classes "
            "or cloth-filter parameters, and test them on a sample area. Before (all points) and "
            "after (filtered) hillshades plus a shared profile show whether outliers are removed. "
            "Accept saves the parameters for the run."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)
        self.status_label = QLabel("No LiDAR files in the current source.")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.content = QWidget()
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(8)
        self.filter_form = TuningFilterForm()
        content_layout.addWidget(self.filter_form)
        self.sample_selector = SampleAreaSelector()
        content_layout.addWidget(self.sample_selector)
        action_row = QHBoxLayout()
        self.run_button = QPushButton("Run on sample")
        self.run_button.setObjectName("primaryButton")
        self.run_button.clicked.connect(self._start_run)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self._cancel)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setMaximumWidth(220)
        self.progress_bar.setVisible(False)
        action_row.addWidget(self.run_button)
        action_row.addWidget(self.cancel_button)
        action_row.addWidget(self.progress_bar)
        action_row.addStretch(1)
        content_layout.addLayout(action_row)
        self.result_panel = TuningResultPanel()
        self.result_panel.acceptRequested.connect(self._accept)
        content_layout.addWidget(self.result_panel)
        layout.addWidget(self.content)
        layout.addStretch(1)
        self._set_busy(False)

    # ------------------------------------------------------------------ state
    def refresh(self) -> None:
        inspection = self.state.inspection
        if not self.state.has_lidar() or inspection is None or inspection.lidar is None:
            self.content.setEnabled(False)
            self.status_label.setText(
                "This source has no LiDAR files — the LiDAR tuning step is skipped for raster-only "
                "inputs."
            )
            return
        self.content.setEnabled(True)
        sources = [
            (
                info.path,
                f"{info.path.name}  ({info.point_count:,} points)",
                (info.min_x, info.min_y, info.max_x, info.max_y),
            )
            for info in inspection.lidar.files
        ]
        self.sample_selector.set_sources(sources)
        self.filter_form.load_values(
            aggregated_histogram_rows(inspection),
            selection_text=self.state.lidar_selection_text,
            engine=self.state.lidar_engine,
            scene=self.state.lidar_csf_scene,
            cloth_resolution=self.state.lidar_csf_cloth_resolution,
            class_threshold=self.state.lidar_csf_class_threshold,
        )
        self._set_busy(self.controller.is_running)
        if not self.controller.is_running:
            config = self.state.settings.lidar_config
            if config:
                self.status_label.setText(
                    "Loaded saved LiDAR settings "
                    f"(engine {config.get('engine', self.state.lidar_engine)}, "
                    f"classes {config.get('selection_text', self.state.lidar_selection_text)}). "
                    "Run on sample again to compare, or Continue to use them."
                )
            else:
                self.status_label.setText(
                    "Pick classes or CSF parameters, then Run on sample to compare before/after."
                )
        relayout(self)

    def _build_request(self):
        source = self.sample_selector.source_path()
        if source is None:
            raise HeightPipeError("No LiDAR file selected for tuning.")
        form = self.filter_form
        return make_tuning_request(
            source_path=source,
            selection_text=form.selection_text(),
            engine=form.engine(),
            scene=form.scene(),
            cloth_resolution=form.cloth_resolution(),
            class_threshold=form.class_threshold(),
            grid_step=float(self.state.lidar_grid_step),
            cell_stat=self.state.lidar_cell_stat,
            empty_fill=self.state.lidar_fill,
            size_m=self.sample_selector.size_m(),
            center=self.sample_selector.center(),
            epsg=self.state.epsg,
        )

    # ------------------------------------------------------------------ task lifecycle
    def _start_run(self) -> None:
        if self.controller.is_running:
            return
        try:
            request = self._build_request()
        except (HeightPipeError, ValueError) as exc:
            QMessageBox.warning(self, "Cannot run LiDAR sample", str(exc))
            return
        self._result_selection_text = self.filter_form.selection_text()
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.status_label.setText("Running ground filter on the sample area…")
        self.result_panel.set_running(True)
        self._set_busy(True)
        self.busy_changed.emit(True)
        self.controller.start(
            lambda progress, cancel: tuning_task(request, progress=progress, cancel_token=cancel),
            "tuning",
        )

    def _cancel(self) -> None:
        if self.controller.is_running:
            self.controller.cancel()
            self.status_label.setText("Cancelling sample run…")
            self.cancel_button.setEnabled(False)

    def _on_progress(self, event: object) -> None:
        self.progress_bar.setValue(progress_percent(event))
        self.status_label.setText(format_progress(event))

    def _on_outcome(self, outcome: WorkerOutcome) -> None:
        self._set_busy(False)
        self.busy_changed.emit(False)
        result = outcome.payload.get("result")
        if outcome.cancelled:
            self.status_label.setText("Sample run cancelled — nothing was accepted.")
            self.result_panel.set_running(False)
            return
        if result is None:
            self.status_label.setText(f"LiDAR sample failed: {outcome.error}")
            self.result_panel.set_running(False)
            QMessageBox.warning(self, "LiDAR sample failed", outcome.error or "Unknown error")
            self.changed.emit()
            return
        self.result_panel.set_result(result)
        relayout(self)
        if result.ok:
            self.status_label.setText(
                "Sample complete — compare before/after hillshade and profile, then Accept."
            )
            QTimer.singleShot(0, lambda: scroll_into_view(self.result_panel))
        else:
            self.status_label.setText(
                f"Sample finished, but the ground filter failed: {result.error}"
            )
            QMessageBox.warning(
                self,
                "Ground filter unavailable",
                f"The before hillshade is shown, but the filter did not produce an after DEM:\n"
                f"{result.error}\n\nPick another engine/classes or install the external tool.",
            )
            QTimer.singleShot(0, lambda: scroll_into_view(self.result_panel))
        self.changed.emit()

    # ------------------------------------------------------------------ accept / config
    def _accept(self) -> None:
        result = self.result_panel.result
        if result is None or not result.ok:
            return
        request = result.request
        config = {
            "engine": request.engine,
            "selection_text": self._result_selection_text,
            "scene": request.csf.scene,
            "cloth_resolution": float(request.csf.cloth_resolution),
            "class_threshold": float(request.csf.class_threshold),
            "grid_step": float(request.raster.grid_step),
            "cell_stat": request.raster.cell_stat,
            "empty_fill": request.raster.empty_fill,
        }
        old_settings = self.state.settings
        old_config = dict(self.state.lidar_config_dict())
        try:
            new_settings = self.state.accept_lidar_config(config)
            settings_io.save(None, new_settings)
        except (HeightPipeError, OSError, ValueError) as exc:
            self.state.settings = old_settings
            self.state.apply_lidar_config(old_config)
            QMessageBox.warning(
                self,
                "LiDAR settings not saved",
                f"Could not save LiDAR settings:\n{exc}\n\nFix the settings folder and try again.",
            )
            return
        self.result_panel.set_accepted(
            f"Accepted and saved: {config['engine']}, classes {config['selection_text']} / "
            f"{config['scene']} cloth {config['cloth_resolution']:g} m, "
            f"threshold {config['class_threshold']:g} m. The run and inspect fields now use these."
        )
        self.status_label.setText("LiDAR filter settings accepted and saved.")
        relayout(self)
        self.changed.emit()

    # ------------------------------------------------------------------ busy / wizard hooks
    def _set_busy(self, busy: bool) -> None:
        has_lidar = self.state.has_lidar()
        self.run_button.setEnabled(has_lidar and not busy)
        self.cancel_button.setEnabled(has_lidar and busy)
        self.sample_selector.setEnabled(has_lidar and not busy)
        self.filter_form.setEnabled(has_lidar and not busy)
        self.filter_form.set_running(busy)
        if not busy:
            self.progress_bar.setVisible(False)
            self.result_panel.set_running(False)

    def validate(self) -> str | None:
        if not self.state.has_lidar():
            return None
        try:
            self._build_request()
        except (HeightPipeError, ValueError) as exc:
            return str(exc)
        return None

    def on_leave(self) -> bool:
        return True

    def shutdown(self) -> None:
        if self.controller.is_running:
            self.controller.cancel()
            self.controller.wait(10000)
