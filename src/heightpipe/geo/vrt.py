"""Build the source virtual raster (VRT) mosaicking the working rasters."""

from __future__ import annotations

import math
import os
from collections.abc import Sequence
from pathlib import Path

from heightpipe.core.errors import GeoError
from heightpipe.geo.gdal_env import get_gdal


def _first_source_nodata(gdal, path: Path) -> float | str:
    ds = gdal.Open(str(path), gdal.GA_ReadOnly)
    if ds is None:
        raise GeoError(f"cannot open source raster {path} when choosing VRT NoData")
    try:
        band = ds.GetRasterBand(1)
        value = band.GetNoDataValue() if band is not None else None
    finally:
        ds = None
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "nan"
    return float(value)


def build_source_vrt(
    out_vrt: Path | str,
    sources: Sequence[Path | str],
    *,
    manual_nodata: float | str | None = None,
) -> Path:
    """Build a bilinear 'highest'-resolution VRT; NoData = manual -> first source -> nan."""
    if not sources:
        raise GeoError("cannot build a VRT without source rasters")
    gdal = get_gdal()
    target = Path(out_vrt)
    target.parent.mkdir(parents=True, exist_ok=True)
    source_paths = [Path(s) for s in sources]
    tmp = target.with_name(f".{target.name}.building")
    try:
        if manual_nodata is not None:
            options = gdal.BuildVRTOptions(
                resolution="highest",
                resampleAlg="bilinear",
                srcNodata=manual_nodata,
                VRTNodata=manual_nodata,
            )
        else:
            nodata = _first_source_nodata(gdal, source_paths[0])
            options = gdal.BuildVRTOptions(
                resolution="highest", resampleAlg="bilinear", VRTNodata=nodata
            )
        ds = gdal.BuildVRT(str(tmp), [str(p) for p in source_paths], options=options)
        if ds is None:
            raise GeoError(f"gdal.BuildVRT failed for {target} (sources: {source_paths[0]} ...)")
        ds.FlushCache()
        ds = None
        os.replace(tmp, target)
    except RuntimeError as exc:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise GeoError(f"failed to build VRT {target}: {exc}") from exc
    return target


def read_vrt_nodata(vrt_path: Path | str) -> float | None:
    """Return the first-band NoData value recorded in a VRT, or None."""
    gdal = get_gdal()
    ds = gdal.Open(str(vrt_path), gdal.GA_ReadOnly)
    if ds is None:
        raise GeoError(f"cannot open VRT {vrt_path}")
    try:
        band = ds.GetRasterBand(1)
        return None if band is None else band.GetNoDataValue()
    finally:
        ds = None
