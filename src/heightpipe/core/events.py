"""Progress callback plumbing and cooperative cancellation for worker work."""

from __future__ import annotations

import threading
from collections.abc import Callable

from heightpipe.core.errors import CancelledError
from heightpipe.core.models import ProgressEvent

ProgressCallback = Callable[[ProgressEvent], None]


class CancelToken:
    """Thread-safe cancellation flag shared between callers and workers."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        """Request cancellation; safe to call from any thread."""
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        """Whether cancellation has been requested."""
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        """Raise CancelledError when cancellation was requested."""
        if self._event.is_set():
            raise CancelledError("operation cancelled")


def emit_progress(
    callback: ProgressCallback | None, stage: str, done: int, total: int, message: str = ""
) -> None:
    """Invoke a progress callback if one was supplied."""
    if callback is not None:
        callback(ProgressEvent(stage=stage, done=done, total=total, message=message))


__all__ = ["CancelToken", "ProgressCallback", "ProgressEvent", "emit_progress"]
