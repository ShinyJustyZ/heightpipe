"""Reuse a matching prepared DEM (dataset.json + VRTs) when resuming a run."""

from __future__ import annotations

import dataclasses
import logging
from pathlib import Path
from typing import Any

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.models import Bounds
from heightpipe.core.paths import dataset_json_path
from heightpipe.geo.inspect import RasterInfo, discover_rasters
from heightpipe.geo.stats import ElevationRange
from heightpipe.lidar.discover import LidarInfo, discover_lidar
from heightpipe.lidar.grid import GridSpec, RasterizeResult
from heightpipe.lidar.options import LidarOptions
from heightpipe.pipeline.prepare_helpers import build_prepare_signature
from heightpipe.pipeline.prepare_stage import PrepareResult
from heightpipe.util.jsonio import read_json

logger = logging.getLogger(__name__)


def _raster_info(data: dict[str, Any]) -> RasterInfo:
    extent = data.get("extent", (0.0, 0.0, 0.0, 0.0))
    return RasterInfo(
        path=Path(str(data["path"])),
        driver=str(data["driver"]),
        width=int(data["width"]),
        height=int(data["height"]),
        bands=int(data["bands"]),
        dtype=str(data["dtype"]),
        crs_present=bool(data["crs_present"]),
        epsg=int(data["epsg"]) if data.get("epsg") is not None else None,
        pixel_size_x=float(data["pixel_size_x"]),
        pixel_size_y=float(data["pixel_size_y"]),
        flipped=bool(data["flipped"]),
        nodata=float(data["nodata"]) if data.get("nodata") is not None else None,
        min_value=float(data["min_value"]) if data.get("min_value") is not None else None,
        max_value=float(data["max_value"]) if data.get("max_value") is not None else None,
        extent=tuple(float(v) for v in extent),  # type: ignore[arg-type]
    )


def _lidar_info(data: dict[str, Any]) -> LidarInfo:
    return LidarInfo(
        path=Path(str(data["path"])),
        point_count=int(data["point_count"]),
        min_x=float(data["min_x"]),
        min_y=float(data["min_y"]),
        min_z=float(data["min_z"]),
        max_x=float(data["max_x"]),
        max_y=float(data["max_y"]),
        max_z=float(data["max_z"]),
        epsg=int(data["epsg"]) if data.get("epsg") is not None else None,
        crs_present=bool(data["crs_present"]),
        wkt=None,
        point_format=int(data.get("point_format", 0)),
        version=str(data.get("version", "")),
        file_size=int(data.get("file_size", 0)),
    )


def _rasterize_result(data: dict[str, Any]) -> RasterizeResult:
    spec_data = data["spec"]
    spec = GridSpec(
        origin_x=float(spec_data["origin_x"]),
        origin_y=float(spec_data["origin_y"]),
        grid_step=float(spec_data["grid_step"]),
        width=int(spec_data["width"]),
        height=int(spec_data["height"]),
    )
    return RasterizeResult(
        path=Path(str(data["path"])),
        spec=spec,
        nodata=float(data["nodata"]),
        cell_stat=str(data["cell_stat"]),
        point_count=int(data["point_count"]),
        filled_cells=int(data["filled_cells"]),
        min_z=float(data["min_z"]) if data.get("min_z") is not None else None,
        max_z=float(data["max_z"]) if data.get("max_z") is not None else None,
    )


def prepare_result_from_dict(data: dict[str, Any]) -> PrepareResult:
    """Rebuild a PrepareResult from a dataset.json payload."""
    bounds_data = data["bounds"]
    bounds = Bounds(
        min_x=float(bounds_data["min_x"]),
        min_z=float(bounds_data["min_z"]),
        max_x=float(bounds_data["max_x"]),
        max_z=float(bounds_data["max_z"]),
    )
    elevation_data = data.get("elevation")
    elevation = (
        ElevationRange(int(elevation_data["min_value"]), int(elevation_data["max_value"]))
        if isinstance(elevation_data, dict)
        else None
    )
    signature = data.get("resume_signature")
    return PrepareResult(
        name=str(data["name"]),
        source_dir=Path(str(data["source_dir"])),
        work_dir=Path(str(data["work_dir"])),
        dem_dir=Path(str(data["dem_dir"])),
        org_vrt=Path(str(data["org_vrt"])),
        dem_vrt=Path(str(data["dem_vrt"])),
        dataset_json=Path(str(data.get("dataset_json", "")))
        if data.get("dataset_json")
        else Path(""),
        working_files=tuple(Path(str(p)) for p in data.get("working_files", [])),
        crs_epsg=int(data["crs_epsg"]),
        bounds=bounds,
        zoom=int(data["zoom"]),
        suggested_zoom=int(data["suggested_zoom"]),
        resolution_m=float(data["resolution_m"]),
        elevation=elevation,
        fixes={str(k): int(v) for k, v in dict(data.get("fixes", {})).items()},
        warnings=tuple(str(w) for w in data.get("warnings", [])),
        files=tuple(_raster_info(item) for item in data.get("files", [])),
        lidar_files=tuple(_lidar_info(item) for item in data.get("lidar_files", [])),
        lidar_rasters=tuple(_rasterize_result(item) for item in data.get("lidar_rasters", [])),
        resume_signature=dict(signature) if isinstance(signature, dict) else None,
    )


def load_prepared_for_resume(
    work_dir: Path | str,
    source_dir: Path | str,
    *,
    epsg: int | None = None,
    nodata_value: float | None = None,
    feet_to_metres: bool = False,
    zoom: int | None = None,
    lidar_options: LidarOptions | None = None,
) -> PrepareResult | None:
    """Return the existing prepared result when source, settings, zoom and VRTs still match."""
    work = Path(work_dir)
    dataset_json = dataset_json_path(work)
    if not dataset_json.is_file():
        return None
    try:
        data = read_json(dataset_json)
    except HeightPipeError as exc:
        logger.info("resume: cannot read %s (%s); preparing again", dataset_json, exc)
        return None
    if not isinstance(data, dict) or not isinstance(data.get("resume_signature"), dict):
        return None
    try:
        raster_paths = discover_rasters(source_dir)
        lidar_paths = discover_lidar(source_dir)
    except HeightPipeError as exc:
        logger.info("resume: cannot inspect source %s (%s); preparing again", source_dir, exc)
        return None
    expected = build_prepare_signature(
        source_dir,
        source_files=[*raster_paths, *lidar_paths],
        epsg=epsg,
        nodata_value=nodata_value,
        feet_to_metres=feet_to_metres,
        zoom=zoom,
        lidar_options=lidar_options,
        has_lidar=bool(lidar_paths),
    )
    if data.get("resume_signature") != expected:
        logger.info("resume: source/settings/zoom changed; preparing again")
        return None
    try:
        result = prepare_result_from_dict(data)
    except (KeyError, TypeError, ValueError) as exc:
        logger.info("resume: ignoring malformed %s (%s); preparing again", dataset_json, exc)
        return None
    if not result.dem_vrt.is_file() or not result.org_vrt.is_file():
        logger.info("resume: prepared VRTs are missing; preparing again")
        return None
    if not result.dataset_json.is_file():
        result = dataclasses.replace(result, dataset_json=dataset_json)
    return result
