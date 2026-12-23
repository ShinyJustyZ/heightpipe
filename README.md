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

Early development. Only the Stage 0 scaffold exists; there is no runnable
code yet.

| Doc | Purpose |
|-----|---------|
| [`AGENTS.md`](AGENTS.md) | Working rules, invariants, architecture, env setup |
| [`docs/STATUS.md`](docs/STATUS.md) | Live snapshot: what's done, the next task, decisions, gotchas |
| [`PLAN.md`](PLAN.md) | Full staged build plan with checkboxes and acceptance criteria |
| [`docs/REFERENCE.md`](docs/REFERENCE.md) | Condensed formulas, formats, reference script map |
| [`docs/STYLE.md`](docs/STYLE.md) | File style, coding conventions, testing, git rules |

## Environment (planned)

```bash
conda create -n heightpipe -c conda-forge python=3.11 gdal numpy pillow pytest
conda activate heightpipe
pip install -e ".[qet1,gui,lidar,dev]"
python -m pytest -q
ruff check src tests
```

GDAL Python bindings (`osgeo`) come from the conda/OSGeo4W environment, not
from pip. See `AGENTS.md` for details and Windows notes.
