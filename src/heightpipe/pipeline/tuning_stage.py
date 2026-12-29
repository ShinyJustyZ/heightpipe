"""LiDAR sample tuning stage for the GUI: before/after DEM grids, sample presets, job params."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from heightpipe.core.errors import LidarError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.lidar.classification import MAX_CLASS_CODE, ClassSelection, parse_class_selection
from heightpipe.lidar.discover import inspect_las
from heightpipe.lidar.grid import RasterGrid, build_grid
from heightpipe.lidar.options import CsfParams, RasterizeParams
from heightpipe.lidar.sample import (
    DEFAULT_MAX_SAMPLE_POINTS,
    DEFAULT_SAMPLE_SIZE_M,
    SampleArea,
    read_sample,
    select_sample_area,
)
from heightpipe.lidar.tuning import (
    ExternalRunner,
    TuningRequest,
    TuningResult,
    TuningVariant,
    VariantResult,
    run_tuning,
)
from heightpipe.pipeline.tuning_presets import (
    SAMPLE_PRESETS,
    SampleAreaPreset,
    sample_area_presets,
)

STAGE_NAME = "tuning"
TUNING_ENGINES = ("laspy", "cloudcompare-csf", "pdal-csf")


@dataclass(frozen=True)
class TuningJobRequest:
    """Serializable parameters for running one filter candidate on a LiDAR sample area."""

    source_path: Path
    engine: str = "laspy"
    selection: ClassSelection = field(default_factory=ClassSelection.ground)
    csf: CsfParams = field(default_factory=CsfParams)
    raster: RasterizeParams = field(default_factory=RasterizeParams)
    size_m: float = DEFAULT_SAMPLE_SIZE_M
    center: tuple[float, float] | None = None
    epsg: int | None = None
    max_points: int = DEFAULT_MAX_SAMPLE_POINTS

    def validate(self) -> None:
        source = Path(self.source_path)
        if not source.is_file():
            raise LidarError(f"LiDAR file does not exist: {source}")
        if self.engine not in TUNING_ENGINES:
            raise LidarError(f"tuning engine must be one of {TUNING_ENGINES}, got {self.engine!r}")
        if not (self.size_m > 0) or not np.isfinite(self.size_m):
            raise LidarError(f"sample size must be positive, got {self.size_m!r}")
        if self.center is not None and (
            len(self.center) != 2 or not all(np.isfinite(v) for v in self.center)
        ):
            raise LidarError(f"sample center must be two finite numbers, got {self.center!r}")
        if self.max_points < 1:
            raise LidarError(f"max_points must be >= 1, got {self.max_points}")
        if self.engine == "laspy" and self.selection is None:
            raise LidarError("classified tuning needs a class selection")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": str(self.source_path),
            "engine": self.engine,
            "selection": self.selection.to_dict(),
            "csf": self.csf.to_dict(),
            "raster": self.raster.to_dict(),
            "size_m": self.size_m,
            "center": list(self.center) if self.center is not None else None,
            "epsg": self.epsg,
            "max_points": self.max_points,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TuningJobRequest:
        center = data.get("center")
        return cls(
            source_path=Path(data["source_path"]),
            engine=str(data.get("engine", "laspy")),
            selection=ClassSelection.from_dict(dict(data.get("selection", {}))),
            csf=CsfParams.from_dict(dict(data.get("csf", {}))),
            raster=RasterizeParams.from_dict(dict(data.get("raster", {}))),
            size_m=float(data.get("size_m", DEFAULT_SAMPLE_SIZE_M)),
            center=(float(center[0]), float(center[1])) if center is not None else None,
            epsg=int(data["epsg"]) if data.get("epsg") is not None else None,
            max_points=int(data.get("max_points", DEFAULT_MAX_SAMPLE_POINTS)),
        )


@dataclass(frozen=True)
class TuningJobResult:
    """Before (all points) and after (selected filter) grids for one tuning request."""

    request: TuningJobRequest
    area: SampleArea
    epsg: int | None
    sample_points: int
    total_in_area: int
    before: VariantResult
    after: VariantResult

    @property
    def ok(self) -> bool:
        return bool(self.before.ok and self.after.ok and self.after.grid is not None)

    @property
    def error(self) -> str | None:
        if self.after.error:
            return self.after.error
        if not self.before.ok:
            return "before grid could not be built"
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "request": self.request.to_dict(),
            "area": self.area.to_dict(),
            "epsg": self.epsg,
            "sample_points": self.sample_points,
            "total_in_area": self.total_in_area,
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "ok": self.ok,
            "error": self.error,
        }


def _after_variant(request: TuningJobRequest) -> TuningVariant:
    if request.engine == "laspy":
        return TuningVariant(
            name="after-selected-classes",
            engine="laspy",
            description=f"Selected classes ({request.selection.describe()})",
            selection=request.selection,
        )
    description = (
        f"{'CloudCompare QCSF' if request.engine == 'cloudcompare-csf' else 'PDAL CSF'} "
        f"({request.csf.scene}, cloth {request.csf.cloth_resolution:g}, "
        f"threshold {request.csf.class_threshold:g})"
    )
    return TuningVariant(
        name="after-ground-filter",
        engine=request.engine,
        description=description,
        csf=request.csf,
    )


def _baseline_result(sample: Any, request: TuningJobRequest, area: SampleArea) -> VariantResult:
    grid = build_grid(sample.x, sample.y, sample.z, request.raster, bounds=area.bounds)
    variant = TuningVariant(
        name="before-all-points",
        engine="laspy",
        description="Before — all points, no ground filter",
        selection=ClassSelection.from_range(0, MAX_CLASS_CODE),
    )
    return VariantResult(
        variant=variant,
        ok=True,
        point_count=sample.point_count,
        filtered_points=sample.point_count,
        grid=grid,
    )


def run_tuning_job(
    request: TuningJobRequest,
    *,
    external_runner: ExternalRunner | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> TuningJobResult:
    """Run the sample baseline and one filter candidate; external failures become after.error."""
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    request.validate()
    info = inspect_las(request.source_path)
    effective_epsg = request.epsg if request.epsg is not None else info.epsg
    area = select_sample_area(info, size_m=request.size_m, center=request.center)
    emit_progress(progress, STAGE_NAME, 0, 3, "reading sample points")
    sample = read_sample(request.source_path, area, max_points=request.max_points)
    if sample.point_count == 0:
        raise LidarError(
            f"no LiDAR points inside sample area {area.to_dict()} of {request.source_path}"
        )
    before = _baseline_result(sample, request, area)
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    emit_progress(progress, STAGE_NAME, 1, 3, "baseline hillshade ready")
    variant = _after_variant(request)
    tuning_request = TuningRequest(
        source_path=request.source_path,
        area=area,
        raster=request.raster,
        variants=(variant,),
        epsg=effective_epsg,
        max_points=request.max_points,
    )

    def _map_inner(inner: Any) -> None:
        emit_progress(progress, STAGE_NAME, 1 + int(inner.done), 3, inner.message)

    inner_result: TuningResult = run_tuning(
        tuning_request,
        external_runner=external_runner,
        progress=_map_inner,
        cancel_token=cancel_token,
        sample=sample,
    )
    after = inner_result.results[0]
    return TuningJobResult(
        request=request,
        area=area,
        epsg=effective_epsg,
        sample_points=inner_result.sample_points,
        total_in_area=inner_result.total_in_area,
        before=before,
        after=after,
    )


def selection_codes_from_text(text: str) -> tuple[int, ...]:
    """Return explicit codes (or range members) from selection text for picker checkboxes."""
    selection = parse_class_selection(text or "2")
    if selection.codes:
        return tuple(selection.codes)
    low = selection.min_code if selection.min_code is not None else 0
    high = selection.max_code if selection.max_code is not None else MAX_CLASS_CODE
    return tuple(range(low, high + 1))


def build_tuning_request(
    source_path: Path | str,
    *,
    selection_text: str = "2",
    engine: str = "laspy",
    scene: str = "SLOPE",
    cloth_resolution: float = 0.5,
    class_threshold: float = 0.5,
    grid_step: float = 1.0,
    cell_stat: str = "min",
    empty_fill: str = "nodata",
    size_m: float = DEFAULT_SAMPLE_SIZE_M,
    center: tuple[float, float] | None = None,
    epsg: int | None = None,
) -> TuningJobRequest:
    """Build a validated tuning request from primitive GUI field values."""
    request = TuningJobRequest(
        source_path=Path(source_path),
        engine=str(engine),
        selection=parse_class_selection(selection_text),
        csf=CsfParams(
            scene=scene, cloth_resolution=cloth_resolution, class_threshold=class_threshold
        ),
        raster=RasterizeParams(grid_step=grid_step, cell_stat=cell_stat, empty_fill=empty_fill),
        size_m=float(size_m),
        center=center,
        epsg=epsg,
    )
    request.validate()
    return request


def grid_preview_arrays(grid: RasterGrid) -> tuple[np.ndarray, np.ndarray]:
    """Return (elevation with NaN on NoData, nodata mask) for preview rendering."""
    valid = grid.valid_mask()
    elev = np.asarray(grid.data, dtype=np.float64).copy()
    nodata = ~valid
    elev[nodata] = np.nan
    return elev, nodata


__all__ = [
    "SAMPLE_PRESETS",
    "TUNING_ENGINES",
    "SampleAreaPreset",
    "TuningJobRequest",
    "TuningJobResult",
    "build_tuning_request",
    "grid_preview_arrays",
    "run_tuning_job",
    "sample_area_presets",
    "selection_codes_from_text",
]
