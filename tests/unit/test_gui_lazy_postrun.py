"""Stage 4 tests: lazy preview model/loader, virtual verify table, map bucket cache, heartbeat."""

from __future__ import annotations

import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from heightpipe.config.settings import Settings  # noqa: E402
from heightpipe.core.models import Bounds  # noqa: E402
from heightpipe.gui.pages.preview_page import PreviewPage  # noqa: E402
from heightpipe.gui.pages.run_page import RunPage  # noqa: E402
from heightpipe.gui.pages.verify_page import VerifyPage  # noqa: E402
from heightpipe.gui.state import WizardState  # noqa: E402
from heightpipe.gui.widgets.map_buckets import build_bucket_cache  # noqa: E402
from heightpipe.gui.widgets.map_view import MapView  # noqa: E402
from heightpipe.pipeline.planning import build_tile_plan  # noqa: E402
from heightpipe.pipeline.preview_stage import (  # noqa: E402
    STATUS_EMPTY,
    STATUS_FAILED,
    STATUS_MISSING,
    STATUS_OVERFLOW,
    STATUS_READY,
    DatasetPreviewModel,
    TileMapEntry,
    build_preview_model,
    build_status_map_model,
)
from heightpipe.pipeline.verify_checks import VerifyReport  # noqa: E402
from heightpipe.pipeline.verify_tiles import TileVerifyResult  # noqa: E402
from heightpipe.tiling.state import fresh_state, save_state, state_path  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def _prepared(bounds: Bounds, zoom: int = 16):
    return SimpleNamespace(
        bounds=bounds,
        resolution_m=1.0,
        suggested_zoom=zoom,
        zoom=zoom,
        dem_vrt=Path("dem.vrt"),
        name="Demo",
        source_dir=Path("."),
        work_dir=Path("."),
        dem_dir=Path("."),
        org_vrt=Path("org.vrt"),
        dataset_json=Path("dataset.json"),
        working_files=(),
        crs_epsg=4326,
    )


def test_compact_preview_model_handles_huge_plan_without_tile_records(tmp_path):
    bounds = Bounds(10.0, 59.0, 11.0, 60.0)
    from heightpipe.core.models import TileRange
    from heightpipe.tiling.plan import TilePlan

    plan = TilePlan(zoom=10, bounds=bounds, tile_range=TileRange(10, 0, 999, 0, 999))
    ds = tmp_path / "Huge"
    started = time.perf_counter()
    model = build_preview_model(ds, plan, "png")
    assert time.perf_counter() - started < 1.0
    assert model.compact and model.entries == () and model.total_tiles == 1_000_000
    assert model.counts == {
        STATUS_READY: 0,
        STATUS_EMPTY: 0,
        STATUS_OVERFLOW: 0,
        STATUS_FAILED: 0,
        STATUS_MISSING: 1_000_000,
    }
    assert model.status_at(999, 999) == STATUS_MISSING
    assert model.entry(500, 500).status == STATUS_MISSING
    assert model.to_dict()["entries"] == []


