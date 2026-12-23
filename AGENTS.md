# AGENTS.md — HeightPipe

Read this first. Then `docs/STATUS.md` (what is done + the next task) and
`docs/REFERENCE.md` (formulas, formats, reference code). `PLAN.md` is the full
staged build plan with checkboxes.

## TL;DR for a fresh agent

- **Project:** HeightPipe — a PySide6 desktop app with a headless Python core
  that turns raw height data (GeoTIFF/IMG, LiDAR LAS/LAZ, XYZ/ASC/TIN) into
  web-mercator elevation tiles (Terrarium PNG by default, QET1 opt-in) plus a
  `bounds.txt` file for Terra++ / TerraPlusMinus custom terrain datasets.
- **Current state:** only the Stage 0 scaffold exists (folders, empty
  `__init__.py`, docs). There is **no implementation code yet**.
- **Next task:** implement the Stage 0 modules listed in `PLAN.md` and
  `docs/STATUS.md`.
- **Workflow:** take the next unchecked task → implement in small modules →
  add tests → `python -m pytest -q` → commit (`Stage N: <summary>`) → tick the
  checkbox in `PLAN.md` and update `docs/STATUS.md`.
- **Never:** touch `heights.json`/`heights.json5`, import Qt in core modules,
  do heavy work on the GUI thread, let a `.py` file exceed ~300 lines, or
  commit tiles/rasters/real data.

## Hard invariants (do not break)

1. **Output format:** Terrarium PNG is the default. QET1 is opt-in via settings
   and is only offered when `zstandard` + `numpy` import successfully. Both
   formats are first-class: preview, resume, validation and verification work
   for both.
2. **Never read or write `heights.json` / `heights.json5`.** Users register
   datasets with their own method. Output is tiles + `bounds.txt` only.
3. **Output layout** (identical to what `process_pterodactyl_qet1.py` expects
   as *input*):

   ```
   <out>/
     <DatasetName>/
       bounds.txt          # minX: ..., minZ: ..., maxX: ..., maxZ: ...  (EPSG:4326)
       <zoom>/
         <x>/
           <y>.png         # default
           <y>.qet1        # opt-in
   ```

   One format per output folder; never mix extensions.
4. **`bounds.txt`** is a single line, comma-separated `key: value` pairs:
   `minX: 11.8034369, minZ: 57.7019627, maxX: 12.1464922, maxZ: 57.7996757`
   (`minZ`/`maxZ` are latitudes; WGS84/EPSG:4326). Write it only after tiling
   succeeds.
5. **Headless core:** `config/`, `core/`, `geo/`, `lidar/`, `formats/`,
   `tiling/`, `pipeline/`, `preview/`, `util/` must never import Qt or GUI code.
   The GUI only calls the core and consumes progress events.
6. **GUI thread is never blocked.** Heavy work runs in worker processes; the
   GUI receives progress/cancel events (`core/events.py`).
7. **No partial outputs.** Write temp file in the destination dir, then
   `os.replace`. Resume skips an existing tile only if it passes the chosen
   format's validity check (`formats/*.validate`), never just because it exists.
8. **NoData:** PNG `alpha == 0`; QET1 nodata mask (flag bit 0). All-NoData
   (empty) tiles are skipped, matching the reference tiler.

## Repository layout

```
heightpipe/
  AGENTS.md  PLAN.md  README.md  pyproject.toml  .gitignore
  docs/STATUS.md       # live: done / next task / decisions / gotchas
  docs/REFERENCE.md    # condensed formulas, formats, reference code map
  src/heightpipe/
    __main__.py        # GUI entry (Stage 5)
    cli.py             # headless CLI (Stage 0 stub, grows each stage)
    config/            # settings dataclass + load/save
    core/              # models, errors, paths, events, logging
    geo/               # inspect, crs, nodata, flip, vrt, warp, stats, zoom math
    lidar/             # LAS/LAZ discovery, classification, CloudCompare/PDAL, rasterize, tuning
    formats/           # TileFormat protocol, terrarium (PNG), qet1, registry
    tiling/            # plan (grid), sampler, writer, state, runner
    pipeline/          # stages, orchestrator, bounds writer, verify
    preview/           # hillshade, colormap, tile preview, profile
    gui/               # app, main_window, pages/, widgets/, workers
    util/              # atomic IO, humanize, json helpers
  tests/
    unit/              # pure logic, synthetic fixtures in tmp_path
    integration/       # end-to-end on tiny synthetic rasters
```

## Module rules

- **Aim for ~200 lines per `.py` file; hard ceiling ~300.** Split by
  responsibility when a file grows. One responsibility per module.
