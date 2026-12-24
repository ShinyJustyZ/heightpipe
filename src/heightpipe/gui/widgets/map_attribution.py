"""Clickable map attribution overlay (credit link + report-issues link)."""

from __future__ import annotations

import html
import re

from PySide6.QtCore import QRect, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QPalette
from PySide6.QtWidgets import QLabel

LINK_COLOR = "#93c5fd"
_LINK_STYLE = f'style="color: {LINK_COLOR}; text-decoration: none;"'


class MapAttribution(QLabel):
    """Rich-text attribution badge kept inside the MapCanvas viewport."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("mapAttribution")
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.setOpenExternalLinks(False)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setStyleSheet(
            "QLabel#mapAttribution { background-color: rgba(15, 23, 42, 215); "
            "color: #e2e8f0; border-radius: 4px; padding: 2px 6px; }"
        )
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Link, QColor(LINK_COLOR))
        palette.setColor(QPalette.ColorRole.LinkVisited, QColor(LINK_COLOR))
        self.setPalette(palette)
        self.linkActivated.connect(self._open_link)
        self._markup = ""
        self._natural_width = 0
        self._placed_size: tuple[int, int] | None = None
        self.hide()

    def set_credits(self, attribution: str, attribution_url: str, issue_url: str = "") -> None:
        """Show the provider credit (linked when a URL is set) and optional issue link."""
        parts = [self._credit_html(str(attribution), str(attribution_url))]
        if _is_http_url(issue_url):
            parts.append(
                f'<a href="{html.escape(issue_url, quote=True)}" {_LINK_STYLE}>'
                "Report a map issue</a>"
            )
        self._set_markup("Basemap " + " · ".join(parts))

    def set_offline(self) -> None:
        """Show the offline fallback notice instead of the provider credit."""
        self._set_markup("Basemap offline — plain grid fallback")

    def place(self, viewport_width: int, viewport_height: int) -> None:
        """Position the badge bottom-right, wrapping inside the viewport so it is never clipped."""
        size = (int(viewport_width), int(viewport_height))
        if self._placed_size == size and self.isVisible():
            return
        self._placed_size = size
        max_width = max(40, int(viewport_width) - 12)
        if self.maximumWidth() != max_width:
            self.setMaximumWidth(max_width)
        width = min(max_width, max(1, self.sizeHint().width(), self._natural_width))
        height = self.heightForWidth(width)
        if height <= 0:
            height = max(1, self.sizeHint().height())
        height = max(1, min(int(viewport_height) - 12, height))
        x = max(6, int(viewport_width) - width - 6)
        y = max(6, int(viewport_height) - height - 6)
        target = QRect(x, y, width, height)
        if self.geometry() != target:
            self.setGeometry(target)
        if not self.isVisible():
            self.show()
            self.raise_()

    def _set_markup(self, markup: str) -> None:
        if markup == self._markup:
            return
        self._markup = markup
        plain = html.unescape(re.sub(r"<[^>]+>", "", markup))
        self._natural_width = QFontMetrics(self.font()).horizontalAdvance(plain) + 18
        self.setText(markup)
        self._placed_size = None

    @staticmethod
    def _credit_html(text: str, url: str) -> str:
        escaped = html.escape(text)
        if _is_http_url(url):
            return f'<a href="{html.escape(url, quote=True)}" {_LINK_STYLE}>{escaped}</a>'
        return escaped

    def _open_link(self, url: str) -> None:
        if _is_http_url(url):
            QDesktopServices.openUrl(QUrl(url))


def _is_http_url(value: str) -> bool:
    text = str(value or "").strip().lower()
    return text.startswith("https://") or text.startswith("http://")


__all__ = ["MapAttribution"]
