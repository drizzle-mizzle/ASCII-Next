from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace
from threading import Lock
from typing import Protocol, runtime_checkable

from PIL import Image

from ..i18n import tr
from ..setting_specs import is_finite_number

MAX_ANIMATION_FPS = 15
MIN_FRAME_INTERVAL = 1.0 / MAX_ANIMATION_FPS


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
    alpha: Image.Image | None = None


@dataclass(frozen=True, slots=True)
class PlaybackSettings:
    output_fps: int
    speed: float
    start: float
    end: float | None


@runtime_checkable
class PlaybackControllable(Protocol):
    @property
    def playback(self) -> PlaybackSettings: ...

    def set_playback(self, settings: PlaybackSettings, *, restart: bool = False) -> None: ...


class AnimationSource(ABC):
    info: AnimationInfo

    @abstractmethod
    def read_next(self) -> DecodedFrame:
        """Decode one frame without retaining previous frames."""

    @abstractmethod
    def close(self) -> None:
        """Release the underlying decoder."""


class TimedAnimationSource(AnimationSource):
    def _initialize_playback(self, output_fps: int, loop: bool) -> None:
        self._loop = loop
        self._playback = PlaybackSettings(output_fps, 1, 0, self.info.duration)
        self._settings_lock = Lock()
        self._pending_playback: tuple[PlaybackSettings, bool] | None = None
        self._next_timestamp = 0.0
        self._jump_pending = False
        self._ended = False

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
            or end > 2**53
        ):
            raise ValueError(tr("Начало должно быть меньше конца фрагмента."))
        if start > 2**53 or (end is None and start != 0):
            raise ValueError(tr("Начало должно быть меньше конца фрагмента."))
        with self._settings_lock:
            previous, pending_restart = self._pending_playback or (self._playback, False)
            segment_changed = (previous.start, previous.end) != (start, end)
            self._pending_playback = (
                replace(settings, end=end),
                (restart or pending_restart or segment_changed),
            )

    def _playback_position(self) -> tuple[PlaybackSettings, float]:
        with self._settings_lock:
            if self._pending_playback is not None:
                self._playback, restart = self._pending_playback
                self._pending_playback = None
                if restart:
                    self._next_timestamp = self._playback.start
                    self._jump_pending = True
                    self._ended = False
            if self._ended:
                raise EOFError
            return self._playback, self._next_timestamp

    def _advance(self, playback: PlaybackSettings, timestamp: float, next_time: float) -> float:
        end = playback.end if playback.end is not None else self.info.duration
        self._next_timestamp = next_time
        if end is not None and next_time >= end - 1e-9:
            next_time = end
            if self._loop:
                self._next_timestamp = playback.start
                self._jump_pending = True
            else:
                self._ended = True
        return (next_time - timestamp) / playback.speed
