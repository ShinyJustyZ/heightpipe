"""Warp the source VRT into web-mercator (EPSG:3857) as a VRT or GeoTIFF."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from heightpipe.config.defaults import WEB_MERCATOR_EPSG
from heightpipe.core.errors import GeoError
from heightpipe.geo.gdal_env import get_gdal


def warp_to_mercator(
    src_vrt: Path | str,
    out_path: Path | str,
    *,
    dst_epsg: int = WEB_MERCATOR_EPSG,
    target_resolution: float | None = None,
    resampling: str | None = None,
    creation_options: Sequence[str] | None = None,
) -> Path:
    """Warp src_vrt to dst_epsg; format is VRT for .vrt outputs, else GeoTIFF."""
    source = Path(src_vrt)
    target = Path(out_path)
    suffix = target.suffix.lower()
    if suffix not in (".vrt", ".tif", ".tiff"):
        raise ValueError(f"warp output must be .vrt or .tif/.tiff, got {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    is_vrt = suffix == ".vrt"
    tmp = target.with_name(f".{target.stem}.warp{suffix}")
    gdal = get_gdal()
    kwargs: dict = {"dstSRS": f"EPSG:{dst_epsg}", "format": "VRT" if is_vrt else "GTiff"}
    if target_resolution is not None:
        if target_resolution <= 0:
            raise ValueError(f"target_resolution must be positive, got {target_resolution}")
        kwargs["xRes"] = float(target_resolution)
        kwargs["yRes"] = float(target_resolution)
    if resampling is not None:
        kwargs["resampleAlg"] = resampling
    if creation_options:
        kwargs["creationOptions"] = list(creation_options)
    try:
        options = gdal.WarpOptions(**kwargs)
        result = gdal.Warp(str(tmp), str(source), options=options)
        if result is None:
            raise GeoError(f"gdal.Warp failed for {source} -> {target}")
        result.FlushCache()
        result = None
        os.replace(tmp, target)
    except RuntimeError as exc:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise GeoError(f"failed to warp {source} to EPSG:{dst_epsg} ({target}): {exc}") from exc
    return target
