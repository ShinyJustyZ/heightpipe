"""Local-server integration tests for basemap tile caching, revalidation and persistence."""

from __future__ import annotations

import io
import os
import threading
import time
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version as package_metadata_version

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.gui import basemap, basemap_cache  # noqa: E402
from heightpipe.gui.widgets.basemap_store import (  # noqa: E402
    BasemapTileStore,
    build_tile_request,
    package_version,
    user_agent,
)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _png(color: tuple[int, int, int] = (12, 34, 56)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (256, 256), color).save(buf, format="PNG")
    return buf.getvalue()


def _response(status: int = 200, body: bytes = b"", headers: dict[str, str] | None = None):
    return {"status": status, "body": body, "headers": dict(headers or {})}


class TileTestServer:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.queues: dict[str, list[dict]] = {}
        self.default = _response(200, _png())
        self.template = ""
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args) -> None:  # noqa: D401 - quiet test server
                pass

            def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
                outer.requests.append(
                    {
                        "path": self.path,
                        "headers": {k: v for k, v in self.headers.items()},
                        "version": self.request_version,
                    }
                )
                queue = outer.queues.get(self.path)
                spec = queue.pop(0) if queue else outer.default
                if callable(spec):
                    spec = spec(outer.requests[-1])
                body = bytes(spec.get("body", b""))
                self.send_response(int(spec.get("status", 200)))
                for key, value in spec.get("headers", {}).items():
                    self.send_header(key, str(value))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        self._server = server
        self._thread = threading.Thread(target=server.serve_forever, daemon=True)
        self._thread.start()
        self.template = f"http://127.0.0.1:{server.server_port}/tile/{{z}}/{{x}}/{{y}}.png"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


@pytest.fixture
def tile_server():
    server = TileTestServer()
    server.start()
    yield server
    server.stop()


def _wait_until(qapp: QApplication, predicate, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        qapp.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return bool(predicate())


def _pump(qapp: QApplication, seconds: float = 0.25) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.01)


def _header(request: dict, name: str) -> str | None:
    for key, value in request["headers"].items():
        if key.lower() == name.lower():
            return value
    return None


def _tile_path(store: BasemapTileStore, z: int, x: int, y: int):
    return basemap.provider_tile_path(store.cache_dir, store.url_template, z, x, y)


def test_fresh_tile_is_reused_without_request_across_restart(qapp, tmp_path, tile_server):
    png = _png()
    tile_server.queues["/tile/1/2/3.png"] = [
        _response(200, png, {"Cache-Control": "max-age=3600", "ETag": '"v1"'})
    ]
    store = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert store.pixmap(1, 2, 3) is None
    tile_file = _tile_path(store, 1, 2, 3)
    meta_file = basemap.meta_path(tile_file)
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 1 and meta_file.is_file())
    pixmap = store.pixmap(1, 2, 3)
    assert pixmap is not None and pixmap.width() == 256
    meta = basemap_cache.load_tile_meta(meta_file)
    assert meta is not None and meta.etag == '"v1"'
    assert meta.expires_at > time.time() + 3000
    assert tile_file.read_bytes() == png

    request = tile_server.requests[0]
    assert _header(request, "User-Agent") == user_agent()
    assert _header(request, "If-None-Match") is None
    assert _header(request, "If-Modified-Since") is None
    assert package_version() == package_metadata_version("heightpipe")

    _pump(qapp)
    assert len(tile_server.requests) == 1
    restarted = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert restarted.pixmap(1, 2, 3) is not None
    _pump(qapp)
    assert len(tile_server.requests) == 1


def test_expired_tile_revalidates_with_conditionals_and_304_updates_expiry(
    qapp, tmp_path, tile_server
):
    png = _png((10, 20, 30))
    last_modified = "Wed, 21 Oct 2015 07:28:00 GMT"
    tile_server.queues["/tile/2/4/5.png"] = [
        _response(
            200,
            png,
            {
                "Cache-Control": "max-age=0",
                "ETag": '"v1"',
                "Last-Modified": last_modified,
            },
        ),
        _response(304, b"", {"Cache-Control": "max-age=3600", "ETag": '"v1"'}),
    ]
    store = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert store.pixmap(2, 4, 5) is None
    tile_file = _tile_path(store, 2, 4, 5)
    meta_file = basemap.meta_path(tile_file)
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 1 and meta_file.is_file())
    first_meta = basemap_cache.load_tile_meta(meta_file)
    assert first_meta is not None
    assert first_meta.etag == '"v1"'
    assert first_meta.expires_at <= time.time()
    assert _header(tile_server.requests[0], "If-None-Match") is None

    # Calling pixmap again returns the stale tile immediately and schedules a conditional GET.
    cached = store.pixmap(2, 4, 5)
    assert cached is not None and cached.width() == 256
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 2)
    second = tile_server.requests[1]
    assert _header(second, "If-None-Match") == '"v1"'
    assert _header(second, "If-Modified-Since") == last_modified
    assert _wait_until(
        qapp,
        lambda: (
            (basemap_cache.load_tile_meta(meta_file) or first_meta).expires_at > time.time() + 3000
        ),
    )
    updated = basemap_cache.load_tile_meta(meta_file)
    assert updated is not None and updated.etag == '"v1"'
    assert tile_file.read_bytes() == png  # 304 kept the image bytes

    _pump(qapp)
    assert len(tile_server.requests) == 2
    assert store.pixmap(2, 4, 5) is not None
    _pump(qapp)
    assert len(tile_server.requests) == 2

    restarted = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert restarted.pixmap(2, 4, 5) is not None
    _pump(qapp)
    assert len(tile_server.requests) == 2


