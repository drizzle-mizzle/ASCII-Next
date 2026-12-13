from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF

from .themes import current_theme


def _icon(draw: Callable[[QPainter], None]) -> QIcon:
    theme = current_theme()
    icon = QIcon()
    for mode, off, on in (
        (QIcon.Mode.Normal, theme.text, theme.accent),
        (QIcon.Mode.Active, theme.accent, theme.accent),
        (QIcon.Mode.Disabled, theme.disabled, theme.disabled),
    ):
        for state, color in ((QIcon.State.Off, off), (QIcon.State.On, on)):
            for ratio in (1, 2):
                pixmap = QPixmap(24 * ratio, 24 * ratio)
                pixmap.setDevicePixelRatio(ratio)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                try:
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    painter.setPen(QPen(QColor(color), 1.8))
                    draw(painter)
                finally:
                    painter.end()
                icon.addPixmap(pixmap, mode, state)
    return icon


def _polyline(painter: QPainter, *points: tuple[int, int]) -> None:
    painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))


def crop_icon() -> QIcon:
    def draw(painter: QPainter) -> None:
        _polyline(painter, (4, 9), (4, 4), (9, 4))
        _polyline(painter, (15, 4), (20, 4), (20, 9))
        _polyline(painter, (20, 15), (20, 20), (15, 20))
        _polyline(painter, (9, 20), (4, 20), (4, 15))

    return _icon(draw)


def squeeze_icon() -> QIcon:
    def draw(painter: QPainter) -> None:
        _polyline(painter, (3, 8), (9, 8), (6, 5))
        _polyline(painter, (9, 8), (6, 11))
        _polyline(painter, (21, 8), (15, 8), (18, 5))
        _polyline(painter, (15, 8), (18, 11))
        _polyline(painter, (8, 14), (8, 20), (5, 17))
        _polyline(painter, (8, 20), (11, 17))
        _polyline(painter, (16, 21), (16, 15), (13, 18))
        _polyline(painter, (16, 15), (19, 18))

    return _icon(draw)


def reset_icon() -> QIcon:
    def draw(painter: QPainter) -> None:
        painter.drawArc(QRectF(5, 5, 14, 14), 40 * 16, 300 * 16)
        _polyline(painter, (18, 4), (18, 9), (13, 9))

    return _icon(draw)


_ACTION_LINES = {
    "open": (
        ((3, 18), (3, 6), (9, 6), (11, 9), (20, 9)),
        ((3, 18), (7, 11), (22, 11), (18, 18), (3, 18)),
    ),
    "text": (
        ((5, 3), (15, 3), (19, 7), (19, 21), (5, 21), (5, 3)),
        ((14, 3), (14, 8), (19, 8)),
        ((8, 12), (16, 12)),
        ((8, 16), (15, 16)),
    ),
    "png": (
        ((3, 5), (21, 5), (21, 19), (3, 19), (3, 5)),
        ((4, 17), (9, 11), (13, 15), (16, 12), (20, 17)),
    ),
    "gif": (
        ((3, 5), (21, 5), (21, 19), (3, 19), (3, 5)),
        ((9, 8), (16, 12), (9, 16), (9, 8)),
    ),
    "copy": (
        ((3, 16), (3, 3), (16, 3), (16, 6)),
        ((8, 8), (21, 8), (21, 21), (8, 21), (8, 8)),
    ),
    "settings": (
        ((4, 7), (20, 7)),
        ((4, 17), (20, 17)),
        ((9, 4), (9, 10)),
        ((15, 14), (15, 20)),
    ),
}


def action_icon(key: str) -> QIcon:
    def draw(painter: QPainter) -> None:
        for line in _ACTION_LINES[key]:
            _polyline(painter, *line)

    return _icon(draw)
