from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import cv2
from PIL import Image

from ..i18n import tr
from ..setting_specs import is_finite_number
from .pixels import (
    MAX_ANIMATION_WORKING_EDGE,
    MAX_VIDEO_EDGE,
    MAX_VIDEO_PIXELS,
    validate_dimensions,
    validate_file_size,
    working_size,
)
from .playback import AnimationInfo, DecodedFrame, TimedAnimationSource


class VideoSource(TimedAnimationSource):
    def __init__(self, path: str | Path, *, loop: bool = True) -> None:
        path = Path(path)
        validate_file_size(path)
        # FFmpeg accepts its decoder-thread limit only when opening a capture.
        threads_property = getattr(cv2, "CAP_PROP_N_THREADS", None)
        capture = cv2.VideoCapture()
        try:
            if threads_property is not None:
                capture.open(str(path), cv2.CAP_FFMPEG, [threads_property, 1])
            if not capture.isOpened():
                capture.release()
                capture = cv2.VideoCapture(str(path))
            if not capture.isOpened():
                raise ValueError(
                    tr(
                        "OpenCV не смог открыть видео {format}. Проверьте файл и видеокодек.",
                        format=path.suffix.upper(),
                    )
                )
            self._initialize(capture, path, loop)
        except Exception:
            capture.release()
            raise

    def _initialize(self, capture: cv2.VideoCapture, path: Path, loop: bool) -> None:
        self._capture = capture
        if hasattr(cv2, "CAP_PROP_ORIENTATION_AUTO"):
            capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
        dimensions = (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        validate_dimensions(dimensions, MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Видео"))
        width, height = (int(value) for value in dimensions)
        validate_dimensions((width, height), MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Видео"))
        fps = capture.get(cv2.CAP_PROP_FPS)
        raw_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not is_finite_number(fps) or not 1e-3 <= fps <= 10_000:
            raise ValueError(tr("Не удалось определить частоту кадров или длительность видео."))
        if not is_finite_number(raw_count) or abs(raw_count) >= 2**53:
            raise ValueError(tr("Не удалось определить частоту кадров или длительность видео."))
        frame_count = int(raw_count) if raw_count >= 1 else None
        duration = frame_count / fps if frame_count is not None else None
        self.info = AnimationInfo(
            path.suffix.removeprefix(".").upper(), (width, height), frame_count, fps, duration
        )
        self._fps = fps
        self._initialize_playback(loop)
        self._position = 0
        self._cached_index = -1
        self._cached_image: Image.Image | None = None

    def _decode_at(self, index: int) -> Image.Image:
        if index == self._cached_index and self._cached_image is not None:
            self._jump_pending = False
            return self._cached_image
        if self._jump_pending and self._position != index:
            if not self._capture.set(cv2.CAP_PROP_POS_FRAMES, index):
                raise OSError(tr("Видеодекодер не смог перейти к следующему кадру."))
            self._position = index
        self._jump_pending = False
        while self._position <= index:
            if not self._capture.grab():
                if self.info.frame_count is None and self._position > 0:
                    raise EOFError
                raise OSError(
                    tr("Не удалось декодировать кадр видео {index}.", index=self._position + 1)
                )
            self._position += 1
        ok, frame = self._capture.retrieve()
        if not ok or frame is None:
            raise OSError(tr("Не удалось декодировать кадр видео {index}.", index=index + 1))
        height, width = frame.shape[:2]
        validate_dimensions((width, height), MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Кадр видео"))
        if (width, height) != self.info.source_size:
            self.info = replace(self.info, source_size=(width, height))
        target_size = working_size((width, height), MAX_ANIMATION_WORKING_EDGE)
        if target_size != (width, height):
            frame = cv2.resize(frame, target_size, interpolation=cv2.INTER_AREA)
        self._cached_index = index
        self._cached_image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return self._cached_image

    def read_next(self) -> DecodedFrame:
        playback, timestamp = self._playback_position()

        def start_index() -> int:
            first = math.ceil(playback.start * self._fps - 1e-6)
            # A sub-frame trim still previews one frame at the segment's start.
            if playback.end is not None and first >= playback.end * self._fps:
                first = int(playback.start * self._fps)
            return first

        index = max(start_index(), int(timestamp * self._fps + 1e-6))
        if self.info.frame_count is not None:
            index = min(index, self.info.frame_count - 1)
        try:
            image = self._decode_at(index)
        except EOFError:
            duration = self._position / self._fps
            self.info = replace(self.info, frame_count=self._position, duration=duration)
            if not self._loop:
                raise
            timestamp = playback.start
            index = start_index()
            self._jump_pending = True
            image = self._decode_at(index)

        next_time = (
            (index + 1) / self._fps
            if playback.output_fps is None
            else timestamp + playback.speed / playback.output_fps
        )
        duration = self._advance(playback, timestamp, next_time)
        return DecodedFrame(image, index, duration, index / self._fps)

    def close(self) -> None:
        self._capture.release()
        self._cached_image = None
