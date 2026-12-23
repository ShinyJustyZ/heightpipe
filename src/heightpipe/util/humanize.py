"""Human-readable formatting for byte sizes, durations and ETAs."""

from __future__ import annotations

_BYTE_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def format_bytes(num_bytes: float | int) -> str:
    """Format a byte count with binary (1024) units, e.g. '1.50 MB'."""
    value = float(num_bytes)
    sign = "-" if value < 0 else ""
    value = abs(value)
    unit_index = 0
    while value >= 1024.0 and unit_index < len(_BYTE_UNITS) - 1:
        value /= 1024.0
        unit_index += 1
    if unit_index == 0:
        return f"{sign}{int(value)} B"
    return f"{sign}{value:.2f} {_BYTE_UNITS[unit_index]}"


def format_duration(seconds: float) -> str:
    """Format a duration in seconds as '2h 03m 04s', '3m 04s', '12.3s' or '0.25s'."""
    value = max(0.0, float(seconds))
    if value < 1.0:
        return f"{value:.2f}s"
    if value < 60.0:
        return f"{value:.1f}s"
    total = int(round(value))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    return f"{minutes}m {secs:02d}s"


def format_eta(done: int, total: int, elapsed_s: float) -> str:
    """Estimate remaining time from done/total and elapsed seconds; '--' if unknown."""
    if done <= 0 or total <= 0 or elapsed_s <= 0.0:
        return "--"
    remaining = max(0, total - done)
    if remaining == 0:
        return "0s"
    rate = done / elapsed_s
    return format_duration(remaining / rate)
