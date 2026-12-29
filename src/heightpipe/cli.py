"""Headless command-line interface for HeightPipe (parser and entry point)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from heightpipe.cli_commands import (
    EXIT_ERROR,
    EXIT_OK,
    cmd_inspect,
    cmd_prepare,
    cmd_run,
    cmd_tile,
    cmd_verify,
)
from heightpipe.cli_support import add_lidar_arguments
from heightpipe.core.errors import HeightPipeError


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
    inspect_parser.set_defaults(func=cmd_inspect)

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
    add_lidar_arguments(prepare_parser)
    prepare_parser.add_argument("--json", action="store_true", help="print JSON output")
    prepare_parser.set_defaults(func=cmd_prepare)

    tile_parser = subparsers.add_parser("tile", help="tile a prepared DEM into tiles")
    tile_parser.add_argument("--work", required=True, help="prepared work dir (dataset.json)")
    tile_parser.add_argument("--out", required=True, help="output root directory")
    tile_parser.add_argument("--name", help="dataset folder name (default: prepared name)")
    tile_parser.add_argument("--format", choices=["png", "qet1"], default="png")
    tile_parser.add_argument("--scale", type=int, help="QET1 quantization scale (default 4)")
    tile_parser.add_argument(
        "--zstd-level",
        type=int,
        help="QET1 zstd compression level 1-22 (default 3). Higher = smaller files but slower; "
        "tile elevation precision is unaffected (1-5 fast, 3 balanced, 9-12 smaller, 13+ slow)",
    )
    tile_parser.add_argument("--resampling", help="resampling algorithm (default near)")
    tile_parser.add_argument("--zoom", type=int, help="zoom override (default: prepared zoom)")
    tile_parser.add_argument("--workers", type=int, help="worker process count")
    tile_parser.add_argument("--resume", action="store_true", help="skip valid existing tiles")
    tile_parser.add_argument(
        "--dry-run", action="store_true", help="print the tile-count/size/disk estimate only"
    )
    tile_parser.add_argument(
        "--force", action="store_true", help="continue past the preflight tile/disk guard"
    )
    tile_parser.add_argument("--json", action="store_true", help="print JSON output")
    tile_parser.set_defaults(func=cmd_tile)

    run_parser = subparsers.add_parser("run", help="prepare, tile, write bounds and verify")
    run_parser.add_argument("--source", required=True, help="source folder with rasters")
    run_parser.add_argument("--out", required=True, help="output root directory")
    run_parser.add_argument("--work", help="work directory (default <out>/.heightpipe/<name>)")
    run_parser.add_argument("--name", help="dataset name (default: source folder name)")
    run_parser.add_argument("--epsg", type=int, help="assign this EPSG where CRS is missing")
    run_parser.add_argument("--nodata", type=float, help="manual NoData value override")
    run_parser.add_argument("--feet", action="store_true", help="convert heights feet -> metres")
    run_parser.add_argument("--format", choices=["png", "qet1"], default="png")
    run_parser.add_argument("--zoom", type=int, help="target zoom (default: suggested)")
    run_parser.add_argument("--scale", type=int, help="QET1 quantization scale (default 4)")
    run_parser.add_argument(
        "--zstd-level",
        type=int,
        help="QET1 zstd compression level 1-22 (default 3). Higher = smaller files but slower; "
        "tile elevation precision is unaffected (1-5 fast, 3 balanced, 9-12 smaller, 13+ slow)",
    )
    run_parser.add_argument("--resampling", help="resampling algorithm (default near)")
    run_parser.add_argument("--workers", type=int, help="worker process count")
    run_parser.add_argument("--resume", action="store_true", help="skip valid existing tiles")
    run_parser.add_argument(
        "--verify-mode",
        choices=["full", "fast", "skip"],
        help="post-run verification: full (default; bounds/layout/decode + source error "
        "sampling), fast (bounds/layout/decode/NoData only, no source sampling) or skip "
        "(no automatic verification; verify later with the verify command)",
    )
    run_parser.add_argument("--no-verify", action="store_true", help="alias for --verify-mode skip")
    run_parser.add_argument(
        "--verify-detail",
        choices=["issues", "sample", "full"],
        help="verify report detail: issues (default aggregates + issues only), sample "
        "(issues + a capped sample of OK tiles) or full (all per-tile records)",
    )
    add_lidar_arguments(run_parser)
    run_parser.add_argument("--dry-run", action="store_true", help="plan only; write no tiles")
    run_parser.add_argument(
        "--force", action="store_true", help="continue past the preflight tile/disk guard"
    )
    run_parser.add_argument("--json", action="store_true", help="print JSON output")
    run_parser.set_defaults(func=cmd_run)

    verify_parser = subparsers.add_parser("verify", help="verify a tiled dataset folder")
    verify_parser.add_argument("--dataset", required=True, help="dataset folder to verify")
    verify_parser.add_argument("--format", choices=["png", "qet1"], help="tile format to verify")
    verify_parser.add_argument("--zoom", type=int, help="zoom folder (default: auto-detect)")
    verify_parser.add_argument("--scale", type=int, help="QET1 quantization scale (default 4)")
    verify_parser.add_argument("--source", help="warped source VRT for round-trip error check")
    verify_parser.add_argument(
        "--detail",
        choices=["issues", "sample", "full"],
        help="report detail: issues (default: aggregates + issue records only), sample "
        "(issues + a capped sample of OK tiles) or full (every per-tile record)",
    )
    verify_parser.add_argument("--json", action="store_true", help="print JSON output")
    verify_parser.set_defaults(func=cmd_verify)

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
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
