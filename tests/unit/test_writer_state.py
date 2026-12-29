"""Tile writer/resume and state persistence tests."""

import json

import numpy as np

from heightpipe.config.settings import Settings
from heightpipe.formats.registry import get_format
from heightpipe.tiling.sampler import TileSample
from heightpipe.tiling.state import (
    MAX_STATE_FAILURES,
    TileState,
    append_failure_log,
    failure_log_path,
    fresh_state,
    legacy_state_path,
    load_dataset_state,
    load_state,
    save_state,
    state_path,
)
from heightpipe.tiling.writer import (
    STATUS_EMPTY,
    STATUS_EXISTING,
    STATUS_FAILED,
    STATUS_WRITTEN,
    write_tile,
)
from heightpipe.util.jsonio import read_json


def _sample(value=10.0, size=4, empty=False):
    elev = np.full((size, size), value, dtype=np.float64)
    nodata = np.zeros((size, size), dtype=bool)
    if empty:
        nodata[:] = True
        elev[:] = np.nan
    return TileSample(elev=elev, nodata=nodata)


def test_write_tile_writes_then_resume_skips_valid_and_rewrites_corrupt(tmp_path):
    settings = Settings(resolution=4, qet1_scale=4)
    fmt = get_format("png")
    out = tmp_path / "DS"
    first = write_tile(
        _sample(), x=1, y=2, dataset_dir=out, zoom=3, fmt=fmt, settings=settings, resume=False
    )
    assert first.status == STATUS_WRITTEN and first.path and first.path.is_file()
    assert first.bytes_written > 0 and first.min_elevation == 10.0
    again = write_tile(
        _sample(), x=1, y=2, dataset_dir=out, zoom=3, fmt=fmt, settings=settings, resume=True
    )
    assert again.status == STATUS_EXISTING and again.bytes_written == first.bytes_written
    first.path.write_bytes(b"corrupt")
    rewritten = write_tile(
        _sample(), x=1, y=2, dataset_dir=out, zoom=3, fmt=fmt, settings=settings, resume=True
    )
    assert rewritten.status == STATUS_WRITTEN and fmt.validate(first.path, settings)


def test_write_tile_skips_empty_and_reports_overflow(tmp_path):
    settings = Settings(resolution=4, qet1_scale=4)
    fmt = get_format("png")
    empty = write_tile(
        _sample(empty=True),
        x=0,
        y=0,
        dataset_dir=tmp_path / "A",
        zoom=1,
        fmt=fmt,
        settings=settings,
        resume=False,
    )
    assert empty.status == STATUS_EMPTY and empty.path is None
    qfmt = get_format("qet1")
    over = write_tile(
        _sample(value=9000.0),
        x=0,
        y=0,
        dataset_dir=tmp_path / "B",
        zoom=1,
        fmt=qfmt,
        settings=Settings(resolution=4, qet1_scale=4),
        resume=False,
    )
    assert over.status == STATUS_FAILED and over.error_kind == "overflow"
    assert "9000.000" in over.reason and "scale" in over.reason
    assert not (tmp_path / "B").exists() or not list((tmp_path / "B").rglob("*.qet1"))


def test_state_roundtrip_and_corrupt_loads_none(tmp_path):
    dataset = tmp_path / "DS"
    path = state_path(dataset)
    assert path.parent.parent.name == ".heightpipe" and path.parent.name == "DS"
    assert dataset not in path.parents  # state lives in the work directory, not the dataset
    assert load_state(path) is None
    state = fresh_state(12, "png", 4, 256, 10)
    state.tiles_written = 3
    state.add_empty(1, 2)
    state.add_empty(2, 2)
    state.add_failure({"x": 1, "y": 2, "reason": "bad"})
    save_state(path, state)
    loaded = load_state(path)
    assert isinstance(loaded, TileState) and loaded.to_dict() == state.to_dict()
    assert loaded.is_empty(1, 2) and loaded.is_empty(2, 2) and not loaded.is_empty(3, 2)
    path.write_text("not json", encoding="utf-8")
    assert load_state(path) is None


def test_state_compacts_100k_empty_tiles_under_1mb(tmp_path):
    state = fresh_state(16, "png", 4, 256, 100_000)
    y = 1000
    for row in range(1000):
        for col in range(100):
            assert state.add_empty(col, y + row) or col > 0
    assert state.empty_count == 100_000
    assert len(state.empty_rows) == 1000
    assert all(len(ranges) == 1 for ranges in state.empty_rows.values())
    path = state_path(tmp_path / "DS")
    save_state(path, state)
    payload = path.read_text(encoding="utf-8")
    assert len(payload.encode("utf-8")) < 1_000_000
    assert '"empty_tiles"' not in payload and '"empty_rows"' in payload
    loaded = load_state(path)
    assert loaded is not None
    assert loaded.empty_count == 100_000
    assert loaded.is_empty(0, 1000) and loaded.is_empty(99, 1999)
    assert not loaded.is_empty(100, 1000) and not loaded.is_empty(0, 999)


def test_state_caps_failures_to_first_50_plus_count(tmp_path):
    state = fresh_state(16, "png", 4, 256, 1000)
    for index in range(120):
        state.add_failure({"x": index, "y": 0, "kind": "error", "reason": f"bad {index}"})
    assert state.tiles_failed == 120
    assert len(state.failures) == MAX_STATE_FAILURES
    path = state_path(tmp_path / "DS")
    save_state(path, state)
    raw = read_json(path)
    assert len(raw["failures"]) == 50 and raw["failures_count"] == 120
    loaded = load_state(path)
    assert loaded is not None
    assert loaded.tiles_failed == 120 and len(loaded.failures) == 50
    assert loaded.remove_failure(0, 0) and loaded.tiles_failed == 119


def test_state_migrates_legacy_empty_tiles_and_loads_old_location(tmp_path):
    dataset = tmp_path / "Dataset"
    legacy = legacy_state_path(dataset)
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps(
            {
                "zoom": 16,
                "format": "png",
                "scale": 4,
                "resolution": 256,
                "tiles_total": 4,
                "tiles_skipped_empty": 2,
                "empty_tiles": ["1/2", "3/2"],
            }
        ),
        encoding="utf-8",
    )
    loaded = load_dataset_state(dataset)
    assert loaded is not None
    assert loaded.is_empty(1, 2) and loaded.is_empty(3, 2) and not loaded.is_empty(2, 2)
    assert loaded.empty_rows[2] == [[1, 1], [3, 3]]
    assert load_state(legacy) is not None and load_state(state_path(dataset)) is None


def test_failure_log_is_capped(tmp_path, monkeypatch):
    import heightpipe.tiling.state as state_mod

    monkeypatch.setattr(state_mod, "MAX_FAILURE_LOG_BYTES", 120)
    log = failure_log_path(tmp_path / "DS")
    written = 0
    for index in range(20):
        if not append_failure_log(log, {"x": index, "reason": "x" * 30}):
            break
        written += 1
    assert 0 < written < 20
    assert log.stat().st_size < 300
    assert len(log.read_text(encoding="utf-8").splitlines()) == written
