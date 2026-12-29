"""Main window: wizard shell (page stack), menus, settings dialog and background tasks."""

from __future__ import annotations

import logging
from dataclasses import replace

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from heightpipe.config import settings as settings_io
from heightpipe.config.settings import Settings
from heightpipe.core.errors import ConfigError
from heightpipe.core.logging_setup import configure_logging
from heightpipe.gui.basemap_request import package_version
from heightpipe.gui.pages.inspect_page import InspectPage
from heightpipe.gui.pages.lidar_page import LidarPage
from heightpipe.gui.pages.preview_page import PreviewPage
from heightpipe.gui.pages.run_page import RunPage
from heightpipe.gui.pages.source_page import SourcePage
from heightpipe.gui.pages.verify_page import VerifyPage
from heightpipe.gui.pages.zoom_page import ZoomPage
from heightpipe.gui.settings_dialog import SettingsDialog
from heightpipe.gui.state import WizardState
from heightpipe.gui.widgets.basemap_store import BasemapTileStore
from heightpipe.gui.widgets.map_pane import MapPane
from heightpipe.gui.widgets.splitter_handle import StyledSplitter
from heightpipe.gui.widgets.stepper import WizardStepper
from heightpipe.gui.widgets.wrapping import apply_wrapping_label_policy

logger = logging.getLogger(__name__)
STEP_TITLES = {
    "source": "Source",
    "inspect": "Inspect & fixes",
    "lidar": "LiDAR tuning",
    "zoom": "Zoom & format",
    "run": "Run",
    "preview": "Preview & map",
    "verify": "Verify report",
}
SHORT_STEP_TITLES = {
    "source": "Source",
    "inspect": "Inspect",
    "lidar": "LiDAR",
    "zoom": "Format",
    "run": "Run",
    "preview": "Preview",
    "verify": "Verify",
}


