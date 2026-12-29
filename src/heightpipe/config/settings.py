"""Typed application settings with JSON persistence in a per-user config directory."""

from __future__ import annotations

import logging
import math
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from heightpipe.config import defaults
from heightpipe.core.errors import ConfigError
from heightpipe.util.jsonio import read_json, write_json_atomic

logger = logging.getLogger(__name__)

SETTINGS_FILENAME = "settings.json"
CONFIG_DIR_ENV = "HEIGHTPIPE_CONFIG_DIR"


@dataclass
class Settings:
    """User-adjustable settings; the output format is stored as its string value."""

    output_format: str = defaults.DEFAULT_OUTPUT_FORMAT
    show_advanced_qet1: bool = defaults.DEFAULT_SHOW_ADVANCED_QET1
    qet1_scale: int = defaults.DEFAULT_QET1_SCALE
    zstd_level: int = defaults.DEFAULT_ZSTD_LEVEL
    resampling: str = defaults.DEFAULT_RESAMPLING
    workers: int | None = None
    resolution: int = defaults.DEFAULT_RESOLUTION
    lidar_config: dict[str, Any] = field(default_factory=dict)
    verify_mode: str = defaults.DEFAULT_VERIFY_MODE
    verify_detail: str = defaults.DEFAULT_VERIFY_DETAIL
    basemap_enabled: bool = defaults.DEFAULT_BASEMAP_ENABLED
    basemap_opacity: float = defaults.DEFAULT_BASEMAP_OPACITY
    tile_opacity: float = defaults.DEFAULT_TILE_OPACITY
    basemap_tile_url: str = defaults.BASEMAP_URL_TEMPLATE
    basemap_attribution: str = defaults.BASEMAP_ATTRIBUTION
    basemap_attribution_url: str = defaults.BASEMAP_ATTRIBUTION_URL
    basemap_issue_url: str = defaults.BASEMAP_ISSUE_URL

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Raise ConfigError when any field holds an unsupported value."""
        if self.output_format not in defaults.ALLOWED_OUTPUT_FORMATS:
            raise ConfigError(
                f"output_format must be one of {defaults.ALLOWED_OUTPUT_FORMATS}, "
                f"got {self.output_format!r}"
            )
        if not isinstance(self.show_advanced_qet1, bool):
            raise ConfigError(
                f"show_advanced_qet1 must be a boolean, got {self.show_advanced_qet1!r}"
            )
        if (
            not isinstance(self.qet1_scale, int)
            or isinstance(self.qet1_scale, bool)
            or self.qet1_scale < 1
        ):
            raise ConfigError(f"qet1_scale must be a positive integer, got {self.qet1_scale!r}")
        if not isinstance(self.zstd_level, int) or not (
            defaults.ZSTD_LEVEL_MIN <= self.zstd_level <= defaults.ZSTD_LEVEL_MAX
        ):
            raise ConfigError(
                f"zstd_level must be an integer in {defaults.ZSTD_LEVEL_MIN}.."
                f"{defaults.ZSTD_LEVEL_MAX}, got {self.zstd_level!r}"
            )
        if self.resampling not in defaults.ALLOWED_RESAMPLING:
            raise ConfigError(
                f"resampling must be one of {defaults.ALLOWED_RESAMPLING}, got {self.resampling!r}"
            )
        if self.workers is not None and (
            not isinstance(self.workers, int) or isinstance(self.workers, bool) or self.workers < 1
        ):
            raise ConfigError(f"workers must be None or a positive integer, got {self.workers!r}")
        if (
            not isinstance(self.resolution, int)
            or isinstance(self.resolution, bool)
            or self.resolution < 1
        ):
            raise ConfigError(f"resolution must be a positive integer, got {self.resolution!r}")
        if not isinstance(self.lidar_config, dict):
            raise ConfigError(
                f"lidar_config must be a JSON object, got {type(self.lidar_config).__name__}"
            )
        if self.verify_mode not in defaults.ALLOWED_VERIFY_MODES:
            raise ConfigError(
                f"verify_mode must be one of {defaults.ALLOWED_VERIFY_MODES}, "
                f"got {self.verify_mode!r}"
            )
        if self.verify_detail not in defaults.ALLOWED_VERIFY_DETAILS:
            raise ConfigError(
                f"verify_detail must be one of {defaults.ALLOWED_VERIFY_DETAILS}, "
                f"got {self.verify_detail!r}"
            )
        if not isinstance(self.basemap_enabled, bool):
            raise ConfigError(f"basemap_enabled must be a boolean, got {self.basemap_enabled!r}")
        if (
            not isinstance(self.basemap_opacity, (int, float))
            or isinstance(self.basemap_opacity, bool)
            or not math.isfinite(float(self.basemap_opacity))
            or not 0.0 <= float(self.basemap_opacity) <= 1.0
        ):
            raise ConfigError(
                f"basemap_opacity must be a number in 0..1, got {self.basemap_opacity!r}"
            )
        if (
            not isinstance(self.tile_opacity, (int, float))
            or isinstance(self.tile_opacity, bool)
            or not math.isfinite(float(self.tile_opacity))
            or not 0.0 <= float(self.tile_opacity) <= 1.0
        ):
            raise ConfigError(f"tile_opacity must be a number in 0..1, got {self.tile_opacity!r}")
        self._validate_basemap_provider()

    def _validate_basemap_provider(self) -> None:
        template = self.basemap_tile_url
        if not isinstance(template, str) or not all(
            token in template for token in ("{z}", "{x}", "{y}")
        ):
            raise ConfigError(
                "basemap_tile_url must be a string template containing {z}, {x} and {y}, "
                f"got {template!r}"
            )
        parsed = urlsplit(template.strip())
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ConfigError(f"basemap_tile_url must be an http(s) URL template, got {template!r}")
        if not isinstance(self.basemap_attribution, str) or not self.basemap_attribution.strip():
            raise ConfigError(
                f"basemap_attribution must be a non-empty string, got {self.basemap_attribution!r}"
            )
        for name in ("basemap_attribution_url", "basemap_issue_url"):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise ConfigError(f"{name} must be a string, got {value!r}")
            if value.strip() and not _is_http_url(value):
                raise ConfigError(f"{name} must be an http(s) URL or empty, got {value!r}")

    def to_dict(self) -> dict[str, Any]:
        """Return a plain dict suitable for JSON serialization."""
        return asdict(self)

    def effective_output_format(self, *, available: bool | None = None) -> str:
        """Format the GUI should actually use; hidden or unavailable QET1 falls back to PNG."""
        if self.output_format != "qet1":
            return self.output_format
        if not self.show_advanced_qet1:
            return "png"
        if available is not None and not available:
            return "png"
        return "qet1"


def _is_http_url(value: str) -> bool:
    try:
        parsed = urlsplit(str(value).strip())
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def config_dir() -> Path:
    """Return the per-user HeightPipe config directory (override: HEIGHTPIPE_CONFIG_DIR)."""
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return Path(override)
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / defaults.APP_NAME


def default_settings_path() -> Path:
    """Return <config_dir>/settings.json."""
    return config_dir() / SETTINGS_FILENAME


def _coerce_mapping(data: Any, source: Path | str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ConfigError(
            f"settings file {source} must contain a JSON object, got {type(data).__name__}"
        )
    return data


def load(path: Path | str | None = None) -> Settings:
    """Load settings from path (or the per-user default); missing file yields defaults."""
    target = Path(path) if path is not None else default_settings_path()
    if not target.exists():
        return Settings()
    try:
        raw = read_json(target)
    except Exception as exc:
        raise ConfigError(f"cannot load settings from {target}: {exc}") from exc
    data = _coerce_mapping(raw, target)
    known = {f.name for f in fields(Settings)}
    unknown = sorted(set(data) - known)
    if unknown:
        logger.warning("ignoring unknown settings keys in %s: %s", target, ", ".join(unknown))
    filtered = {key: value for key, value in data.items() if key in known}
    try:
        return Settings(**filtered)
    except ConfigError as exc:
        raise ConfigError(f"invalid settings in {target}: {exc}") from exc
    except TypeError as exc:
        raise ConfigError(f"invalid settings in {target}: {exc}") from exc


def save(path: Path | str | None, settings: Settings) -> Path:
    """Validate and atomically write settings to path (or the per-user default)."""
    settings.validate()
    target = Path(path) if path is not None else default_settings_path()
    return write_json_atomic(target, settings.to_dict())


def qet1_available() -> bool:
    """Return True when optional QET1 dependencies (zstandard, numpy) import."""
    try:
        import numpy  # noqa: F401
        import zstandard  # noqa: F401
    except ImportError:
        return False
    return True
