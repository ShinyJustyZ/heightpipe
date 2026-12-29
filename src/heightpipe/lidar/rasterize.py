"""Rasterize LiDAR files via laspy classification or external engines (CloudCompare/PDAL)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from heightpipe.core.errors import LidarError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.lidar import classification, cloudcompare, pdal_ground
from heightpipe.lidar.classification import ClassSelection
from heightpipe.lidar.discover import DEFAULT_CHUNK_SIZE, LidarInfo, inspect_las
from heightpipe.lidar.geotiff import (
    describe_geotiff,
    read_geotiff_grid,
    write_geotiff,
)
from heightpipe.lidar.grid import (
    CellAccumulator,
    GridSpec,
    RasterGrid,
    RasterizeResult,
    build_grid,
    grid_from_accumulator,
    grid_spec_for_bounds,
)
from heightpipe.lidar.options import LidarOptions, RasterizeParams

logger = logging.getLogger(__name__)
STAGE_NAME = "lidar"

__all__ = [
    "CellAccumulator",
    "GridSpec",
    "RasterGrid",
    "RasterizeResult",
    "build_grid",
    "describe_geotiff",
    "grid_spec_for_bounds",
    "rasterize_las",
    "rasterize_lidar_files",
    "read_geotiff_grid",
    "write_geotiff",
]


def _no_match_error(path: Path, selection: ClassSelection) -> LidarError:
    try:
        histogram = classification.classification_histogram(path)
        rows = ", ".join(f"{row['code']} {row['name']}: {row['count']}" for row in histogram.rows())
    except LidarError as exc:
        rows = f"(histogram unavailable: {exc})"
    return LidarError(
        f"no points in {path} match classification selection {selection.describe()}; "
        f"available classes: {rows or 'none'} — pick the ground codes with --lidar-codes/"
        f"--lidar-range or use a CSF engine for unclassified clouds"
    )


def rasterize_las(
    path: Path | str,
    out_path: Path | str,
    *,
    selection: ClassSelection,
    params: RasterizeParams,
    epsg: int | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    cancel_token: CancelToken | None = None,
) -> RasterizeResult:
    """Rasterize selected classification points of one LAS/LAZ file to a GeoTIFF."""
    source = Path(path)
    info = inspect_las(source)
    if info.point_count <= 0:
        raise LidarError(f"LiDAR file {source} contains no points")
    spec = grid_spec_for_bounds(info.min_x, info.min_y, info.max_x, info.max_y, params.grid_step)
    acc = CellAccumulator(spec, params.cell_stat)
    for chunk in classification.iter_point_chunks(source, chunk_size=chunk_size):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        mask = selection.matches(chunk.classification)
        if np.any(mask):
            acc.add(chunk.x[mask], chunk.y[mask], chunk.z[mask])
    if acc.point_count == 0:
        raise _no_match_error(source, selection)
    grid = grid_from_accumulator(acc, spec, params)
    target = write_geotiff(out_path, grid, epsg=epsg)
    low_high = grid.value_range()
    return RasterizeResult(
        path=target,
        spec=grid.spec,
        nodata=grid.nodata,
        cell_stat=grid.cell_stat,
        point_count=grid.point_count,
        filled_cells=grid.filled_cells,
        min_z=low_high[0] if low_high else None,
        max_z=low_high[1] if low_high else None,
    )


def _rasterize_one(
    info: LidarInfo,
    out_path: Path,
    options: LidarOptions,
    epsg: int | None,
    cancel_token: CancelToken | None = None,
) -> RasterizeResult:
    params = options.raster
    engine = options.engine
    if engine == "laspy":
        return rasterize_las(
            info.path,
            out_path,
            selection=options.selection,
            params=params,
            epsg=epsg,
            cancel_token=cancel_token,
        )
    if engine in ("cloudcompare-csf", "cloudcompare-classified"):
        request = cloudcompare.CloudCompareRequest(
            input_path=info.path,
            output_path=out_path,
            grid_step=params.grid_step,
            cell_stat=params.cell_stat,
            csf=options.csf if engine == "cloudcompare-csf" else None,
            scalar_field_index=(
                options.cloudcompare_scalar_index if engine == "cloudcompare-classified" else None
            ),
            filter_min=(
                options.cloudcompare_filter_min if engine == "cloudcompare-classified" else None
            ),
            filter_max=(
                options.cloudcompare_filter_max if engine == "cloudcompare-classified" else None
            ),
            nodata=params.nodata,
            epsg=epsg,
            executable=options.cloudcompare_path,
        )
        target = cloudcompare.rasterize_with_cloudcompare(request)
        return describe_geotiff(target, nodata=params.nodata, cell_stat=params.cell_stat)
    if engine == "pdal-csf":
        request_p = pdal_ground.PdalCsfRequest(
            input_path=info.path,
            output_path=out_path,
            raster=params,
            cloth_resolution=options.csf.cloth_resolution,
            class_threshold=options.csf.class_threshold,
            epsg=epsg,
        )
        target = pdal_ground.run_pdal_csf(request_p)
        return describe_geotiff(target, nodata=params.nodata, cell_stat=params.cell_stat)
    raise LidarError(f"unsupported lidar engine: {engine!r}")


def rasterize_lidar_files(
    infos: Sequence[LidarInfo],
    out_dir: Path | str,
    options: LidarOptions,
    *,
    epsg_override: int | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> list[RasterizeResult]:
    """Rasterize every discovered LiDAR file into out_dir as GeoTIFF DEMs."""
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    total = len(infos)
    results: list[RasterizeResult] = []
    for index, info in enumerate(infos, start=1):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        emit_progress(progress, STAGE_NAME, index - 1, total, f"rasterizing {info.path.name}")
        epsg = int(epsg_override) if epsg_override is not None else info.epsg
        out_path = target_dir / f"{index:04d}_{info.path.stem}.tif"
        result = _rasterize_one(info, out_path, options, epsg, cancel_token=cancel_token)
        results.append(result)
        emit_progress(progress, STAGE_NAME, index, total, f"rasterized {info.path.name}")
    return results
