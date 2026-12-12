from __future__ import annotations

from dataclasses import replace

from .models import Algorithm, DitherMethod, RenderSettings, Resampling


_BASE = RenderSettings()

PRESETS: dict[str, tuple[str, RenderSettings]] = {
    "universal": (
        "Универсальный",
        replace(
            _BASE,
            algorithm=Algorithm.CLASSIC,
            resampling=Resampling.AREA,
            charset=" .:-=+*#%@",
            contrast=1.1,
            sharpness=0.2,
            autocontrast=True,
        ),
    ),
    "cinema": (
        "Кино",
        replace(
            _BASE,
            algorithm=Algorithm.DITHERED,
            resampling=Resampling.LANCZOS,
            dither_method=DitherMethod.FLOYD_STEINBERG,
            charset=" .,:;irsXA253hMHGS#9B&@",
            contrast=1.05,
            sharpness=0.15,
            dither_strength=0.75,
            autocontrast=True,
        ),
    ),
    "anime": (
        "Аниме",
        replace(
            _BASE,
            algorithm=Algorithm.STRUCTURAL,
            resampling=Resampling.AREA,
            charset=" .:-=+*#%@",
            contrast=1.2,
            gamma=1.05,
            sharpness=0.45,
            edge_strength=1.4,
            edge_threshold=0.12,
            autocontrast=True,
        ),
    ),
    "pixel_art": (
        "Пиксель-арт",
        replace(
            _BASE,
            algorithm=Algorithm.CLASSIC,
            resampling=Resampling.NEAREST,
            charset=" .:+#@",
            contrast=1.15,
            sharpness=0.0,
            autocontrast=False,
        ),
    ),
}
