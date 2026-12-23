"""End-to-end tiling core on a tiny synthetic EPSG:3857 raster (no committed data)."""

import importlib.util

import numpy as np
import pytest

from heightpipe.config.settings import Settings
from heightpipe.formats.registry import get_format
from heightpipe.geo.footprint import wgs84_bounds_from_raster
from heightpipe.tiling.plan import plan_tiles
from heightpipe.tiling.runner import TileJob, run_tiling
from heightpipe.tiling.state import load_state, state_path

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("osgeo") is None or importlib.util.find_spec("zstandard") is None,
    reason="GDAL and zstandard required",
)


def _source(make_geotiff, tmp_path):
    from heightpipe.tiling.plan import lonlat_to_mercator

    x0, y0 = lonlat_to_mercator(12.0, 57.0)
    width = height = 200
    res = 30.0
    data = np.arange(width * height, dtype=np.float32).reshape(height, width) / 40.0 + 100.0
    data[:20, :20] = -9999.0
    path = make_geotiff(
        tmp_path / "src" / "dem.tif", data, epsg=3857, nodata=-9999.0,
        geotransform=(x0, res, 0.0, y0, 0.0, -res),
    )
    return path


def test_tile_runner_png_and_qet1_resume_parallel(make_geotiff, tmp_path):
    source = _source(make_geotiff, tmp_path)
    bounds = wgs84_bounds_from_raster(source)
    plan = plan_tiles(bounds, 12)
    assert plan.tile_count >= 1
    for name in ("png", "qet1"):
        settings = Settings(output_format=name, qet1_scale=4, workers=2, resolution=256)
        out = tmp_path / "out" / name
        job = TileJob(out, source, plan, name, settings, resume=False, workers=2)
        events = []
        result = run_tiling(job, progress=events.append)
        assert result.ok, result.failures
        assert result.stats.tiles_written > 0
        assert result.stats.tiles_written + result.stats.tiles_skipped_empty == plan.tile_count
        assert events[-1].done == plan.tile_count
        fmt = get_format(name)
        files = sorted(out.rglob(f"*{fmt.ext}"))
        assert len(files) == result.stats.tiles_written
        assert not list(out.rglob("*" + (".qet1" if name == "png" else ".png")))
        for tile in files:
            elev, nodata = fmt.decode(tile)
            valid = ~nodata
            assert valid.any() and np.isfinite(elev[valid]).all()
            assert elev[valid].min() >= 100.0 and elev[valid].max() <= 1400.0
        state = load_state(state_path(out))
        assert state is not None and state.complete and state.format == name
        again = run_tiling(TileJob(out, source, plan, name, settings, resume=True, workers=2))
        assert again.ok and again.stats.tiles_written == 0
        assert again.stats.tiles_skipped_existing == result.stats.tiles_written
        victim = files[0]
        victim.write_bytes(b"broken")
        repaired = run_tiling(TileJob(out, source, plan, name, settings, resume=True, workers=1))
        assert repaired.ok and repaired.stats.tiles_written >= 1
        assert fmt.validate(victim, settings)
