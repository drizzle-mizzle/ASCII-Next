from __future__ import annotations

from PySide6.QtCore import QLocale

from .i18n import current_language


def format_size(byte_size: int) -> str:
    return QLocale(current_language()).formattedDataSize(byte_size, 1)


def format_duration(seconds: float) -> str:
    whole_seconds, fraction = divmod(round(seconds * 100), 100)
    minutes, seconds_part = divmod(whole_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    timecode = (
        f"{hours}:{minutes:02}:{seconds_part:02}" if hours else f"{minutes}:{seconds_part:02}"
    )
    if fraction:
        timecode += f"{QLocale(current_language()).decimalPoint()}{fraction:02}"
    return timecode


def format_fps(fps: float) -> str:
    locale = QLocale(current_language())
    return locale.toString(fps, "f", 3).rstrip("0").rstrip(locale.decimalPoint())
