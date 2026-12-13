from __future__ import annotations

import time

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot

from .image_io import AnimationSource, DecodedFrame


class DecoderSignals(QObject):
    finished = Signal(object)


class DecodeTask(QRunnable):
    def __init__(self, source: AnimationSource, generation: int) -> None:
        super().__init__()
        self.source = source
        self.generation = generation
        self.signals = DecoderSignals()

    @Slot()
    def run(self) -> None:
        try:
            frame = self.source.read_next()
        except Exception as error:
            self.signals.finished.emit((self.generation, self.source, None, str(error)))
        else:
            self.signals.finished.emit((self.generation, self.source, frame, None))


class AnimationPlayer(QObject):
    """Decode one frame at a time and never get ahead of ASCII rendering."""

    frameReady = Signal(object)
    error = Signal(str)
    playbackChanged = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._decode)
        self._source: AnimationSource | None = None
        self._active_source: AnimationSource | None = None
        self._last_frame: DecodedFrame | None = None
        self._generation = 0
        self._decode_pending = False
        self._awaiting_render = False
        self._playing = False
        self._shutting_down = False
        self._frame_shown_at = 0.0

    @property
    def source(self) -> AnimationSource | None:
        return self._source

    @property
    def is_playing(self) -> bool:
        return self._playing

    def set_source(self, source: AnimationSource) -> None:
        self.stop()
        self._source = source
        self._set_playing(True)
        self._schedule_next(0.0)

    def _set_playing(self, playing: bool) -> None:
        if self._playing == playing:
            return
        self._playing = playing
        self.playbackChanged.emit(playing)

    def play(self) -> None:
        if self._source is None or self._shutting_down:
            return
        self._set_playing(True)
        self._schedule_next(0.0)

    def pause(self) -> None:
        self._timer.stop()
        self._set_playing(False)

    def toggle(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def stop(self) -> None:
        self._generation += 1
        self._timer.stop()
        self._set_playing(False)
        self._awaiting_render = False
        self._last_frame = None
        source, self._source = self._source, None
        if source is not None and source is not self._active_source:
            source.close()

    def _schedule_next(self, delay: float) -> None:
        if (
            self._source is None
            or not self._playing
            or self._decode_pending
            or self._awaiting_render
            or self._shutting_down
        ):
            return
        self._timer.start(max(0, round(delay * 1000)))

    def _decode(self) -> None:
        if self._source is None or not self._playing or self._decode_pending:
            return
        if self._awaiting_render or self._shutting_down:
            return
        source = self._source
        self._decode_pending = True
        self._active_source = source
        task = DecodeTask(source, self._generation)
        task.signals.finished.connect(self._on_decoded)
        self._pool.start(task)

    @Slot(object)
    def _on_decoded(self, payload: object) -> None:
        generation, source, frame, error = payload
        self._decode_pending = False
        if self._active_source is source:
            self._active_source = None
        if source is not self._source:
            source.close()
            self._schedule_next(0.0)
            return
        if error is not None:
            self._set_playing(False)
            self.error.emit(str(error))
            return
        if generation != self._generation or not self._playing or self._shutting_down:
            self._schedule_next(0.0)
            return

        self._last_frame = frame
        self._awaiting_render = True
        self._frame_shown_at = time.monotonic()
        self.frameReady.emit(frame)

    def notify_render_complete(self) -> None:
        if not self._awaiting_render:
            return
        self._awaiting_render = False
        duration = self._last_frame.duration if self._last_frame is not None else 0.0
        remaining = max(0.0, duration - (time.monotonic() - self._frame_shown_at))
        self._schedule_next(remaining)

    def shutdown(self) -> None:
        self._shutting_down = True
        self.stop()
        self._pool.waitForDone(5000)
        if self._active_source is not None:
            self._active_source.close()
            self._active_source = None
        self._decode_pending = False
