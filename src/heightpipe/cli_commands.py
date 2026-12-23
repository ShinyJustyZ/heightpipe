"""Command handlers and human/JSON output for the headless HeightPipe CLI."""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from pathlib import Path

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.models import Bounds

EXIT_OK = 0
EXIT_ERROR = 1


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_inspect(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.geo.inspect import inspect_source

    configure_logging(level=logging.WARNING, stream=False)
    result = inspect_source(args.source)
    if args.json:
        _print_json(result.to_dict())
        return EXIT_OK
    crs_text = f"EPSG:{result.common_epsg}" if result.common_epsg else "missing/inconsistent"
    print(f"source: {result.source_dir}")
    print(f"files: {len(result.files)}")
    print(f"crs: {crs_text} (consistent={result.crs_consistent}, missing={result.has_missing_crs})")
    print(f"resolution: {result.resolution:g} (source CRS units)")
    print(f"extent: {', '.join(f'{v:g}' for v in result.extent)}")
    if result.min_value is not None and result.max_value is not None:
        print(f"elevation: {result.min_value:g} .. {result.max_value:g}")
    for info in result.files:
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
    print(f"fixes: {result.fixes}")
    for warning in result.warnings:
        print(f"warning: {warning}")
    return EXIT_OK


def _bounds_from_dataset(data: dict) -> Bounds:
    from heightpipe.core.errors import TilingError

    raw = data.get("bounds")
    if not isinstance(raw, dict):
        raise TilingError("dataset.json has no bounds object; rerun prepare")
    try:
        return Bounds(
            float(raw["min_x"]), float(raw["min_z"]), float(raw["max_x"]), float(raw["max_z"])
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise TilingError(f"dataset.json has invalid bounds: {exc}") from exc


def _settings_for(args: argparse.Namespace):
    from heightpipe.config.settings import load as load_settings

    base = load_settings()
    return replace(
        base,
        output_format=getattr(args, "format", None) or base.output_format,
        qet1_scale=int(args.scale) if getattr(args, "scale", None) is not None else base.qet1_scale,
        zstd_level=(
            int(args.zstd_level)
            if getattr(args, "zstd_level", None) is not None
            else base.zstd_level
        ),
        resampling=getattr(args, "resampling", None) or base.resampling,
        workers=int(args.workers) if getattr(args, "workers", None) is not None else base.workers,
    )


def cmd_tile(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.core.paths import dataset_dir, dataset_json_path, validate_dataset_name
    from heightpipe.pipeline.bounds_out import write_bounds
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
    settings = _settings_for(args)
    settings = replace(settings, output_format=args.format)
    settings.validate()
    zoom = int(args.zoom) if args.zoom is not None else int(data.get("zoom", 0))
    bounds = _bounds_from_dataset(data)
    plan = plan_tiles(bounds, zoom)
    out_dataset = dataset_dir(args.out, name)
    job = TileJob(
        dataset_dir=out_dataset,
        source_path=Path(source),
        plan=plan,
        format_name=settings.output_format,
        settings=settings,
        resume=bool(args.resume),
        workers=settings.workers,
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
    settings = _settings_for(args)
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
        resume=bool(args.resume),
        dry_run=bool(args.dry_run),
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
    if result.verify is not None:
        report = result.verify
        print(
            f"verify: {'OK' if report.ok else 'FAILED'} "
            f"tiles={report.actual_tiles}/{report.expected_tiles} "
            f"empty={report.skipped_empty} nodata={report.nodata_fraction * 100:.1f}%"
        )
        if report.qet1_max_error is not None:
            print(f"qet1 max error: {report.qet1_max_error:.6f} m")
    for message in result.messages:
        print(f"note: {message}")
    return EXIT_OK if result.ok else EXIT_ERROR


def _find_zoom(dataset: Path, requested: int | None) -> int:
    from heightpipe.core.errors import VerificationError

    if requested is not None:
        return int(requested)
    zooms = (
        sorted(
            int(p.name)
            for p in dataset.iterdir()
            if p.is_dir() and p.name.isdigit() and not p.name.startswith(".")
        )
        if dataset.is_dir()
        else []
    )
    if not zooms:
        raise VerificationError(f"no numeric zoom folder found in {dataset}")
    if len(zooms) > 1:
        raise VerificationError(
            f"multiple zoom folders {zooms} in {dataset}; pass --zoom to choose one"
        )
    return zooms[0]


def cmd_verify(args: argparse.Namespace) -> int:
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.core.paths import bounds_path, zoom_dir
    from heightpipe.pipeline.bounds_out import parse_bounds_txt
    from heightpipe.pipeline.verify_stage import verify_dataset
    from heightpipe.tiling.plan import plan_tiles

    configure_logging(level=logging.WARNING, stream=False)
    dataset = Path(args.dataset)
    zoom = _find_zoom(dataset, args.zoom)
    fmt_name = args.format
    if fmt_name is None:
        root = zoom_dir(dataset, zoom)
        has_qet1 = root.is_dir() and any(root.rglob("*.qet1"))
        fmt_name = "qet1" if has_qet1 else "png"
    settings = _settings_for(args)
    settings = replace(settings, output_format=fmt_name)
    settings.validate()
    bounds = parse_bounds_txt(bounds_path(dataset))
    plan = plan_tiles(bounds, zoom)
    report = verify_dataset(
        dataset,
        plan,
        fmt_name,
        settings,
        source_path=Path(args.source) if args.source else None,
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
