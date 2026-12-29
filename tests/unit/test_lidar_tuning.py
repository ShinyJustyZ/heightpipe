"""LiDAR tuning API tests: sample selection, classified variants, fake external backend."""

import importlib.util

import numpy as np
import pytest

from heightpipe.core.errors import CancelledError, LidarError
from heightpipe.core.events import CancelToken
from heightpipe.lidar import cloudcompare, pdal_ground
from heightpipe.lidar.classification import ClassSelection, iter_point_chunks
from heightpipe.lidar.options import CsfParams, RasterizeParams
from heightpipe.lidar.rasterize import build_grid
from heightpipe.lidar.sample import (
    SampleArea,
    read_sample,
    select_sample_area,
    write_points_las,
)
from heightpipe.lidar.tuning import (
    TuningRequest,
    TuningVariant,
    build_tuning_request,
    default_variants,
    run_tuning,
)

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("laspy") is None, reason="laspy not installed"
)


def _terrain_cloud(size: int = 12, base: float = 500000.0, offset: float = 6500000.0):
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
                zs.append(130.0 + row)
                classes.append(5)
    return xs, ys, zs, classes


def test_select_sample_area_center_clamped_and_small_bounds():
    bounds = (0.0, 0.0, 20.0, 20.0)
    area = select_sample_area(bounds, size_m=10.0)
    assert area.bounds == pytest.approx((5.0, 5.0, 15.0, 15.0))
    assert area.center == pytest.approx((10.0, 10.0))
    assert area.width == 10.0 and area.height == 10.0
    edge = select_sample_area(bounds, size_m=10.0, center=(-50.0, 99.0))
    assert edge.bounds == pytest.approx((0.0, 10.0, 10.0, 20.0))
    huge = select_sample_area((0.0, 0.0, 4.0, 6.0), size_m=100.0)
    assert huge.bounds == pytest.approx((0.0, 0.0, 4.0, 6.0))
    shifted = select_sample_area(bounds, size_m=4.0, center=(12.0, 8.0))
    assert shifted.bounds == pytest.approx((10.0, 6.0, 14.0, 10.0))
    with pytest.raises(LidarError, match="sample size"):
        select_sample_area(bounds, size_m=0)
    with pytest.raises(LidarError, match="invalid sample area"):
        SampleArea(5.0, 5.0, 5.0, 6.0)


