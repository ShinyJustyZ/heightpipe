# HeightPipe

HeightPipe turns raw elevation data into web-mercator terrain tiles and a
`bounds.txt` file for **Terra++ / TerraPlusMinus** custom terrain datasets. It
comes with a desktop wizard (PySide6) and a headless command-line interface
built on the same Python core.

- **Inputs:** GeoTIFF / IMG elevation rasters and classified LiDAR LAS/LAZ.
- **Default output:** 256×256 XYZ **Terrarium PNG** tiles, understood by
  TerraPlusMinus, TerraPlusPlus and other standard terrain tools.
- **Optional output:** compact **QET1** binary tiles (advanced, opt-in; needs
  `zstandard` and a matching loader in the terrain client).
- **Safe by design:** source files are never modified, and only tiles and
  `bounds.txt` are written — no server or terrain config files are touched.

## Project status — under development

> **HeightPipe is still under active development.** Features, CLI flags,
> settings and output details may change between releases, and some parts have
> not been fully tested yet. In particular:
>
> - **Real-world `.laz` / `.las` LiDAR data has not been fully tested.** The
>   LiDAR path is covered mainly by synthetic classified LAS/LAZ tests; optional
>   external cloth-filter engines (CloudCompare / PDAL) and real-world LAZ
>   datasets still need more validation.
> - **Generated tiles have not been tested in-game** with Terra++ /
>   TerraPlusMinus / TerraPlusPlus. Please verify the output in your terrain
>   client before relying on it on a live server.
> - XYZ/ASC/TIN inputs, large-production workflows and some edge cases remain
>   untested or unimplemented.
>
> Test on copies/backups first, and please report bugs or unexpected results.

