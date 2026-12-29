"""Discover LAS/LAZ files and read their header metadata (points, bounds, CRS)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from heightpipe.config.defaults import LIDAR_EXTENSIONS
from heightpipe.core.errors import GeoError, LidarError
from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress

logger = logging.getLogger(__name__)

DEFAULT_CHUNK_SIZE = 1_000_000
_LASPY_HINT = (
    "reading LAS/LAZ requires the optional 'laspy' package — install it with "
    '`uv pip install -e ".[lidar]"` (or `pip install laspy lazrs`); '
    "LAZ compression also needs the `lazrs` backend"
)
_LAZ_KEYS = (3072, 2048)  # ProjectedCSTypeGeoKey, GeographicTypeGeoKey


def get_laspy() -> ModuleType:
    """Lazily import laspy or raise LidarError with an install hint."""
    try:
        import laspy
    except ImportError as exc:
        raise LidarError(_LASPY_HINT) from exc
    return laspy


def require_las_path(path: Path | str) -> Path:
    """Return path if it is an existing .las/.laz file, else raise LidarError."""
    source = Path(path)
    if source.suffix.lower() not in LIDAR_EXTENSIONS:
        raise LidarError(f"not a LAS/LAZ file: {source} (expected .las or .laz)")
    if not source.is_file():
        raise LidarError(f"LiDAR file does not exist: {source}")
    return source


@dataclass(frozen=True)
class LidarInfo:
    """Header-level summary of one LAS/LAZ file (no point data is read)."""

    path: Path
    point_count: int
    min_x: float
    min_y: float
    min_z: float
    max_x: float
    max_y: float
    max_z: float
    epsg: int | None
    crs_present: bool
    wkt: str | None
    point_format: int
    version: str
    file_size: int

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """Return (min_x, min_y, max_x, max_y) in the file's CRS units."""
        return self.min_x, self.min_y, self.max_x, self.max_y

    @property
    def center(self) -> tuple[float, float]:
        """Return the XY centre of the file bounds."""
        return (self.min_x + self.max_x) / 2.0, (self.min_y + self.max_y) / 2.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "point_count": self.point_count,
            "min_x": self.min_x,
            "min_y": self.min_y,
            "min_z": self.min_z,
            "max_x": self.max_x,
            "max_y": self.max_y,
            "max_z": self.max_z,
            "extent": list(self.extent),
            "epsg": self.epsg,
            "crs_present": self.crs_present,
            "point_format": self.point_format,
            "version": self.version,
            "file_size": self.file_size,
        }


@dataclass(frozen=True)
class LidarDiscovery:
    """Dataset-level aggregate over all LiDAR files under a source folder."""

    source_dir: Path
    files: tuple[LidarInfo, ...]
    total_points: int
    common_epsg: int | None
    crs_consistent: bool
    has_missing_crs: bool
    extent: tuple[float, float, float, float]
    min_z: float | None
    max_z: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_dir": str(self.source_dir),
            "file_count": len(self.files),
            "total_points": self.total_points,
            "common_epsg": self.common_epsg,
            "crs_consistent": self.crs_consistent,
            "has_missing_crs": self.has_missing_crs,
            "extent": list(self.extent),
            "min_z": self.min_z,
            "max_z": self.max_z,
            "files": [info.to_dict() for info in self.files],
        }


def _epsg_from_wkt(wkt: str) -> int | None:
    try:
        from heightpipe.geo.crs import epsg_from_wkt

        return epsg_from_wkt(wkt)
    except (ImportError, GeoError) as exc:
        logger.debug("cannot resolve EPSG from LAS WKT (GDAL unavailable?): %s", exc)
        return None


def _epsg_from_geokeys(vlr: Any) -> int | None:
    for wanted in _LAZ_KEYS:
        for key in getattr(vlr, "geo_keys", []):
            if getattr(key, "id", None) == wanted and getattr(key, "tiff_tag_location", 0) == 0:
                code = int(getattr(key, "value_offset", 0))
                if 1024 <= code <= 32766:
                    return code
    return None


def _las_crs(header: Any) -> tuple[int | None, str | None, bool]:
    """Return (epsg, wkt, crs_present) from LASF_Projection VLRs/EVLRs."""
    records = list(getattr(header, "vlrs", []))
    evlrs = getattr(header, "evlrs", None)
    if evlrs is not None:
        records.extend(list(evlrs))
    wkt: str | None = None
    epsg: int | None = None
    key_epsg: int | None = None
    for vlr in records:
        if getattr(vlr, "user_id", None) != "LASF_Projection":
            continue
        record_id = getattr(vlr, "record_id", None)
        if record_id == 2112:
            text = getattr(vlr, "string", None)
            if text:
                wkt = wkt or text
                if epsg is None:
                    epsg = _epsg_from_wkt(text)
        elif record_id == 34735 and key_epsg is None:
            key_epsg = _epsg_from_geokeys(vlr)
    if epsg is None:
        epsg = key_epsg
    return epsg, wkt, bool(wkt) or key_epsg is not None


