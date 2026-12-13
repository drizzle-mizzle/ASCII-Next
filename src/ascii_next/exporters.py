from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

from .models import AsciiArt


def export_text(art: AsciiArt, path: str | Path) -> None:
    Path(path).write_text(art.text + "\n", encoding="utf-8", newline="\n")


def export_png(
    art: AsciiArt,
    font: QFont,
    path: str | Path,
    *,
    background: QColor | None = None,
    foreground: QColor | None = None,
    padding: int = 16,
) -> None:
    metrics = QFontMetrics(font)
    lines = art.lines
    line_height = max(1, metrics.lineSpacing())
    text_width = max(
        (metrics.horizontalAdvance(line) for line in lines),
        default=0,
    )
    width = text_width + padding * 2
    height = art.rows * line_height + padding * 2
    if width * height > 100_000_000:
        raise ValueError("PNG получается слишком большим. Уменьшите ширину ASCII.")

    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(background or QColor("#101216"))
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(font)
        painter.setPen(foreground or QColor("#e8ebf0"))
        first_baseline = padding + metrics.ascent()
        for row, line in enumerate(lines):
            painter.drawText(
                QPoint(padding, first_baseline + row * line_height),
                line,
            )
    finally:
        painter.end()

    if not image.save(str(path)):
        raise OSError("Qt не смог сохранить PNG-файл.")
