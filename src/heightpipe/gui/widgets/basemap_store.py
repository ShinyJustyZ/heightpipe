"""Async, disk-cached OSM basemap tile store with HTTP cache revalidation (Qt)."""

from __future__ import annotations

import contextlib
import logging
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage, QPixmap

from heightpipe.core.errors import HeightPipeError
from heightpipe.gui import basemap, basemap_cache
from heightpipe.gui.basemap_request import (
    PACKAGE_NAME,
    build_tile_request,
    package_version,
    request_header_debug,
    user_agent,
)
from heightpipe.util.atomic import atomic_write_bytes

logger = logging.getLogger(__name__)

MAX_NETWORK_FAILURES = 3


class BasemapTileStore(QObject):
    """Serves basemap tiles from memory/disk cache and revalidates expired ones asynchronously.

    Freshness follows Cache-Control/Expires; missing headers default to 7 days. Legacy tiles
    without metadata expire 7 days after their file mtime. Failures are swallowed: after a few
    network errors the store switches to offline mode and maps keep their fallback grid.
    """

    tileReady = Signal()

    def __init__(
        self,
        cache_dir: Path | str | None = None,
        parent: QObject | None = None,
        *,
        online: bool | None = None,
        url_template: str = basemap.BASEMAP_URL_TEMPLATE,
    ) -> None:
        super().__init__(parent)
        self._cache_root = Path(cache_dir) if cache_dir is not None else basemap.default_cache_dir()
        self._url_template = url_template
        self._provider_dir = basemap.provider_cache_dir(self._cache_root, url_template)
        self._legacy_osm = basemap.is_default_osm_provider(url_template)
        self._online = basemap.basemap_enabled_from_env() if online is None else bool(online)
        self._pixmaps: dict[tuple[int, int, int], QPixmap | None] = {}
        self._metas: dict[tuple[int, int, int], basemap_cache.TileMeta] = {}
        self._requested: set[tuple[int, int, int]] = set()
        self._failed: set[tuple[int, int, int]] = set()
        self._manager = None
        self._network_failures = 0
        self._offline = not self._online

    @property
    def online(self) -> bool:
        """False once fetching has been disabled or gave up after repeated network errors."""
        return not self._offline

    @property
    def cache_dir(self) -> Path:
        return self._cache_root

    @property
    def provider_dir(self) -> Path:
        """Provider-specific cache folder (separate per tile URL host)."""
        return self._provider_dir

    @property
    def url_template(self) -> str:
        return self._url_template

    def pixmap(self, z: int, x: int, y: int) -> QPixmap | None:
        """Return a cached tile pixmap immediately, or None (a fetch may be scheduled)."""
        key = (int(z), int(x), int(y))
        if key in self._pixmaps:
            cached = self._pixmaps[key]
            if cached is not None:
                self._maybe_revalidate(key)
            return cached
        tile_path = self._existing_tile_path(key)
        if tile_path is not None:
            cached = self._load_from_disk(tile_path)
            if cached is not None:
                self._pixmaps[key] = cached
                meta = basemap_cache.meta_for_tile(tile_path, basemap.meta_path(tile_path))
                self._metas[key] = meta or basemap_cache.TileMeta(0.0, 0.0)
                self._maybe_revalidate(key)
                return cached
        self._pixmaps[key] = None
        self._request(key)
        return None

    def _existing_tile_path(self, key: tuple[int, int, int]) -> Path | None:
        primary = basemap.cache_path(self._provider_dir, *key)
        if primary.is_file():
            return primary
        if self._legacy_osm:
            legacy = basemap.cache_path(self._cache_root, *key)
            if legacy.is_file():
                return legacy
        return None

    @staticmethod
    def _load_from_disk(path: Path) -> QPixmap | None:
        image = QImage(str(path))
        if image.isNull():
            return None
        return QPixmap.fromImage(image)

    def _maybe_revalidate(self, key: tuple[int, int, int]) -> None:
        if self._offline or key in self._requested or key in self._failed:
            return
        meta = self._metas.get(key)
        if meta is None:
            return
        if not meta.is_fresh():
            self._request(key, meta)

    def _request(
        self, key: tuple[int, int, int], meta: basemap_cache.TileMeta | None = None
    ) -> None:
        if self._offline or key in self._requested or key in self._failed:
            return
        manager = self._ensure_manager()
        if manager is None:
            return
        self._requested.add(key)
        z, x, y = key
        url = basemap.tile_url(self._url_template, z, x, y)
        try:
            request = build_tile_request(url, meta)
            logger.debug("basemap GET %s [%s]", url, request_header_debug(request))
            reply = manager.get(request)
        except Exception as exc:  # keep the GUI alive whatever QtNetwork raises
            logger.debug("basemap request failed for %s: %s", url, exc)
            self._requested.discard(key)
            self._failed.add(key)
            return
        reply.finished.connect(lambda r=reply, k=key: self._on_reply(k, r))

    def _ensure_manager(self):
        if self._manager is not None:
            return self._manager
        try:
            from PySide6.QtNetwork import QNetworkAccessManager
        except ImportError:  # pragma: no cover - QtNetwork ships with PySide6
            self._offline = True
            return None
        self._manager = QNetworkAccessManager(self)
        return self._manager

    def _on_reply(self, key: tuple[int, int, int], reply) -> None:
        try:
            from PySide6.QtNetwork import QNetworkRequest

            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            http2 = bool(reply.attribute(QNetworkRequest.Attribute.Http2WasUsedAttribute))
            logger.debug(
                "basemap reply %s status=%s http2_used=%s cache_headers=%s",
                reply.url().toString(),
                status,
                http2,
                self._response_headers(reply),
            )
            if status == 304:
                self._on_not_modified(key, reply)
                return
            error = reply.error()
            if error == reply.NetworkError.NoError and status in (None, 200):
                self._store_reply(key, reply, bytes(reply.readAll()))
            else:
                self._requested.discard(key)
                self._record_failure(key, error)
        except Exception as exc:  # never let a basemap failure break a map
            logger.debug("basemap reply handling failed: %s", exc)
            self._requested.discard(key)
            self._failed.add(key)
        finally:
            reply.deleteLater()

    @staticmethod
    def _response_headers(reply) -> dict[str, str]:
        headers: dict[str, str] = {}
        for name in ("Cache-Control", "Expires", "ETag", "Last-Modified", "Age"):
            value = bytes(reply.rawHeader(name)).decode("latin-1", "replace")
            if value:
                headers[name.lower()] = value
        return headers

    def _on_not_modified(self, key: tuple[int, int, int], reply) -> None:
        tile_path = self._existing_tile_path(key)
        previous = self._metas.get(key)
        if tile_path is None:
            self._requested.discard(key)
            self._failed.add(key)
            return
        if previous is None:
            previous = basemap_cache.meta_for_tile(tile_path, basemap.meta_path(tile_path))
        if previous is None:
            previous = basemap_cache.TileMeta(0.0, 0.0)
        fresh = basemap_cache.merge_not_modified_meta(
            previous, self._response_headers(reply), now=time.time()
        )
        self._requested.discard(key)
        self._network_failures = 0
        self._metas[key] = fresh.meta
        if fresh.store_disk:
            self._write_meta(basemap.meta_path(tile_path), fresh.meta)
        else:
            self._remove_stale_files(key)

    def _store_reply(self, key: tuple[int, int, int], reply, data: bytes) -> None:
        self._requested.discard(key)
        image = QImage.fromData(data)
        if image.isNull():
            self._failed.add(key)
            return
        displayed = self._pixmaps.get(key) is not None
        fresh = basemap_cache.freshness_from_headers(self._response_headers(reply), now=time.time())
        self._pixmaps[key] = QPixmap.fromImage(image)
        self._metas[key] = fresh.meta
        self._network_failures = 0
        if fresh.store_disk:
            path = basemap.cache_path(self._provider_dir, *key)
            try:
                atomic_write_bytes(path, data)
                self._write_meta(basemap.meta_path(path), fresh.meta)
            except (OSError, HeightPipeError) as exc:
                logger.debug("cannot cache basemap tile %s: %s", key, exc)
        else:
            self._remove_stale_files(key)
        # Repaint only when the tile first becomes available or the response is fresh; this
        # avoids a repaint -> immediate-revalidation loop for max-age=0/no-cache responses.
        if not displayed or fresh.meta.is_fresh():
            self.tileReady.emit()

    @staticmethod
    def _write_meta(path: Path, meta: basemap_cache.TileMeta) -> None:
        try:
            basemap_cache.save_tile_meta(path, meta)
        except (OSError, HeightPipeError) as exc:
            logger.debug("cannot cache basemap metadata %s: %s", path, exc)

    def _remove_stale_files(self, key: tuple[int, int, int]) -> None:
        paths = [basemap.cache_path(self._provider_dir, *key)]
        if self._legacy_osm:
            paths.append(basemap.cache_path(self._cache_root, *key))
        for path in paths:
            for target in (path, basemap.meta_path(path)):
                with contextlib.suppress(OSError):
                    target.unlink(missing_ok=True)

    def _record_failure(self, key: tuple[int, int, int], error) -> None:
        self._failed.add(key)
        no_error = getattr(error, "NoError", 0)
        content_not_found = getattr(error, "ContentNotFoundError", 203)
        if error in (no_error, content_not_found):
            return  # a single missing tile does not mean we are offline
        self._network_failures += 1
        if self._network_failures >= MAX_NETWORK_FAILURES:
            logger.info("basemap unavailable (%s failed); using plain fallback", key)
            self._offline = True


_shared_store: BasemapTileStore | None = None


def shared_basemap_store(parent: QObject | None = None) -> BasemapTileStore:
    """Application-wide tile store (single cache, single network manager)."""
    global _shared_store
    if _shared_store is None:
        _shared_store = BasemapTileStore(parent=parent)
    return _shared_store


def reset_shared_basemap_store() -> None:
    """Drop the shared store (used by tests)."""
    global _shared_store
    _shared_store = None


__all__ = [
    "BasemapTileStore",
    "MAX_NETWORK_FAILURES",
    "PACKAGE_NAME",
    "build_tile_request",
    "package_version",
    "reset_shared_basemap_store",
    "shared_basemap_store",
    "user_agent",
]
