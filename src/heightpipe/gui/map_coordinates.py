"""Map click coordinates: Google Maps-style WGS84 text and BTE Minecraft X/Z."""

from __future__ import annotations

import contextlib
import io
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass

from heightpipe.gui import basemap

logger = logging.getLogger(__name__)

GEO_DECIMALS = 15
GEO_PREVIEW_DECIMALS = 6
MINECRAFT_DECIMALS = 2
MINECRAFT_UNAVAILABLE = "Minecraft coordinates unavailable — terrapyconvert is not installed"
MINECRAFT_FAILED = "Minecraft coordinates unavailable for this point"

Converter = Callable[[float, float], tuple[float, float]]


@dataclass(frozen=True)
class MapCoordinates:
    """Coordinates for one map point: WGS84 lat/lon plus optional BTE Minecraft X/Z."""

    lat: float
    lon: float
    minecraft_x: float | None = None
    minecraft_z: float | None = None
    minecraft_error: str = ""

    @property
    def has_minecraft(self) -> bool:
        """True when the BTE Minecraft X/Z conversion succeeded."""
        return self.minecraft_x is not None and self.minecraft_z is not None

    def geographic_text(self) -> str:
        """Google Maps-style clipboard text: decimal latitude, longitude."""
        return f"{_decimal_text(self.lat)}, {_decimal_text(self.lon)}"

    def geographic_preview(self) -> str:
        """Rounded text for the context-menu preview."""
        return f"{_fixed(self.lat, GEO_PREVIEW_DECIMALS)}, {_fixed(self.lon, GEO_PREVIEW_DECIMALS)}"

    def minecraft_text(self) -> str:
        """BTE Minecraft X, Z rounded to MINECRAFT_DECIMALS, or '' when unavailable."""
        if self.minecraft_x is None or self.minecraft_z is None:
            return ""
        return (
            f"{_fixed(self.minecraft_x, MINECRAFT_DECIMALS)}, "
            f"{_fixed(self.minecraft_z, MINECRAFT_DECIMALS)}"
        )


def _fixed(value: float, decimals: int) -> str:
    text = f"{float(value):.{int(decimals)}f}"
    if text.startswith("-0.") and float(text) == 0.0:
        return text[1:]
    return text


def _decimal_text(value: float) -> str:
    """Shortest round-trip decimal text without scientific notation (Google Maps style)."""
    number = float(value)
    text = repr(number)
    if "e" in text or "E" in text:
        text = _fixed(number, GEO_DECIMALS).rstrip("0").rstrip(".")
        if "." not in text:
            text += ".0"
    return text


def coordinates_for_world(world_x: float, world_y: float) -> MapCoordinates | None:
    """WGS84 + BTE Minecraft coordinates for a normalised world point, or None if outside."""
    x = float(world_x)
    y = float(world_y)
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
        return None
    lon, lat = basemap.world_to_lonlat(x, y)
    if not (math.isfinite(lon) and math.isfinite(lat)):
        return None
    minecraft_x, minecraft_z, error = _bte_from_geo(lat, lon)
    return MapCoordinates(
        lat=lat,
        lon=lon,
        minecraft_x=minecraft_x,
        minecraft_z=minecraft_z,
        minecraft_error=error,
    )


def _converter() -> Converter:
    """Import terrapyconvert lazily and keep its loading messages out of the console."""
    with contextlib.redirect_stdout(io.StringIO()):
        from terrapyconvert import from_geo

    return from_geo


def _bte_from_geo(lat: float, lon: float) -> tuple[float | None, float | None, str]:
    """Convert WGS84 lat/lon to BTE Minecraft X/Z; return an error message on failure."""
    try:
        converter = _converter()
        x, z = converter(lat, lon)
    except ImportError as exc:
        logger.info("BTE Minecraft coordinates unavailable: %s", exc)
        return None, None, MINECRAFT_UNAVAILABLE
    except (OSError, ValueError, ArithmeticError, LookupError, TypeError) as exc:
        logger.warning("BTE Minecraft coordinates failed for lat=%s lon=%s: %s", lat, lon, exc)
        return None, None, MINECRAFT_FAILED
    x_value = float(x)
    z_value = float(z)
    if not (math.isfinite(x_value) and math.isfinite(z_value)):
        logger.warning("BTE Minecraft coordinates are non-finite for lat=%s lon=%s", lat, lon)
        return None, None, MINECRAFT_FAILED
    return x_value, z_value, ""


__all__ = [
    "GEO_DECIMALS",
    "GEO_PREVIEW_DECIMALS",
    "MINECRAFT_DECIMALS",
    "MINECRAFT_FAILED",
    "MINECRAFT_UNAVAILABLE",
    "MapCoordinates",
    "coordinates_for_world",
]
