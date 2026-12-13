"""Common timing and byte-for-byte export checks for the rendering benchmarks."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter_ns
from unittest.mock import patch

from PySide6.QtGui import QFontInfo
from PySide6.QtWidgets import QApplication

from ascii_next import engine
from ascii_next.animation_export import GifExport, export_gif
from ascii_next.fonts import FONT_PRESETS, resolve_font
from ascii_next.image_io import PlaybackSettings
from ascii_next.models import Algorithm, DitherMethod, RenderSettings

ROOT = Path(__file__).resolve().parents[1]
ASPECT = 0.53
SETTINGS = RenderSettings(algorithm=Algorithm.DITHERED, dither_method=DitherMethod.FLOYD_STEINBERG)


def compare_backends(name, repeats, run, signature, *, target, backends):
    """Rotate execution order. Exclude warm-up, patching and checks from timings."""
    samples = {label: [] for label, _ in backends}
    for iteration in range(repeats + 1):
        offset = iteration % len(backends)
        for label, backend in backends[offset:] + backends[:offset]:
            with patch.object(engine, target, backend):
                start = perf_counter_ns()
                result = run()
                elapsed = (perf_counter_ns() - start) / 1e6
            actual = signature(result)
            if not iteration and label == "original":
                expected = actual
            elif actual != expected:
                raise AssertionError(f"{name}: {label} differs from original at run {iteration}")
            if iteration:
                samples[label].append(elapsed)
    original, python, rust = (median(values) for values in samples.values())
    print(
        f"{name:21} {original:10.3f} {python:10.3f} {rust:10.3f}"
        f" {original / python:8.2f}x {original / rust:8.2f}x {python / rust:8.2f}x"
    )


def benchmark_gif(repeats, compare):
    app = QApplication([])
    font = resolve_font(FONT_PRESETS["monospace"])
    font.setPointSize(9)
    print(f"GIF font: {QFontInfo(font).family()}, Qt platform: {app.platformName()}")
    with TemporaryDirectory() as directory:
        destination = Path(directory) / "output.gif"
        request = GifExport(
            ROOT / "docs/images/femme-source.gif",
            destination,
            PlaybackSettings(None, 1, 0, None),
            replace(SETTINGS, columns=190),
            font,
            ASPECT,
            "#F1F1F1",
            "#080808",
            False,
            resolution=(640, 480),
        )
        cancelled = Event().is_set
        compare(
            "GIF 190",
            repeats,
            lambda: export_gif(request, cancelled),
            lambda size: (size, destination.read_bytes()),
        )
