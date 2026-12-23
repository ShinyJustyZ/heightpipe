"""Tile writer/resume and state persistence tests."""

import numpy as np

from heightpipe.config.settings import Settings
from heightpipe.formats.registry import get_format
from heightpipe.tiling.sampler import TileSample
from heightpipe.tiling.state import TileState, fresh_state, load_state, save_state, state_path
from heightpipe.tiling.writer import (
    STATUS_EMPTY,
    STATUS_EXISTING,
    STATUS_FAILED,
    STATUS_WRITTEN,
    write_tile,
)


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
    path = state_path(tmp_path / "DS")
    assert path.parent.name == ".heightpipe"
    assert load_state(path) is None
    state = fresh_state(12, "png", 4, 256, 10)
    state.tiles_written = 3
    state.failures.append({"x": 1, "y": 2, "reason": "bad"})
    save_state(path, state)
    loaded = load_state(path)
    assert isinstance(loaded, TileState) and loaded.to_dict() == state.to_dict()
    path.write_text("not json", encoding="utf-8")
    assert load_state(path) is None
