from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap


def crop_icon() -> QIcon:
    """Draw a resolution-independent crop glyph without external icon packs."""
    icon = QIcon()
    variants = (
        (QIcon.Mode.Normal, QIcon.State.Off, "#cbd1dc"),
        (QIcon.Mode.Normal, QIcon.State.On, "#9aabff"),
        (QIcon.Mode.Active, QIcon.State.Off, "#ffffff"),
        (QIcon.Mode.Active, QIcon.State.On, "#b7c3ff"),
        (QIcon.Mode.Disabled, QIcon.State.Off, "#707683"),
        (QIcon.Mode.Disabled, QIcon.State.On, "#707683"),
    )
    for mode, state, color in variants:
        for size in (24, 48):
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                ratio = size / 24
                pen = QPen(QColor(color), 1.8 * ratio)
                pen.setCapStyle(Qt.PenCapStyle.SquareCap)
                painter.setPen(pen)
                points = (
                    ((4, 9), (4, 4), (9, 4)),
                    ((15, 4), (20, 4), (20, 9)),
                    ((20, 15), (20, 20), (15, 20)),
                    ((9, 20), (4, 20), (4, 15)),
                )
                for start, corner, end in points:
                    painter.drawLine(
                        round(start[0] * ratio),
                        round(start[1] * ratio),
                        round(corner[0] * ratio),
                        round(corner[1] * ratio),
                    )
                    painter.drawLine(
                        round(corner[0] * ratio),
                        round(corner[1] * ratio),
                        round(end[0] * ratio),
                        round(end[1] * ratio),
                    )
            finally:
                painter.end()
            icon.addPixmap(pixmap, mode, state)
    return icon


def squeeze_icon() -> QIcon:
    """Draw inward horizontal and vertical arrows for the squeeze control."""
    icon = QIcon()
    variants = (
        (QIcon.Mode.Normal, QIcon.State.Off, "#cbd1dc"),
        (QIcon.Mode.Active, QIcon.State.Off, "#ffffff"),
        (QIcon.Mode.Disabled, QIcon.State.Off, "#707683"),
    )
    for mode, state, color in variants:
        for size in (24, 48):
            pixmap = QPixmap(size, size)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                ratio = size / 24
                pen = QPen(QColor(color), 1.7 * ratio)
                pen.setCapStyle(Qt.PenCapStyle.SquareCap)
                painter.setPen(pen)

                def line(
                    x1: float,
                    y1: float,
                    x2: float,
                    y2: float,
                    painter: QPainter = painter,
                    ratio: float = ratio,
                ) -> None:
                    painter.drawLine(
                        round(x1 * ratio), round(y1 * ratio), round(x2 * ratio), round(y2 * ratio)
                    )

                line(3, 8, 9, 8)
                line(3, 8, 6, 5)
                line(3, 8, 6, 11)
                line(21, 8, 15, 8)
                line(21, 8, 18, 5)
                line(21, 8, 18, 11)
                line(8, 14, 8, 20)
                line(8, 14, 5, 17)
                line(8, 14, 11, 17)
                line(16, 21, 16, 15)
                line(16, 21, 13, 18)
                line(16, 21, 19, 18)
            finally:
                painter.end()
            icon.addPixmap(pixmap, mode, state)
    return icon
