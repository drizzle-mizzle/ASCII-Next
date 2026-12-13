from __future__ import annotations

import cv2
import numpy as np
import pytest
from PIL import Image
from tests.support import configure_test_settings, process_events_for, wait_until

import ascii_next.image_io as image_io
from ascii_next.i18n import set_language
from ascii_next.image_io import VideoSource, open_animation
from ascii_next.main_window import MainWindow
from ascii_next.models import Algorithm


def make_gif(path, size=(80, 50), duration=70) -> None:
    frames = [Image.new("RGB", size, "black"), Image.new("RGB", size, "white")]
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=[duration, duration],
        loop=0,
        disposal=2,
    )


def test_gif_frames_loop_and_are_downscaled(tmp_path) -> None:
    path = tmp_path / "animated.gif"
    make_gif(path, size=(1400, 700))
    source = open_animation(path)
    try:
        first = source.read_next()
        second = source.read_next()
        third = source.read_next()
        assert source.info.kind == "GIF"
        assert source.info.source_size == (1400, 700)
        assert first.image.size == (1280, 640)
        assert first.image.getpixel((10, 10)) == (0, 0, 0)
        assert second.image.getpixel((10, 10)) == (255, 255, 255)
        assert (first.index, second.index, third.index) == (0, 1, 0)
        assert first.duration == pytest.approx(0.07)
    finally:
        source.close()


def test_mp4_frames_decode_sequentially_and_loop(tmp_path) -> None:
    path = tmp_path / "animated.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 12.0, (96, 48))
    if not writer.isOpened():
        pytest.skip("The installed OpenCV build cannot write test MP4 files")
    for value in (0, 80, 160, 255):
        frame = np.full((48, 96, 3), value, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    source = VideoSource(path)
    try:
        assert source.info.kind == "MP4"
        assert source.info.source_size == (96, 48)
        assert source.info.frame_count == 4
        frames = [source.read_next() for _ in range(5)]
        assert [frame.index for frame in frames] == [0, 1, 2, 3, 0]
        assert all(frame.image.size == (96, 48) for frame in frames)
        assert frames[1].image.getpixel((20, 20))[0] > frames[0].image.getpixel((20, 20))[0]
    finally:
        source.close()


class FakeCapture:
    def __init__(self, width=640, height=480, fps=30.0, frame_count=30) -> None:
        self.values = {
            cv2.CAP_PROP_FRAME_WIDTH: width,
            cv2.CAP_PROP_FRAME_HEIGHT: height,
            cv2.CAP_PROP_FPS: fps,
            cv2.CAP_PROP_FRAME_COUNT: frame_count,
        }
        self.released = False
        self.position = 0
        self.seeks = []
        self.actual_count = frame_count
        self.corrupt_at = None

    def isOpened(self) -> bool:
        return True

    def open(self, *args) -> bool:
        return True

    def get(self, prop):
        return self.values.get(prop, 0)

    def set(self, prop, value) -> bool:
        if prop == cv2.CAP_PROP_POS_FRAMES:
            self.seeks.append(value)
            self.position = value
        return True

    def grab(self) -> bool:
        if self.position >= self.actual_count or self.position == self.corrupt_at:
            return False
        self.position += 1
        return True

    def retrieve(self):
        return True, np.full((48, 96, 3), self.position % 256, dtype=np.uint8)

    def release(self) -> None:
        self.released = True


@pytest.mark.parametrize(
    ("capture", "message"),
    [
        (FakeCapture(width=9000), "Максимум по любой стороне"),
        (FakeCapture(fps=float("nan")), "частоту кадров"),
    ],
)
def test_video_metadata_limits_release_decoder(tmp_path, monkeypatch, capture, message) -> None:
    path = tmp_path / "limits.mp4"
    path.write_bytes(b"not decoded")
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: capture)
    with pytest.raises(ValueError, match=message):
        VideoSource(path)
    assert capture.released


@pytest.mark.parametrize("delays", [[40, 200, 120], [0, 200, 120]])
def test_gif_timestamps_accumulate_and_duration_is_learned_at_eof(tmp_path, delays) -> None:
    path = tmp_path / "timing.gif"
    first, second, third = [Image.new("RGB", (8, 8), color) for color in ("red", "blue", "green")]
    first.save(path, save_all=True, append_images=[second, third], duration=delays)
    source = open_animation(path)
    try:
        initial = (delays[0] or 100) / 1000
        assert source.info.duration == pytest.approx(initial + 0.32)
        frames = [source.read_next() for _ in range(4)]
        assert [frame.timestamp for frame in frames] == pytest.approx(
            [0.0, initial, initial + 0.2, 0.0]
        )
        assert source.info.duration == pytest.approx(initial + 0.32)
        assert source.info.frame_count == 3
    finally:
        source.close()