def test_read_sample_filters_area_and_subsamples(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud(8)
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    area = SampleArea(500002.0, 6500002.0, 500005.0, 6500005.0)
    sample = read_sample(path, area, chunk_size=10)
    assert sample.point_count == sample.total_in_area
    assert sample.point_count == 12
    assert sample.x.min() >= 500002.0 and sample.x.max() <= 500005.0
    small = read_sample(path, area, chunk_size=10, max_points=7)
    assert small.point_count == 7 and small.total_in_area == sample.total_in_area
    again = read_sample(path, area, chunk_size=10, max_points=7)
    assert again.x.tolist() == small.x.tolist()
    empty_area = SampleArea(600000.0, 600000.0, 600010.0, 600010.0)
    assert read_sample(path, empty_area).point_count == 0
    with pytest.raises(LidarError, match="max_points"):
        read_sample(path, area, max_points=0)


def test_read_sample_reservoir_stays_bounded_across_chunks(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud(16)
    path = make_las(tmp_path / "big.las", xs, ys, zs, classification=classes)
    area = SampleArea(500000.0, 6500000.0, 500016.0, 6500016.0)
    first = read_sample(path, area, max_points=25, chunk_size=17)
    second = read_sample(path, area, max_points=25, chunk_size=17)
    assert first.total_in_area == len(classes)
    assert first.point_count == 25
    assert first.x.tolist() == second.x.tolist() and first.z.tolist() == second.z.tolist()
    assert len(set(first.z.tolist())) > 1, "reservoir must not just keep the first 25 points"
    full = read_sample(path, area, max_points=len(classes) + 10, chunk_size=17)
    assert full.point_count == full.total_in_area == len(classes)


def test_write_points_las_roundtrip_with_optional_crs(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud(2)
    source = make_las(tmp_path / "source.las", xs, ys, zs, classification=classes)
    sample = read_sample(source, SampleArea(500000.0, 6500000.0, 500002.0, 6500002.0))
    target = write_points_las(tmp_path / "sample.las", sample, source_path=source)
    restored = read_sample(target, SampleArea(500000.0, 6500000.0, 500002.0, 6500002.0))
    assert restored.point_count == sample.point_count
    assert sorted(restored.z.tolist()) == pytest.approx(sorted(sample.z.tolist()))


def test_variant_validation_and_dict_roundtrip():
    with pytest.raises(LidarError, match="name"):
        TuningVariant(name=" ")
    with pytest.raises(LidarError, match="engine"):
        TuningVariant(name="x", engine="magic")
    with pytest.raises(LidarError, match="needs scalar_field_index"):
        TuningVariant(name="x", engine="cloudcompare-classified")
    with pytest.raises(LidarError, match="filter_min > filter_max"):
        TuningVariant(
            name="x",
            engine="cloudcompare-classified",
            scalar_field_index=5,
            filter_min=2.0,
            filter_max=1.0,
        )
    variant = TuningVariant(
        name="ground",
        engine="laspy",
        description="ground",
        selection=ClassSelection.ground(),
    )
    assert TuningVariant.from_dict(variant.to_dict()) == variant
    csf_variant = TuningVariant(name="csf", engine="cloudcompare-csf", csf=CsfParams(scene="FLAT"))
    assert TuningVariant.from_dict(csf_variant.to_dict()) == csf_variant
    plain = TuningVariant(name="defaults")
    assert plain.selection == ClassSelection.ground()
    assert len(default_variants()) == 4


def test_build_tuning_request_uses_las_bounds(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud(10)
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    request = build_tuning_request(path, size_m=4.0)
    assert request.source_path == path and request.epsg is None
    assert request.area.width == 4.0 and request.area.height == 4.0
    assert request.area.center == pytest.approx((500005.0, 6500005.0))
    assert len(request.variants) == 4
    request.validate()
    with pytest.raises(LidarError, match="does not exist"):
        TuningRequest(
            source_path=tmp_path / "missing.las", area=request.area, variants=request.variants
        ).validate()
    with pytest.raises(LidarError, match="at least one variant"):
        TuningRequest(source_path=path, area=request.area, variants=()).validate()
    with pytest.raises(LidarError, match="unique"):
        TuningRequest(
            source_path=path,
            area=request.area,
            variants=(TuningVariant(name="a"), TuningVariant(name="a")),
        ).validate()


def test_run_tuning_reuses_preloaded_sample(make_las, tmp_path, monkeypatch):
    xs, ys, zs, classes = _terrain_cloud(5)
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    area = SampleArea(500000.0, 6500000.0, 500005.0, 6500005.0)
    sample = read_sample(path, area, chunk_size=10)
    request = TuningRequest(
        source_path=path,
        area=area,
        variants=(TuningVariant(name="ground", engine="laspy"),),
    )

    def fail_read(*_args, **_kwargs):
        raise AssertionError("run_tuning must reuse the preloaded sample")

    monkeypatch.setattr("heightpipe.lidar.tuning.read_sample", fail_read)
    result = run_tuning(request, sample=sample)
    assert result.sample_points == sample.point_count
    assert result.results[0].ok is True and result.results[0].grid is not None


def test_run_tuning_classified_and_fake_external_backend(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud(8)
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    variants = (
        TuningVariant(name="ground", engine="laspy", selection=ClassSelection.ground()),
        TuningVariant(
            name="missing-class", engine="laspy", selection=ClassSelection.from_codes([9])
        ),
        TuningVariant(name="cc-csf", engine="cloudcompare-csf", csf=CsfParams("SLOPE")),
        TuningVariant(name="pdal-csf", engine="pdal-csf", csf=CsfParams("FLAT")),
    )
    request = TuningRequest(
        source_path=path,
        area=SampleArea(500000.0, 6500000.0, 500008.0, 6500008.0),
        raster=RasterizeParams(grid_step=1.0, cell_stat="min"),
        variants=variants,
    )
    calls = []

    def fake_external(variant, sample_las, work_dir, req):
        calls.append((variant.name, sample_las.is_file(), work_dir.is_dir()))
        points = list(iter_point_chunks(sample_las, chunk_size=50))
        all_points = np.concatenate([p.z for p in points])
        return build_grid(
            np.concatenate([p.x for p in points]),
            np.concatenate([p.y for p in points]),
            all_points,
            req.raster,
            bounds=req.area.bounds,
        )

    events = []
    result = run_tuning(request, external_runner=fake_external, progress=events.append)
    ground_total = sum(1 for code in classes if code == 2)
    assert result.sample_points == result.total_in_area == len(classes)
    assert events[-1].message == "tuning complete" and events[-1].stage == "tuning"
    by_name = {item.variant.name: item for item in result.results}
    ground = by_name["ground"]
    assert ground.ok is True and ground.filtered_points == ground_total
    assert ground.grid is not None and ground.grid.filled_cells == 64
    assert ground.grid.value_range() == pytest.approx((100.0, 101.75 + 3.5))
    missing = by_name["missing-class"]
    assert missing.ok is False and missing.filtered_points == 0
    assert "no sample points match" in missing.error
    assert by_name["cc-csf"].ok is True and by_name["cc-csf"].filtered_points is None
    assert by_name["pdal-csf"].ok is True
    assert [call[0] for call in calls] == ["cc-csf", "pdal-csf"]
    assert all(call[1] and call[2] for call in calls)
    payload = result.to_dict()
    assert payload["sample_points"] == result.sample_points
    assert [row["ok"] for row in payload["results"]] == [True, False, True, True]


def test_run_tuning_reports_missing_external_engines_gracefully(make_las, tmp_path, monkeypatch):
    xs, ys, zs, classes = _terrain_cloud(4)
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    monkeypatch.delenv(cloudcompare.ENV_VAR, raising=False)
    monkeypatch.delenv(pdal_ground.ENV_VAR, raising=False)
    monkeypatch.setattr(cloudcompare.shutil, "which", lambda _name: None)
    monkeypatch.setattr(pdal_ground.shutil, "which", lambda _name: None)
    request = build_tuning_request(path, size_m=4.0)
    result = run_tuning(request)
    by_engine = {item.variant.engine: item for item in result.results}
    assert by_engine["laspy"].ok is True
    assert by_engine["cloudcompare-csf"].ok is False
    assert "CloudCompare is not installed" in by_engine["cloudcompare-csf"].error
    assert by_engine["pdal-csf"].ok is False
    assert "PDAL is not installed" in by_engine["pdal-csf"].error


def test_run_tuning_empty_area_and_cancel(make_las, tmp_path):
    xs, ys, zs, classes = _terrain_cloud(3)
    path = make_las(tmp_path / "cloud.las", xs, ys, zs, classification=classes)
    far = TuningRequest(
        source_path=path,
        area=SampleArea(700000.0, 700000.0, 700010.0, 700010.0),
        variants=(TuningVariant(name="ground"),),
    )
    with pytest.raises(LidarError, match="no LiDAR points inside sample area"):
        run_tuning(far)
    token = CancelToken()
    token.cancel()
    request = build_tuning_request(
        path, size_m=3.0, variants=(TuningVariant(name="ground"), TuningVariant(name="g2"))
    )
    with pytest.raises(CancelledError):
        run_tuning(request, cancel_token=token)
