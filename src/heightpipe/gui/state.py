"""Mutable wizard state shared by the Stage 5 GUI pages (Qt-free, testable)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from heightpipe.config.settings import Settings
from heightpipe.core.paths import dataset_dir, validate_dataset_name
from heightpipe.gui.workers import PrepareRequest, RunRequest
from heightpipe.lidar.classification import parse_class_selection
from heightpipe.lidar.options import LidarOptions, RasterizeParams
from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.orchestrator import default_work_dir
from heightpipe.pipeline.prepare_stage import PrepareResult


@dataclass
class WizardState:
    """Everything the wizard has collected so far."""

    settings: Settings = field(default_factory=Settings)
    source_dir: Path | None = None
    output_root: Path = field(default_factory=lambda: Path.cwd() / "out")
    name: str = ""
    inspection: InputInspection | None = None
    epsg: int | None = None
    nodata_value: float | None = None
    feet_to_metres: bool = False
    lidar_selection_text: str = "2"
    lidar_engine: str = "laspy"
    lidar_grid_step: float = 1.0
    lidar_cell_stat: str = "min"
    lidar_fill: str = "nodata"
    zoom: int | None = None
    prepared: PrepareResult | None = None

    def has_lidar(self) -> bool:
        """True when the inspected source contains LAS/LAZ files."""
        return self.inspection is not None and self.inspection.lidar is not None

    def lidar_options(self) -> LidarOptions | None:
        """Build LidarOptions from the inspect-page fields (None for raster-only input)."""
        if not self.has_lidar():
            return None
        selection = parse_class_selection(self.lidar_selection_text or "2")
        raster = RasterizeParams(
            grid_step=self.lidar_grid_step,
            cell_stat=self.lidar_cell_stat,
            empty_fill=self.lidar_fill,
        )
        return LidarOptions(selection=selection, raster=raster, engine=self.lidar_engine)

    def work_dir(self) -> Path:
        """Hidden work directory under the chosen output root."""
        if self.source_dir is None:
            raise ValueError("source folder is not set")
        return default_work_dir(self.output_root, self.source_dir, self.name)

    def dataset_dir(self) -> Path:
        """Final output folder <out>/<name>."""
        return dataset_dir(self.output_root, validate_dataset_name(self.name))

    def prepare_request(self) -> PrepareRequest:
        """Prepare job for the inspect page (zoom is chosen later)."""
        if self.source_dir is None:
            raise ValueError("source folder is not set")
        return PrepareRequest(
            source_dir=self.source_dir,
            work_dir=self.work_dir(),
            name=self.name,
            epsg=self.epsg,
            nodata_value=self.nodata_value,
            feet_to_metres=self.feet_to_metres,
            zoom=None,
            lidar_options=self.lidar_options(),
        )

    def run_request(self, *, resume: bool = False) -> RunRequest:
        """Full run job for the run page, using the chosen zoom and settings."""
        if self.source_dir is None:
            raise ValueError("source folder is not set")
        return RunRequest(
            source_dir=self.source_dir,
            out_root=self.output_root,
            work_dir=None,
            name=self.name,
            settings=self.settings,
            epsg=self.epsg,
            nodata_value=self.nodata_value,
            feet_to_metres=self.feet_to_metres,
            zoom=self.zoom,
            lidar_options=self.lidar_options(),
            resume=resume,
            dry_run=False,
        )

    def invalidate_after_source_change(self) -> None:
        """Forget inspection/prepare results when the source folder, name or out changes."""
        self.inspection = None
        self.prepared = None
        self.zoom = None
        self.epsg = None
        self.nodata_value = None
