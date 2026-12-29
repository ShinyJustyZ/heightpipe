"""NoData detection and setting NoData values on working copies (never on sources)."""

from __future__ import annotations

import math
import os
from collections.abc import Sequence
from pathlib import Path

from heightpipe.core.errors import GeoError
from heightpipe.geo.crs import copy_to_working_file
from heightpipe.geo.gdal_env import get_gdal
from heightpipe.geo.inspect import RasterInfo


def _is_float_dtype(dtype: str) -> bool:
    return "Float" in dtype


def nodata_issue(info: RasterInfo) -> str | None:
    """Return 'missing' or 'nan_on_integer' when the raster's NoData is unusable, else None."""
    if info.nodata is None:
        return "missing"
    if isinstance(info.nodata, float) and math.isnan(info.nodata):
        if not _is_float_dtype(info.dtype):
            return "nan_on_integer"
        return None
    if not math.isfinite(info.nodata):
        return "non_finite"
    return None


def needs_nodata_fix(info: RasterInfo) -> bool:
    """True when the raster is missing a usable NoData value."""
    return nodata_issue(info) is not None


def set_nodata_vrt(src: Path | str, dst: Path | str, value: float) -> Path:
    """Write a tiny VRT wrapper at dst overriding the NoData value without copying pixels."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"nodata value must be a number, got {value!r}")
    if math.isinf(float(value)):
        raise ValueError(f"nodata value must be finite or NaN, got {value!r}")
    source, target = Path(src), Path(dst)
    if source.resolve() == target.resolve():
        raise GeoError(
            f"refusing to modify the source raster in place: {source}; use a working copy"
        )
    gdal = get_gdal()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.stem}.nodata-vrt.vrt")
    try:
        options = gdal.TranslateOptions(format="VRT", noData=str(float(value)))
        ds = gdal.Translate(str(tmp), str(source), options=options)
        if ds is None:
            raise GeoError(f"failed to create NoData VRT {target} for {source}")
        ds.FlushCache()
        ds = None
        os.replace(tmp, target)
    except RuntimeError as exc:
        tmp.unlink(missing_ok=True)
        raise GeoError(
            f"failed to set NoData={value} via VRT for {source} ({target}): {exc}"
        ) from exc
    return target


def set_nodata(
    src: Path | str,
    dst: Path | str,
    value: float,
    *,
    bands: Sequence[int] | None = None,
) -> Path:
    """Copy src to dst and set the NoData value on the chosen bands (all by default)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"nodata value must be a number, got {value!r}")
    if math.isinf(float(value)):
        raise ValueError(f"nodata value must be finite or NaN, got {value!r}")
    target = copy_to_working_file(src, dst)
    gdal = get_gdal()
    try:
        ds = gdal.Open(str(target), gdal.GA_Update)
        if ds is None:
            raise GeoError(f"cannot open working copy {target} for update")
        indices = list(range(1, ds.RasterCount + 1)) if bands is None else list(bands)
        for index in indices:
            if not 1 <= index <= ds.RasterCount:
                raise GeoError(
                    f"band {index} does not exist in {target} (1..{ds.RasterCount} bands)"
                )
            band = ds.GetRasterBand(index)
            band.SetNoDataValue(float(value))
            band = None
        ds.FlushCache()
        ds = None
    except RuntimeError as exc:
        raise GeoError(f"failed to set NoData={value} on working copy {target}: {exc}") from exc
    return target