class MainWindow(QMainWindow):
    """Dynamic wizard: source → inspect → optional LiDAR tuning → zoom → run → preview → verify."""

    log_line = Signal(str)

    def __init__(self, settings: Settings | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("HeightPipe — raw heights to Terrarium PNG tiles + bounds.txt")
        self.resize(1000, 900)
        self.setMinimumSize(840, 620)
        loaded = settings if settings is not None else self._load_settings()
        self.state = WizardState(settings=self._normalize_gui_settings(loaded))
        self._basemap_store = BasemapTileStore(
            parent=self, url_template=self.state.settings.basemap_tile_url
        )
        self._busy = False
        self._settings_save_timer = QTimer(self)
        self._settings_save_timer.setSingleShot(True)
        self._settings_save_timer.setInterval(400)
        self._settings_save_timer.timeout.connect(self._save_settings)
        configure_logging(level=logging.INFO, stream=False, sink=self._emit_log)

        self.source_page = SourcePage(self.state)
        self.inspect_page = InspectPage(self.state)
        self.lidar_page = LidarPage(self.state)
        self.zoom_page = ZoomPage(self.state)
        self.run_page = RunPage(self.state)
        self.preview_page = PreviewPage(self.state)
        self.verify_page = VerifyPage(self.state)
        self.all_pages = [
            self.source_page,
            self.inspect_page,
            self.lidar_page,
            self.zoom_page,
            self.run_page,
            self.preview_page,
            self.verify_page,
        ]
        self._page_titles = {
            self.source_page: STEP_TITLES["source"],
            self.inspect_page: STEP_TITLES["inspect"],
            self.lidar_page: STEP_TITLES["lidar"],
            self.zoom_page: STEP_TITLES["zoom"],
            self.run_page: STEP_TITLES["run"],
            self.preview_page: STEP_TITLES["preview"],
            self.verify_page: STEP_TITLES["verify"],
        }
        self._page_short_titles = {
            self.source_page: SHORT_STEP_TITLES["source"],
            self.inspect_page: SHORT_STEP_TITLES["inspect"],
            self.lidar_page: SHORT_STEP_TITLES["lidar"],
            self.zoom_page: SHORT_STEP_TITLES["zoom"],
            self.run_page: SHORT_STEP_TITLES["run"],
            self.preview_page: SHORT_STEP_TITLES["preview"],
            self.verify_page: SHORT_STEP_TITLES["verify"],
        }
        for page in self.all_pages:
            apply_wrapping_label_policy(page)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setObjectName("appHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(28, 14, 28, 14)
        app_title = QLabel("HeightPipe")
        app_title.setObjectName("appTitle")
        app_subtitle = QLabel("Raw height data → web-mercator elevation tiles + bounds.txt")
        app_subtitle.setObjectName("appSubtitle")
        header_layout.addWidget(app_title)
        header_layout.addSpacing(14)
        header_layout.addWidget(app_subtitle)
        header_layout.addStretch(1)
        root.addWidget(header)
        self.stepper = WizardStepper()
        root.addWidget(self.stepper)

        self.stack = QStackedWidget()
        self.scroll_areas: list[QScrollArea] = []
        for page in self.all_pages:
            page.setObjectName("pageRoot")
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            scroll.setWidget(page)
            self.scroll_areas.append(scroll)
            self.stack.addWidget(scroll)

        self.map_pane = MapPane()
        self.map_pane.register_view("inspect", self.inspect_page.footprint_view)
        self.map_pane.register_view("zoom", self.zoom_page.map_view)
        self.map_pane.register_view("preview", self.preview_page.map_view)
        self.map_pane.register_view("verify", self.verify_page.map_view)
        self.map_pane.register_view("run", self.run_page.map_view)
        self._page_map_key: dict[QWidget, str | None] = {
            self.source_page: None,
            self.inspect_page: "inspect",
            self.lidar_page: None,
            self.zoom_page: "zoom",
            self.run_page: "run",
            self.preview_page: "preview",
            self.verify_page: "verify",
        }
        self._page_map_titles = {
            self.inspect_page: "Source footprint (WGS84)",
            self.zoom_page: "Planned map (before run)",
            self.run_page: "Tile map after run",
            self.preview_page: "Dataset map",
            self.verify_page: "Verify tile map",
        }
        self._page_empty_messages = {
            self.source_page: "Select a folder on the left to preview its location on the map.",
            self.lidar_page: (
                "Tune the LiDAR filter on the left with the before/after hillshades; the dataset "
                "map appears here after the DEM is prepared."
            ),
        }
        self.splitter = StyledSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(10)
        self.splitter.addWidget(self.stack)
        self.splitter.addWidget(self.map_pane)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setSizes([600, 400])
        root.addWidget(self.splitter, 1)

        nav = QWidget()
        nav.setObjectName("navBar")
        nav_layout = QHBoxLayout(nav)
        nav_layout.setContentsMargins(28, 10, 28, 10)
        self.back_button = QPushButton("← Back")
        self.back_button.clicked.connect(self._on_back)
        self.next_button = QPushButton("Next →")
        self.next_button.setObjectName("primaryButton")
        self.next_button.clicked.connect(self._on_next)
        nav_layout.addStretch(1)
        nav_layout.addWidget(self.back_button)
        nav_layout.addWidget(self.next_button)
        root.addWidget(nav)
        self.setCentralWidget(central)

        for page in self.all_pages:
            page.changed.connect(self._update_nav)
            page.busy_changed.connect(self._on_busy_changed)
            page.map_caption_changed.connect(self._on_map_caption_changed)
        self.map_pane.basemapToggled.connect(self._on_basemap_toggled)
        self.map_pane.opacityChanged.connect(self._on_opacity_changed)
        self.map_pane.tileOpacityChanged.connect(self._on_tile_opacity_changed)
        self.map_pane.coordinatesCopied.connect(self._on_coordinates_copied)
        self._apply_basemap_settings()
        self.map_pane.set_opacity(round(float(self.state.settings.basemap_opacity) * 100))
        self.map_pane.set_tile_opacity(round(float(self.state.settings.tile_opacity) * 100))
        self.run_page.debug_toggled.connect(self._set_debug_logging)
        self.log_line.connect(self.run_page.append_log)
        self._build_menu()
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().showMessage(self._settings_summary())
        self._go_to(0)

    @staticmethod
    def _load_settings() -> Settings:
        try:
            return settings_io.load()
        except ConfigError as exc:
            logger.warning("cannot load settings (%s); using defaults", exc)
            return Settings()

    @staticmethod
    def _normalize_gui_settings(settings: Settings) -> Settings:
        fmt = settings.effective_output_format(available=settings_io.qet1_available())
        return settings if fmt == settings.output_format else replace(settings, output_format=fmt)

    def _emit_log(self, line: str) -> None:
        self.log_line.emit(line)

    def _set_debug_logging(self, enabled: bool) -> None:
        level = logging.DEBUG if enabled else logging.INFO
        configure_logging(level=level, stream=False, sink=self._emit_log)
        logger.info("Debug logging %s.", "enabled" if enabled else "disabled")

    def _settings_summary(self) -> str:
        settings = self.state.settings
        workers = settings.workers if settings.workers is not None else "auto"
        fmt = settings.effective_output_format(available=settings_io.qet1_available())
        return (
            f"Default format: {fmt.upper()}  ·  Workers: {workers}  ·  "
            f"Resampling: {settings.resampling}"
        )

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        choose_action = QAction("&Choose source folder…", self)
        choose_action.setShortcut(QKeySequence.StandardKey.Open)
        choose_action.triggered.connect(self._choose_source)
        file_menu.addAction(choose_action)
        file_menu.addSeparator()
        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        tools_menu = self.menuBar().addMenu("&Tools")
        settings_action = QAction("&Settings…", self)
        settings_action.setShortcut(QKeySequence("Ctrl+,"))
        settings_action.triggered.connect(self.open_settings)
        tools_menu.addAction(settings_action)

        help_menu = self.menuBar().addMenu("&Help")
        about_action = QAction("&About HeightPipe", self)
        about_action.triggered.connect(self._show_about)
        help_menu.addAction(about_action)

    # ------------------------------------------------------------------ navigation
    def _current_page(self) -> QWidget:
        return self.all_pages[self.stack.currentIndex()]

    def _visible_pages(self) -> list[QWidget]:
        """Wizard pages in order; the LiDAR tuning page is auto-skipped for pure rasters."""
        return [
            page for page in self.all_pages if page is not self.lidar_page or self.state.has_lidar()
        ]

    def _go_to(self, visible_index: int) -> None:
        pages = self._visible_pages()
        index = max(0, min(len(pages) - 1, visible_index))
        target = pages[index]
        stack_index = self.all_pages.index(target)
        self.stack.setCurrentIndex(stack_index)
        target.on_enter()
        self.scroll_areas[stack_index].verticalScrollBar().setValue(0)
        self._sync_map_pane(target)
        self._update_nav()

    def _sync_map_pane(self, page: QWidget) -> None:
        key = self._page_map_key.get(page)
        if key is None:
            self.map_pane.show_empty(self._page_empty_messages.get(page, ""), "Map")
            self.map_pane.set_caption("")
            return
        self.map_pane.show_view(key, self._page_map_titles.get(page, "Map"))
        caption = page.map_caption() if hasattr(page, "map_caption") else ""
        self.map_pane.set_caption(caption)

    def _on_map_caption_changed(self, text: str) -> None:
        if self.sender() is self._current_page():
            self.map_pane.set_caption(text)

    def _on_basemap_toggled(self, checked: bool) -> None:
        self.state.settings = replace(self.state.settings, basemap_enabled=bool(checked))
        self._schedule_settings_save()

    def _on_opacity_changed(self, percent: int) -> None:
        opacity = max(0.0, min(1.0, float(percent) / 100.0))
        self.state.settings = replace(self.state.settings, basemap_opacity=opacity)
        self._schedule_settings_save()

    def _on_tile_opacity_changed(self, percent: int) -> None:
        opacity = max(0.0, min(1.0, float(percent) / 100.0))
        self.state.settings = replace(self.state.settings, tile_opacity=opacity)
        self._schedule_settings_save()

    def _on_coordinates_copied(self, message: str) -> None:
        self.statusBar().showMessage(message, 4000)

    def _schedule_settings_save(self) -> None:
        self._settings_save_timer.start()

    def _save_settings(self) -> None:
        try:
            settings_io.save(None, self.state.settings)
        except (ConfigError, OSError) as exc:
            logger.warning("cannot save settings (%s)", exc)

    def _update_nav(self) -> None:
        pages = self._visible_pages()
        current = self._current_page()
        if current not in pages:
            current = pages[min(len(pages) - 1, 1)]
        index = pages.index(current)
        for position, page in enumerate(pages, start=1):
            page.set_step_heading(f"{position} · {self._page_titles[page]}")
        self.stepper.set_state([self._page_short_titles[page] for page in pages], index)
        self.back_button.setEnabled(index > 0 and not self._busy)
        self.next_button.setVisible(index < len(pages) - 1)
        self.next_button.setEnabled(not self._busy)

    def _on_busy_changed(self, busy: bool) -> None:
        self._busy = bool(busy)
        self._update_nav()

    def _choose_source(self) -> None:
        if self._busy:
            return
        self._go_to(0)
        self.source_page._browse_source()  # noqa: SLF001 - same action as the Browse button

    def _on_next(self) -> None:
        if self._busy:
            return
        pages = self._visible_pages()
        page = self._current_page()
        index = pages.index(page)
        is_source = page is self.source_page
        old_key = (self.state.source_dir, self.state.output_root, self.state.name)
        page.apply()
        error = page.validate()
        if error:
            QMessageBox.warning(self, "Check this step", error)
            return
        if not page.on_leave():
            return
        if is_source:
            new_key = (self.state.source_dir, self.state.output_root, self.state.name)
            if new_key != old_key:
                self.state.invalidate_after_source_change()
        self._go_to(index + 1)

    def _on_back(self) -> None:
        if self._busy:
            return
        pages = self._visible_pages()
        page = self._current_page()
        if page not in pages:
            return
        index = pages.index(page)
        if index <= 0:
            return
        page.apply()
        if not page.on_leave():
            return
        self._go_to(index - 1)

    # ------------------------------------------------------------------ menu actions
    def _apply_basemap_settings(self) -> None:
        settings = self.state.settings
        self.map_pane.apply_basemap(settings.basemap_enabled, self._basemap_store)
        self.map_pane.apply_attribution(
            settings.basemap_attribution,
            settings.basemap_attribution_url,
            settings.basemap_issue_url,
        )

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.state.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.result_settings is not None:
            old = self.state.settings
            self.state.settings = self._normalize_gui_settings(dialog.result_settings)
            old_store = None
            if old.basemap_tile_url != self.state.settings.basemap_tile_url:
                old_store = self._basemap_store
                self._basemap_store = BasemapTileStore(
                    parent=self, url_template=self.state.settings.basemap_tile_url
                )
            self.statusBar().showMessage(self._settings_summary())
            self._apply_basemap_settings()
            if old_store is not None:
                old_store.deleteLater()
            self.map_pane.set_opacity(round(float(self.state.settings.basemap_opacity) * 100))
            self.map_pane.set_tile_opacity(round(float(self.state.settings.tile_opacity) * 100))
            current = self._current_page()
            if current in (
                self.inspect_page,
                self.zoom_page,
                self.run_page,
                self.lidar_page,
                self.preview_page,
                self.verify_page,
            ):
                current.refresh()
            self._sync_map_pane(current)

    def _show_about(self) -> None:
        message = (
            f"HeightPipe {package_version()}\n\n"
            "Turns height rasters (GeoTIFF/IMG) and classified LiDAR (LAS/LAZ) into "
            "web-mercator elevation tiles for Terra++ / TerraPlusMinus custom terrain "
            "datasets.\n\n"
            "Default output: Terrarium PNG tiles (256×256) — natively supported by "
            "TerraPlusMinus, TerraPlusPlus and other standard tools.\n"
        )
        if self.state.settings.show_advanced_qet1:
            message += (
                "Advanced QET1: compact binary tiles that need a custom loader — use Shiny's "
                "custom T+- builds; official T+- builds cannot read them.\n"
                "Output layout: <out>/<dataset>/bounds.txt + <zoom>/<x>/<y>.png|.qet1\n\n"
            )
        else:
            message += "Output layout: <out>/<dataset>/bounds.txt + <zoom>/<x>/<y>.png\n\n"
        message += "heights.json / heights.json5 are never read or written."
        QMessageBox.about(self, "About HeightPipe", message)

    def closeEvent(self, event: QCloseEvent) -> None:
        running = any(
            controller.is_running
            for controller in (
                self.inspect_page.controller,
                self.lidar_page.controller,
                self.run_page.controller,
                self.verify_page.controller,
            )
        )
        if running:
            answer = QMessageBox.question(
                self,
                "Task running",
                "A background task is still running. Cancel it and quit?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        for page in self.all_pages:
            page.shutdown()
        if self._settings_save_timer.isActive():
            self._settings_save_timer.stop()
            self._save_settings()
        event.accept()
