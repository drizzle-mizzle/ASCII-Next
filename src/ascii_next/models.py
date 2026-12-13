from __future__ import annotations

from dataclasses import dataclass, fields
from enum import Enum
from typing import Any

from PIL import Image

from .charsets import DEFAULT_CHARSET
from .i18n import tr
from .setting_specs import POSTERIZE_LEVELS, RENDER_NUMERIC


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


_SETTING_TYPES = {
    "algorithm": Algorithm,
    "resampling": Resampling,
    "dither_method": DitherMethod,
    "autocontrast": bool,
    "invert": bool,
}


@dataclass(frozen=True, slots=True)
class RenderSettings:
    columns: int = RENDER_NUMERIC["columns"].default
    algorithm: Algorithm = Algorithm.CLASSIC
    resampling: Resampling = Resampling.AREA
    dither_method: DitherMethod = DitherMethod.FLOYD_STEINBERG
    charset: str = DEFAULT_CHARSET
    brightness: float = RENDER_NUMERIC["brightness"].default
    contrast: float = RENDER_NUMERIC["contrast"].default
    gamma: float = RENDER_NUMERIC["gamma"].default
    smoothing: float = RENDER_NUMERIC["smoothing"].default
    local_contrast: float = RENDER_NUMERIC["local_contrast"].default
    sharpness: float = RENDER_NUMERIC["sharpness"].default
    posterize_levels: int = 0
    autocontrast: bool = True
    cutoff: float = RENDER_NUMERIC["cutoff"].default
    invert: bool = False
    dither_strength: float = RENDER_NUMERIC["dither_strength"].default
    edge_strength: float = RENDER_NUMERIC["edge_strength"].default
    edge_threshold: float = RENDER_NUMERIC["edge_threshold"].default

    def validate(self) -> None:
        for name, spec in RENDER_NUMERIC.items():
            if not spec.contains(getattr(self, name)):
                if name == "columns":
                    raise ValueError(
                        tr(
                            "Ширина должна быть целым числом от {minimum} до {maximum} символов.",
                            minimum=spec.minimum,
                            maximum=spec.maximum,
                        )
                    )
                raise ValueError(tr("Некорректное значение параметра {name}.", name=name))
        if not isinstance(self.charset, str) or len(set(self.charset)) < 2:
            raise ValueError(tr("Набор должен содержать минимум два разных символа."))
        if any(ord(char) < 32 or ord(char) == 127 for char in self.charset):
            raise ValueError(tr("Набор не должен содержать управляющие символы."))
        if type(self.posterize_levels) is not int or self.posterize_levels not in POSTERIZE_LEVELS:
            raise ValueError(tr("Постеризация должна быть выключена или содержать 2–16 уровней."))
        for name, kind in _SETTING_TYPES.items():
            if not isinstance(getattr(self, name), kind):
                raise ValueError(tr("Некорректное значение параметра {name}.", name=name))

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

        allowed = {field.name for field in fields(cls)}
        cleaned: dict[str, Any] = {}
        for name, value in values.items():
            if name not in allowed:
                continue
            kind = _SETTING_TYPES.get(name)
            if kind is not None and issubclass(kind, Enum):
                try:
                    value = kind(value)
                except (TypeError, ValueError):
                    raise ValueError(
                        tr("Некорректное значение параметра {name}.", name=name)
                    ) from None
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
    ascii_ms: float = 0.0
    preview_ms: float = 0.0