def test_downsampling_sequentially_and_validating_timeline(tmp_path, monkeypatch) -> None:
    path = tmp_path / "60fps.mp4"
    path.write_bytes(b"video")
    path_type = type(path)
    original_stat = path_type.stat

    def large_video_stat(candidate, *args, **kwargs):
        if candidate == path:
            return type("Metadata", (), {"st_size": 2 * 1024**3})()
        return original_stat(candidate, *args, **kwargs)

    monkeypatch.setattr(path_type, "stat", large_video_stat)
    capture = FakeCapture(fps=60.0, frame_count=60 * 7200)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: capture)
    source = VideoSource(path)
    try:
        assert source.info.duration == 7200
        frames = [source.read_next() for _ in range(4)]
        assert [frame.index for frame in frames] == [0, 1, 2, 3]
        assert [frame.duration for frame in frames] == pytest.approx([1 / 60] * 4)
        assert capture.seeks == []
        source.set_playback(image_io.PlaybackSettings(30, 1, 0, None), restart=True)
        assert [source.read_next().index for _ in range(4)] == [0, 2, 4, 6]
        assert capture.seeks == [0]
        for start, end in [(float("nan"), 1.0), (0.0, float("inf")), (False, 1.0)]:
            with pytest.raises(ValueError):
                source.set_playback(image_io.PlaybackSettings(15, 1, start, end))
        source.set_playback(image_io.PlaybackSettings(15, 2, 1.0, 1.2), restart=True)
        assert [source.read_next().index for _ in range(3)] == [60, 68, 60]
        assert capture.seeks == [0, 60, 60]
        capture.corrupt_at = 63
        with pytest.raises(OSError, match="декодировать"):
            source.read_next()
        assert capture.seeks == [0, 60, 60]
    finally:
        source.close()


def test_video_learns_unknown_eof_and_reports_decode_failure_in_english(
    tmp_path, monkeypatch
) -> None:
    path = tmp_path / "unknown.mp4"
    path.write_bytes(b"video")
    capture = FakeCapture(fps=15, frame_count=0)
    capture.actual_count = 3
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_: capture)
    source = VideoSource(path)
    try:
        assert source.info.duration is None
        assert [source.read_next().index for _ in range(4)] == [0, 1, 2, 0]
        assert source.info.duration == pytest.approx(0.2)
        assert capture.seeks == [0]
        capture.corrupt_at = 1
        set_language("en")
        with pytest.raises(OSError, match="Could not decode video frame 2"):
            source.read_next()
    finally:
        source.close()


@pytest.mark.parametrize("heavy_preview", [False, True])
def test_gif_live_preview_advances_and_pauses(app, tmp_path, heavy_preview) -> None:
    configure_test_settings(tmp_path)
    path = tmp_path / "live.gif"
    make_gif(path, size=(80, 160) if heavy_preview else (80, 50))
    window = MainWindow()
    try:
        window.show()
        panel = window.settings_panel
        panel.columns_field.spin_box.setValue(180 if heavy_preview else 24)
        if heavy_preview:
            panel.algorithm_combo.setCurrentIndex(
                panel.algorithm_combo.findData(Algorithm.DITHERED.value)
            )
        window.processed_checkbox.setChecked(False)
        assert window.load_path(path)
        wait_until(app, lambda: window._animation_frame_serial >= 1 and window._result is not None)
        assert window.animation_player.source.info.kind == "GIF"
        assert window.playback_button.isVisible()
        wait_until(
            app,
            lambda: (
                window._animation_frame_serial >= 2
                and window._animation_frame_index == 1
                and window._result is not None
            ),
        )
        assert window._image.getpixel((10, 10)) == (255, 255, 255)
        if heavy_preview:
            assert window._result.art.columns * window._result.art.rows > 12_000

        window.playback_button.click()
        assert not window.animation_player.is_playing
        assert window.playback_button.text() == "Продолжить"
        wait_until(app, lambda: not window.animation_player._awaiting_render)
        paused_serial = window._animation_frame_serial
        process_events_for(app, 0.2)
        assert window._animation_frame_serial == paused_serial

        window.playback_button.click()
        wait_until(app, lambda: window._animation_frame_serial >= paused_serial + 4)
        assert window.animation_player.is_playing
    finally:
        window.close()
        app.processEvents()


def test_mp4_live_preview_reaches_ascii(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    path = tmp_path / "live.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 12.0, (96, 48))
    if not writer.isOpened():
        pytest.skip("The installed OpenCV build cannot write test MP4 files")
    for value in (20, 220, 80, 160):
        writer.write(np.full((48, 96, 3), value, dtype=np.uint8))
    writer.release()

    window = MainWindow()
    try:
        window.show()
        window.settings_panel.columns_field.spin_box.setValue(24)
        window.processed_checkbox.setChecked(False)
        assert window.load_path(path)
        wait_until(app, lambda: window._animation_frame_serial >= 2 and window._result is not None)
        assert window.animation_player.source.info.kind == "MP4"
        assert window._result.art.columns == 24
        assert window.playback_button.isVisible()
        assert window._render_controller._pool.maxThreadCount() == 1
        assert window.animation_player._pool.maxThreadCount() == 1
    finally:
        window.close()
        app.processEvents()
