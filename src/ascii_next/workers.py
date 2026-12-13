from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Event

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from .background import background_pool
from .engine import MAX_STILL_PREVIEW_EDGE, RenderCancelled, render_ascii, render_processed_preview
from .models import RenderResult, RenderSettings


@dataclass(frozen=True, slots=True)
class RenderRequest:
    generation: int
    image: Image.Image
    settings: RenderSettings
    cell_aspect: float
    include_preview: bool = True
    preview_edge: int = MAX_STILL_PREVIEW_EDGE


class WorkerSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(object)
    cancelled = Signal(object)


class RenderTask(QRunnable):
    def __init__(self, request: RenderRequest) -> None:
        super().__init__()
        self.request = request
        self.signals = WorkerSignals()
        self._cancelled = Event()

    def cancel(self) -> None:
        self._cancelled.set()

    @Slot()
    def run(self) -> None:
        started = time.perf_counter()
        try:
            art = render_ascii(
                self.request.image,
                self.request.settings,
                self.request.cell_aspect,
                cancelled=self._cancelled.is_set,
            )
            ascii_ms = (time.perf_counter() - started) * 1000
            preview = None
            preview_started = time.perf_counter()
            if self.request.include_preview:
                preview = render_processed_preview(
                    self.request.image,
                    self.request.settings,
                    cancelled=self._cancelled.is_set,
                    maximum_edge=self.request.preview_edge,
                )
            if self._cancelled.is_set():
                raise RenderCancelled
            elapsed_ms = (time.perf_counter() - started) * 1000.0
        except RenderCancelled:
            self.signals.cancelled.emit(self.request.generation)
        except Exception as error:
            self.signals.failed.emit((self.request.generation, str(error)))
        else:
            result = RenderResult(
                art,
                elapsed_ms,
                processed_preview=preview,
                ascii_ms=ascii_ms,
                preview_ms=(time.perf_counter() - preview_started) * 1000 if preview else 0.0,
            )
            self.signals.succeeded.emit((self.request.generation, result))


class RenderController(QObject):
    """Run one task at a time and coalesce pending requests to the newest one."""

    resultReady = Signal(object)
    renderingError = Signal(str)
    busyChanged = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = background_pool("asciiRenderPool")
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

        task = RenderTask(request)
        self._active = task
        task.signals.succeeded.connect(self._on_succeeded)
        task.signals.failed.connect(self._on_failed)
        task.signals.cancelled.connect(self._on_cancelled)
        self._pool.start(task)

    def _is_active(self, generation: int) -> bool:
        return self._active is not None and self._active.request.generation == generation

    @Slot(object)
    def _on_succeeded(self, payload: object) -> None:
        generation, result = payload
        if not self._is_active(generation):
            return
        if generation == self._generation:
            self.resultReady.emit(result)
        self._finish_task()

    @Slot(object)
    def _on_failed(self, payload: object) -> None:
        generation, message = payload
        if not self._is_active(generation):
            return
        if generation == self._generation:
            self.renderingError.emit(message)
        self._finish_task()

    @Slot(object)
    def _on_cancelled(self, generation: int) -> None:
        if self._is_active(generation):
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
