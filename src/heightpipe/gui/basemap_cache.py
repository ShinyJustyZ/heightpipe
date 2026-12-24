"""Pure tile-cache freshness policy and metadata helpers for the GUI basemap."""

from __future__ import annotations

import math
import time
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from heightpipe.config import defaults
from heightpipe.core.errors import HeightPipeError
from heightpipe.util.jsonio import read_json, write_json_atomic

META_VERSION = 1


@dataclass(frozen=True)
class TileMeta:
    """Persisted cache metadata for one tile image."""

    expires_at: float
    fetched_at: float
    etag: str = ""
    last_modified: str = ""

    def is_fresh(self, now: float | None = None) -> bool:
        return (time.time() if now is None else float(now)) < self.expires_at


@dataclass(frozen=True)
class Freshness:
    """Freshness computed from one HTTP response plus whether it may be stored on disk."""

    meta: TileMeta
    store_disk: bool


def parse_cache_control(value: str | None) -> dict[str, str]:
    """Parse a Cache-Control header into lowercase directive -> value ('' for bare directives)."""
    directives: dict[str, str] = {}
    for part in _split_directives(str(value or "")):
        item = part.strip()
        if not item:
            continue
        if "=" in item:
            name, raw = item.split("=", 1)
            name = name.strip().lower()
            raw = raw.strip()
            if len(raw) >= 2 and raw[0] == raw[-1] == '"':
                raw = raw[1:-1]
            if name:
                directives[name] = raw
        else:
            directives[item.lower()] = ""
    return directives


def parse_http_date(value: str | None) -> float | None:
    """Parse an HTTP-date (Expires/Last-Modified) into a UTC epoch timestamp, or None."""
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(str(value))
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


def freshness_from_headers(
    headers: Mapping[str, Any],
    *,
    now: float | None = None,
    default_ttl: float = defaults.BASEMAP_DEFAULT_TTL_SECONDS,
) -> Freshness:
    """Compute tile freshness from response headers (Cache-Control, Expires, validators)."""
    current = time.time() if now is None else float(now)
    lower = {str(k).lower(): str(v) for k, v in headers.items() if v is not None}
    cc = parse_cache_control(lower.get("cache-control"))
    store_disk = "no-store" not in cc
    age = _delta_seconds(lower.get("age")) or 0.0
    if "no-cache" in cc:
        expires_at = current
    elif (max_age := _delta_seconds(cc.get("max-age"))) is not None:
        expires_at = current + max_age - age
    elif (expires := parse_http_date(lower.get("expires"))) is not None:
        expires_at = expires - age
    else:
        expires_at = current + float(default_ttl)
    etag = lower.get("etag", "").strip()
    last_modified = lower.get("last-modified", "").strip()
    if not store_disk:
        expires_at = current
        etag = ""
        last_modified = ""
    return Freshness(
        meta=TileMeta(
            expires_at=expires_at,
            fetched_at=current,
            etag=etag,
            last_modified=last_modified,
        ),
        store_disk=store_disk,
    )


def merge_not_modified_meta(
    previous: TileMeta,
    headers: Mapping[str, Any],
    *,
    now: float | None = None,
    default_ttl: float = defaults.BASEMAP_DEFAULT_TTL_SECONDS,
) -> Freshness:
    """Update metadata after a 304, keeping old validators when the 304 omits them."""
    fresh = freshness_from_headers(headers, now=now, default_ttl=default_ttl)
    meta = replace(
        fresh.meta,
        etag=fresh.meta.etag or previous.etag,
        last_modified=fresh.meta.last_modified or previous.last_modified,
    )
    return Freshness(meta=meta, store_disk=fresh.store_disk)


def legacy_meta(
    tile_path: Path | str,
    *,
    now: float | None = None,
    default_ttl: float = defaults.BASEMAP_DEFAULT_TTL_SECONDS,
) -> TileMeta | None:
    """Fallback metadata for a tile image with no metadata file (7 days from its mtime)."""
    try:
        mtime = Path(tile_path).stat().st_mtime
    except OSError:
        return None
    return TileMeta(expires_at=mtime + float(default_ttl), fetched_at=mtime)


def meta_for_tile(
    tile_path: Path | str,
    meta_path: Path | str,
    *,
    now: float | None = None,
    default_ttl: float = defaults.BASEMAP_DEFAULT_TTL_SECONDS,
) -> TileMeta | None:
    """Load metadata, falling back to legacy mtime-based metadata when absent/corrupt."""
    loaded = load_tile_meta(meta_path)
    if loaded is not None:
        return loaded
    return legacy_meta(tile_path, now=now, default_ttl=default_ttl)


def load_tile_meta(path: Path | str) -> TileMeta | None:
    """Read tile metadata JSON; missing, corrupt or invalid files yield None."""
    try:
        data = read_json(path)
    except (OSError, HeightPipeError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        expires_at = float(data["expires_at"])
        fetched_at = float(data["fetched_at"])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(expires_at) or not math.isfinite(fetched_at):
        return None
    etag = data.get("etag")
    last_modified = data.get("last_modified")
    return TileMeta(
        expires_at=expires_at,
        fetched_at=fetched_at,
        etag=etag if isinstance(etag, str) else "",
        last_modified=last_modified if isinstance(last_modified, str) else "",
    )


def save_tile_meta(path: Path | str, meta: TileMeta) -> None:
    """Persist tile metadata atomically next to the cached tile image."""
    write_json_atomic(
        path,
        {
            "version": META_VERSION,
            "expires_at": meta.expires_at,
            "fetched_at": meta.fetched_at,
            "etag": meta.etag,
            "last_modified": meta.last_modified,
        },
    )


def _split_directives(value: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    quoted = False
    escaped = False
    for ch in value:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\" and quoted:
            buf.append(ch)
            escaped = True
        elif ch == '"':
            quoted = not quoted
            buf.append(ch)
        elif ch == "," and not quoted:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _delta_seconds(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or not text.isdigit():
        return None
    return float(int(text))


__all__ = [
    "Freshness",
    "META_VERSION",
    "TileMeta",
    "freshness_from_headers",
    "legacy_meta",
    "load_tile_meta",
    "merge_not_modified_meta",
    "meta_for_tile",
    "parse_cache_control",
    "parse_http_date",
    "save_tile_meta",
]
