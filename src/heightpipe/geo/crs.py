"""CRS helpers: read/assign projections on working copies and transform coordinates."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from heightpipe.core.errors import GeoError, MissingCRSError
from heightpipe.geo.gdal_env import get_gdal, get_osr


def _make_srs(epsg: int | None = None, wkt: str | None = None):
    osr = get_osr()
    srs = osr.SpatialReference()
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if wkt is not None:
        try:
            srs.ImportFromWkt(wkt)
        except RuntimeError as exc:
            raise GeoError(f"invalid WKT projection string: {wkt[:60]!r}...") from exc
    elif epsg is not None:
        try:
            srs.ImportFromEPSG(int(epsg))
        except RuntimeError as exc:
            raise GeoError(f"unknown EPSG code: {epsg}") from exc
    return srs


def wkt_for_epsg(epsg: int) -> str:
    """Return WKT for an EPSG code."""
    return _make_srs(epsg=epsg).ExportToWkt()


def epsg_from_wkt(wkt: str | None) -> int | None:
    """Resolve the EPSG code for a WKT string, or None if it cannot be identified."""
    if not wkt or not wkt.strip():
        return None
    osr = get_osr()
    srs = osr.SpatialReference()
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    try:
        srs.ImportFromWkt(wkt)
        srs.AutoIdentifyEPSG()
    except RuntimeError:
        return None
    candidates = [srs.GetAuthorityCode(None)]
    if srs.IsProjected():
        candidates.append(srs.GetAuthorityCode("PROJCS"))
    if srs.IsGeographic():
        candidates.append(srs.GetAuthorityCode("GEOGCS"))
    for code in candidates:
        if code:
            try:
                return int(code)
            except ValueError:
                continue
    return None


def raster_crs(path: Path | str) -> tuple[bool, int | None, str | None]:
    """Return (crs_present, epsg, wkt) for a raster path."""
    gdal = get_gdal()
    source = Path(path)
    try:
        ds = gdal.Open(str(source), gdal.GA_ReadOnly)
    except RuntimeError as exc:
        raise GeoError(f"cannot open raster {source}: {exc}") from exc
    if ds is None:
        raise GeoError(f"cannot open raster {source}: GDAL returned no dataset")
    try:
        wkt = ds.GetProjectionRef() or ds.GetProjection()
        present = bool(wkt and wkt.strip())
        return present, (epsg_from_wkt(wkt) if present else None), (wkt or None)
    finally:
        ds = None


def copy_to_working_file(src: Path | str, dst: Path | str) -> Path:
    """Copy src to dst atomically; refuses to overwrite the source path."""
    source, target = Path(src), Path(dst)
    if source.resolve() == target.resolve():
        raise GeoError(
            f"refusing to modify the source raster in place: {source}; use a working copy"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.copying")
    try:
        shutil.copy2(source, tmp)
        os.replace(tmp, target)
    except OSError as exc:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise GeoError(f"cannot copy raster {source} to {target}: {exc}") from exc
    return target


def set_projection(src: Path | str, dst: Path | str, epsg: int) -> Path:
    """Write a copy of src at dst with its projection set to EPSG; src is never modified."""
    wkt = wkt_for_epsg(epsg)
    target = copy_to_working_file(src, dst)
    gdal = get_gdal()
    try:
        ds = gdal.Open(str(target), gdal.GA_Update)
        if ds is None:
            raise GeoError(f"cannot open working copy {target} for update")
        ds.SetProjection(wkt)
        ds.FlushCache()
        ds = None
    except RuntimeError as exc:
        raise GeoError(f"failed to set projection EPSG:{epsg} on copy {target}: {exc}") from exc
    return target


def set_projection_vrt(src: Path | str, dst: Path | str, epsg: int) -> Path:
    """Write a tiny VRT wrapper at dst that assigns EPSG without copying raster pixels."""
    source, target = Path(src), Path(dst)
    if source.resolve() == target.resolve():
        raise GeoError(
            f"refusing to modify the source raster in place: {source}; use a working copy"
        )
    wkt = wkt_for_epsg(epsg)
    gdal = get_gdal()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.stem}.proj-vrt.vrt")
    try:
        options = gdal.TranslateOptions(format="VRT", outputSRS=wkt)
        ds = gdal.Translate(str(tmp), str(source), options=options)
        if ds is None:
            raise GeoError(f"failed to create projection VRT {target} for {source}")
        ds.FlushCache()
        ds = None
        os.replace(tmp, target)
    except RuntimeError as exc:
        tmp.unlink(missing_ok=True)
        raise GeoError(
            f"failed to assign EPSG:{epsg} via VRT for {source} ({target}): {exc}"
        ) from exc
    return target


def transform_point(x: float, y: float, src_epsg: int, dst_epsg: int = 4326) -> tuple[float, float]:
    """Transform a single map coordinate between two EPSG codes (GIS x/y axis order)."""
    osr = get_osr()
    src = _make_srs(epsg=src_epsg)
    dst = _make_srs(epsg=dst_epsg)
    transform = osr.CoordinateTransformation(src, dst)
    if transform is None:
        raise GeoError(f"cannot transform coordinates from EPSG:{src_epsg} to EPSG:{dst_epsg}")
    tx, ty, *_ = transform.TransformPoint(float(x), float(y))
    return float(tx), float(ty)


def transform_bounds(
    min_x: float,
    min_y: float,
    max_x: float,
    max_y: float,
    src_epsg: int,
    dst_epsg: int = 4326,
) -> tuple[float, float, float, float]:
    """Transform an axis-aligned bounds rectangle, densifying edges for curved projections."""
    osr = get_osr()
    src = _make_srs(epsg=src_epsg)
    dst = _make_srs(epsg=dst_epsg)
    transform = osr.CoordinateTransformation(src, dst)
    if transform is None:
        raise GeoError(f"cannot transform bounds from EPSG:{src_epsg} to EPSG:{dst_epsg}")
    steps = 21
    xs: list[float] = []
    ys: list[float] = []
    for i in range(steps + 1):
        t = i / steps
        edge_points = [
            (min_x + (max_x - min_x) * t, min_y),
            (min_x + (max_x - min_x) * t, max_y),
            (min_x, min_y + (max_y - min_y) * t),
            (max_x, min_y + (max_y - min_y) * t),
        ]
        for px, py in edge_points:
            tx, ty, *_ = transform.TransformPoint(px, py)
            xs.append(tx)
            ys.append(ty)
    return min(xs), min(ys), max(xs), max(ys)


def require_epsg(epsg: int | None, path: Path | str) -> int:
    """Return epsg or raise MissingCRSError with an actionable message for path."""
    if epsg is None:
        raise MissingCRSError(
            f"no CRS found in {path} — set the EPSG in the inspect step or with "
            "set_projection on a working copy"
        )
    return epsg
