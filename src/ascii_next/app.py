from __future__ import annotations

import sys
from importlib.resources import as_file, files

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .themes import DEFAULT_THEME, ThemeManager


def apply_dark_theme(application: QApplication) -> None:
    ThemeManager.for_app(application).apply(DEFAULT_THEME)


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

    from .main_window import MainWindow

    window = MainWindow()
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
