"""Tests for shared models: formats, tile range, dataset spec, stats, stage results."""

from pathlib import Path

import pytest

from heightpipe.core.models import (
    Bounds,
    DatasetSpec,
    OutputFormat,
    ProgressEvent,
    StageResult,
    TileRange,
    TileStats,
)


def test_output_format_values_and_extensions():
    assert OutputFormat.PNG.value == "png"
    assert OutputFormat.QET1.value == "qet1"
    assert OutputFormat.PNG.extension == ".png"
    assert OutputFormat.QET1.extension == ".qet1"
    assert OutputFormat("png") is OutputFormat.PNG


def test_tile_range_tile_count_and_iteration():
    tile_range = TileRange(zoom=10, min_x=2, max_x=4, min_y=5, max_y=7)
    assert tile_range.columns == 3
    assert tile_range.rows == 3
    assert tile_range.tile_count == 9
    points = list(tile_range.iter_xy())
    assert len(points) == 9
    assert points[0] == (2, 5)
    assert points[-1] == (4, 7)
    assert iter(tile_range.iter_xy()).__next__() == (2, 5)


def test_tile_range_single_tile():
    assert TileRange(0, 0, 0, 0, 0).tile_count == 1


@pytest.mark.parametrize(
    "args",
    [(-1, 0, 1, 0, 1), (5, 3, 2, 0, 1), (5, 0, 1, 3, 2)],
)
def test_tile_range_rejects_invalid_ranges(args):
    with pytest.raises(ValueError):
        TileRange(*args)


def test_dataset_spec_defaults():
    bounds = Bounds(0.0, 0.0, 1.0, 1.0)
    spec = DatasetSpec(name="demo", bounds=bounds, zoom=12)
    assert spec.output_format is OutputFormat.PNG
    assert spec.resolution == 256
    assert spec.source_dir is None
    assert spec.crs_epsg is None
    assert DatasetSpec("x", bounds, 3, source_dir=Path("src")).source_dir == Path("src")


def test_tile_stats_accumulates_elevation_range():
    stats = TileStats()
    stats.record_elevation(10.0, 20.0)
    stats.record_elevation(-5.0, 15.0)
    stats.record_elevation(0.0, 25.0)
    assert stats.min_elevation == -5.0
    assert stats.max_elevation == 25.0
    assert stats.tiles_written == 0
    assert stats.tiles_total == 0


def test_stage_result_defaults():
    result = StageResult(stage="prepare")
    assert result.ok is True
    assert result.message == ""
    assert result.elapsed_s == 0.0
    assert result.data == {}


def test_progress_event_fraction():
    assert ProgressEvent("tile", 5, 10, "half").fraction == 0.5
    assert ProgressEvent("tile", 0, 0).fraction == 0.0
    assert ProgressEvent("tile", 15, 10).fraction == 1.0
    assert ProgressEvent("tile", -1, 10).fraction == 0.0
