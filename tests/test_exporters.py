from __future__ import annotations

from PySide6.QtGui import QFont, QImage

from ascii_live.exporters import export_png, export_text
from ascii_live.models import AsciiArt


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


def test_png_export_fits_the_widest_proportional_text_line(
    app, tmp_path, font_families
) -> None:
    from PySide6.QtGui import QFontMetrics

    from ascii_live.fonts import FONT_PRESETS, resolve_font

    art = AsciiArt("iii\nWWW", 3, 2)
    font = resolve_font(FONT_PRESETS["steam_reviews"])
    metrics = QFontMetrics(font)
    assert metrics.horizontalAdvance("WWW") > metrics.horizontalAdvance("iii")
    path = tmp_path / "proportional.png"

    export_png(art, font, path, padding=16)

    image = QImage(str(path))
    assert not image.isNull()
    assert image.width() == metrics.horizontalAdvance("WWW") + 32
    assert image.height() == metrics.lineSpacing() * 2 + 32
