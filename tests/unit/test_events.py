"""Tests for CancelToken and progress callbacks."""

import threading

import pytest

from heightpipe.core.errors import CancelledError
from heightpipe.core.events import CancelToken, ProgressCallback, ProgressEvent, emit_progress


def test_cancel_token_starts_uncancelled():
    token = CancelToken()
    assert token.is_cancelled is False
    token.raise_if_cancelled()


def test_cancel_token_cancel_is_sticky():
    token = CancelToken()
    token.cancel()
    token.cancel()
    assert token.is_cancelled is True
    with pytest.raises(CancelledError):
        token.raise_if_cancelled()


def test_cancel_token_is_thread_safe():
    token = CancelToken()
    results: list[bool] = []
    barrier = threading.Barrier(4)

    def worker() -> None:
        barrier.wait()
        token.cancel()
        results.append(token.is_cancelled)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [True, True, True, True]


def test_emit_progress_invokes_callback():
    events: list[ProgressEvent] = []
    callback: ProgressCallback = events.append
    emit_progress(callback, "tile", 3, 10, "working")
    assert events == [ProgressEvent(stage="tile", done=3, total=10, message="working")]


def test_emit_progress_without_callback_is_noop():
    emit_progress(None, "tile", 1, 2)


def test_progress_event_reexported_from_events_and_models():
    from heightpipe.core import models

    assert ProgressEvent is models.ProgressEvent
