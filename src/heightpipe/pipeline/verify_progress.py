"""Progress and cancellation helper for verify_dataset (throttled per-tile events)."""

from __future__ import annotations

from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress

STAGE = "verify"


class VerifyProgress:
    """Throttled 'verify' progress events plus cooperative cancellation checks."""

    def __init__(
        self,
        progress: ProgressCallback | None = None,
        cancel_token: CancelToken | None = None,
    ) -> None:
        self._progress = progress
        self._cancel = cancel_token
        self._total = 1
        self._step = 1

    def start(self, total: int, message: str) -> None:
        """Begin a phase covering total items and emit the starting event."""
        self._total = max(1, int(total))
        self._step = max(1, self._total // 200)
        self._emit(0, message)

    def check_cancelled(self) -> None:
        """Raise CancelledError when cancellation was requested."""
        if self._cancel is not None:
            self._cancel.raise_if_cancelled()

    def tile(self, done: int, message: str) -> None:
        """Emit an event when done hits a throttled step (or is the final item)."""
        if done % self._step == 0 or done >= self._total:
            self._emit(done, message)

    def finish(self, message: str) -> None:
        """Emit the final 100% event for the current phase."""
        self._emit(self._total, message)

    def _emit(self, done: int, message: str) -> None:
        self.check_cancelled()
        emit_progress(self._progress, STAGE, done, self._total, message)


__all__ = ["STAGE", "VerifyProgress"]
