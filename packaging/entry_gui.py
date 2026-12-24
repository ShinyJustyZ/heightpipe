"""Frozen GUI entry point for PyInstaller builds."""

import multiprocessing
import sys

from heightpipe.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