**New here?** Follow the step-by-step [Quick Start guide](QUICKSTART.md) —
including double-click launchers for Windows and how to build a standalone
`HeightPipe.exe`. Prebuilt Windows packages are published on the
[Releases page](https://github.com/ShinyJustyZ/heightpipe/releases/latest).

## AI-assisted development

HeightPipe was built with heavy use of agentic AI coding assistants for
implementation, tests and documentation. All AI-assisted work was directed,
reviewed, supervised and tested by the developer (Shiny), who is the maintainer
responsible for the project and its releases. AI assistance does not change how
contributions and bug reports are handled — please review code and test changes
as usual.

## Features

- **Raster inspection and fixes** on working copies: detect missing CRS,
  set/override NoData, repair vertically flipped rasters, convert feet to
  metres.
- **LiDAR support:** read classified LAS/LAZ with `laspy`, pick ground
  classification codes, rasterise ground points into a DEM, and compare ground
  filter settings on a sample area. Optional CloudCompare / PDAL cloth-filter
  backends are supported for unclassified clouds.
- **Parallel, resumable tiling:** write tiles atomically, skip empty
  (all-NoData) tiles, and resume interrupted runs by validating existing tiles
  rather than trusting file existence.
- **Built-in validation and verification:** check bounds, folder layout,
  missing/corrupt tiles and tile decodes, and optionally sample the source DEM
  to report elevation round-trip error.
- **Desktop wizard:** guided Source → Inspect & fixes → optional LiDAR tuning
  → Zoom & format → Run → Preview & map → Verify report flow, with a pan/zoom
  footprint and tile map, tile preview, hillshade elevation legend,
  cross-section profile chart, sortable per-tile verification table and an
  optional OpenStreetMap basemap (cached locally, plain-grid fallback offline).
  Right-click any map with content to copy Google Maps-style geographic
  coordinates (`lat, lon`) or BTE Minecraft coordinates (`x, z`, rounded to
  2 decimal places).

## Requirements

| Piece | Requirement |
|-------|-------------|
| Python | 3.11 or newer (3.12 recommended) |
| Base packages | `numpy`, `Pillow` |
| GDAL | Python bindings (`osgeo`), installed separately (see below) |
| Optional: GUI | `PySide6`, `terrapyconvert` (extra `gui`) |
| Optional: QET1 | `zstandard` (extra `qet1`) |
| Optional: LiDAR | `laspy`, `lazrs`, `requests` (extra `lidar`) |
| Optional: development | `pytest`, `ruff` (extra `dev`) |

GDAL is not listed in `pyproject.toml` because it needs matching system
libraries. On Windows, install a matching wheel from
[cgohlke/geospatial-wheels](https://github.com/cgohlke/geospatial-wheels/releases)
or use conda-forge; on Linux, use your distribution's `gdal` / `libgdal-dev`
packages or conda-forge. See [`docs/PACKAGING.md`](docs/PACKAGING.md) for
details.

## Installation

Clone the repository and install it into a virtual environment. Python 3.11+
and pip are all you need — [uv](https://docs.astral.sh/uv/) is optional and
only a faster alternative.

With standard Python (works everywhere):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[qet1,gui,lidar,dev]" gdal
```

Or with uv:

```powershell
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar,dev]" gdal
```

Without the optional pieces, install just the extras you need, for example a
headless LiDAR + QET1 setup:

```powershell
.venv\Scripts\python.exe -m pip install -e ".[qet1,lidar]" gdal
```

On Windows, `Setup Windows.bat` does exactly this automatically: it uses `uv`
when available and otherwise falls back to your installed Python 3.11+ (`py`
or `python`). If PyPI has no GDAL wheel for the machine, the setup script
automatically downloads a matching wheel from
[cgohlke/geospatial-wheels](https://github.com/cgohlke/geospatial-wheels/releases).

If pip/uv cannot find a GDAL wheel for your platform, install GDAL from
conda-forge (`conda install -c conda-forge python=3.12 gdal`) or install a
matching prebuilt wheel before the line above.

## Desktop app

On Windows, after the one-time setup you can simply double-click
**`Start HeightPipe.bat`** in the repository folder (run `Setup Windows.bat`
first if you have not set up the environment yet). From a terminal:

```powershell
.venv\Scripts\python.exe -m heightpipe
```

After a normal install, the `heightpipe` command starts the GUI as well. The
wizard walks through:

1. **Source** — choose a source folder, dataset name and output folder.
2. **Inspect & fixes** — review the detected CRS, pixel size, NoData and source
   footprint; apply optional fixes to working copies, then **Prepare DEM**.
3. **LiDAR tuning** *(only for LAS/LAZ inputs)* — pick ground classes or an
   external cloth filter, compare settings on a sample area and use the result
   for the preparation.
4. **Zoom & format** — review the planned tile grid and bounds, choose the zoom
   level and output format (Terrarium PNG by default), then **Start run** or
   **Resume interrupted run**.
5. **Run** — run tiling with progress, ETA and log output. Choose how much
   post-run verification to run: **Full**, **Fast** or **Skip**.
6. **Preview & map** — browse tiles on the map, inspect a tile with its
   elevation legend, and draw cross-section profiles whose hover readout is
   synchronised with the tile view.
7. **Verify report** — read the verification summary, copy `bounds.txt`, and
   browse/sort per-tile results. Verification can be run again at any time.

Settings (output format, workers, verification mode, basemap provider and
opacity, etc.) are stored in a per-user config folder and can be changed from
**Settings**. Map views use OpenStreetMap raster tiles when online and fall
back to a plain grid offline; cached tiles are revalidated using the server's
cache headers. Set `HEIGHTPIPE_BASEMAP=off` to disable basemap fetching.

### Copy map coordinates

Right-click a map point (without dragging) on any wizard map that has content:

- **Copy geographic coordinates** copies decimal latitude and longitude in the
  same `lat, lon` format Google Maps copies (for example
  `54.930432718281715, 23.98875819654678`), ready to paste into a server's
  `/tpll` command.
- **Copy Minecraft coordinates** copies BuildTheEarth (BTE) X and Z block
  coordinates rounded to 2 decimal places (for example
  `4609950.67, -5361554.18`). The Y coordinate is not included. BTE is the
  only Minecraft projection used by HeightPipe.

The status bar confirms each copy. Geographic copying still works if
`terrapyconvert` (the MIT-licensed BTE converter used for the Minecraft
coordinates) is unavailable; only the Minecraft action is disabled.

### Advanced QET1 format

QET1 is a compact binary tile format. It is **not** readable by official
TerraPlusMinus builds: it needs a custom loader in the terrain client (for
example custom TerraPlusMinus builds that bundle the QET1 loader). For maximum
compatibility, use the default Terrarium PNG format.

To enable QET1 in the GUI, turn on **Settings → Advanced formats → Show advanced
QET1 format**. Preview, resume, validation and verification work for both
formats, and the CLI always accepts `--format qet1` directly. Use a separate
dataset name for each format — tiles in one dataset folder must all be `.png`
or all `.qet1`.

## Command line

The headless CLI lives in `heightpipe.cli`:

```powershell
# Show all commands and flags
.venv\Scripts\python.exe -m heightpipe.cli --help

# Inspect a source folder (rasters and/or LiDAR)
.venv\Scripts\python.exe -m heightpipe.cli inspect --source .\data\my_source

# One-shot run: prepare -> tile -> bounds.txt -> verify
.venv\Scripts\python.exe -m heightpipe.cli run --source .\data\my_source --out out --name MyDataset --format png --workers 8

# Verify an existing dataset without source sampling
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\MyDataset --format png --zoom 16

# QET1 output (separate dataset name)
.venv\Scripts\python.exe -m heightpipe.cli run --source .\data\my_source --out out --name MyDatasetQ --format qet1 --scale 4 --workers 8
```

The `run` command accepts, among others:

- `--zoom` (default: suggested from the source resolution)
- `--format png|qet1`, `--scale` (QET1 precision, default 4), `--zstd-level`
  (1–22, default 3)
- `--resampling` (`near` default, `bilinear`, `cubic`, `lanczos`, `average`)
- `--resume`, `--workers`, `--dry-run`, `--json`
- `--epsg`, `--nodata`, `--feet`
- `--verify-mode full|fast|skip` (or `--no-verify`)
- LiDAR options such as `--lidar-codes 2` and
  `--lidar-engine laspy|cloudcompare-csf|pdal-csf`

`prepare` and `tile` are also available as separate steps if you want to
inspect or reuse the intermediate working DEM.

## Output layout

```
<out>/<DatasetName>/
  bounds.txt          # minX: ..., minZ: ..., maxX: ..., maxZ: ...  (WGS84 / EPSG:4326)
  <zoom>/<x>/<y>.png  # default Terrarium PNG tiles
  <zoom>/<x>/<y>.qet1 # only with advanced QET1 output
```

- `bounds.txt` is a single line of comma-separated `key: value` pairs in
  WGS84. It is written only after tiling succeeds.
- Empty (all-NoData) tiles are skipped.
- Intermediate work files live in `<out>/.heightpipe/<name>/` and are not part
  of the dataset output.
- Terra++ / TerraPlusMinus reads a dataset from a folder containing one bounds
  `.txt` file, a numeric zoom folder and `<x>/<y>.<ext>` tiles.

## PNG vs QET1

| | Terrarium PNG (default) | QET1 (advanced, opt-in) |
|---|---|---|
| Compatibility | Standard terrain tools (TerraPlusMinus, TerraPlusPlus, …) | Needs a custom loader in the terrain client; not official TerraPlusMinus builds |
| Availability | Always (Pillow) | Enable advanced QET1 in Settings or pass `--format qet1`; needs `zstandard` |
| Tile format | 256×256 RGBA PNG, alpha 0 = NoData | 256×256 int16 deltas + NoData bitmask, zstd-compressed |
| Precision | 1/256 m ≈ 0.0039 m | `1/scale` m (scale 4 = 0.25 m) |
| Elevation range | −32768 … 32767.996 m | ±32767/scale m (scale 4: ±8191.75 m) |
| Typical tile size | ~27 KB | ~8 KB at scale 4 |
| Best for | Maximum compatibility | Smaller packs for clients with a QET1 loader |

Both formats support preview, resume, validation and verification. Tiles
outside the format's representable elevation range are rejected and reported
rather than silently corrupted; for QET1 with large elevations, use a lower
`--scale`.

## Verification modes

`run` verifies its output automatically:

- **full** (default): checks `bounds.txt`, layout, expected/missing/corrupt
  tiles, decodes every tile, and samples the source DEM to report elevation
  round-trip error.
- **fast**: bounds/layout/decode/NoData checks plus QET1 precision checks;
  skips source DEM sampling.
- **skip**: no automatic verification. You can verify later from the Verify
  report page or with the `verify` command.

The detailed binary layouts, tile maths and format formulas are documented in
[`docs/REFERENCE.md`](docs/REFERENCE.md).

## Large datasets

HeightPipe is tuned for production sources with thousands of files and
hundreds of thousands of tiles, keeping memory and state bounded:

- **Bounded work:** 3,200-file sources are inspected/prepared with per-file
  progress and Cancel; the Files table shows the first 200 rows plus a summary
  row. Tiling, verification and preview work lazily from tile arithmetic and
  compact per-row x-ranges rather than per-tile lists in memory.
- **Preflight guard:** `run` and `tile` estimate the tile count and output size
  before rendering. Above 250,000 tiles (`PREFLIGHT_MAX_TILES`) or output larger
  than 1.1× free disk space, the CLI refuses unless `--force` is passed and the
  GUI asks for confirmation. `--dry-run` prints the same estimate and writes
  nothing.
- **Resume and prepare reuse:** `run --resume` / **Resume interrupted run**
  keeps valid existing tiles and reuses the prepared DEM (`dataset.json` + VRTs)
  whenever source files, prepare settings and zoom still match; otherwise it
  prepares again. Per-file elevation statistics are cached in the work folder
  (`elevation_stats.json`), so a repeated prepare does not rescan every raster.
- **Durable writes:** tiles are written atomically (temp file + rename) without
  a per-tile `fsync` because they can be regenerated; `bounds.txt`,
  `dataset.json`, state files and settings remain durable. A hard-killed run may
  leave `.hp_tmp_*.tmp` files next to tiles; resume ignores them.
- **Verify detail and modes:** the automatic post-run mode is `full`, `fast` or
  `skip` (`--verify-mode`). Independently, report detail `issues` (default:
  aggregates plus capped issue lists), `sample` (adds a capped sample of OK
  tiles) or `full` (all tile records) is set in Settings or with
  `--verify-detail` / `verify --detail`. Large reports stay compact and the GUI
  table is virtualized.
- **LiDAR:** a LiDAR grid larger than the 512 MB accumulator budget fails with
  an actionable error suggesting a coarser `--lidar-grid-step` or splitting the
  file; tuning samples are reservoir-bounded to `max_points` (2M default).
- **Practical limits:** state stays compact (under 1 MB for 100,000 empty
  tiles), but output tiles are still individual small files: multi-million-tile
  jobs create many files and take many minutes. Use `--dry-run` to budget disk
  first; QET1 packs are about 3× smaller than PNG.

## Current limitations

- Input support is currently GeoTIFF/IMG rasters and classified LAS/LAZ LiDAR.
  XYZ/ASC/TIN inputs are not implemented yet.
- Unclassified LiDAR ground filtering needs an optional external engine
  (CloudCompare or PDAL) on `PATH` or set via `HEIGHTPIPE_CLOUDCOMPARE` /
  `HEIGHTPIPE_PDAL`; classified clouds work with `laspy` alone.
- A hard-killed run may leave temporary `.hp_tmp_*.tmp` files in the output
  folder; resume ignores them, and valid tiles are never partially written.
- One tile format per dataset folder; never mix `.png` and `.qet1` files in
  the same dataset.

## Development

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for environment setup, project layout
and testing, and [`docs/STYLE.md`](docs/STYLE.md) for the full file style and
coding conventions. Tests use synthetic fixtures generated in temporary
folders — no binary data or network access is needed:

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
```

Packaging and distribution notes (conda, PyInstaller, release checklist) are
in [`docs/PACKAGING.md`](docs/PACKAGING.md).

## License

HeightPipe is released under the [MIT License](LICENSE).