def test_expired_tile_updated_200_replaces_image_and_validators(qapp, tmp_path, tile_server):
    png_a = _png((10, 20, 30))
    png_b = _png((40, 50, 60))
    tile_server.queues["/tile/3/6/7.png"] = [
        _response(200, png_a, {"Cache-Control": "max-age=0", "ETag": '"v1"'}),
        _response(
            200,
            png_b,
            {
                "Cache-Control": "max-age=600",
                "ETag": '"v2"',
                "Last-Modified": "Thu, 22 Oct 2015 07:28:00 GMT",
            },
        ),
    ]
    store = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert store.pixmap(3, 6, 7) is None
    tile_file = _tile_path(store, 3, 6, 7)
    meta_file = basemap.meta_path(tile_file)
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 1 and meta_file.is_file())
    assert tile_file.read_bytes() == png_a

    assert store.pixmap(3, 6, 7) is not None
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 2)
    assert _header(tile_server.requests[1], "If-None-Match") == '"v1"'
    assert _wait_until(
        qapp,
        lambda: (
            tile_file.read_bytes() == png_b
            and meta_file.is_file()
            and (basemap_cache.load_tile_meta(meta_file) or basemap_cache.TileMeta(0, 0)).etag
            == '"v2"'
        ),
    )
    meta = basemap_cache.load_tile_meta(meta_file)
    assert meta is not None and meta.etag == '"v2"'
    assert meta.last_modified == "Thu, 22 Oct 2015 07:28:00 GMT"
    assert meta.expires_at > time.time() + 500

    _pump(qapp)
    assert len(tile_server.requests) == 2
    restarted = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert restarted.pixmap(3, 6, 7) is not None
    _pump(qapp)
    assert len(tile_server.requests) == 2
    assert tile_file.read_bytes() == png_b


def test_missing_cache_headers_defaults_to_seven_days_and_persists(qapp, tmp_path, tile_server):
    png = _png()
    tile_server.queues["/tile/4/8/9.png"] = [_response(200, png, {})]
    store = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert store.pixmap(4, 8, 9) is None
    tile_file = _tile_path(store, 4, 8, 9)
    meta_file = basemap.meta_path(tile_file)
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 1 and meta_file.is_file())
    meta = basemap_cache.load_tile_meta(meta_file)
    assert meta is not None
    assert meta.expires_at - meta.fetched_at == pytest.approx(7 * 24 * 3600, abs=1.0)
    assert meta.expires_at > time.time() + 6 * 24 * 3600

    restarted = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert restarted.pixmap(4, 8, 9) is not None
    _pump(qapp)
    assert len(tile_server.requests) == 1


def test_expires_header_controls_freshness(qapp, tmp_path, tile_server):
    png = _png()
    expires_at = time.time() + 1800
    tile_server.queues["/tile/5/10/11.png"] = [
        _response(200, png, {"Expires": formatdate(expires_at, usegmt=True)})
    ]
    store = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert store.pixmap(5, 10, 11) is None
    meta_file = basemap.meta_path(_tile_path(store, 5, 10, 11))
    assert _wait_until(qapp, lambda: len(tile_server.requests) == 1 and meta_file.is_file())
    meta = basemap_cache.load_tile_meta(meta_file)
    assert meta is not None and meta.expires_at == pytest.approx(expires_at, abs=2.0)
    restarted = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    assert restarted.pixmap(5, 10, 11) is not None
    _pump(qapp)
    assert len(tile_server.requests) == 1


def test_immediately_expired_responses_do_not_repaint_loop(qapp, tmp_path, tile_server):
    png = _png()
    tile_server.default = lambda _request: _response(
        200, png, {"Cache-Control": "max-age=0", "ETag": '"v1"'}
    )
    store = BasemapTileStore(tmp_path / "cache", online=True, url_template=tile_server.template)
    store.tileReady.connect(lambda: store.pixmap(0, 0, 0))  # emulate MapCanvas repaint
    assert store.pixmap(0, 0, 0) is None
    assert _wait_until(qapp, lambda: len(tile_server.requests) >= 1)
    _pump(qapp, 0.8)
    assert len(tile_server.requests) == 2
    assert _header(tile_server.requests[1], "If-None-Match") == '"v1"'


def test_build_tile_request_sets_conditionals_and_allows_http2():
    from PySide6.QtNetwork import QNetworkRequest

    meta = basemap_cache.TileMeta(
        expires_at=0.0,
        fetched_at=0.0,
        etag='"etag-1"',
        last_modified="Wed, 21 Oct 2015 07:28:00 GMT",
    )
    request = build_tile_request("https://tile.openstreetmap.org/1/2/3.png", meta)
    assert request.url().toString() == "https://tile.openstreetmap.org/1/2/3.png"
    assert request.attribute(QNetworkRequest.Attribute.Http2AllowedAttribute) is True
    assert bytes(request.rawHeader("User-Agent")).decode("ascii") == user_agent()
    assert bytes(request.rawHeader("If-None-Match")).decode("ascii") == '"etag-1"'
    assert (
        bytes(request.rawHeader("If-Modified-Since")).decode("ascii")
        == "Wed, 21 Oct 2015 07:28:00 GMT"
    )
    assert bytes(request.rawHeader("Referer")) == b""
    assert bytes(request.rawHeader("Cache-Control")) == b""
