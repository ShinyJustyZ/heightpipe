# Packaging and distribution

HeightPipe is a pure-Python package (`src/heightpipe`) with one native
dependency (the GDAL Python bindings, `osgeo`) and optional extras. There is no
compiled code of our own.

## 1. Supported environments

| Piece | Requirement | Notes |
|-------|-------------|-------|
| Python | 3.11+ (3.12 recommended) | `pyproject.toml` requires `>=3.11` |
| Base deps | `numpy>=1.24`, `Pillow>=9.0` | pure wheels |
| `[qet1]` | `zstandard>=0.19` | QET1 encode/decode; PNG works without it |
| `[gui]` | `PySide6>=6.5`, `terrapyconvert>=1.0.1,<2` | QtNetwork for the optional basemap; terrapyconvert for BTE Minecraft map coordinates |
| `[lidar]` | `laspy>=2.4`, `lazrs>=0.6`, `requests>=2.28` | classified LAS/LAZ via laspy; `lazrs` enables `.laz` |
| `[dev]` | `pytest>=8.0`, `ruff>=0.5` | tests/lint |
| GDAL | `osgeo` Python bindings | **not** in `pyproject.toml`; install separately |

Optional external tools (only for *unclassified* LiDAR cloth filtering, never
required for classified clouds): CloudCompare (`HEIGHTPIPE_CLOUDCOMPARE` or
`PATH`) and PDAL (`HEIGHTPIPE_PDAL` or `PATH`). Missing binaries produce a
readable `ExternalToolError` with install hints.

## 2. Reproducible environments

### Standard Python venv + pip (works everywhere, no uv needed)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[qet1,gui,lidar,dev]" gdal
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
```

On Linux/macOS use `python3 -m venv .venv` and `.venv/bin/python` /
`.venv/bin/pip`.

### uv (optional, faster)

```powershell
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar,dev]" gdal
uv run pytest -q
uv run ruff check src tests
```

Windows note: `pip install gdal` / `uv pip install gdal` may try to build from
sdist and fail without MSVC or prebuilt wheels. `Setup Windows.bat`
(`scripts/setup_windows.ps1`) handles this automatically by downloading the
matching `cp3xx` wheel from
[cgohlke/geospatial-wheels](https://github.com/cgohlke/geospatial-wheels/releases)
when PyPI has no wheel. For manual setup, download the wheel and install it,
for example:

```powershell
uv pip install --python .venv\Scripts\python.exe gdal-<version>-cp312-cp312-win_amd64.whl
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
(`Path(__file__).resolve().parent / "assets"`), so wheels and sdists include
the six SVG files (`check.svg`, `radio_dot.svg`, `up_arrow.svg`,
`up_arrow_disabled.svg`, `down_arrow.svg`, `down_arrow_disabled.svg`). Verify a
built wheel contains `heightpipe/gui/assets/*.svg`; a missing asset shows up as
missing spin/checkbox/radio glyphs in the GUI.

## 3. Freezing with PyInstaller (Windows one-folder build)

A one-folder build is the simplest reliable layout because GDAL and PySide6
ship large shared libraries and data files. A build script is provided:

```powershell
# PyInstaller goes into the same .venv (pip or uv, whichever you used for setup):
.venv\Scripts\python.exe -m pip install pyinstaller
# or: uv pip install --python .venv\Scripts\python.exe pyinstaller

powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
# optional output directory:
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -DistDir dist
```

The script runs PyInstaller with `packaging/entry_gui.py` (which calls
`multiprocessing.freeze_support()` before starting the GUI), collects GDAL
data/submodules, the `heightpipe` package assets and the `terrapyconvert`
projection data (`conformal.txt`), and includes the optional runtime imports
(`PySide6.QtNetwork`, `laspy`, `lazrs`). The result is
`dist\HeightPipe\HeightPipe.exe`, and the script also creates
`dist\HeightPipe-windows-x64.zip` for distribution. `packaging/entry_cli.py` is
available if you also want a frozen headless CLI executable.

The script stages PyInstaller output in a clean directory, bundles the
`heightpipe` package metadata (`--copy-metadata`) so the About dialog and
basemap User-Agent report the installed version, and validates the resulting
ZIP with `scripts/check_release_artifact.py`. Validation rejects stray run
outputs/work directories, possible credentials, and a missing or mismatched
package version; local builds also reject the builder's username/profile paths
(hosted CI runners are ephemeral and third-party wheels can embed the runner
profile). Only after validation does the script copy `dist\HeightPipe\` and
write `dist\HeightPipe-windows-x64.zip` plus `dist\SHA256SUMS.txt`. The
similar-looking `packaging\entry_cli.py` is available if you also want a frozen
headless CLI executable.

The GitHub Actions workflow `.github/workflows/windows-release.yml` runs tests
and lint, then the same clean build and archive validation on a Windows runner.
A manual run uploads the ZIP and checksum as a build artifact. Pushing a `v*`
tag that matches the `pyproject.toml` version and the current `main` commit
builds the artifacts and creates a **draft** GitHub release with curated notes
from `.github/release-notes/v<version>.md`; a maintainer inspects and
smoke-tests the draft before publishing it manually.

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
- **terrapyconvert**: the right-click Minecraft coordinate copy needs the
  package's `conformal.txt` data file. The build script uses
  `--collect-all terrapyconvert` so the frozen app bundles it. Without the
  package the GUI still runs and only the Minecraft copy action is disabled.
- **CLI**: use a separate entry point for the headless CLI
  (`from heightpipe.cli import main; raise SystemExit(main())`), or invoke
  `python -m heightpipe.cli` on non-frozen installs.
- **Versioning**: the package version lives in `pyproject.toml`. The GUI About
  dialog and basemap User-Agent read installed package metadata; the frozen
  bundle includes it through `--copy-metadata heightpipe`.

## 4. Release checklist

1. `python -m pytest -q` — all green; `ruff check src tests` and
   `ruff format --check src tests` clean.
2. Run the CLI end to end on a real raster and classified LiDAR dataset in both
   output formats (separate `--name`s) and verify each output.
3. Confirm `git status` contains only source, tests, docs and assets — no
   outputs, rasters, point clouds, virtual environments or build artefacts.
4. Bump `version` in `pyproject.toml`, add `.github/release-notes/vX.Y.Z.md`,
   push `main`, and push the matching tag. Confirm the tag equals the current
   `main` commit.
5. Let the workflow run tests/lint, build, and validate the ZIP; it creates a
   **draft** release. Confirm the workflow's tests, archive validation, and
   SHA-256 check passed.
6. Download the draft's ZIP and `SHA256SUMS.txt`, verify the checksum, inspect
   the archive for stray files, and smoke-test the extracted package without
   the development virtual environment: the GUI opens and the source install
   handles `inspect`/`run`/`verify` in PNG and QET1 modes.
7. Review the curated draft notes and publish the draft manually. Never upload
   a ZIP from your local `dist/` folder.
8. After publishing, verify the release page and downloaded asset checksum.
