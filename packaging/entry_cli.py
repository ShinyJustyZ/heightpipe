"""Frozen CLI entry point for PyInstaller builds."""

import multiprocessing
import sys

from heightpipe.cli import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
