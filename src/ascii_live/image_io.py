from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
from PIL import Image, ImageOps

from .i18n import tr

TRANSPARENT_BACKGROUND = (16, 18, 22, 255)

MAX_IMAGE_EDGE = 16_384
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_FILE_BYTES = 256 * 1024**2
MAX_VIDEO_EDGE = 8_192
MAX_VIDEO_PIXELS = 7680 * 4320
MAX_VIDEO_FILE_BYTES = 512 * 1024**2
MAX_VIDEO_DURATION = 600.0
MAX_GIF_FRAMES = 10_000
MAX_ANIMATION_WORKING_EDGE = 1280
MAX_ANIMATION_FPS = 15
MIN_FRAME_INTERVAL = 1.0 / MAX_ANIMATION_FPS
VIDEO_EXTENSIONS = frozenset(
    {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv"}
)
ANIMATION_EXTENSIONS = VIDEO_EXTENSIONS | {".gif"}


@dataclass(frozen=True, slots=True)
class AnimationInfo:
    kind: str
    source_size: tuple[int, int]
    frame_count: int
    fps: float
    duration: float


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
    end: float


class AnimationSource(ABC):
    info: AnimationInfo

    @abstractmethod
    def read_next(self) -> DecodedFrame:
        """Decode one frame without retaining previous frames."""

    @abstractmethod
    def close(self) -> None:
        """Release the underlying decoder."""


def _validate_file_size(path: Path, maximum: int, label: str) -> None:
    size = path.stat().st_size
    if size == 0:
        raise ValueError(tr("Файл пуст."))
    if size > maximum:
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
    if width <= 0 or height <= 0:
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
        self._path = Path(path)
        _validate_file_size(self._path, MAX_VIDEO_FILE_BYTES, tr("Файл GIF"))
        self._image = Image.open(self._path)
        try:
            _validate_dimensions(
                self._image.size, MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Анимация GIF")
            )
            frame_count = int(getattr(self._image, "n_frames", 1))
            if frame_count > MAX_GIF_FRAMES:
                raise ValueError(
                    tr(
                        "GIF содержит {frames} кадров. Лимит — {maximum} кадров.",
                        frames=frame_count,
                        maximum=MAX_GIF_FRAMES,
                    )
                )
            self._image.seek(0)
            frame_duration = self._frame_duration()
            fps = 1.0 / max(frame_duration, MIN_FRAME_INTERVAL)
            self.info = AnimationInfo(
                kind="GIF",
                source_size=self._image.size,
                frame_count=frame_count,
                fps=fps,
                duration=frame_count * frame_duration,
            )
            self._next_index = 0
        except Exception:
            self._image.close()
            raise

    def _frame_duration(self) -> float:
        milliseconds = self._image.info.get("duration", 100)
        try:
            seconds = float(milliseconds) / 1000.0
        except (TypeError, ValueError):
            seconds = 0.1
        if not math.isfinite(seconds) or seconds <= 0:
            seconds = 0.1
        return max(seconds, MIN_FRAME_INTERVAL)

    def read_next(self) -> DecodedFrame:
        index = self._next_index
        try:
            self._image.seek(index)
            duration = self._frame_duration()
            frame = _to_rgb(self._image, MAX_ANIMATION_WORKING_EDGE)
        except Exception as error:
            raise OSError(
                tr(
                    "Не удалось декодировать кадр GIF {index}: {error}",
                    index=index + 1,
                    error=error,
                )
            ) from error
        self._next_index = (index + 1) % self.info.frame_count
        return DecodedFrame(frame, index, duration, index * duration)

    def close(self) -> None:
        self._image.close()


class VideoSource(AnimationSource):
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._lock = Lock()
        _validate_file_size(self._path, MAX_VIDEO_FILE_BYTES, tr("Видеофайл"))
        self._capture = cv2.VideoCapture(str(self._path))
        if not self._capture.isOpened():
            self._capture.release()
            raise ValueError(
                tr(
                    "OpenCV не смог открыть видео {format}. Проверьте файл и видеокодек.",
                    format=self._path.suffix.upper(),
                )
            )

        try:
            # Avoid hardware decoding and unbounded decoder thread pools where supported.
            if hasattr(cv2, "CAP_PROP_THREADS"):
                self._capture.set(cv2.CAP_PROP_THREADS, 1)
            if hasattr(cv2, "CAP_PROP_HW_ACCELERATION") and hasattr(cv2, "VIDEO_ACCELERATION_NONE"):
                self._capture.set(cv2.CAP_PROP_HW_ACCELERATION, cv2.VIDEO_ACCELERATION_NONE)
            if hasattr(cv2, "CAP_PROP_ORIENTATION_AUTO"):
                self._capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)

            width = int(self._capture.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(self._capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            _validate_dimensions((width, height), MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Видео"))
            fps = float(self._capture.get(cv2.CAP_PROP_FPS))
            frame_count = int(self._capture.get(cv2.CAP_PROP_FRAME_COUNT))
            if not math.isfinite(fps) or fps <= 0 or frame_count <= 0:
                raise ValueError(tr("Не удалось определить частоту кадров или длительность видео."))
            duration = frame_count / fps
            if duration > MAX_VIDEO_DURATION:
                raise ValueError(
                    tr(
                        "Видео длится {duration:.1f} мин. Лимит — {maximum:.0f} мин.",
                        duration=duration / 60,
                        maximum=MAX_VIDEO_DURATION / 60,
                    )
                )
            self.info = AnimationInfo(
                kind=self._path.suffix.removeprefix(".").upper(),
                source_size=(width, height),
                frame_count=frame_count,
                fps=fps,
                duration=duration,
            )
            self._playback = PlaybackSettings(
                output_fps=max(1, min(MAX_ANIMATION_FPS, round(fps))),
                speed=1.0,
                start=0.0,
                end=duration,
            )
            self._next_timestamp = 0.0
            self._cached_index = -1
            self._cached_image: Image.Image | None = None
        except Exception:
            self._capture.release()
            raise

    @property
    def playback(self) -> PlaybackSettings:
        return self._playback

    def set_playback(self, settings: PlaybackSettings, *, restart: bool = False) -> None:
        if not 1 <= settings.output_fps <= MAX_ANIMATION_FPS:
            raise ValueError(
                tr("FPS должен быть в диапазоне 1–{maximum}.", maximum=MAX_ANIMATION_FPS)
            )
        if not math.isfinite(settings.speed) or not 0.25 <= settings.speed <= 2.0:
            raise ValueError(tr("Скорость должна быть в диапазоне 0,25×–2×."))
        end = min(settings.end, self.info.duration)
        if settings.start < 0 or end <= settings.start:
            raise ValueError(tr("Начало должно быть меньше конца фрагмента."))
        settings = replace(settings, end=end)
        with self._lock:
            previous = self._playback
            self._playback = settings
            segment_changed = (previous.start, previous.end) != (settings.start, settings.end)
            if restart or segment_changed or not math.isfinite(self._next_timestamp):
                self._next_timestamp = settings.start
            else:
                self._next_timestamp = min(
                    max(self._next_timestamp, settings.start),
                    max(settings.start, settings.end - 1.0 / self.info.fps),
                )

    def _read_at(self, index: int) -> np.ndarray:
        position = int(self._capture.get(cv2.CAP_PROP_POS_FRAMES))
        if position != index and not self._capture.set(cv2.CAP_PROP_POS_FRAMES, index):
            raise OSError(tr("Видеодекодер не смог перейти к следующему кадру."))
        ok, frame = self._capture.read()
        if not ok or frame is None:
            raise OSError(tr("Не удалось декодировать кадр видео {index}.", index=index + 1))
        return frame

    def _decode_at(self, index: int) -> Image.Image:
        if index == self._cached_index and self._cached_image is not None:
            return self._cached_image
        try:
            frame = self._read_at(index)
        except OSError:
            start_index = min(int(self._playback.start * self.info.fps), self.info.frame_count - 1)
            if index == start_index:
                raise
            index = start_index
            frame = self._read_at(index)

        height, width = frame.shape[:2]
        _validate_dimensions((width, height), MAX_VIDEO_EDGE, MAX_VIDEO_PIXELS, tr("Кадр видео"))
        if (width, height) != self.info.source_size:
            self.info = replace(self.info, source_size=(width, height))
        target_size = _working_size((width, height), MAX_ANIMATION_WORKING_EDGE)
        if target_size != (width, height):
            frame = cv2.resize(frame, target_size, interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        self._cached_index = index
        self._cached_image = Image.fromarray(rgb)
        return self._cached_image

    def read_next(self) -> DecodedFrame:
        with self._lock:
            playback = self._playback
            timestamp = min(max(self._next_timestamp, playback.start), playback.end)
            if timestamp == playback.start:
                index = math.ceil(timestamp * self.info.fps - 1e-6)
            else:
                index = int(timestamp * self.info.fps + 1e-6)
            index = min(index, self.info.frame_count - 1)
            image = self._decode_at(index)
            self._next_timestamp = timestamp + playback.speed / playback.output_fps
            if self._next_timestamp >= playback.end - 1e-9:
                self._next_timestamp = playback.start
            return DecodedFrame(
                image,
                index,
                1.0 / playback.output_fps,
                index / self.info.fps,
            )

    def close(self) -> None:
        self._capture.release()
        self._cached_image = None


class Mp4Source(VideoSource):
    """Backward-compatible name for the generic video source."""


def open_animation(path: str | Path) -> AnimationSource:
    suffix = Path(path).suffix.lower()
    if suffix == ".gif":
        return GifSource(path)
    if suffix in VIDEO_EXTENSIONS:
        return VideoSource(path)
    raise ValueError(tr("Неподдерживаемый формат анимации или видео."))
