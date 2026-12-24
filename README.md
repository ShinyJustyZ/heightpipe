# HeightPipe

HeightPipe is a PySide6 desktop app plus a headless Python core that turns raw
height data (GeoTIFF/IMG rasters and classified LiDAR LAS/LAZ; XYZ/ASC/TIN
sources are planned) into web-mercator elevation tiles and a bounds file for
Terra++ / TerraPlusMinus custom terrain datasets.

- **Default output:** Terrarium RGBA PNG tiles (256×256, XYZ) — natively
  supported by TerraPlusMinus, TerraPlusPlus and other standard tools.
- **Advanced, hidden-by-default output:** QET1 binary tiles (zstd-compressed
  int16 deltas; requires `zstandard` + `numpy`). QET1 is a custom format that
  needs a custom loader — it does **not** work on regular/official T+- builds;
  the app developer Shiny provides custom T+- builds that bundle the loader.
  Enable **Settings → Advanced formats → Show advanced QET1 format** to reveal
  QET1 in the GUI. Preview, resume, validation and verification work for both
  formats, and the CLI still accepts `--format qet1` directly.
- **Never touches `heights.json` / `heights.json5`** — outputs are tiles +
  `bounds.txt` in the layout the Pterodactyl processor already consumes.

```
<out>/<DatasetName>/
  bounds.txt          # minX: ..., minZ: ..., maxX: ..., maxZ: ...  (EPSG:4326)
  <zoom>/<x>/<y>.png  # default; <y>.qet1 only with advanced QET1 / CLI qet1
```

## Quickstart

Requirements: Python 3.11+ (3.12 recommended), the GDAL Python bindings
(`osgeo`), `numpy`, `Pillow`; optional extras: `zstandard` (QET1), `PySide6`
(GUI), `laspy` + `lazrs` + `requests` (LiDAR).

```powershell
# One-time setup from the repo root (uv recommended; the system Python may be too old)
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar,dev]" gdal
# If pip/uv has no GDAL wheel for your platform, see docs/PACKAGING.md
# (conda-forge / OSGeo4W / cgohlke wheels on Windows).
```

