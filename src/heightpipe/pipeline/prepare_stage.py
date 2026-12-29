"""Prepare stage: inspect sources, fix working copies, build VRTs, compute bounds/zoom/stats."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import WEB_MERCATOR_EPSG
from heightpipe.core.errors import GeoError
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.core.models import Bounds, ProgressEvent, StageResult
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
from heightpipe.geo.stats_cache import RasterStatsCache
from heightpipe.geo.vrt import build_source_vrt
from heightpipe.geo.warp import warp_to_mercator
from heightpipe.lidar.discover import LidarInfo, discover_lidar, inspect_las
from heightpipe.lidar.options import LidarOptions
from heightpipe.lidar.rasterize import RasterizeResult, rasterize_lidar_files
from heightpipe.pipeline.prepare_helpers import (
    build_prepare_signature,
    prepare_working_file,
    reset_dem_dir,
    resolve_crs,
    stats_cache_key,
    warped_resolution_and_zoom,
)
from heightpipe.pipeline.progress_tracker import WeightedProgress
from heightpipe.util.jsonio import write_json_atomic

logger = logging.getLogger(__name__)

LIDAR_DIRNAME = "lidar"
ORG_VRT_NAME = "org_source.vrt"
DEM_VRT_NAME = "source_3857.vrt"
STAGE_NAME = "prepare"
LIDAR_RASTERIZE_WEIGHT = 3
SUMMARY_LIMIT = 20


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
    resume_signature: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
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
        if self.resume_signature is not None:
            data["resume_signature"] = dict(self.resume_signature)
        return data

    def to_summary_dict(self, limit: int = SUMMARY_LIMIT) -> dict[str, Any]:
        """Lightweight payload summary: counts + first N items + dataset.json path."""
        return {
            "name": self.name,
            "source_dir": str(self.source_dir),
            "work_dir": str(self.work_dir),
            "dem_dir": str(self.dem_dir),
            "org_vrt": str(self.org_vrt),
            "dem_vrt": str(self.dem_vrt),
            "dataset_json": str(self.dataset_json),
            "crs_epsg": self.crs_epsg,
            "bounds": self.bounds.as_dict(),
            "zoom": self.zoom,
            "suggested_zoom": self.suggested_zoom,
            "resolution_m": self.resolution_m,
            "elevation": self.elevation.to_dict() if self.elevation else None,
            "fixes": dict(self.fixes),
            "warnings": list(self.warnings[:limit]),
            "warnings_total": len(self.warnings),
            "files": [info.to_dict() for info in self.files[:limit]],
            "files_total": len(self.files),
            "lidar_files": [info.to_dict() for info in self.lidar_files[:limit]],
            "lidar_files_total": len(self.lidar_files),
            "lidar_rasters": [item.to_dict() for item in self.lidar_rasters[:limit]],
            "lidar_rasters_total": len(self.lidar_rasters),
            "working_files": [str(path) for path in self.working_files[:limit]],
            "working_files_total": len(self.working_files),
            "summary_truncated": any(
                len(items) > limit
                for items in (self.warnings, self.files, self.lidar_files, self.lidar_rasters)
            ),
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
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    raster_paths = discover_rasters(source)
    lidar_paths = discover_lidar(source)
    if not raster_paths and not lidar_paths:
        raise GeoError(
            f"no raster files (.tif/.tiff/.img) or LiDAR files (.las/.laz) found in {source}"
        )
    raster_n, lidar_n = len(raster_paths), len(lidar_paths)
    total_files = raster_n + lidar_n
    total_units = (
        total_files
        + lidar_n * LIDAR_RASTERIZE_WEIGHT
        + (total_files if lidar_n else 0)
        + total_files * 2
        + 4
    )
    prog = WeightedProgress(progress, cancel_token, STAGE_NAME, total_units)
    prog.emit("inspecting source files")

    def _inspect_bridge(base_units: int, per_file: int = 1) -> ProgressCallback:
        def on_event(event: ProgressEvent) -> None:
            prog.set_done(base_units + event.done * per_file, event.message)

        return on_event

    raster_inspection: DatasetInspection | None = None
    if raster_paths:
        base = prog.done
        raster_inspection = inspect_source(
            source,
            compute_stats=False,
            progress=_inspect_bridge(base),
            cancel_token=cancel_token,
            stage="inspect",
        )
        prog.set_done(base + raster_n, f"inspected {raster_n} raster file(s)")

    lidar_infos_list: list[LidarInfo] = []
    for path in lidar_paths:
        prog.emit(f"inspecting {path.name}")
        lidar_infos_list.append(inspect_las(path))
        prog.advance(1, f"inspected {path.name}")
    lidar_infos = tuple(lidar_infos_list)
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
        lidar_base = prog.done

        def _on_lidar(event: ProgressEvent) -> None:
            if event.stage == "lidar":
                prog.set_done(lidar_base + event.done * LIDAR_RASTERIZE_WEIGHT, event.message)
            if progress is not None:
                progress(event)

        lidar_rasters = tuple(
            rasterize_lidar_files(
                lidar_infos,
                dem_dir / LIDAR_DIRNAME,
                options,
                epsg_override=epsg,
                progress=_on_lidar,
                cancel_token=cancel_token,
            )
        )
        prog.set_done(lidar_base + lidar_n * LIDAR_RASTERIZE_WEIGHT, "LiDAR rasterisation done")
        combined = [*(f.path for f in raster_inspection.files)] if raster_inspection else []
        combined.extend(result.path for result in lidar_rasters)
        base = prog.done
        raster_inspection = inspect_rasters(
            combined,
            source_dir=source,
            compute_stats=False,
            progress=_inspect_bridge(base),
            cancel_token=cancel_token,
            stage="inspect",
        )
        prog.set_done(base + len(combined), f"inspected {len(combined)} raster file(s)")
    assert raster_inspection is not None
    inspection: DatasetInspection = raster_inspection

    prog.emit("preparing working copies")
    working_files: list[Path] = []
    cache_keys: list[str] = []
    fixes = {"projection": 0, "flip": 0, "nodata": 0}
    warnings: list[str] = []
    total_work = len(inspection.files)
    for index, info in enumerate(inspection.files, start=1):
        prog.emit(f"working copy {index}/{total_work}: {info.path.name}")
        working, applied = prepare_working_file(
            info, index, fixed_dir, epsg_override=epsg, nodata_value=nodata_value
        )
        working_files.append(working)
        cache_keys.append(stats_cache_key(info, applied, nodata_value))
        for item in applied:
            fixes[item] = fixes.get(item, 0) + 1
        if nodata_value is None and nodata_issue(info) is not None:
            warnings.append(
                f"{info.path.name}: NoData is {nodata_issue(info)}; VRT falls back to 'nan'"
            )
        prog.advance(1, f"prepared {info.path.name}")

    prog.emit("building source VRT")
    org_vrt = build_source_vrt(dem_dir / ORG_VRT_NAME, working_files, manual_nodata=nodata_value)
    prog.advance(1, "source VRT ready")

    prog.emit("warping to EPSG:3857")
    dem_vrt = warp_to_mercator(org_vrt, dem_dir / DEM_VRT_NAME, dst_epsg=WEB_MERCATOR_EPSG)
    prog.advance(1, "warped to EPSG:3857")

    prog.emit("computing bounds, zoom and elevation stats")
    bounds = wgs84_bounds_from_raster(dem_vrt)
    stats_base = prog.done

    def _on_stats(event: ProgressEvent) -> None:
        prog.set_done(stats_base + event.done, event.message)

    stats_cache = RasterStatsCache.load(work)
    try:
        elevation = dataset_elevation_range(
            working_files,
            feet_to_metres=feet_to_metres,
            progress=_on_stats,
            cancel_token=cancel_token,
            stage=STAGE_NAME,
            cache=stats_cache,
            cache_keys=cache_keys,
        )
    finally:
        stats_cache.save()
    resolution_m, suggested_zoom = warped_resolution_and_zoom(dem_vrt, bounds)
    chosen_zoom = suggested_zoom if zoom is None else int(zoom)
    if not 0 <= chosen_zoom <= 22:
        raise GeoError(f"zoom must be within 0..22, got {chosen_zoom}")
    prog.advance(1, "bounds and zoom ready")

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
        resume_signature=build_prepare_signature(
            source,
            source_files=[*raster_paths, *lidar_paths],
            epsg=epsg,
            nodata_value=nodata_value,
            feet_to_metres=feet_to_metres,
            zoom=zoom,
            lidar_options=lidar_options,
            has_lidar=bool(lidar_infos),
        ),
    )
    prog.emit("writing dataset.json")
    write_json_atomic(result.dataset_json, result.to_dict())
    prog.advance(1, "prepare complete")
    logger.info(
        "prepared %s: %d rasters, zoom %d, bounds %s",
        dataset_name,
        len(working_files),
        chosen_zoom,
        bounds.format_bounds_txt(),
    )
    return result
