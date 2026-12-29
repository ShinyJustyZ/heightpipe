"""Virtual table model for the verify browser (no per-row QTableWidgetItem allocation)."""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from heightpipe.gui.controllers.verify_controller import TileBrowserRow

HEADERS = (
    "Tile",
    "Status",
    "Source error (m)",
    "QET1 grid error (m)",
    "NoData %",
    "Elevation range (m)",
    "Details",
)


def status_text(status: str) -> str:
    """Display text for a verify tile status."""
    return "OK" if status == "ok" else str(status).replace("_", " ")


def row_cell_text(row: TileBrowserRow, column: int) -> str:
    """Formatted text for one browser row/column."""
    if column == 0:
        return row.rel
    if column == 1:
        return status_text(row.status)
    if column == 2:
        return f"{row.source_max_error:.4f}" if row.source_max_error is not None else "—"
    if column == 3:
        return f"{row.qet1_grid_error:.6f}" if row.qet1_grid_error is not None else "—"
    if column == 4:
        return f"{row.nodata_fraction * 100:.1f}%" if row.nodata_fraction is not None else "—"
    if column == 5:
        if row.min_elevation is not None and row.max_elevation is not None:
            return f"{row.min_elevation:.2f}..{row.max_elevation:.2f}"
        return "—"
    return row.reason or status_text(row.status)


class VerifyTableModel(QAbstractTableModel):
    """Read-only virtual model over the currently filtered/sorted browser rows."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[TileBrowserRow] = []
        self._show_qet1 = True

    def set_show_qet1(self, show: bool) -> None:
        """Switch the hidden precision column's header wording (PNG mode has no QET1 relic)."""
        show = bool(show)
        if show == self._show_qet1:
            return
        self._show_qet1 = show
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 3, 3)

    def set_rows(self, rows: list[TileBrowserRow]) -> None:
        """Replace all rows with a single model reset (view only requests visible cells)."""
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()

    @property
    def rows(self) -> list[TileBrowserRow]:
        return self._rows

    def text_at(self, row: int, column: int) -> str:
        """Convenience text lookup for tests and detail panels."""
        if not 0 <= row < len(self._rows) or not 0 <= column < len(HEADERS):
            return ""
        return row_cell_text(self._rows[row], column)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0):
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
            and 0 <= section < len(HEADERS)
        ):
            if section == 3 and not self._show_qet1:
                return "Tile format precision (m)"
            return HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row_index, column = index.row(), index.column()
        if not (0 <= row_index < len(self._rows) and 0 <= column < len(HEADERS)):
            return None
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return row_cell_text(self._rows[row_index], column)
        return None


__all__ = ["HEADERS", "VerifyTableModel", "row_cell_text", "status_text"]
