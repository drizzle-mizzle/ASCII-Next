from __future__ import annotations

import numpy as np
import pytest
from PIL import Image, ImageDraw

from ascii_live.engine import calculate_grid, render_ascii
from ascii_live.models import (
    Algorithm,
    DitherMethod,
    RenderSettings,
    Resampling,
)
from ascii_live.presets import PRESETS


def gradient_image(width: int = 256, height: int = 128) -> Image.Image:
    return Image.linear_gradient("L").resize((width, height)).convert("RGB")


def test_grid_compensates_for_tall_character_cells() -> None:
    assert calculate_grid((1000, 500), 100, 0.5) == (100, 25)
    assert calculate_grid((1000, 1000), 80, 0.6) == (80, 48)
    assert calculate_grid((10000, 1), 120, 0.5) == (120, 1)


def test_classic_output_has_exact_dimensions_and_charset() -> None:
    settings = RenderSettings(columns=40, autocontrast=False)
    art = render_ascii(gradient_image(), settings, 0.5)
    assert art.columns == 40
    assert art.rows == 10
    assert len(art.lines) == 10
    assert all(len(line) == 40 for line in art.lines)
    assert set(art.text) <= set(settings.charset + "\n")
    assert art.lines[0] != art.lines[-1]


@pytest.mark.parametrize(
    ("gray", "expected"),
    [(0, " "), (255, "@")],
)
def test_solid_extremes(gray: int, expected: str) -> None:
    image = Image.new("RGB", (8, 8), (gray, gray, gray))
    settings = RenderSettings(
        columns=8,
        charset=" @",
        autocontrast=False,
        contrast=1.0,
        sharpness=0.0,
    )
    art = render_ascii(image, settings, 0.5)
    assert art.rows == 4
    assert art.text == "\n".join([expected * 8] * 4)


@pytest.mark.parametrize("method", list(DitherMethod))
def test_dithering_is_deterministic(method: DitherMethod) -> None:
    rng = np.random.default_rng(42)
    pixels = rng.integers(0, 256, size=(48, 96, 3), dtype=np.uint8)
    image = Image.fromarray(pixels, "RGB")
    settings = RenderSettings(
        columns=32,
        algorithm=Algorithm.DITHERED,
        dither_method=method,
        dither_strength=0.8,
    )
    first = render_ascii(image, settings, 0.5)
    second = render_ascii(image, settings, 0.5)
    assert first == second
    assert set(first.text) <= set(settings.charset + "\n")


def test_structural_mode_detects_vertical_contour() -> None:
    image = Image.new("RGB", (64, 64), "black")
    draw = ImageDraw.Draw(image)
    draw.rectangle((32, 0, 63, 63), fill="white")
    settings = RenderSettings(
        columns=16,
        algorithm=Algorithm.STRUCTURAL,
        autocontrast=False,
        sharpness=0.0,
        edge_strength=2.0,
        edge_threshold=0.05,
    )
    art = render_ascii(image, settings, 0.5)
    assert "|" in art.text


def test_invalid_charset_is_rejected() -> None:
    with pytest.raises(ValueError, match="два разных"):
        render_ascii(
            gradient_image(),
            RenderSettings(columns=20, charset="   "),
            0.5,
        )
    with pytest.raises(ValueError, match="управляющие"):
        render_ascii(
            gradient_image(),
            RenderSettings(columns=20, charset=" .\n@"),
            0.5,
        )


def test_settings_round_trip() -> None:
    original = RenderSettings(
        columns=77,
        algorithm=Algorithm.STRUCTURAL,
        resampling=Resampling.NEAREST,
        dither_method=DitherMethod.ORDERED,
        charset=" .#@",
        invert=True,
    )
    restored = RenderSettings.from_dict(original.to_dict())
    assert restored == original


@pytest.mark.parametrize("preset_key", list(PRESETS))
def test_all_presets_render(preset_key: str) -> None:
    _, preset = PRESETS[preset_key]
    settings = RenderSettings.from_dict({**preset.to_dict(), "columns": 24})
    art = render_ascii(gradient_image(), settings, 0.5)
    assert art.columns == 24
    assert art.rows == 6
    assert art.text
