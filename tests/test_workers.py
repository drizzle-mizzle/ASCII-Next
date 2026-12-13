from __future__ import annotations

import time
from threading import Event

import pytest
from PIL import Image
from tests.support import wait_until

import ascii_next.workers as workers
from ascii_next.engine import RenderCancelled, render_ascii
from ascii_next.models import Algorithm, RenderSettings
from ascii_next.workers import RenderController


def test_floyd_steinberg_honors_cancellation() -> None:
    settings = RenderSettings(columns=32, algorithm=Algorithm.DITHERED)
    image = Image.linear_gradient("L").resize((64, 64)).convert("RGB")
    with pytest.raises(RenderCancelled):
        render_ascii(image, settings, 0.5, cancelled=lambda: True)


def test_controller_cancels_the_active_task(app, monkeypatch) -> None:
    started = Event()

    def blocking_render(image, settings, cell_aspect, cancelled):
        started.set()
        while not cancelled():
            time.sleep(0.005)
        raise RenderCancelled

    monkeypatch.setattr(workers, "render_ascii", blocking_render)
    controller = RenderController()
    results = []
    errors = []
    controller.resultReady.connect(results.append)
    controller.renderingError.connect(errors.append)
    try:
        controller.request(Image.new("RGB", (64, 64)), RenderSettings(), 0.5)
        wait_until(app, started.is_set)
        controller.invalidate()
        wait_until(app, lambda: not controller._running)
        assert results == []
        assert errors == []
    finally:
        controller.shutdown()


def test_controller_can_skip_processed_preview(app) -> None:
    controller = RenderController()
    results = []
    controller.resultReady.connect(results.append)
    try:
        controller.request(
            Image.new("RGB", (64, 64), "gray"),
            RenderSettings(columns=16),
            0.5,
            include_preview=False,
        )
        wait_until(app, lambda: len(results) == 1)
        assert results[0].processed_preview is None

        controller.request(
            Image.new("RGB", (64, 64), "gray"),
            RenderSettings(columns=16),
            0.5,
            include_preview=True,
        )
        wait_until(app, lambda: len(results) == 2)
        assert results[1].processed_preview is not None
    finally:
        controller.shutdown()
