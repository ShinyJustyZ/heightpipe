"""Preview tile decoding tests: PNG/QET1 consistency, per-tile stats and precision metadata."""

import importlib.util

import numpy as np
import pytest

from heightpipe.config.settings import Settings
from heightpipe.formats.registry import get_format
from heightpipe.preview.tiles import (
    format_from_path,
    load_tile,
    render_tile_preview,
    summarize_tile_arrays,
)

ZSTD = importlib.util.find_spec("zstandard") is not None


def _sample_tile():
    rows, cols = 16, 16
    elev = 100.0 + np.arange(rows * cols, dtype=np.float64).reshape(rows, cols) * 0.5
    nodata = np.zeros((rows, cols), dtype=bool)
    nodata[0, :] = True
    nodata[8, 8] = True
    elev = elev.copy()
    elev[nodata] = np.nan
    return elev, nodata


def test_summarize_tile_arrays_nodata_and_elevation_stats():
    elev = np.array([[1.0, 2.0], [3.0, np.nan]])
    nodata = np.array([[False, False], [False, True]])
    stats = summarize_tile_arrays(elev, nodata)
    assert stats.total_pixels == 4 and stats.nodata_pixels == 1
    assert stats.nodata_fraction == pytest.approx(0.25)
    assert stats.min_elevation == 1.0 and stats.max_elevation == 3.0
    assert stats.mean_elevation == pytest.approx(2.0)
    empty = summarize_tile_arrays(np.full((2, 2), np.nan), np.ones((2, 2), dtype=bool))
    assert empty.min_elevation is None and empty.mean_elevation is None
    assert empty.nodata_fraction == 1.0
    assert format_from_path("a/b/1/2.QET1") == "qet1"
    assert format_from_path("1/2.png") == "png"
    with pytest.raises(Exception, match="unsupported preview tile extension"):
        format_from_path("1/2.jpg")


def test_load_tile_png_stats_and_render(tmp_path):
    elev, nodata = _sample_tile()
    settings = Settings(resolution=16)
    path = tmp_path / "tile.png"
    get_format("png").encode(elev, nodata, path, settings)
    tile = load_tile(path)
    assert tile.format_name == "png" and tile.width == 16 and tile.height == 16
    assert tile.stats.nodata_pixels == 17 and tile.stats.total_pixels == 256
    assert tile.stats.min_elevation == pytest.approx(108.0)
    assert tile.stats.max_elevation == pytest.approx(100.0 + 255 * 0.5, abs=1 / 256)
    assert tile.qet1_scale is None and tile.size_bytes == path.stat().st_size
    assert tile.valid_range == (tile.stats.min_elevation, tile.stats.max_elevation)
    rgba = render_tile_preview(tile, nodata_color=None)
    assert rgba.shape == (16, 16, 4) and rgba[0, 0, 3] == 0
    assert rgba[1, 1, 3] == 255
    with_highlight = render_tile_preview(tile)
    assert with_highlight[8, 8].tolist() == [230, 45, 160, 190]
    payload = tile.to_dict()
    assert payload["format"] == "png" and payload["nodata_pixels"] == 17


def test_load_tile_qet1_metadata_and_png_consistency(tmp_path):
    if not ZSTD:
        pytest.skip("zstandard not installed")
    elev, nodata = _sample_tile()
    png_settings = Settings(resolution=16)
    qet1_settings = Settings(output_format="qet1", resolution=16, qet1_scale=4)
    png_path = tmp_path / "tile.png"
    qet1_path = tmp_path / "tile.qet1"
    get_format("png").encode(elev, nodata, png_path, png_settings)
    get_format("qet1").encode(elev, nodata, qet1_path, qet1_settings)
    png_tile = load_tile(png_path)
    qet1_tile = load_tile(qet1_path)
    assert qet1_tile.format_name == "qet1"
    assert qet1_tile.qet1_scale == 4 and qet1_tile.qet1_error_limit == pytest.approx(0.25)
    assert qet1_tile.qet1_grid_error == pytest.approx(0.0)
    assert np.array_equal(png_tile.nodata, qet1_tile.nodata)
    valid = ~png_tile.nodata
    assert np.max(np.abs(png_tile.elev[valid] - qet1_tile.elev[valid])) <= 0.25 + 1 / 256
    assert qet1_tile.stats.min_elevation == pytest.approx(png_tile.stats.min_elevation, abs=0.25)
    assert qet1_tile.stats.nodata_pixels == png_tile.stats.nodata_pixels


def test_load_tile_rejects_corrupt_file(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a tile")
    with pytest.raises(Exception, match="cannot decode"):
        load_tile(bad)
