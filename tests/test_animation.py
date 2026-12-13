from __future__ import annotations

import cv2
import numpy as np
import pytest
from PIL import Image
from tests.support import configure_test_settings, process_events_for, wait_until

import ascii_next.image_io as image_io
from ascii_next.image_io import GifSource, Mp4Source
from ascii_next.main_window import MainWindow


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
    source = GifSource(path)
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
        assert first.duration >= 1 / image_io.MAX_ANIMATION_FPS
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

    source = Mp4Source(path)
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

    def isOpened(self) -> bool:
        return True

    def get(self, prop):
        return self.values.get(prop, 0)

    def set(self, prop, value) -> bool:
        return True

    def release(self) -> None:
        self.released = True


@pytest.mark.parametrize(
    ("capture", "message"),
    [
        (FakeCapture(width=9000), "Максимум по любой стороне"),
        (FakeCapture(frame_count=30 * 601), "Лимит — 10 мин"),
    ],
)
def test_video_metadata_limits_release_decoder(tmp_path, monkeypatch, capture, message) -> None:
    path = tmp_path / "limits.mp4"
    path.write_bytes(b"not decoded")
    monkeypatch.setattr(image_io.cv2, "VideoCapture", lambda _: capture)
    with pytest.raises(ValueError, match=message):
        Mp4Source(path)
    assert capture.released


def test_gif_live_preview_advances_and_pauses(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    path = tmp_path / "live.gif"
    make_gif(path)
    window = MainWindow()
    try:
        window.show()
        window.settings_panel.columns_field.spin_box.setValue(24)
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

        window.playback_button.click()
        assert not window.animation_player.is_playing
        assert window.playback_button.text() == "Продолжить"
        process_events_for(app, 0.1)
        paused_serial = window._animation_frame_serial
        process_events_for(app, 0.2)
        assert window._animation_frame_serial == paused_serial

        window.playback_button.click()
        wait_until(app, lambda: window._animation_frame_serial > paused_serial)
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
