from __future__ import annotations

import sys
from dataclasses import replace
from threading import Event
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from PIL import Image, features
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QColor, QFont, QImage
from PySide6.QtWidgets import QFileDialog
from tests.support import configure_test_settings, wait_for_result, wait_until

import ascii_next.animation_export as animation_export
from ascii_next.animation_export import GifExport, export_gif
from ascii_next.clipboard_media import pasted_media
from ascii_next.engine import RenderCancelled
from ascii_next.file_dialogs import ImageExportOptions
from ascii_next.fonts import FONT_PRESETS, resolve_font
from ascii_next.image_io import AnimationSource, PlaybackSettings, load_media, open_animation
from ascii_next.main_window import MainWindow
from ascii_next.media.video import VideoSource
from ascii_next.media_labels import format_size
from ascii_next.models import RenderSettings


def write_animation(path, kind, *, poster=False) -> None:
    if kind == "MP4":
        video = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 60, (48, 32))
        if not video.isOpened():
            pytest.skip("OpenCV cannot encode the MP4 fixture")
        try:
            for index in range(60):
                video.write(np.full((32, 48, 3), 4 * index, dtype=np.uint8))
        finally:
            video.release()
        return
    if kind in {"AVIF", "WEBP"} and not features.check(kind.lower()):
        pytest.skip(f"Pillow does not include {kind} support")
    frames = [Image.new("RGBA", (48, 32), (0, 0, 0, 0)) for _ in range(3)]
    for frame, color in zip(frames, ("red", "white", "gray"), strict=True):
        frame.paste(color, (0, 0, 24, 32))
    delays = [100, 200, 300]
    options = {"lossless": True} if kind == "WEBP" else {}
    if poster:
        base = Image.new("RGBA", (48, 32), "blue")
        options["default_image"] = True
    else:
        base, *frames = frames
    base.save(path, format=kind, save_all=True, append_images=frames, duration=delays, **options)


@pytest.mark.parametrize(
    ("encoding", "suffix", "kind", "poster"),
    [
        ("GIF", ".webp", "GIF", False),
        ("WEBP", ".webp", "WEBP", False),
        ("PNG", ".png", "APNG", True),
        ("AVIF", ".avif", "AVIF", False),
    ],
)
def test_animated_images_probe_content_timing_and_transparency(
    tmp_path, encoding, suffix, kind, poster
) -> None:
    path = tmp_path / f"animation{suffix}"
    write_animation(path, encoding, poster=poster)
    source = open_animation(path, loop=False)
    try:
        assert source.info.kind == kind
        assert source.info.frame_count == 3
        assert source.info.duration == pytest.approx(0.6)
        source.set_playback(PlaybackSettings(10, 2, 0.05, 0.46), restart=True)
        first, second = source.read_next(), source.read_next()
        assert [first.index, second.index] == [0, 1]
        assert [first.duration, second.duration] == pytest.approx([0.1, 0.1])
        assert source.read_next().duration == pytest.approx(0.005)
        with pytest.raises(EOFError):
            source.read_next()
        assert first.alpha is not None
        assert first.alpha.getpixel((40, 15)) < 16
        assert first.image.getpixel((10, 15))[0] > 170
    finally:
        source.close()


def test_stills_and_multipage_tiff_are_not_treated_as_animations(tmp_path) -> None:
    first = Image.new("RGB", (18, 12), "red")
    mislabeled_still = tmp_path / "still.gif"
    first.save(mislabeled_still, format="PNG")
    tiff = tmp_path / "pages.tiff"
    first.save(tiff, save_all=True, append_images=[Image.new("RGB", first.size, "blue")])
    for path in (mislabeled_still, tiff):
        media = load_media(path)
        assert isinstance(media, Image.Image)
        assert media.getpixel((0, 0)) == (255, 0, 0)


