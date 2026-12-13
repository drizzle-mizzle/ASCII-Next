from __future__ import annotations

import cv2
import numpy as np
import pytest
from tests.support import configure_test_settings, wait_for_result

import ascii_next.image_io as image_io
from ascii_next.image_io import (
    VIDEO_EXTENSIONS,
    AnimationInfo,
    AnimationSource,
    PlaybackSettings,
    VideoSource,
    open_animation,
)
from ascii_next.main_window import MainWindow
from ascii_next.media_labels import format_size
from ascii_next.playback_controls import PlaybackControls


def write_video(path, frames=12) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 12.0, (96, 48))
    if not writer.isOpened():
        pytest.skip("The installed OpenCV build cannot write test MP4 files")
    for index in range(frames):
        writer.write(np.full((48, 96, 3), index * 20, dtype=np.uint8))
    writer.release()


def test_common_video_containers_are_routed(tmp_path, monkeypatch) -> None:
    created = []

    class FakeVideo(AnimationSource):
        info = AnimationInfo("TEST", (2, 2), 3, 10, 0.3)

        def __init__(self, path, *, loop) -> None:
            created.append(path)

        def read_next(self):
            raise EOFError

        def close(self):
            pass

    monkeypatch.setattr(image_io, "VideoSource", FakeVideo)
    for extension in VIDEO_EXTENSIONS:
        path = tmp_path / f"sample{extension}"
        path.write_bytes(b"video")
        assert isinstance(open_animation(path), FakeVideo)
    assert {path.suffix for path in created} == set(VIDEO_EXTENSIONS)


def test_video_trim_speed_and_output_fps(tmp_path) -> None:
    path = tmp_path / "timeline.mp4"
    write_video(path)
    source = VideoSource(path)
    try:
        source.set_playback(PlaybackSettings(10, 1.0, 0.08, 0.30), restart=True)
        frames = [source.read_next() for _ in range(4)]
        assert [frame.index for frame in frames] == [1, 2, 3, 1]
        assert [frame.duration for frame in frames] == pytest.approx([0.1, 0.1, 0.02, 0.1])
        assert all(0.08 <= frame.timestamp < 0.30 for frame in frames)

        source.set_playback(PlaybackSettings(10, 2.0, 0.0, 0.60), restart=True)
        accelerated = [source.read_next() for _ in range(3)]
        assert [frame.index for frame in accelerated] == [0, 2, 4]
        assert all(frame.duration == pytest.approx(0.1) for frame in accelerated)
    finally:
        source.close()


def test_video_controls_edit_centiseconds(app) -> None:
    controls = PlaybackControls()
    controls.configure(12.34, None)
    assert controls.settings().output_fps is None
    assert controls.start_spin.decimals() == 2
    assert controls.end_spin.decimals() == 2
    assert controls.start_spin.singleStep() == 0.01
    assert controls.end_spin.value() == 12.34

    restarts = []
    controls.playbackEdited.connect(lambda settings, restart: restarts.append((settings, restart)))
    controls.end_spin.setValue(5.0)
    controls.start_spin.setValue(6.0)
    assert controls.end_spin.value() == 6.01
    assert restarts[-1][1] is True

    controls.fps_spin.setValue(60)
    controls.speed_spin.setValue(0.5)
    assert restarts[-1] == (PlaybackSettings(60, 0.5, 6.0, 6.01), False)


def test_long_video_controls_show_and_accept_timecode(app) -> None:
    controls = PlaybackControls()
    controls.configure(7200.25, 30)
    assert controls.end_spin.text().replace(",", ".") == "02:00:00.25"
    controls.start_spin.lineEdit().setText("01:00:01.25")
    controls.start_spin.interpretText()
    assert controls.settings().start == 3601.25


def test_video_header_is_connected_in_main_window(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    path = tmp_path / "header.mp4"
    write_video(path)
    window = MainWindow()
    try:
        window.show()
        assert window.load_path(path)
        wait_for_result(app, window)
        assert not window.playback_controls.isHidden()
        window.playback_controls.fps_spin.setValue(5)
        window.playback_controls.speed_spin.setValue(0.5)
        window.playback_controls.start_spin.setValue(0.08)
        window.playback_controls.end_spin.setValue(0.30)
        playback = window.animation_player.source.playback
        assert playback.output_fps == 5
        assert playback.speed == 0.5
        assert playback.start == 0.08
        assert playback.end == 0.30
        assert window.source_metadata_label.text() == (
            f"MP4 · 12 FPS · Длительность: 0:01 · Кадров: 12 · {format_size(path.stat().st_size)}"
        )
    finally:
        window.close()
        app.processEvents()