def test_compact_preview_model_counts_overlap_precedence(tmp_path):
    bounds = Bounds(10.0, 59.0, 11.0, 60.0)
    from heightpipe.core.models import TileRange
    from heightpipe.formats.registry import get_format
    from heightpipe.tiling.plan import TilePlan

    plan = TilePlan(zoom=1, bounds=bounds, tile_range=TileRange(1, 0, 2, 0, 1))
    ds = tmp_path / "DS"
    settings = Settings(resolution=8)
    elev = [[1.0] * 8 for _ in range(8)]
    import numpy as np

    get_format("png").encode(
        np.array(elev), np.zeros((8, 8), dtype=bool), ds / "1" / "0" / "0.png", settings
    )
    state = fresh_state(1, "png", 4, 8, 6)
    state.add_empty(0, 1)
    state.add_empty(0, 0)  # overridden by ready tile on disk
    state.failures = [
        {"x": 1, "y": 1, "kind": "overflow", "reason": "high"},
        {"x": 1, "y": 0, "kind": "error", "reason": "bad"},
    ]
    state.tiles_failed = 2
    save_state(state_path(ds), state)
    model = build_preview_model(ds, plan, "png")
    assert model.counts == {
        STATUS_READY: 1,
        STATUS_EMPTY: 1,
        STATUS_OVERFLOW: 1,
        STATUS_FAILED: 1,
        STATUS_MISSING: 2,
    }
    assert model.entry(0, 0).status == STATUS_READY and model.entry(0, 0).size_bytes > 0
    assert model.entry(1, 1).status == STATUS_OVERFLOW
    assert model.entry(1, 0).status == STATUS_FAILED
    assert model.entry(0, 1).status == STATUS_EMPTY
    assert model.first_entry(STATUS_READY).x == 0
    assert model.first_entry(STATUS_OVERFLOW).status == STATUS_OVERFLOW


def test_bucket_cache_precomputed_once_and_repaint_uses_cache(qapp, monkeypatch):
    bounds = Bounds(10.0, 59.0, 10.1, 59.1)
    plan = build_tile_plan(bounds, 17)
    assert plan.tile_count > 100
    entries = [
        TileMapEntry(x=x, y=y, status="ok" if (x + y) % 4 else "empty")
        for x, y in plan.iter_tiles()
    ]
    model = build_status_map_model(Path("out/Demo"), plan, "png", entries)
    cache = build_bucket_cache(model)
    assert cache is not None and cache.max_level >= 1 and cache.levels
    assert cache.bucket_map(1)
    view = MapView()
    view.resize(360, 420)
    view.show()
    qapp.processEvents()
    try:
        view.set_model(model)
        assert view._bucket_builds == 1  # noqa: SLF001
        view.set_model(model, selected=(plan.tile_range.min_x, plan.tile_range.min_y))
        assert view._bucket_builds == 1  # noqa: SLF001 - same model, no rebuild
        monkeypatch.setattr(
            DatasetPreviewModel,
            "status_at",
            lambda self, x, y: (_ for _ in ()).throw(AssertionError("repaint scanned entries")),
        )
        view.set_selected(None)
        view.transform.scale = 16.0  # cells well below one pixel -> bucket painting
        view.grab()
        view.grab()
    finally:
        view.close()


def test_verify_page_builds_rows_once_and_virtualizes_50k(qapp, monkeypatch, tmp_path):
    from heightpipe.gui.controllers import verify_map as verify_map_module

    state = WizardState(settings=Settings(basemap_enabled=False))
    state.name = "Demo"
    state.output_root = tmp_path
    state.source_dir = Path(".")
    bounds = Bounds(10.0, 59.0, 10.6, 59.6)
    state.prepared = _prepared(bounds, 16)
    state.zoom = 16
    page = VerifyPage(state)
    page.resize(980, 860)
    page.show()
    qapp.processEvents()
    tiles = [
        TileVerifyResult(
            rel=f"16/{34000 + i // 40}/{19000 + i % 40}.png",
            x=34000 + i // 40,
            y=19000 + i % 40,
            status="ok",
            total_pixels=100,
            nodata_pixels=10,
            min_elevation=1.0,
            max_elevation=2.0,
            source_max_error=0.001,
        )
        for i in range(50_000)
    ]
    report = VerifyReport(
        ok=True,
        dataset_dir=tmp_path / "Demo",
        zoom=16,
        format_name="png",
        expected_tiles=len(tiles),
        actual_tiles=len(tiles),
        bounds_ok=True,
        ok_tiles=len(tiles),
        detail="full",
        tiles=tiles,
    )
    row_calls = {"page": 0, "map": 0}
    import heightpipe.gui.pages.verify_page as verify_page_module

    original_page_rows = verify_page_module.build_browser_rows
    original_map_rows = verify_map_module.build_browser_rows

    def count_page_rows(rep):
        row_calls["page"] += 1
        return original_page_rows(rep)

    def count_map_rows(rep):
        row_calls["map"] += 1
        return original_map_rows(rep)

    monkeypatch.setattr(verify_page_module, "build_browser_rows", count_page_rows)
    monkeypatch.setattr(verify_map_module, "build_browser_rows", count_map_rows)
    try:
        started = time.perf_counter()
        page._show_report(report)  # noqa: SLF001
        qapp.processEvents()
        elapsed = time.perf_counter() - started
        # Hosted CI runners are slower; keep the strict local budget and a
        # wider CI budget that still catches non-lazy/full-table regressions.
        budget = 0.75 if os.environ.get("CI") else 0.25
        assert elapsed < budget, f"50k report handling blocked GUI thread for {elapsed:.2f}s"
        assert row_calls == {"page": 1, "map": 0}
        assert "Verify report detail setting: Full record list" in page.detail_note.text()
        assert "Counted in the summary and map: 50,000 OK tiles" in page.detail_note.text()
        assert page.table_model.rowCount() == 50_000
        assert page.table_model.text_at(0, 1) == "OK"
        page.filter_combo.setCurrentIndex(page.filter_combo.findData("issues"))
        qapp.processEvents()
        assert page.table_model.rowCount() == 0
    finally:
        page.close()


