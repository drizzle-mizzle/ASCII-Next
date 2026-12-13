from __future__ import annotations

import numpy as np
import pytest
from PIL import Image, ImageDraw

from ascii_next.engine import calculate_grid, render_ascii, render_processed_preview
from ascii_next.models import (
    Algorithm,
    DitherMethod,
    RenderSettings,
    Resampling,
)
from ascii_next.presets import RENDER_PRESETS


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


@pytest.mark.parametrize("columns", [20.5, True, "120", None])
def test_columns_must_be_an_integer(columns) -> None:
    with pytest.raises(ValueError, match="целым числом"):
        RenderSettings(columns=columns).validate()


@pytest.mark.parametrize("columns", [20.5, True])
def test_columns_type_is_validated_during_deserialization(columns) -> None:
    values = RenderSettings().to_dict()
    values["columns"] = columns
    with pytest.raises(ValueError, match="целым числом"):
        RenderSettings.from_dict(values)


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


@pytest.mark.parametrize("preset_key", list(RENDER_PRESETS))
def test_all_presets_render(preset_key: str) -> None:
    _, preset = RENDER_PRESETS[preset_key]
    settings = RenderSettings.from_dict({**preset.to_dict(), "columns": 24})
    art = render_ascii(gradient_image(), settings, 0.5)
    assert art.columns == 24
    assert art.rows == 6
    assert art.text


def neutral_preview_settings(**changes) -> RenderSettings:
    values = {"contrast": 1.0, "sharpness": 0.0, "autocontrast": False}
    values.update(changes)
    return RenderSettings(**values)


def test_smoothing_reduces_fine_texture() -> None:
    rng = np.random.default_rng(7)
    pixels = np.clip(rng.normal(128, 12, (64, 64)), 0, 255).astype(np.uint8)
    image = Image.fromarray(pixels, "L").convert("RGB")
    original = np.asarray(
        render_processed_preview(image, neutral_preview_settings()), dtype=np.float32
    )
    smoothed = np.asarray(
        render_processed_preview(image, neutral_preview_settings(smoothing=1.0)),
        dtype=np.float32,
    )
    assert smoothed.std() < original.std() * 0.75
    assert smoothed.min() >= 0
    assert smoothed.max() <= 255


def test_local_contrast_expands_low_contrast_details() -> None:
    pixels = np.linspace(70, 110, 128 * 64, dtype=np.uint8).reshape(64, 128)
    image = Image.fromarray(pixels, "L").convert("RGB")
    original = np.asarray(
        render_processed_preview(image, neutral_preview_settings()), dtype=np.float32
    )
    enhanced = np.asarray(
        render_processed_preview(image, neutral_preview_settings(local_contrast=1.0)),
        dtype=np.float32,
    )
    assert np.ptp(enhanced) > np.ptp(original) * 1.2
    assert enhanced.min() >= 0
    assert enhanced.max() <= 255


def test_posterization_limits_tone_levels() -> None:
    image = gradient_image(128, 64)
    preview = render_processed_preview(image, neutral_preview_settings(posterize_levels=4))
    assert set(np.unique(np.asarray(preview))) <= {0, 85, 170, 255}


def test_processed_preview_size_mode_and_inversion() -> None:
    image = Image.new("RGB", (2, 1))
    image.putpixel((0, 0), (0, 0, 0))
    image.putpixel((1, 0), (255, 255, 255))
    normal = render_processed_preview(image, neutral_preview_settings())
    inverted = render_processed_preview(image, neutral_preview_settings(invert=True))
    assert normal.mode == "L"
    assert normal.size == (2, 1)
    assert np.asarray(normal).ravel().tolist() == [0, 255]
    assert np.asarray(inverted).ravel().tolist() == [255, 0]

    large = render_processed_preview(
        Image.new("RGB", (2000, 1000), "gray"), neutral_preview_settings()
    )
    assert large.size == (1400, 700)


@pytest.mark.parametrize(
    "values",
    [
        {"smoothing": -0.01},
        {"smoothing": 1.01},
        {"local_contrast": -0.01},
        {"local_contrast": 1.01},
        {"posterize_levels": 1},
        {"posterize_levels": 17},
        {"posterize_levels": 2.5},
    ],
)
def test_new_processing_settings_are_validated(values: dict) -> None:
    with pytest.raises(ValueError):
        RenderSettings(**values).validate()


def test_processing_settings_round_trip_and_legacy_defaults() -> None:
    original = RenderSettings(smoothing=0.65, local_contrast=0.4, posterize_levels=6)
    assert RenderSettings.from_dict(original.to_dict()) == original

    legacy = original.to_dict()
    for name in ("smoothing", "local_contrast", "posterize_levels"):
        legacy.pop(name)
    restored = RenderSettings.from_dict(legacy)
    assert restored.smoothing == 0.0
    assert restored.local_contrast == 0.0
    assert restored.posterize_levels == 0
