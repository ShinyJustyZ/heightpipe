"""Mutable wizard state shared by the Stage 5 GUI pages (Qt-free, testable)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from heightpipe.config import defaults
from heightpipe.config.settings import Settings, qet1_available
from heightpipe.core.paths import dataset_dir, validate_dataset_name
from heightpipe.gui.workers import PrepareRequest, RunRequest
from heightpipe.lidar.classification import parse_class_selection
from heightpipe.lidar.options import CsfParams, LidarOptions, RasterizeParams
from heightpipe.pipeline.inspect_stage import InputInspection
from heightpipe.pipeline.orchestrator import RunResult, default_work_dir
from heightpipe.pipeline.prepare_stage import PrepareResult
from heightpipe.pipeline.verify_stage import VerifyReport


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
    lidar_csf_scene: str = defaults.DEFAULT_CSF_SCENE
    lidar_csf_cloth_resolution: float = defaults.DEFAULT_CSF_CLOTH_RESOLUTION
    lidar_csf_class_threshold: float = defaults.DEFAULT_CSF_CLASS_THRESHOLD
    zoom: int | None = None
    prepared: PrepareResult | None = None
    last_run: RunResult | None = None
    verify_report: VerifyReport | None = None
    preview_tile: tuple[int, int] | None = None

    def __post_init__(self) -> None:
        if self.settings.lidar_config:
            self.apply_lidar_config(self.settings.lidar_config)

    def has_lidar(self) -> bool:
        """True when the inspected source contains LAS/LAZ files."""
        return self.inspection is not None and self.inspection.lidar is not None

    def active_format(self) -> str:
        """Output format the GUI should use; hidden/unavailable QET1 falls back to PNG."""
        return self.settings.effective_output_format(available=qet1_available())

    def effective_settings(self) -> Settings:
        """Settings with a safe effective output format for GUI runs."""
        fmt = self.active_format()
        if fmt == self.settings.output_format:
            return self.settings
        return replace(self.settings, output_format=fmt)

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
        csf = CsfParams(
            scene=self.lidar_csf_scene,
            cloth_resolution=self.lidar_csf_cloth_resolution,
            class_threshold=self.lidar_csf_class_threshold,
        )
        return LidarOptions(selection=selection, raster=raster, engine=self.lidar_engine, csf=csf)

    def lidar_config_dict(self) -> dict[str, Any]:
        """Persistable LiDAR tuning/filter parameters (no source paths or secrets)."""
        return {
            "engine": self.lidar_engine,
            "selection_text": self.lidar_selection_text,
            "scene": self.lidar_csf_scene,
            "cloth_resolution": float(self.lidar_csf_cloth_resolution),
            "class_threshold": float(self.lidar_csf_class_threshold),
            "grid_step": float(self.lidar_grid_step),
            "cell_stat": self.lidar_cell_stat,
            "empty_fill": self.lidar_fill,
        }

    def apply_lidar_config(self, config: dict[str, Any]) -> None:
        """Apply saved LiDAR parameters to the wizard fields (ignoring unknown keys)."""
        self.lidar_engine = str(config.get("engine", self.lidar_engine))
        self.lidar_selection_text = str(config.get("selection_text", self.lidar_selection_text))
        self.lidar_csf_scene = str(config.get("scene", self.lidar_csf_scene))
        self.lidar_csf_cloth_resolution = float(
            config.get("cloth_resolution", self.lidar_csf_cloth_resolution)
        )
        self.lidar_csf_class_threshold = float(
            config.get("class_threshold", self.lidar_csf_class_threshold)
        )
        self.lidar_grid_step = float(config.get("grid_step", self.lidar_grid_step))
        self.lidar_cell_stat = str(config.get("cell_stat", self.lidar_cell_stat))
        self.lidar_fill = str(config.get("empty_fill", self.lidar_fill))

    def accept_lidar_config(self, config: dict[str, Any]) -> Settings:
        """Apply accepted LiDAR params and store them in settings (saved by the GUI)."""
        self.apply_lidar_config(config)
        self.settings = replace(self.settings, lidar_config=dict(config))
        return self.settings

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
            settings=self.effective_settings(),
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
        self.last_run = None
        self.verify_report = None
        self.preview_tile = None
