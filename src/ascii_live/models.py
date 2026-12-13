from __future__ import annotations

import math
from dataclasses import dataclass, fields
from enum import Enum
from typing import Any

from PIL import Image

from .i18n import tr


class Algorithm(str, Enum):
    CLASSIC = "classic"
    DITHERED = "dithered"
    STRUCTURAL = "structural"


class Resampling(str, Enum):
    AREA = "area"
    LANCZOS = "lanczos"
    NEAREST = "nearest"


class DitherMethod(str, Enum):
    ORDERED = "ordered"
    FLOYD_STEINBERG = "floyd_steinberg"


@dataclass(frozen=True, slots=True)
class RenderSettings:
    columns: int = 120
    algorithm: Algorithm = Algorithm.CLASSIC
    resampling: Resampling = Resampling.AREA
    dither_method: DitherMethod = DitherMethod.FLOYD_STEINBERG
    charset: str = " .:-=+*#%@"
    brightness: float = 0.0
    contrast: float = 1.1
    gamma: float = 1.0
    smoothing: float = 0.0
    local_contrast: float = 0.0
    sharpness: float = 0.2
    posterize_levels: int = 0
    autocontrast: bool = True
    cutoff: float = 1.0
    invert: bool = False
    dither_strength: float = 0.75
    edge_strength: float = 1.4
    edge_threshold: float = 0.12

    def validate(self) -> None:
        if (
            isinstance(self.columns, bool)
            or not isinstance(self.columns, int)
            or not 1 <= self.columns <= 1000
        ):
            raise ValueError(tr("Ширина должна быть целым числом от 1 до 1000 символов."))
        if len(self.charset) < 2 or len(set(self.charset)) < 2:
            raise ValueError(tr("Набор должен содержать минимум два разных символа."))
        if any(ord(char) < 32 or ord(char) == 127 for char in self.charset):
            raise ValueError(tr("Набор не должен содержать управляющие символы."))

        ranges = {
            "brightness": (-1.0, 1.0),
            "contrast": (0.05, 5.0),
            "gamma": (0.1, 5.0),
            "smoothing": (0.0, 1.0),
            "local_contrast": (0.0, 1.0),
            "sharpness": (0.0, 3.0),
            "cutoff": (0.0, 20.0),
            "dither_strength": (0.0, 2.0),
            "edge_strength": (0.0, 5.0),
            "edge_threshold": (0.001, 1.0),
        }
        for name, (minimum, maximum) in ranges.items():
            value = getattr(self, name)
            if not math.isfinite(value) or not minimum <= value <= maximum:
                raise ValueError(tr("Некорректное значение параметра {name}.", name=name))
        if not isinstance(self.posterize_levels, int) or (
            self.posterize_levels != 0 and not 2 <= self.posterize_levels <= 16
        ):
            raise ValueError(tr("Постеризация должна быть выключена или содержать 2–16 уровней."))

    def to_dict(self) -> dict[str, Any]:
        return {
            field.name: getattr(self, field.name).value
            if isinstance(getattr(self, field.name), Enum)
            else getattr(self, field.name)
            for field in fields(self)
        }

    @classmethod
    def from_dict(cls, values: dict[str, Any]) -> RenderSettings:
        if not isinstance(values, dict):
            raise ValueError(tr("Настройки должны быть объектом."))

        enum_types = {
            "algorithm": Algorithm,
            "resampling": Resampling,
            "dither_method": DitherMethod,
        }
        allowed = {field.name for field in fields(cls)}
        cleaned: dict[str, Any] = {}
        for name, value in values.items():
            if name not in allowed:
                continue
            if name in enum_types:
                value = enum_types[name](value)
            cleaned[name] = value

        settings = cls(**cleaned)
        settings.validate()
        return settings


@dataclass(frozen=True, slots=True)
class AsciiArt:
    text: str
    columns: int
    rows: int

    @property
    def lines(self) -> list[str]:
        return self.text.split("\n")


@dataclass(frozen=True, slots=True)
class RenderResult:
    art: AsciiArt
    elapsed_ms: float
    processed_preview: Image.Image | None = None
