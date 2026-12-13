from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, Qt, QTemporaryDir, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

from .i18n import tr

DEFAULT_THEME = "moonlit_dark"
MOON_ACCENT = "#F4BE67"


@dataclass(frozen=True, slots=True)
class Theme:
    window: str
    panel: str
    elevated: str
    preview: str
    border: str
    splitter: str
    accent: str
    accent_hover: str
    accent_text: str
    selected: str
    text: str
    muted: str
    disabled: str
    hover: str
    pressed: str
    grid: str
    shade: str
    crop_stroke: str
    crop_handle: str
    ascii: bool = False


THEME_NAMES = {
    DEFAULT_THEME: "Лунная ночь",
    "moonlit_light": "Лунный день",
    "ascii": "ASCII",
}

THEMES = {
    DEFAULT_THEME: Theme(
        window="#191F2A",
        panel="#202633",
        elevated="#2D3343",
        preview="#0F1921",
        border="#474A5C",
        splitter="#363743",
        accent=MOON_ACCENT,
        accent_hover="#C2A677",
        accent_text="#191F2A",
        selected="#313B50",
        text="#E8EBF0",
        muted="#ABB1BF",
        disabled="#9199A7",
        hover="#394355",
        pressed="#283040",
        grid="#BD131821",
        shade="#77131821",
        crop_stroke="#E6191F2A",
        crop_handle=MOON_ACCENT,
    ),
    "moonlit_light": Theme(
        window="#F5F1E8",
        panel="#FFFCF5",
        elevated="#FFFFFF",
        preview="#E7EFF1",
        border="#657B85",
        splitter="#546267",
        accent="#8A4D12",
        accent_hover="#A5784F",
        accent_text="#FFFAF1",
        selected="#D8E9EF",
        text="#1F2B3A",
        muted="#4E6370",
        disabled="#596976",
        hover="#EFE2C8",
        pressed="#E6D8BD",
        grid="#9B344C58",
        shade="#65758990",
        crop_stroke="#E6FFFCF5",
        crop_handle="#70400E",
    ),
    "ascii": Theme(
        window="#171717",
        panel="#202020",
        elevated="#2B2B2B",
        preview="#080808",
        border="#8F8F8F",
        splitter="#606060",
        accent=MOON_ACCENT,
        accent_hover=MOON_ACCENT,
        accent_text="#151515",
        selected="#484848",
        text="#F1F1F1",
        muted="#BDBDBD",
        disabled="#A0A0A0",
        hover="#383838",
        pressed="#4D4D4D",
        grid="#AE090909",
        shade="#80080808",
        crop_stroke="#E6080808",
        crop_handle="#F1F1F1",
        ascii=True,
    ),
}


def normalize_theme(key: str) -> str:
    return key if key in THEMES else DEFAULT_THEME


def theme_name(key: str, language: str | None = None) -> str:
    return tr(THEME_NAMES[key], language=language)


def current_theme() -> Theme:
    application = QApplication.instance()
    key = application.property("asciiNextTheme") if application is not None else None
    return THEMES.get(key, THEMES[DEFAULT_THEME])


