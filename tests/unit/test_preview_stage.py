"""Preview map model tests: ready/empty/overflow/failed/missing cells, bounds overlay, counts."""

from heightpipe.config.settings import Settings
from heightpipe.core.models import Bounds, TileRange
from heightpipe.formats.registry import get_format
from heightpipe.pipeline.preview_stage import (
    STATUS_EMPTY,
    STATUS_FAILED,
    STATUS_MISSING,
    STATUS_OVERFLOW,
    STATUS_READY,
    build_preview_model,
)
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.state import fresh_state, save_state, state_path


def _plan():
    return TilePlan(
        zoom=1, bounds=Bounds(11.8, 57.7, 12.0, 57.8), tile_range=TileRange(1, 0, 1, 0, 1)
    )


def test_preview_model_classifies_tiles_and_bounds_overlay(tmp_path):
    plan = _plan()
    ds = tmp_path / "demo"
    settings = Settings(resolution=16)
    import numpy as np

    elev = np.full((16, 16), 5.0)
    nodata = np.zeros((16, 16), dtype=bool)
    get_format("png").encode(elev, nodata, ds / "1" / "0" / "0.png", settings)
    state = fresh_state(1, "png", 4, 16, 4)
    state.add_empty(0, 1)
    state.failures = [
        {
            "x": 1,
            "y": 0,
            "kind": "overflow",
            "reason": "too high",
            "min_elevation": 9000.0,
            "max_elevation": 9500.0,
        },
        {
            "x": 1,
            "y": 1,
            "kind": "error",
            "reason": "boom",
            "min_elevation": 1.0,
            "max_elevation": 2.0,
        },
    ]
    state.tiles_failed = 2
    save_state(state_path(ds), state)
    get_format("png").encode(elev, nodata, ds / "1" / "9" / "9.png", settings)
    model = build_preview_model(ds, plan, "png")
    assert model.format_name == "png" and model.zoom == 1 and model.total_tiles == 4
    assert model.counts == {
        STATUS_READY: 1,
        STATUS_EMPTY: 1,
        STATUS_OVERFLOW: 1,
        STATUS_FAILED: 1,
        STATUS_MISSING: 0,
    }
    ready = model.entry(0, 0)
    assert ready is not None and ready.status == STATUS_READY and ready.path.is_file()
    assert ready.size_bytes > 0 and ready.elevation_range is None
    overflow = model.entry(1, 0)
    assert overflow is not None and overflow.status == STATUS_OVERFLOW
    assert overflow.elevation_range == (9000.0, 9500.0) and "too high" in overflow.reason
    empty = model.entry(0, 1)
    assert empty is not None and empty.status == STATUS_EMPTY
    assert model.entries_by_status(STATUS_OVERFLOW)[0].x == 1
    assert model.unexpected_count == 1
    fx0, fy0, fx1, fy1 = model.bounds_fraction
    assert 0.0 <= fx0 < fx1 <= 1.0 and 0.0 <= fy0 < fy1 <= 1.0
    assert fx1 - fx0 > 0.0 and fy1 - fy0 > 0.0
    assert model.ground_resolution_m > 0
    assert "minX:" in model.bounds_text
    assert model.to_dict()["counts"][STATUS_READY] == 1


def test_preview_model_without_state_marks_missing_tiles(tmp_path):
    plan = _plan()
    ds = tmp_path / "empty"
    model = build_preview_model(ds, plan, "png")
    assert model.counts[STATUS_MISSING] == 4 and model.counts[STATUS_READY] == 0
    assert all(entry.status == STATUS_MISSING for entry in model.entries)
    state = fresh_state(1, "qet1", 4, 16, 4)
    save_state(state_path(ds), state)
    mismatched = build_preview_model(ds, plan, "png")
    assert mismatched.counts[STATUS_MISSING] == 4
