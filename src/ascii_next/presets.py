from __future__ import annotations

from dataclasses import replace

from .charsets import CHARSET_PRESETS
from .models import Algorithm, DitherMethod, RenderSettings, Resampling

_BASE = RenderSettings()

RENDER_PRESETS: dict[str, tuple[str, RenderSettings]] = {
    "universal": ("Универсальный", _BASE),
    "cinema": (
        "Кино",
        replace(
            _BASE,
            algorithm=Algorithm.DITHERED,
            resampling=Resampling.LANCZOS,
            dither_method=DitherMethod.FLOYD_STEINBERG,
            charset=CHARSET_PRESETS["ascii_detailed"][1],
            contrast=1.05,
            gamma=1.0,
            sharpness=0.15,
        ),
    ),
    "anime": (
        "Аниме",
        replace(
            _BASE,
            algorithm=Algorithm.STRUCTURAL,
            charset=CHARSET_PRESETS["ascii_classic"][1],
            contrast=1.2,
            gamma=1.05,
            sharpness=0.45,
        ),
    ),
    "pixel_art": (
        "Пиксель-арт",
        replace(
            _BASE,
            resampling=Resampling.NEAREST,
            charset=" .:+#@",
            contrast=1.15,
            gamma=1.0,
            sharpness=0.0,
            autocontrast=False,
        ),
    ),
}
