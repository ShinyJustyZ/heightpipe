# AGENTS.md — HeightPipe

Read this first. Then `docs/STATUS.md` (what is done + the next task),
`docs/REFERENCE.md` (formulas, formats, reference code) and `docs/STYLE.md`
(file style, coding conventions, testing). `PLAN.md` is the full staged build
plan with checkboxes.

## TL;DR for a fresh agent

- **Project:** HeightPipe — a PySide6 desktop app with a headless Python core
  that turns raw height data (GeoTIFF/IMG, LiDAR LAS/LAZ, XYZ/ASC/TIN) into
  web-mercator elevation tiles (Terrarium PNG by default, QET1 opt-in) plus a
  `bounds.txt` file for Terra++ / TerraPlusMinus custom terrain datasets.
- **Current state:** **Stages 0–8 are complete.** Headless core/CLI and GUI
  (through Stage 7) are signed off; **all known issues KI-1 … KI-29** in
  `docs/KNOWN-ISSUES.md` are implemented and **user-verified** on screen in
  Windows light + dark mode (all boxes ticked), including the Stage 8 polish
  batches, the map-beside-controls layout (KI-19 … KI-23), the follow-ups
  KI-24 … KI-26 (tile opacity slider, Run-step tile map, Verify "Open output
  folder" button) and KI-27 … KI-29 (combo popup sizing, spin-box arrow/focus
  design, advanced hidden-by-default QET1 with PNG fallback and no PNG-only
  relics), together with README/docs, packaging notes, robustness, performance
  pass and real-data PNG + QET1 QA. The user accepted the app without walking
  `docs/gui-smoke.md` item by item.
- **Next task:** none — no open KI; wait for new user feedback. Optional /
  out-of-scope items that remain: LiDAR on a real `.las`/`.laz` dataset (none
  on this machine yet), real runs of optional CloudCompare/PDAL engines, the
  OSM basemap User-Agent contact URL (pending a GitHub repo URL), XYZ/ASC/TIN
  inputs (future scope). Live details in `docs/STATUS.md`.
- **Workflow:** take the next unchecked task → implement in small modules →
  add tests → `python -m pytest -q` → commit (`Stage N: <summary>`) → tick the
  checkbox in `PLAN.md` and update `docs/STATUS.md`.
- **Never:** touch `heights.json`/`heights.json5`, import Qt in core modules,
  do heavy work on the GUI thread, let a `.py` file exceed ~300 lines, or
  commit tiles/rasters/real data.

## Hard invariants (do not break)

1. **Output format:** Terrarium PNG is the default and is natively supported by
   standard T+/TerraPlusMinus tools. QET1 is an advanced custom format hidden
   by default behind the persisted `Settings.show_advanced_qet1` opt-in (and
   only offered when `zstandard` + `numpy` import successfully); it needs a
   custom loader bundled only in Shiny's custom T+- builds, not official T+-
   builds. The CLI's explicit `--format qet1` stays available. Both formats
   work in preview, resume, validation and verification.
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
  docs/STYLE.md        # file style, coding conventions, testing, git rules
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

## Style & coding conventions (full rules: `docs/STYLE.md`)

**File style (non-GUI):** UTF-8/LF, 4-space indent, line length ≤ 100,
double quotes, `snake_case.py` names, module docstring (1–3 lines), type hints
on public functions, imports sorted stdlib → third-party → first-party, no
wildcard imports, no `print` in core packages, no machine-specific paths, no
commented-out code. **Aim for ~200 lines per `.py` file; hard ceiling ~300.**
One module = one responsibility; no `utils.py` dumping grounds.

**Coding conventions:**
- Layering (no cycles): `core`/`util`/`config` → `formats`/`geo`/`lidar`/
  `preview` → `tiling`/`pipeline` → `cli`/`gui`. `gui/` imports only
  `pipeline`/`core`/`config`/`preview` (plus `formats` for display).
- Dataclasses for data crossing layers; enums for closed choices; `Protocol`
  for swappable interfaces; pass settings/paths/callbacks explicitly (no
  globals or singletons).
