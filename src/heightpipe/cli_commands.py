"""Command handlers and human/JSON output for the headless HeightPipe CLI."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from pathlib import Path

from heightpipe.cli_support import (
    bounds_from_dataset,
    find_zoom,
    lidar_options_from_args,
    settings_for_args,
)
from heightpipe.core.errors import HeightPipeError, TilingError

EXIT_OK = 0
EXIT_ERROR = 1


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_inspect(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.pipeline.inspect_stage import inspect_inputs

    configure_logging(level=logging.WARNING, stream=False)
    result = inspect_inputs(args.source)
    if args.json:
        _print_json(result.to_dict())
        return EXIT_OK
    crs_text = f"EPSG:{result.common_epsg}" if result.common_epsg else "missing/inconsistent"
    total_files = (len(result.raster.files) if result.raster else 0) + (
        len(result.lidar.files) if result.lidar else 0
    )
    print(f"source: {result.source_dir}")
    print(f"kind: {result.kind}")
    print(f"files: {total_files}")
    print(f"crs: {crs_text} (consistent={result.crs_consistent}, missing={result.has_missing_crs})")
    extent = result.extent
    print(f"extent: {', '.join(f'{v:g}' for v in extent)}")
    if result.raster is not None:
        raster = result.raster
        print(f"resolution: {raster.resolution:g} (source CRS units)")
        if raster.min_value is not None and raster.max_value is not None:
            print(f"elevation: {raster.min_value:g} .. {raster.max_value:g}")
        for info in raster.files:
            flags = []
            if not info.crs_present:
                flags.append("no-crs")
            if info.flipped:
                flags.append("flipped")
            if info.nodata is None:
                flags.append("no-nodata")
            flag_text = f" [{', '.join(flags)}]" if flags else ""
            print(
                f"  {info.path}: {info.width}x{info.height} x{info.bands} {info.dtype}, "
                f"px=({info.pixel_size_x:g}, {info.pixel_size_y:g}), "
                f"epsg={info.epsg}, nodata={info.nodata}{flag_text}"
            )
    if result.lidar is not None:
        lidar = result.lidar
        print(
            f"lidar: {len(lidar.files)} file(s), {lidar.total_points} points, "
            f"z={lidar.min_z:g}..{lidar.max_z:g}"
        )
        for info in lidar.files:
            histogram = result.histogram_for(info.path)
            classes = (
                ", ".join(
                    f"{row['code']} {row['name']}: {row['count']}" for row in histogram.rows()
                )
                if histogram is not None
                else "run with histograms for class counts"
            )
            print(
                f"  {info.path}: {info.point_count} points, "
                f"x={info.min_x:g}..{info.max_x:g}, y={info.min_y:g}..{info.max_y:g}, "
                f"epsg={info.epsg}, classes: {classes}"
            )
    return EXIT_OK


def cmd_prepare(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.pipeline.prepare_stage import prepare_dataset

    configure_logging(level=logging.INFO, stream=False)
    result = prepare_dataset(
        args.source,
        args.work,
        name=args.name,
        epsg=args.epsg,
        nodata_value=args.nodata,
        feet_to_metres=args.feet,
        zoom=args.zoom,
        lidar_options=lidar_options_from_args(args),
    )
    if args.json:
        _print_json(result.to_dict())
        return EXIT_OK
    print(f"dataset: {result.name}")
    print(f"source: {result.source_dir}")
    print(f"work: {result.work_dir}")
    print(f"dem vrt: {result.dem_vrt}")
    print(f"crs: EPSG:{result.crs_epsg} -> EPSG:3857")
    print(f"bounds (WGS84): {result.bounds.format_bounds_txt()}")
    print(
        f"zoom: {result.zoom} (suggested {result.suggested_zoom}, "
        f"res {result.resolution_m:.3f} m/px)"
    )
    if result.elevation is not None:
        print(f"elevation: {result.elevation.min_value} .. {result.elevation.max_value} m")
    if result.lidar_files:
        print(
            f"lidar: {len(result.lidar_files)} file(s) -> {len(result.lidar_rasters)} DEM raster(s)"
        )
        for raster in result.lidar_rasters:
            z_text = (
                f"{raster.min_z:g}..{raster.max_z:g} m"
                if raster.min_z is not None and raster.max_z is not None
                else "empty"
            )
            print(
                f"  {raster.path.name}: {raster.spec.width}x{raster.spec.height} "
                f"step={raster.spec.grid_step:g} stat={raster.cell_stat} "
                f"cells={raster.filled_cells} z={z_text}"
            )
    print(f"fixes: {result.fixes}")
    for warning in result.warnings:
        print(f"warning: {warning}")
    return EXIT_OK


def cmd_tile(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.core.paths import dataset_dir, dataset_json_path, validate_dataset_name
    from heightpipe.pipeline.bounds_out import write_bounds
    from heightpipe.pipeline.planning import check_plan_preflight
    from heightpipe.tiling.plan import plan_tiles
    from heightpipe.tiling.runner import TileJob, run_tiling
    from heightpipe.util.jsonio import read_json

    configure_logging(level=logging.WARNING, stream=False)
    work = Path(args.work)
    data = read_json(dataset_json_path(work))
    if not isinstance(data, dict):
        raise HeightPipeError(f"{dataset_json_path(work)} must contain a JSON object")
    source = data.get("dem_vrt")
    if not isinstance(source, str) or not Path(source).is_file():
        raise HeightPipeError(f"prepared DEM VRT is missing ({source!r}); rerun prepare")
    name = validate_dataset_name(args.name or str(data.get("name") or work.name))
    settings = settings_for_args(args)
    settings = replace(settings, output_format=args.format)
    settings.validate()
    zoom = int(args.zoom) if args.zoom is not None else int(data.get("zoom", 0))
    bounds = bounds_from_dataset(data)
    plan = plan_tiles(bounds, zoom)
    preflight = check_plan_preflight(args.out, bounds, zoom, settings.output_format)
    if args.dry_run:
        if args.json:
            _print_json(
                {
                    "dry_run": True,
                    "estimate": preflight.estimate.to_dict(),
                    "free_bytes": preflight.free_bytes,
                    "required_bytes": preflight.required_bytes,
                    "needs_force": preflight.needs_force,
                    "reasons": preflight.reasons(),
                    "summary": preflight.summary_text(),
                }
            )
        else:
            print(preflight.summary_text())
            for reason in preflight.reasons():
                print(f"preflight guard would refuse without --force: {reason}")
        return EXIT_OK
    if preflight.needs_force and not args.force:
        raise TilingError(preflight.refusal_message())
    out_dataset = dataset_dir(args.out, name)
    job = TileJob(
        dataset_dir=out_dataset,
        source_path=Path(source),
        plan=plan,
        format_name=settings.output_format,
        settings=settings,
        resume=bool(args.resume),
        workers=settings.workers,
        work_dir=work,
    )
    result = run_tiling(job)
    bounds_file = write_bounds(out_dataset, bounds) if result.ok else None
    data_out = result.to_dict()
    data_out["bounds_file"] = str(bounds_file) if bounds_file else None
    if args.json:
        _print_json(data_out)
        return EXIT_OK if result.ok else EXIT_ERROR
    stats = result.stats
    print(f"dataset: {out_dataset}")
    print(f"format: {result.format_name} (scale={settings.qet1_scale}) zoom={zoom}")
    if bounds_file is not None:
        print(f"bounds: {bounds_file}")
    print(
        f"tiles: total={stats.tiles_total} written={stats.tiles_written} "
        f"empty={stats.tiles_skipped_empty} existing={stats.tiles_skipped_existing} "
        f"failed={stats.tiles_failed} bytes={stats.bytes_written}"
    )
    for failure in result.failures[:20]:
        print(f"failed {failure.x}/{failure.y}: {failure.reason}")
    return EXIT_OK if result.ok else EXIT_ERROR


def cmd_run(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.pipeline.orchestrator import run_pipeline

    configure_logging(level=logging.WARNING, stream=False)
    settings = settings_for_args(args)
    settings.validate()
    result = run_pipeline(
        args.source,
        args.out,
        args.work,
        settings,
        name=args.name,
        epsg=args.epsg,
        nodata_value=args.nodata,
        feet_to_metres=args.feet,
        zoom=args.zoom,
        lidar_options=lidar_options_from_args(args),
        resume=bool(args.resume),
        dry_run=bool(args.dry_run),
        force=bool(getattr(args, "force", False)),
    )
    if args.json:
        _print_json(result.to_dict())
        return EXIT_OK if result.ok else EXIT_ERROR
    print(f"dataset dir: {result.dataset_dir}")
    print(
        f"format: {settings.output_format} zoom: {result.plan.zoom} "
        f"expected tiles: {result.plan.tile_count}"
    )
    if result.dry_run:
        for message in result.messages:
            print(message)
        return EXIT_OK
    if result.tiling is not None:
        stats = result.tiling.stats
        print(
            f"tiles: written={stats.tiles_written} empty={stats.tiles_skipped_empty} "
            f"existing={stats.tiles_skipped_existing} failed={stats.tiles_failed}"
        )
    if result.bounds_file is not None:
        print(f"bounds: {result.bounds_file}")
    if result.verify is None and result.verify_mode == "skip":
        print("verify: skipped (verify_mode=skip; run the verify command later to check)")
    if result.verify is not None:
        report = result.verify
        mode_note = " [fast]" if result.verify_mode == "fast" else ""
        print(
            f"verify{mode_note}: {'OK' if report.ok else 'FAILED'} "
            f"tiles={report.actual_tiles}/{report.expected_tiles} "
            f"empty={report.skipped_empty} nodata={report.nodata_fraction * 100:.1f}%"
        )
        if report.qet1_max_error is not None:
            print(f"qet1 max error: {report.qet1_max_error:.6f} m")
    for message in result.messages:
        print(f"note: {message}")
    return EXIT_OK if result.ok else EXIT_ERROR


def cmd_verify(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.core.paths import bounds_path, zoom_dir
    from heightpipe.pipeline.bounds_out import parse_bounds_txt
    from heightpipe.pipeline.verify_stage import verify_dataset
    from heightpipe.tiling.plan import plan_tiles

    configure_logging(level=logging.WARNING, stream=False)
    dataset = Path(args.dataset)
    zoom = find_zoom(dataset, args.zoom)
    fmt_name = args.format
    if fmt_name is None:
        root = zoom_dir(dataset, zoom)
        has_qet1 = root.is_dir() and any(root.rglob("*.qet1"))
        fmt_name = "qet1" if has_qet1 else "png"
    settings = settings_for_args(args)
    settings = replace(
        settings,
        output_format=fmt_name,
        verify_detail=getattr(args, "detail", None) or settings.verify_detail,
    )
    settings.validate()
    bounds = parse_bounds_txt(bounds_path(dataset))
    plan = plan_tiles(bounds, zoom)
    report = verify_dataset(
        dataset,
        plan,
        fmt_name,
        settings,
        source_path=Path(args.source) if args.source else None,
        detail=settings.verify_detail,
    )
    if args.json:
        _print_json(report.to_dict())
    else:
        print(f"dataset: {dataset}")
        print(f"verify: {'OK' if report.ok else 'FAILED'} format={fmt_name} zoom={zoom}")
        print(
            f"tiles: {report.actual_tiles}/{report.expected_tiles} expected "
            f"(skipped empty={report.skipped_empty})"
        )
        print(
            f"missing={len(report.missing)} corrupt={len(report.corrupt)} "
            f"unexpected={len(report.unexpected)} bounds_ok={report.bounds_ok} "
            f"nodata={report.nodata_fraction * 100:.1f}%"
        )
        if report.qet1_max_error is not None:
            print(f"qet1 max error: {report.qet1_max_error:.6f} m")
        for issue in report.issues:
            print(f"issue: {issue}")
    return EXIT_OK if report.ok else EXIT_ERROR
