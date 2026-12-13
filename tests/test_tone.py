from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from PIL import Image
from tests.tone_reference import original_prepare_tone

from ascii_next import engine
from ascii_next.models import Algorithm, DitherMethod, RenderSettings, Resampling
from ascii_next.presets import RENDER_PRESETS


@pytest.fixture(params=["python", "rust"])
def backend(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(engine, "_native_prepare_tone", None)
    elif engine._native_prepare_tone is None:
        pytest.skip("Optional native tone mapping is unavailable or disabled")
    return engine._prepare_tone


def assert_exact(backend, image, settings, rows):
    expected = original_prepare_tone(image, settings, rows)
    actual = backend(image, settings, rows)
    assert actual.dtype == expected.dtype == np.float32
    np.testing.assert_array_equal(actual.view(np.uint32), expected.view(np.uint32), strict=True)


def test_all_channel_values_and_flat_images(backend):
    ramp = np.arange(256, dtype=np.uint8)
    pixels = np.zeros((4, 256, 3), dtype=np.uint8)
    for channel in range(3):
        pixels[channel, :, channel] = ramp
    pixels[3] = ramp[:, None]
    image = Image.fromarray(pixels)
    settings = RenderSettings(columns=256, sharpness=0, autocontrast=False, contrast=1.0, gamma=1.0)
    assert_exact(backend, image, settings, 4)
    for color in ("black", "gray", "white"):
        image = Image.new("RGB", (11, 13), color)
        assert_exact(backend, image, RenderSettings(columns=11), 13)


@pytest.mark.parametrize("resampling", list(Resampling))
def test_filters_and_percentiles(backend, resampling):
    rng = np.random.default_rng(42)
    image = Image.fromarray(rng.integers(0, 256, (47, 53, 3), dtype=np.uint8))
    for i, shape in enumerate([(1, 1), (1, 29), (64, 1), (53, 47), (91, 61), (32, 24)]):
        columns, rows = shape
        for cutoff in (0, 1, 1.55, 20):
            settings = RenderSettings(
                columns=columns,
                resampling=resampling,
                smoothing=0.37,
                local_contrast=0.61,
                sharpness=0.85,
                contrast=1.13,
                brightness=-0.08,
                gamma=1.15,
                cutoff=cutoff,
            )
            frame = image.convert(("RGB", "RGBA", "L", "P", "CMYK", "1")[i])
            assert_exact(backend, frame, settings, rows)
            assert_exact(
                backend,
                frame,
                replace(settings, autocontrast=False, posterize_levels=16, invert=True),
                rows,
            )


def test_text_and_preview_match_original(backend, monkeypatch):
    rng = np.random.default_rng(99)
    image = Image.fromarray(rng.integers(0, 256, (117, 243, 3), dtype=np.uint8))
    settings = [preset for _, preset in RENDER_PRESETS.values()]
    settings.append(
        RenderSettings(algorithm=Algorithm.DITHERED, dither_method=DitherMethod.ORDERED)
    )
    for preset in settings:
        with monkeypatch.context() as patch:
            patch.setattr(engine, "_prepare_tone", original_prepare_tone)
            art = engine.render_ascii(image, preset, 0.53)
            preview = engine.render_processed_preview(image, preset)
        assert engine.render_ascii(image, preset, 0.53) == art
        actual = engine.render_processed_preview(image, preset)
        assert (actual.mode, actual.size, actual.tobytes()) == (
            preview.mode,
            preview.size,
            preview.tobytes(),
        )
