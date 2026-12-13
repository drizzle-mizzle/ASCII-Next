from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

from .i18n import tr
from .models import AsciiArt
from .themes import current_theme


def export_text(art: AsciiArt, path: str | Path) -> None:
    try:
        Path(path).write_text(art.text + "\n", encoding="utf-8", newline="\n")
    except OSError as error:
        raise OSError(tr("Не удалось записать файл TXT.")) from error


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
    if width <= 0 or height <= 0 or width * height > 100_000_000:
        raise ValueError(tr("Размер PNG выходит за допустимые пределы. Измените ширину ASCII."))

    theme = current_theme()
    image = QImage(width, height, QImage.Format.Format_RGB32)
    if image.isNull():
        raise OSError(tr("Qt не смог создать изображение PNG."))
    image.fill(QColor(theme.preview) if background is None else background)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(font)
        painter.setPen(QColor(theme.text) if foreground is None else foreground)
        first_baseline = padding + metrics.ascent()
        for row, line in enumerate(lines):
            painter.drawText(
                QPoint(padding, first_baseline + row * line_height),
                line,
            )
    finally:
        painter.end()

    if not image.save(str(path)):
        raise OSError(tr("Qt не смог сохранить PNG-файл."))
