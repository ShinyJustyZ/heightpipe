"""Runner scale tests: lazy huge plans, bounded parallel queue, resume dedupe."""

from __future__ import annotations

import types

import pytest

from heightpipe.config.settings import Settings
from heightpipe.core.models import Bounds, TileRange
from heightpipe.tiling import runner
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.runner import TileJob, run_tiling
from heightpipe.tiling.state import load_state, state_path
from heightpipe.tiling.worker import chunk_size, iter_tile_chunks
from heightpipe.tiling.writer import (
    STATUS_FAILED,
    STATUS_WRITTEN,
    TileOutcome,
)


class _FakeSampler:
    visible = True
    extent_calls = 0

    def __init__(self, *_args, **_kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        pass

    def tile_in_extent(self, zoom, x, y) -> bool:
        type(self).extent_calls += 1
        return bool(type(self).visible)

    def read_tile(self, zoom, x, y):
        return object()


def _plan(columns: int = 2, rows: int = 2) -> TilePlan:
    return TilePlan(
        zoom=1,
        bounds=Bounds(11.8, 57.7, 12.0, 57.8),
        tile_range=TileRange(1, 0, columns - 1, 0, rows - 1),
    )


def test_plan_iteration_and_chunks_are_lazy_for_million_tiles(tmp_path):
    plan = TilePlan(
        zoom=10,
        bounds=Bounds(11.8, 57.7, 12.0, 57.8),
        tile_range=TileRange(10, 0, 999, 0, 999),
    )
    assert plan.tile_count == 1_000_000
    iterator = plan.iter_tiles()
    assert isinstance(iterator, types.GeneratorType)
    assert next(iterator) == (0, 0)
    chunks = iter_tile_chunks(plan.iter_tiles(), plan.tile_count, workers=8)
    assert chunk_size(1_000_000, 8) == 64
    first = next(chunks)
    second = next(chunks)
    assert len(first) == 64 and first[0] == (0, 0) and first[-1] == (63, 0)
    assert second[0] == (64, 0) and len(second) == 64


def test_runner_handles_million_tile_plan_without_allocating_tile_list(tmp_path, monkeypatch):
    plan = TilePlan(
        zoom=10,
        bounds=Bounds(11.8, 57.7, 12.0, 57.8),
        tile_range=TileRange(10, 0, 999, 0, 999),
    )
    monkeypatch.setattr(runner, "TileSampler", _FakeSampler)
    _FakeSampler.visible = False
    _FakeSampler.extent_calls = 0
    out = tmp_path / "DS"
    settings = Settings(output_format="png", workers=1)
    events = []
    result = run_tiling(
        TileJob(out, tmp_path / "src.vrt", plan, "png", settings, workers=1),
        progress=events.append,
    )
    assert result.ok and result.stats.tiles_total == 1_000_000
    assert result.stats.tiles_written == 0 and result.stats.tiles_skipped_empty == 0
    assert _FakeSampler.extent_calls == 1_000_000
    assert [event.message for event in events] == [
        "tiling 1000000 tiles with 1 worker(s)",
        "tiling complete",
    ]
    state = load_state(state_path(out))
    assert state is not None and state.complete and state.tiles_total == 1_000_000
    assert not list(out.rglob("*.png"))


class _FakeFuture:
    def __init__(self, pool, payload) -> None:
        self.pool = pool
        self.payload = payload
        self.result_value: list = []

    def result(self):
        self.pool.live.remove(self)
        self.pool.events.append("result")
        return self.result_value


class _FakePool:
    def __init__(self, outcomes_factory=None) -> None:
        self.live: list[_FakeFuture] = []
        self.max_live = 0
        self.submitted = 0
        self.events: list[str] = []
        self.shutdown_calls: list[tuple[bool, bool]] = []
        self.outcomes_factory = outcomes_factory

    def submit(self, _fn, payload):
        self.submitted += 1
        future = _FakeFuture(self, payload)
        if self.outcomes_factory is not None:
            future.result_value = self.outcomes_factory(payload)
        self.live.append(future)
        self.max_live = max(self.max_live, len(self.live))
        self.events.append("submit")
        return future

    def shutdown(self, wait=True, cancel_futures=False):
        self.shutdown_calls.append((bool(wait), bool(cancel_futures)))
        return True


def test_parallel_runner_keeps_bounded_in_flight_queue(tmp_path, monkeypatch):
    plan = _plan(columns=5, rows=4)  # 20 tiles, workers=2 -> chunk size 3, 7 chunks
    fake_pool = _FakePool()
    monkeypatch.setattr(runner, "ProcessPoolExecutor", lambda max_workers: fake_pool)
    settings = Settings(output_format="png", workers=2)
    result = run_tiling(
        TileJob(tmp_path / "DS", tmp_path / "src.vrt", plan, "png", settings, workers=2),
        progress=lambda _event: None,
    )
    assert result.ok and result.stats.tiles_total == 20
    assert fake_pool.submitted == 7
    assert fake_pool.max_live <= 4  # workers * 2
    assert fake_pool.submitted > fake_pool.max_live
    assert fake_pool.events[:4] == ["submit"] * 4
    assert fake_pool.shutdown_calls[-1] == (True, True)


def test_parallel_failure_stops_submitting_and_records_failure(tmp_path, monkeypatch):
    plan = _plan(columns=5, rows=4)
    failed = TileOutcome(x=0, y=0, status=STATUS_FAILED, error_kind="error", reason="worker boom")
    fake_pool = _FakePool(outcomes_factory=lambda payload: [failed])
    monkeypatch.setattr(runner, "ProcessPoolExecutor", lambda max_workers: fake_pool)
    settings = Settings(output_format="png", workers=2)
    out = tmp_path / "DS"
    result = run_tiling(
        TileJob(out, tmp_path / "src.vrt", plan, "png", settings, workers=2),
        progress=lambda _event: None,
    )
    assert not result.ok and len(result.failures) == 1
    assert fake_pool.submitted == 4  # initial bounded window only, no further submits
    assert all(not wait for wait, _cancel in fake_pool.shutdown_calls[:-1])
    state = load_state(state_path(out))
    assert state is not None and state.tiles_failed == 1 and not state.complete
    assert state.failures[0]["reason"] == "worker boom"


def _write_stub(outcomes_by_tile):
    def _write(sample, *, x, y, **_kwargs):
        status = outcomes_by_tile.get((x, y), STATUS_WRITTEN)
        if status == STATUS_FAILED:
            return TileOutcome(x=x, y=y, status=STATUS_FAILED, error_kind="error", reason="boom")
        return TileOutcome(x=x, y=y, status=status, bytes_written=10)

    return _write


def test_resume_drops_stale_failure_and_deduplicates_retries(tmp_path, monkeypatch):
    plan = _plan()
    monkeypatch.setattr(runner, "TileSampler", _FakeSampler)
    _FakeSampler.visible = True
    settings = Settings(output_format="png", workers=1)
    out = tmp_path / "DS"

    def job(resume: bool) -> TileJob:
        return TileJob(out, tmp_path / "src.vrt", plan, "png", settings, resume=resume, workers=1)

    monkeypatch.setattr(runner, "write_tile", _write_stub({(0, 0): STATUS_FAILED}))
    first = run_tiling(job(False))
    assert not first.ok and len(first.failures) == 1
    state = load_state(state_path(out))
    assert state is not None and state.tiles_failed == 1 and len(state.failures) == 1

    again = run_tiling(job(True))
    assert not again.ok
    state = load_state(state_path(out))
    assert state is not None and state.tiles_failed == 1 and len(state.failures) == 1

    monkeypatch.setattr(runner, "write_tile", _write_stub({}))
    fixed = run_tiling(job(True))
    assert fixed.ok and fixed.stats.tiles_written == 4
    state = load_state(state_path(out))
    assert state is not None and state.complete and state.tiles_failed == 0
    assert state.failures == []
    assert not any(item.get("x") == 0 and item.get("y") == 0 for item in state.failures)


def test_runner_migrates_state_from_legacy_dataset_location(tmp_path, monkeypatch):
    plan = _plan(1, 1)
    monkeypatch.setattr(runner, "TileSampler", _FakeSampler)
    _FakeSampler.visible = True
    monkeypatch.setattr(runner, "write_tile", _write_stub({}))
    out = tmp_path / "DS"
    legacy = out / ".heightpipe" / "tiling_state.json"
    legacy.parent.mkdir(parents=True)
    legacy.write_text('{"zoom":1,"format":"png","scale":4,"resolution":256,"empty_tiles":["0/0"]}')
    settings = Settings(output_format="png", workers=1)
    result = run_tiling(
        TileJob(out, tmp_path / "src.vrt", plan, "png", settings, resume=True, workers=1)
    )
    assert result.ok
    assert not legacy.exists()
    assert state_path(out).is_file()
    state = load_state(state_path(out))
    assert state is not None and not state.is_empty(0, 0) and state.complete


@pytest.mark.parametrize("workers", [1, 2, 8])
def test_chunk_size_stays_bounded(workers):
    assert 1 <= chunk_size(1_000_000, workers) <= 64
    assert chunk_size(0, workers) == 1
