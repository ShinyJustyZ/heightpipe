# HeightPipe

Turns raw height data (GeoTIFF/IMG rasters, LiDAR LAS/LAZ, XYZ/ASC/TIN) into
web-mercator elevation tiles and a bounds file for Terra++ / TerraPlusMinus
custom terrain datasets.

- **Default output:** Terrarium RGBA PNG tiles.
- **Opt-in output:** QET1 binary tiles (enabled in settings; requires
  `zstandard` + `numpy`).
- **Never touches `heights.json`** — outputs tiles + `bounds.txt` in the layout
  the Pterodactyl processor already consumes.

```
<out>/<DatasetName>/
  bounds.txt
  <zoom>/<x>/<y>.png   (or .qet1)
```

## Status

Planning phase — see `PLAN.md` (stages) and `AGENTS.md` (working rules).
