# REFERENCE — condensed technical notes

Everything an agent needs to implement stages without re-reading the whole
reference folder. Source files are listed at the end.

## 1. What the pipeline does (reference docs)

### A. Raster / DEM inputs (`.tif`, `.tiff`, `.img`)

1. **Inspect** each file with GDAL: CRS present? pixel size (if N-S resolution
   is positive the image is vertically flipped → warp a corrected copy; do not
   overwrite the user's source), NoData defined?, band count, size.
2. **Fix metadata on working copies** if needed: set EPSG
   (`set_projection.py`), set NoData (`set_no_data_recursive.py`), fix flip.
   All rasters in one source folder must share the same CRS.
3. **VRT:** `gdal.BuildVRT(org_vrt, files, resolution="highest",
   resampleAlg="bilinear", VRTNodata=nd)` where `nd` = manual value if given,
   else first source's NoData, else `'nan'`.
4. **Warp to web mercator:** `gdal.Warp(vrt, org_vrt, dstSRS="EPSG:3857")`
   (output is a VRT in the reference; a GTiff at target resolution also works
   and may be faster for repeated tile reads).
5. **Stats:** min = `floor(min)`, max = `ceil(max)` over source bands
   (ignore empty files). If heights are in feet, multiply by 0.3048.
6. **Bounds:** from the warped raster's `gdal.Info(json)` `wgs84Extent`
   (EPSG:4326): `minX, minZ` (lower-left), `maxX, maxZ` (upper-right).

### B. Zoom and tile grid (Web Mercator / XYZ)

- Half circumference: `HALF = 20037508.3427892439067364` m.
- Tile span at zoom `z`: `span = 2 * HALF / 2**z` (metres in EPSG:3857).
- Ground resolution at zoom `z`, latitude `lat`:
  `res ≈ 156543.03392 * cos(radians(lat)) / 2**z` m/px.
  Choose the zoom whose resolution is closest to the DEM resolution.
- Tile indices: `x = floor((mx + HALF) / span)`,
  `y = floor((HALF - my) / span)` (y grows southward).
  Tile bounds in mercator: `minx = -HALF + x*span`, `maxy = HALF - y*span`.
- Reference tiler iterates tiles covering the raster extent; each tile maps
  to a 1024×1024 query window from the source, downscaled to 256×256 with the
  chosen resampling algorithm (`near` default, "most accurate colors").
- Skip tiles whose alpha/valid mask is entirely NoData.
- Output names: `<out>/<DatasetName>/<zoom>/<x>/<y>.png` (or `.qet1` when
  advanced QET1 is explicitly enabled).

### C. Terrarium PNG encoding (default format)

For elevation `e` in metres and NoData mask `nd`:

```
v = (e + 32768) * 256
R = floor(v / 65536)
G = floor(v / 256) % 256
B = floor(v) % 256
A = 0 where nd else 255
```

Decode: `e = ((R << 16) + (G << 8) + B - 0x800000) / 256.0`; `A == 0` = NoData.
Output is a 256×256 RGBA PNG. (Reference `ColorRamp` builds a LUT per 1/256 m
and runs `gdal.DEMProcessing color-relief`; we compute the formula directly
with numpy per tile — same result, no LUT, avoids the Linux alpha-LUT bug.)

### D. QET1 format (advanced, opt-in; custom loader required)

QET1 is not read natively by official TerraPlusMinus/TerraPlusPlus builds: it
needs a custom loader, and Shiny's custom T+- builds bundle one. In the GUI it
is hidden by default and only appears after **Settings → Show advanced QET1
format**; Terrarium PNG is the default/interoperable format. The CLI still
accepts `--format qet1` explicitly.

All multi-byte ints little-endian.

| Offset | Size | Type | Field |
|--------|------|------|-------|
| 0 | 4 | char[4] | Magic `QET1` (`0x51 0x45 0x54 0x31`) |
| 4 | 1 | uint8 | Version = 1 |
| 5 | 1 | uint8 | Flags: bit0 = nodata mask present; bits 1–7 must be 0 |
| 6 | 2 | uint16 | Resolution (256) |
| 8 | 2 | uint16 | Scale (precision = 1/scale m; 4 → 0.25 m) |
| 10 | 4 | int32 | Only if flag bit0: nodata count |
| 14 | ceil(res²/8) | bytes | Only if flag bit0: bitmask LSB-first, row-major, 1 = nodata (8192 bytes at 256²) |
| after | to EOF | bytes | Zstandard payload |

Payload: zstd-compressed int16 LE grid, row-major, `res² * 2` bytes
decompressed (131,072 at 256²). Delta encoding per row: col 0 = absolute
int16, cols 1..255 = `q[col] - q[col-1]` (int16 wraps).
Encode: `q = floor(elev * scale)` int32; valid pixels with `|q| > 32767` →
reject tile (overflow); NoData pixels → `-32768` sentinel + bitmask; set flag.
Decode: parse header → mask → `zstd.decompress` → `<i2` shape `(res, res)` →
`np.cumsum(..., axis=1).astype(np.int32).astype(np.int16)` → `/ scale`;
masked samples = NaN in Java.

Scale table (`±32767/scale` m): 1 → ±32767 m, 2 → ±16383.5 m,
**4 → ±8191.75 m (production default)**, 10 → ±3276.7 m, 100 → ±327.67 m.
QET1 heights configs should use `"parse_qet1": {}` and `"blend": "LINEAR"`
(we do not write configs; noted for context).

### E. `bounds.txt` (our output contract)

Single line, comma-separated `key: value`:

```
minX: 11.8034369, minZ: 57.7019627, maxX: 12.1464922, maxZ: 57.7996757
```

Keys required: `minX`, `maxX`, `minZ`, `maxZ` (WGS84, `minZ < maxZ`,
`-180..180` lon, `-90..90` lat). The Pterodactyl processor reads the only
`.txt` in the dataset folder and parses `key: value` pairs split by commas.

### F. LiDAR (only if input is `.las/.laz`)

- **Classified (our case):** read with `laspy`; list classification codes and
  counts; user picks ground code(s) (ASPRS ground = 2, or range); filter
  points; rasterize to GeoTIFF (grid step = resolution, e.g. 1 m, cell value
  = min z or average z of ground points, empty cells interpolated/NoData).
- **Reference CloudCompare CLI (headless, already subprocess):**
  - rasterize all points:
    `"CloudCompare" -SILENT -O -GLOBAL_SHIFT AUTO "<file>" -RASTERIZE -GRID_STEP 1 -VERT_DIR 2 -PROJ MIN -SF_PROJ AVG -EMPTY_FILL INTERP -OUTPUT_RASTER_Z`
  - with ground filter (QCSF plugin):
    `... -CSF -SCENES SLOPE -CLOTH_RESOLUTION 0.5 -CLASS_THRESHOLD 0.5 -RASTERIZE ...`
  - classified scalar field filter:
    `... -AUTO_SAVE OFF -SET_ACTIVE_SF <idx> -FILTER_SF <min> <max> -RASTERIZE ...`
  Output raster has NoData set to `-32768` if missing. In our tool the
  classified path uses `laspy` directly instead of the scalar-field index.
- **Unclassified (optional, best-effort):** PDAL `filters.csf` + `writers.gdal`
  or CloudCompare QCSF if installed; graceful "engine not installed" error.
- **TIN / XYZ / ASC:** XYZ rows `x y z` → CSV → OGR VRT → `gdal.Grid`
  (`invdist:power=2.0:smoothing=0.0`, width/height set, outputSRS = source
  EPSG). Raster XYZ/ASC → `gdal.Translate(format="GTiff", resampleAlg="cubic",
  outputSRS=source_epsg)`.

## 2. Sample data in the workspace

- `../test_input/gotfixdone/` — `New Text Document.txt` (bounds, same format
  as our `bounds.txt`) + `16/<x>/<y>.png` (1974 tiles, ~151 MB).
- `../test_input/KuopioDone/` — same layout, 9979 tiles.
- `../test_input/PipoloDone/` — same layout, 1081 tiles.
- `../test_run/heightdata/<Country>/<Name>/16/<x>/<y>.qet1` — example QET1
  outputs; `../test_run/heights.json` — example config (UTF-8 BOM; never
  written by us); `../test_run/processor.log` — shows expected behavior.
- `../Heightdata docs official/scripts/` — reference QGIS scripts.
- `../proprietary/qet1_processor/qet1_codec.py` — reference QET1 codec.
- `../sample_provider_dataset_tiff/` — real provider DTM GeoTIFFs for the
  real-data smoke test: `dtm1/data/dtm1_33_122_108.tif` and
  `dtm1_33_122_109.tif` (15010×15010 each, Float32, 1 m pixels, EPSG:25833,
  NoData `-32767`, extent 230425..245435 E / 6546000..6576000 N, elevation
  -0.68..121.16 m, ~0.84 GB). Expected output: bounds WGS84 `minX 10.2727822,
  minZ 58.9683846, maxX 10.5699216, maxZ 59.2462658`, suggested zoom 16,
  5500 planned tiles, 4703 non-empty PNGs + 797 empty skipped, verify OK.
  See `AGENTS.md` → "Real-data smoke test"; keep outputs in git-ignored
  `out/` and never modify the source folder.

## 3. Reference script map

| Script | Purpose | Reusable idea |
|--------|---------|---------------|
| `create_dataset.py` | full raster→PNG tiling + heightsTemplate | VRT/warp/stats/tile range/PNG writing |
| `create_heights_config.py` | bounds + heights config without tiling | bounds calculation |
| `create_dataset_vsizip.py` | same from a zip via `/vsizip/` | optional zip input |
| `export_dem.py` | LiDAR → DEM via CloudCompare | subprocess command lines |
| `export_dem_classification.py` | classified LiDAR → DEM via CloudCompare | `-SET_ACTIVE_SF`/`-FILTER_SF` |
| `convert_dem.py` | XYZ/ASC → GeoTIFF | `gdal.Translate` options |
| `convert_TIN_to_raster.py` | TIN XYZ → raster | OGR VRT + `gdal.Grid` |
| `set_projection.py`, `set_no_data_recursive.py` | metadata fixes | GDAL update mode |
| `loadraster_folder.py` | QGIS-only rendering | superseded by direct numpy encoding |
