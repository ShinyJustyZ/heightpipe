"""Background map-model loader: builds preview models off the GUI thread, latest wins."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Signal

from heightpipe.core.errors import CancelledError, HeightPipeError
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.gui.workers import TaskController, WorkerOutcome
from heightpipe.pipeline.preview_stage import build_preview_model
from heightpipe.tiling.plan import TilePlan


def preview_model_task(
    dataset_dir: Path,
    plan: TilePlan,
    format_name: str,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> WorkerOutcome:
    """Build a preview map model in a worker; returns WorkerOutcome (never raises)."""
    try:
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
        model = build_preview_model(dataset_dir, plan, format_name, cancel_token=cancel_token)
        if cancel_token is not None:
            cancel_token.raise_if_cancelled()
    except CancelledError:
        return WorkerOutcome(kind="preview", ok=False, cancelled=True, error="cancelled")
    except (HeightPipeError, OSError, ValueError) as exc:
        return WorkerOutcome(kind="preview", ok=False, error=str(exc))
    return WorkerOutcome(kind="preview", ok=True, payload={"model": model})


class MapModelLoader(QObject):
    """Runs preview model builds in a worker thread; only the latest request is delivered."""

    model_ready = Signal(object)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._controller = TaskController(self)
        self._controller.finished.connect(self._on_finished)
        self._request_id = 0
        self._active_id = 0
        self._pending: tuple[Path, TilePlan, str, int] | None = None

    @property
    def is_running(self) -> bool:
        return self._controller.is_running

    def request(self, dataset_dir: Path | str, plan: TilePlan, format_name: str) -> int:
        """Queue the latest map build; cancels/replaces any in-flight build."""
        self._request_id += 1
        request = (Path(dataset_dir), plan, str(format_name), self._request_id)
        if self._controller.is_running:
            self._pending = request
            self._controller.cancel()
            return self._request_id
        self._start(request)
        return self._request_id

    def cancel_clear(self) -> None:
        """Drop pending/visible requests and ask the running worker to stop."""
        self._request_id += 1
        self._pending = None
        if self._controller.is_running:
            self._controller.cancel()

    def _start(self, request: tuple[Path, TilePlan, str, int]) -> None:
        dataset_dir, plan, format_name, request_id = request
        self._active_id = request_id
        self._controller.start(
            lambda progress, cancel: preview_model_task(
                dataset_dir, plan, format_name, progress=progress, cancel_token=cancel
            ),
            "preview",
        )

    def _on_finished(self, outcome: WorkerOutcome) -> None:
        active_id = self._active_id
        if self._pending is not None:
            pending = self._pending
            self._pending = None
            self._start(pending)
            return
        if outcome.cancelled or active_id != self._request_id:
            return
        if outcome.ok:
            self.model_ready.emit(outcome.payload.get("model"))
        else:
            self.failed.emit(outcome.error or "map build failed")

    def shutdown(self, timeout_ms: int = 10000) -> None:
        """Cancel and join the worker thread (window close only)."""
        self.cancel_clear()
        if self._controller.is_running:
            self._controller.wait(timeout_ms)


__all__ = ["MapModelLoader", "preview_model_task"]
