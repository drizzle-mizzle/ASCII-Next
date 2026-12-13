from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Event

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, Qt, Signal, Slot

from .background import WorkerResults, background_pool, worker_results
from .engine import (
    MAX_STILL_PREVIEW_EDGE,
    CancellationCheck,
    RenderCancelled,
    render_ascii,
    render_processed_preview,
)
from .models import RenderResult, RenderSettings


@dataclass(frozen=True, slots=True)
class RenderRequest:
    generation: int
    image: Image.Image
    settings: RenderSettings
    cell_aspect: float
    include_preview: bool = True
    preview_edge: int = MAX_STILL_PREVIEW_EDGE


class RenderTask(QRunnable):
    def __init__(self, request: RenderRequest, owner: object, results: WorkerResults) -> None:
        super().__init__()
        self.request = request
        self._owner = owner
        self._results = results
        self._cancelled = Event()

    def cancel(self) -> None:
        self._cancelled.set()

    @Slot()
    def run(self) -> None:
        result, message = None, None
        try:
            result = execute_render(self.request, self._cancelled.is_set)
        except RenderCancelled:
            pass
        except Exception as error:
            message = str(error)
        self._results.finished.emit((self._owner, self.request.generation, result, message))


def execute_render(
    request: RenderRequest, cancelled: CancellationCheck | None = None
) -> RenderResult:
    started = time.perf_counter()
    art = render_ascii(request.image, request.settings, request.cell_aspect, cancelled=cancelled)
    ascii_ms = (time.perf_counter() - started) * 1000
    preview = None
    preview_started = time.perf_counter()
    if request.include_preview:
        preview = render_processed_preview(
            request.image,
            request.settings,
            cancelled=cancelled,
            maximum_edge=request.preview_edge,
        )
    if cancelled is not None and cancelled():
        raise RenderCancelled
    finished = time.perf_counter()
    return RenderResult(
        art,
        (finished - started) * 1000,
        processed_preview=preview,
        ascii_ms=ascii_ms,
        preview_ms=(finished - preview_started) * 1000 if preview is not None else 0.0,
    )


class RenderController(QObject):
    """Run one task at a time and coalesce pending requests to the newest one."""

    resultReady = Signal(object)
    renderingError = Signal(str)
    busyChanged = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = background_pool("asciiRenderPool")
        self._results = worker_results(self._pool)
        self._results.finished.connect(self._on_task_done, Qt.ConnectionType.QueuedConnection)
        self._owner = object()
        self._generation = 0
        self._pending: RenderRequest | None = None
        self._active: RenderTask | None = None
        self._running = False
        self._shutting_down = False

    def _cancel_active(self) -> None:
        if self._active is not None:
            self._active.cancel()

    def invalidate(self) -> None:
        """Discard results that no longer match the controls, without blocking the UI."""
        self._generation += 1
        self._pending = None
        self._cancel_active()

    def request(
        self,
        image: Image.Image,
        settings: RenderSettings,
        cell_aspect: float,
        *,
        include_preview: bool = True,
        preview_edge: int = MAX_STILL_PREVIEW_EDGE,
    ) -> None:
        if self._shutting_down:
            return
        self._generation += 1
        self._pending = RenderRequest(
            self._generation,
            image,
            settings,
            cell_aspect,
            include_preview,
            preview_edge,
        )
        self._cancel_active()
        if not self._running:
            self._start_pending()

    def _start_pending(self) -> None:
        if self._pending is None or self._shutting_down:
            return
        request = self._pending
        self._pending = None
        self._running = True
        self.busyChanged.emit(True)

        task = RenderTask(request, self._owner, self._results)
        self._active = task
        self._pool.start(task)

    @Slot(object)
    def _on_task_done(self, payload: object) -> None:
        owner, generation, result, message = payload
        if owner is not self._owner:
            return
        if self._active is None or self._active.request.generation != generation:
            return
        if generation == self._generation:
            if result is not None:
                self.resultReady.emit(result)
            elif message is not None:
                self.renderingError.emit(message)
        self._finish_task()

    def _finish_task(self) -> None:
        self._active = None
        self._running = False
        if self._pending is not None and not self._shutting_down:
            self._start_pending()
        elif not self._shutting_down:
            self.busyChanged.emit(False)

    def shutdown(self) -> None:
        self._shutting_down = True
        self.invalidate()
