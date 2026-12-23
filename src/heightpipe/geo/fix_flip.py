"""Detect and correct vertically flipped rasters (positive north-south pixel size)."""

from __future__ import annotations

import os
from pathlib import Path

from heightpipe.core.errors import GeoError
from heightpipe.geo.crs import copy_to_working_file
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.inspect import RasterInfo


def needs_flip(info: RasterInfo) -> bool:
    """True when the raster's N-S pixel size is positive (image stored upside-down)."""
    return info.pixel_size_y > 0 or info.flipped


def fix_flip(src: Path | str, dst: Path | str) -> Path:
    """Write a north-up working copy of src at dst; the source raster is never modified."""
    source, target = Path(src), Path(dst)
    if source.resolve() == target.resolve():
        raise GeoError(
            f"refusing to modify the source raster in place: {source}; use a working copy"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.stem}.flip.tif")
    gdal = get_gdal()
    try:
        result = gdal.Warp(str(tmp), str(source), format="GTiff")
        if result is None:
            raise GeoError(f"failed to correct vertical flip for {source}: GDAL returned nothing")
        result.FlushCache()
        result = None
        os.replace(tmp, target)
    except RuntimeError as exc:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise GeoError(f"failed to correct vertical flip for {source}: {exc}") from exc
    return target


def ensure_north_up(src: Path | str, dst: Path | str, *, flipped: bool) -> Path:
    """Return dst as a north-up working copy: flip-warp if needed, otherwise plain copy."""
    if flipped:
        return fix_flip(src, dst)
    return copy_to_working_file(src, dst)
