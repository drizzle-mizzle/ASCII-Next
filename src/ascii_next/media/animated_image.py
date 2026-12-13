from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from ..i18n import tr
from ..setting_specs import is_finite_number
from .pixels import (
    MAX_ANIMATION_WORKING_EDGE,
    MAX_VIDEO_EDGE,
    MAX_VIDEO_PIXELS,
    normalized_pixels,
    validate_dimensions,
)
from .playback import AnimationInfo, DecodedFrame, TimedAnimationSource


class ClipboardFile:
    def __init__(self, suffix: str, data: bytes) -> None:
        self._directory = TemporaryDirectory(prefix="ascii-next-clipboard-")
        self.path = Path(self._directory.name) / f"clipboard{suffix}"
        self.path.write_bytes(data)


class ImageAnimationSource(TimedAnimationSource):
    def __init__(
        self,
        image: Image.Image,
        *,
        loop: bool = True,
        cancelled: Callable[[], bool] | None = None,
        clipboard_file: ClipboardFile | None = None,
    ) -> None:
        self._image = image
        self._clipboard_file = clipboard_file
        if (
            image.format == "WEBP"
            and getattr(image, "rawmode", None) == "RGBX"
            and image.info.get("background", (0, 0, 0, 255))[3] < 255
        ):
            # libwebp supplies canvas alpha even when the file's VP8X alpha flag is unset.
            image._mode = image.rawmode = "RGBA"
        self._first = int(image.format == "PNG" and bool(image.info.get("default_image")))
        self._label = tr("Анимация")
        kind = "APNG" if image.format == "PNG" else image.format
        frame_count, duration = self._probe(image, cancelled)
        self.info = AnimationInfo(
            kind, image.size, frame_count, frame_count / duration, duration, average_fps=True
        )
        self._initialize_playback(loop)
        self._index = -1
        self._frame_start = self._frame_end = 0.0

    def _validate_frame(self) -> None:
        validate_dimensions(self._image.size, MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, self._label)

    def _duration(self) -> float:
        milliseconds = self._image.info.get("duration")
        if not is_finite_number(milliseconds) or milliseconds <= 0:
            return 0.1
        return milliseconds / 1000

    def _probe(self, image: Image.Image, cancelled: Callable[[], bool] | None) -> tuple[int, float]:
        index, duration = self._first, 0.0
        while True:
            if cancelled is not None and cancelled():
                raise InterruptedError
            try:
                image.seek(index)
            except EOFError:
                break
            self._validate_frame()
            if image.format in {"WEBP", "AVIF"}:
                image.load()
            duration += self._duration()
            index += 1
        if index == self._first:
            raise OSError(tr("В файле нет кадров анимации."))
        image.seek(self._first)
        return index - self._first, duration

    def read_next(self) -> DecodedFrame:
        playback, timestamp = self._playback_position()
        if self._index < 0 or timestamp < self._frame_start - 1e-9:
            self._index = -1
            self._frame_start = self._frame_end = 0.0
        try:
            while self._index < 0 or (
                timestamp >= self._frame_end - 1e-9 and self._index + 1 < self.info.frame_count
            ):
                self._index += 1
                self._image.seek(self._first + self._index)
                self._validate_frame()
                self._image.load()
                self._frame_start = self._frame_end
                self._frame_end += self._duration()
            frame, alpha = normalized_pixels(self._image, MAX_ANIMATION_WORKING_EDGE)
        except (OSError, EOFError, ValueError) as error:
            raise OSError(
                tr(
                    "Не удалось декодировать кадр {index}: {error}",
                    index=self._index + 1,
                    error=error,
                )
            ) from error
        if self._image.size != self.info.source_size:
            self.info = replace(self.info, source_size=self._image.size)
        # Keep long holds intact and skip short frames only when the selected rate requires it.
        next_time = self._frame_end
        if playback.output_fps is not None:
            next_time = max(next_time, timestamp + playback.speed / playback.output_fps)
        duration = self._advance(playback, timestamp, next_time)
        return DecodedFrame(frame, self._index, duration, self._frame_start, alpha)

    def close(self) -> None:
        self._image.close()
        self._clipboard_file = None
