from __future__ import annotations

import math
import time
from collections.abc import Callable
from threading import Lock

from PySide6.QtCore import QObject, QRunnable, Qt, QTimer, Signal, Slot

from .background import WorkerResults, background_pool, worker_results
from .image_io import AnimationSource, PlaybackControllable, PlaybackSettings

_PREVIEW_REST_RATIO = 0.25


class DecodeTask(QRunnable):
    def __init__(
        self, source: AnimationSource, generation: int, owner: object, results: WorkerResults
    ) -> None:
        super().__init__()
        self.source = source
        self.generation = generation
        self._owner = owner
        self._results = results
        self._lock = Lock()
        self._finished = False
        self._retired = False

    def retire(self) -> None:
        with self._lock:
            self._retired = True
            finished = self._finished
        if finished:
            self.source.close()

    @Slot()
    def run(self) -> None:
        started = time.monotonic()
        frame, message = None, None
        try:
            frame = self.source.read_next()
        except Exception as error:
            message = str(error)
        elapsed = (time.monotonic() - started) * 1000
        with self._lock:
            self._finished = True
            retired = self._retired
        if retired:
            self.source.close()
        self._results.finished.emit((self._owner, self.generation, frame, message, elapsed))


class AnimationPlayer(QObject):
    """Allow one frame in flight from decode through presentation."""

    frameReady = Signal(object)
    framePresented = Signal()
    error = Signal(str)
    playbackChanged = Signal(bool)

    def __init__(
        self, parent: QObject | None = None, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        super().__init__(parent)
        self._pool = background_pool("animationDecodePool")
        self._results = worker_results(self._pool)
        self._results.finished.connect(self._on_decoded, Qt.ConnectionType.QueuedConnection)
        self._owner = object()
        self._clock = clock
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._present)
        self._decode_timer = QTimer(self)
        self._decode_timer.setSingleShot(True)
        self._decode_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._decode_timer.timeout.connect(self._decode)
        self._source: AnimationSource | None = None
        self._active: DecodeTask | None = None
        self._generation = 0
        self._presentation: Callable[[], None] | None = None
        self._awaiting_render = False
        self._playing = False
        self._step_pending = False
        self._closed = False
        self._interval = 0.0
        self._deadline: float | None = None
        self._last_presented: float | None = None
        self._frame_started = 0.0
        self._frame_ready = 0.0
        self.actual_fps: float | None = None
        self.decode_ms = 0.0
        self.presentation_ms = 0.0
        self.total_ms = 0.0

    @property
    def source(self) -> AnimationSource | None:
        return self._source

    @property
    def is_playing(self) -> bool:
        return self._playing

    def set_source(self, source: AnimationSource) -> None:
        if self._closed:
            source.close()
            return
        self.stop()
        self._source = source
        self.play()

    def set_playback(self, settings: PlaybackSettings, restart: bool) -> None:
        if not isinstance(self._source, PlaybackControllable):
            return
        self._source.set_playback(settings, restart=restart)
        if restart:
            self._generation += 1
            self._decode_timer.stop()
            self.cancel_presentation()
            self._awaiting_render = False
            self._deadline = None
            self._step_pending = not self._playing
            self._decode()

    def _set_playing(self, playing: bool) -> None:
        if self._playing != playing:
            self._playing = playing
            self.playbackChanged.emit(playing)

    def play(self) -> None:
        if self._source is None or self._closed or self._playing:
            return
        self._deadline = self._last_presented = self.actual_fps = None
        self._set_playing(True)
        self._decode()

    def pause(self) -> None:
        self._decode_timer.stop()
        self._set_playing(False)
        self._deadline = self._last_presented = self.actual_fps = None
        self._timer.stop()
        if self._presentation is not None:
            self._present()

    def toggle(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def cancel_presentation(self) -> None:
        self._timer.stop()
        self._presentation = None

    def stop(self) -> None:
        self._generation += 1
        self._step_pending = False
        self.cancel_presentation()
        self.pause()
        self._awaiting_render = False
        source, self._source = self._source, None
        if source is not None:
            if self._active is not None and self._active.source is source:
                self._active.retire()
            else:
                source.close()

    def _decode(self) -> None:
        if (
            self._source is None
            or not (self._playing or self._step_pending)
            or self._active
            or self._awaiting_render
        ):
            return
        task = DecodeTask(self._source, self._generation, self._owner, self._results)
        self._active = task
        self._frame_started = self._clock()
        self._pool.start(task)

    @Slot(object)
    def _on_decoded(self, payload: object) -> None:
        owner, generation, frame, error, elapsed = payload
        if owner is not self._owner:
            return
        self._active = None
        if self._closed:
            return
        if generation != self._generation or not (self._playing or self._step_pending):
            self._decode()
            return
        self._step_pending = False
        if error is not None:
            self.pause()
            self.error.emit(error)
            return
        self.decode_ms = elapsed
        self._interval = frame.duration
        self._awaiting_render = True
        self.frameReady.emit(frame)

    def submit_presentation(self, present: Callable[[], None]) -> None:
        if self._closed:
            return
        if not self._awaiting_render:
            present()
            return
        self._presentation = present
        self._frame_ready = self._clock()
        self._present()

    def _present(self) -> None:
        if self._presentation is None:
            return
        started = self._clock()
        if self._playing and self._deadline is not None and self._deadline > started:
            self._timer.start(min(2**31 - 1, math.ceil((self._deadline - started) * 1000)))
            return
        present, self._presentation = self._presentation, None
        previous = self._last_presented
        self.actual_fps = (
            1 / (started - previous) if previous is not None and started > previous else None
        )
        present()
        finished = self._clock()
        self.presentation_ms = (finished - started) * 1000
        self.total_ms = (finished - self._frame_started) * 1000
        self._awaiting_render = False
        self.framePresented.emit()
        if self._playing:
            self._last_presented = started
            # Rebase after late output. Each source frame gets its interval, with no catch-up burst.
            self._deadline = started + self._interval
            # Time spent waiting for the presentation deadline already counts as idle.
            active_time = self._frame_ready - self._frame_started + finished - started
            idle_time = started - self._frame_ready
            rest_ms = math.ceil((active_time * _PREVIEW_REST_RATIO - idle_time) * 1000)
            self._decode_timer.start(min(2**31 - 1, max(1, rest_ms)))

    def abandon_frame(self) -> None:
        self.cancel_presentation()
        self._awaiting_render = False
        self._step_pending = False

    def shutdown(self) -> None:
        self._closed = True
        self.stop()
