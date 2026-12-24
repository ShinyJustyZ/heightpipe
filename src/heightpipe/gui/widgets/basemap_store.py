"""Async, disk-cached OpenStreetMap basemap tile store with offline fallback (Qt)."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QImage, QPixmap

from heightpipe.gui import basemap
from heightpipe.util.atomic import atomic_write_bytes

logger = logging.getLogger(__name__)

MAX_NETWORK_FAILURES = 3
USER_AGENT = "HeightPipe/0.1 (terrain tiler GUI; basemap tiles cached locally)"


class BasemapTileStore(QObject):
    """Serves basemap tiles from memory/disk cache and fetches missing ones asynchronously.

    Failures are swallowed: after a few network errors the store switches to offline mode and
    every map keeps working with its plain grid/background fallback.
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
        self._cache_dir = Path(cache_dir) if cache_dir is not None else basemap.default_cache_dir()
        self._url_template = url_template
        self._online = basemap.basemap_enabled_from_env() if online is None else bool(online)
        self._pixmaps: dict[tuple[int, int, int], QPixmap | None] = {}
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
        return self._cache_dir

    def pixmap(self, z: int, x: int, y: int) -> QPixmap | None:
        """Return a cached tile pixmap immediately, or None (a fetch may be scheduled)."""
        key = (int(z), int(x), int(y))
        if key in self._pixmaps:
            return self._pixmaps[key]
        cached = self._load_from_disk(key)
        if cached is not None:
            self._pixmaps[key] = cached
            return cached
        self._pixmaps[key] = None
        self._request(key)
        return None

    def _load_from_disk(self, key: tuple[int, int, int]) -> QPixmap | None:
        path = basemap.cache_path(self._cache_dir, *key)
        if not path.is_file():
            return None
        image = QImage(str(path))
        if image.isNull():
            return None
        return QPixmap.fromImage(image)

    def _request(self, key: tuple[int, int, int]) -> None:
        if self._offline or key in self._requested or key in self._failed:
            return
        manager = self._ensure_manager()
        if manager is None:
            return
        self._requested.add(key)
        z, x, y = key
        url = basemap.tile_url(self._url_template, z, x, y)
        try:
            from PySide6.QtNetwork import QNetworkRequest

            request = QNetworkRequest(QUrl(url))
            request.setRawHeader(b"User-Agent", USER_AGENT.encode("ascii"))
            request.setAttribute(
                QNetworkRequest.Attribute.RedirectPolicyAttribute,
                QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
            )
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

            error = reply.error()
            status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if error == reply.NetworkError.NoError and status in (None, 200):
                self._store_reply(key, bytes(reply.readAll()))
            else:
                self._requested.discard(key)
                self._record_failure(key, error)
        except Exception as exc:  # never let a basemap failure break a map
            logger.debug("basemap reply handling failed: %s", exc)
            self._requested.discard(key)
            self._failed.add(key)
        finally:
            reply.deleteLater()

    def _store_reply(self, key: tuple[int, int, int], data: bytes) -> None:
        self._requested.discard(key)
        image = QImage.fromData(data)
        if image.isNull():
            self._failed.add(key)
            return
        self._pixmaps[key] = QPixmap.fromImage(image)
        self._network_failures = 0
        try:
            path = basemap.cache_path(self._cache_dir, *key)
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(path, data)
        except OSError as exc:
            logger.debug("cannot cache basemap tile %s: %s", key, exc)
        self.tileReady.emit()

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
    "MAX_NETWORK_FAILURES",
    "BasemapTileStore",
    "reset_shared_basemap_store",
    "shared_basemap_store",
]
