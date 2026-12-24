"""Outgoing Qt request construction and User-Agent for basemap tiles."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from PySide6.QtCore import QUrl

from heightpipe.gui import basemap_cache

PACKAGE_NAME = "heightpipe"


def package_version() -> str:
    """Return the installed HeightPipe package version for the User-Agent."""
    try:
        return version(PACKAGE_NAME)
    except PackageNotFoundError:
        return "unknown"


def user_agent() -> str:
    """User-Agent identifying HeightPipe and its version (contact URL still pending)."""
    return f"HeightPipe/{package_version()} (terrain tiler GUI; basemap tiles cached locally)"


def build_tile_request(url: str, meta: basemap_cache.TileMeta | None = None):
    """Build the Qt request for one tile, adding conditional validators when revalidating."""
    from PySide6.QtNetwork import QNetworkRequest

    request = QNetworkRequest(QUrl(url))
    request.setRawHeader(b"User-Agent", user_agent().encode("ascii", "replace"))
    request.setAttribute(
        QNetworkRequest.Attribute.RedirectPolicyAttribute,
        QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
    )
    # Allow HTTP/2 when the Qt TLS backend and the server support ALPN h2.
    request.setAttribute(QNetworkRequest.Attribute.Http2AllowedAttribute, True)
    if meta is not None:
        if meta.etag:
            request.setRawHeader(b"If-None-Match", meta.etag.encode("latin-1", "replace"))
        if meta.last_modified:
            request.setRawHeader(
                b"If-Modified-Since", meta.last_modified.encode("latin-1", "replace")
            )
    return request


def request_header_debug(request) -> str:
    """Format a request's raw headers for debug logging."""
    parts: list[str] = []
    for raw_name in request.rawHeaderList():
        name = bytes(raw_name).decode("latin-1")
        value = bytes(request.rawHeader(name)).decode("latin-1")
        parts.append(f"{name}: {value}")
    return "; ".join(parts)


__all__ = [
    "PACKAGE_NAME",
    "build_tile_request",
    "package_version",
    "request_header_debug",
    "user_agent",
]