@pytest.mark.parametrize(("speed", "expected"), [(1, [10] * 4), (2, [10] * 2)])
def test_gif_export_keeps_fast_source_timing(app, tmp_path, monkeypatch, speed, expected) -> None:
    source = tmp_path / "fast.gif"
    output = tmp_path / "art.gif"
    first, *frames = [
        Image.new("RGB", (20, 20), color) for color in ("red", "green", "blue", "white")
    ]
    first.save(source, save_all=True, append_images=frames, duration=10)
    request = GifExport(
        source,
        output,
        PlaybackSettings(None, speed, 0, None),
        RenderSettings(columns=12),
        resolve_font(FONT_PRESETS["monospace"]),
        0.55,
        "#E8EBF0",
        "#16222B",
        False,
    )
    clock = iter(range(4))
    monkeypatch.setattr(animation_export, "monotonic", lambda: next(clock))
    updates = []
    byte_size = export_gif(request, progress=updates.append)
    with Image.open(output) as gif:
        assert [gif.seek(i) or gif.info["duration"] for i in range(gif.n_frames)] == expected
    assert byte_size == output.stat().st_size
    assert updates[0].estimated_bytes is None
    assert updates[-1].bytes_written == byte_size - 1
    if speed == 1:
        assert updates[-2].estimated_bytes >= updates[-2].bytes_written
        assert updates[-1].estimated_bytes == byte_size


@pytest.mark.parametrize(
    ("encoding", "suffix", "transparent"),
    [
        ("GIF", ".gif", True),
        ("WEBP", ".webp", True),
        ("PNG", ".apng", True),
        ("AVIF", ".avif", True),
        ("MP4", ".mp4", False),
        ("MP4", ".mp4", True),
    ],
)
def test_gif_export_uses_selected_segment_speed_and_alpha(
    app, tmp_path, encoding, suffix, transparent
) -> None:
    source = tmp_path / f"source{suffix}"
    output = tmp_path / "art.gif"
    write_animation(source, encoding)
    font = resolve_font(FONT_PRESETS["monospace"])
    font.setPointSize(16)
    request = GifExport(
        source,
        output,
        PlaybackSettings(10, 2, 0.05, 0.45),
        RenderSettings(columns=12, charset="#@", autocontrast=False),
        font,
        0.55,
        "#E8EBF0",
        "#16222B",
        transparent,
    )
    export_gif(request)
    with Image.open(output) as gif:
        assert gif.is_animated
        assert [gif.seek(i) or gif.info["duration"] for i in range(gif.n_frames)] == [100, 100]
        gif.seek(0)
        frame = gif.convert("RGBA")
        if transparent:
            alpha = frame.getchannel("A")
            assert alpha.getpixel((0, 0)) == 0
            assert alpha.getextrema() == (0, 255)
            if encoding != "MP4":
                assert alpha.getbbox()[2] <= frame.width // 2 + 1
        else:
            assert frame.getpixel((0, 0)) == (22, 34, 43, 255)
    original = output.read_bytes()
    cancel = Event()
    with pytest.raises(RenderCancelled):
        export_gif(
            replace(request, transparent=False),
            cancelled=cancel.is_set,
            progress=lambda _: cancel.set(),
        )
    assert output.read_bytes() == original
    assert set(tmp_path.iterdir()) == {source, output}


def test_animated_webp_has_video_controls_and_exports_from_the_ui(
    app, tmp_path, monkeypatch
) -> None:
    configure_test_settings(tmp_path)
    source = tmp_path / "preview.webp"
    output = tmp_path / "art.gif"
    write_animation(source, "WEBP")
    window = MainWindow()
    try:
        window.show()
        window.load_path(source)
        wait_for_result(app, window)
        assert not window.playback_controls.isHidden()
        assert window.export_gif_action.isEnabled()
        assert window.source_metadata_label.text() == (
            f"WEBP · В среднем 5 FPS · Длительность: 0:00,60 · Кадров: 3 · "
            f"{format_size(source.stat().st_size)}"
        )
        window.animation_player.pause()
        speed = window.playback_controls.speed_spin
        speed.setValue(2)
        serial = window._animation_frame_serial
        window.playback_controls.start_spin.setValue(0.4)
        wait_until(app, lambda: window._animation_frame_serial > serial)
        assert not window.animation_player.is_playing
        assert window._animation_frame_index == 2
        window.playback_controls.start_spin.setValue(0.05)
        window.playback_controls.end_spin.setValue(0.45)
        options = []

        def capture_options(size, duration):
            options.append((size, duration))
            return ImageExportOptions((256, 192), transparent=True)

        def pick_destination(*args, **kwargs):
            assert bool(kwargs["options"] & QFileDialog.Option.DontUseNativeDialog) == (
                sys.platform != "win32"
            )
            return str(output), ""

        monkeypatch.setattr(window._gif_export, "options", capture_options)
        monkeypatch.setattr(QFileDialog, "getSaveFileName", pick_destination)
        window.save_gif()
        wait_until(app, lambda: not window._gif_export.busy)
        assert output.is_file()
        assert options[0][1] == pytest.approx(0.2)
        with Image.open(output) as gif:
            assert gif.size == (256, 192)
            assert gif.convert("RGBA").getpixel((0, 0))[3] == 0
        assert format_size(output.stat().st_size) in window.statusBar().currentMessage()
        assert window._source_path == source
    finally:
        window.close()
        app.processEvents()


