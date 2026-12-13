from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

from .i18n import tr
from .models import AsciiArt
from .themes import current_theme

EXPORT_PADDING = 16
MAX_EXPORT_EDGE = 65_535
MAX_PNG_PIXELS = 100_000_000
MAX_GIF_PIXELS = 16_000_000


def valid_export_size(size: tuple[int, int], pixel_limit: int) -> bool:
    width, height = size
    return (
        0 < width <= MAX_EXPORT_EDGE
        and 0 < height <= MAX_EXPORT_EDGE
        and width * height <= pixel_limit
    )


def png_canvas_size(art: AsciiArt, font: QFont, padding: int = EXPORT_PADDING) -> tuple[int, int]:
    metrics = QFontMetrics(font)
    width = max((metrics.horizontalAdvance(line) for line in art.lines), default=0)
    return width + 2 * padding, art.rows * max(1, metrics.lineSpacing()) + 2 * padding


def fit_export_rect(
    size: tuple[int, int], natural_size: tuple[int, int], padding: int = 0
) -> QRectF:
    width, height = size
    natural_width, natural_height = natural_size
    scale = min(width / natural_width, height / natural_height)
    x = (width - natural_width * scale) / 2 + padding * scale
    y = (height - natural_height * scale) / 2 + padding * scale
    return QRectF(
        x, y, (natural_width - 2 * padding) * scale, (natural_height - 2 * padding) * scale
    )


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
    padding: int = EXPORT_PADDING,
    resolution: tuple[int, int] | None = None,
) -> None:
    natural_size = png_canvas_size(art, font, padding)
    size = natural_size if resolution is None else resolution
    if not valid_export_size(size, MAX_PNG_PIXELS) or min(natural_size) <= 0:
        raise ValueError(tr("Размер PNG выходит за допустимые пределы. Измените ширину ASCII."))

    theme = current_theme()
    image = QImage(*size, QImage.Format.Format_RGB32)
    if image.isNull():
        raise OSError(tr("Qt не смог создать изображение PNG."))
    image.fill(QColor(theme.preview) if background is None else background)
    paint_ascii(
        image,
        art,
        font,
        QColor(theme.text) if foreground is None else foreground,
        natural_size,
        padding,
    )
    if not image.save(str(path), "PNG"):
        raise OSError(tr("Qt не смог сохранить PNG-файл."))


def paint_ascii(
    image: QImage,
    art: AsciiArt,
    font: QFont,
    color: QColor,
    natural_size: tuple[int, int],
    padding: int = EXPORT_PADDING,
) -> None:
    metrics = QFontMetrics(font)
    line_height = max(1, metrics.lineSpacing())
    painter = QPainter(image)
    try:
        rect = fit_export_rect((image.width(), image.height()), natural_size)
        scale = rect.width() / natural_size[0]
        painter.translate(rect.topLeft())
        painter.scale(scale, scale)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setFont(font)
        painter.setPen(color)
        first_baseline = padding + metrics.ascent()
        for row, line in enumerate(art.lines):
            painter.drawText(
                QPoint(padding, first_baseline + row * line_height),
                line,
            )
    finally:
        painter.end()
