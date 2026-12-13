from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter

from PySide6.QtWidgets import QApplication, QPlainTextEdit

from ascii_next.image_io import load_image
from ascii_next.models import Algorithm, DitherMethod, RenderSettings
from ascii_next.preview_playback import MAX_LIVE_FILTER_EDGE
from ascii_next.workers import RenderRequest, RenderTask


def main() -> None:
    application = QApplication([])
    view = QPlainTextEdit()
    view.resize(900, 400)
    view.show()
    image = load_image(Path(__file__).parents[1] / "src/ascii_next/assets/default_landscape.png")
    modes = [
        ("classic", Algorithm.CLASSIC, DitherMethod.ORDERED),
        ("Bayer 8x8", Algorithm.DITHERED, DitherMethod.ORDERED),
        ("Floyd-Steinberg", Algorithm.DITHERED, DitherMethod.FLOYD_STEINBERG),
        ("structural", Algorithm.STRUCTURAL, DitherMethod.ORDERED),
    ]
    print("mode            cells   overlay  ASCII ms  overlay ms  Qt ms  total ms")
    for columns in (190, 550):
        for name, algorithm, dither in modes:
            for overlay in (False, True):
                settings = replace(
                    RenderSettings(), columns=columns, algorithm=algorithm, dither_method=dither
                )
                samples = []
                for iteration in range(4):
                    result = []
                    task = RenderTask(
                        RenderRequest(
                            iteration, image, settings, 0.53, overlay, MAX_LIVE_FILTER_EDGE
                        )
                    )
                    task.signals.succeeded.connect(
                        lambda payload, results=result: results.append(payload[1])
                    )
                    task.run()
                    rendered = result[0]
                    started = perf_counter()
                    view.setPlainText(rendered.art.text)
                    application.processEvents()
                    ui = (perf_counter() - started) * 1000
                    if iteration:
                        samples.append(
                            (rendered.ascii_ms, rendered.preview_ms, ui, rendered.elapsed_ms + ui)
                        )
                cells = rendered.art.columns * rendered.art.rows
                values = " ".join(f"{median(sample):9.2f}" for sample in zip(*samples, strict=True))
                print(f"{name:15} {cells:7,} {overlay!s:8} {values}")
    view.close()


if __name__ == "__main__":
    main()
