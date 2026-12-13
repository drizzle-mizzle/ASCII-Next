from __future__ import annotations

import sys
from importlib.resources import as_file, files

from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QApplication

_STYLE = """
QWidget { font-size: 13px; }
QMainWindow, QScrollArea, QWidget#leftPanel { background: #17191f; }
QToolBar { background: #1d2027; border: 0; spacing: 5px; padding: 7px; }
QToolButton { padding: 6px 9px; border-radius: 5px; }
QToolButton:hover { background: #303542; }
QToolButton:disabled { color: #707683; }
QToolButton#cropButton, QToolButton#squeezeButton { padding: 4px; border: 1px solid transparent; }
QToolButton#cropButton:hover, QToolButton#squeezeButton:hover { border-color: #414959; }
QToolButton#cropButton:checked { background: #35415e; border-color: #6577e8; }
QFrame#squeezePopup {
    background: #222630;
    border: 1px solid #596273;
    border-radius: 8px;
}
QFrame#squeezePopup QLabel { color: #e6e9ef; }
QGroupBox {
    border: 1px solid #30343e;
    border-radius: 7px;
    margin-top: 12px;
    padding: 12px 9px 9px 9px;
    font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #cbd1dc; }
QFrame#dropZone {
    background: #1d2027;
    border: 1px dashed #596273;
    border-radius: 8px;
    padding: 10px;
}
QFrame#previewPanel { background: #101216; border: 1px solid #292d36; border-radius: 5px; }
QLabel#panelTitle { color: #e6e9ef; font-weight: 600; padding: 4px; }
QLabel#mutedLabel { color: #8d96a7; }
QLabel#fontNoticeLabel { color: #d6bc80; font-size: 12px; }
QPushButton {
    background: #343a48;
    border: 1px solid #414959;
    border-radius: 5px;
    padding: 7px 11px;
}
QPushButton:hover { background: #414a5c; }
QPushButton:pressed { background: #292f3c; }
QPushButton#primaryButton { background: #536dfe; border-color: #6980ff; color: white; }
QPushButton#primaryButton:hover { background: #667dff; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QFontComboBox {
    background: #222630;
    border: 1px solid #393f4d;
    border-radius: 4px;
    padding: 4px 6px;
    min-height: 20px;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QFontComboBox:focus {
    border-color: #6980ff;
}
QComboBox QAbstractItemView { background: #222630; selection-background-color: #46516a; }
QSlider::groove:horizontal { height: 4px; background: #353b48; border-radius: 2px; }
QSlider::handle:horizontal {
    background: #8191ff;
    width: 14px;
    margin: -5px 0;
    border-radius: 7px;
}
QSlider::sub-page:horizontal { background: #6577e8; border-radius: 2px; }
QCheckBox { spacing: 7px; }
QPlainTextEdit {
    background: #101216;
    color: #e8ebf0;
    border: 0;
    padding: 7px;
    selection-background-color: #46516a;
}
QSplitter::handle { background: #252932; }
QSplitter::handle:horizontal { width: 3px; }
QSplitter::handle:vertical { height: 3px; }
QStatusBar { background: #1d2027; color: #aab2c0; }
QScrollBar:vertical { background: #17191f; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: #414959; min-height: 24px; border-radius: 5px; }
QScrollBar:horizontal { background: #101216; height: 11px; margin: 0; }
QScrollBar::handle:horizontal { background: #414959; min-width: 24px; border-radius: 5px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
"""


def apply_dark_theme(application: QApplication) -> None:
    application.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#17191f"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#e6e9ef"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#101216"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#222630"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#e6e9ef"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#292e39"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#e6e9ef"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#6577e8"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#222630"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#e6e9ef"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#7c8595"))
    application.setPalette(palette)
    application.setStyleSheet(_STYLE)


def application_icon() -> QIcon:
    resource = files("ascii_next").joinpath("assets/icon.png")
    with as_file(resource) as icon_path:
        return QIcon(str(icon_path))


def main() -> int:
    application = QApplication(sys.argv)
    application.setOrganizationName("ASCII-Next")
    application.setApplicationName("ASCII-Next")
    application.setApplicationDisplayName("ASCII Next – Advanced ASCII Art Generator")
    application.setWindowIcon(application_icon())
    apply_dark_theme(application)

    from .main_window import MainWindow

    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
