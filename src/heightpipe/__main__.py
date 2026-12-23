"""Entry point for `python -m heightpipe`: launches the PySide6 GUI (CLI: heightpipe.cli)."""

from __future__ import annotations

from heightpipe.gui.app import main

if __name__ == "__main__":
    raise SystemExit(main())
