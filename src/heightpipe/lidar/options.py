"""Shared LiDAR preparation options: classification selection, raster grid and CSF params."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.config import defaults
from heightpipe.core.errors import LidarError
from heightpipe.lidar.classification import ClassSelection

CELL_STATS = ("min", "avg")
EMPTY_FILL_MODES = ("nodata", "nearest")
LIDAR_SCENES = ("SLOPE", "RELIEF", "FLAT")
LIDAR_ENGINES = ("laspy", "cloudcompare-csf", "cloudcompare-classified", "pdal-csf")


@dataclass(frozen=True)
class RasterizeParams:
    """Grid step, per-cell statistic, NoData value and empty-cell fill for LiDAR DEMs."""

    grid_step: float = defaults.DEFAULT_LIDAR_GRID_STEP
    cell_stat: str = defaults.DEFAULT_LIDAR_CELL_STAT
    nodata: float = defaults.DEFAULT_LIDAR_NODATA
    empty_fill: str = defaults.DEFAULT_LIDAR_EMPTY_FILL
    max_fill_iterations: int = defaults.DEFAULT_LIDAR_FILL_ITERATIONS

    def __post_init__(self) -> None:
        if (
            isinstance(self.grid_step, bool)
            or not isinstance(self.grid_step, (int, float))
            or not math.isfinite(float(self.grid_step))
            or float(self.grid_step) <= 0
        ):
            raise LidarError(f"lidar grid_step must be a positive number, got {self.grid_step!r}")
        object.__setattr__(self, "grid_step", float(self.grid_step))
        if self.cell_stat not in CELL_STATS:
            raise LidarError(f"lidar cell_stat must be one of {CELL_STATS}, got {self.cell_stat!r}")
        if not math.isfinite(float(self.nodata)):
            raise LidarError(f"lidar nodata must be finite, got {self.nodata!r}")
        object.__setattr__(self, "nodata", float(self.nodata))
        if self.empty_fill not in EMPTY_FILL_MODES:
            raise LidarError(
                f"lidar empty_fill must be one of {EMPTY_FILL_MODES}, got {self.empty_fill!r}"
            )
        if (
            isinstance(self.max_fill_iterations, bool)
            or not isinstance(self.max_fill_iterations, int)
            or self.max_fill_iterations < 0
        ):
            raise LidarError(
                "lidar max_fill_iterations must be a non-negative integer, "
                f"got {self.max_fill_iterations!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "grid_step": self.grid_step,
            "cell_stat": self.cell_stat,
            "nodata": self.nodata,
            "empty_fill": self.empty_fill,
            "max_fill_iterations": self.max_fill_iterations,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RasterizeParams:
        return cls(
            grid_step=float(data.get("grid_step", defaults.DEFAULT_LIDAR_GRID_STEP)),
            cell_stat=str(data.get("cell_stat", defaults.DEFAULT_LIDAR_CELL_STAT)),
            nodata=float(data.get("nodata", defaults.DEFAULT_LIDAR_NODATA)),
            empty_fill=str(data.get("empty_fill", defaults.DEFAULT_LIDAR_EMPTY_FILL)),
            max_fill_iterations=int(
                data.get("max_fill_iterations", defaults.DEFAULT_LIDAR_FILL_ITERATIONS)
            ),
        )


@dataclass(frozen=True)
class CsfParams:
    """Cloth Simulation Filter parameters shared by CloudCompare QCSF and PDAL."""

    scene: str = defaults.DEFAULT_CSF_SCENE
    cloth_resolution: float = defaults.DEFAULT_CSF_CLOTH_RESOLUTION
    class_threshold: float = defaults.DEFAULT_CSF_CLASS_THRESHOLD

    def __post_init__(self) -> None:
        scene = str(self.scene).upper()
        if scene not in LIDAR_SCENES:
            raise LidarError(f"CSF scene must be one of {LIDAR_SCENES}, got {self.scene!r}")
        object.__setattr__(self, "scene", scene)
        for name, value in (
            ("cloth_resolution", self.cloth_resolution),
            ("class_threshold", self.class_threshold),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
                or float(value) <= 0
            ):
                raise LidarError(f"CSF {name} must be a positive number, got {value!r}")
            object.__setattr__(self, name, float(value))

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene": self.scene,
            "cloth_resolution": self.cloth_resolution,
            "class_threshold": self.class_threshold,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CsfParams:
        return cls(
            scene=str(data.get("scene", defaults.DEFAULT_CSF_SCENE)),
            cloth_resolution=float(
                data.get("cloth_resolution", defaults.DEFAULT_CSF_CLOTH_RESOLUTION)
            ),
            class_threshold=float(
                data.get("class_threshold", defaults.DEFAULT_CSF_CLASS_THRESHOLD)
            ),
        )


@dataclass(frozen=True)
class LidarOptions:
    """How to turn LiDAR inputs into DEM rasters for the prepare stage."""

    selection: ClassSelection = field(default_factory=ClassSelection.ground)
    raster: RasterizeParams = field(default_factory=RasterizeParams)
    engine: str = defaults.DEFAULT_LIDAR_ENGINE
    csf: CsfParams = field(default_factory=CsfParams)
    cloudcompare_path: Path | None = None
    cloudcompare_scalar_index: int = 5
    cloudcompare_filter_min: float | None = None
    cloudcompare_filter_max: float | None = None

    def __post_init__(self) -> None:
        if self.engine not in LIDAR_ENGINES:
            raise LidarError(f"lidar engine must be one of {LIDAR_ENGINES}, got {self.engine!r}")
        if (
            isinstance(self.cloudcompare_scalar_index, bool)
            or not isinstance(self.cloudcompare_scalar_index, int)
            or self.cloudcompare_scalar_index < 0
        ):
            raise LidarError(
                "cloudcompare_scalar_index must be a non-negative integer, "
                f"got {self.cloudcompare_scalar_index!r}"
            )
        if self.engine == "cloudcompare-classified":
            low, high = self.cloudcompare_filter_min, self.cloudcompare_filter_max
            if low is None or high is None:
                raise LidarError(
                    "cloudcompare-classified engine needs filter min and max scalar values "
                    "(see the classification index/range docs)"
                )
            if float(low) > float(high):
                raise LidarError(
                    f"cloudcompare filter min {low} is greater than max {high}; swap them"
                )
        if self.cloudcompare_path is not None:
            object.__setattr__(self, "cloudcompare_path", Path(self.cloudcompare_path))

    def to_dict(self) -> dict[str, Any]:
        return {
            "selection": self.selection.to_dict(),
            "raster": self.raster.to_dict(),
            "engine": self.engine,
            "csf": self.csf.to_dict(),
            "cloudcompare_path": (
                str(self.cloudcompare_path) if self.cloudcompare_path is not None else None
            ),
            "cloudcompare_scalar_index": self.cloudcompare_scalar_index,
            "cloudcompare_filter_min": self.cloudcompare_filter_min,
            "cloudcompare_filter_max": self.cloudcompare_filter_max,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LidarOptions:
        path = data.get("cloudcompare_path")
        return cls(
            selection=ClassSelection.from_dict(dict(data.get("selection", {}))),
            raster=RasterizeParams.from_dict(dict(data.get("raster", {}))),
            engine=str(data.get("engine", defaults.DEFAULT_LIDAR_ENGINE)),
            csf=CsfParams.from_dict(dict(data.get("csf", {}))),
            cloudcompare_path=Path(path) if path else None,
            cloudcompare_scalar_index=int(data.get("cloudcompare_scalar_index", 5)),
            cloudcompare_filter_min=(
                float(data["cloudcompare_filter_min"])
                if data.get("cloudcompare_filter_min") is not None
                else None
            ),
            cloudcompare_filter_max=(
                float(data["cloudcompare_filter_max"])
                if data.get("cloudcompare_filter_max") is not None
                else None
            ),
        )
