"""Prepare stage: inspect sources, fix working copies, build VRTs, compute bounds/zoom/stats."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import WEB_MERCATOR_EPSG
from heightpipe.core.errors import GeoError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.core.models import Bounds, StageResult
from heightpipe.core.paths import dataset_json_path, validate_dataset_name
from heightpipe.geo.footprint import wgs84_bounds_from_raster
from heightpipe.geo.inspect import (
    DatasetInspection,
    RasterInfo,
    discover_rasters,
    inspect_rasters,
    inspect_source,
)
from heightpipe.geo.nodata import nodata_issue
from heightpipe.geo.stats import ElevationRange, dataset_elevation_range
from heightpipe.geo.vrt import build_source_vrt
from heightpipe.geo.warp import warp_to_mercator
from heightpipe.lidar.discover import LidarInfo, discover_lidar, inspect_las
from heightpipe.lidar.options import LidarOptions
from heightpipe.lidar.rasterize import RasterizeResult, rasterize_lidar_files
from heightpipe.pipeline.prepare_helpers import (
    prepare_working_file,
    reset_dem_dir,
    resolve_crs,
    warped_resolution_and_zoom,
)
from heightpipe.util.jsonio import write_json_atomic

logger = logging.getLogger(__name__)

LIDAR_DIRNAME = "lidar"
ORG_VRT_NAME = "org_source.vrt"
DEM_VRT_NAME = "source_3857.vrt"
STAGE_NAME = "prepare"


@dataclass(frozen=True)
class PrepareResult:
    """Everything Stage 1 produced for one source folder."""

    name: str
    source_dir: Path
    work_dir: Path
    dem_dir: Path
    org_vrt: Path
    dem_vrt: Path
    dataset_json: Path
    working_files: tuple[Path, ...]
    crs_epsg: int
    bounds: Bounds
    zoom: int
    suggested_zoom: int
    resolution_m: float
    elevation: ElevationRange | None
    fixes: dict[str, int]
    warnings: tuple[str, ...]
    files: tuple[RasterInfo, ...]
    lidar_files: tuple[LidarInfo, ...] = ()
    lidar_rasters: tuple[RasterizeResult, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "source_dir": str(self.source_dir),
            "work_dir": str(self.work_dir),
            "dem_dir": str(self.dem_dir),
            "org_vrt": str(self.org_vrt),
            "dem_vrt": str(self.dem_vrt),
            "working_files": [str(p) for p in self.working_files],
            "crs_epsg": self.crs_epsg,
            "bounds": self.bounds.as_dict(),
            "zoom": self.zoom,
            "suggested_zoom": self.suggested_zoom,
            "resolution_m": self.resolution_m,
            "elevation": self.elevation.to_dict() if self.elevation else None,
            "fixes": dict(self.fixes),
            "warnings": list(self.warnings),
            "files": [info.to_dict() for info in self.files],
            "lidar_files": [info.to_dict() for info in self.lidar_files],
            "lidar_rasters": [result.to_dict() for result in self.lidar_rasters],
        }

    def to_stage_result(self) -> StageResult:
        return StageResult(
            stage=STAGE_NAME,
            ok=True,
            message=f"prepared {self.name}: {len(self.files)} raster(s), zoom {self.zoom}",
            data=self.to_dict(),
        )


def prepare_dataset(
    source_dir: Path | str,
    work_dir: Path | str,
    *,
    name: str | None = None,
    epsg: int | None = None,
    nodata_value: float | None = None,
    feet_to_metres: bool = False,
    zoom: int | None = None,
    lidar_options: LidarOptions | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> PrepareResult:
    """Run the full preparation (rasters and/or LiDAR) into work_dir/dem/ + dataset.json."""
    source = Path(source_dir).resolve()
    work = Path(work_dir).resolve()
    dataset_name = validate_dataset_name(name if name is not None else source.name)

    def checkpoint(step: int, total: int, message: str) -> None:
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        emit_progress(progress, STAGE_NAME, step, total, message)

    checkpoint(0, 6, "inspecting source files")
    raster_paths = discover_rasters(source)
    lidar_paths = discover_lidar(source)
    if not raster_paths and not lidar_paths:
        raise GeoError(
            f"no raster files (.tif/.tiff/.img) or LiDAR files (.las/.laz) found in {source}"
        )
    raster_inspection = inspect_source(source, compute_stats=False) if raster_paths else None
    lidar_infos = tuple(inspect_las(path) for path in lidar_paths)
    crs_items: list[tuple[Path, bool, int | None]] = []
    if raster_inspection is not None:
        crs_items.extend((f.path, f.crs_present, f.epsg) for f in raster_inspection.files)
    crs_items.extend((info.path, info.crs_present, info.epsg) for info in lidar_infos)
    dataset_crs = resolve_crs(crs_items, source, epsg)
    dem_dir = reset_dem_dir(work)
    fixed_dir = dem_dir / "fixed"

    lidar_rasters: tuple[RasterizeResult, ...] = ()
    if lidar_infos:
        options = lidar_options if lidar_options is not None else LidarOptions()
        lidar_rasters = tuple(
            rasterize_lidar_files(
                lidar_infos,
                dem_dir / LIDAR_DIRNAME,
                options,
                epsg_override=epsg,
                progress=progress,
                cancel_token=cancel_token,
            )
        )
        combined = [*(f.path for f in raster_inspection.files)] if raster_inspection else []
        combined.extend(result.path for result in lidar_rasters)
        raster_inspection = inspect_rasters(combined, source_dir=source, compute_stats=False)
    assert raster_inspection is not None
    inspection: DatasetInspection = raster_inspection

    checkpoint(1, 6, "preparing working copies")
    working_files: list[Path] = []
    fixes = {"projection": 0, "flip": 0, "nodata": 0}
    warnings: list[str] = []
    for index, info in enumerate(inspection.files, start=1):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        working, applied = prepare_working_file(
            info, index, fixed_dir, epsg_override=epsg, nodata_value=nodata_value
        )
        working_files.append(working)
        for item in applied:
            fixes[item] = fixes.get(item, 0) + 1
        if nodata_value is None and nodata_issue(info) is not None:
            warnings.append(
                f"{info.path.name}: NoData is {nodata_issue(info)}; VRT falls back to 'nan'"
            )

    checkpoint(2, 6, "building source VRT")
    org_vrt = build_source_vrt(dem_dir / ORG_VRT_NAME, working_files, manual_nodata=nodata_value)

    checkpoint(3, 6, "warping to EPSG:3857")
    dem_vrt = warp_to_mercator(org_vrt, dem_dir / DEM_VRT_NAME, dst_epsg=WEB_MERCATOR_EPSG)

    checkpoint(4, 6, "computing bounds, zoom and elevation stats")
    bounds = wgs84_bounds_from_raster(dem_vrt)
    elevation = dataset_elevation_range(working_files, feet_to_metres=feet_to_metres)
    resolution_m, suggested_zoom = warped_resolution_and_zoom(dem_vrt, bounds)
    chosen_zoom = suggested_zoom if zoom is None else int(zoom)
    if not 0 <= chosen_zoom <= 22:
        raise GeoError(f"zoom must be within 0..22, got {chosen_zoom}")

    result = PrepareResult(
        name=dataset_name,
        source_dir=source,
        work_dir=work,
        dem_dir=dem_dir,
        org_vrt=org_vrt,
        dem_vrt=dem_vrt,
        dataset_json=dataset_json_path(work),
        working_files=tuple(working_files),
        crs_epsg=dataset_crs,
        bounds=bounds,
        zoom=chosen_zoom,
        suggested_zoom=suggested_zoom,
        resolution_m=resolution_m,
        elevation=elevation,
        fixes=fixes,
        warnings=tuple(warnings),
        files=inspection.files,
        lidar_files=lidar_infos,
        lidar_rasters=lidar_rasters,
    )
    checkpoint(5, 6, "writing dataset.json")
    write_json_atomic(result.dataset_json, result.to_dict())
    checkpoint(6, 6, "prepare complete")
    logger.info(
        "prepared %s: %d rasters, zoom %d, bounds %s",
        dataset_name,
        len(working_files),
        chosen_zoom,
        bounds.format_bounds_txt(),
    )
    return result
