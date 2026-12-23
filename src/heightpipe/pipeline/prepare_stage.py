"""Prepare stage: inspect sources, fix working copies, build VRTs, compute bounds/zoom/stats."""

from __future__ import annotations

import logging
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from heightpipe.config.defaults import WEB_MERCATOR_EPSG
from heightpipe.core.errors import GeoError, MissingCRSError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress
from heightpipe.core.models import Bounds, StageResult
from heightpipe.core.paths import dataset_json_path, validate_dataset_name
from heightpipe.geo.crs import require_epsg, set_projection
from heightpipe.geo.fix_flip import fix_flip
from heightpipe.geo.footprint import wgs84_bounds_from_raster
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.inspect import DatasetInspection, RasterInfo, inspect_source
from heightpipe.geo.nodata import nodata_issue, set_nodata
from heightpipe.geo.stats import ElevationRange, dataset_elevation_range
from heightpipe.geo.vrt import build_source_vrt
from heightpipe.geo.warp import warp_to_mercator
from heightpipe.geo.zoom import suggest_zoom
from heightpipe.util.atomic import atomic_write_text
from heightpipe.util.jsonio import write_json_atomic

logger = logging.getLogger(__name__)

DEM_DIRNAME = "dem"
ORG_VRT_NAME = "org_source.vrt"
DEM_VRT_NAME = "source_3857.vrt"
WORK_MARKER = ".heightpipe_work"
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
        }

    def to_stage_result(self) -> StageResult:
        return StageResult(
            stage=STAGE_NAME,
            ok=True,
            message=f"prepared {self.name}: {len(self.files)} raster(s), zoom {self.zoom}",
            data=self.to_dict(),
        )


def _reset_dem_dir(work_dir: Path) -> Path:
    """Create a clean work_dir/dem; refuse to clear a non-HeightPipe folder."""
    dem_dir = work_dir / DEM_DIRNAME
    if dem_dir.exists():
        if not dem_dir.is_dir():
            raise GeoError(f"work path {dem_dir} exists and is not a folder; choose another --work")
        entries = list(dem_dir.iterdir())
        if entries and not (dem_dir / WORK_MARKER).is_file():
            raise GeoError(
                f"refusing to clear existing folder {dem_dir} that was not created by HeightPipe; "
                "choose a different --work directory"
            )
        shutil.rmtree(dem_dir)
    dem_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(dem_dir / WORK_MARKER, "created by heightpipe prepare\n")
    return dem_dir


def _resolve_crs(inspection: DatasetInspection, root: Path, epsg_override: int | None) -> int:
    if epsg_override is not None and epsg_override <= 0:
        raise GeoError(f"invalid EPSG override: {epsg_override}")
    missing = [f.path for f in inspection.files if not f.crs_present or f.epsg is None]
    if missing and epsg_override is None:
        first = missing[0]
        raise MissingCRSError(
            f"no CRS found in {first} — set the EPSG with --epsg "
            f"(assigned to working copies only); "
            f"{len(missing)} of {len(inspection.files)} raster(s) in {root} lack a usable CRS"
        )
    if epsg_override is None:
        require_epsg(inspection.common_epsg, root)
        assert inspection.common_epsg is not None
        return inspection.common_epsg
    known = {f.epsg for f in inspection.files if f.crs_present and f.epsg is not None}
    conflicting = known - {epsg_override}
    if conflicting:
        raise GeoError(
            f"source rasters in {root} have CRS EPSG:{sorted(conflicting)} which conflicts with "
            f"the requested EPSG:{epsg_override}; all rasters in one folder must share one CRS"
        )
    return int(epsg_override)


def _prepare_working_file(
    info: RasterInfo,
    index: int,
    fixed_dir: Path,
    *,
    epsg_override: int | None,
    nodata_value: float | None,
) -> tuple[Path, list[str]]:
    """Return (raster to use in the VRT, list of fixes applied to a working copy)."""
    need_proj = (not info.crs_present) or (info.epsg is None)
    need_flip = info.flipped
    current_nodata = info.nodata
    need_nodata = nodata_value is not None and (
        current_nodata is None or not math.isclose(float(current_nodata), float(nodata_value))
    )
    if not (need_proj or need_flip or need_nodata):
        return info.path, []
    fixed_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{index:04d}_{info.path.stem}"
    current = info.path
    created: list[Path] = []
    fixes: list[str] = []
    try:
        if need_proj:
            assert epsg_override is not None
            current = set_projection(
                current, fixed_dir / f"{stem}_proj{info.path.suffix}", epsg_override
            )
            created.append(current)
            fixes.append("projection")
        if need_flip:
            current = fix_flip(current, fixed_dir / f"{stem}_northup.tif")
            created.append(current)
            fixes.append("flip")
        if need_nodata:
            assert nodata_value is not None
            current = set_nodata(current, fixed_dir / f"{stem}_nd{current.suffix}", nodata_value)
            created.append(current)
            fixes.append("nodata")
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
    final = current
    for path in created:
        if path != final:
            path.unlink(missing_ok=True)
    return final, fixes


def _warped_resolution_and_zoom(dem_vrt: Path, bounds: Bounds) -> tuple[float, int]:
    gdal = get_gdal()
    ds = gdal.Open(str(dem_vrt), gdal.GA_ReadOnly)
    if ds is None:
        raise GeoError(f"cannot open warped VRT {dem_vrt}")
    try:
        gt = ds.GetGeoTransform(can_return_null=True)
        if gt is None:
            raise GeoError(f"warped VRT {dem_vrt} has no geotransform")
        warped_px = (abs(float(gt[1])) + abs(float(gt[5]))) / 2.0
    finally:
        ds = None
    center_lat = (bounds.min_z + bounds.max_z) / 2.0
    resolution_m = warped_px * math.cos(math.radians(center_lat))
    return resolution_m, suggest_zoom(resolution_m, center_lat)


def prepare_dataset(
    source_dir: Path | str,
    work_dir: Path | str,
    *,
    name: str | None = None,
    epsg: int | None = None,
    nodata_value: float | None = None,
    feet_to_metres: bool = False,
    zoom: int | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> PrepareResult:
    """Run the full Stage 1 preparation and write work_dir/dem/ + work_dir/dataset.json."""
    source = Path(source_dir).resolve()
    work = Path(work_dir).resolve()
    dataset_name = validate_dataset_name(name if name is not None else source.name)

    def checkpoint(step: int, total: int, message: str) -> None:
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        emit_progress(progress, STAGE_NAME, step, total, message)

    checkpoint(0, 6, "inspecting source rasters")
    inspection = inspect_source(source, compute_stats=False)
    dataset_crs = _resolve_crs(inspection, source, epsg)
    dem_dir = _reset_dem_dir(work)
    fixed_dir = dem_dir / "fixed"

    checkpoint(1, 6, "preparing working copies")
    working_files: list[Path] = []
    fixes = {"projection": 0, "flip": 0, "nodata": 0}
    warnings: list[str] = []
    for index, info in enumerate(inspection.files, start=1):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        working, applied = _prepare_working_file(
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
    resolution_m, suggested_zoom = _warped_resolution_and_zoom(dem_vrt, bounds)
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
