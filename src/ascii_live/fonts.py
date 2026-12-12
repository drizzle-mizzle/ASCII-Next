from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from PySide6.QtGui import QFont, QFontDatabase, QFontInfo


@dataclass(frozen=True, slots=True)
class FontPreset:
    title: str
    families: tuple[str, ...]
    description: str


FONT_PRESETS: dict[str, FontPreset] = {
    "monospace": FontPreset(
        "Моноширинный — для ASCII",
        (
            "Cascadia Mono",
            "JetBrains Mono",
            "Consolas",
            "DejaVu Sans Mono",
            "Liberation Mono",
            "Courier New",
            "monospace",
        ),
        "Ровные колонки символов; рекомендуется для ASCII-арта.",
    ),
    "steam_reviews": FontPreset(
        "Steam — отзывы",
        ("Arial", "Helvetica", "sans-serif"),
        "Стек основного текста магазина Steam: Arial → Helvetica → sans-serif.",
    ),
    "arial": FontPreset(
        "Arial / Helvetica",
        ("Arial", "Helvetica", "sans-serif"),
        "Распространённый нейтральный sans-serif для веб-страниц.",
    ),
    "verdana": FontPreset(
        "Verdana",
        ("Verdana", "sans-serif"),
        "Широкий гротеск с крупным нижним регистром.",
    ),
    "tahoma": FontPreset(
        "Tahoma",
        ("Tahoma", "Geneva", "sans-serif"),
        "Компактный системный шрифт классических веб-интерфейсов.",
    ),
    "trebuchet": FontPreset(
        "Trebuchet MS",
        ("Trebuchet MS", "sans-serif"),
        "Гуманистический гротеск с характерными формами букв.",
    ),
    "times": FontPreset(
        "Times New Roman",
        ("Times New Roman", "Times", "serif"),
        "Классическая антиква газетных и текстовых страниц.",
    ),
    "georgia": FontPreset(
        "Georgia",
        ("Georgia", "serif"),
        "Экранная антиква с выразительными цифрами и буквами.",
    ),
    "palatino": FontPreset(
        "Palatino / Book Antiqua",
        ("Palatino Linotype", "Book Antiqua", "Palatino", "serif"),
        "Книжная антиква; используется доступный локальный вариант.",
    ),
    "courier": FontPreset(
        "Courier New",
        ("Courier New", "Courier", "monospace"),
        "Классический моноширинный шрифт веба, похожий на пишущую машинку.",
    ),
    "impact": FontPreset(
        "Impact",
        ("Impact", "Arial Black", "sans-serif"),
        "Плотный рубленый шрифт для крупных заголовков.",
    ),
    "system_ui": FontPreset(
        "Системный UI",
        ("Segoe UI", "Ubuntu", "Cantarell", "Noto Sans", "sans-serif"),
        "Привычный интерфейсный шрифт настольной системы.",
    ),
}

_GENERIC_FAMILIES = {"sans-serif", "serif", "monospace"}


def resolve_installed_family(preset: FontPreset, installed_families: Iterable[str]) -> str | None:
    """Choose an actual installed family, ignoring CSS-like generic names."""
    families = {family.casefold(): family for family in installed_families}
    return next(
        (
            families[candidate.casefold()]
            for candidate in preset.families
            if candidate not in _GENERIC_FAMILIES and candidate.casefold() in families
        ),
        None,
    )


def resolve_font_family(preset: FontPreset, installed_families: Iterable[str] | None = None) -> str:
    """Resolve the first available web-stack family or a real Qt system font."""
    installed = QFontDatabase.families() if installed_families is None else installed_families
    family = resolve_installed_family(preset, installed)
    if family is not None:
        return family
    if "monospace" in preset.families:
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    else:
        font = QFont()
        font.setStyleHint(
            QFont.StyleHint.Serif if "serif" in preset.families else QFont.StyleHint.SansSerif
        )
    return QFontInfo(font).family()


def resolve_font(preset: FontPreset) -> QFont:
    return QFont(resolve_font_family(preset))


def matching_font_preset(family: str) -> str | None:
    installed = QFontDatabase.families()
    for key, preset in FONT_PRESETS.items():
        resolved = resolve_installed_family(preset, installed)
        if resolved is not None and resolved.casefold() == family.casefold():
            return key
    return None
