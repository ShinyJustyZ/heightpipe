"""Pure web-mercator basemap math, view transform and cache helpers (no Qt, no network)."""

from __future__ import annotations

import hashlib
import math
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from heightpipe.config import defaults
from heightpipe.core.models import Bounds

BASEMAP_ENV = "HEIGHTPIPE_BASEMAP"
TILE_SIZE = 256
WORLD_HALF = defaults.HALF_CIRCUMFERENCE
MAX_LAT = defaults.MAX_MERCATOR_LAT
BASEMAP_URL_TEMPLATE = defaults.BASEMAP_URL_TEMPLATE
BASEMAP_ATTRIBUTION = defaults.BASEMAP_ATTRIBUTION
BASEMAP_ATTRIBUTION_URL = defaults.BASEMAP_ATTRIBUTION_URL
BASEMAP_ISSUE_URL = defaults.BASEMAP_ISSUE_URL
BASEMAP_MAX_ZOOM = defaults.BASEMAP_MAX_ZOOM
_OFF_VALUES = {"0", "off", "false", "no", "none", "disabled"}


def lonlat_to_world(lon: float, lat: float) -> tuple[float, float]:
    """Project WGS84 lon/lat to normalised Web-Mercator world coordinates (y down, 0..1)."""
    clamped = max(-MAX_LAT, min(MAX_LAT, float(lat)))
    x = (float(lon) + 180.0) / 360.0
    sin_lat = math.sin(math.radians(clamped))
    y = 0.5 - math.log((1.0 + sin_lat) / (1.0 - sin_lat)) / (4.0 * math.pi)
    return x, max(0.0, min(1.0, y))


def world_to_lonlat(x: float, y: float) -> tuple[float, float]:
    """Inverse of lonlat_to_world (normalised world coordinates -> WGS84 degrees)."""
    lon = float(x) * 360.0 - 180.0
    n = math.pi - 2.0 * math.pi * float(y)
    lat = math.degrees(math.atan(math.sinh(n)))
    return lon, lat


def bounds_to_world(bounds: Bounds) -> tuple[float, float, float, float]:
    """Return (x0, y0, x1, y1) normalised world rect for WGS84 bounds (y0 < y1)."""
    x0, y0 = lonlat_to_world(bounds.min_x, bounds.max_z)
    x1, y1 = lonlat_to_world(bounds.max_x, bounds.min_z)
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def mercator_to_world(x: float, y: float) -> tuple[float, float]:
    """Convert EPSG:3857 metres to normalised world coordinates (y down)."""
    return (float(x) + WORLD_HALF) / (2.0 * WORLD_HALF), (WORLD_HALF - float(y)) / (
        2.0 * WORLD_HALF
    )


