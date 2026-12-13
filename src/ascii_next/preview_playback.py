from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from .animation import AnimationPlayer
from .models import RenderResult
from .workers import RenderController

MAX_LIVE_FILTER_EDGE = 512


class PreviewPlaybackController(QObject):
    renderRequested = Signal()
    presented = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.player = AnimationPlayer(self)
        self.renderer = RenderController(self)
        self.renderer.resultReady.connect(self._queue_presentation)
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.setInterval(70)
        self._edit_timer.timeout.connect(self.renderRequested)
        self._resume_after_minimize = False

    def _queue_presentation(self, result: RenderResult) -> None:
        self.player.submit_presentation(lambda: self.presented.emit(result))

    def edit(self) -> None:
        self.invalidate()
        self._edit_timer.start()

    def frame(self) -> None:
        if not self._edit_timer.isActive():
            self.renderRequested.emit()

    def invalidate(self) -> None:
        self._edit_timer.stop()
        self.player.cancel_presentation()
        self.renderer.invalidate()

    def set_minimized(self, minimized: bool) -> None:
        if minimized:
            self._resume_after_minimize |= self.player.is_playing
            self.player.pause()
        elif self._resume_after_minimize:
            self._resume_after_minimize = False
            self.player.play()

    def shutdown(self) -> None:
        self._resume_after_minimize = False
        self.invalidate()
        self.player.shutdown()
        self.renderer.shutdown()
