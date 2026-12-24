"""Before/after hillshade views, shared profile chart and Accept controls for LiDAR tuning."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heightpipe.gui.controllers.lidar_controller import format_tuning_summary
from heightpipe.gui.widgets.profile_chart import ProfileChart
from heightpipe.gui.widgets.tile_view import TileView
from heightpipe.gui.widgets.wrapping import relayout
from heightpipe.pipeline.tuning_stage import TuningJobResult, grid_preview_arrays
from heightpipe.preview.profile import (
    Profile,
    default_profile_line,
    sample_at_distance,
    sample_profile,
)

HOVER_HINT = "Hover the profile chart to read the elevation and mark the point on both views."


class TuningResultPanel(QGroupBox):
    """Displays before/after hillshades, a shared profile chart and the Accept action."""

    acceptRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Sample result — before / after", parent)
        self._result: TuningJobResult | None = None
        self._before: tuple | None = None
        self._after: tuple | None = None
        self._before_profile: Profile | None = None
        self._after_profile: Profile | None = None
        layout = QVBoxLayout(self)

        views_row = QHBoxLayout()
        before_col = QVBoxLayout()
        before_title = QLabel("Before — all points (no ground filter)")
        before_title.setObjectName("hintLabel")
        self.before_view = TileView()
        self.before_view.setMinimumHeight(250)
        self.before_view.profileDrawn.connect(self._on_profile_drawn)
        before_col.addWidget(before_title)
        before_col.addWidget(self.before_view)
        after_col = QVBoxLayout()
        after_title = QLabel("After — selected ground filter")
        after_title.setObjectName("hintLabel")
        self.after_view = TileView()
        self.after_view.setMinimumHeight(250)
        self.after_view.profileDrawn.connect(self._on_profile_drawn)
        after_col.addWidget(after_title)
        after_col.addWidget(self.after_view)
        views_row.addLayout(before_col, 1)
        views_row.addLayout(after_col, 1)
        layout.addLayout(views_row)

        profile_hint = QLabel(
            "Both hillshades share the same profile: drag left-to-right on either view "
            "(wheel zooms, right/middle-drag pans, R resets)."
        )
        profile_hint.setObjectName("hintLabel")
        profile_hint.setWordWrap(True)
        layout.addWidget(profile_hint)
        self.profile_chart = ProfileChart()
        self.profile_chart.hovered.connect(self._on_profile_hover)
        layout.addWidget(self.profile_chart)
        self.profile_hover_label = QLabel(HOVER_HINT)
        self.profile_hover_label.setObjectName("hintLabel")
        self.profile_hover_label.setWordWrap(True)
        layout.addWidget(self.profile_hover_label)
        self.profile_label = QLabel("Run a sample to compare before/after profiles.")
        self.profile_label.setObjectName("hintLabel")
        self.profile_label.setWordWrap(True)
        layout.addWidget(self.profile_label)

        self.result_label = QLabel("—")
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.result_label)
        accept_row = QHBoxLayout()
        self.accept_button = QPushButton("Accept filter settings")
        self.accept_button.setObjectName("primaryButton")
        self.accept_button.setEnabled(False)
        self.accept_button.clicked.connect(self.acceptRequested.emit)
        self.accepted_label = QLabel("")
        self.accepted_label.setObjectName("hintLabel")
        self.accepted_label.setWordWrap(True)
        accept_row.addWidget(self.accept_button)
        accept_row.addWidget(self.accepted_label, 1)
        layout.addLayout(accept_row)

    @property
    def result(self) -> TuningJobResult | None:
        return self._result

    def clear_result(self) -> None:
        self._result = None
        self._before = None
        self._after = None
        self._before_profile = None
        self._after_profile = None
        self.before_view.clear("Run the sample to see the unfiltered hillshade.")
        self.after_view.clear("Run the sample to see the filtered hillshade.")
        self.profile_chart.clear()
        self.profile_hover_label.setText(HOVER_HINT)
        self.profile_label.setText("Run a sample to compare before/after profiles.")
        self.result_label.setText("—")
        self.accept_button.setEnabled(False)
        self.accepted_label.setText("")

    def set_running(self, running: bool) -> None:
        if running:
            self.accept_button.setEnabled(False)
            self.accepted_label.setText("Sample is running…")
        elif self._result is not None:
            self.accept_button.setEnabled(self._result.ok)

    def set_result(self, result: TuningJobResult) -> None:
        """Render both grids and the default horizontal before/after profile."""
        self._result = result
        before_grid = result.before.grid
        after_grid = result.after.grid if result.after.ok else None
        self._before = None
        self._after = None
        if before_grid is not None:
            elev, nodata = grid_preview_arrays(before_grid)
            self._before = (elev, nodata, before_grid.spec.grid_step)
            self.before_view.set_array(
                elev,
                nodata,
                cell_size=before_grid.spec.grid_step,
                hillshade_only=True,
                vmin=before_grid.value_range()[0] if before_grid.value_range() else None,
                vmax=before_grid.value_range()[1] if before_grid.value_range() else None,
            )
        if after_grid is not None:
            elev, nodata = grid_preview_arrays(after_grid)
            self._after = (elev, nodata, after_grid.spec.grid_step)
            self.after_view.set_array(
                elev,
                nodata,
                cell_size=after_grid.spec.grid_step,
                hillshade_only=True,
                vmin=after_grid.value_range()[0] if after_grid.value_range() else None,
                vmax=after_grid.value_range()[1] if after_grid.value_range() else None,
            )
        else:
            self.after_view.show_message(
                "Ground filter failed", result.error or "no grid was produced"
            )
        self.result_label.setText(format_tuning_summary(result))
        self.accept_button.setEnabled(result.ok)
        if result.ok:
            self.accepted_label.setText(
                "Review the hillshade/profile, then Accept to save settings."
            )
        else:
            self.accepted_label.setText("Accept is disabled until a filter run succeeds.")
        if before_grid is not None:
            start, end = default_profile_line(before_grid.spec.width, before_grid.spec.height)
            self._update_profiles(start, end)
        else:
            self.profile_chart.clear()
        relayout(self)

    def set_accepted(self, message: str) -> None:
        self.accepted_label.setText(message)

    def _on_profile_drawn(self, payload: object) -> None:
        if self._before is None:
            return
        try:
            start, end = payload
            self._update_profiles(
                (float(start[0]), float(start[1])), (float(end[0]), float(end[1]))
            )
        except (TypeError, ValueError, IndexError):
            return

    def _update_profiles(self, start: tuple[float, float], end: tuple[float, float]) -> None:
        if self._before is None:
            return
        b_elev, b_nodata, b_step = self._before
        before_profile = sample_profile(b_elev, b_nodata, start, end, cell_size=b_step)
        series = [("Before (all points)", before_profile, "#64748b")]
        self._before_profile = before_profile
        self._after_profile = None
        self.before_view.set_profile_line(start, end)
        if self._after is not None:
            a_elev, a_nodata, a_step = self._after
            after_profile = sample_profile(a_elev, a_nodata, start, end, cell_size=a_step)
            series.append(("After (filtered)", after_profile, "#1f5f99"))
            self._after_profile = after_profile
            self.after_view.set_profile_line(start, end)
            after_high = after_profile.max_elevation
        else:
            after_high = None
        self.profile_chart.set_series(series)
        self.profile_hover_label.setText(HOVER_HINT)
        before_high = before_profile.max_elevation
        parts = [f"Profile length {before_profile.length_m:.1f} m"]
        if before_high is not None:
            parts.append(f"before max {before_high:.2f} m")
        if after_high is not None:
            parts.append(f"after max {after_high:.2f} m")
        if before_high is not None and after_high is not None:
            parts.append(f"outlier reduction {before_high - after_high:+.2f} m")
        parts.append(f"NoData {before_profile.nodata_fraction * 100:.1f}%")
        self.profile_label.setText("  ·  ".join(parts))

    def _on_profile_hover(self, distance_m: object) -> None:
        if distance_m is None or self._before_profile is None:
            self.before_view.set_hover_point(None)
            self.after_view.set_hover_point(None)
            self.profile_hover_label.setText(HOVER_HINT)
            return
        before = sample_at_distance(self._before_profile, float(distance_m))
        after = (
            sample_at_distance(self._after_profile, float(distance_m))
            if self._after_profile is not None
            else None
        )
        if before is None:
            self.before_view.set_hover_point(None)
            self.after_view.set_hover_point(None)
            return
        point = (before.col, before.row)
        self.before_view.set_hover_point(point)
        self.after_view.set_hover_point(point if after is not None else None)
        before_text = f"{before.elevation_m:.2f} m" if before.elevation_m is not None else "NoData"
        parts = [f"Distance {before.distance_m:.2f} m", f"before {before_text}"]
        if after is not None:
            after_text = f"{after.elevation_m:.2f} m" if after.elevation_m is not None else "NoData"
            parts.append(f"after {after_text}")
        parts.append(f"pixel ({before.col:.1f}, {before.row:.1f})")
        self.profile_hover_label.setText("  ·  ".join(parts))
