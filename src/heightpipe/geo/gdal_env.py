"""Lazy GDAL import and process-wide GDAL configuration (exceptions, cache, PAM off)."""

from __future__ import annotations

import logging
from types import ModuleType

from heightpipe.core.errors import GeoError

logger = logging.getLogger(__name__)

_INSTALL_HINT = (
    "install the GDAL Python bindings (osgeo) into the project venv, e.g. "
    "`uv pip install gdal` on Linux/macOS or a matching cp3xx wheel from "
    "github.com/cgohlke/geospatial-wheels/releases on Windows"
)
_configured = False
DEFAULT_CACHE_MB = 512
TILING_WORKER_NUM_THREADS = 1
TILING_WORKER_CACHE_MB = 64


def get_gdal() -> ModuleType:
    """Return the configured osgeo.gdal module or raise GeoError with an install hint."""
    try:
        from osgeo import gdal
    except ImportError as exc:
        raise GeoError(f"GDAL Python bindings are not available: {_INSTALL_HINT}") from exc
    configure_gdal()
    return gdal


def get_osr() -> ModuleType:
    """Return the osgeo.osr module or raise GeoError with an install hint."""
    try:
        from osgeo import osr
    except ImportError as exc:
        raise GeoError(f"GDAL Python bindings are not available: {_INSTALL_HINT}") from exc
    configure_gdal()
    return osr


def configure_gdal(cache_mb: int = DEFAULT_CACHE_MB, *, num_threads: str = "ALL_CPUS") -> None:
    """Enable GDAL exceptions, set the block cache and disable PAM sidecar writes."""
    global _configured
    from osgeo import gdal

    gdal.UseExceptions()
    if _configured:
        return
    gdal.SetConfigOption("GDAL_CACHEMAX", str(int(cache_mb)))
    gdal.SetConfigOption("GDAL_NUM_THREADS", str(num_threads))
    # Never let GDAL write .aux.xml sidecars next to the user's source rasters.
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    _configured = True
    logger.debug(
        "GDAL %s configured (cache %d MB, threads %s, PAM disabled)",
        gdal.__version__,
        cache_mb,
        num_threads,
    )


def configure_worker_gdal(
    cache_mb: int = TILING_WORKER_CACHE_MB,
    num_threads: int = TILING_WORKER_NUM_THREADS,
) -> None:
    """Configure a tiling worker process with small per-worker GDAL cache and threads.

    Main-process defaults stay at DEFAULT_CACHE_MB / ALL_CPUS; each worker scales down so
    N workers do not multiply GDAL memory and threads by N.
    """
    global _configured
    from osgeo import gdal

    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_CACHEMAX", str(int(cache_mb)))
    gdal.SetConfigOption("GDAL_NUM_THREADS", str(int(num_threads)))
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    _configured = True
    logger.debug(
        "GDAL worker configured (cache %d MB, threads %d, PAM disabled)",
        cache_mb,
        num_threads,
    )


def reset_gdal_config() -> None:
    """Clear the configured flag (mainly for tests)."""
    global _configured
    _configured = False