Windows note: `gdal` on PyPI may only ship an sdist that needs MSVC. Install the
matching cp3xx wheel from
[github.com/cgohlke/geospatial-wheels/releases](https://github.com/cgohlke/geospatial-wheels/releases),
or use conda-forge (`conda install -c conda-forge python=3.12 gdal`). Do not
use the OSGeo4W/QGIS Python for the rest of the environment.

### Run the desktop app

```powershell
.venv\Scripts\python.exe -m heightpipe
```

The wizard walks through **Source → Inspect & fixes → optional LiDAR tuning →
Zoom & format → Run → Preview & map → Verify report**:

1. Pick a source folder, dataset name and output folder.
2. Check the inspection summary and source footprint map; apply optional fixes
   (EPSG, NoData, flip, feet→metres, LiDAR ground filter) on working copies
   only, then **Prepare DEM**.
3. Review the planned tile grid + bounds on the pre-run map, choose zoom and
   output format (Terrarium PNG by default; QET1 appears only after enabling
   **Show advanced QET1 format** in Settings), then **Start run** (fresh) or
   **Resume interrupted run** (valid existing tiles are reused). With the opt-in
   off, the wizard shows no QET1 cards, controls, hints or `.qet1` paths.
4. Step 4 lets you choose how much **post-run verification** runs (Full, Fast
   or Skip).
5. Preview tiles on the pan/zoom map, draw cross-section profiles and hover the
   chart to read elevations while the linked point is marked on the tile. The
   map views have an optional online basemap (OpenStreetMap by default; tile
   URL, attribution and report-issue link are configurable in Settings).
   Cached tiles honour Cache-Control/Expires (7-day default when absent) and
   expired tiles are revalidated with conditional requests; the cache is kept
   per provider host. The attribution is a clickable credit to the OSM
   copyright page plus a "Report a map issue" link; plain-grid fallback offline;
   `HEIGHTPIPE_BASEMAP=off` disables fetching.
6. The Verify report page shows the report, bounds.txt (copy button), and a
   sortable per-tile browser; **Run verification again** re-verifies at any
   time in full mode without freezing the UI.

Manual checklist: [`docs/gui-smoke.md`](docs/gui-smoke.md).

### Headless CLI

```powershell
# Inspect a source folder (rasters and/or LiDAR)
.venv\Scripts\python.exe -m heightpipe.cli inspect --source .\data\my_source

# One-shot run: prepare -> tile -> bounds.txt -> verify
.venv\Scripts\python.exe -m heightpipe.cli run --source .\data\my_source --out out --name MyDataset --format png --workers 8

# QET1 from the CLI (advanced/custom-loader format; use a separate --name)
.venv\Scripts\python.exe -m heightpipe.cli run --source .\data\my_source --out out --name MyDatasetQ --format qet1 --scale 4 --workers 8

# Verify an existing dataset later (bounds/layout/decode; add --source for round-trip error)
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\MyDataset --format png --zoom 16
```

Useful `run` flags: `--zoom`, `--scale` (QET1), `--zstd-level` (1–22, default
3), `--resampling`, `--resume`, `--verify-mode full|fast|skip`, `--no-verify`,
`--dry-run`, `--epsg`, `--nodata`, `--feet`, LiDAR flags (`--lidar-codes 2`,
`--lidar-engine laspy|cloudcompare-csf|pdal-csf`, …), `--json`.
`tile` and `prepare` remain available as separate steps.

## PNG vs QET1 — which to use?

| | Terrarium PNG (default) | QET1 (advanced, opt-in) |
|---|---|---|
| Compatibility | Natively supported by TerraPlusMinus, TerraPlusPlus and other standard tools | Custom format that needs a custom loader; works only in Shiny's custom T+- builds that bundle the loader — **not** in official T+- builds |
| Availability | Always (Pillow) | Enable **Settings → Show advanced QET1 format**; needs optional `zstandard` |
| Tile size | 256×256 RGBA | 256×256 int16 deltas + NoData bitmask |
| Precision | 1/256 m ≈ 0.0039 m quantization | `1/scale` m (scale 4 = 0.25 m) |
| Elevation range | −32768 … 32767.996 m | ±32767/scale m (scale 4: ±8191.75 m) |
| Typical tile size (real DTM) | ~27 KB | ~8.4 KB at scale 4 (≈3.3× smaller) |
| Best for | Maximum compatibility, general terrain | Smaller packs for custom-loader T+- builds, larger datasets |

Both formats are first-class in preview, resume, validation and verification,
and the CLI still exposes `--format qet1` explicitly. One format per output
folder: tiles are `<y>.png` or `<y>.qet1`, never mixed in the same dataset
folder (use a different `--name` for each). Tiles outside the format's numeric
range are rejected and reported (never silently corrupted); for QET1 with large
elevations use a lower `--scale`.

The GUI treats QET1 as an advanced option: it is hidden by default, and if an
old settings file selected QET1 without the opt-in (or `zstandard` is missing)
the GUI falls back to PNG. The format list/cards are data-driven so additional
formats can be added later.

### zstd level (QET1)

`--zstd-level` / the Settings spin box / Step 3 QET1 controls (shown only after
enabling advanced QET1 in Settings and selecting QET1) accept 1–22 (default 3).
The level only controls compression: lower = faster tiling and larger files,
higher = smaller files but slower. **Tile precision/elevation accuracy is
unaffected.** Rough guide: 1–5 fast, 3 = balanced default, 9–12 smaller, 13+
slow.

### Verification modes (post-run)

`run` verifies the output automatically. Three modes are available via
`--verify-mode` / `--no-verify`, Settings, or the Step 4 combo:

- **full** (default, unchanged): checks bounds.txt, layout, expected/missing/
  corrupt tiles, decodes every tile, and samples the source DEM per tile to
  report elevation round-trip error (slowest).
- **fast**: bounds/layout/decode/NoData checks plus QET1 precision when verifying
  QET1 output; skips the source DEM sampling (several times faster on large
  datasets).
- **skip**: no automatic verification; tiles + bounds.txt are written and the
  Verify report page (or `verify` CLI command) can check the output later in
  full mode.

When verification is skipped, `RunResult.ok` reflects tiling + bounds success,
`RunResult.verify` is `None`, `verify_mode` is recorded, and the Verify page
explains that verification was skipped and lets you run it.

## Status

**Stages 0–8 are complete.** The headless core/CLI and GUI are
feature-complete for the current scope (GeoTIFF/IMG rasters and classified
LAS/LAZ LiDAR; XYZ/ASC/TIN remain future work). Stage 8 polish — batch 1
(KI-1 … KI-8) and batch 2 (KI-9 … KI-18: pre-run source footprint map, basemap,
pan/zoom map, profile hover readout, sortable OK tiles, re-verify freeze fix,
zstd hints, verification modes, group-box titles) — is user-verified in light
and dark mode; follow-up feedback KI-19 … KI-23 (map-beside-controls layout,
verify tile map, zoom performance), KI-24 … KI-26 (tile opacity slider,
Run-step tile map, Verify "Open output folder" button) and KI-27 … KI-29
(combo popup sizing, 34 px spin-box arrow/focus styling, QET1 hidden as an
advanced custom-loader format with PNG fallback and no PNG-only relics) are
also user-verified on screen — all items (KI-1 … KI-29) in
[`docs/KNOWN-ISSUES.md`](docs/KNOWN-ISSUES.md) are closed. See
[`docs/STATUS.md`](docs/STATUS.md) for live details. The real provider dataset
is tiled and verified in both formats (see below).

Known limitations: external CloudCompare/PDAL cloth-filter engines are optional
and not installed on the development machine (classified LAS/LAZ works via
`laspy`); no real `.las`/`.laz` dataset was available locally, so the LiDAR
path is verified with synthetic classified LAS/LAZ integration tests; XYZ/ASC/TIN
inputs are not yet supported; a hard-killed run may leave stale `.hp_tmp_*.tmp`
files (ignored by resume) but never partial tiles.

| Doc | Purpose |
|-----|---------|
| [`AGENTS.md`](AGENTS.md) | Working rules, invariants, architecture, env setup |
| [`docs/STATUS.md`](docs/STATUS.md) | Live snapshot: done, next task, decisions, gotchas, measured results |
| [`docs/gui-smoke.md`](docs/gui-smoke.md) | Manual GUI smoke checklists (Stages 5–7 + Stage 8 batch 2) |
| [`docs/KNOWN-ISSUES.md`](docs/KNOWN-ISSUES.md) | Open/fixed GUI polish issues (KI-1 … KI-29) |
| [`docs/PACKAGING.md`](docs/PACKAGING.md) | Environment, packaging and release checklist |
| [`PLAN.md`](PLAN.md) | Staged build plan with checkboxes and acceptance criteria |
| [`docs/REFERENCE.md`](docs/REFERENCE.md) | Condensed formulas, formats, reference script map |
| [`docs/STYLE.md`](docs/STYLE.md) | File style, coding conventions, testing, git rules |

## Testing

Automated tests use synthetic fixtures in `tmp_path` (no real data committed,
no network):

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m ruff format --check src tests
```

Real-data smoke test on the local provider DTM (`../sample_provider_dataset_tiff`,
two EPSG:25833 1 m GeoTIFFs; output stays in git-ignored `out/`):

```powershell
.venv\Scripts\python.exe -m heightpipe.cli run --source "..\sample_provider_dataset_tiff" --out out --name SampleProvider --format png --workers 8 --resume
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\SampleProvider --format png --zoom 16
.venv\Scripts\python.exe -m heightpipe.cli run --source "..\sample_provider_dataset_tiff" --out out --name SampleProviderQ --format qet1 --scale 4 --workers 8 --resume
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\SampleProviderQ --format qet1 --zoom 16 --scale 4
```

Latest verified result (Dec 2026): zoom 16, 5500 planned tiles, 4703 tiles
written, 797 all-NoData tiles skipped, 0 failed; verify OK in both formats
(missing=0, corrupt=0, unexpected=0, bounds_ok=True, NoData 3.2%); QET1 max
round-trip error 0.250 m at scale 4. Bounds for both:
`minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216, maxZ: 59.2462658`.
Output ≈129 MB PNG / ≈39.5 MB QET1. See `docs/STATUS.md` for timings and
performance numbers.