def _pump_until(qapp, predicate, timeout_s: float = 5.0) -> float:
    """Process events until predicate; return the largest event-loop gap seen."""
    deadline = time.perf_counter() + timeout_s
    last = time.perf_counter()
    max_gap = 0.0
    while time.perf_counter() < deadline:
        qapp.processEvents()
        now = time.perf_counter()
        max_gap = max(max_gap, now - last)
        last = now
        if predicate():
            return max_gap
        time.sleep(0.002)
    qapp.processEvents()
    return max_gap


def _large_plan():
    bounds = Bounds(10.0, 59.0, 11.0, 60.0)
    plan = build_tile_plan(bounds, 16)
    assert plan.tile_count > 50_000
    return bounds, plan


def test_preview_and_run_pages_open_50k_plan_without_blocking(qapp, tmp_path):
    bounds, plan = _large_plan()
    state = WizardState(settings=Settings(basemap_enabled=False))
    state.name = "Demo"
    state.source_dir = Path(".")
    state.output_root = tmp_path / "out"
    state.prepared = _prepared(bounds, 16)
    state.zoom = 16
    preview = PreviewPage(state)
    preview.resize(800, 700)
    preview.show()
    qapp.processEvents()
    try:
        started = time.perf_counter()
        preview.refresh()
        qapp.processEvents()
        refresh_elapsed = time.perf_counter() - started
        assert refresh_elapsed < 0.25
        gap = _pump_until(qapp, lambda: preview.map_view._model is not None)  # noqa: SLF001
        assert gap < 0.25, f"preview model arrival blocked GUI for {gap:.2f}s"
        model = preview.map_view._model  # noqa: SLF001
        assert model.compact and model.counts[STATUS_MISSING] == plan.tile_count
    finally:
        preview.close()
        preview.shutdown()

    state.last_run = SimpleNamespace(
        ok=True,
        dry_run=False,
        plan=plan,
        dataset_dir=tmp_path / "out" / "Demo",
        tiling=SimpleNamespace(format_name="png"),
        verify_mode="skip",
    )
    run_page = RunPage(state)
    run_page.resize(800, 700)
    run_page.show()
    qapp.processEvents()
    try:
        started = time.perf_counter()
        run_page.refresh()
        qapp.processEvents()
        assert time.perf_counter() - started < 0.25
        gap = _pump_until(qapp, lambda: run_page.map_view._model is not None)  # noqa: SLF001
        assert gap < 0.25, f"run map model arrival blocked GUI for {gap:.2f}s"
        assert run_page.map_caption().startswith("Run complete")
    finally:
        run_page.close()
        run_page.shutdown()
