from __future__ import annotations

import time

from PIL import Image, ImageDraw
from PySide6.QtCore import QSettings

from ascii_live.app import apply_dark_theme
from ascii_live.main_window import MainWindow


def configure_test_settings(tmp_path) -> None:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(tmp_path / "settings"),
    )
    QSettings().clear()


def wait_for_result(app, window: MainWindow, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while window._result is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_load_render_update_and_copy(app, tmp_path) -> None:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(tmp_path / "settings"),
    )
    QSettings().clear()
    apply_dark_theme(app)

    path = tmp_path / "sample.png"
    image = Image.new("RGB", (160, 100), "#172038")
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 10, 100, 90), fill="#e8b75d")
    draw.rectangle((90, 35, 150, 85), fill="#70a0b0")
    image.save(path)

    window = MainWindow()
    try:
        window.show()
        window.load_path(path)
        wait_for_result(app, window)

        assert window._result is not None
        assert window._result.art.columns == 120
        assert window.ascii_view.toPlainText() == window._result.art.text
        assert window.export_text_action.isEnabled()
        assert window.export_png_action.isEnabled()
        assert window.original_size_label.text() == "160 × 100 px"
        assert window.image_view._grid._columns == 120
        assert window.image_view._grid._rows == window._result.art.rows

        window.columns_field.spin_box.setValue(45)
        assert window._result is None
        assert not window.export_text_action.isEnabled()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            app.processEvents()
            if window._result is not None and window._result.art.columns == 45:
                break
            time.sleep(0.01)
        assert window._result is not None
        assert window._result.art.columns == 45
        assert len(window.ascii_view.toPlainText().split("\n")[0]) == 45

        window.copy_ascii()
        assert app.clipboard().text() == window._result.art.text
    finally:
        window.close()
        app.processEvents()


def test_invalid_charset_disables_stale_export(app, tmp_path) -> None:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(tmp_path / "settings"),
    )
    QSettings().clear()

    path = tmp_path / "sample.png"
    Image.new("RGB", (80, 80), "gray").save(path)
    window = MainWindow()
    try:
        window.load_path(path)
        wait_for_result(app, window)
        assert window._result is not None

        window.charset_edit.setText("")
        deadline = time.monotonic() + 2.0
        while window._result is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert window._result is None
        assert not window.export_text_action.isEnabled()
    finally:
        window.close()
        app.processEvents()
