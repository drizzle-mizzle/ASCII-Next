from __future__ import annotations

from dataclasses import replace
from itertools import product

import numpy as np
import pytest
from PIL import Image
from tests.floyd_reference import original_floyd_steinberg

from ascii_next import engine
from ascii_next.charsets import CHARSET_PRESETS
from ascii_next.presets import RENDER_PRESETS


@pytest.fixture(params=["python", "rust"])
def backend(request, monkeypatch):
    if request.param == "python":
        monkeypatch.setattr(engine, "_native_floyd_steinberg", None)
    elif engine._native_floyd_steinberg is None:
        pytest.skip("Optional ascii-next-native extension is unavailable or disabled")
    return engine._floyd_steinberg


def test_indices_match_original(backend):
    rng = np.random.default_rng(42)
    shapes = [(1, 1), (1, 31), (19, 1), (3, 7), (30, 12), (30, 64)]
    for shape, levels, strength in product(shapes, (2, 3, 7, 23, 256), (0, 0.75, 1, 2)):
        tone = rng.random(shape, dtype=np.float32)
        tone.ravel()[::4] = 0.5
        before = tone.copy()
        expected = original_floyd_steinberg(tone, levels, strength)
        actual = backend(tone, levels, strength)
        np.testing.assert_array_equal(
            actual, expected, strict=True, err_msg=f"{shape=} {levels=} {strength=}"
        )
        np.testing.assert_array_equal(tone, before, strict=True)


def test_ties_clipping_and_strided_input(backend):
    tone = np.array([[-0.5, 0.125, 0.375, 0.625, 0.875, 1.5]], dtype=np.float32)
    assert backend(tone, 5, 0).tolist() == [[0, 0, 2, 2, 4, 4]]
    samples = np.vstack([np.nextafter(tone, 0.0), tone, np.nextafter(tone, 2.0)])
    samples.flags.writeable = False
    for view in (samples, samples.T, samples[::-1, ::-2], samples.astype(np.float64)):
        np.testing.assert_array_equal(
            backend(view, 5, 0.95), original_floyd_steinberg(view, 5, 0.95), strict=True
        )
    with pytest.raises(ValueError, match="NaN"):
        backend(np.array([[np.nan]], dtype=np.float32), 5, 1)


def test_cancellation_and_callback_exceptions(backend):
    tone = np.full((8, 24), 0.5, dtype=np.float32)
    calls = 0

    def cancel():
        nonlocal calls
        calls += 1
        return calls == 3

    def fail():
        raise RuntimeError("callback failed")

    with pytest.raises(engine.RenderCancelled):
        backend(tone, 3, 1, cancel)
    assert calls == 3
    with pytest.raises(RuntimeError, match="callback failed"):
        backend(tone, 3, 1, fail)


def test_cinema_text_matches_original(backend, monkeypatch):
    rng = np.random.default_rng(123)
    image = Image.fromarray(rng.integers(0, 256, (93, 143, 3), dtype=np.uint8))
    cinema = RENDER_PRESETS["cinema"][1]
    for charset in (cinema.charset, CHARSET_PRESETS["braille"][1], " ░░█🙂"):
        settings = replace(cinema, columns=191, charset=charset, dither_strength=0.85)
        with monkeypatch.context() as patch:
            patch.setattr(engine, "_floyd_steinberg", original_floyd_steinberg)
            expected = engine.render_ascii(image, settings, 0.53)
        assert engine.render_ascii(image, settings, 0.53) == expected
