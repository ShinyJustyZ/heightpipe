# HeightPipe

Turns raw height data (GeoTIFF/IMG rasters, LiDAR LAS/LAZ, XYZ/ASC/TIN) into
web-mercator elevation tiles and a bounds file for Terra++ / TerraPlusMinus
custom terrain datasets.

- **Default output:** Terrarium RGBA PNG tiles (256×256, XYZ).
- **Opt-in output:** QET1 binary tiles (enabled in settings; requires
  `zstandard` + `numpy`). Full support everywhere: preview, resume,
  validation, verification.
- **Never touches `heights.json` / `heights.json5`** — outputs tiles +
  `bounds.txt` in the layout the Pterodactyl processor already consumes.

```
<out>/<DatasetName>/
  bounds.txt          # minX: ..., minZ: ..., maxX: ..., maxZ: ...  (EPSG:4326)
  <zoom>/<x>/<y>.png  # or <y>.qet1 when QET1 is selected
```

## Status

Stages 0–4 are implemented: headless `inspect`, `prepare`, `tile`, `run` and
`verify` work on GeoTIFF/IMG rasters and classified LAS/LAZ LiDAR (working
copies, CRS/flip/NoData fixes, 3857 VRT, bounds/zoom/stats, Terrarium PNG +
QET1 tiles, `bounds.txt`, resume, verification, optional CloudCompare/PDAL CSF
engines). The PySide6 GUI is built through Stage 7 and awaiting user review:
dynamic wizard (Source → Inspect & fixes → optional LiDAR tuning → Zoom &
format → Run → Preview & map → Verify report), preview for PNG/QET1 with
NoData/overflow highlighting and drag profiles, per-tile verify browser with
copyable bounds, and sample before/after LiDAR tuning. Launch with
`.venv\Scripts\python.exe -m heightpipe` (headless CLI remains
`.venv\Scripts\python.exe -m heightpipe.cli ...`); manual checklist in
[`docs/gui-smoke.md`](docs/gui-smoke.md). Stage 8 (polish, packaging) follows
after sign-off; Stage 5 round-2 polish items remain tracked in
[`docs/KNOWN-ISSUES.md`](docs/KNOWN-ISSUES.md).

| Doc | Purpose |
|-----|---------|
| [`AGENTS.md`](AGENTS.md) | Working rules, invariants, architecture, env setup |
| [`docs/STATUS.md`](docs/STATUS.md) | Live snapshot: what's done, the next task, decisions, gotchas |
| [`docs/gui-smoke.md`](docs/gui-smoke.md) | Manual GUI smoke checklist/review questions for Stages 5–7 |
| [`docs/KNOWN-ISSUES.md`](docs/KNOWN-ISSUES.md) | Deferred polish issues (KI-1 … KI-8 from Stage 5 review round 2, planned for Stage 8) |
| [`PLAN.md`](PLAN.md) | Full staged build plan with checkboxes and acceptance criteria |
| [`docs/REFERENCE.md`](docs/REFERENCE.md) | Condensed formulas, formats, reference script map |
| [`docs/STYLE.md`](docs/STYLE.md) | File style, coding conventions, testing, git rules |

## Environment

Requires Python 3.11+ and the GDAL Python bindings. With `uv` (recommended on
Windows, wheels available for `gdal`):

```bash
uv venv --python 3.12
uv pip install -e ".[qet1,gui,lidar,dev]" gdal
uv run pytest -q
uv run ruff check src tests
```

Fallback if no GDAL wheel is available for your platform: conda-forge
(`conda install -c conda-forge python=3.12 gdal`) or OSGeo4W Python.
QGIS is not needed; CloudCompare/PDAL are optional and only for unclassified
LiDAR ground filtering. See `AGENTS.md` for details and Windows notes.

## Testing

Automated tests (synthetic fixtures in `tmp_path`, no real data committed):

```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
```

Real-data smoke test on the local provider DTM (`../sample_provider_dataset_tiff`,
two EPSG:25833 1 m GeoTIFF tiles; keep output in git-ignored `out/`):

```powershell
.venv\Scripts\python.exe -m heightpipe.cli run --source "..\sample_provider_dataset_tiff" --out out --name SampleProvider --format png --workers 8 --resume
.venv\Scripts\python.exe -m heightpipe.cli verify --dataset out\SampleProvider --format png --zoom 16
```

Verified result: zoom 16, 5500 planned tiles, 4703 PNG written, 797 empty
tiles skipped, 0 failed; verify OK (nodata ≈3.2%), output ≈129 MB, bounds
`minX: 10.2727822, minZ: 58.9683846, maxX: 10.5699216, maxZ: 59.2462658`.
For a QET1 real-data check use a separate `--name` and `--format qet1`
(expected: same tile accounting, verify OK, error ≤ 0.25 m at scale 4).
See `AGENTS.md` → "Real-data smoke test" for the full checklist.
