from __future__ import annotations

from dataclasses import dataclass, field

from .charsets import CHARSET_PRESETS, charset_preset_key
from .fonts import FONT_PRESETS, normalize_font_preset
from .i18n import tr
from .models import RenderSettings
from .setting_specs import DEFAULT_FONT_PRESET, DEFAULT_GRID_VISIBLE, FONT_SIZE


@dataclass(frozen=True, slots=True)
class EditorSettings:
    render: RenderSettings = field(default_factory=RenderSettings)
    charset_preset: str | None = None
    font_family: str = ""
    font_preset: str | None = DEFAULT_FONT_PRESET
    font_size: int = FONT_SIZE.default
    grid_visible: bool = DEFAULT_GRID_VISIBLE

    def to_dict(self) -> dict:
        return {
            "render": self.render.to_dict(),
            "charset_preset": self.charset_preset,
            "font_family": self.font_family,
            "font_preset": self.font_preset,
            "font_size": self.font_size,
            "grid_visible": self.grid_visible,
        }

    @classmethod
    def from_dict(cls, values: dict) -> EditorSettings:
        if not isinstance(values, dict):
            raise ValueError(tr("Настройки должны быть объектом."))
        render = RenderSettings.from_dict(values.get("render"))
        family = values.get("font_family", "")
        font = normalize_font_preset(values.get("font_preset", DEFAULT_FONT_PRESET))
        size = values.get("font_size", FONT_SIZE.default)
        grid = values.get("grid_visible", DEFAULT_GRID_VISIBLE)
        charset = values.get("charset_preset", charset_preset_key(render.charset))
        if (
            not isinstance(family, str)
            or not FONT_SIZE.contains(size)
            or type(grid) is not bool
            or not _valid_key(font, FONT_PRESETS)
            or not _valid_key(charset, CHARSET_PRESETS)
            or (charset is not None and CHARSET_PRESETS[charset][1] != render.charset)
        ):
            raise ValueError(tr("Некорректные настройки пресета."))
        return cls(render, charset, family, font, size, grid)


def _valid_key(key: object, options: dict) -> bool:
    return key is None or (isinstance(key, str) and key in options)
