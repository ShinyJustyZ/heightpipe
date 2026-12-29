# HeightPipe Quick Start

HeightPipe turns elevation rasters (GeoTIFF/IMG) or classified LiDAR (LAS/LAZ)
into terrain tiles and a `bounds.txt` file for Terra++ / TerraPlusMinus
custom terrain datasets.

> **Development preview:** HeightPipe is still under development. Some parts —
> especially real-world `.laz` LiDAR data — have not been fully tested, and the
> generated tiles have not been tested in-game with Terra++ / TerraPlusMinus.
> Test on copies/backups first.

## Option A — Packaged Windows app (no Python setup)

Download the latest **`HeightPipe-windows-x64.zip`** from the
[Releases page](https://github.com/ShinyJustyZ/heightpipe/releases/latest)
(or use a ZIP built locally — see below):

1. Download and extract the release ZIP.
2. Open the extracted `HeightPipe` folder.
3. Double-click **`HeightPipe.exe`**.

The first launch can take a few seconds. Windows SmartScreen may warn about an
unsigned app from an unknown publisher — choose **More info → Run anyway** if
you trust the download source.

To build this package yourself from a source checkout, see
[Building a standalone Windows app](#building-a-standalone-windows-app) below.

## Option B — Run from source on Windows

You need **Python 3.11 or newer** (3.12 recommended) installed from
[python.org](https://www.python.org/downloads/) — tick **Add python.exe to
PATH** during installation. [uv](https://docs.astral.sh/uv/getting-started/installation/)
is optional: the setup script uses it if you have it, otherwise it falls back
to standard Python's `venv` + `pip`. You also need an internet connection for
the first setup.

1. Double-click **`Setup Windows.bat`** in the repository folder.
   It creates `.venv` and installs HeightPipe with GUI, QET1 and LiDAR support.
2. When setup finishes, double-click **`Start HeightPipe.bat`**.

That is all you need for normal use. Setup only has to be run once. If PyPI
has no ready GDAL wheel for your machine, the setup script automatically
downloads a matching one from
[cgohlke/geospatial-wheels](https://github.com/cgohlke/geospatial-wheels/releases).

If automatic setup still reports that GDAL could not be installed (for example
with no internet access), download a matching wheel manually, install it, and
run the setup script again:

```powershell
# standard Python venv:
.venv\Scripts\python.exe -m pip install path\to\gdal-...-cp312-cp312-win_amd64.whl
# or, if you use uv:
uv pip install --python .venv\Scripts\python.exe path\to\gdal-...-cp312-cp312-win_amd64.whl
```

### Manual setup (any OS, no uv needed)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[qet1,gui,lidar]" gdal

# Desktop app
.venv\Scripts\python.exe -m heightpipe

# Command line
.venv\Scripts\python.exe -m heightpipe.cli --help
```

Or, if you have uv:

```powershell
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar]" gdal
.venv\Scripts\python.exe -m heightpipe
```

On Linux/macOS use `python3 -m venv .venv`, `.venv/bin/python` and `.venv/bin/pip`
instead. GDAL must come from a wheel or your system/conda packages; see
[`docs/PACKAGING.md`](docs/PACKAGING.md).

## Using the desktop app

The wizard moves through these steps:

1. **Source** — pick the folder containing your `.tif`/`.tiff`/`.img` rasters
   or `.las`/`.laz` files, a dataset name, and an output folder.
2. **Inspect & fixes** — check the detected CRS, resolution, NoData and source
   footprint. Apply optional fixes (assign EPSG, set NoData, fix vertical
   flip, convert feet to metres) if needed, then click **Prepare DEM**.
3. **LiDAR tuning** *(only for LiDAR inputs)* — choose the ground point
   classes (ASPRS ground is `2`) or an external cloth-filter engine, optionally
   test settings on a sample area, then continue.
4. **Zoom & format** — review the tile count and grid. The suggested zoom is
   usually fine. Keep **Terrarium PNG** for maximum compatibility, or enable
   QET1 in **Settings → Advanced formats** if your terrain client has a QET1
   loader. Click **Start run**.
5. **Run** — watch progress and choose post-run verification (**Full** is the
   default; **Fast** skips source sampling; **Skip** lets you verify later).
6. **Preview & map** — inspect tiles on the map, view elevation shading, and
   draw cross-section profiles. Right-click any map with content to copy
   Google Maps-style `lat, lon` coordinates or BTE Minecraft `x, z` coordinates
   (rounded to 2 decimals).
7. **Verify report** — confirm the output is OK and copy the `bounds.txt`
   values if your server setup asks for them.

### What you get

```
<output folder>/<DatasetName>/
  bounds.txt          # WGS84 minX, minZ, maxX, maxZ
  <zoom>/<x>/<y>.png  # Terrarium tiles (or .qet1 with QET1 output)
```

Place/register that dataset folder with your terrain setup. HeightPipe never
modifies your source files and never edits server/terrain config files.

### Tips

- **Empty tiles are normal.** Tiles that are entirely NoData (ocean, outside
  the data) are skipped automatically.
- **Output folder:** use an empty folder or a new dataset name for each run.
  Keep PNG and QET1 datasets under separate names.
- **Interrupted?** Reopen the app and use **Resume interrupted run** — valid
  tiles are kept and the rest are written.
- **No internet?** The map falls back to a plain grid; tiling and verification
  work fully offline. Set `HEIGHTPIPE_BASEMAP=off` to disable basemap fetching.

## Using the command line

```powershell
# Inspect a source folder
.venv\Scripts\python.exe -m heightpipe.cli inspect --source .\data\my_source

# Prepare + tile + bounds + verify in one run
.venv\Scripts\python.exe -m heightpipe.cli run --source .\data\my_source --out out --name MyDataset --format png --workers 8

# Verify an existing dataset later
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\MyDataset --format png
```

Use `--format qet1 --scale 4` and a different `--name` for QET1 output. Run
`python -m heightpipe.cli run --help` for all flags.

## Building a standalone Windows app

From a prepared development environment (see above, plus PyInstaller:
`.venv\Scripts\python.exe -m pip install pyinstaller` or
`uv pip install --python .venv\Scripts\python.exe pyinstaller`):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

The script produces `dist\HeightPipe\HeightPipe.exe` and also zips the folder
to `dist\HeightPipe-windows-x64.zip` for distribution. Users extract the ZIP
and double-click `HeightPipe.exe`. No Python, GDAL or PySide6 installation is
needed on their machine.

Publishing a release:

1. Set `version` in `pyproject.toml` and add curated notes at
   `.github/release-notes/v<version>.md`.
2. Push `main`, then push the matching tag (for example `v0.2.0`) pointing at
   the current `main` commit.
3. The GitHub Actions workflow `.github/workflows/windows-release.yml` checks
   that the tag matches the package version and `main`, runs tests/lint, builds
   and validates a fresh ZIP, and creates a **draft** GitHub release with the
   ZIP and `SHA256SUMS.txt`. It never publishes automatically.
4. Download the draft's ZIP, inspect and smoke-test it, then publish the draft
   manually. A manual workflow run (Actions → Build Windows app → Run workflow)
   on `main` builds and uploads the ZIP as a workflow artifact without creating
   a release.

Notes:

- The build is not code-signed, so Windows SmartScreen may show a warning on
  other machines.
- Rebuild the package after code changes. Build output in `dist/` is
  git-ignored and should not be committed or uploaded from your own machine;
  publish the CI-built artifact from the draft release.
- For packaging details and PyInstaller gotchas see
  [`docs/PACKAGING.md`](docs/PACKAGING.md).

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Start HeightPipe.bat` says the environment is not set up | Run `Setup Windows.bat` first. |
| Neither `uv` nor Python 3.11+ found during setup | Install Python 3.12 from <https://www.python.org/downloads/> (tick "Add python.exe to PATH") and reopen the setup script; uv is optional. |
| GDAL fails to install | Install a matching cgohlke wheel (Windows) or use conda-forge (`conda install -c conda-forge python=3.12 gdal`), then rerun setup. |
| GUI does not open | Run `.venv\Scripts\python.exe -m heightpipe` in a terminal to see the error message. |
| Basemap is blank | Check your internet connection; offline mode uses the plain grid automatically. |
| Tiles missing for water/edges | All-NoData tiles are skipped intentionally. |
| QET1 won't load in TerraPlusMinus | QET1 needs a custom loader build; use default Terrarium PNG for official builds. |
