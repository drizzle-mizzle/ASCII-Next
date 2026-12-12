from __future__ import annotations

import time

from PySide6.QtCore import QSettings

from ascii_live.app import application_icon
from ascii_live.main_window import MainWindow


def test_application_icon_resource(app) -> None:
    icon = application_icon()
    assert not icon.isNull()
    assert not icon.pixmap(16, 16).isNull()
    assert not icon.pixmap(256, 256).isNull()


def test_builtin_landscape_loads_on_startup(app, tmp_path) -> None:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(tmp_path / "settings"),
    )
    QSettings().clear()

    window = MainWindow()
    try:
        window.show()
        deadline = time.monotonic() + 5.0
        while window._result is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

        assert window._result is not None
        assert not window.windowIcon().isNull()
        assert not window.windowIcon().pixmap(32, 32).isNull()
        assert window._source_path is not None
        assert window._source_path.name == "default_landscape.png"
        assert window.original_size_label.text() == "900 × 560 px"
        assert window.file_label.text() == "Встроенный пейзаж с луной"
        assert window.windowTitle() == "Пейзаж с луной — ASCII Live"
        assert window._last_directory != str(window._source_path.parent)
        assert window.ascii_view.toPlainText() == window._result.art.text
        assert window.export_png_action.isEnabled()
    finally:
        window.close()
        app.processEvents()
