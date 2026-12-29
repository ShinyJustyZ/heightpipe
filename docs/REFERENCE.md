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
   all rasters in one source folder must share the same CRS. Projection and
   NoData overrides are written as tiny VRT wrappers (`gdal.Translate` with
   `format="VRT"`, `outputSRS` / `noData`) instead of copying whole rasters;
   only a real flip uses `gdal.Warp` into a compressed tiled GeoTIFF
   (`TILED=YES`, `COMPRESS=DEFLATE`, `BIGTIFF=IF_SAFER`).
3. **Build a VRT** across the source files:
   `gdal.BuildVRT(..., resolution="highest", resampleAlg="bilinear", VRTNodata=nd)`
   where `nd` is the manual NoData value if given, otherwise the first source's
   NoData, otherwise `nan`.
4. **Warp to Web Mercator:** `gdal.Warp(..., dstSRS="EPSG:3857")` as a VRT (or
   a GeoTIFF at the target resolution for repeated tile reads).
5. **Elevation stats:** min = `floor(min)`, max = `ceil(max)` over source bands
   (empty files are ignored). Foot inputs are multiplied by `0.3048`. Existing
   exact GDAL band statistics are reused when present; otherwise raw min/max
   values are cached per source identity (resolved path + size + mtime + applied
   fixes) in `<work>/elevation_stats.json`, so a repeated prepare does not
   re-read every source. Progress and cancellation are checked per file.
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

### G. Tiling state, preflight guard and I/O notes

- **State location:** `tiling_state.json` lives in the work directory
  (`<out>/.heightpipe/<DatasetName>/tiling_state.json` by default, or the
  explicit `--work` folder) — never inside the dataset output folder. The old
  `<dataset>/.heightpipe/tiling_state.json` location is still read as a
  compatibility fallback and migrated to the work directory on the next save.
- **Compact state format:** `empty_tiles` (an unbounded list) is replaced by
  `empty_rows`: `{ "<y>": [[x_start, x_end], ...] }` merged contiguous
  x-ranges per tile row (legacy `empty_tiles` lists are migrated on load).
  `failures` keeps at most the first 50 failure records; `failures_count` /
  `tiles_failed` carries the full count. Full failure details go to the bounded
  side log `tiling_failures.log` (capped at 512 KiB) beside the state file.
  On resume a re-run tile replaces its record and stale failures that now
  succeed are dropped. State is saved only when dirty and at most once per
  second during a run (and in `finally`), without copying the whole lists first.
- **Preflight guard:** before tiling, `pipeline/planning.check_plan_preflight`
  estimates tile count and output size (`ESTIMATED_TILE_BYTES` per format) and
  compares them with `PREFLIGHT_MAX_TILES` and free space on the output volume
  (`PREFLIGHT_DISK_HEADROOM` = 1.1×). Above either threshold the CLI refuses
  (`run` / `tile`) unless `--force` is passed; the GUI asks for confirmation;
  `--dry-run` prints the same estimate without refusing.
- **Durable writes:** `util/atomic.atomic_write_bytes(..., durable=True)` is the
  default (temp file in the destination dir + flush + `fsync` + `os.replace`)
  and is kept for `bounds.txt`, `dataset.json`, settings and state files.
  Regenerable tile files (PNG/QET1) use `durable=False`: still atomic
  temp-file + `os.replace`, but without the per-tile `fsync`; a hard power loss
  may lose the newest tile, which resume can regenerate.
- **Sampler cost at low zoom:** every tile read is one GDAL window read of the
  warped source (`source_3857.vrt`) with the chosen resampling algorithm — at
  low zoom (z0–z10) a single tile window covers a large part of the source
  raster, so a handful of low-zoom tiles can each read a very large window
  even though there are few tiles. Source-window reads always use the source
  raster's own resolution (no on-disk overview pyramid yet); overviews /
  dedicated low-zoom acceleration are Update 2+ candidates. Fully
  out-of-extent tiles are bounds-checked against the warped raster extent
  before allocating 256×256 arrays and skipped by the runner without state or
  progress entries. `GDAL_NUM_THREADS` is `ALL_CPUS` with a 512 MB cache in the
  main process; each tiling worker process scales down to
  `GDAL_NUM_THREADS=1` and a 64 MB cache.
- **Verify report detail:** independent of verify mode (`full`/`fast`/`skip`),
  `verify_detail` is `issues` (default: aggregate counters + capped issue lists,
  no per-tile OK records), `sample` (first 100 OK records) or `full` (every
  record). `VerifyReport.to_dict()` omits per-tile records unless
  `include_tiles=True`; `summary_dict()` is aggregate-only and used by the GUI.

### H. Prepare work directory, resume reuse and LiDAR notes

- **Work directory:** `dem/` holds `org_source.vrt`, `source_3857.vrt`,
  `fixed/` (tiny projection/NoData VRT wrappers or flipped GeoTIFFs) and
  `lidar/` DEM rasters. `dataset.json` holds the full `PrepareResult` plus a
  `resume_signature`: resolved source folder, SHA-1 fingerprint of source paths
  + sizes + mtimes, EPSG/NoData/feet overrides, requested zoom and LiDAR
  options. `elevation_stats.json` is the persistent raw min/max cache.
- **Resume reuse:** `run --resume` loads `dataset.json` when the signature
  matches the current request and `org_source.vrt` + `source_3857.vrt` exist;
  then it skips prepare completely. Any changed source file, override, zoom or
  LiDAR option — or a legacy `dataset.json` without `resume_signature` —
  triggers a fresh prepare. Tiling resume is independent: it validates existing
  tiles and state as described in section G.
- **LiDAR memory guard:** the dense accumulator needs 8 bytes/cell for
  `cell_stat=min` and 16 bytes/cell for `avg`. Before allocating, `width ×
  height` is multiplied by that cost and compared with
  `LIDAR_MAX_GRID_MEMORY_BYTES` (512 MiB); larger requests raise a `LidarError`
  with the required coarser `--lidar-grid-step` and a suggestion to split the
  file. `grid_from_accumulator` / nearest filling avoid extra full-size copies.
- **LiDAR tuning sample:** `read_sample` streams chunks into a deterministic
  reservoir keyed by fixed-seed random priorities, keeping at most
  `max_points` points (default 2,000,000) in memory. `run_tuning` accepts an
  already loaded sample, and the tuning stage passes its sample so the file is
  read once per tuning run.
- **External GeoTIFF summaries:** `describe_geotiff` and `read_geotiff_grid`
  read metadata plus bounded windows of about 1 Mi (`_BLOCK_TARGET_PIXELS`)
  pixels at a time for shape, valid count and value range; the whole grid is
  never loaded just to summarize it.
