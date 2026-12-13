"""Compare tone mapping, keeping the rest of the rendering pipeline fixed."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from functools import partial
from pathlib import Path
from threading import Event

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.benchmark_backends import ASPECT, ROOT, SETTINGS, benchmark_gif, compare_backends
from tests.tone_reference import original_prepare_tone

from ascii_next import engine
from ascii_next.image_io import load_image
from ascii_next.models import RenderSettings
from ascii_next.preview_playback import MAX_LIVE_FILTER_EDGE
from ascii_next.workers import RenderRequest, execute_render

BACKENDS = [
    ("original", original_prepare_tone),
    ("python", engine._prepare_tone_python),
    ("rust", engine._prepare_tone),
]
compare = partial(compare_backends, target="_prepare_tone", backends=BACKENDS)


def benchmark_tone(image, repeats):
    base = RenderSettings(columns=image.width)
    cases = [
        ("tone 120x40", replace(base, columns=120), 40),
        ("tone 550x181", replace(base, columns=550), 181),
        ("tone 512x319", replace(base, columns=512), 319),
        ("tone 900x560", base, image.height),
        ("no auto 900x560", replace(base, autocontrast=False), image.height),
        ("filters 900x560", replace(base, smoothing=0.4, local_contrast=0.6), image.height),
    ]
    for label, settings, rows in cases:
        compare(
            label,
            repeats,
            lambda s=settings, h=rows: engine._prepare_tone(image, s, h),
            lambda tone: (tone.shape, tone.dtype, tone.tobytes()),
        )


def benchmark_render(image, repeats):
    cancelled = Event().is_set
    for label, settings in (
        ("classic 120", RenderSettings()),
        ("Floyd 550", replace(SETTINGS, columns=550)),
    ):
        request = RenderRequest(0, image, settings, ASPECT, True, MAX_LIVE_FILTER_EDGE)
        compare(
            label,
            repeats,
            lambda job=request: execute_render(job, cancelled),
            lambda result: (result.art, result.processed_preview.tobytes()),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--gif", action="store_true", help="Include full GIF export using Qt")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if engine._native_prepare_tone is None or engine._native_floyd_steinberg is None:
        parser.error("Enable both Rust functions first (uv pip install --reinstall ./native)")
    image = load_image(ROOT / "src/ascii_next/assets/default_landscape.png")
    print(f"Median ms ({args.repeats} samples). Only _prepare_tone varies.")
    print("case                    original     python       rust   py/orig   rs/orig     rs/py")
    benchmark_tone(image, args.repeats)
    benchmark_render(image, args.repeats)
    if args.gif:
        benchmark_gif(args.repeats, compare)
    print("All measured outputs matched the original exactly.")


if __name__ == "__main__":
    main()
