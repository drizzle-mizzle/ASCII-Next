from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock
from typing import Protocol, runtime_checkable

import cv2
from PIL import Image, ImageOps

from .i18n import tr
from .setting_specs import is_finite_number

TRANSPARENT_BACKGROUND = (16, 18, 22, 255)

MAX_IMAGE_EDGE = 16_384
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_FILE_BYTES = 256 * 1024**2
MAX_VIDEO_EDGE = 8_192
MAX_VIDEO_PIXELS = 7680 * 4320
MAX_ANIMATION_WORKING_EDGE = 1280
MAX_ANIMATION_FPS = 15
MIN_FRAME_INTERVAL = 1.0 / MAX_ANIMATION_FPS
VIDEO_EXTENSIONS = frozenset(
    {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv"}
)
ANIMATION_EXTENSIONS = VIDEO_EXTENSIONS | {".gif"}
STILL_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"})


@dataclass(frozen=True, slots=True)
class AnimationInfo:
    kind: str
    source_size: tuple[int, int]
    frame_count: int | None
    fps: float | None
    duration: float | None


@dataclass(frozen=True, slots=True)
class DecodedFrame:
    image: Image.Image
    index: int
    duration: float
    timestamp: float


@dataclass(frozen=True, slots=True)
class PlaybackSettings:
    output_fps: int
    speed: float
    start: float
    end: float | None


@runtime_checkable
class PlaybackControllable(Protocol):
    def set_playback(self, settings: PlaybackSettings, *, restart: bool = False) -> None: ...


class AnimationSource(ABC):
    info: AnimationInfo

    @abstractmethod
    def read_next(self) -> DecodedFrame:
        """Decode one frame without retaining previous frames."""

    @abstractmethod
    def close(self) -> None:
        """Release the underlying decoder."""


def _validate_file_size(path: Path, maximum: int | None = None, label: str = "") -> None:
    size = path.stat().st_size
    if size == 0:
        raise ValueError(tr("Файл пуст."))
    if maximum is not None and size > maximum:
        raise ValueError(
            tr(
                "{label} слишком большой: {size:.1f} МиБ. Лимит — {maximum:.0f} МиБ.",
                label=label,
                size=size / 1024**2,
                maximum=maximum / 1024**2,
            )
        )


def _validate_dimensions(
    size: tuple[int, int], maximum_edge: int, maximum_pixels: int, label: str
) -> None:
    width, height = size
    if not all(is_finite_number(value) and value > 0 for value in size):
        raise ValueError(tr("{label} имеет некорректные размеры.", label=label))
    if max(width, height) > maximum_edge:
        raise ValueError(
            tr(
                "{label} имеет разрешение {width} × {height} px. "
                "Максимум по любой стороне — {maximum} px.",
                label=label,
                width=width,
                height=height,
                maximum=maximum_edge,
            )
        )
    if width * height > maximum_pixels:
        raise ValueError(
            tr(
                "{label} содержит слишком много пикселей: {pixels:.1f} Мп. "
                "Лимит — {maximum:.1f} Мп для защиты памяти.",
                label=label,
                pixels=width * height / 1_000_000,
                maximum=maximum_pixels / 1_000_000,
            )
        )


def _working_size(size: tuple[int, int], maximum_edge: int) -> tuple[int, int]:
    width, height = size
    scale = min(1.0, maximum_edge / max(size))
    return max(1, round(width * scale)), max(1, round(height * scale))


def _to_rgb(image: Image.Image, maximum_edge: int | None = None) -> Image.Image:
    target_size = (
        _working_size(image.size, maximum_edge) if maximum_edge is not None else image.size
    )
    has_alpha = image.mode in {"RGBA", "LA"} or "transparency" in image.info
    if has_alpha:
        rgba = image.convert("RGBA")
        if rgba.size != target_size:
            rgba = rgba.resize(target_size, Image.Resampling.LANCZOS)
        background = Image.new("RGBA", rgba.size, TRANSPARENT_BACKGROUND)
        background.alpha_composite(rgba)
        return background.convert("RGB")

    rgb = image.convert("RGB")
    if rgb.size != target_size:
        return rgb.resize(target_size, Image.Resampling.LANCZOS)
    return rgb


def load_image(path: str | Path) -> Image.Image:
    """Load a bounded still image, apply EXIF orientation and return RGB pixels."""
    path = Path(path)
    _validate_file_size(path, MAX_IMAGE_FILE_BYTES, tr("Файл изображения"))
    with Image.open(path) as source:
        _validate_dimensions(source.size, MAX_IMAGE_EDGE, MAX_IMAGE_PIXELS, tr("Изображение"))
        source.seek(0)
        image = ImageOps.exif_transpose(source)
        _validate_dimensions(image.size, MAX_IMAGE_EDGE, MAX_IMAGE_PIXELS, tr("Изображение"))
        image.load()
        return _to_rgb(image)


class GifSource(AnimationSource):
    def __init__(self, path: str | Path) -> None:
        path = Path(path)
        _validate_file_size(path)
        self._image = Image.open(path, formats=["GIF"])
        try:
            _validate_dimensions(
                self._image.size, MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Анимация GIF")
            )
        except Exception:
            self._image.close()
            raise
        self.info = AnimationInfo("GIF", self._image.size, None, None, None)
        self._next_index = 0
        self._next_timestamp = 0.0

    def _frame_duration(self) -> float:
        milliseconds = self._image.info.get("duration")
        if not is_finite_number(milliseconds) or milliseconds <= 0:
            return 0.1
        return milliseconds / 1000.0

    def read_next(self) -> DecodedFrame:
        index = self._next_index
        try:
            try:
                self._image.seek(index)
            except EOFError:
                if index == 0:
                    raise
                self.info = replace(self.info, frame_count=index, duration=self._next_timestamp)
                self._image.seek(0)
                index = 0
                self._next_timestamp = 0.0
            if self._image.size != self.info.source_size:
                _validate_dimensions(
                    self._image.size, MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Анимация GIF")
                )
                self.info = replace(self.info, source_size=self._image.size)
            duration = self._frame_duration()
            frame = _to_rgb(self._image, MAX_ANIMATION_WORKING_EDGE)
        except (OSError, EOFError, ValueError) as error:
            raise OSError(
                tr(
                    "Не удалось декодировать кадр GIF {index}: {error}",
                    index=index + 1,
                    error=error,
                )
            ) from error
        timestamp = self._next_timestamp
        self._next_index = index + 1
        self._next_timestamp += duration
        return DecodedFrame(frame, index, duration, timestamp)

    def close(self) -> None:
        self._image.close()


class VideoSource(AnimationSource):
    def __init__(self, path: str | Path) -> None:
        path = Path(path)
        _validate_file_size(path)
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
            self._initialize(capture, path)
        except Exception:
            capture.release()
            raise

    def _initialize(self, capture: cv2.VideoCapture, path: Path) -> None:
        self._capture = capture
        if hasattr(cv2, "CAP_PROP_ORIENTATION_AUTO"):
            capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
        dimensions = (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        _validate_dimensions(dimensions, MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Видео"))
        width, height = (int(value) for value in dimensions)
        _validate_dimensions((width, height), MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Видео"))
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
        self._playback = PlaybackSettings(
            max(1, min(MAX_ANIMATION_FPS, round(fps))), 1, 0, duration
        )
        self._settings_lock = Lock()
        self._pending_playback: tuple[PlaybackSettings, bool] | None = None
        self._next_timestamp = 0.0
        self._position = 0
        self._jump_pending = False
        self._cached_index = -1
        self._cached_image: Image.Image | None = None

    @property
    def playback(self) -> PlaybackSettings:
        with self._settings_lock:
            return self._pending_playback[0] if self._pending_playback else self._playback

    def set_playback(self, settings: PlaybackSettings, *, restart: bool = False) -> None:
        fps, speed, start, end = settings.output_fps, settings.speed, settings.start, settings.end
        if type(fps) is not int or not 1 <= fps <= MAX_ANIMATION_FPS:
            raise ValueError(
                tr("FPS должен быть в диапазоне 1–{maximum}.", maximum=MAX_ANIMATION_FPS)
            )
        if not is_finite_number(speed) or not 0.25 <= speed <= 2.0:
            raise ValueError(tr("Скорость должна быть в диапазоне 0,25×–2×."))
        if not is_finite_number(start) or start < 0:
            raise ValueError(tr("Начало должно быть меньше конца фрагмента."))
        if end is None:
            end = self.info.duration
        if end is not None and (
            not is_finite_number(end)
            or not start < end
            or (self.info.duration is not None and end > self.info.duration)
            or end > 2**53 / self._fps
        ):
            raise ValueError(tr("Начало должно быть меньше конца фрагмента."))
        if start > 2**53 / self._fps or (end is None and start != 0):
            raise ValueError(tr("Начало должно быть меньше конца фрагмента."))
        with self._settings_lock:
            previous, pending_restart = self._pending_playback or (self._playback, False)
            segment_changed = (previous.start, previous.end) != (start, end)
            self._pending_playback = (
                replace(settings, end=end),
                (restart or pending_restart or segment_changed),
            )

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
        _validate_dimensions((width, height), MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Кадр видео"))
        if (width, height) != self.info.source_size:
            self.info = replace(self.info, source_size=(width, height))
        target_size = _working_size((width, height), MAX_ANIMATION_WORKING_EDGE)
        if target_size != (width, height):
            frame = cv2.resize(frame, target_size, interpolation=cv2.INTER_AREA)
        self._cached_index = index
        self._cached_image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        return self._cached_image

    def read_next(self) -> DecodedFrame:
        with self._settings_lock:
            if self._pending_playback is not None:
                self._playback, restart = self._pending_playback
                self._pending_playback = None
                if restart:
                    self._next_timestamp = self._playback.start
                    self._jump_pending = True
            playback = self._playback

        def start_index() -> int:
            first = math.ceil(playback.start * self._fps - 1e-6)
            # A sub-frame trim still previews one frame at the segment's start.
            if playback.end is not None and first >= playback.end * self._fps:
                first = int(playback.start * self._fps)
            return first

        timestamp = self._next_timestamp
        index = max(start_index(), int(timestamp * self._fps + 1e-6))
        if self.info.frame_count is not None:
            index = min(index, self.info.frame_count - 1)
        try:
            image = self._decode_at(index)
        except EOFError:
            duration = self._position / self._fps
            self.info = replace(self.info, frame_count=self._position, duration=duration)
            timestamp = playback.start
            index = start_index()
            self._jump_pending = True
            image = self._decode_at(index)

        self._next_timestamp = timestamp + playback.speed / playback.output_fps
        end = playback.end if playback.end is not None else self.info.duration
        if end is not None and self._next_timestamp >= end - 1e-9:
            self._next_timestamp = playback.start
            self._jump_pending = True
        return DecodedFrame(image, index, 1 / playback.output_fps, index / self._fps)

    def close(self) -> None:
        self._capture.release()
        self._cached_image = None


def open_animation(path: str | Path) -> AnimationSource:
    suffix = Path(path).suffix.lower()
    if suffix == ".gif":
        return GifSource(path)
    if suffix in VIDEO_EXTENSIONS:
        return VideoSource(path)
    raise ValueError(tr("Неподдерживаемый формат анимации или видео."))
