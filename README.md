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

Early development. Stages 0–1 are implemented: headless `inspect` and
`prepare` work on GeoTIFF/IMG sources (working copies, CRS/flip/NoData fixes,
3857 VRT, bounds/zoom/stats). Tiling (`tile`/`run`) and the GUI arrive in
Stages 2–5.

| Doc | Purpose |
|-----|---------|
| [`AGENTS.md`](AGENTS.md) | Working rules, invariants, architecture, env setup |
| [`docs/STATUS.md`](docs/STATUS.md) | Live snapshot: what's done, the next task, decisions, gotchas |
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