def discover_lidar(source_dir: Path | str) -> list[Path]:
    """Recursively find .las/.laz files under source_dir (sorted, case-insensitive)."""
    root = Path(source_dir)
    if not root.exists():
        raise LidarError(f"LiDAR source folder does not exist: {root}")
    if not root.is_dir():
        raise LidarError(f"LiDAR source path is not a folder: {root}")
    found = [
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in LIDAR_EXTENSIONS
    ]
    return sorted(found, key=lambda p: str(p).lower())


def inspect_las(path: Path | str) -> LidarInfo:
    """Read one LAS/LAZ header and return its metadata without loading points."""
    laspy = get_laspy()
    source = require_las_path(path)
    try:
        with laspy.open(str(source)) as reader:
            header = reader.header
            point_count = int(header.point_count)
            mins = [float(v) for v in header.mins]
            maxs = [float(v) for v in header.maxs]
            epsg, wkt, crs_present = _las_crs(header)
            point_format = int(header.point_format.id)
            version = str(header.version)
    except LidarError:
        raise
    except Exception as exc:  # laspy/lazrs raise several backend-specific errors
        raise LidarError(
            f"cannot read LiDAR header {source}: {exc} — the file may be corrupt or LAZ "
            f"compression support (lazrs) may be missing"
        ) from exc
    return LidarInfo(
        path=source,
        point_count=point_count,
        min_x=mins[0],
        min_y=mins[1],
        min_z=mins[2],
        max_x=maxs[0],
        max_y=maxs[1],
        max_z=maxs[2],
        epsg=epsg,
        crs_present=crs_present,
        wkt=wkt,
        point_format=point_format,
        version=version,
        file_size=source.stat().st_size,
    )


def inspect_lidar_files(
    paths: list[Path] | tuple[Path, ...],
    source_dir: Path,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
    stage: str = "inspect",
) -> LidarDiscovery:
    """Aggregate header metadata for explicit LiDAR paths."""
    if not paths:
        raise LidarError(f"no LiDAR files (.las/.laz) found in {source_dir}")
    total = len(paths)
    items: list[LidarInfo] = []
    for index, path in enumerate(paths):
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        emit_progress(progress, stage, index, total, f"inspecting {Path(path).name}")
        items.append(inspect_las(path))
    emit_progress(progress, stage, total, total, f"inspected {total} LiDAR file(s)")
    files = tuple(items)
    epsg_values = {info.epsg for info in files if info.crs_present and info.epsg is not None}
    common_epsg = next(iter(epsg_values)) if len(epsg_values) == 1 else None
    crs_keys = {(info.crs_present, info.epsg) for info in files}
    crs_consistent = len(crs_keys) == 1 and files[0].crs_present and files[0].epsg is not None
    return LidarDiscovery(
        source_dir=source_dir,
        files=files,
        total_points=sum(info.point_count for info in files),
        common_epsg=common_epsg,
        crs_consistent=crs_consistent,
        has_missing_crs=any(not info.crs_present for info in files),
        extent=(
            min(info.min_x for info in files),
            min(info.min_y for info in files),
            max(info.max_x for info in files),
            max(info.max_y for info in files),
        ),
        min_z=min(info.min_z for info in files),
        max_z=max(info.max_z for info in files),
    )


def inspect_lidar_source(
    source_dir: Path | str,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
    stage: str = "inspect",
) -> LidarDiscovery:
    """Discover and inspect all .las/.laz files under source_dir."""
    if cancel_token is not None:
        cancel_token.raise_if_cancelled()
    root = Path(source_dir)
    paths = discover_lidar(root)
    return inspect_lidar_files(
        paths, root, progress=progress, cancel_token=cancel_token, stage=stage
    )


def iter_las_chunks(path: Path | str, *, chunk_size: int = DEFAULT_CHUNK_SIZE) -> Iterator[Any]:
    """Yield raw laspy point chunks lazily (keeps memory bounded on large files)."""
    laspy = get_laspy()
    source = require_las_path(path)
    if chunk_size < 1:
        raise ValueError(f"chunk_size must be >= 1, got {chunk_size}")
    try:
        with laspy.open(str(source)) as reader:
            if int(reader.header.point_count) == 0:
                return
            yield from reader.chunk_iterator(int(chunk_size))
    except LidarError:
        raise
    except Exception as exc:  # laspy/lazrs raise several backend-specific errors
        raise LidarError(
            f"failed reading LiDAR file {source}: {exc} — the file may be corrupt or LAZ "
            f"compression support (lazrs) may be missing"
        ) from exc
