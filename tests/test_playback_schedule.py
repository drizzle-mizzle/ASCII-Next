from __future__ import annotations

from threading import Event

import pytest
from PIL import Image
from PySide6.QtCore import QCoreApplication, QEvent
from tests.support import process_events_for, wait_until

import ascii_next.media_session as media_session
from ascii_next.animation import AnimationPlayer
from ascii_next.image_io import AnimationInfo, AnimationSource, DecodedFrame
from ascii_next.media_session import MediaSessionController
from ascii_next.preview_playback import PreviewPlaybackController


class Source(AnimationSource):
    info = AnimationInfo("TEST", (24, 16), 3, 60, 0.05)

    def __init__(self, gate: Event | None = None) -> None:
        self.started = Event()
        self.closed = Event()
        self.gate = gate
        self.reads = 0

    def read_next(self) -> DecodedFrame:
        self.started.set()
        if self.gate is not None and not self.gate.wait(5):
            raise TimeoutError
        assert not self.closed.is_set()
        index = self.reads % 3
        self.reads += 1
        return DecodedFrame(Image.new("RGB", self.info.source_size), index, 1 / 60, index / 60)

    def close(self) -> None:
        self.closed.set()


def test_deadlines_backpressure_and_measured_lateness(app) -> None:
    now = [0.0]
    source = Source()
    player = AnimationPlayer(clock=lambda: now[0])
    frames = []
    presentations = []
    player.frameReady.connect(frames.append)

    def presented() -> None:
        presentations.append(now[0])

    try:
        player.set_source(source)
        wait_until(app, lambda: len(frames) == 1)
        process_events_for(app, 0.02)
        assert source.reads == 1
        player.submit_presentation(presented)
        wait_until(app, lambda: len(frames) == 2)
        player.submit_presentation(presented)
        assert presentations == [0]
        now[0] = 1 / 60
        player._present()
        assert player.actual_fps == pytest.approx(60)

        wait_until(app, lambda: len(frames) == 3)
        now[0] = 0.3
        player.submit_presentation(presented)
        assert player.actual_fps == pytest.approx(1 / (0.3 - 1 / 60))
        assert player._decode_timer.interval() >= 65
        wait_until(app, lambda: len(frames) == 4)
        assert [frame.index for frame in frames] == [0, 1, 2, 0]
        player.submit_presentation(presented)
        assert len(presentations) == 3
        player.pause()
        assert player.actual_fps is None
        assert len(presentations) == 4
        frozen = source.reads
        process_events_for(app, 0.02)
        assert source.reads == frozen
        player.play()
        wait_until(app, lambda: len(frames) == 5)
        player.submit_presentation(presented)
        assert len(presentations) == 5
    finally:
        player.shutdown()
    wait_until(app, source.closed.is_set)


def test_rapid_replacement_and_shutdown_keep_active_decoder_owned(app) -> None:
    gate = Event()
    old, bypassed, newest = Source(gate), Source(), Source()
    player = AnimationPlayer()
    frames = []
    player.frameReady.connect(frames.append)
    try:
        player.set_source(old)
        wait_until(app, old.started.is_set)
        player.set_source(bypassed)
        player.set_source(newest)
        assert not old.closed.is_set()
        assert bypassed.closed.is_set()
        assert newest.reads == 0
        assert not frames
        player.shutdown()
        assert not old.closed.is_set()
        assert newest.closed.is_set()
        player.deleteLater()
        QCoreApplication.sendPostedEvents(player, QEvent.Type.DeferredDelete)
    finally:
        gate.set()
        if not newest.closed.is_set():
            player.shutdown()
    wait_until(app, old.closed.is_set)
    assert not frames


def test_minimization_resumes_previously_playing_source(app) -> None:
    player = PreviewPlaybackController()
    source = Source()
    try:
        player.player.set_source(source)
        player.set_minimized(True)
        player.set_minimized(True)
        assert not player.player.is_playing
        player.set_minimized(False)
        assert player.player.is_playing
        player.player.pause()
        player.set_minimized(True)
        player.set_minimized(False)
        assert not player.player.is_playing
    finally:
        player.shutdown()


def test_media_open_coalesces_replacements_and_releases_late_source(
    app, tmp_path, monkeypatch
) -> None:
    gate, entered = Event(), Event()
    old = Source()
    paths = []

    def open_media(path, *, cancelled):
        paths.append(path.name)
        if path.name == "old.mp4":
            entered.set()
            assert gate.wait(5)
            return old
        return Source()

    monkeypatch.setattr(media_session, "load_media", open_media)
    controller = MediaSessionController()
    results = []
    controller.loaded.connect(results.append)
    try:
        controller.open(tmp_path / "old.mp4")
        wait_until(app, entered.is_set)
        controller.open(tmp_path / "bypassed.mp4")
        controller.open(tmp_path / "new.mp4")
        assert paths == ["old.mp4"]
        assert not old.closed.is_set()
        gate.set()
        wait_until(app, lambda: len(results) == 1)
        assert old.closed.is_set()
        assert paths == ["old.mp4", "new.mp4"]
        assert results[0].path.name == "new.mp4"
        results[0].content.close()
    finally:
        gate.set()
        controller.shutdown()
