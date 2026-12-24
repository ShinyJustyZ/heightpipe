"""Wizard page 1: source folder, dataset name and output folder."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from heightpipe.core.paths import validate_dataset_name
from heightpipe.gui.pages.base import WizardPage
from heightpipe.gui.state import WizardState

BROWSE_BUTTON_WIDTH = 96


class SourcePage(WizardPage):
    """Pick the folder that holds the heights, the dataset name and the output root."""

    def __init__(self, state: WizardState, parent: QWidget | None = None) -> None:
        super().__init__(state, parent)
        self._auto_name = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(8)

        title = QLabel("1 · Source data")
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        intro = QLabel(
            "Choose a folder containing height rasters (.tif, .tiff, .img) and/or classified "
            "LiDAR point clouds (.las, .laz). Sub-folders are scanned recursively. Source files "
            "are never modified — fixes are applied to working copies only."
        )
        intro.setWordWrap(True)
        intro.setObjectName("pageIntro")
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText("Folder with .tif/.tiff/.img and/or .las/.laz files")
        source_browse = QPushButton("Browse…")
        source_browse.setFixedWidth(BROWSE_BUTTON_WIDTH)
        source_browse.clicked.connect(self._browse_source)
        source_row = QHBoxLayout()
        source_row.addWidget(self.source_edit, 1)
        source_row.addWidget(source_browse)
        form.addRow("Source folder:", source_row)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Output dataset name, e.g. MyTerrain")
        name_row = QHBoxLayout()
        name_row.addWidget(self.name_edit, 1)
        name_row.addSpacing(BROWSE_BUTTON_WIDTH)
        form.addRow("Dataset name:", name_row)

        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Output root folder (tiles + bounds.txt)")
        output_browse = QPushButton("Browse…")
        output_browse.setFixedWidth(BROWSE_BUTTON_WIDTH)
        output_browse.clicked.connect(self._browse_output)
        output_row = QHBoxLayout()
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(output_browse)
        form.addRow("Output folder:", output_row)
        layout.addLayout(form)

        self.output_hint = QLabel()
        self.output_hint.setObjectName("hintLabel")
        self.output_hint.setWordWrap(True)
        layout.addWidget(self.output_hint)

        self.status_label = QLabel()
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

        self.source_edit.textChanged.connect(self._on_changed)
        self.source_edit.editingFinished.connect(self._normalize_source_text)
        self.name_edit.textChanged.connect(self._on_changed)
        self.output_edit.textChanged.connect(self._on_changed)
        self.output_edit.editingFinished.connect(self._normalize_output_text)
        self.refresh()

    def _normalize_source_text(self) -> None:
        text = self.source_edit.text().strip()
        if text:
            normalized = str(Path(text))
            if normalized != self.source_edit.text():
                self.source_edit.setText(normalized)

    def _normalize_output_text(self) -> None:
        text = self.output_edit.text().strip()
        if text:
            normalized = str(Path(text))
            if normalized != self.output_edit.text():
                self.output_edit.setText(normalized)

    def refresh(self) -> None:
        if self.state.source_dir is not None:
            self.source_edit.blockSignals(True)
            self.source_edit.setText(str(Path(self.state.source_dir)))
            self.source_edit.blockSignals(False)
        if self.state.name:
            self.name_edit.blockSignals(True)
            self.name_edit.setText(self.state.name)
            self.name_edit.blockSignals(False)
        self.output_edit.blockSignals(True)
        self.output_edit.setText(str(Path(self.state.output_root)))
        self.output_edit.blockSignals(False)
        self._update_hint()

    def _browse_source(self) -> None:
        start = self.source_edit.text().strip() or str(Path.cwd())
        chosen = QFileDialog.getExistingDirectory(self, "Choose source folder", start)
        if not chosen:
            return
        chosen_path = str(Path(chosen))
        self.source_edit.setText(chosen_path)
        folder_name = Path(chosen_path).name
        current_name = self.name_edit.text().strip()
        if not current_name or current_name == self._auto_name:
            self.name_edit.setText(folder_name)
            self._auto_name = folder_name

    def _browse_output(self) -> None:
        start = self.output_edit.text().strip() or str(Path.cwd())
        chosen = QFileDialog.getExistingDirectory(self, "Choose output folder", start)
        if chosen:
            self.output_edit.setText(str(Path(chosen)))

    def _on_changed(self, *_args: object) -> None:
        self._update_hint()
        self.changed.emit()

    def _update_hint(self) -> None:
        root = self.output_edit.text().strip() or "out"
        name = self.name_edit.text().strip() or "<dataset>"
        self.output_hint.setText(f"Output goes to {Path(root) / name} (bounds.txt + tile folders).")
        source_text = self.source_edit.text().strip()
        if not source_text:
            self.status_label.setText("Pick a source folder to begin.")
            self.status_label.setProperty("tone", "neutral")
        elif not Path(source_text).is_dir():
            self.status_label.setText(f"Source folder does not exist: {source_text}")
            self.status_label.setProperty("tone", "error")
        else:
            self.status_label.setText("Source folder found. Click Next to inspect it.")
            self.status_label.setProperty("tone", "ok")
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)

    def validate(self) -> str | None:
        source_text = self.source_edit.text().strip()
        if not source_text:
            return "Choose a source folder first."
        source = Path(source_text).expanduser()
        if not source.exists():
            return f"Source folder does not exist:\n{source}"
        if not source.is_dir():
            return f"Source path is not a folder:\n{source}"
        name = self.name_edit.text().strip()
        try:
            validate_dataset_name(name)
        except ValueError as exc:
            return f"{exc}\n\nUse a simple folder name without slashes or special characters."
        output_text = self.output_edit.text().strip()
        if not output_text:
            return "Choose an output folder."
        output_root = Path(output_text).expanduser()
        if output_root.exists() and not output_root.is_dir():
            return f"Output path exists and is not a folder:\n{output_root}"
        return None

    def apply(self) -> None:
        """Copy the widget values into the shared wizard state."""
        self.state.source_dir = Path(self.source_edit.text().strip()).expanduser().resolve()
        self.state.output_root = Path(self.output_edit.text().strip()).expanduser()
        self.state.name = self.name_edit.text().strip()
