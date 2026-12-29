"""Shared CLI argument/option helpers (LiDAR flags, settings merge, bounds, zoom lookup)."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from heightpipe.core.models import Bounds


def add_lidar_arguments(parser: argparse.ArgumentParser) -> None:
    """Register LiDAR preparation flags on a prepare/run subcommand parser."""
    from heightpipe.config import defaults
    from heightpipe.lidar.options import CELL_STATS, EMPTY_FILL_MODES, LIDAR_ENGINES, LIDAR_SCENES

    group = parser.add_argument_group("LiDAR options (.las/.laz inputs)")
    group.add_argument(
        "--lidar-engine",
        choices=list(LIDAR_ENGINES),
        default=defaults.DEFAULT_LIDAR_ENGINE,
        help="DEM engine: laspy classification (default), CloudCompare or PDAL CSF",
    )
    group.add_argument(
        "--lidar-codes",
        help="classification codes to keep, e.g. '2' or '2,3' (default: 2 = ASPRS ground)",
    )
    group.add_argument("--lidar-range", help="inclusive classification range MIN-MAX, e.g. '1-2'")
    group.add_argument(
        "--lidar-grid-step",
        type=float,
        default=defaults.DEFAULT_LIDAR_GRID_STEP,
        help="output DEM cell size in CRS units (default 1.0)",
    )
    group.add_argument(
        "--lidar-stat",
        choices=list(CELL_STATS),
        default=defaults.DEFAULT_LIDAR_CELL_STAT,
        help="per-cell elevation statistic (default min)",
    )
    group.add_argument(
        "--lidar-fill",
        choices=list(EMPTY_FILL_MODES),
        default=defaults.DEFAULT_LIDAR_EMPTY_FILL,
        help="empty-cell fill: nodata (default) or nearest",
    )
    group.add_argument(
        "--lidar-fill-iterations",
        type=int,
        default=defaults.DEFAULT_LIDAR_FILL_ITERATIONS,
        help="nearest-neighbour fill iterations (default 2)",
    )
    group.add_argument(
        "--lidar-scene",
        choices=list(LIDAR_SCENES),
        default=defaults.DEFAULT_CSF_SCENE,
        help="CSF scene for CloudCompare QCSF (default SLOPE)",
    )
    group.add_argument(
        "--lidar-cloth-resolution",
        type=float,
        default=defaults.DEFAULT_CSF_CLOTH_RESOLUTION,
        help="CSF cloth resolution in CRS units (default 0.5)",
    )
    group.add_argument(
        "--lidar-class-threshold",
        type=float,
        default=defaults.DEFAULT_CSF_CLASS_THRESHOLD,
        help="CSF classification threshold in CRS units (default 0.5)",
    )
    group.add_argument(
        "--cloudcompare",
        help="CloudCompare executable path (default: HEIGHTPIPE_CLOUDCOMPARE or PATH)",
    )
    group.add_argument(
        "--cloudcompare-sf-index",
        type=int,
        default=5,
        help="CloudCompare scalar-field index of Classification (default 5)",
    )
    group.add_argument(
        "--cloudcompare-filter-min",
        type=float,
        help="CloudCompare classification scalar range minimum",
    )
    group.add_argument(
        "--cloudcompare-filter-max",
        type=float,
        help="CloudCompare classification scalar range maximum",
    )


def lidar_options_from_args(args: argparse.Namespace):
    from heightpipe.core.errors import LidarError
    from heightpipe.lidar.classification import ClassSelection, parse_class_selection
    from heightpipe.lidar.options import CsfParams, LidarOptions, RasterizeParams

    codes_text = getattr(args, "lidar_codes", None)
    range_text = getattr(args, "lidar_range", None)
    if codes_text and range_text:
        raise LidarError("use either --lidar-codes or --lidar-range, not both")
    if codes_text:
        selection = parse_class_selection(codes_text)
    elif range_text:
        selection = parse_class_selection(range_text)
    else:
        selection = ClassSelection.ground()
    raster = RasterizeParams(
        grid_step=args.lidar_grid_step,
        cell_stat=args.lidar_stat,
        empty_fill=args.lidar_fill,
        max_fill_iterations=args.lidar_fill_iterations,
    )
    csf = CsfParams(
        scene=args.lidar_scene,
        cloth_resolution=args.lidar_cloth_resolution,
        class_threshold=args.lidar_class_threshold,
    )
    return LidarOptions(
        selection=selection,
        raster=raster,
        engine=args.lidar_engine,
        csf=csf,
        cloudcompare_path=args.cloudcompare,
        cloudcompare_scalar_index=args.cloudcompare_sf_index,
        cloudcompare_filter_min=args.cloudcompare_filter_min,
        cloudcompare_filter_max=args.cloudcompare_filter_max,
    )


def bounds_from_dataset(data: dict) -> Bounds:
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


def settings_for_args(args: argparse.Namespace):
    from heightpipe.config.settings import load as load_settings

    base = load_settings()
    verify_mode = getattr(args, "verify_mode", None)
    if getattr(args, "no_verify", False):
        verify_mode = "skip"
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
        verify_mode=verify_mode or base.verify_mode,
        verify_detail=getattr(args, "verify_detail", None) or base.verify_detail,
    )


def find_zoom(dataset: Path, requested: int | None) -> int:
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


__all__ = [
    "add_lidar_arguments",
    "bounds_from_dataset",
    "find_zoom",
    "lidar_options_from_args",
    "settings_for_args",
]
