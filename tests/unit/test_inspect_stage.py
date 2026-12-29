"""Combined raster/LiDAR inspection helper tests (CLI inspect and GUI payloads)."""

import importlib.util

import pytest

from heightpipe.core.errors import GeoError
from heightpipe.pipeline.inspect_stage import inspect_inputs

has_gdal = importlib.util.find_spec("osgeo") is not None
has_laspy = importlib.util.find_spec("laspy") is not None


def test_inspect_inputs_empty_folder_raises(tmp_path):
    with pytest.raises(GeoError, match="no raster files"):
        inspect_inputs(tmp_path)


def test_inspect_inputs_missing_folder_raises(tmp_path):
    with pytest.raises(GeoError, match="does not exist"):
        inspect_inputs(tmp_path / "missing")


@pytest.mark.skipif(not has_gdal, reason="GDAL Python bindings not installed")
def test_inspect_inputs_raster_only_keeps_legacy_payload(make_geotiff, ramp, tmp_path):
    make_geotiff(tmp_path / "dem.tif", ramp(4, 4), epsg=3857, nodata=-9999.0)
    result = inspect_inputs(tmp_path)
    assert result.kind == "raster" and result.lidar is None
    payload = result.to_dict()
    assert payload["kind"] == "raster"
    assert payload["file_count"] == 1 and payload["common_epsg"] == 3857
    assert payload["raster_file_count"] == 1 and payload["lidar_file_count"] == 0
    assert payload["files"][0]["epsg"] == 3857
    assert "lidar" not in payload


@pytest.mark.skipif(not has_laspy, reason="laspy not installed")
def test_inspect_inputs_lidar_only_with_histograms(make_las, tmp_path):
    make_las(
        tmp_path / "cloud.las",
        [0.5, 1.5, 2.5, 3.5],
        [0.5, 0.5, 0.5, 0.5],
        [10.0, 11.0, 12.0, 13.0],
        classification=[2, 2, 5, 2],
    )
    result = inspect_inputs(tmp_path, compute_stats=False, with_histograms=True)
    assert result.kind == "lidar" and result.raster is None
    assert result.common_epsg is None and result.has_missing_crs is True
    histogram = result.histogram_for(tmp_path / "cloud.las")
    assert histogram is not None and histogram.total == 4
    payload = result.to_dict()
    assert payload["kind"] == "lidar" and payload["file_count"] == 1
    assert payload["lidar_file_count"] == 1 and payload["raster_file_count"] == 0
    assert payload["lidar"]["total_points"] == 4
    assert payload["lidar"]["histograms"][str(tmp_path / "cloud.las")]["counts"] == {
        "2": 3,
        "5": 1,
    }


def test_inspect_inputs_rasters_cache_source_footprints(make_geotiff, ramp, tmp_path):
    make_geotiff(
        tmp_path / "dem.tif",
        ramp(4, 4),
        epsg=4326,
        nodata=-9999.0,
        geotransform=(11.8, 0.01, 0.0, 57.8, 0.0, -0.01),
    )
    from heightpipe.pipeline.source_footprint import compute_source_footprints

    result = inspect_inputs(tmp_path, compute_stats=False)
    assert result.footprints_ready is True
    assert len(result.footprints) == 1 and result.footprints[0].label == "dem.tif"
    assert compute_source_footprints(result) is result.footprints


@pytest.mark.skipif(
    not (has_gdal and has_laspy), reason="GDAL Python bindings or laspy not installed"
)
def test_inspect_inputs_mixed_keeps_raster_top_level(make_geotiff, make_las, ramp, tmp_path):
    make_geotiff(tmp_path / "dem.tif", ramp(4, 4), epsg=3857, nodata=-9999.0)
    make_las(
        tmp_path / "cloud.las",
        [0.5, 1.5],
        [0.5, 0.5],
        [10.0, 11.0],
        classification=[2, 5],
    )
    result = inspect_inputs(tmp_path, compute_stats=False)
    assert result.kind == "mixed"
    payload = result.to_dict()
    assert payload["common_epsg"] == 3857
    assert payload["file_count"] == 2
    assert payload["raster_file_count"] == 1 and payload["lidar_file_count"] == 1
    assert payload["raster"]["file_count"] == 1
    assert payload["lidar"]["file_count"] == 1
