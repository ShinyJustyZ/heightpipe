# AGENTS.md — notes for AI coding assistants

This file is for maintainers and contributors using agentic AI tools. Read
[`README.md`](README.md), [`CONTRIBUTING.md`](CONTRIBUTING.md),
[`docs/STYLE.md`](docs/STYLE.md) and [`docs/REFERENCE.md`](docs/REFERENCE.md)
first — they describe the product, the development setup, the full coding
conventions and the formats.

## Ground rules

- Keep changes small, focused and consistent with the surrounding code.
- Never invent requirements. Check the repo, tests and docs first; ask the
  maintainer when a user-visible decision is ambiguous.
- Never commit outputs, rasters, point clouds, screenshots, `.venv`, caches or
  real user data. Tests must use synthetic fixtures in `tmp_path`.
- Keep machine-specific paths, secrets, credentials and personal environment
  notes out of the repository.
- Update docs (`README.md`, `CONTRIBUTING.md`, `docs/`) when behaviour, CLI
  flags, output layout or formats change.

## Hard invariants (do not break)

1. **Output formats:** Terrarium PNG (256×256 RGBA XYZ, `alpha == 0` = NoData)
   is the default and must work with standard TerraPlusMinus / TerraPlusPlus
   tools. QET1 is an advanced, hidden-by-default format in the GUI behind the
   persisted `Settings.show_advanced_qet1` opt-in (and only offered when
   `zstandard` + `numpy` are importable); it needs a custom loader in the
   terrain client. The CLI keeps `--format qet1` explicitly available. Both
   formats must work in preview, resume, validation and verification.
2. **Only tiles and `bounds.txt` are written** to the dataset output. Never
   read or write server/terrain config files such as `heights.json` or
   `heights.json5` — users register datasets with their own method.
3. **Output layout:**

   ```
   <out>/
     <DatasetName>/
       bounds.txt          # minX: ..., minZ: ..., maxX: ..., maxZ: ...  (EPSG:4326)
       <zoom>/
         <x>/
           <y>.png         # default
           <y>.qet1        # opt-in
   ```

   One format per dataset folder; never mix extensions. `bounds.txt` is a
   single line of comma-separated `key: value` pairs and is written only after
   tiling succeeds.
4. **Headless core:** `config/`, `core/`, `geo/`, `lidar/`, `formats/`,
   `tiling/`, `pipeline/`, `preview/` and `util/` must never import Qt or GUI
   code. The GUI only calls the core/pipeline API and consumes progress events.
5. **GUI thread is never blocked.** Heavy work runs in worker threads or
   processes; the GUI receives progress/cancel events and stale progress is
   ignored.
6. **No partial outputs.** Write to a temp file in the destination directory,
   then `os.replace`. Resume skips an existing tile only if it passes the
   chosen format's validity check, never just because it exists.
7. **Never mutate user source files.** CRS/NoData/flip/filter fixes are applied
   to working copies in a work directory.
8. **Optional dependencies are lazy.** Import `zstandard`, `laspy`, `PySide6`,
   etc. only in the module that needs them, and raise a specific error with an
   install hint when missing.

## Repository map

```
src/heightpipe/
  config/     Settings dataclass, defaults, JSON persistence
  core/       shared models, errors, events, path helpers, logging
  geo/        GDAL inspection, CRS, NoData, flip fix, VRT/warp, stats, zoom maths
  lidar/      LAS/LAZ discovery, classification, optional CloudCompare/PDAL, tuning
  formats/    TileFormat protocol, terrarium (PNG), qet1, registry
  tiling/     plan (grid), sampler, writer, state, runner
  pipeline/   stages, orchestrator, bounds writer, verification
  preview/    hillshade, colormap, tile preview, profile
  gui/        app, main window, pages, widgets, controllers, workers
  util/       atomic IO, humanize, JSON helpers
tests/
  unit/           pure logic and offscreen widget tests, synthetic fixtures
  integration/    small end-to-end runs on generated rasters/LAS files
docs/             technical reference and packaging notes
```

Layering (no import cycles): `core`/`util`/`config` → `formats`/`geo`/`lidar`/
`preview` → `tiling`/`pipeline` → `cli`/`gui`. Keep new code on the same side
of these boundaries.

## Commands

```powershell
.venv\Scripts\python.exe -m pytest -q          # full test suite
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
.venv\Scripts\python.exe -m heightpipe          # desktop GUI
.venv\Scripts\python.exe -m heightpipe.cli --help
```

Setup and optional dependencies are in [`CONTRIBUTING.md`](CONTRIBUTING.md).
The complete file style, coding and testing conventions are in
[`docs/STYLE.md`](docs/STYLE.md) — follow that file for every change. Binary
layouts, formulas and format notes are in [`docs/REFERENCE.md`](docs/REFERENCE.md).

## Working style

- Write unit tests for new behaviour and a regression test for bug fixes.
  Integration tests should stay tiny (a few tiles, generated points) and fast.
- Use `pathlib.Path` everywhere; route writes through `util/atomic.py` and JSON
  reads through `util/jsonio.read_json`.
- Raise specific exceptions from `core/errors.py`, chain causes with
  `raise ... from exc`, and make error messages say what failed, which path,
  and what to do next.
- Log from core packages with `logging.getLogger(__name__)`; no `print` in
  headless modules.
- Do not report tests as passing unless you actually ran them; say what was
  verified and what was not.
