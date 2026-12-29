"""Persistent per-file elevation statistics cache stored beside the prepared work files."""

from __future__ import annotations

import logging
from pathlib import Path

from heightpipe.core.errors import HeightPipeError
from heightpipe.util.jsonio import read_json, write_json_atomic

logger = logging.getLogger(__name__)

CACHE_FILENAME = "elevation_stats.json"
CACHE_VERSION = 1


def source_identity(path: Path | str, *, variant: str = "") -> str:
    """Return a cache key from a file's resolved path, size and modification time."""
    source = Path(path)
    try:
        stat = source.stat()
        size, mtime_ns = int(stat.st_size), int(stat.st_mtime_ns)
    except OSError:
        size, mtime_ns = 0, 0
    key = f"{source.resolve()}|{size}|{mtime_ns}"
    return f"{key}|{variant}" if variant else key


class RasterStatsCache:
    """JSON-backed cache of raw (min, max) elevation values keyed by file identity."""

    def __init__(self, path: Path, entries: dict[str, list[float] | None] | None = None) -> None:
        self.path = Path(path)
        self._entries: dict[str, list[float] | None] = dict(entries or {})
        self._dirty = False
        self.hits = 0
        self.misses = 0

    @classmethod
    def load(cls, work_dir: Path | str) -> RasterStatsCache:
        """Load the cache from work_dir; a missing or corrupt file starts empty."""
        path = Path(work_dir) / CACHE_FILENAME
        entries: dict[str, list[float] | None] = {}
        if path.is_file():
            try:
                data = read_json(path)
            except HeightPipeError as exc:
                logger.warning("ignoring unreadable elevation stats cache %s: %s", path, exc)
                data = None
            if (
                isinstance(data, dict)
                and data.get("version") == CACHE_VERSION
                and isinstance(data.get("entries"), dict)
            ):
                for key, value in data["entries"].items():
                    if not isinstance(key, str):
                        continue
                    if value is None:
                        entries[key] = None
                    elif (
                        isinstance(value, list)
                        and len(value) == 2
                        and all(isinstance(item, (int, float)) for item in value)
                    ):
                        entries[key] = [float(value[0]), float(value[1])]
        return cls(path, entries)

    def lookup(self, key: str) -> tuple[bool, tuple[float, float] | None]:
        """Return (found, raw_min_max); raw_min_max is None for an all-NoData raster."""
        if key not in self._entries:
            self.misses += 1
            return False, None
        self.hits += 1
        value = self._entries[key]
        if value is None:
            return True, None
        return True, (float(value[0]), float(value[1]))

    def put(self, key: str, raw: tuple[float, float] | None) -> None:
        """Store a raw range (or None for an all-NoData raster)."""
        self._entries[key] = None if raw is None else [float(raw[0]), float(raw[1])]
        self._dirty = True

    def save(self) -> None:
        """Persist dirty entries atomically; failures are logged and ignored."""
        if not self._dirty:
            return
        try:
            write_json_atomic(self.path, {"version": CACHE_VERSION, "entries": self._entries})
            self._dirty = False
        except (HeightPipeError, OSError) as exc:
            logger.warning("cannot save elevation stats cache %s: %s", self.path, exc)
