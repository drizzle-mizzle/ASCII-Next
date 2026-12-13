"""Compare all three Floyd-Steinberg implementations and check every output."""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from functools import partial
from pathlib import Path
from threading import Event

if not __package__:
    # Also support running the script by path from the source checkout.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.benchmark_backends import ASPECT, ROOT, SETTINGS, benchmark_gif, compare_backends
from tests.floyd_reference import original_floyd_steinberg

from ascii_next import engine
from ascii_next.image_io import load_image
from ascii_next.preview_playback import MAX_LIVE_FILTER_EDGE
from ascii_next.workers import RenderRequest, execute_render

BACKENDS = [
    ("original", original_floyd_steinberg),
    ("python", engine._floyd_steinberg_python),
    ("rust", engine._floyd_steinberg),
]
compare = partial(compare_backends, target="_floyd_steinberg", backends=BACKENDS)


def benchmark_render(image, columns, repeats):
    settings = replace(SETTINGS, columns=columns)
    _, rows = engine.calculate_grid(image.size, columns, ASPECT)
    tone = engine._prepare_tone(image, settings, rows)
    cancelled = Event().is_set
    compare(
        f"kernel {columns}",
        repeats,
        lambda: engine._floyd_steinberg(
            tone, len(settings.charset), settings.dither_strength, cancelled
        ),
        lambda indices: (indices.shape, indices.dtype, indices.tobytes()),
    )
    compare(
        f"ASCII {columns}",
        repeats,
        lambda: engine.render_ascii(image, settings, ASPECT, cancelled=cancelled),
        lambda art: art,
    )
    request = RenderRequest(0, image, settings, ASPECT, True, MAX_LIVE_FILTER_EDGE)
    compare(
        f"overlay {columns}",
        repeats,
        lambda: execute_render(request, cancelled),
        lambda result: (result.art, result.processed_preview.tobytes()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--gif", action="store_true", help="Include full GIF export using Qt")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if engine._native_floyd_steinberg is None:
        parser.error("Enable the Rust extension first (uv pip install ./native)")
    image = load_image(ROOT / "src/ascii_next/assets/default_landscape.png")
    print(f"Median ms ({args.repeats} samples). Speedups relative to original and Python.")
    print("case                    original     python       rust   py/orig   rs/orig     rs/py")
    for columns in (120, 190, 550):
        benchmark_render(image, columns, args.repeats)
    if args.gif:
        benchmark_gif(args.repeats, compare)
    print("All measured outputs matched the original exactly.")


if __name__ == "__main__":
    main()
