"""Stage 6 scale regression guards: virtual 100k-tile plans and compact state/report sizes."""

from __future__ import annotations

import json
import time

from heightpipe.config.settings import Settings
from heightpipe.core.models import Bounds, TileRange
from heightpipe.pipeline.preview_stage import STATUS_MISSING, build_preview_model
from heightpipe.pipeline.verify_checks import VerifyReport
from heightpipe.pipeline.verify_layout import iter_missing, iter_present
from heightpipe.tiling import runner
from heightpipe.tiling.plan import TilePlan
from heightpipe.tiling.ranges import CompactRows
from heightpipe.tiling.runner import TileJob, run_tiling
from heightpipe.tiling.state import fresh_state, load_state, save_state, state_path


class _OutOfExtentSampler:
    def __init__(self, *_args, **_kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc) -> None:
        return None

    def tile_in_extent(self, _zoom, _x, _y) -> bool:
        return False


def _virtual_plan() -> TilePlan:
    return TilePlan(
        zoom=16,
        bounds=Bounds(10.0, 59.0, 11.0, 60.0),
        tile_range=TileRange(16, 0, 399, 0, 299),
    )


def test_virtual_120k_plan_runner_verify_preview_use_no_full_plan_structures(tmp_path, monkeypatch):
    plan = _virtual_plan()
    assert plan.tile_count == 120_000

    # Runner: 120k out-of-extent tiles are skipped without a per-tile list or state entries.
    monkeypatch.setattr(runner, "TileSampler", _OutOfExtentSampler)
    dataset = tmp_path / "Scale" / "Huge"
    settings = Settings(output_format="png", workers=1)
    started = time.perf_counter()
    result = run_tiling(
        TileJob(dataset, tmp_path / "src.vrt", plan, "png", settings, workers=1),
        progress=lambda _event: None,
    )
    assert time.perf_counter() - started < 5.0
    assert result.ok and result.stats.tiles_total == 120_000
    assert result.stats.tiles_written == 0
    assert not list(dataset.rglob("*.png"))
    state_file = state_path(dataset)
    state = load_state(state_file)
    assert state is not None and state.complete and state.empty_rows == {}
    assert state_file.stat().st_size < 4096

    # Preview: compact model reports 120k missing cells with no entry tuples.
    model = build_preview_model(dataset, plan, "png")
    assert model.compact and model.entries == () and model.total_tiles == 120_000
    assert model.counts[STATUS_MISSING] == 120_000
    assert model.entry(399, 299).status == STATUS_MISSING
    assert model.status_at(0, 0) == STATUS_MISSING
    assert len(json.dumps(model.to_dict())) < 4096

    # Verify helpers stream over the plan arithmetically and store only compact ranges.
    missing = iter_missing(plan, ".png", CompactRows())
    count = sum(1 for _ in missing)
    assert count == 120_000
    assert list(iter_present(dataset, plan, ".png", CompactRows())) == []

    report = VerifyReport(
        ok=True,
        dataset_dir=dataset,
        zoom=16,
        format_name="png",
        expected_tiles=120_000,
        actual_tiles=120_000,
        bounds_ok=True,
        ok_tiles=120_000,
        ok_rows={0: [[0, 399]]},
    )
    payload = report.to_dict()
    assert payload["ok_tiles"] == 120_000 and "tiles" not in payload
    assert payload["tile_records"] == 0
    assert len(json.dumps(payload)) < 4096


def test_compact_state_size_guard_100k_empty_tiles(tmp_path):
    state = fresh_state(16, "png", 4, 256, 100_000)
    for y in range(200):
        for start in range(0, 500, 50):
            for x in range(start, start + 50):
                if x == start:
                    state.empty_rows.setdefault(y, []).append([x, x + 49])
    state.tiles_skipped_empty = 100_000
    state.complete = True
    assert state.empty_count == 100_000
    target = state_path(tmp_path / "DS")
    save_state(target, state)
    raw = target.read_bytes()
    assert len(raw) < 200_000, f"compacted state should stay small, got {len(raw)} bytes"
    loaded = load_state(target)
    assert loaded is not None and loaded.empty_count == 100_000
    assert loaded.is_empty(499, 199) and not loaded.is_empty(500, 0)
