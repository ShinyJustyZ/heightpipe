"""Offscreen Qt tests for the right-click coordinate copy menu on map views."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

import pytest  # noqa: E402

pytest.importorskip("PySide6")
pytest.importorskip("terrapyconvert")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.config.settings import Settings  # noqa: E402
from heightpipe.core.models import Bounds  # noqa: E402
from heightpipe.gui import basemap, map_coordinates  # noqa: E402
from heightpipe.gui.main_window import MainWindow  # noqa: E402
from heightpipe.gui.widgets import map_canvas as map_canvas_module  # noqa: E402
from heightpipe.gui.widgets import map_context_menu as map_context_menu_module  # noqa: E402
from heightpipe.gui.widgets.map_canvas import MapCanvas  # noqa: E402
from heightpipe.gui.widgets.map_context_menu import (  # noqa: E402
    ACTION_GEOGRAPHIC,
    ACTION_MINECRAFT,
    build_coordinate_menu,
    copy_coordinate_action,
)
from heightpipe.gui.widgets.map_view import FootprintView  # noqa: E402
from heightpipe.pipeline.source_footprint import SourceFootprint  # noqa: E402

KAUNAS_LAT = 54.930432718281715
KAUNAS_LON = 23.98875819654678
KAUNAS_MINECRAFT_TEXT = "4609950.67, -5361554.18"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class _Canvas(MapCanvas):
    """Minimal content-bearing MapCanvas for right-click tests."""

    def __init__(self, has_content: bool = True) -> None:
        super().__init__()
        self._content = has_content

    def _has_content(self) -> bool:
        return self._content


def _mouse_event(kind: QEvent.Type, x: float, y: float, button, buttons) -> QMouseEvent:
    pos = QPointF(x, y)
    return QMouseEvent(kind, pos, pos, button, buttons, Qt.KeyboardModifier.NoModifier)


def _right_click(view: MapCanvas, screen: tuple[float, float]) -> None:
    x, y = screen
    view.mousePressEvent(
        _mouse_event(
            QEvent.Type.MouseButtonPress,
            x,
            y,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.RightButton,
        )
    )
    view.mouseReleaseEvent(
        _mouse_event(
            QEvent.Type.MouseButtonRelease,
            x,
            y,
            Qt.MouseButton.RightButton,
            Qt.MouseButton.NoButton,
        )
    )


def _center_on(view: MapCanvas, lat: float, lon: float) -> tuple[float, float]:
    world_x, world_y = basemap.lonlat_to_world(lon, lat)
    view.transform.width = float(view.width())
    view.transform.height = float(view.height())
    view.transform.center_x = world_x
    view.transform.center_y = world_y
    view.transform.scale = 2_000_000.0
    view._fit_mode = False  # noqa: SLF001
    view.update()
    return view.transform.world_to_screen(world_x, world_y)


def _choose(kind: str):
    def _choose_action(menu, _global_pos):
        return next(action for action in menu.actions() if action.data() == kind)

    return _choose_action


def _unexpected_menu(*_args, **_kwargs):
    raise AssertionError("the coordinate menu must not open")


def _kaunas_coordinates() -> map_coordinates.MapCoordinates:
    return map_coordinates.MapCoordinates(
        lat=KAUNAS_LAT,
        lon=KAUNAS_LON,
        minecraft_x=4609950.667868622,
        minecraft_z=-5361554.179854786,
    )


def test_coordinate_menu_previews_values_and_disables_unavailable_minecraft(qapp):
    menu = build_coordinate_menu(_kaunas_coordinates())
    actions = menu.actions()
    assert [action.data() for action in actions] == [ACTION_GEOGRAPHIC, ACTION_MINECRAFT]
    assert actions[0].text() == "Copy geographic coordinates: 54.930433, 23.988758"
    assert actions[1].text() == f"Copy Minecraft coordinates: {KAUNAS_MINECRAFT_TEXT}"
    assert "54.930432718281715" in actions[0].toolTip()
    assert "2 decimal places" in actions[1].toolTip()
    assert all(action.isEnabled() for action in actions)

    failed = map_coordinates.MapCoordinates(
        lat=KAUNAS_LAT, lon=KAUNAS_LON, minecraft_error=map_coordinates.MINECRAFT_FAILED
    )
    failed_menu = build_coordinate_menu(failed)
    failed_actions = failed_menu.actions()
    assert [action.data() for action in failed_actions] == [ACTION_GEOGRAPHIC, None]
    assert not failed_actions[1].isEnabled()
    assert failed_actions[1].text() == map_coordinates.MINECRAFT_FAILED
    menu.deleteLater()
    failed_menu.deleteLater()


def test_copy_coordinate_action_writes_google_maps_and_rounded_minecraft_text(qapp):
    coords = _kaunas_coordinates()
    message = copy_coordinate_action(coords, ACTION_GEOGRAPHIC)
    assert QApplication.clipboard().text() == "54.930432718281715, 23.98875819654678"
    assert message == "Copied geographic coordinates: 54.930432718281715, 23.98875819654678"

    message = copy_coordinate_action(coords, ACTION_MINECRAFT)
    assert QApplication.clipboard().text() == KAUNAS_MINECRAFT_TEXT
    assert message == f"Copied Minecraft coordinates: {KAUNAS_MINECRAFT_TEXT}"

    unavailable = map_coordinates.MapCoordinates(lat=1.0, lon=2.0)
    assert copy_coordinate_action(unavailable, ACTION_MINECRAFT) == ""
    assert QApplication.clipboard().text() == KAUNAS_MINECRAFT_TEXT


def test_right_click_copies_geographic_and_minecraft_coordinates(qapp, monkeypatch):
    view = _Canvas()
    view.resize(420, 300)
    view.show()
    qapp.processEvents()
    try:
        screen = _center_on(view, KAUNAS_LAT, KAUNAS_LON)
        lon, lat = basemap.world_to_lonlat(*basemap.lonlat_to_world(KAUNAS_LON, KAUNAS_LAT))
        expected_geo = f"{lat}, {lon}"
        copied: list[str] = []
        view.coordinatesCopied.connect(copied.append)

        monkeypatch.setattr(map_context_menu_module, "_exec_menu", _choose(ACTION_GEOGRAPHIC))
        _right_click(view, screen)
        assert QApplication.clipboard().text() == expected_geo
        assert copied[-1] == f"Copied geographic coordinates: {expected_geo}"

        monkeypatch.setattr(map_context_menu_module, "_exec_menu", _choose(ACTION_MINECRAFT))
        _right_click(view, screen)
        assert QApplication.clipboard().text() == KAUNAS_MINECRAFT_TEXT
        assert copied[-1] == f"Copied Minecraft coordinates: {KAUNAS_MINECRAFT_TEXT}"
    finally:
        view.close()


def test_right_drag_pans_without_opening_the_coordinate_menu(qapp, monkeypatch):
    view = _Canvas()
    view.resize(420, 300)
    view.show()
    qapp.processEvents()
    try:
        screen = _center_on(view, KAUNAS_LAT, KAUNAS_LON)
        before = (view.transform.center_x, view.transform.center_y)
        copied: list[str] = []
        view.coordinatesCopied.connect(copied.append)
        monkeypatch.setattr(map_canvas_module, "show_coordinate_menu", _unexpected_menu)
        x, y = screen
        view.mousePressEvent(
            _mouse_event(
                QEvent.Type.MouseButtonPress,
                x,
                y,
                Qt.MouseButton.RightButton,
                Qt.MouseButton.RightButton,
            )
        )
        view.mouseMoveEvent(
            _mouse_event(
                QEvent.Type.MouseMove,
                x + 40.0,
                y + 20.0,
                Qt.MouseButton.NoButton,
                Qt.MouseButton.RightButton,
            )
        )
        view.mouseReleaseEvent(
            _mouse_event(
                QEvent.Type.MouseButtonRelease,
                x + 40.0,
                y + 20.0,
                Qt.MouseButton.RightButton,
                Qt.MouseButton.NoButton,
            )
        )
        assert (view.transform.center_x, view.transform.center_y) != before
        assert copied == []
    finally:
        view.close()


def test_right_click_outside_the_world_or_on_empty_map_does_nothing(qapp, monkeypatch):
    view = _Canvas()
    view.resize(420, 300)
    view.show()
    qapp.processEvents()
    try:
        monkeypatch.setattr(map_context_menu_module, "_exec_menu", _unexpected_menu)
        QApplication.clipboard().setText("unchanged")
        copied: list[str] = []
        view.coordinatesCopied.connect(copied.append)
        view.transform.width = float(view.width())
        view.transform.height = float(view.height())
        view.transform.center_x = 1.2
        view.transform.center_y = 0.5
        view.transform.scale = 2_000_000.0
        view._fit_mode = False  # noqa: SLF001
        _right_click(view, view.transform.world_to_screen(1.2, 0.5))
        assert copied == []
        assert QApplication.clipboard().text() == "unchanged"
    finally:
        view.close()

    empty = _Canvas(has_content=False)
    empty.resize(420, 300)
    empty.show()
    qapp.processEvents()
    try:
        monkeypatch.setattr(map_context_menu_module, "_exec_menu", _unexpected_menu)
        _right_click(empty, (210.0, 150.0))
    finally:
        empty.close()


def test_footprint_view_inherits_right_click_coordinate_copy(qapp, monkeypatch, tmp_path):
    view = FootprintView()
    view.resize(420, 300)
    view.show()
    footprint = SourceFootprint(
        label="dem.tif",
        path=tmp_path / "dem.tif",
        bounds=Bounds(23.9, 54.9, 24.0, 54.95),
        kind="raster",
        epsg=4326,
    )
    try:
        view.set_footprints([footprint])
        qapp.processEvents()
        screen = _center_on(view, KAUNAS_LAT, KAUNAS_LON)
        copied: list[str] = []
        view.coordinatesCopied.connect(copied.append)
        monkeypatch.setattr(map_context_menu_module, "_exec_menu", _choose(ACTION_MINECRAFT))
        _right_click(view, screen)
        assert QApplication.clipboard().text() == KAUNAS_MINECRAFT_TEXT
        assert copied == [f"Copied Minecraft coordinates: {KAUNAS_MINECRAFT_TEXT}"]
    finally:
        view.close()


def test_map_pane_relays_coordinate_copies_to_the_status_bar(qapp):
    window = MainWindow(settings=Settings(basemap_enabled=False))
    try:
        seen: list[str] = []
        window.map_pane.coordinatesCopied.connect(seen.append)
        message = f"Copied Minecraft coordinates: {KAUNAS_MINECRAFT_TEXT}"
        window.zoom_page.map_view.coordinatesCopied.emit(message)
        qapp.processEvents()
        assert seen == [message]
        assert window.statusBar().currentMessage() == message
    finally:
        window.close()
