"""Verification stage tests: clean, missing, corrupt, bounds mismatch, NoData %."""

import importlib.util

import numpy as np
import pytest

from heightpipe.config.settings import Settings
from heightpipe.core.errors import HeightPipeError
from heightpipe.core.models import Bounds, TileRange
from heightpipe.formats.registry import get_format
from heightpipe.pipeline.bounds_out import write_bounds
from heightpipe.pipeline.verify_stage import verify_dataset
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.state import fresh_state, save_state, state_path

ZSTD = importlib.util.find_spec("zstandard") is not None


def _make_dataset(tmp_path, name, settings):
    bounds = Bounds(11.8, 57.7, 12.0, 57.8)
    plan = TilePlan(zoom=1, bounds=bounds, tile_range=TileRange(1, 0, 1, 0, 0))
    out = tmp_path / name
    write_bounds(out, bounds)
    fmt = get_format(name)
    elev = np.full((settings.resolution, settings.resolution), 12.5)
    nodata = np.zeros(elev.shape, dtype=bool)
    nodata[: settings.resolution // 2, :] = True
    for x in (0, 1):
        fmt.encode(elev, nodata, out / "1" / str(x) / f"0{fmt.ext}", settings)
    return out, plan, fmt


@pytest.mark.parametrize("name", ["png", "qet1"])
def test_verify_clean_dataset_reports_ok_and_nodata(tmp_path, name):
    if name == "qet1" and not ZSTD:
        pytest.skip("zstandard not installed")
    settings = Settings(output_format=name, resolution=16, qet1_scale=4)
    out, plan, fmt = _make_dataset(tmp_path, name, settings)
    report = verify_dataset(out, plan, name, settings)
    assert report.ok, report.issues
    assert report.expected_tiles == report.actual_tiles == 2
    assert report.ok_tiles == 2
    assert report.bounds_ok and report.missing == [] and report.corrupt == []
    # Aggregate-only by default: no per-tile records for OK tiles, compact to_dict.
    assert report.tiles == [] and report.detail == "issues"
    assert "tiles" not in report.to_dict()
    assert report.to_dict()["ok_tiles"] == 2
    assert report.nodata_fraction == pytest.approx(0.5)
    detail = verify_dataset(out, plan, name, settings, detail="full")
    assert len(detail.tiles) == 2
    assert all(tile.status == "ok" for tile in detail.tiles)
    assert all(tile.nodata_pixels * 2 == tile.total_pixels for tile in detail.tiles)
    assert [tile.rel for tile in detail.tiles] == [
        f"1/0/0{fmt.ext}",
        f"1/1/0{fmt.ext}",
    ]
    assert detail.to_dict(include_tiles=True)["tiles"][0]["status"] == "ok"
    assert len(detail.to_dict(include_tiles=True)["tiles"]) == 2
    assert "tiles" not in detail.to_dict()
    sample = verify_dataset(out, plan, name, settings, detail="sample")
    assert len(sample.tiles) == 2 and all(tile.status == "ok" for tile in sample.tiles)
    if name == "qet1":
        assert report.qet1_error_limit == pytest.approx(0.25) and report.qet1_max_error == 0.0


def test_verify_report_caps_lists_and_counts_and_cancels_missing_phase(tmp_path):
    from heightpipe.core.errors import CancelledError
    from heightpipe.core.events import CancelToken

    settings = Settings(output_format="png", resolution=8, workers=1)
    bounds = Bounds(0.0, 0.0, 1.0, 1.0)
    from heightpipe.core.models import TileRange as TR

    plan = TilePlan(zoom=3, bounds=bounds, tile_range=TR(3, 0, 7, 0, 7))
    out = tmp_path / "ManyMissing"
    write_bounds(out, bounds)
    (out / "3").mkdir(parents=True)
    report = verify_dataset(out, plan, "png", settings)
    assert not report.ok
    assert report.expected_tiles == 64
    assert report.missing_count == 64 and len(report.missing) == 50
    assert report.issues.count("64 expected tile(s) are missing") == 1
    assert len(report.tiles) == 64 and all(tile.status == "missing" for tile in report.tiles)

    events = []
    token = CancelToken()

    def progress(event):
        events.append(event)
        if event.message.startswith("checked missing"):
            token.cancel()

    with pytest.raises(CancelledError):
        verify_dataset(out, plan, "png", settings, progress=progress, cancel_token=token)
    assert any("missing tile candidate" in event.message for event in events)
    assert not any("decoding" in event.message for event in events)


def test_verify_progress_order_and_parallel_decode_equivalence(tmp_path, monkeypatch):
    from heightpipe.pipeline import verify_stage

    settings = Settings(output_format="png", resolution=8, workers=1)
    bounds = Bounds(0.0, 0.0, 1.0, 1.0)
    from heightpipe.core.models import TileRange as TR

    plan = TilePlan(zoom=3, bounds=bounds, tile_range=TR(3, 0, 1, 0, 1))
    out = tmp_path / "Parity"
    write_bounds(out, bounds)
    fmt = get_format("png")
    elev = np.full((8, 8), 3.0)
    nodata = np.zeros((8, 8), dtype=bool)
    for x, y in ((0, 0), (1, 0), (0, 1)):
        fmt.encode(elev, nodata, out / "3" / str(x) / f"{y}.png", settings)
    events = []
    sequential = verify_dataset(out, plan, "png", settings, detail="sample", progress=events.append)
    messages = [event.message for event in events]
    check_index = next(i for i, m in enumerate(messages) if "missing tile candidate" in m)
    decode_index = next(i for i, m in enumerate(messages) if m.startswith("decoding"))
    assert check_index < decode_index
    assert sequential.missing_count == 1 and sequential.ok_tiles == 3
    assert [tile.rel for tile in sequential.tiles if tile.status == "ok"] == [
        "3/0/0.png",
        "3/1/0.png",
        "3/0/1.png",
    ]

    from collections import deque

    from heightpipe.pipeline.verify_worker import decode_chunk

    class _Pool:
        def __init__(self, max_workers):
            self.in_flight = 0
            self.max_in_flight = 0
            self.payloads = []
            self.queue = deque()

        def submit(self, _fn, payload):
            pool = self

            class _Future:
                def result(self_inner):
                    pool.in_flight -= 1
                    return decode_chunk(payload)

            self.queue.append(_Future())
            self.payloads.append(payload)
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
            return self.queue[-1]

        def shutdown(self, wait=True, cancel_futures=False):
            return True

    pool = _Pool(2)
    monkeypatch.setattr(verify_stage, "ProcessPoolExecutor", lambda max_workers: pool)
    parallel_settings = Settings(output_format="png", resolution=8, workers=2)
    monkeypatch.setattr(verify_stage.defaults, "VERIFY_PARALLEL_MIN_TILES", 2)
    events2 = []
    parallel = verify_dataset(
        out, plan, "png", parallel_settings, detail="sample", progress=events2.append
    )
    assert parallel.ok == sequential.ok
    assert parallel.ok_tiles == sequential.ok_tiles
    assert parallel.missing_count == sequential.missing_count
    assert [t.rel for t in parallel.tiles] == [t.rel for t in sequential.tiles]
    assert [t.status for t in parallel.tiles] == [t.status for t in sequential.tiles]
    assert pool.max_in_flight <= 4
    assert events2[-1].done == events2[-1].total
    assert events2[-1].message in ("verification complete", "verification failed")


def test_verify_catches_missing_corrupt_and_bounds_mismatch(tmp_path):
    settings = Settings(output_format="png", resolution=16)
    out, plan, fmt = _make_dataset(tmp_path, "png", settings)
    (out / "1" / "0" / "0.png").write_bytes(b"not a png")
    (out / "1" / "1" / "0.png").unlink()
    report = verify_dataset(out, plan, "png", settings)
    assert not report.ok
    assert len(report.corrupt) == 1 and len(report.missing) == 1
    by_status = {tile.status for tile in report.tiles}
    assert by_status == {"corrupt", "missing"}
    corrupt = next(tile for tile in report.tiles if tile.status == "corrupt")
    assert corrupt.rel == "1/0/0.png" and corrupt.reason
    missing = next(tile for tile in report.tiles if tile.status == "missing")
    assert missing.rel == "1/1/0.png" and missing.x == 1 and missing.y == 0
    assert any("missing" in issue for issue in report.issues)
    assert any("corrupt" in issue for issue in report.issues)
    write_bounds(out, Bounds(0.0, 0.0, 1.0, 1.0))
    report2 = verify_dataset(out, plan, "png", settings)
    assert not report2.bounds_ok
    assert any("bounds.txt" in issue for issue in report2.issues)


def test_verify_treats_state_recorded_empty_tiles_as_skipped(tmp_path):
    settings = Settings(output_format="png", resolution=16)
    out, plan, fmt = _make_dataset(tmp_path, "png", settings)
    (out / "1" / "1" / "0.png").unlink()
    state = fresh_state(1, "png", 4, 16, 2)
    state.add_empty(1, 0)
    state.tiles_skipped_empty = 1
    save_state(state_path(out), state)
    report = verify_dataset(out, plan, "png", settings)
    assert report.ok, report.issues
    assert report.actual_tiles == 1 and report.skipped_empty == 1
    assert report.missing == []


def test_verify_check_source_false_skips_source_sampling(tmp_path, caplog):
    import logging

    settings = Settings(output_format="png", resolution=16)
    out, plan, fmt = _make_dataset(tmp_path, "png", settings)
    missing_vrt = tmp_path / "does_not_exist.vrt"
    with caplog.at_level(logging.INFO, logger="heightpipe"):
        report = verify_dataset(
            out, plan, "png", settings, source_path=missing_vrt, check_source=False
        )
    assert report.ok, report.issues
    assert report.source_max_error is None
    assert report.actual_tiles == 2
    messages = [record.getMessage() for record in caplog.records]
    assert any("source sampling skipped (fast mode)" in message for message in messages)
    # With source sampling enabled the missing VRT would have failed before decoding.
    with pytest.raises((HeightPipeError, RuntimeError, OSError)):
        verify_dataset(out, plan, "png", settings, source_path=missing_vrt, check_source=True)


def test_verify_emits_progress_logs_and_honours_cancel(tmp_path, caplog):
    import logging

    from heightpipe.core.errors import CancelledError
    from heightpipe.core.events import CancelToken

    settings = Settings(output_format="png", resolution=16)
    out, plan, fmt = _make_dataset(tmp_path, "png", settings)
    events = []
    with caplog.at_level(logging.INFO, logger="heightpipe"):
        report = verify_dataset(out, plan, "png", settings, progress=events.append)
    assert report.ok
    verify_events = [event for event in events if event.stage == "verify"]
    assert [event.done for event in verify_events][:1] == [0]
    assert verify_events[-1].done == verify_events[-1].total
    assert verify_events[-1].message == "verification complete"
    assert any("checked tile 1/2" in event.message for event in verify_events)
    assert any("decoding 2 tile(s)" in event.message for event in verify_events)
    messages = [record.getMessage() for record in caplog.records]
    assert any("verify: starting PNG verification" in message for message in messages)
    assert any("verify: bounds.txt matches expected bounds" in message for message in messages)
    assert any("verify: OK" in message for message in messages)

    token = CancelToken()
    token.cancel()
    with pytest.raises(CancelledError):
        verify_dataset(out, plan, "png", settings, cancel_token=token)
