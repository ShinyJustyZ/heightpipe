# AGENTS.md — HeightPipe

Working agreements for anyone (human or agent) editing this repository.
Read this file and `PLAN.md` before writing code.

## What this project is

**HeightPipe** is a Python desktop application (PySide6 GUI + headless core) that
turns raw height data (GeoTIFF/IMG rasters, LiDAR LAS/LAZ, XYZ/ASC/TIN) into
ready-to-serve web-mercator elevation tiles plus a bounds file.

Output contract per dataset (identical to what the Pterodactyl processor
expects as *input*):

```
<out>/
  <DatasetName>/
    bounds.txt          # minX: ..., minZ: ..., maxX: ..., maxZ: ...  (EPSG:4326)
    <zoom>/
      <x>/
        <y>.png         # default format (Terrarium RGBA PNG)
        <y>.qet1        # opt-in format (QET1 binary)
```

## Hard invariants (do not break)

1. **Output format:** Terrarium PNG is the default. QET1 is opt-in via settings
   (and only offered when `zstandard` + `numpy` are importable). Both formats
   must be fully supported everywhere: preview, resume, validation, verify.
2. **Never read or write `heights.json` / `heights.json5`.** Config registration
   is the user's own process. The tool outputs tiles + `bounds.txt` only.
3. **Bounds file format** is the single-line comma-separated `key: value` form:
   `minX: 11.8034369, minZ: 57.7019627, maxX: 12.1464922, maxZ: 57.7996757`
   (EPSG:4326, minZ = latitude, maxZ = latitude). Written only after tiling
   succeeds.
4. **Layout:** `<out>/<DatasetName>/<zoom>/<x>/<y>.<ext>` plus `bounds.txt` in
   the dataset folder. One format per output folder; never mix extensions.
5. **Headless core:** `geo/`, `lidar/`, `formats/`, `tiling/`, `pipeline/`,
   `core/`, `util/` must not import Qt or anything GUI. The GUI only calls the
   core and listens to progress events.
6. **Never block the GUI thread** with I/O or CPU work. Heavy work runs in
   worker processes; progress is reported via events/callbacks.
7. **No partial outputs:** every tile and bounds file is written to a temp file
   in the destination directory then `os.replace`d. Resume skips only files
   that pass the format-appropriate validity check.
8. **NoData:** PNG `alpha == 0` and QET1 nodata mask both mean "no ground".
   Empty tiles (all NoData) are skipped, matching the reference tiler.

## Architecture (src layout)

```
src/heightpipe/
  __main__.py          # GUI entry point
  cli.py               # optional headless CLI (same core)
  config/              # settings dataclasses, defaults, load/save
  core/                # models, errors, paths, events, logging
  geo/                 # raster inspection, CRS, NoData, VRT, warp, stats, zoom math
  lidar/               # LAS/LAZ discovery, classification, CloudCompare/PDAL wrappers
  formats/             # TileFormat protocol: terrarium (PNG) + qet1 adapter + registry
  tiling/              # tile grid planning, sampling, atomic writer, runner, state
  pipeline/            # stages (prepare, tile, verify), orchestrator, bounds writer
  preview/             # hillshade, colormap, tile render, cross-section profile
  gui/                 # PySide6 main window, wizard pages, widgets, workers
  util/                # atomic IO, humanize, json helpers
tests/
  unit/                # fast, no GDAL data files required (synthetic fixtures)
  integration/         # end-to-end on tiny synthetic rasters
```

### Module rules

- **Keep every `.py` file around 200 lines or less (hard ceiling ~300).**
  If a module grows past that, split it along a clear responsibility.
- One responsibility per module; no "utils" dumping ground.
- Type hints on public functions. Dataclasses for data passed between layers.
- Pure functions where possible; side effects (file IO, subprocess) isolated in
  small wrapper modules (`util/atomic.py`, `lidar/cloudcompare.py`, ...).
- Use `pathlib.Path` everywhere. No hard-coded user paths.
- Errors: raise specific exceptions from `core/errors.py`; the GUI catches them
  and shows a readable message. Never `except: pass` silently.
- Logging via `core/logging_setup.py`; the GUI log pane receives the same records.

## Dependencies & environment

- Python 3.11+.
- **GDAL Python bindings (`osgeo`)** come from the environment, not pip:
  recommended conda-forge (`conda install -c conda-forge gdal`) or OSGeo4W.
- pip deps: `numpy`, `Pillow`, `zstandard`; optional `laspy` (LiDAR),
  `PySide6` (GUI). PDAL/CloudCompare are optional external engines for
  unclassified LiDAR ground filtering.
- Reference material lives outside this repo (do not copy blindly):
  - `../Heightdata docs official/` — wiki docs + QGIS scripts (process reference)
  - `../terra-qet1-implementation/` — QET1 spec + reference converter
  - `../proprietary/qet1_processor/` — working `qet1_codec.py` / `qet1_batch.py`
  - `../test_input/` — example Pterodactyl input folders (PNG tiles + bounds txt)

## Format reference (do not re-derive from memory)

- **Terrarium PNG encode:** `v = (elev + 32768) * 256`;
  `R = floor(v/65536)`, `G = floor(v/256) % 256`, `B = floor(v) % 256`,
  `A = 0` where NoData. Decode: `((R<<16)+(G<<8)+B - 0x800000) / 256.0`.
- **QET1:** 10-byte header `<4sBBHH` = magic `QET1`, version 1, flags
  (bit0 = nodata mask), uint16 resolution (256), uint16 scale. Optional:
  int32 nodata count + LSB-first bitmask (ceil(res²/8) bytes). Then zstd of
  int16 LE row-major delta-encoded grid (col 0 absolute, cols 1.. delta),
  exactly `res² * 2` bytes decompressed. Quantize `floor(elev * scale)`;
  NoData sentinel `-32768`; reject tiles with `|q| > 32767`. Decode: cumsum
  axis 1 in int32 → int16 wrap → `/ scale`. Scale 4 = 0.25 m (±8191.75 m).

## Workflow

- Build **one stage at a time** from `PLAN.md`. Do not start the next stage
  until the current stage's acceptance criteria and tests pass.
- Commit at least once per completed stage (`git commit -m "Stage N: ..."`).
- Add unit tests for new pure logic and an integration test for each stage
  that touches files. Run `pytest` before committing.
- Never commit tile outputs, test rasters, `__pycache__`, `.venv`, or real
  user data. Fixtures are generated in tests via tmp_path.
- Keep `PLAN.md` updated if scope changes; record decisions in the stage notes.

## Commands

```bash
python -m pytest -q              # run tests
python -m heightpipe             # launch GUI (after Stage 5)
python -m heightpipe.cli --help  # headless CLI (after Stage 1)
ruff check src tests             # lint (once configured)
```