- Type hints on public functions; dataclasses for data crossing layers.
- Pure functions where possible; isolate side effects (file IO, subprocess) in
  small wrappers.
- `pathlib.Path` everywhere; no hard-coded user paths or machine paths.
- Raise specific exceptions from `core/errors.py`; never `except: pass`.
- Log through `core/logging_setup.py`; the GUI log pane mirrors the same records.
- Imports: core layers must stay importable without PySide6 installed.

## Environment & dependencies

- Python 3.11+.
- **GDAL Python bindings (`osgeo`) come from the environment, not pip.**
  Recommended (Windows/Linux/macOS):

  ```bash
  conda create -n heightpipe -c conda-forge python=3.11 gdal numpy pillow pytest
  conda activate heightpipe
  pip install -e ".[qet1,gui,lidar]"
  ```

  Alternative: OSGeo4W Python on Windows. GDAL is needed from Stage 1 on;
  `formats/terrarium.py`, `formats/qet1.py`, `util/`, `core/` stay pure
  numpy/Pillow/zstandard so unit tests run without GDAL where possible.
- pip deps: `numpy`, `Pillow`, `zstandard` (QET1), `PySide6` (GUI),
  `laspy` (LiDAR). CloudCompare and PDAL are optional external engines for
  unclassified LiDAR only.
- Windows: set `$env:PYTHONIOENCODING='utf-8'` for CLI tools that print
  non-ASCII output.

## Format quick reference (details in `docs/REFERENCE.md`)

- **Terrarium PNG encode:** `v = (elev + 32768) * 256`;
  `R = floor(v/65536)`, `G = floor(v/256) % 256`, `B = floor(v) % 256`,
  `A = 0` on NoData. Decode: `((R<<16) + (G<<8) + B - 0x800000) / 256.0`.
- **QET1:** 10-byte header `<4sBBHH` (magic `QET1`, version 1, flags bit0 =
  nodata mask, uint16 resolution = 256, uint16 scale). Optional nodata section:
  int32 count + LSB-first bitmask (`ceil(res²/8)` bytes). Then zstd of an int16
  LE row-major delta-encoded grid (col 0 absolute, cols 1.. deltas), exactly
  `res² * 2` bytes decompressed. Quantize `floor(elev * scale)`; NoData
  sentinel `-32768`; reject tile if valid `|q| > 32767`; decode = cumsum along
  axis 1 in int32 → cast int16 → `/ scale`. Scale 4 = 0.25 m (±8191.75 m).

## Reference material (outside this repo, read-only)

- `../Heightdata docs official/` — wiki docs + QGIS scripts (`create_dataset.py`,
  `create_heights_config.py`, `export_dem.py`, `export_dem_classification.py`,
  `convert_dem.py`, `convert_TIN_to_raster.py`, `set_projection.py`,
  `set_no_data_recursive.py`). These are the process reference.
- `../terra-qet1-implementation/` — QET1 spec (`01-BINARY-SPEC.md`),
  benchmarks, Java parser notes, Python converter reference.
- `../proprietary/qet1_processor/` — working `qet1_codec.py` (encode/decode/
  validate), `qet1_batch.py`, `process_pterodactyl_qet1.py` (shows the exact
  input layout/bounds parser our output must satisfy).
- `../test_input/` — example input folders: `gotfixdone/`, `KuopioDone/`,
  `PipoloDone/`, each with a bounds `.txt` and `16/<x>/<y>.png` tiles.
- `../test_run/` — example processed output (`.qet1`, `heights.json`,
  `processor.log`); use only to understand the contract.

## Workflow & definition of done

1. Open `docs/STATUS.md`; pick the "Next task" (or the next unchecked box in
   `PLAN.md`).
2. Build **one stage at a time**; do not start a later stage before the
   current stage's acceptance criteria pass.
3. For each task: code (small modules) + unit tests + integration test if it
   touches files. Keep fixtures synthetic in `tmp_path` (no committed data).
4. Run `python -m pytest -q` (and `ruff check src tests` once ruff is added).
5. Commit: `Stage N: <summary>`. Do not commit outputs, rasters, `.venv`,
   `__pycache__`, real user data.
6. Update the checkboxes in `PLAN.md` and `docs/STATUS.md` (done / next /
   decisions / gotchas) in the same commit or a follow-up docs commit.
7. If scope or design changes, record it in `docs/STATUS.md` "Decisions".

## Commands

```bash
python -m pytest -q              # tests
python -m heightpipe.cli --help  # headless CLI (stub exists after Stage 0)
python -m heightpipe             # GUI (after Stage 5)
ruff check src tests             # lint (after ruff is configured)
git log --oneline                # history; one commit per stage/task
```
