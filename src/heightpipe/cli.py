"""Headless command-line interface for HeightPipe."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_NOT_IMPLEMENTED = 2

STUB_COMMANDS = ("tile", "run", "verify")


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser with all subcommands."""
    parser = argparse.ArgumentParser(
        prog="heightpipe",
        description="Turn raw height data into web-mercator elevation tiles + bounds.txt.",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")

    inspect_parser = subparsers.add_parser("inspect", help="inspect raster sources")
    inspect_parser.add_argument("--source", required=True, help="source folder with rasters")
    inspect_parser.set_defaults(func=_not_implemented("inspect"))

    prepare_parser = subparsers.add_parser("prepare", help="prepare a working DEM set")
    prepare_parser.add_argument("--source", required=True, help="source folder with rasters")
    prepare_parser.add_argument("--work", required=True, help="work directory for dem/ output")
    prepare_parser.set_defaults(func=_not_implemented("prepare"))

    for name in STUB_COMMANDS:
        stub = subparsers.add_parser(name, help=f"{name} (not implemented yet)")
        stub.add_argument("rest", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
        stub.set_defaults(func=_not_implemented(name))

    return parser


def _not_implemented(name: str):
    """Return a handler that reports a subcommand as not implemented yet."""

    def handler(_args: argparse.Namespace) -> int:
        print(f"{name}: not implemented yet", file=sys.stderr)
        return EXIT_NOT_IMPLEMENTED

    return handler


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


if __name__ == "__main__":
    raise SystemExit(main())
