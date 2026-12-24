"""Offscreen Qt tests for clickable, unclipped basemap attribution overlays."""

from __future__ import annotations

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.core.models import Bounds  # noqa: E402
from heightpipe.gui import basemap  # noqa: E402
from heightpipe.gui.widgets import map_attribution  # noqa: E402
from heightpipe.gui.widgets.basemap_store import BasemapTileStore  # noqa: E402
from heightpipe.gui.widgets.footprint_view import FootprintView  # noqa: E402
from heightpipe.gui.widgets.map_view import MapView  # noqa: E402
from heightpipe.pipeline.planning import build_tile_plan  # noqa: E402
from heightpipe.pipeline.preview_stage import build_planned_map_model  # noqa: E402
from heightpipe.pipeline.source_footprint import SourceFootprint  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _store_with_legacy_tile(tmp_path):
    cache = tmp_path / "cache"
    tile = basemap.cache_path(cache, 1, 0, 0)
    tile.parent.mkdir(parents=True)
    Image.new("RGB", (256, 256), (12, 34, 56)).save(tile, format="PNG")
    return BasemapTileStore(cache, online=False)


def _assert_inside_view(view, overlay):
    rect = overlay.geometry()
    assert view.rect().contains(rect)
    assert rect.left() >= 0 and rect.top() >= 0
    assert rect.right() < view.width() and rect.bottom() < view.height()
    assert rect.width() > 0 and rect.height() > 0


def test_map_view_attribution_is_visible_clickable_and_unclipped(qapp, tmp_path, monkeypatch):
    store = _store_with_legacy_tile(tmp_path)
    view = MapView()
    view.resize(640, 260)
    view.show()
    plan = build_tile_plan(Bounds(0.1, 0.1, 179.9, 85.0), 1)
    view.set_model(build_planned_map_model(plan), planned=True)
    view.set_basemap(True, store)
    qapp.processEvents()
    assert not view.grab().isNull()
    qapp.processEvents()

    overlay = view.attribution_overlay
    assert overlay.isVisible()
    markup = overlay.text()
    assert "© OpenStreetMap contributors" in markup
    assert 'href="https://www.openstreetmap.org/copyright"' in markup
    assert 'href="https://www.openstreetmap.org/fixthemap"' in markup
    assert "Report a map issue" in markup
    assert "color: #93c5fd" in markup
    assert overlay.textInteractionFlags() & Qt.TextInteractionFlag.LinksAccessibleByMouse
    _assert_inside_view(view, overlay)

    opened: list[str] = []
    monkeypatch.setattr(
        map_attribution.QDesktopServices,
        "openUrl",
        lambda url: opened.append(url.toString()),
    )
    overlay.linkActivated.emit("https://www.openstreetmap.org/copyright")
    overlay.linkActivated.emit("https://www.openstreetmap.org/fixthemap")
    overlay.linkActivated.emit("javascript:alert(1)")
    assert opened == [
        "https://www.openstreetmap.org/copyright",
        "https://www.openstreetmap.org/fixthemap",
    ]

    view.resize(220, 240)
    qapp.processEvents()
    assert not view.grab().isNull()
    qapp.processEvents()
    _assert_inside_view(view, overlay)

    view.set_attribution("© Example Maps", "https://example.org/copyright", "")
    view.grab()
    qapp.processEvents()
    custom = overlay.text()
    assert "© Example Maps" in custom
    assert 'href="https://example.org/copyright"' in custom
    assert "fixthemap" not in custom
    assert "Report a map issue" not in custom

    view.set_basemap(False)
    qapp.processEvents()
    assert overlay.isVisible() is False
    view.close()


def test_overlay_placement_does_not_trigger_continuous_repaints(qapp, tmp_path):
    store = _store_with_legacy_tile(tmp_path)

    class CountingView(MapView):
        paints = 0

        def paintEvent(self, event):  # noqa: N802 - Qt override
            type(self).paints += 1
            super().paintEvent(event)

    view = CountingView()
    view.resize(640, 260)
    view.show()
    plan = build_tile_plan(Bounds(0.1, 0.1, 179.9, 85.0), 1)
    view.set_model(build_planned_map_model(plan), planned=True)
    view.set_basemap(True, store)
    deadline = time.time() + 0.4
    while time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    settled = CountingView.paints
    assert view.attribution_overlay.isVisible() and settled <= 3
    deadline = time.time() + 0.4
    while time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    assert CountingView.paints == settled
    view.close()


def test_footprint_view_gets_the_same_attribution_overlay(qapp, tmp_path):
    store = _store_with_legacy_tile(tmp_path)
    view = FootprintView()
    view.resize(640, 260)
    view.show()
    view.set_footprints(
        [
            SourceFootprint(
                label="dem.tif",
                path=tmp_path / "dem.tif",
                bounds=Bounds(0.1, 0.1, 170.0, 80.0),
                kind="raster",
                epsg=4326,
            )
        ]
    )
    view.set_basemap(True, store)
    qapp.processEvents()
    assert not view.grab().isNull()
    qapp.processEvents()
    overlay = view.attribution_overlay
    assert overlay.isVisible()
    assert "https://www.openstreetmap.org/copyright" in overlay.text()
    assert "https://www.openstreetmap.org/fixthemap" in overlay.text()
    _assert_inside_view(view, overlay)
    view.close()
