# PACKAGING — environments, distribution and release checklist

HeightPipe is a pure-Python package (`src/heightpipe`) with one native dependency
(the GDAL Python bindings, `osgeo`) and optional extras. There is no compiled
code of our own.

## 1. Supported environments

| Piece | Requirement | Notes |
|-------|-------------|-------|
| Python | 3.11+ (3.12 recommended) | `pyproject.toml` requires `>=3.11` |
| Base deps | `numpy>=1.24`, `Pillow>=9.0` | pure wheels |
| `[qet1]` | `zstandard>=0.19` | QET1 encode/decode; PNG works without it |
| `[gui]` | `PySide6>=6.5` | includes QtNetwork (used for the optional basemap) |
| `[lidar]` | `laspy>=2.4`, `lazrs>=0.6`, `requests>=2.28` | classified LAS/LAZ via laspy; `lazrs` enables `.laz` |
| `[dev]` | `pytest>=8.0`, `ruff>=0.5` | tests/lint |
| GDAL | `osgeo` Python bindings | **not** in `pyproject.toml`; install separately |

Optional external tools (only for *unclassified* LiDAR cloth filtering, never
required for classified clouds): CloudCompare (`HEIGHTPIPE_CLOUDCOMPARE` or
PATH) and PDAL (`HEIGHTPIPE_PDAL` or PATH). Missing binaries produce a readable
`ExternalToolError` with install hints.

## 2. Reproducible environments

### uv (recommended; used on the development machine)

```powershell
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar,dev]" gdal
uv run pytest -q
uv run ruff check src tests
```

Windows note: `uv pip install gdal` may try to build from sdist and fail without
MSVC / PyPI wheels. Download the matching `cp312` wheel from
`github.com/cgohlke/geospatial-wheels/releases` and install that file, e.g.:

```powershell
uv pip install --python .venv\Scripts\python.exe gdal-3.13.3-cp312-cp312-win_amd64.whl
```

Linux: `apt install gdal-bin libgdal-dev` or use conda-forge (below); the PyPI
`gdal` sdist needs `libgdal` headers and `numpy` at build time.

### conda / mamba (fallback or fully pinned environments)

`environment.yml` example:

```yaml
name: heightpipe
channels:
  - conda-forge
dependencies:
  - python=3.12
  - gdal>=3.9
  - numpy>=1.24
  - pillow>=9.0
  - zstandard>=0.19
  - pyside6>=6.5
  - laspy>=2.4
  - lazrs-python>=0.6
  - requests>=2.28
  - pytest>=8.0
  - ruff>=0.5
  - pip
  - pip:
      - -e .
```

```bash
conda env create -f environment.yml
conda activate heightpipe
python -m pytest -q
```

`osgeo` comes from the conda `gdal` package; do not `pip install gdal` inside a
conda env. QGIS is never needed.

### Editable install and package data

```bash
pip install -e ".[qet1,gui,lidar,dev]"
```

`pyproject.toml` ships the SVG glyphs used by the stylesheet via package data:

```toml
[tool.setuptools.package-data]
heightpipe = ["gui/assets/*.svg"]
```

`gui/theme.py` resolves the asset directory relative to `theme.py`
(`Path(__file__).resolve().parent / "assets"`), so wheels/sdists include the
six SVG files (`check.svg`, `radio_dot.svg`, `up_arrow.svg`, `up_arrow_disabled.svg`,
`down_arrow.svg`, `down_arrow_disabled.svg`). Verify a
built wheel contains `heightpipe/gui/assets/*.svg`; a missing asset shows up as
missing spin/checkbox/radio glyphs in the GUI.

## 3. Freezing with PyInstaller (notes, not yet exercised in CI)

A one-folder build is the simplest reliable layout because GDAL/PySide6 ship
large shared libraries and data files.

```bash
uv pip install pyinstaller
pyinstaller --noconfirm --windowed --name HeightPipe \
  --collect-data osgeo \
  --collect-submodules osgeo \
  --collect-data heightpipe \
  --hidden-import PySide6.QtNetwork \
  --paths src \
  packaging/entry_gui.py
```

where `packaging/entry_gui.py` is simply:

```python
from heightpipe.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
```

Checklist / gotchas for a frozen build:

- **GDAL data**: GDAL/PROJ need their `data` / `proj` directories at runtime
  (`GDAL_DATA`, `PROJ_LIB`/`PROJ_DATA`). `--collect-data osgeo` usually picks
  them up; if CRS transforms fail in the frozen app, set `GDAL_DATA` and
  `PROJ_DATA` to the collected `osgeo/data` and `osgeo/data/proj` folders in a
  runtime hook or before `osgeo` is imported.
- **Qt plugins**: PySide6 hooks collect `platforms/qwindows.dll` (or
  `libqxcb.so`), `styles` and `imageformats`. Keep the default `--windowed`
  (no console). QtNetwork must be present for the optional basemap; the app
  degrades to the plain-grid fallback if it is missing or offline.
- **Assets**: `--collect-data heightpipe` (or `--add-data
  "src/heightpipe/gui/assets;heightpipe/gui/assets"`) is required; the
  stylesheet uses absolute `file://`-style paths resolved at runtime.
- **Multiprocessing**: tiling uses `ProcessPoolExecutor` (spawn on Windows and
  macOS). Include `multiprocessing.freeze_support()` at the very top of the
  frozen entry point / `if __name__ == "__main__"` block so spawned workers do
  not re-launch the GUI. See PyInstaller's multiprocessing recipe.
- **laspy/lazrs** are imported lazily; add `--hidden-import laspy` and
  `--hidden-import lazrs` if LiDAR support is wanted in the frozen app.
  `zstandard` and `PySide6` are discovered through normal imports.
- **CLI**: build a second executable from a tiny `entry_cli.py`
  (`from heightpipe.cli import main; raise SystemExit(main())`) or use the
  console script installed by pip on non-frozen installs.
- **Versioning**: `heightpipe --version` is not wired to package metadata yet;
  show `pyproject.toml` version in the release notes and About dialog.

## 4. Release checklist

1. `python -m pytest -q` — all green; `ruff check src tests` and
   `ruff format --check src tests` clean.
2. Real-data smoke (see `AGENTS.md` → "Real-data smoke test") for **both**
   formats with separate `--name`s, plus independent `verify` for each; record
   tile accounting, bounds, sizes and QET1 max error in `docs/STATUS.md`.
3. Repeat verification from the Verify page and confirm the GUI stays
   responsive; run the offscreen GUI smoke/screenshot scripts if GUI files
   changed (`QT_QPA_PLATFORM=offscreen`, `QT_QPA_FONTDIR=C:\Windows\Fonts`).
4. Confirm `git status` has no outputs, rasters, screenshots, `.venv`, or real
   data; only source, tests, docs and assets are committed.
5. Update `docs/STATUS.md` (snapshot, next task, decisions, gotchas) and tick
   only user-verified items in `PLAN.md` / `docs/KNOWN-ISSUES.md`.
6. Bump `version` in `pyproject.toml` (and `About` text if shown), tag
   `vX.Y.Z`, build sdist/wheel (`python -m build`) or PyInstaller bundle, and
   check the wheel includes `gui/assets/*.svg` and `tools`/docs are intact.
7. Smoke-test the built artifact on a clean machine without `.venv`:
   `HeightPipe` GUI opens, `inspect`/`run`/`verify` on a small GeoTIFF work in
   PNG and QET1.
8. Write release notes from `docs/STATUS.md` and `docs/KNOWN-ISSUES.md`.
