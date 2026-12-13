from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import as_file
from importlib.resources.abc import Traversable
from pathlib import Path
from threading import Lock

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, Qt, Signal, Slot

from .background import WorkerResults, background_pool, worker_results
from .image_io import ANIMATION_EXTENSIONS, AnimationSource, load_image, open_animation


@dataclass(frozen=True, slots=True)
class MediaLoad:
    path: Path
    content: Image.Image | AnimationSource | None = None
    error: str | None = None
    example: bool = False


class LoadTask(QRunnable):
    def __init__(
        self,
        path: Traversable,
        generation: int,
        example: bool,
        owner: object,
        results: WorkerResults,
    ) -> None:
        super().__init__()
        self.path = path
        self.generation = generation
        self.example = example
        self._owner = owner
        self._results = results
        self._lock = Lock()
        self._cancelled = False
        self._result: MediaLoad | None = None

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            result, self._result = self._result, None
        if result is not None and result.content is not None:
            result.content.close()

    def take_result(self) -> MediaLoad | None:
        with self._lock:
            result, self._result = self._result, None
        return result

    @Slot()
    def run(self) -> None:
        content = None
        error_text = None
        path = Path(self.path.name)
        try:
            with as_file(self.path) as path:
                if path.suffix.lower() in ANIMATION_EXTENSIONS:
                    content = open_animation(path)
                    if content.info.frame_count == 1:
                        source, content = content, None
                        try:
                            content = source.read_next().image
                        finally:
                            source.close()
                else:
                    content = load_image(path)
        except Exception as error:
            error_text = str(error)
        with self._lock:
            cancelled = self._cancelled
            if not cancelled:
                self._result = MediaLoad(path, content, error_text, self.example)
        if cancelled and content is not None:
            content.close()
        self._results.finished.emit((self._owner, self.generation))


class MediaSessionController(QObject):
    loaded = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = background_pool("mediaOpenPool")
        self._results = worker_results(self._pool)
        self._results.finished.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        self._owner = object()
        self._generation = 0
        self._active: LoadTask | None = None
        self._pending: tuple[Traversable, int, bool] | None = None
        self._closed = False

    def open(self, path: Traversable, *, example: bool = False) -> bool:
        if self._closed:
            return False
        self._generation += 1
        self._pending = path, self._generation, example
        if self._active is not None:
            self._active.cancel()
        else:
            self._start_pending()
        return True

    def _start_pending(self) -> None:
        if self._pending is None:
            return
        task = LoadTask(*self._pending, self._owner, self._results)
        self._pending = None
        self._active = task
        self._pool.start(task)

    @Slot(object)
    def _finished(self, payload: object) -> None:
        owner, generation = payload
        if owner is not self._owner:
            return
        task, self._active = self._active, None
        if task is None:
            return
        if generation == self._generation and not self._closed:
            result = task.take_result()
            if result is not None:
                self.loaded.emit(result)
        if self._active is None:
            self._start_pending()

    def shutdown(self) -> None:
        self._closed = True
        self._pending = None
        if self._active is not None:
            self._active.cancel()