- Pure functions where possible; isolate file IO/subprocess/GDAL in small
  wrappers. Never mutate caller inputs or the user's source files.
- `pathlib.Path` everywhere; no hard-coded paths.
- Optional deps (`zstandard`, `laspy`, `PySide6`) are imported lazily only in
  the module that needs them; raise `FormatUnavailableError`/`LidarError` with
  an install hint when missing.
- Raise specific exceptions from `core/errors.py`; never bare `except` or
  `except: pass`; chain with `raise ... from exc`. Error messages say what
  failed, which path, and what to do next.
- Log via `logging.getLogger(__name__)` (no `print` in core); `%`-style args.
- All file writes go through `util/atomic.py` (temp file in the destination
  dir + `os.replace`); JSON reads use `utf-8-sig` tolerance (`util/jsonio.py`).
- Tests mirror the source tree (`tests/unit/test_<module>.py`), use
  `tmp_path` + synthetic fixtures (never commit binary data), skip-mark
  optional deps/binaries, no network/subprocess/GUI loop in unit tests.
- Run `python -m pytest -q` and `ruff check src tests` before committing
  (once ruff is installed); `ruff format src tests` if available.

## Environment & dependencies

- Python 3.11+ (3.12 recommended). **On this machine the system Python is
  3.10 and must not be used** — `pyproject.toml` requires >=3.11. `uv` is
  installed; create the project venv with it:

  ```bash
  uv venv --python 3.12
  uv pip install -e ".[qet1,gui,lidar,dev]" gdal
  uv run pytest -q
  uv run ruff check src tests
  ```

  Use `uv run python ...` / `uv run pytest -q` (or activate `.venv`) so the
  right interpreter (3.12 + GDAL + PySide6) is always used.
- **GDAL Python bindings (`osgeo`, pip package `gdal`)** install as a wheel on
  Windows via pip/uv (verified: GDAL 3.9.2 already in the system Python and
  `gdal>=3.9` resolves for 3.12). Fallback only if no wheel is available for
  your platform: conda-forge `gdal` or OSGeo4W Python. GDAL is needed from
  Stage 1 on; `formats/terrarium.py`, `formats/qet1.py`, `util/`, `core/`
  stay pure numpy/Pillow/zstandard so unit tests run without GDAL where
  possible.
- pip deps: `numpy`, `Pillow`, `zstandard` (QET1), `PySide6` (GUI),
  `laspy` + `requests` (LiDAR), `pytest` + `ruff` (dev). CloudCompare and
  PDAL are **optional** external engines for unclassified LiDAR only — not
  needed for classified datasets (we use `laspy` directly) and not installed
  on this machine.
- QGIS is **not** needed at any stage.
- Windows: set `$env:PYTHONIOENCODING='utf-8'` for CLI tools that print
  non-ASCII output.

### Local machine (verified Dec 2026)

- **OS:** Windows, PowerShell. Repo: `C:\Users\stopi\Desktop\qet1\heightpipe`;
  reference material is one level up in `C:\Users\stopi\Desktop\qet1\`.
- **Have:** Git 2.45 (`git` on PATH, commits work), uv 0.10.7 (`uv` on PATH,
  `C:\Users\stopi\.local\bin\uv.exe`), ruff 0.17, pytest 9.1, requests.
- **uv-managed Pythons already downloaded:** 3.12.12 (use this), 3.13.12,
  3.14.0. System Python is 3.10.6 — **too old for `pyproject.toml`
  (`>=3.11`), do not use it**.
- **Verified wheel resolution (uv dry-run, Windows):** for Python 3.12/3.13/
  3.14 `gdal==3.13.4`, `PySide6==6.12.1`, `laspy==2.7.0`, `zstandard`,
  `numpy`, `Pillow` all resolve/install from PyPI. No conda needed.
- **Not installed / not needed:** conda/mamba, QGIS, CloudCompare, PDAL,
  PySide6/laspy in the system Python (they go into the project `.venv`).
  CloudCompare/PDAL are optional and only for *unclassified* LiDAR.
- **First-time setup (user runs once in repo root):**

  ```powershell
  uv venv --python 3.12
  uv pip install -e ".[qet1,gui,lidar,dev]" gdal
  uv run pytest -q
  ```

  After that agents run everything through `uv run ...` (e.g.
  `uv run python -m pytest -q`, `uv run python -m heightpipe.cli --help`,
  `uv run ruff check src tests`). `.venv/` is git-ignored.
- **Real provider dataset (local, read-only):**
  `../sample_provider_dataset_tiff/` (`dtm1/data/` holds two 15010×15010
  Float32 GeoTIFFs, 1 m pixels, EPSG:25833, NoData `-32767`; ~0.84 GB
  total). Use it for the real-data smoke test below; never modify it or
  commit its outputs.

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
- `../sample_provider_dataset_tiff/` — real provider DTM GeoTIFFs (two tiles,
  EPSG:25833, 1 m, ~0.84 GB); the real-data smoke-test input. Read-only.

## Real-data smoke test (required after prepare/tile/bounds/verify changes)

Run the unit/integration suite, then the real dataset PNG smoke and an
independent verify (PowerShell, repo root):

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m heightpipe.cli run --source "..\sample_provider_dataset_tiff" --out out --name SampleProvider --format png --workers 8 --resume
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\SampleProvider --format png --zoom 16
```