def _palette(theme: Theme) -> QPalette:
    palette = QPalette()
    roles = QPalette.ColorRole
    colors = {
        roles.Window: theme.window,
        roles.WindowText: theme.text,
        roles.Base: theme.elevated,
        roles.AlternateBase: theme.panel,
        roles.Text: theme.text,
        roles.Button: theme.elevated,
        roles.ButtonText: theme.text,
        roles.Highlight: theme.accent,
        roles.HighlightedText: theme.accent_text,
        roles.ToolTipBase: theme.elevated,
        roles.ToolTipText: theme.text,
        roles.PlaceholderText: theme.muted,
        roles.Link: theme.accent,
        roles.Light: theme.border,
        roles.Midlight: theme.hover,
        roles.Mid: theme.border,
        roles.Dark: theme.border,
        roles.Shadow: theme.preview,
        roles.BrightText: theme.accent,
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    for role in (roles.Text, roles.WindowText, roles.ButtonText, roles.PlaceholderText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(theme.disabled))
    return palette


def _style(t: Theme) -> str:
    radius = 0 if t.ascii else 5
    return f"""
QMainWindow, QDialog, QScrollArea, QWidget#leftPanel {{
    background: {t.window};
}}
QToolBar, QStatusBar, QFrame#dropZone {{ background: {t.panel}; }}
QToolBar {{ border: 0; spacing: 5px; padding: 7px; }}
QStatusBar, QLabel#mutedLabel {{ color: {t.muted}; }}
QFrame#dropZone {{ border: 1px dashed {t.border}; border-radius: {radius}px; padding: 10px; }}
QFrame#squeezePopup, QToolTip, QMenu {{
    background: {t.elevated}; color: {t.text};
    border: 1px solid {t.border}; border-radius: {radius}px;
}}
QMenu::item:selected {{ background: {t.hover}; color: {t.accent}; }}
QGroupBox {{
    border: 1px solid {t.border}; border-radius: {radius}px;
    margin-top: 12px; padding: 8px 4px 4px; font-weight: 600;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QFrame#previewPanel {{ background: {t.preview}; border: 1px solid {t.border}; border-radius: {radius}px; }}
QLabel#panelTitle {{ font-weight: 600; padding: 4px; }}
QLabel#fontNoticeLabel {{ color: {t.accent}; font-size: 12px; }}
QPushButton, QToolButton {{
    border: 1px solid {t.border}; border-radius: {radius}px;
    background: {t.elevated}; padding: 5px 8px;
}}
QToolBar QToolButton {{ border-color: transparent; background: transparent; }}
QToolButton#cropButton, QToolButton#squeezeButton, QToolButton#resetSettingButton {{ padding: 0; }}
QToolButton#resetSettingButton {{ font-size: 17px; }}
QPushButton:hover:enabled, QToolButton:hover:enabled {{
    background: {t.hover}; color: {t.accent};
    border-color: {t.accent_hover}; border-bottom-color: {t.preview};
}}
QPushButton:pressed, QToolButton:pressed {{ background: {t.pressed}; }}
QToolButton:checked {{ background: {t.selected}; border-color: {t.accent}; }}
QPushButton#primaryButton {{
    background: {t.accent}; color: {t.accent_text}; border-color: {t.accent};
}}
QPushButton#primaryButton:hover, QPushButton#primaryButton:pressed {{
    background: {t.hover}; color: {t.accent}; border-color: {t.accent_hover};
}}
QPushButton#clipboardButton {{ border-style: dotted; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {t.elevated}; border: 1px solid {t.border}; border-radius: {radius}px;
    padding: 2px 4px; min-height: 20px;
}}
QComboBox {{ padding-right: 6px; }}
QComboBox:hover:enabled {{ color: {t.accent}; border-color: {t.accent_hover}; }}
QComboBox::drop-down {{
    subcontrol-origin: border; subcontrol-position: top right;
    background: transparent; border: 0; width: 21px; margin: 1px 2px 1px 0;
}}
QComboBox::down-arrow {{ width: 12px; height: 8px; }}
QComboBox QAbstractItemView {{
    background: {t.elevated}; color: {t.text}; border: 1px solid {t.border};
    selection-background-color: {t.hover}; selection-color: {t.accent};
}}
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {{
    background: {t.hover}; color: {t.accent};
}}
QPushButton:focus, QToolButton:focus, QLineEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QComboBox:focus, QSlider:focus, QCheckBox:focus {{
    border: 1px solid {t.accent};
}}
QPushButton#primaryButton:focus {{ border: 2px solid {t.accent_text}; }}
QSlider, QCheckBox {{ border: 1px solid transparent; }}
QCheckBox {{ spacing: 6px; border-radius: {radius}px; }}
QCheckBox:hover:enabled {{
    color: {t.accent}; background: {t.hover}; border-color: {t.accent_hover};
    border-bottom-color: {t.preview};
}}
QPushButton:disabled, QToolButton:disabled, QCheckBox:disabled, QLineEdit:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    color: {t.disabled}; background: {t.panel}; border-color: {t.border};
}}
QSlider::groove:horizontal {{ height: 4px; background: {t.border}; }}
QSlider::sub-page:horizontal {{ background: {t.accent}; }}
QSlider::handle:horizontal {{
    background: {t.accent}; width: 14px; margin: -5px 0; border-radius: {radius}px;
    border: 1px solid transparent;
}}
QSlider:hover:enabled {{ background: {t.hover}; border-color: {t.accent_hover}; }}
QSlider::handle:horizontal:hover:enabled {{
    background-color: {t.accent_hover}; border-color: {t.hover}; border-bottom-color: {t.preview};
}}
QSlider::handle:horizontal:disabled, QSlider::sub-page:horizontal:disabled {{
    background: {t.disabled};
}}
QPlainTextEdit {{
    background: {t.preview}; color: {t.text}; border: 1px solid transparent; padding: 7px;
    selection-background-color: {t.accent}; selection-color: {t.accent_text};
}}
QPlainTextEdit:focus, QGraphicsView:focus {{ border: 1px solid {t.accent}; }}
QSplitter::handle {{ background: {t.splitter}; }}
QSplitter::handle:hover {{ background: {t.accent}; }}
QSplitter::handle:horizontal {{ width: 3px; }}
QSplitter::handle:vertical {{ height: 3px; }}
QScrollBar {{ background: {t.window}; margin: 0; }}
QScrollBar:vertical {{ width: 11px; }}
QScrollBar:horizontal {{ height: 11px; }}
QScrollBar::handle {{ background: {t.border}; border-radius: {radius}px; }}
QScrollBar::handle:hover {{ background: {t.accent}; }}
QScrollBar::handle:vertical {{ min-height: 24px; }}
QScrollBar::handle:horizontal {{ min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
"""


class ThemeManager(QObject):
    changed = Signal(object)

    def __init__(self, application: QApplication) -> None:
        super().__init__(application)
        self.setObjectName("asciiNextThemeManager")
        self._application = application
        self._system_font = QFont(application.font())
        self._glyph_dir: QTemporaryDir | None = None
        application.setStyle("Fusion")

    @classmethod
    def for_app(cls, application: QApplication | None = None) -> ThemeManager:
        application = application or QApplication.instance()
        return application.findChild(cls, "asciiNextThemeManager") or cls(application)

    def apply(self, key: str) -> None:
        key = normalize_theme(key)
        if self._application.property("asciiNextTheme") == key:
            return
        theme = THEMES[key]
        self._application.setProperty("asciiNextTheme", key)
        font = (
            QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
            if theme.ascii
            else QFont(self._system_font)
        )
        font.setPixelSize(13)
        self._application.setFont(font)
        self._application.setPalette(_palette(theme))
        self._application.setStyleSheet(_style(theme) + self._control_glyphs(key, theme))
        self.changed.emit(theme)

    def _control_glyphs(self, key: str, theme: Theme) -> str:
        if self._glyph_dir is None:
            self._glyph_dir = QTemporaryDir()
        if not self._glyph_dir.isValid():
            return ""
        directory = Path(self._glyph_dir.path()) / key
        directory.mkdir(exist_ok=True)
        rules = []
        states = (("", theme.muted), (":hover", theme.accent), (":disabled", theme.disabled))
        for state, color in states:
            path = directory / f"arrow{state.removeprefix(':')}.png"
            self._draw_arrow(path, color)
            rules.append(f'QComboBox::down-arrow{state} {{ image: url("{path.as_posix()}"); }}')
        if not theme.ascii:
            return "\n".join(rules)
        for state, glyph in (("unchecked", "[ ]"), ("checked", "[x]"), ("indeterminate", "[-]")):
            for suffix, color in (("", theme.text), *states[1:]):
                name = f"check-{state}{suffix.removeprefix(':')}.png"
                selector = f"QCheckBox::indicator:{state}{suffix}"
                self._draw_glyph(directory / name, glyph, color, 23)
                rules.append(f'{selector} {{ image: url("{(directory / name).as_posix()}"); }}')
        for disabled in (False, True):
            path = directory / f"slider-{disabled}.png"
            self._draw_glyph(path, "#", theme.window if disabled else theme.accent_text, 14)
            selector = "QSlider::handle:horizontal" + (":disabled" if disabled else "")
            rules.append(
                f'{selector} {{ background-image: url("{path.as_posix()}"); background-position: center; background-repeat: no-repeat; }}'
            )
        return """
QCheckBox::indicator { width: 23px; height: 16px; }
QSlider::groove:horizontal { height: 4px; border: 1px dashed palette(mid); }
QGroupBox { border-style: dashed; }
QToolButton:focus, QPushButton:focus, QComboBox:focus { border-style: dashed; }
""" + "\n".join(rules)

    @staticmethod
    def _draw_arrow(path: Path, color: str) -> None:
        pixmap = QPixmap(24, 16)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(color), 2.5)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline(QPolygonF([QPointF(5, 6), QPointF(12, 12), QPointF(19, 6)]))
        finally:
            painter.end()
        pixmap.save(str(path))

    @staticmethod
    def _draw_glyph(path: Path, text: str, color: str, width: int) -> None:
        pixmap = QPixmap(width, 16)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        try:
            font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
            font.setPixelSize(13)
            painter.setFont(font)
            painter.setPen(QColor(color))
            painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, text)
        finally:
            painter.end()
        pixmap.save(str(path))
