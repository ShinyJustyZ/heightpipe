"""Pure text summary helper tests for the GUI pages (no Qt widgets needed)."""

from pathlib import Path
from types import SimpleNamespace

from heightpipe.geo.inspect import DatasetInspection, RasterInfo
from heightpipe.gui.formatting import (
    dataset_has_tiles,
    fixes_overview,
    format_pixel_resolution,
    inspection_file_rows,
    inspection_takeaway,
    plan_estimate_stats,
    prepared_details_text,
    prepared_details_truncated,
    prepared_stats,
    run_result_stats,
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
    assert "CRS: missing" in summarize_inspection(inspection)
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
    stats = prepared_stats(prepared)
    assert stats == [
        ("16", "Suggested zoom"),
        ("1.23 m", "Ground detail"),
        ("100.0 to 120.0 m", "Elevation range"),
        ("3", "Fixes applied"),
    ]
    text = summarize_prepared(prepared)
    assert "minX: 1.0" in text and "Suggested zoom" not in text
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
    stats = run_result_stats(result)
    assert stats == [
        ("3", "Tiles created"),
        ("1", "Empty skipped"),
        ("2.00 KB", "Output size"),
        ("1.5 s", "Time"),
    ]
    text = summarize_run_result(result, "qet1")
    assert "Format: QET1" in text and "Zoom: 15" in text
    assert "Existing kept: 0" in text and "Failed: 1" in text
    assert "failed 1/2: overflow 9000..9500" in text
    assert "Verify: OK" in text and "QET1 max error: 0.1000 m" in text
    assert "Note: note" in text


def test_summarize_run_result_verify_skip_and_fast_modes():
    base = SimpleNamespace(
        dataset_dir=Path("out/demo"),
        plan=SimpleNamespace(zoom=15, tile_count=4),
        tiling=None,
        bounds_file=Path("out/demo/bounds.txt"),
        verify=None,
        messages=("post-run verification skipped (verify_mode=skip)",),
        verify_mode="skip",
    )
    skipped = summarize_run_result(base, "png")
    assert "Verify: skipped (verify_mode=skip)" in skipped
    assert "Note: post-run verification skipped (verify_mode=skip)" in skipped

    fast = SimpleNamespace(
        **{
            **base.__dict__,
            "verify": SimpleNamespace(
                ok=True,
                actual_tiles=4,
                expected_tiles=4,
                skipped_empty=0,
                nodata_fraction=0.0,
                qet1_max_error=None,
                issues=(),
            ),
            "messages": ("fast verification: source sampling skipped",),
            "verify_mode": "fast",
        }
    )
    text = summarize_run_result(fast, "png")
    assert "Verify: OK" in text and "fast mode (source sampling skipped)" in text


def _raster_info(tmp_path: Path, *, epsg: int | None, nodata: float | None, flipped: bool):
    return RasterInfo(
        path=tmp_path / "dem.tif",
        driver="GTiff",
        width=16,
        height=16,
        bands=1,
        dtype="Float32",
        crs_present=epsg is not None,
        epsg=epsg,
        pixel_size_x=1.0,
        pixel_size_y=-1.0 if not flipped else 1.0,
        flipped=flipped,
        nodata=nodata,
        min_value=0.0,
        max_value=10.0,
    )


def _raster_inspection(tmp_path: Path, info: RasterInfo) -> InputInspection:
    dataset = DatasetInspection(
        source_dir=tmp_path,
        files=(info,),
        common_epsg=info.epsg,
        crs_consistent=info.epsg is not None,
        has_missing_crs=info.epsg is None,
        resolution=1.0,
        extent=(0.0, 0.0, 16.0, 16.0),
        min_value=0.0,
        max_value=10.0,
    )
    return InputInspection(source_dir=tmp_path, raster=dataset, lidar=None)


def test_fixes_overview_clean_and_problem_cases(tmp_path):
    clean = _raster_inspection(
        tmp_path, _raster_info(tmp_path, epsg=25833, nodata=-32768.0, flipped=False)
    )
    clean_overview = fixes_overview(clean)
    assert "No fixes needed" in clean_overview.summary
    assert "EPSG:25833" in clean_overview.summary and "north-up" in clean_overview.summary
    assert not clean_overview.needs_epsg and not clean_overview.needs_nodata
    assert clean_overview.flipped == 0 and clean_overview.has_raster

    problems = _raster_inspection(
        tmp_path, _raster_info(tmp_path, epsg=None, nodata=None, flipped=True)
    )
    problem_overview = fixes_overview(problems)
    assert "Action needed" in problem_overview.summary
    assert "EPSG" in problem_overview.summary and "NoData" in problem_overview.summary
    assert "flipped" in problem_overview.summary.lower()
    assert problem_overview.needs_epsg and problem_overview.needs_nodata
    assert problem_overview.flipped == 1


def test_dataset_has_tiles_detects_existing_output(tmp_path):
    assert not dataset_has_tiles(tmp_path / "out", 16)
    tile = tmp_path / "out" / "16" / "1" / "2.png"
    tile.parent.mkdir(parents=True)
    tile.write_bytes(b"x")
    assert dataset_has_tiles(tmp_path / "out", 16)
    assert not dataset_has_tiles(tmp_path / "out", 15)
    assert dataset_has_tiles(tmp_path / "out", None)


def test_inspection_takeaway_and_rounded_summary(tmp_path):
    files = tuple(
        _raster_info(tmp_path, epsg=25833, nodata=-32767.0, flipped=False) for _index in range(2)
    )
    files = tuple(
        RasterInfo(
            **{
                **info.__dict__,
                "path": tmp_path / f"dem{index}.tif",
                "width": 15010,
                "height": 15010,
                "min_value": -0.683482,
                "max_value": 121.161,
            }
        )
        for index, info in enumerate(files)
    )
    dataset = DatasetInspection(
        source_dir=tmp_path,
        files=files,
        common_epsg=25833,
        crs_consistent=True,
        has_missing_crs=False,
        resolution=1.0,
        extent=(500000.0, 6700000.0, 515000.0, 6730000.0),
        min_value=-0.683482,
        max_value=121.161,
    )
    inspection = InputInspection(source_dir=tmp_path, raster=dataset, lidar=None)
    assert inspection_takeaway(inspection) == (
        "2 terrain files covering ~15 × 30 km, 1 m detail, ready to tile"
    )
    details = summarize_inspection(inspection)
    assert "Elevation range: -0.7 m to 121.2 m" in details
    assert "121.161" not in details

    missing_crs = DatasetInspection(
        source_dir=tmp_path,
        files=files,
        common_epsg=None,
        crs_consistent=False,
        has_missing_crs=True,
        resolution=1.0,
        extent=dataset.extent,
        min_value=-0.683482,
        max_value=121.161,
    )
    inspection_bad = InputInspection(source_dir=tmp_path, raster=missing_crs, lidar=None)
    assert inspection_takeaway(inspection_bad).endswith("enter the EPSG code below to continue")


def test_plan_and_resolution_helpers():
    assert format_pixel_resolution(1.226, 1.0) == "1.23 m per pixel (near your 1.0 m source)"
    assert "coarser" in format_pixel_resolution(5.0, 1.0)
    assert "finer" in format_pixel_resolution(0.5, 1.0)
    estimate = SimpleNamespace(
        tile_count=5500,
        columns=80,
        rows=69,
        ground_resolution_m=1.226,
        estimated_bytes=154000000,
    )
    stats = plan_estimate_stats(estimate, "png")
    assert stats[0] == ("5,500", "Planned tiles")
    assert stats[1] == ("80 × 69", "Tile grid")
    assert stats[2] == ("1.23 m", "Per pixel")
    assert stats[3][1] == "Estimated size (PNG)"


def test_inspection_file_rows_cap_adds_summary_row(tmp_path):
    base = _raster_info(tmp_path, epsg=25833, nodata=-9999.0, flipped=False)
    files = tuple(
        RasterInfo(**{**base.__dict__, "path": tmp_path / f"dem_{index:04d}.tif"})
        for index in range(3200)
    )
    dataset = DatasetInspection(
        source_dir=tmp_path,
        files=files,
        common_epsg=25833,
        crs_consistent=True,
        has_missing_crs=False,
        resolution=1.0,
        extent=(0.0, 0.0, 16.0, 16.0),
        min_value=0.0,
        max_value=10.0,
    )
    inspection = InputInspection(source_dir=tmp_path, raster=dataset, lidar=None)
    assert len(inspection_file_rows(inspection)) == 3200
    rows = inspection_file_rows(inspection, limit=200)
    assert len(rows) == 201
    assert rows[-1][0] == "… and 3000 more files"
    assert rows[0][0] == "dem_0000.tif"


def test_summarize_prepared_caps_lidar_and_warnings_but_details_has_more(tmp_path):
    bounds = SimpleNamespace(format_bounds_txt=lambda: "minX: 1.0, minZ: 2.0, maxX: 3.0, maxZ: 4.0")
    rasters = tuple(
        SimpleNamespace(
            path=Path(f"{index:04d}_cloud.tif"),
            spec=SimpleNamespace(width=24, height=24),
            filled_cells=576,
            min_z=100.0,
            max_z=117.25,
        )
        for index in range(45)
    )
    warnings = tuple(f"warning {index}" for index in range(60))
    prepared = SimpleNamespace(
        bounds=bounds,
        suggested_zoom=16,
        resolution_m=1.234,
        elevation=SimpleNamespace(min_value=100, max_value=120),
        fixes={"projection": 1},
        lidar_rasters=rasters,
        lidar_files=tuple(object() for _ in range(45)),
        warnings=warnings,
        work_dir=tmp_path / "work",
    )
    text = summarize_prepared(prepared)
    assert text.count("cells, filled 576") == 20
    assert "… and 25 more" in text
    assert text.count("Warning: ") == 20
    assert "… and 40 more warnings" in text
    assert prepared_details_truncated(prepared)
    detail = prepared_details_text(prepared)
    assert detail.count("cells, filled 576") == 45
    assert detail.count("Warning: ") == 60
    capped = prepared_details_text(prepared, max_lines=12).splitlines()
    assert len(capped) <= 13 and "more line(s)" in capped[-1]
