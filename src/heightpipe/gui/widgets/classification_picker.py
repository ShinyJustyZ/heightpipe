"""Checkable LiDAR classification histogram picker widget."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHeaderView, QTableWidget, QTableWidgetItem, QWidget


class ClassificationPicker(QTableWidget):
    """Histogram table with checkable code cells; emits the checked code list on change."""

    codesChanged = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(0, 4, parent)
        self.setHorizontalHeaderLabels(["Code", "ASPRS class", "Points", "Share"])
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.setMinimumHeight(126)
        self.setMaximumHeight(190)
        self._updating = False
        self.itemChanged.connect(self._on_item_changed)

    def set_rows(
        self, rows: Sequence[dict[str, Any]], checked_codes: set[int] | None = None
    ) -> None:
        """Populate histogram rows and optionally check selected classification codes."""
        chosen = set(checked_codes or set())
        self._updating = True
        self.setRowCount(len(rows))
        for index, row in enumerate(rows):
            code = int(row["code"])
            code_item = QTableWidgetItem(str(code))
            code_item.setFlags(code_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            code_item.setCheckState(
                Qt.CheckState.Checked if code in chosen else Qt.CheckState.Unchecked
            )
            self.setItem(index, 0, code_item)
            self.setItem(index, 1, QTableWidgetItem(str(row["name"])))
            self.setItem(index, 2, QTableWidgetItem(f"{int(row['count']):,}"))
            self.setItem(index, 3, QTableWidgetItem(f"{float(row['fraction']) * 100:.2f}%"))
        self._updating = False

    def set_checked_codes(self, codes: set[int]) -> None:
        """Update checkbox state without emitting codesChanged."""
        self._updating = True
        for row in range(self.rowCount()):
            item = self.item(row, 0)
            if item is None:
                continue
            item.setCheckState(
                Qt.CheckState.Checked if int(item.text()) in codes else Qt.CheckState.Unchecked
            )
        self._updating = False

    def checked_codes(self) -> list[int]:
        """Return the sorted list of checked classification codes."""
        codes: list[int] = []
        for row in range(self.rowCount()):
            item = self.item(row, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                codes.append(int(item.text()))
        return sorted(codes)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._updating or item.column() != 0:
            return
        self.codesChanged.emit(self.checked_codes())
