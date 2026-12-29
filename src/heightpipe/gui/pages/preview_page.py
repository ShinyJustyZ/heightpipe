"""Wizard page: tile map + sample tile preview (PNG/QET1) with cross-section profile."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heightpipe.core.errors import HeightPipeError
from heightpipe.gui.controllers.preview_controller import (
    default_preview_tile,
    format_entry_details,
    format_preview_summary,
    format_tile_details,
)
from heightpipe.gui.map_model_loader import MapModelLoader
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.elevation_legend import ElevationLegend
from heightpipe.gui.widgets.map_view import MapView
from heightpipe.gui.widgets.profile_chart import ProfileChart
from heightpipe.gui.widgets.tile_view import TileView
from heightpipe.gui.widgets.wrapping import relayout
from heightpipe.pipeline.planning import build_tile_plan
from heightpipe.pipeline.preview_stage import (
    STATUS_READY,
    DatasetPreviewModel,
)
from heightpipe.pipeline.source_footprint import (
    compute_source_footprints,
    format_footprint_caption,
)
from heightpipe.preview.profile import Profile, sample_at_distance, sample_profile
from heightpipe.preview.tiles import TilePreview, load_tile

HOVER_HINT = "Hover the chart to read the elevation and highlight the point on the tile."


class PreviewPage(WizardPage):
    """Sample tiles and issue cells on the map; drag on a tile to sample a profile."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self._model: DatasetPreviewModel | None = None
        self._tile: TilePreview | None = None
        self._footprints: tuple = ()
        self._profile: Profile | None = None
        self.map_loader = MapModelLoader(self)
        self.map_loader.model_ready.connect(self._on_model_ready)
        self.map_loader.failed.connect(self._on_model_failed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.setSpacing(6)
        title = QLabel("5 · Preview & map")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Click any tile cell on the map to preview it. Blue cells are written tiles, grey are "
            "intentionally skipped empty tiles, red are overflow rejections (min/max shown on "
            "click), orange failed, yellow missing. Drag left-to-right on a tile to draw a "
            "profile; wheel zooms, right/middle-drag pans, R resets the view."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)

        summary_group = QGroupBox("Dataset summary")
        summary_layout = QVBoxLayout(summary_group)
        summary_layout.setSpacing(4)
        self.summary_label = QLabel("Run the pipeline to build tiles, then preview them here.")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        summary_layout.addWidget(self.summary_label)
        self.map_view = MapView()
        self.map_view.tileClicked.connect(self._on_tile_clicked)
        self.entry_label = QLabel("")
        self.entry_label.setObjectName("hintLabel")
        self.entry_label.setWordWrap(True)
        summary_layout.addWidget(self.entry_label)
        layout.addWidget(summary_group)

        controls = QHBoxLayout()
        self.nodata_check = QCheckBox("Highlight NoData (magenta)")
        self.nodata_check.setChecked(True)
        self.nodata_check.toggled.connect(self._on_nodata_toggled)
        self.fit_button = QPushButton("Reset zoom/pan (R)")
        self.fit_button.clicked.connect(lambda: self.tile_view.reset_view())
        controls.addWidget(self.nodata_check)
        controls.addWidget(self.fit_button)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.tile_view = TileView()
        self.tile_view.setMinimumHeight(280)
        self.tile_view.profileDrawn.connect(self._on_profile_drawn)
        layout.addWidget(self.tile_view)
        self.elevation_legend = ElevationLegend()
        self.elevation_legend.setToolTip(
            "Terrain color ramp used by the tile preview: green is low elevation, brown/white is "
            "high elevation."
        )
        layout.addWidget(self.elevation_legend)

        self.tile_details = QLabel("—")
        self.tile_details.setObjectName("detailLabel")
        self.tile_details.setWordWrap(True)
        self.tile_details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.tile_details)

        profile_group = QGroupBox("Cross-section profile")
        profile_layout = QVBoxLayout(profile_group)
        profile_layout.setContentsMargins(8, 4, 8, 6)
        profile_layout.setSpacing(4)
        self.profile_chart = ProfileChart()
        self.profile_chart.setMinimumHeight(150)
        self.profile_chart.hovered.connect(self._on_profile_hover)
        profile_layout.addWidget(self.profile_chart)
        self.profile_hover_label = QLabel(HOVER_HINT)
        self.profile_hover_label.setObjectName("hintLabel")
        self.profile_hover_label.setWordWrap(True)
        profile_layout.addWidget(self.profile_hover_label)
        self.profile_label = QLabel(
            "Drag left-to-right on a preview tile to sample elevation along the drawn line."
        )
        self.profile_label.setObjectName("hintLabel")
        self.profile_label.setWordWrap(True)
        profile_layout.addWidget(self.profile_label)
        layout.addWidget(profile_group)
        layout.addStretch(1)

    # ------------------------------------------------------------------ state
    def _resolve_job(self) -> tuple[object, object, str] | None:
        prepared = self.state.prepared
        if prepared is None:
            return None
        last = self.state.last_run
        if last is not None and not getattr(last, "dry_run", False):
            dataset_dir = last.dataset_dir
            plan = last.plan
            fmt = (
                last.tiling.format_name
                if getattr(last, "tiling", None) is not None
                else self.state.active_format()
            )
        else:
            zoom = self.state.zoom if self.state.zoom is not None else prepared.zoom
            dataset_dir = self.state.dataset_dir()
            plan = build_tile_plan(prepared.bounds, int(zoom))
            fmt = self.state.active_format()
        return dataset_dir, plan, fmt

    def refresh(self) -> None:
        self._model = None
        self._tile = None
        self._profile = None
        self.tile_view.clear()
        self.elevation_legend.set_range(None, None)
        self.profile_chart.clear()
        self.profile_hover_label.setText(HOVER_HINT)
        self.entry_label.setText("")
        self.tile_details.setText("—")
        try:
            job = self._resolve_job()
        except (HeightPipeError, OSError, ValueError) as exc:
            self.map_loader.cancel_clear()
            self.summary_label.setText(f"Preview is unavailable: {exc}")
            self.map_view.set_model(None)
            self._set_map_caption("")
            self._footprints = ()
            return
        if job is None:
            self.map_loader.cancel_clear()
            self.summary_label.setText(
                "No prepared DEM yet — prepare the DEM on step 2 and run the pipeline first."
            )
            self.map_view.set_model(None)
            self._set_map_caption("")
            self._footprints = ()
            return
        dataset_dir, plan, fmt = job
        self.summary_label.setText("Building tile map…")
        self.map_view.set_model(None)
        self._set_map_caption("Building tile map…")
        self._footprints = ()
        self.map_loader.request(dataset_dir, plan, fmt)

    def _on_model_failed(self, message: str) -> None:
        self._model = None
        self.summary_label.setText(f"Preview is unavailable: {message}")
        self.map_view.set_model(None)
        self._set_map_caption("")
        self._footprints = ()

    def _on_model_ready(self, model: DatasetPreviewModel | None) -> None:
        if model is None:
            return
        self._model = model
        self._footprints = compute_source_footprints(
            self.state.inspection, fallback=model.plan.bounds
        )
        self.summary_label.setText(format_preview_summary(model))
        relayout(self)
        selected = self.state.preview_tile
        if selected is None or not model.contains(selected[0], selected[1]):
            selected = default_preview_tile(model)
        self.map_view.set_model(model, selected, footprints=self._footprints)
        self._set_map_caption(
            f"Label: Zoom {model.zoom} tile grid · dataset bounds (gold) · "
            f"{format_footprint_caption(self._footprints)}"
        )
        relayout(self)
        if selected is not None:
            self._select_tile(selected[0], selected[1])
        else:
            self.tile_view.show_message("No tiles in this plan.")

    # ------------------------------------------------------------------ tile selection
    def _on_tile_clicked(self, x: int, y: int) -> None:
        self._select_tile(x, y)

    def _select_tile(self, x: int, y: int) -> None:
        model = self._model
        if model is None:
            return
        entry = model.entry(x, y)
        if entry is None:
            return
        self.state.preview_tile = (x, y)
        self.map_view.set_selected((x, y))
        self._profile = None
        self.profile_chart.clear()
        self.profile_hover_label.setText(HOVER_HINT)
        self.tile_view.set_profile_line(None, None)
        if entry.status != STATUS_READY or entry.path is None:
            detail = format_entry_details(entry)
            title = f"Tile x={x}, y={y} — {entry.label}"
            body = "\n".join(detail.splitlines()[1:])
            self.tile_view.show_message(title, body)
            self.elevation_legend.set_range(None, None)
            self.entry_label.setText(detail)
            self.tile_details.setText(detail)
            self.profile_label.setText("No profile is available for a tile that was not written.")
            self._tile = None
            relayout(self)
            return
        try:
            tile = load_tile(entry.path, format_name=model.format_name)
        except (HeightPipeError, OSError, ValueError) as exc:
            title = f"Tile x={x}, y={y} — cannot decode"
            self.tile_view.show_message(title, str(exc))
            self.elevation_legend.set_range(None, None)
            self.entry_label.setText(f"Tile x={x}, y={y}: {exc}")
            self.tile_details.setText(f"Tile x={x}, y={y} failed to decode: {exc}")
            self.profile_label.setText("")
            self._tile = None
            relayout(self)
            return
        self._tile = tile
        self.elevation_legend.set_range(tile.stats.min_elevation, tile.stats.max_elevation)
        self.entry_label.setText(f"Selected tile: x={x}, y={y}  ·  {entry.label}")
        self.tile_details.setText(format_tile_details(tile))
        self.tile_view.set_highlight_nodata(self.nodata_check.isChecked())
        self.tile_view.set_array(
            tile.elev,
            tile.nodata,
            cell_size=max(model.ground_resolution_m, 1e-6),
            vmin=tile.stats.min_elevation,
            vmax=tile.stats.max_elevation,
        )
        self.profile_label.setText("Drag left-to-right on the tile to sample a cross-section.")
        relayout(self)

    def _on_nodata_toggled(self, checked: bool) -> None:
        self.tile_view.set_highlight_nodata(bool(checked))

    def _on_profile_drawn(self, payload: object) -> None:
        if self._tile is None or self._model is None:
            return
        try:
            start, end = payload  # type: ignore[misc]
            profile = sample_profile(
                self._tile.elev,
                self._tile.nodata,
                (float(start[0]), float(start[1])),
                (float(end[0]), float(end[1])),
                cell_size=max(self._model.ground_resolution_m, 1e-6),
            )
        except (TypeError, IndexError, ValueError) as exc:
            self.profile_label.setText(f"Could not sample profile: {exc}")
            return
        self.tile_view.set_profile_line(
            (float(start[0]), float(start[1])), (float(end[0]), float(end[1]))
        )
        self._profile = profile
        self.profile_chart.set_series([("Elevation", profile, "#1f5f99")])
        self.profile_hover_label.setText(HOVER_HINT)
        low = f"{profile.min_elevation:.3f}" if profile.min_elevation is not None else "—"
        high = f"{profile.max_elevation:.3f}" if profile.max_elevation is not None else "—"
        self.profile_label.setText(
            f"Line length {profile.length_m:.2f} m  ·  elevation {low}..{high} m  ·  "
            f"NoData {profile.nodata_fraction * 100:.1f}% of samples"
        )

    def _on_profile_hover(self, distance_m: object) -> None:
        if self._profile is None or distance_m is None:
            self.tile_view.set_hover_point(None)
            self.profile_hover_label.setText(HOVER_HINT)
            return
        sample = sample_at_distance(self._profile, float(distance_m))
        if sample is None:
            self.tile_view.set_hover_point(None)
            return
        self.tile_view.set_hover_point((sample.col, sample.row))
        if sample.elevation_m is None:
            self.profile_hover_label.setText(
                f"Distance {sample.distance_m:.2f} m  ·  NoData  ·  pixel "
                f"({sample.col:.1f}, {sample.row:.1f})"
            )
        else:
            self.profile_hover_label.setText(
                f"Distance {sample.distance_m:.2f} m  ·  elevation "
                f"{sample.elevation_m:.3f} m  ·  pixel ({sample.col:.1f}, {sample.row:.1f})  ·  "
                "marker shown on the tile and map"
            )

    # ------------------------------------------------------------------ wizard hooks
    def validate(self) -> str | None:
        if self.state.prepared is None:
            return "Prepare the DEM and run the pipeline first."
        return None

    def shutdown(self) -> None:
        self.map_loader.shutdown()
