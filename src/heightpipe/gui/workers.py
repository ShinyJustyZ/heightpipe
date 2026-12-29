"""Qt-to-core bridge: request payloads, task functions and a QThread TaskController."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from heightpipe.config.settings import Settings
from heightpipe.core.errors import CancelledError, HeightPipeError
from heightpipe.core.events import CancelToken, ProgressCallback
from heightpipe.core.models import ProgressEvent
from heightpipe.lidar.options import LidarOptions
from heightpipe.pipeline.inspect_stage import inspect_inputs
from heightpipe.pipeline.orchestrator import default_work_dir, run_pipeline
from heightpipe.pipeline.prepare_stage import PrepareResult, prepare_dataset
from heightpipe.util.humanize import format_eta

logger = logging.getLogger(__name__)

STAGE_LABELS = {
    "inspect": "Inspect",
    "prepare": "Prepare",
    "lidar": "LiDAR",
    "tile": "Tiling",
    "run": "Run",
    "tuning": "Tuning",
    "verify": "Verify",
}

try:  # PySide6 is optional for non-GUI tests of the pure payload helpers
    from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot

    QT_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only without PySide6
    QT_AVAILABLE = False


@dataclass(frozen=True)
class PrepareRequest:
    """Inputs for one background prepare job."""

    source_dir: Path
    work_dir: Path
    name: str
    epsg: int | None = None
    nodata_value: float | None = None
    feet_to_metres: bool = False
    zoom: int | None = None
    lidar_options: LidarOptions | None = None

    def to_payload(self) -> dict[str, Any]:
        return {
            "kind": "prepare",
            "source_dir": str(self.source_dir),
            "work_dir": str(self.work_dir),
            "name": self.name,
            "epsg": self.epsg,
            "nodata_value": self.nodata_value,
            "feet_to_metres": self.feet_to_metres,
            "zoom": self.zoom,
            "lidar_options": self.lidar_options.to_dict() if self.lidar_options else None,
        }

    @classmethod
    def from_payload(cls, data: dict[str, Any]) -> PrepareRequest:
        lidar = data.get("lidar_options")
        return cls(
            source_dir=Path(data["source_dir"]),
            work_dir=Path(data["work_dir"]),
            name=str(data["name"]),
            epsg=int(data["epsg"]) if data.get("epsg") is not None else None,
            nodata_value=(
                float(data["nodata_value"]) if data.get("nodata_value") is not None else None
            ),
            feet_to_metres=bool(data.get("feet_to_metres", False)),
            zoom=int(data["zoom"]) if data.get("zoom") is not None else None,
            lidar_options=LidarOptions.from_dict(dict(lidar)) if lidar else None,
        )


@dataclass(frozen=True)
class RunRequest:
    """Inputs for one background prepare -> tile -> bounds -> verify job."""

    source_dir: Path
    out_root: Path
    work_dir: Path | None
    name: str
    settings: Settings
    epsg: int | None = None
    nodata_value: float | None = None
    feet_to_metres: bool = False
    zoom: int | None = None
    lidar_options: LidarOptions | None = None
    resume: bool = False
    dry_run: bool = False
    force: bool = False

    def resolved_work_dir(self) -> Path:
        if self.work_dir is not None:
            return self.work_dir
        return default_work_dir(self.out_root, self.source_dir, self.name)

    def prepare_request(self) -> PrepareRequest:
        return PrepareRequest(
            source_dir=self.source_dir,
            work_dir=self.resolved_work_dir(),
            name=self.name,
            epsg=self.epsg,
            nodata_value=self.nodata_value,
            feet_to_metres=self.feet_to_metres,
            zoom=self.zoom,
            lidar_options=self.lidar_options,
        )

    def with_resume(self, resume: bool) -> RunRequest:
        return replace(self, resume=bool(resume))

    def to_payload(self) -> dict[str, Any]:
        return {
            "kind": "run",
            "source_dir": str(self.source_dir),
            "out_root": str(self.out_root),
            "work_dir": str(self.work_dir) if self.work_dir is not None else None,
            "name": self.name,
            "settings": self.settings.to_dict(),
            "epsg": self.epsg,
            "nodata_value": self.nodata_value,
            "feet_to_metres": self.feet_to_metres,
            "zoom": self.zoom,
            "lidar_options": self.lidar_options.to_dict() if self.lidar_options else None,
            "resume": self.resume,
            "dry_run": self.dry_run,
            "force": self.force,
        }

    @classmethod
    def from_payload(cls, data: dict[str, Any]) -> RunRequest:
        lidar = data.get("lidar_options")
        work = data.get("work_dir")
        return cls(
            source_dir=Path(data["source_dir"]),
            out_root=Path(data["out_root"]),
            work_dir=Path(work) if work is not None else None,
            name=str(data["name"]),
            settings=Settings(**dict(data["settings"])),
            epsg=int(data["epsg"]) if data.get("epsg") is not None else None,
            nodata_value=(
                float(data["nodata_value"]) if data.get("nodata_value") is not None else None
            ),
            feet_to_metres=bool(data.get("feet_to_metres", False)),
            zoom=int(data["zoom"]) if data.get("zoom") is not None else None,
            lidar_options=LidarOptions.from_dict(dict(lidar)) if lidar else None,
            resume=bool(data.get("resume", False)),
            dry_run=bool(data.get("dry_run", False)),
            force=bool(data.get("force", False)),
        )


@dataclass(frozen=True)
class WorkerOutcome:
    """Structured result emitted by a background task."""

    kind: str
    ok: bool
    cancelled: bool = False
    error: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        """Summary payload (live result objects are replaced by their to_dict() output)."""
        summary = self.payload.get("summary")
        return {
            "kind": self.kind,
            "ok": self.ok,
            "cancelled": self.cancelled,
            "error": self.error,
            "summary": summary,
        }


def stage_label(stage: str) -> str:
    """Human label for a progress stage name."""
    return STAGE_LABELS.get(stage, stage.title() if stage else "")


def progress_percent(event: ProgressEvent) -> int:
    """Integer 0..100 progress for a single stage event."""
    return int(round(max(0.0, min(1.0, event.fraction)) * 100.0))


def prepare_bar_percent(event: ProgressEvent) -> int | None:
    """0..99 progress for the Prepare bar; None for status-only stages (e.g. lidar).

    Live progress is intentionally clamped to 99: only the finished Prepare outcome
    may set the bar to 100 once the task has actually returned.
    """
    if event.stage != "prepare" or event.total <= 0:
        return 0 if event.stage == "prepare" else None
    percent = int(round(max(0.0, min(1.0, event.fraction)) * 100.0))
    return min(99, max(0, percent))


def overall_percent(event: ProgressEvent) -> int:
    """Weighted 0..100 run progress across prepare (0-15), tiling (15-93), verify (93-100)."""
    if event.stage in ("prepare", "lidar"):
        return int(round(max(0.0, min(1.0, event.fraction)) * 15.0))
    if event.stage == "tile":
        return 15 + int(round(max(0.0, min(1.0, event.fraction)) * 78.0))
    if event.stage == "verify":
        return 93 + int(round(max(0.0, min(1.0, event.fraction)) * 7.0))
    if event.stage == "run":
        if event.done <= 1:
            return 15
        if event.done == 2:
            return 94
        if event.done == 3:
            return 97
        return 100
    return progress_percent(event)


def _pretty_message(event: ProgressEvent) -> str:
    """Make tile progress read as coordinates, not a fraction: 'tile x=1, y=2'."""
    message = event.message
    if event.stage == "tile" and message.startswith("tile ") and "/" in message:
        coords = message[5:].strip().split("/", 1)
        if len(coords) == 2 and all(part.strip().isdigit() for part in coords):
            return f"tile x={int(coords[0])}, y={int(coords[1])}"
    return message


def format_progress(event: ProgressEvent) -> str:
    """One-line description of a progress event for the GUI status label."""
    label = stage_label(event.stage)
    percent = f" {progress_percent(event)}%" if event.total > 0 else ""
    message = _pretty_message(event)
    suffix = f" — {message}" if message else ""
    return f"{label}{percent}{suffix}"


def eta_text(done: int, total: int, elapsed_s: float) -> str:
    """ETA string (e.g. '3m 04s' or '--') for the run page."""
    return format_eta(done, total, elapsed_s)


def inspect_task(
    source_dir: Path | str,
    *,
    with_histograms: bool = True,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> WorkerOutcome:
    """Inspect a source folder in the background; never raises HeightPipeError."""
    if cancel_token is not None and cancel_token.is_cancelled:
        return WorkerOutcome(kind="inspect", ok=False, cancelled=True, error="cancelled")
    try:
        inspection = inspect_inputs(
            source_dir,
            compute_stats=True,
            with_histograms=with_histograms,
            progress=progress,
            cancel_token=cancel_token,
        )
    except CancelledError:
        return WorkerOutcome(kind="inspect", ok=False, cancelled=True, error="cancelled")
    except HeightPipeError as exc:
        return WorkerOutcome(kind="inspect", ok=False, error=str(exc))
    if cancel_token is not None and cancel_token.is_cancelled:
        return WorkerOutcome(kind="inspect", ok=False, cancelled=True, error="cancelled")
    return WorkerOutcome(
        kind="inspect",
        ok=True,
        payload={"inspection": inspection, "summary": inspection.to_summary_dict()},
    )


def prepare_task(
    request: PrepareRequest,
    *,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> WorkerOutcome:
    """Run prepare_dataset; returns a WorkerOutcome (no exception escapes)."""
    try:
        result = prepare_dataset(
            request.source_dir,
            request.work_dir,
            name=request.name,
            epsg=request.epsg,
            nodata_value=request.nodata_value,
            feet_to_metres=request.feet_to_metres,
            zoom=request.zoom,
            lidar_options=request.lidar_options,
            progress=progress,
            cancel_token=cancel_token,
        )
    except CancelledError:
        return WorkerOutcome(kind="prepare", ok=False, cancelled=True, error="cancelled")
    except HeightPipeError as exc:
        return WorkerOutcome(kind="prepare", ok=False, error=str(exc))
    return WorkerOutcome(
        kind="prepare",
        ok=True,
        payload={"result": result, "summary": result.to_summary_dict()},
    )


def run_task(
    request: RunRequest,
    *,
    prepared: PrepareResult | None = None,
    progress: ProgressCallback | None = None,
    cancel_token: CancelToken | None = None,
) -> WorkerOutcome:
    """Run prepare -> tile -> bounds -> verify; returns a WorkerOutcome (no exception escapes)."""
    try:
        result = run_pipeline(
            request.source_dir,
            request.out_root,
            request.work_dir,
            request.settings,
            name=request.name,
            epsg=request.epsg,
            nodata_value=request.nodata_value,
            feet_to_metres=request.feet_to_metres,
            zoom=request.zoom,
            lidar_options=request.lidar_options,
            resume=request.resume,
            dry_run=request.dry_run,
            force=request.force,
            prepared=prepared,
            progress=progress,
            cancel_token=cancel_token,
        )
    except CancelledError:
        return WorkerOutcome(kind="run", ok=False, cancelled=True, error="cancelled")
    except HeightPipeError as exc:
        return WorkerOutcome(kind="run", ok=False, error=str(exc))
    error = None if result.ok else ("; ".join(result.messages) or "run failed")
    return WorkerOutcome(
        kind="run",
        ok=result.ok,
        error=error,
        payload={"result": result, "summary": result.to_dict()},
    )


TaskCallable = Callable[[ProgressCallback, CancelToken], WorkerOutcome]

if QT_AVAILABLE:

    class _WorkerSignals(QObject):
        progress = Signal(object)
        finished = Signal(object)

    class _TaskWorker(QObject):
        """Runs one task callable on a worker thread and emits progress/finished."""

        def __init__(self, task: TaskCallable, kind: str) -> None:
            super().__init__()
            self._task = task
            self._kind = kind
            self.cancel_token = CancelToken()
            self.signals = _WorkerSignals()

        @Slot()
        def run(self) -> None:
            def report(event: ProgressEvent) -> None:
                self.signals.progress.emit(event)

            try:
                outcome = self._task(report, self.cancel_token)
            except CancelledError:
                outcome = WorkerOutcome(
                    kind=self._kind, ok=False, cancelled=True, error="cancelled"
                )
            except HeightPipeError as exc:
                outcome = WorkerOutcome(kind=self._kind, ok=False, error=str(exc))
            except Exception as exc:  # keep the GUI alive; report unexpected failures
                logger.exception("unexpected GUI task failure (%s)", self._kind)
                outcome = WorkerOutcome(kind=self._kind, ok=False, error=f"unexpected error: {exc}")
            self.signals.finished.emit(outcome)

        def cancel(self) -> None:
            self.cancel_token.cancel()

    class TaskController(QObject):
        """Runs one TaskCallable on a QThread; signals are delivered on the GUI thread."""

        progress = Signal(object)
        finished = Signal(object)
        WATCHDOG_INTERVAL_MS = 150

        def __init__(self, parent: QObject | None = None) -> None:
            super().__init__(parent)
            self._thread: QThread | None = None
            self._worker: _TaskWorker | None = None
            self._running = False
            self._kind = ""
            self._watchdog = QTimer(self)
            self._watchdog.setInterval(self.WATCHDOG_INTERVAL_MS)
            self._watchdog.timeout.connect(self._check_watchdog)

        @property
        def is_running(self) -> bool:
            return self._running

        def start(self, task: TaskCallable, kind: str) -> None:
            """Start task(progress, cancel_token) on a fresh worker thread."""
            if self._running:
                raise RuntimeError("a task is already running")
            thread = QThread(self)
            worker = _TaskWorker(task, kind)
            worker.moveToThread(thread)
            thread.started.connect(worker.run)
            worker.signals.progress.connect(self._on_worker_progress)
            worker.signals.finished.connect(self._on_finished)
            thread.finished.connect(self._on_thread_finished)
            thread.finished.connect(thread.deleteLater)
            self._thread = thread
            self._worker = worker
            self._kind = kind
            self._running = True
            thread.start()
            self._watchdog.start()

        def cancel(self) -> None:
            """Request cooperative cancellation of the running task."""
            if self._worker is not None:
                self._worker.cancel()

        def wait(self, timeout_ms: int = 10000) -> bool:
            """Block until the worker thread finishes (used on shutdown only)."""
            thread = self._thread
            if thread is None:
                return True
            thread.quit()
            return bool(thread.wait(int(timeout_ms)))

        def _release_worker(self) -> QThread | None:
            worker = self._worker
            thread = self._thread
            self._running = False
            self._worker = None
            if worker is not None:
                with contextlib.suppress(RuntimeError, TypeError):
                    worker.signals.progress.disconnect(self._on_worker_progress)
                    worker.signals.finished.disconnect(self._on_finished)
                worker.deleteLater()
            return thread

        @Slot(object)
        def _on_worker_progress(self, event: object) -> None:
            # Ignore late queued progress from an already finished/replaced worker.
            worker = self._worker
            if worker is not None and self.sender() is worker.signals:
                self.progress.emit(event)

        @Slot(object)
        def _on_finished(self, outcome: WorkerOutcome) -> None:
            # Never block the GUI thread here (no thread.wait()): just ask the worker
            # thread's event loop to quit and let QThread.finished clean it up.
            worker = self._worker
            if worker is None or self.sender() is not worker.signals:
                return  # double delivery or stale signal: ignore
            self._watchdog.stop()
            thread = self._release_worker()
            if thread is not None:
                thread.quit()
            self.finished.emit(outcome)

        @Slot()
        def _check_watchdog(self) -> None:
            if not self._running:
                self._watchdog.stop()
                return
            thread = self._thread
            if thread is not None and thread.isFinished():
                self._deliver_watchdog()

        @Slot()
        def _on_thread_finished(self) -> None:
            thread = self.sender()
            if thread is not self._thread:
                return  # finished signal from an older, already-replaced thread
            self._thread = None
            if self._running:
                self._deliver_watchdog()

        def _deliver_watchdog(self) -> None:
            if not self._running:
                return
            self._watchdog.stop()
            kind = self._kind
            thread = self._release_worker()
            if thread is not None and not thread.isFinished():
                thread.quit()
            self.finished.emit(
                WorkerOutcome(
                    kind=kind,
                    ok=False,
                    error=(
                        "worker thread ended without delivering a result — the task may have "
                        "crashed or been stopped unexpectedly; please try again"
                    ),
                )
            )


__all__ = [
    "QT_AVAILABLE",
    "PrepareRequest",
    "RunRequest",
    "TaskCallable",
    "TaskController",
    "WorkerOutcome",
    "eta_text",
    "format_progress",
    "inspect_task",
    "overall_percent",
    "prepare_bar_percent",
    "prepare_task",
    "progress_percent",
    "run_task",
    "stage_label",
]
