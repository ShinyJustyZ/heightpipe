"""Plan estimate helper tests for the GUI zoom page."""

import pytest

from heightpipe.config.defaults import ESTIMATED_TILE_BYTES
from heightpipe.core.errors import TilingError
from heightpipe.core.models import Bounds
from heightpipe.geo.zoom import resolution_at_zoom, tile_span
from heightpipe.pipeline import planning
from heightpipe.pipeline.planning import check_plan_preflight, estimate_plan
from heightpipe.tiling.plan import plan_tiles

BOUNDS = Bounds(11.0, 57.0, 11.2, 57.1)


def test_estimate_plan_matches_plan_tiles_and_formulas():
    plan = plan_tiles(BOUNDS, 14)
    estimate = estimate_plan(BOUNDS, 14, "png")
    assert estimate.zoom == 14
    assert estimate.tile_count == plan.tile_count
    assert estimate.columns == plan.tile_range.columns
    assert estimate.rows == plan.tile_range.rows
    center_lat = (BOUNDS.min_z + BOUNDS.max_z) / 2.0
    assert estimate.ground_resolution_m == pytest.approx(resolution_at_zoom(14, center_lat))
    assert estimate.tile_span_m == pytest.approx(tile_span(14))
    assert estimate.format_name == "png"
    assert estimate.estimated_bytes == plan.tile_count * ESTIMATED_TILE_BYTES["png"]
    payload = estimate.to_dict()
    assert payload["format"] == "png" and payload["tile_count"] == plan.tile_count


def test_estimate_plan_qet1_custom_bytes_and_errors():
    png = estimate_plan(BOUNDS, 13, "png")
    qet1 = estimate_plan(BOUNDS, 13, "qet1")
    assert qet1.tile_count == png.tile_count
    assert qet1.estimated_bytes == qet1.tile_count * ESTIMATED_TILE_BYTES["qet1"]
    assert qet1.ground_resolution_m == pytest.approx(png.ground_resolution_m)
    finer = estimate_plan(BOUNDS, 14, "qet1")
    assert finer.ground_resolution_m == pytest.approx(qet1.ground_resolution_m / 2.0)
    custom = estimate_plan(BOUNDS, 13, "png", bytes_per_tile=1234)
    assert custom.estimated_bytes == custom.tile_count * 1234
    with pytest.raises(ValueError, match="format must be one of"):
        estimate_plan(BOUNDS, 13, "jpeg")
    with pytest.raises(TilingError, match="zoom must be"):
        estimate_plan(BOUNDS, 99, "png")


def test_preflight_tile_count_and_disk_guard(monkeypatch, tmp_path):
    monkeypatch.setattr(planning, "free_bytes_for", lambda _path: 10**12)
    blocked = check_plan_preflight(tmp_path / "out", BOUNDS, 14, "png", tile_limit=0)
    assert blocked.needs_force and blocked.exceeds_tile_threshold and not blocked.exceeds_disk
    assert "above the configured preflight limit" in blocked.reasons()[0]
    assert "--force" in blocked.refusal_message()
    assert "preflight estimate:" in blocked.summary_text()

    allowed = check_plan_preflight(tmp_path / "out", BOUNDS, 14, "png", tile_limit=10**9)
    assert not allowed.needs_force and allowed.reasons() == []

    monkeypatch.setattr(planning, "free_bytes_for", lambda _path: 1)
    disk_blocked = check_plan_preflight(tmp_path / "out", BOUNDS, 14, "png", tile_limit=10**9)
    assert disk_blocked.needs_force and disk_blocked.exceeds_disk
    assert "free space" in disk_blocked.reasons()[0]

    monkeypatch.setattr(planning, "free_bytes_for", lambda _path: None)
    unknown = check_plan_preflight(tmp_path / "out", BOUNDS, 14, "png", tile_limit=10**9)
    assert not unknown.needs_force and "unavailable" in unknown.summary_text()
