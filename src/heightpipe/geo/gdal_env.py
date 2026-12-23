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


def configure_gdal(cache_mb: int = DEFAULT_CACHE_MB) -> None:
    """Enable GDAL exceptions, set the block cache and disable PAM sidecar writes."""
    global _configured
    from osgeo import gdal

    gdal.UseExceptions()
    if _configured:
        return
    gdal.SetConfigOption("GDAL_CACHEMAX", str(int(cache_mb)))
    gdal.SetConfigOption("GDAL_NUM_THREADS", "ALL_CPUS")
    # Never let GDAL write .aux.xml sidecars next to the user's source rasters.
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    _configured = True
    logger.debug("GDAL %s configured (cache %d MB, PAM disabled)", gdal.__version__, cache_mb)


def reset_gdal_config() -> None:
    """Clear the configured flag (mainly for tests)."""
    global _configured
    _configured = False
