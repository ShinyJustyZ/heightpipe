"""Headless command-line interface for HeightPipe."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from heightpipe.core.errors import HeightPipeError
from heightpipe.core.models import Bounds

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NOT_IMPLEMENTED = 2

STUB_COMMANDS = ("run", "verify")


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _cmd_inspect(args: argparse.Namespace) -> int:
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


def _cmd_prepare(args: argparse.Namespace) -> int:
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


def _cmd_tile(args: argparse.Namespace) -> int:
    from heightpipe.config.settings import load as load_settings
    from heightpipe.core.logging_setup import configure_logging
    from heightpipe.core.paths import dataset_dir, dataset_json_path, validate_dataset_name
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
    base = load_settings()
    scale = int(args.scale) if args.scale is not None else base.qet1_scale
    settings = replace(
        base,
        output_format=args.format,
        qet1_scale=scale,
        zstd_level=int(args.zstd_level) if args.zstd_level is not None else base.zstd_level,
        resampling=args.resampling or base.resampling,
        workers=args.workers if args.workers is not None else base.workers,
    )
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
    if args.json:
        _print_json(result.to_dict())
    else:
        stats = result.stats
        print(f"dataset: {out_dataset}")
        print(f"format: {result.format_name} (scale={settings.qet1_scale}) zoom={zoom}")
        print(
            f"tiles: total={stats.tiles_total} written={stats.tiles_written} "
            f"empty={stats.tiles_skipped_empty} existing={stats.tiles_skipped_existing} "
            f"failed={stats.tiles_failed} bytes={stats.bytes_written}"
        )
        for failure in result.failures[:20]:
            print(f"failed {failure.x}/{failure.y}: {failure.reason}")
    return EXIT_OK if result.ok else EXIT_ERROR


def _not_implemented(name: str):
    """Return a handler that reports a subcommand as not implemented yet."""

    def handler(_args: argparse.Namespace) -> int:
        print(f"{name}: not implemented yet", file=sys.stderr)
        return EXIT_NOT_IMPLEMENTED

    return handler


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="heightpipe",
        description="Turn raw height data into web-mercator elevation tiles + bounds.txt.",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    inspect_parser = subparsers.add_parser("inspect", help="inspect raster sources")
    inspect_parser.add_argument("--source", required=True, help="source folder with rasters")
    inspect_parser.add_argument("--json", action="store_true", help="print JSON output")
    inspect_parser.set_defaults(func=_cmd_inspect)

    prepare_parser = subparsers.add_parser("prepare", help="prepare a working DEM set")
    prepare_parser.add_argument("--source", required=True, help="source folder with rasters")
    prepare_parser.add_argument("--work", required=True, help="work directory for dem/ output")
    prepare_parser.add_argument("--name", help="dataset name (default: source folder name)")
    prepare_parser.add_argument("--epsg", type=int, help="assign this EPSG where CRS is missing")
    prepare_parser.add_argument("--nodata", type=float, help="manual NoData value override")
    prepare_parser.add_argument(
        "--feet", action="store_true", help="convert heights feet -> metres"
    )
    prepare_parser.add_argument("--zoom", type=int, help="target zoom (default: suggested)")
    prepare_parser.add_argument("--json", action="store_true", help="print JSON output")
    prepare_parser.set_defaults(func=_cmd_prepare)

    tile_parser = subparsers.add_parser("tile", help="tile a prepared DEM into tiles")
    tile_parser.add_argument("--work", required=True, help="prepared work dir (dataset.json)")
    tile_parser.add_argument("--out", required=True, help="output root directory")
    tile_parser.add_argument("--name", help="dataset folder name (default: prepared name)")
    tile_parser.add_argument("--format", choices=["png", "qet1"], default="png")
    tile_parser.add_argument("--scale", type=int, help="QET1 quantization scale (default 4)")
    tile_parser.add_argument("--zstd-level", type=int, help="QET1 zstd compression level")
    tile_parser.add_argument("--resampling", help="resampling algorithm (default near)")
    tile_parser.add_argument("--zoom", type=int, help="zoom override (default: prepared zoom)")
    tile_parser.add_argument("--workers", type=int, help="worker process count")
    tile_parser.add_argument("--resume", action="store_true", help="skip valid existing tiles")
    tile_parser.add_argument("--json", action="store_true", help="print JSON output")
    tile_parser.set_defaults(func=_cmd_tile)

    for name in STUB_COMMANDS:
        stub = subparsers.add_parser(name, help=f"{name} (not implemented yet)")
        stub.add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
        stub.set_defaults(func=_not_implemented(name))

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    try:
        return int(args.func(args))
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except HeightPipeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
