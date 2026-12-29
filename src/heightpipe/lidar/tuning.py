"""Filter-variant tuning API: run classification/CSF variants on a LiDAR sample."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from heightpipe.core.errors import LidarError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.lidar import cloudcompare, pdal_ground
from heightpipe.lidar.discover import inspect_las
from heightpipe.lidar.options import RasterizeParams
from heightpipe.lidar.rasterize import RasterGrid, build_grid, read_geotiff_grid
from heightpipe.lidar.sample import (
    DEFAULT_MAX_SAMPLE_POINTS,
    DEFAULT_SAMPLE_SIZE_M,
    PointSample,
    SampleArea,
    read_sample,
    select_sample_area,
    write_points_las,
)
from heightpipe.lidar.variants import TuningVariant, default_variants

STAGE_NAME = "tuning"
EXTERNAL_ENGINES = ("cloudcompare-csf", "cloudcompare-classified", "pdal-csf")
ExternalRunner = Callable[["TuningVariant", Path, Path, "TuningRequest"], RasterGrid]


@dataclass(frozen=True)
class VariantResult:
    """Outcome of one tuning variant on the sample area."""

    variant: TuningVariant
    ok: bool
    point_count: int = 0
    filtered_points: int | None = None
    grid: RasterGrid | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "variant": self.variant.to_dict(),
            "ok": self.ok,
            "point_count": self.point_count,
            "filtered_points": self.filtered_points,
            "error": self.error,
        }
        data.update(self.grid.to_dict() if self.grid is not None else {"grid": None})
        return data


@dataclass(frozen=True)
class TuningRequest:
    """What to run on a LiDAR file: sample area, raster params and variants."""

    source_path: Path
    area: SampleArea
    raster: RasterizeParams = field(default_factory=RasterizeParams)
    variants: tuple[TuningVariant, ...] = field(default_factory=default_variants)
    epsg: int | None = None
    max_points: int = DEFAULT_MAX_SAMPLE_POINTS

    def validate(self) -> None:
        if not Path(self.source_path).is_file():
            raise LidarError(f"LiDAR file does not exist: {self.source_path}")
        if not self.variants:
            raise LidarError("tuning request needs at least one variant")
        names = [variant.name for variant in self.variants]
        if len(set(names)) != len(names):
            raise LidarError(f"tuning variant names must be unique, got {names}")
        if self.max_points < 1:
            raise LidarError(f"max_points must be >= 1, got {self.max_points}")


@dataclass(frozen=True)
class TuningResult:
    """All variant outcomes for one TuningRequest."""

    source_path: Path
    area: SampleArea
    epsg: int | None
    sample_points: int
    total_in_area: int
    results: tuple[VariantResult, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": str(self.source_path),
            "area": self.area.to_dict(),
            "epsg": self.epsg,
            "sample_points": self.sample_points,
            "total_in_area": self.total_in_area,
            "results": [result.to_dict() for result in self.results],
        }


def build_tuning_request(
    source_path: Path | str,
    *,
    size_m: float = DEFAULT_SAMPLE_SIZE_M,
    center: tuple[float, float] | None = None,
    raster: RasterizeParams | None = None,
    variants: tuple[TuningVariant, ...] | None = None,
    epsg: int | None = None,
    max_points: int = DEFAULT_MAX_SAMPLE_POINTS,
) -> TuningRequest:
    """Inspect source_path, choose a sample area and fill in default variants."""
    source = Path(source_path)
    info = inspect_las(source)
    area = select_sample_area(info, size_m=size_m, center=center)
    return TuningRequest(
        source_path=source,
        area=area,
        raster=raster if raster is not None else RasterizeParams(),
        variants=variants if variants is not None else default_variants(),
        epsg=epsg if epsg is not None else info.epsg,
        max_points=max_points,
    )


def _run_external(
    variant: TuningVariant, sample_las: Path, work_dir: Path, request: TuningRequest
) -> RasterGrid:
    params = request.raster
    out_tif = work_dir / f"{variant.name}.tif"
    if variant.engine in ("cloudcompare-csf", "cloudcompare-classified"):
        classified = variant.engine == "cloudcompare-classified"
        cc_request = cloudcompare.CloudCompareRequest(
            input_path=sample_las,
            output_path=out_tif,
            grid_step=params.grid_step,
            cell_stat=params.cell_stat,
            csf=None if classified else variant.csf,
            scalar_field_index=variant.scalar_field_index if classified else None,
            filter_min=variant.filter_min if classified else None,
            filter_max=variant.filter_max if classified else None,
            nodata=params.nodata,
            epsg=request.epsg,
        )
        produced = cloudcompare.rasterize_with_cloudcompare(cc_request)
    else:
        assert variant.csf is not None
        pdal_request = pdal_ground.PdalCsfRequest(
            input_path=sample_las,
            output_path=out_tif,
            raster=params,
            cloth_resolution=variant.csf.cloth_resolution,
            class_threshold=variant.csf.class_threshold,
            epsg=request.epsg,
        )
        produced = pdal_ground.run_pdal_csf(pdal_request)
    return read_geotiff_grid(produced, nodata=params.nodata, cell_stat=params.cell_stat)


def _run_laspy_variant(
    variant: TuningVariant, sample: PointSample, request: TuningRequest
) -> VariantResult:
    assert variant.selection is not None
    filtered = sample.take(variant.selection.matches(sample.classification))
    if filtered.point_count == 0:
        return VariantResult(
            variant=variant,
            ok=False,
            point_count=sample.point_count,
            filtered_points=0,
            error=f"no sample points match {variant.selection.describe()}",
        )
    grid = build_grid(
        filtered.x, filtered.y, filtered.z, request.raster, bounds=request.area.bounds
    )
    return VariantResult(
        variant=variant,
        ok=True,
        point_count=sample.point_count,
        filtered_points=filtered.point_count,
        grid=grid,
    )


def run_tuning(
    request: TuningRequest,
    *,
    external_runner: ExternalRunner | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
    sample: PointSample | None = None,
) -> TuningResult:
    """Run every variant on a sample of the LiDAR file; external engines fail gracefully."""
    request.validate()
    info = inspect_las(request.source_path)
    effective_epsg = request.epsg if request.epsg is not None else info.epsg
    total_steps = len(request.variants) + 1
    emit_progress(progress, STAGE_NAME, 0, total_steps, "reading sample points")
    if sample is None:
        sample = read_sample(request.source_path, request.area, max_points=request.max_points)
    if sample.point_count == 0:
        raise LidarError(
            f"no LiDAR points inside sample area {request.area.to_dict()} of {request.source_path}"
        )
    needs_external = any(variant.engine in EXTERNAL_ENGINES for variant in request.variants)
    results: list[VariantResult] = []
    with tempfile.TemporaryDirectory(prefix="heightpipe_tune_") as tmp_name:
        work_dir = Path(tmp_name)
        sample_las: Path | None = None
        if needs_external:
            sample_las = write_points_las(
                work_dir / "sample.las",
                sample,
                epsg=effective_epsg,
                source_path=request.source_path,
            )
        for index, variant in enumerate(request.variants, start=1):
            if cancel_token is not None:
                cancel_token.raise_if_cancelled()
            emit_progress(progress, STAGE_NAME, index, total_steps, f"variant {variant.name}")
            try:
                if variant.engine == "laspy":
                    result = _run_laspy_variant(variant, sample, request)
                else:
                    assert sample_las is not None
                    runner = external_runner if external_runner is not None else _run_external
                    grid = runner(variant, sample_las, work_dir, request)
                    result = VariantResult(
                        variant=variant,
                        ok=True,
                        point_count=sample.point_count,
                        filtered_points=None,
                        grid=grid,
                    )
            except LidarError as exc:
                result = VariantResult(
                    variant=variant,
                    ok=False,
                    point_count=sample.point_count,
                    error=str(exc),
                )
            results.append(result)
    emit_progress(progress, STAGE_NAME, total_steps, total_steps, "tuning complete")
    return TuningResult(
        source_path=request.source_path,
        area=request.area,
        epsg=effective_epsg,
        sample_points=sample.point_count,
        total_in_area=sample.total_in_area,
        results=tuple(results),
    )


__all__ = [
    "TuningRequest",
    "TuningResult",
    "TuningVariant",
    "VariantResult",
    "build_tuning_request",
    "default_variants",
    "run_tuning",
]