def test_choose_file_uses_native_picker_on_windows(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    chosen = []

    def pick(*args, **kwargs):
        chosen.append(kwargs["options"])
        return "", ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", pick)
    try:
        window.open_button.click()
        assert len(chosen) == 1
        assert bool(chosen[0] & QFileDialog.Option.DontUseNativeDialog) == (sys.platform != "win32")
    finally:
        window.close()
        app.processEvents()


def test_gif_caps_last_hold_at_eof_when_video_duration_is_unknown(app, tmp_path, monkeypatch):
    source = tmp_path / "unknown.avi"
    video = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 24.0, (32, 32))
    assert video.isOpened()
    for level in range(10):
        video.write(np.full((32, 32, 3), level * 10, dtype=np.uint8))
    video.release()

    initialize = VideoSource._initialize

    def initialize_without_frame_count(self, capture, path, loop):
        initialize(self, capture, path, loop)
        self.info = replace(self.info, frame_count=None, duration=None)

    monkeypatch.setattr(VideoSource, "_initialize", initialize_without_frame_count)
    output = tmp_path / "unknown.gif"
    export_gif(
        GifExport(
            source=source,
            destination=output,
            playback=PlaybackSettings(1, 1, 0, None),
            render=RenderSettings(columns=20),
            font=QFont("monospace", 9),
            cell_aspect=0.5,
            foreground="#ffffff",
            background="#000000",
            transparent=False,
        )
    )
    with Image.open(output) as gif:
        assert gif.info["duration"] == 420


def test_clipboard_button_loads_images_files_and_original_animation_bytes(
    app, tmp_path, monkeypatch
) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    clipboard = SimpleNamespace(mimeData=QMimeData, image=QImage)
    monkeypatch.setattr("ascii_next.main_window.pasted_media", lambda _: pasted_media(clipboard))
    try:
        window.show()
        image = QImage(32, 18, QImage.Format.Format_RGBA8888)
        image.fill(QColor("red"))
        clipboard.image = lambda: image
        window.paste_button.click()
        wait_for_result(app, window)
        assert window._image.size == (32, 18)
        assert window.file_label.text() == "Буфер обмена"

        source = tmp_path / "still.png"
        Image.new("RGB", (54, 28), "green").save(source)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(source))])
        clipboard.mimeData = lambda: mime
        window.paste_button.click()
        wait_for_result(app, window)
        assert window._source_path == source

        animated = tmp_path / "paste.gif"
        write_animation(animated, "GIF")
        mime = QMimeData()
        mime.setData("image/gif", animated.read_bytes())
        clipboard.mimeData = lambda: mime
        window.paste_button.click()
        wait_for_result(app, window)
        assert isinstance(window.animation_player.source, AnimationSource)
        assert window.file_label.text() == "Буфер обмена"
        clipboard_path = window._source_path
        assert clipboard_path is not None and clipboard_path.exists()
        for zoom in (window.original_zoom, window.ascii_zoom):
            assert zoom.x() > zoom.parentWidget().width() / 2
        window.load_path(source)
        wait_until(app, lambda: not clipboard_path.exists())
        assert source.exists()
    finally:
        window.close()
        app.processEvents()
