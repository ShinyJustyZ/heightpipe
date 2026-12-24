"""Prepare-stage helpers: clean work dir, CRS resolution, working-copy fixes, zoom math."""

from __future__ import annotations

import math
import shutil
from collections.abc import Sequence
from pathlib import Path

from heightpipe.core.errors import GeoError, MissingCRSError
from heightpipe.core.models import Bounds
from heightpipe.geo.crs import set_projection
from heightpipe.geo.fix_flip import fix_flip
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.inspect import RasterInfo
from heightpipe.geo.nodata import set_nodata
from heightpipe.geo.zoom import suggest_zoom
from heightpipe.util.atomic import atomic_write_text

DEM_DIRNAME = "dem"
WORK_MARKER = ".heightpipe_work"


def reset_dem_dir(work_dir: Path) -> Path:
    """Create a clean work_dir/dem; refuse to clear a non-HeightPipe folder."""
    dem_dir = work_dir / DEM_DIRNAME
    try:
        if dem_dir.exists():
            if not dem_dir.is_dir():
                raise GeoError(
                    f"work path {dem_dir} exists and is not a folder; choose another --work"
                )
            entries = list(dem_dir.iterdir())
            if entries and not (dem_dir / WORK_MARKER).is_file():
                raise GeoError(
                    f"refusing to clear existing folder {dem_dir} that was not created by "
                    "HeightPipe; choose a different --work directory"
                )
            shutil.rmtree(dem_dir)
        dem_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_text(dem_dir / WORK_MARKER, "created by heightpipe prepare\n")
    except OSError as exc:
        raise GeoError(
            f"cannot prepare working folder {work_dir}: {exc} — check that the output/work "
            "folder exists, is a folder and is writable"
        ) from exc
    return dem_dir


def resolve_crs(
    items: Sequence[tuple[Path, bool, int | None]], root: Path, epsg_override: int | None
) -> int:
    if epsg_override is not None and epsg_override <= 0:
        raise GeoError(f"invalid EPSG override: {epsg_override}")
    missing = [path for path, present, epsg in items if not present or epsg is None]
    if missing and epsg_override is None:
        first = missing[0]
        raise MissingCRSError(
            f"no CRS found in {first} — set the EPSG with --epsg "
            f"(assigned to working copies only); "
            f"{len(missing)} of {len(items)} input file(s) in {root} lack a usable CRS"
        )
    if epsg_override is None:
        codes = sorted({epsg for _, present, epsg in items if present and epsg is not None})
        if not codes:
            raise MissingCRSError(f"no CRS found in inputs under {root} — set the EPSG with --epsg")
        if len(codes) > 1:
            raise GeoError(
                f"source files in {root} have mixed CRS EPSG:{codes}; "
                "all files in one source folder must share one CRS"
            )
        return codes[0]
    known = {epsg for _, present, epsg in items if present and epsg is not None}
    conflicting = known - {epsg_override}
    if conflicting:
        raise GeoError(
            f"source rasters in {root} have CRS EPSG:{sorted(conflicting)} which conflicts with "
            f"the requested EPSG:{epsg_override}; all rasters in one folder must share one CRS"
        )
    return int(epsg_override)


def prepare_working_file(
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


def warped_resolution_and_zoom(dem_vrt: Path, bounds: Bounds) -> tuple[float, int]:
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


__all__ = [
    "DEM_DIRNAME",
    "WORK_MARKER",
    "prepare_working_file",
    "reset_dem_dir",
    "resolve_crs",
    "warped_resolution_and_zoom",
]