def tile_world_rect(zoom: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Normalised world rect (x0, y0, x1, y1) covered by XYZ tile (zoom, x, y)."""
    count = float(2 ** int(zoom))
    return x / count, y / count, (x + 1) / count, (y + 1) / count


def plan_cells_world_rect(zoom: int, min_x: int, min_y: int, max_x: int, max_y: int):
    """World rect covering an inclusive tile range (for fitting the dataset map)."""
    x0, y0, _, _ = tile_world_rect(zoom, min_x, min_y)
    _, _, x1, y1 = tile_world_rect(zoom, max_x, max_y)
    return x0, y0, x1, y1


def tile_url(template: str, z: int, x: int, y: int) -> str:
    """Fill a slippy-map URL template for one tile."""
    return template.format(z=int(z), x=int(x), y=int(y))


def cache_path(cache_dir: Path | str, z: int, x: int, y: int) -> Path:
    """Deterministic on-disk cache location for one basemap tile."""
    return Path(cache_dir) / str(int(z)) / str(int(x)) / f"{int(y)}.png"


def meta_path(tile_path: Path | str) -> Path:
    """Sidecar metadata path (cache headers/validators) for one cached tile."""
    return Path(tile_path).with_suffix(".json")


def provider_key(url_template: str) -> str:
    """Stable filesystem-safe key for a tile URL's host (separate cache per provider)."""
    try:
        netloc = urlsplit(str(url_template).strip()).netloc.lower()
    except ValueError:
        netloc = ""
    host = netloc.rsplit("@", 1)[-1]
    key = re.sub(r"[^a-z0-9._-]+", "_", host).strip("._")
    if key:
        return key
    digest = hashlib.sha256(str(url_template).encode("utf-8")).hexdigest()[:12]
    return f"provider-{digest}"


def provider_cache_dir(cache_dir: Path | str, url_template: str) -> Path:
    """Provider-specific subfolder beneath the basemap cache root."""
    return Path(cache_dir) / provider_key(url_template)


def provider_tile_path(cache_dir: Path | str, url_template: str, z: int, x: int, y: int) -> Path:
    """Tile path inside the provider-specific cache folder."""
    return cache_path(provider_cache_dir(cache_dir, url_template), z, x, y)


def is_default_osm_provider(url_template: str) -> bool:
    """True when the template belongs to the default OpenStreetMap tile host."""
    return provider_key(url_template) == provider_key(defaults.BASEMAP_URL_TEMPLATE)


def default_cache_dir() -> Path:
    """Per-user basemap cache root (provider subfolders live beneath it)."""
    from heightpipe.config.settings import config_dir

    return config_dir() / "basemap_cache"


def basemap_enabled_from_env(environ: Mapping[str, str] | None = None) -> bool:
    """True unless HEIGHTPIPE_BASEMAP disables online fetching (0/off/false/no/none)."""
    env = os.environ if environ is None else environ
    value = str(env.get(BASEMAP_ENV, "")).strip().lower()
    if not value:
        return True
    return value not in _OFF_VALUES


def pick_tile_zoom(
    scale: float, *, tile_size: int = TILE_SIZE, max_zoom: int = BASEMAP_MAX_ZOOM
) -> int:
    """Choose the integer slippy-map zoom whose tiles are ~tile_size px at `scale` px/world."""
    if scale <= 0.0 or not math.isfinite(scale):
        return 0
    # A zoom-z tile spans 1/2^z of the world; it is tile_size px wide when scale/2^z == size.
    raw = math.log2(scale / float(tile_size))
    return max(0, min(int(max_zoom), int(round(raw))))


def visible_tiles(zoom: int, x0: float, y0: float, x1: float, y1: float) -> list[tuple[int, int]]:
    """Clamped (x, y) tile indices intersecting a normalised world rectangle."""
    count = 2 ** int(zoom)
    if x1 < 0.0 or y1 < 0.0 or x0 > 1.0 or y0 > 1.0:
        return []
    tx0 = max(0, min(count - 1, int(math.floor(max(0.0, x0) * count))))
    tx1 = max(0, min(count - 1, int(math.floor(min(1.0 - 1e-12, x1) * count))))
    ty0 = max(0, min(count - 1, int(math.floor(max(0.0, y0) * count))))
    ty1 = max(0, min(count - 1, int(math.floor(min(1.0 - 1e-12, y1) * count))))
    return [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]


@dataclass
class ViewTransform:
    """Pan/zoom transform from normalised world coordinates [0,1]^2 to widget pixels."""

    center_x: float = 0.5
    center_y: float = 0.5
    scale: float = 65536.0
    width: float = 1.0
    height: float = 1.0
    min_scale: float = 64.0
    max_scale: float = float(2**22 * TILE_SIZE)

    def fit(self, x0: float, y0: float, x1: float, y1: float, *, padding: float = 12.0) -> None:
        """Centre and zoom so the world rect (x0, y0, x1, y1) fits inside the widget."""
        span_x = max(1e-9, float(x1) - float(x0))
        span_y = max(1e-9, float(y1) - float(y0))
        avail_w = max(1.0, self.width - 2.0 * padding)
        avail_h = max(1.0, self.height - 2.0 * padding)
        target = min(avail_w / span_x, avail_h / span_y)
        self.scale = max(self.min_scale, min(self.max_scale, target))
        self.center_x = (float(x0) + float(x1)) / 2.0
        self.center_y = (float(y0) + float(y1)) / 2.0

    def world_to_screen(self, wx: float, wy: float) -> tuple[float, float]:
        return (
            (float(wx) - self.center_x) * self.scale + self.width / 2.0,
            (float(wy) - self.center_y) * self.scale + self.height / 2.0,
        )

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        return (
            (float(sx) - self.width / 2.0) / self.scale + self.center_x,
            (float(sy) - self.height / 2.0) / self.scale + self.center_y,
        )

    def zoom_at(self, sx: float, sy: float, factor: float) -> None:
        """Multiply the scale by factor keeping the world point under (sx, sy) fixed."""
        wx, wy = self.screen_to_world(sx, sy)
        new_scale = max(self.min_scale, min(self.max_scale, self.scale * float(factor)))
        if new_scale == self.scale:
            return
        self.scale = new_scale
        self.center_x = wx - (sx - self.width / 2.0) / self.scale
        self.center_y = wy - (sy - self.height / 2.0) / self.scale
        self.clamp_center()

    def pan_pixels(self, dx: float, dy: float) -> None:
        """Pan the view by a widget-pixel delta."""
        self.center_x -= float(dx) / self.scale
        self.center_y -= float(dy) / self.scale
        self.clamp_center()

    def clamp_center(self, margin: float = 0.25) -> None:
        self.center_x = max(-margin, min(1.0 + margin, self.center_x))
        self.center_y = max(-margin, min(1.0 + margin, self.center_y))

    def visible_world(self) -> tuple[float, float, float, float]:
        """World rect (x0, y0, x1, y1) currently visible in the widget."""
        x0, y0 = self.screen_to_world(0.0, 0.0)
        x1, y1 = self.screen_to_world(self.width, self.height)
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


__all__ = [
    "BASEMAP_ATTRIBUTION",
    "BASEMAP_ATTRIBUTION_URL",
    "BASEMAP_ENV",
    "BASEMAP_ISSUE_URL",
    "BASEMAP_MAX_ZOOM",
    "BASEMAP_URL_TEMPLATE",
    "TILE_SIZE",
    "ViewTransform",
    "basemap_enabled_from_env",
    "bounds_to_world",
    "cache_path",
    "default_cache_dir",
    "is_default_osm_provider",
    "lonlat_to_world",
    "mercator_to_world",
    "meta_path",
    "pick_tile_zoom",
    "plan_cells_world_rect",
    "provider_cache_dir",
    "provider_key",
    "provider_tile_path",
    "tile_url",
    "tile_world_rect",
    "visible_tiles",
    "world_to_lonlat",
]
