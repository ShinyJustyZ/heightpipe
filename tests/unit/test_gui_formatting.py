"""Pure text summary helper tests for the GUI pages (no Qt widgets needed)."""

from pathlib import Path
from types import SimpleNamespace

from heightpipe.gui.formatting import (
    inspection_file_rows,
    summarize_inspection,
    summarize_prepared,
    summarize_run_result,
)
from heightpipe.lidar.classification import ClassificationHistogram
from heightpipe.lidar.discover import LidarDiscovery, LidarInfo
from heightpipe.pipeline.inspect_stage import InputInspection


def _lidar_info(tmp_path: Path) -> LidarInfo:
    return LidarInfo(
        path=tmp_path / "cloud.las",
        point_count=10,
        min_x=500000.0,
        min_y=6700000.0,
        min_z=100.0,
        max_x=500010.0,
        max_y=6700010.0,
        max_z=110.0,
        epsg=25833,
        crs_present=True,
        wkt="PROJCS[...]",
        point_format=3,
        version="1.2",
        file_size=1234,
    )


def test_summarize_lidar_inspection_and_file_rows(tmp_path):
    info = _lidar_info(tmp_path)
    discovery = LidarDiscovery(
        source_dir=tmp_path,
        files=(info,),
        total_points=10,
        common_epsg=25833,
        crs_consistent=True,
        has_missing_crs=False,
        extent=(500000.0, 6700000.0, 500010.0, 6700010.0),
        min_z=100.0,
        max_z=110.0,
    )
    hist = ClassificationHistogram.from_array([2, 2, 5])
    inspection = InputInspection(
        source_dir=tmp_path,
        raster=None,
        lidar=discovery,
        histograms=((info.path, hist),),
    )
    text = summarize_inspection(inspection)
    assert "Input type: LiDAR point cloud(s)" in text
    assert "Files: 0 raster(s), 1 LiDAR file(s)" in text
    assert "CRS: EPSG:25833" in text
    assert "LiDAR points: 10" in text
    rows = inspection_file_rows(inspection)
    assert len(rows) == 1
    name, details, issues = rows[0]
    assert name == "cloud.las" and issues == "OK"
    assert "10 points" in details and "2 ground: 2" in details and "5 high vegetation: 1" in details


def test_summary_flags_missing_crs(tmp_path):
    info = LidarInfo(
        path=tmp_path / "a.las",
        point_count=1,
        min_x=0.0,
        min_y=0.0,
        min_z=0.0,
        max_x=1.0,
        max_y=1.0,
        max_z=1.0,
        epsg=None,
        crs_present=False,
        wkt=None,
        point_format=0,
        version="1.2",
        file_size=10,
    )
    discovery = LidarDiscovery(
        source_dir=tmp_path,
        files=(info,),
        total_points=1,
        common_epsg=None,
        crs_consistent=False,
        has_missing_crs=True,
        extent=(0.0, 0.0, 1.0, 1.0),
        min_z=0.0,
        max_z=1.0,
    )
    inspection = InputInspection(source_dir=tmp_path, raster=None, lidar=discovery)
    assert "missing / inconsistent" in summarize_inspection(inspection)
    assert inspection_file_rows(inspection)[0][2] == "no CRS / unknown EPSG"


def test_summarize_prepared_with_lidar_and_warnings(tmp_path):
    bounds = SimpleNamespace(format_bounds_txt=lambda: "minX: 1.0, minZ: 2.0, maxX: 3.0, maxZ: 4.0")
    prepared = SimpleNamespace(
        bounds=bounds,
        suggested_zoom=16,
        resolution_m=1.234,
        elevation=SimpleNamespace(min_value=100, max_value=120),
        fixes={"projection": 1, "flip": 0, "nodata": 2},
        lidar_rasters=(
            SimpleNamespace(
                path=Path("0000_cloud.tif"),
                spec=SimpleNamespace(width=24, height=24),
                filled_cells=576,
                min_z=100.0,
                max_z=117.25,
            ),
        ),
        lidar_files=(object(),),
        warnings=("NoData missing",),
        work_dir=tmp_path / "work",
    )
    text = summarize_prepared(prepared)
    assert "minX: 1.0" in text and "Suggested zoom: 16" in text
    assert "projection: 1, nodata: 2" in text and "flip" not in text
    assert "0000_cloud.tif: 24×24 cells, filled 576, z 100..117.25 m" in text
    assert "Warning: NoData missing" in text


def test_summarize_run_result_with_failures_and_verify():
    result = SimpleNamespace(
        dataset_dir=Path("out/demo"),
        plan=SimpleNamespace(zoom=15, tile_count=4),
        tiling=SimpleNamespace(
            stats=SimpleNamespace(
                tiles_written=3,
                tiles_skipped_empty=1,
                tiles_skipped_existing=0,
                tiles_failed=1,
                bytes_written=2048,
            ),
            elapsed_s=1.5,
            failures=(SimpleNamespace(x=1, y=2, reason="overflow 9000..9500"),),
        ),
        bounds_file=Path("out/demo/bounds.txt"),
        verify=SimpleNamespace(
            ok=True,
            actual_tiles=3,
            expected_tiles=4,
            skipped_empty=1,
            nodata_fraction=0.25,
            qet1_max_error=0.1,
            issues=(),
        ),
        messages=("note",),
    )
    text = summarize_run_result(result, "qet1")
    assert "Format: qet1" in text and "Zoom: 15" in text
    assert "written 3, empty skipped 1" in text and "failed 1" in text
    assert "failed 1/2: overflow 9000..9500" in text
    assert "Verify: OK" in text and "QET1 max error: 0.1000 m" in text
    assert "Note: note" in text
