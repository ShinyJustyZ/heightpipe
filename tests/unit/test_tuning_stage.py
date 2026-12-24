"""Pipeline LiDAR tuning stage tests: request serialization, before/after grids, fake backend."""

import numpy as np
import pytest

from heightpipe.core.events import CancelToken
from heightpipe.lidar import cloudcompare, pdal_ground
from heightpipe.lidar.classification import ClassSelection, iter_point_chunks
from heightpipe.lidar.options import CsfParams, RasterizeParams
from heightpipe.lidar.rasterize import build_grid
from heightpipe.pipeline.tuning_stage import (
    TuningJobRequest,
    grid_preview_arrays,
    run_tuning_job,
    sample_area_presets,
)


def _terrain_cloud(size=8, base=500000.0, offset=6500000.0):
    xs, ys, zs, classes = [], [], [], []
    for row in range(size):
        for col in range(size):
            xs.append(base + col + 0.5)
            ys.append(offset + row + 0.5)
            zs.append(100.0 + row * 0.25 + col * 0.5)
            classes.append(2)
            if (row + col) % 3 == 0:
                xs.append(base + col + 0.5)
                ys.append(offset + row + 0.5)
                zs.append(160.0 + row)
                classes.append(5)
    return xs, ys, zs, classes


def test_sample_presets_are_clamped_and_cover_center_corners():
    presets = sample_area_presets((0.0, 0.0, 20.0, 40.0), size_m=4.0)
    assert [p.key for p in presets] == [
        "center",
        "northwest",
        "northeast",
        "southwest",
        "southeast",
    ]
    by_key = {p.key: p for p in presets}
    assert by_key["center"].area.bounds == pytest.approx((8.0, 18.0, 12.0, 22.0))
    assert by_key["northwest"].area.bounds == pytest.approx((0.0, 36.0, 4.0, 40.0))
    assert by_key["southeast"].area.bounds == pytest.approx((16.0, 0.0, 20.0, 4.0))
    assert all(p.area.width == 4.0 and p.area.height == 4.0 for p in presets)
    assert by_key["northwest"].to_dict()["center"] == [2.0, 38.0]


def test_job_request_dict_roundtrip_and_validation(tmp_path):
    source = tmp_path / "cloud.las"
    request = TuningJobRequest(
        source_path=source,
        engine="cloudcompare-csf",
        selection=ClassSelection.from_codes([2, 5]),
        csf=CsfParams(scene="RELIEF", cloth_resolution=0.75, class_threshold=0.3),
        raster=RasterizeParams(grid_step=0.5, cell_stat="avg", empty_fill="nearest"),
        size_m=50.0,
        center=(10.0, 20.0),
        epsg=25833,
    )
    restored = TuningJobRequest.from_dict(request.to_dict())
    assert restored == request
    with pytest.raises(Exception, match="does not exist"):
        request.validate()
    source.write_bytes(b"not a las")
    bad_engine = TuningJobRequest(source_path=source, engine="magic")
    with pytest.raises(Exception, match="tuning engine"):
        bad_engine.validate()
    bad_size = TuningJobRequest(source_path=source, size_m=0.0)
    with pytest.raises(Exception, match="sample size"):
        bad_size.validate()
    bad_center = TuningJobRequest(source_path=source, center=(float("nan"), 0.0))
    with pytest.raises(Exception, match="sample center"):
        bad_center.validate()


def test_run_tuning_job_classified_before_after_improves_outliers(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud()
    source = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    request = TuningJobRequest(
        source_path=source,
        engine="laspy",
        selection=ClassSelection.ground(),
        raster=RasterizeParams(grid_step=1.0, cell_stat="avg"),
        size_m=8.0,
    )
    events = []
    result = run_tuning_job(request, progress=events.append)
    assert result.ok is True and result.error is None
    assert result.before.ok and result.after.ok
    assert result.sample_points == len(classes) and result.total_in_area == len(classes)
    assert result.before.filtered_points == len(classes)
    assert result.after.filtered_points == sum(1 for c in classes if c == 2)
    before_range = result.before.grid.value_range()
    after_range = result.after.grid.value_range()
    assert before_range is not None and after_range is not None
    assert before_range[1] > after_range[1] + 20.0
    assert before_range[0] >= after_range[0] - 1e-6
    assert events[-1].stage == "tuning" and events[-1].done == events[-1].total == 3
    payload = result.to_dict()
    assert payload["ok"] is True and payload["request"]["engine"] == "laspy"
    assert payload["after"]["ok"] is True and payload["before"]["filled_cells"] > 0
    elev, nodata = grid_preview_arrays(result.after.grid)
    assert elev.shape == nodata.shape and not np.any(np.isnan(elev[~nodata]))


def test_run_tuning_job_external_fake_backend_shows_improvement(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud()
    source = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    request = TuningJobRequest(
        source_path=source,
        engine="pdal-csf",
        csf=CsfParams(scene="FLAT", cloth_resolution=0.4, class_threshold=0.25),
        raster=RasterizeParams(grid_step=1.0, cell_stat="avg"),
        size_m=8.0,
    )
    calls = []

    def fake_external(variant, sample_las, work_dir, req):
        calls.append((variant.name, variant.description, sample_las.is_file()))
        chunks = list(iter_point_chunks(sample_las, chunk_size=64))
        x = np.concatenate([c.x for c in chunks])
        y = np.concatenate([c.y for c in chunks])
        z = np.concatenate([c.z for c in chunks])
        cls = np.concatenate([c.classification for c in chunks])
        keep = cls == 2
        return build_grid(x[keep], y[keep], z[keep], req.raster, bounds=req.area.bounds)

    result = run_tuning_job(request, external_runner=fake_external)
    assert result.ok is True
    assert calls and calls[0][0] == "after-ground-filter"
    assert "PDAL CSF" in calls[0][1] and "FLAT" in calls[0][1]
    before_max = result.before.grid.value_range()[1]
    after_max = result.after.grid.value_range()[1]
    assert before_max > after_max + 20.0
    assert result.after.filtered_points is None
    assert result.request.csf.cloth_resolution == 0.4


def test_run_tuning_job_missing_external_and_cancel(make_las, tmp_path, monkeypatch):
    xs, ys, zs, classes = _terrain_cloud(size=4)
    source = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    monkeypatch.delenv(cloudcompare.ENV_VAR, raising=False)
    monkeypatch.delenv(pdal_ground.ENV_VAR, raising=False)
    monkeypatch.setattr(cloudcompare.shutil, "which", lambda _name: None)
    monkeypatch.setattr(pdal_ground.shutil, "which", lambda _name: None)
    request = TuningJobRequest(source_path=source, engine="cloudcompare-csf", size_m=4.0)
    result = run_tuning_job(request)
    assert result.ok is False
    assert "CloudCompare is not installed" in (result.error or "")
    assert result.before.ok is True and result.before.grid is not None
    token = CancelToken()
    token.cancel()
    with pytest.raises(Exception, match="cancel"):
        run_tuning_job(request, cancel_token=token)
