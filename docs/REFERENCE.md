# Technical reference

Condensed notes on the HeightPipe pipeline, output formats and terrain maths.
For user-facing usage see the [README](../README.md).

## 1. Pipeline

### A. Raster / DEM inputs (`.tif`, `.tiff`, `.img`)

1. **Inspect** every raster with GDAL: is a CRS present, pixel size (a positive
   N-S resolution means the image is vertically flipped), NoData defined?, band
   count, size and extent.
2. **Fix metadata on working copies** when needed: assign an EPSG, set or
   override NoData, repair a vertical flip. Source files are never modified and
   all rasters in one source folder must share the same CRS.
3. **Build a VRT** across the source files:
   `gdal.BuildVRT(..., resolution="highest", resampleAlg="bilinear", VRTNodata=nd)`
   where `nd` is the manual NoData value if given, otherwise the first source's
   NoData, otherwise `nan`.
4. **Warp to Web Mercator:** `gdal.Warp(..., dstSRS="EPSG:3857")` as a VRT (or
   a GeoTIFF at the target resolution for repeated tile reads).
5. **Elevation stats:** min = `floor(min)`, max = `ceil(max)` over source bands
   (empty files are ignored). Foot inputs are multiplied by `0.3048`.
6. **Bounds:** taken from the warped raster's WGS84 extent (`EPSG:4326`):
   `minX, minZ` (lower-left), `maxX, maxZ` (upper-right).

### B. Zoom and tile grid (Web Mercator / XYZ)

- Half circumference: `HALF = 20037508.3427892439067364` m.
- Tile span at zoom `z`: `span = 2 * HALF / 2**z` metres in EPSG:3857.
- Ground resolution at zoom `z`, latitude `lat`:
  `res ≈ 156543.03392 * cos(radians(lat)) / 2**z` m/px.
  The suggested zoom is the one whose resolution is closest to the DEM
  resolution.
- Tile indices: `x = floor((mx + HALF) / span)`,
  `y = floor((HALF - my) / span)` (y grows southward).
  Tile bounds in Mercator: `minx = -HALF + x*span`, `maxy = HALF - y*span`.
- Each output tile is a 256×256 window read from the warped source with the
  chosen resampling algorithm (`near` default).
- Tiles whose valid mask is entirely NoData are skipped.
- Output names: `<out>/<DatasetName>/<zoom>/<x>/<y>.png` (or `.qet1` when QET1
  output is selected).
- `bounds.txt` uses the same `minX, minZ, maxX, maxZ` ordering as WGS84 bounds.

### C. Terrarium PNG encoding (default format)

For elevation `e` in metres and NoData mask `nd`:

```
v = (e + 32768) * 256
R = floor(v / 65536)
G = floor(v / 256) % 256
B = floor(v) % 256
A = 0 where nd else 255
```

Decode: `e = ((R << 16) + (G << 8) + B - 0x800000) / 256.0`; `A == 0` means
NoData. Output is a 256×256 RGBA PNG. The formula is applied directly per tile
with numpy — no colour LUT and no GDAL colour-relief pass.

### D. QET1 format (advanced, opt-in; custom loader required)

QET1 is not read natively by official TerraPlusMinus / TerraPlusPlus builds: it
requires a custom loader in the client (for example custom TerraPlusMinus builds
that bundle one). In the GUI it is hidden by default and only appears after
**Settings → Advanced formats → Show advanced QET1 format**; Terrarium PNG is
the default, interoperable format. The CLI always accepts `--format qet1`.

All multi-byte integers are little-endian.

| Offset | Size | Type | Field |
|--------|------|------|-------|
| 0 | 4 | char[4] | Magic `QET1` (`0x51 0x45 0x54 0x31`) |
| 4 | 1 | uint8 | Version = 1 |
| 5 | 1 | uint8 | Flags: bit 0 = NoData mask present; bits 1–7 must be 0 |
| 6 | 2 | uint16 | Resolution (256) |
| 8 | 2 | uint16 | Scale (precision = 1/scale m; 4 → 0.25 m) |
| 10 | 4 | int32 | Only if flag bit 0: NoData count |
| 14 | ceil(res²/8) | bytes | Only if flag bit 0: bitmask, row-major, 1 = NoData (8192 bytes at 256²) |
| after | to EOF | bytes | Zstandard payload |

Payload: zstd-compressed int16 LE grid, row-major, `res² * 2` bytes
decompressed (131,072 at 256²). Delta encoding per row: column 0 is the absolute
int16 value, columns 1..255 are `q[col] - q[col-1]` as wrapping int16.

Encode: `q = floor(elev * scale)` in int32; any valid pixel with `|q| > 32767`
rejects the tile (overflow); NoData pixels use the `-32768` sentinel and set
their bit in the mask. Decode: parse header → mask → `zstd.decompress` →
`<i2` shaped `(res, res)` → `np.cumsum(..., axis=1)` in int32 → cast to int16
→ divide by `scale`; masked samples become NaN.

Scale table (±32767/scale m): 1 → ±32767 m, 2 → ±16383.5 m,
**4 → ±8191.75 m (default)**, 10 → ±3276.7 m, 100 → ±327.67 m.

### E. `bounds.txt`

Single line, comma-separated `key: value` pairs:

```
minX: 11.8034369, minZ: 57.7019627, maxX: 12.1464922, maxZ: 57.7996757
```

Required keys: `minX`, `maxX`, `minZ`, `maxZ` (WGS84, `minZ < maxZ`,
longitude in `-180..180`, latitude in `-90..90`). Terra++ / TerraPlusMinus
dataset folders contain one bounds `.txt` plus a numeric zoom folder with
`<x>/<y>.<ext>` tiles.

### F. LiDAR (`.las` / `.laz`)

- **Classified clouds:** read with `laspy`; list classification codes and
  counts; pick ground codes (ASPRS ground = 2, or a custom range); filter
  points and rasterise to a GeoTIFF grid step (cell value = minimum or average
  z of ground points; empty cells filled or NoData) that feeds the raster
  pipeline above.
- **Unclassified clouds (optional):** cloth simulation filtering via
  CloudCompare's QCSF plugin or PDAL's `filters.csf`; a missing engine gives a
  readable "not installed" error with an install hint.
- Example CloudCompare headless commands:

  ```text
  CloudCompare -SILENT -O -GLOBAL_SHIFT AUTO <file> -RASTERIZE -GRID_STEP 1 \
    -VERT_DIR 2 -PROJ MIN -SF_PROJ AVG -EMPTY_FILL INTERP -OUTPUT_RASTER_Z

  CloudCompare -SILENT -O -GLOBAL_SHIFT AUTO <file> -CSF -SCENES SLOPE \
    -CLOTH_RESOLUTION 0.5 -CLASS_THRESHOLD 0.5 -RASTERIZE ...
  ```

- **XYZ / ASC / TIN (not yet implemented):** a planned path is XYZ rows
  `x y z` → CSV → OGR VRT → `gdal.Grid` (`invdist:power=2.0:smoothing=0.0`,
  explicit width/height and source SRS), or `gdal.Translate(format="GTiff",
  resampleAlg="cubic", outputSRS=source_epsg)` for rasterised XYZ/ASC.
