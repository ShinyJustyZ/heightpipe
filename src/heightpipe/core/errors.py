"""Exception hierarchy for HeightPipe; every custom error derives from HeightPipeError."""


class HeightPipeError(Exception):
    """Base class for all HeightPipe-specific errors."""


class ConfigError(HeightPipeError):
    """Invalid or unreadable settings/config file."""


class GeoError(HeightPipeError):
    """Raster/geometry inspection, projection or warping failure."""


class MissingCRSError(GeoError):
    """A raster has no coordinate reference system defined."""


class NoDataError(GeoError):
    """NoData value is missing or could not be applied."""


class FormatError(HeightPipeError):
    """Tile encode/decode/validation failure."""


class TilingError(HeightPipeError):
    """Tile grid planning or tiling execution failure."""


class VerificationError(HeightPipeError):
    """Output verification could not run or reported a fatal contract problem."""


class FormatUnavailableError(FormatError):
    """Optional format dependency (e.g. zstandard for QET1) is not installed."""


class TileOverflowError(FormatError):
    """Elevation does not fit the target tile format's numeric range."""


class LidarError(HeightPipeError):
    """LiDAR discovery/rasterization failure."""


class ExternalToolError(LidarError):
    """An optional external binary (CloudCompare/PDAL) failed or is missing."""


class CancelledError(HeightPipeError):
    """Operation was cancelled through a CancelToken."""