Expected PNG result (verified Dec 2026): plan zoom **16**, **5500** planned
tiles, **4703** PNG written, **797** all-NoData tiles skipped, **0** failed,
verify **OK** (missing=0, corrupt=0, unexpected=0, bounds_ok=True,
nodata≈3.2%, output ≈129 MB). Bounds:
`minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216, maxZ: 59.2462658`.
`out/` and `out/.heightpipe/` are git-ignored; never commit them.

Optional QET1 smoke (use a different `--name`, never mix formats in one
folder): change `--format qet1` (and optionally `--scale 4`); expect the same
5500/4703/797 accounting, verify OK, and QET1 quantization error ≤ 0.25 m.
Record real-data results in `docs/STATUS.md` when they change.

## Asking the user & checkpoints (important)

You are not expected to guess. **Ask the user whenever you are unsure**, and
**always ask the user for feedback on GUI work**.

**When to ask** (use the `question` tool if available; otherwise a short
numbered list in chat — give options plus your recommended default, keep it
concise):
- Requirements are ambiguous or two reasonable interpretations exist.
- A decision is user-visible or changes the output contract (zoom defaults,
  output naming, format defaults, CLI flags, validation behavior).
- An action could overwrite, delete or move user files or data.
- You hit an environment problem you cannot fix yourself (GDAL install,
  missing external binary) and need the user to act.
- The work would change scope beyond the current task/stage.

**When NOT to ask:** anything you can verify from the repo, docs, reference
files or tests — read first. For small implementation details, pick the
sensible default, proceed, and record it in `docs/STATUS.md` "Decisions".

**GUI feedback (Stages 5–7 and any user-visible UI change):**
- After finishing a GUI page/dialog/widget, **stop and ask the user to review
  it** before marking the task done. Tell them how to launch it, what to click,
  and give a short checklist: layout, wording, workflow order, defaults, error
  messages, look & feel.
- Ask explicitly: "Please try it and tell me what you'd change — layout,
  wording, behavior, anything confusing."
- Apply the feedback (or record the agreed decision), re-test, then tick the
  box. GUI tasks are only "done" after user sign-off; note the feedback in
  `docs/STATUS.md`.
- For non-GUI stages, offer a quick checkpoint when user-visible behavior
  lands (CLI output, output folder layout, bounds file, tile preview).

**End-of-session handoff (always):**
1. Report what was done, what was verified (test output), and what was NOT
   verified or left open.
2. List open questions/decisions for the user.
3. Commit, tick `PLAN.md` boxes, and update `docs/STATUS.md` (done / next /
   decisions / gotchas) so the next session can start from it alone.

## Workflow & definition of done

0. If anything about the task is ambiguous, ask the user first (see above).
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
ruff check src tests             # lint (config in pyproject.toml)
ruff format src tests            # format (if ruff is installed)
git log --oneline                # history; one commit per stage/task
```
