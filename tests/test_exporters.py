from __future__ import annotations

import sys

import pytest
from PIL import Image, ImageChops
from PySide6.QtGui import QColor, QFont, QImage
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QSpinBox
from tests.support import configure_test_settings, wait_for_result

from ascii_next.exporters import export_png, export_text, png_canvas_size
from ascii_next.file_dialogs import ImageExportOptions, image_export_options
from ascii_next.fonts import FONT_PRESETS, resolve_font
from ascii_next.i18n import set_language, tr
from ascii_next.main_window import MainWindow
from ascii_next.models import AsciiArt


def test_text_export_uses_utf8_and_final_newline(tmp_path) -> None:
    art = AsciiArt(" .#\n###", 3, 2)
    path = tmp_path / "result.txt"
    export_text(art, path)
    assert path.read_bytes() == b" .#\n###\n"


def test_png_export_creates_readable_image(app, tmp_path) -> None:
    art = AsciiArt(" .#\n###", 3, 2)
    path = tmp_path / "result.png"
    export_png(art, QFont("monospace", 12), path)

    image = QImage(str(path))
    assert not image.isNull()
    assert image.width() > 3
    assert image.height() > 2


def test_png_encoding_is_explicit(app, tmp_path) -> None:
    path = tmp_path / "result.jpg"
    export_png(AsciiArt(" .#", 3, 1), QFont("monospace", 12), path)
    assert path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


def test_png_custom_resolution_preserves_proportions(app, tmp_path) -> None:
    art = AsciiArt("WW\nWW", 2, 2)
    font = resolve_font(FONT_PRESETS["monospace"])
    font.setPointSize(16)
    width, height = png_canvas_size(art, font)
    output = tmp_path / "wide.png"
    size = (width * 4, height * 2)
    export_png(
        art, font, output, resolution=size, background=QColor("black"), foreground=QColor("white")
    )
    with Image.open(output) as image:
        assert image.size == size
        bounds = ImageChops.difference(image, Image.new("RGB", image.size)).getbbox()
        assert bounds is not None
        assert width < bounds[0] < bounds[2] < width * 3


@pytest.mark.parametrize("gif", [False, True])
@pytest.mark.parametrize(
    ("language", "next_label", "restore_label"),
    [("en", "Continue", "Restore size"), ("ru", "Далее", "Восстановить размер")],
)
def test_export_resolution_defaults_to_art_size_and_checks_the_pixel_limit(
    app, monkeypatch, gif, language, next_label, restore_label
) -> None:
    set_language(language)
    if language == "en":
        assert tr("Продолжить") == "Resume"

    def edit_resolution(dialog):
        width, height = dialog.findChildren(QSpinBox)
        buttons = dialog.findChild(QDialogButtonBox)
        proceed = buttons.button(QDialogButtonBox.StandardButton.Ok)
        assert proceed.text() == next_label
        assert buttons.button(QDialogButtonBox.StandardButton.Reset).text() == restore_label
        assert (width.value(), height.value()) == (300, 180)
        width.setValue(2_000)
        assert not proceed.isEnabled()
        buttons.button(QDialogButtonBox.StandardButton.Reset).click()
        assert (width.value(), height.value()) == (300, 180)
        height.setValue(240)
        assert proceed.isEnabled()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", edit_resolution)
    result = image_export_options(None, "GIF" if gif else "PNG", (300, 180), 100_000, gif=gif)
    assert result == ImageExportOptions((300, 240))


def test_still_export_uses_open_picker_mode_and_selected_resolution(
    app, tmp_path, monkeypatch
) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    selected = (480, 320)

    def pick(*args, **kwargs):
        assert bool(kwargs["options"] & QFileDialog.Option.DontUseNativeDialog) == (
            sys.platform != "win32"
        )
        suffix = ".png" if str(args[2]).endswith(".png") else ".txt"
        return str(tmp_path / f"result{suffix}"), ""

    def select(parent, title, size, pixel_limit):
        assert size == png_canvas_size(window._result.art, window.settings_panel.ascii_font())
        return ImageExportOptions(selected)

    monkeypatch.setattr(QFileDialog, "getSaveFileName", pick)
    monkeypatch.setattr("ascii_next.main_window.image_export_options", select)
    try:
        wait_for_result(app, window)
        window.save_png()
        window.save_text()
        with Image.open(tmp_path / "result.png") as image:
            assert image.size == selected
        assert (tmp_path / "result.txt").read_text(encoding="utf-8").strip()
    finally:
        window.close()
        app.processEvents()


def test_png_export_fits_the_widest_proportional_text_line(app, tmp_path, font_families) -> None:
    from PySide6.QtGui import QFontMetrics

    art = AsciiArt("iii\nWWW", 3, 2)
    font = resolve_font(FONT_PRESETS["arial"])
    metrics = QFontMetrics(font)
    assert metrics.horizontalAdvance("WWW") > metrics.horizontalAdvance("iii")
    path = tmp_path / "proportional.png"

    export_png(art, font, path, padding=16)

    image = QImage(str(path))
    assert not image.isNull()
    assert image.width() == metrics.horizontalAdvance("WWW") + 32
    assert image.height() == metrics.lineSpacing() * 2 + 32
