"""Right-click coordinate menu: copy Google Maps lat, lon or BTE Minecraft X, Z."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from heightpipe.gui import basemap, map_coordinates

ACTION_GEOGRAPHIC = "geographic"
ACTION_MINECRAFT = "minecraft"
GEO_HINT = "Google Maps-style latitude, longitude (full decimal precision)"
MINECRAFT_HINT = (
    f"BTE Minecraft X, Z in blocks, rounded to {map_coordinates.MINECRAFT_DECIMALS} decimal places"
)


def build_coordinate_menu(
    coords: map_coordinates.MapCoordinates, parent: QWidget | None = None
) -> QMenu:
    """Build the coordinate copy menu; Minecraft is disabled when conversion failed."""
    menu = QMenu(parent)
    menu.setToolTipsVisible(True)
    geographic = QAction(f"Copy geographic coordinates: {coords.geographic_preview()}", menu)
    geographic.setData(ACTION_GEOGRAPHIC)
    geographic.setToolTip(f"{GEO_HINT}:\n{coords.geographic_text()}")
    menu.addAction(geographic)
    if coords.has_minecraft:
        minecraft = QAction(f"Copy Minecraft coordinates: {coords.minecraft_text()}", menu)
        minecraft.setData(ACTION_MINECRAFT)
        minecraft.setToolTip(f"{MINECRAFT_HINT}:\n{coords.minecraft_text()}")
        menu.addAction(minecraft)
    else:
        unavailable = menu.addAction(coords.minecraft_error or map_coordinates.MINECRAFT_FAILED)
        unavailable.setEnabled(False)
    return menu


def copy_coordinate_action(coords: map_coordinates.MapCoordinates, kind: str) -> str:
    """Copy one coordinate kind to the clipboard; return the status-bar message or ''."""
    if kind == ACTION_GEOGRAPHIC:
        text = coords.geographic_text()
        label = "geographic coordinates"
    elif kind == ACTION_MINECRAFT and coords.has_minecraft:
        text = coords.minecraft_text()
        label = "Minecraft coordinates"
    else:
        return ""
    clipboard = QApplication.clipboard()
    if clipboard is None:
        return ""
    clipboard.setText(text)
    return f"Copied {label}: {text}"


def _exec_menu(menu: QMenu, global_pos: QPoint) -> QAction | None:
    """Run the blocking popup; a separate seam keeps tests from entering its event loop."""
    return menu.exec(global_pos)


def show_coordinate_menu(
    transform: basemap.ViewTransform,
    pos: QPointF,
    parent: QWidget | None,
    global_pos: QPoint,
) -> str:
    """Map a screen click, show the coordinate menu, and copy the chosen value."""
    world_x, world_y = transform.screen_to_world(pos.x(), pos.y())
    coords = map_coordinates.coordinates_for_world(world_x, world_y)
    if coords is None:
        return ""
    menu = build_coordinate_menu(coords, parent)
    chosen_kind = ""
    try:
        chosen = _exec_menu(menu, global_pos)
        if chosen is not None:
            chosen_kind = str(chosen.data() or "")
    finally:
        menu.deleteLater()
    if not chosen_kind:
        return ""
    return copy_coordinate_action(coords, chosen_kind)


__all__ = [
    "ACTION_GEOGRAPHIC",
    "ACTION_MINECRAFT",
    "build_coordinate_menu",
    "copy_coordinate_action",
    "show_coordinate_menu",
]
