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
