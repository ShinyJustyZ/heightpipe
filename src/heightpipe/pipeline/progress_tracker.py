"""Weighted progress accumulator for multi-phase pipeline stages."""

from __future__ import annotations

from heightpipe.core.events import CancelToken, ProgressCallback, emit_progress


class WeightedProgress:
    """Monotonic done/total progress across several sub-phases of one stage."""

    def __init__(
        self,
        progress: ProgressCallback | None,
        cancel_token: CancelToken | None,
        stage: str,
        total_units: int,
    ) -> None:
        self._progress = progress
        self._cancel = cancel_token
        self._stage = stage
        self._total = max(1, int(total_units))
        self._done = 0

    @property
    def done(self) -> int:
        return self._done

    @property
    def total(self) -> int:
        return self._total

    def _check_cancel(self) -> None:
        if self._cancel is not None:
            self._cancel.raise_if_cancelled()

    def emit(self, message: str, *, done: int | None = None) -> None:
        self._check_cancel()
        if done is not None:
            self._done = max(self._done, min(self._total, max(0, int(done))))
        emit_progress(self._progress, self._stage, self._done, self._total, message)

    def set_done(self, done: int, message: str) -> None:
        self.emit(message, done=done)

    def advance(self, units: int = 1, message: str = "") -> None:
        self.emit(message, done=self._done + max(0, int(units)))


__all__ = ["WeightedProgress"]
