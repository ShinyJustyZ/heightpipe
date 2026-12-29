"""Shared numeric constants and default settings values for HeightPipe."""

HALF_CIRCUMFERENCE = 20037508.3427892439067364
EARTH_HALF_CIRCUMFERENCE = HALF_CIRCUMFERENCE
WEB_MERCATOR_EPSG = 3857
WGS84_EPSG = 4326
MAX_MERCATOR_LAT = 85.0511287798066
METERS_PER_DEGREE_EQUATOR = 111319.49079327358

ZOOM_RESOLUTION_BASE = 156543.03392
FEET_TO_METERS = 0.3048

DEFAULT_OUTPUT_FORMAT = "png"
DEFAULT_SHOW_ADVANCED_QET1 = False
DEFAULT_QET1_SCALE = 4
DEFAULT_ZSTD_LEVEL = 3
DEFAULT_RESAMPLING = "near"
DEFAULT_RESOLUTION = 256
DEFAULT_ZOOM = 15

QET1_NODATA_SENTINEL = -32768
QET1_MAX_ABS = 32767
ZSTD_LEVEL_MIN = 1
ZSTD_LEVEL_MAX = 22

RASTER_EXTENSIONS = (".tif", ".tiff", ".img")
ALLOWED_RESAMPLING = ("near", "bilinear", "cubic", "lanczos", "average")
ALLOWED_OUTPUT_FORMATS = ("png", "qet1")

# Post-run verification mode: full = decode + bounds/layout + source sampling,
# fast = decode + bounds/layout only, skip = no automatic verification.
VERIFY_FULL = "full"
VERIFY_FAST = "fast"
VERIFY_SKIP = "skip"
ALLOWED_VERIFY_MODES = (VERIFY_FULL, VERIFY_FAST, VERIFY_SKIP)
DEFAULT_VERIFY_MODE = VERIFY_FULL

# Verify report detail: issues = aggregates + capped issue records only (default),
# sample = issues + a capped deterministic sample of OK tile records, full = every record.
VERIFY_DETAIL_ISSUES = "issues"
VERIFY_DETAIL_SAMPLE = "sample"
VERIFY_DETAIL_FULL = "full"
ALLOWED_VERIFY_DETAILS = (VERIFY_DETAIL_ISSUES, VERIFY_DETAIL_SAMPLE, VERIFY_DETAIL_FULL)
DEFAULT_VERIFY_DETAIL = VERIFY_DETAIL_ISSUES
VERIFY_MAX_REPORT_ITEMS = 50
VERIFY_MAX_TILE_RECORDS = 200
VERIFY_OK_SAMPLE_RECORDS = 100
VERIFY_PARALLEL_MIN_TILES = 32

# Optional online basemap layer in the GUI map views (falls back to a plain grid offline).
DEFAULT_BASEMAP_ENABLED = True
DEFAULT_BASEMAP_OPACITY = 0.65
DEFAULT_TILE_OPACITY = 0.75
BASEMAP_URL_TEMPLATE = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
BASEMAP_ATTRIBUTION = "© OpenStreetMap contributors"
BASEMAP_ATTRIBUTION_URL = "https://www.openstreetmap.org/copyright"
BASEMAP_ISSUE_URL = "https://www.openstreetmap.org/fixthemap"
BASEMAP_DEFAULT_TTL_SECONDS = 7 * 24 * 60 * 60
BASEMAP_MAX_ZOOM = 19
DEFAULT_ZSTD_HINT = (
    "zstd level 1–22 (default 3) only controls compression: lower = faster tiling and larger "
    "QET1 files, higher = smaller files but slower. Tile precision is unchanged; 1–5 = fast, "
    "3 = balanced default, 9–12 = smaller, 13+ = slow."
)

LIDAR_EXTENSIONS = (".las", ".laz")
DEFAULT_LIDAR_GRID_STEP = 1.0
DEFAULT_LIDAR_NODATA = -32768.0
DEFAULT_LIDAR_CELL_STAT = "min"
DEFAULT_LIDAR_EMPTY_FILL = "nodata"
DEFAULT_LIDAR_FILL_ITERATIONS = 2
DEFAULT_ASPRS_GROUND_CODE = 2
DEFAULT_CSF_SCENE = "SLOPE"
DEFAULT_CSF_CLOTH_RESOLUTION = 0.5
DEFAULT_CSF_CLASS_THRESHOLD = 0.5
DEFAULT_LIDAR_ENGINE = "laspy"
# Memory guard for the in-memory LiDAR grid accumulator (min = 8 B/cell, avg = 16 B/cell).
LIDAR_MAX_GRID_MEMORY_BYTES = 512 * 1024 * 1024

# Rough per-tile size heuristics for the GUI size estimate before tiling.
ESTIMATED_TILE_BYTES = {"png": 28000, "qet1": 9000}

# Preflight guard: refuse/confirm huge plans or plans larger than free output disk space.
PREFLIGHT_MAX_TILES = 250_000
PREFLIGHT_DISK_HEADROOM = 1.1
PREFLIGHT_MIN_FREE_BYTES = 50 * 1024 * 1024

APP_NAME = "heightpipe"
