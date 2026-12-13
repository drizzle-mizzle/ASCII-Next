from __future__ import annotations

from tests.support import configure_test_settings, wait_for_result, wait_until

import ascii_next.main_window as main_window_module
from ascii_next.app import application_icon
from ascii_next.main_window import MainWindow
from ascii_next.models import Algorithm


def test_application_icon_resource(app) -> None:
    icon = application_icon()
    assert not icon.isNull()
    assert not icon.pixmap(16, 16).isNull()
    assert not icon.pixmap(256, 256).isNull()


def test_builtin_landscape_loads_on_startup(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        window.show()
        wait_for_result(app, window)
        assert window._result is not None
        assert not window.windowIcon().isNull()
        assert not window.windowIcon().pixmap(32, 32).isNull()
        assert window._source_path is not None
        assert window._source_path.name == "default_landscape.png"
        assert window.original_size_label.text() == "900 × 560 px"
        assert window.file_label.text() == "Встроенный пейзаж с луной"
        assert window.windowTitle() == "Пейзаж с луной — ASCII Next"
        assert window._last_directory != str(window._source_path.parent)
        panel = window.settings_panel
        settings = panel.settings()
        assert panel.preset_key == "universal"
        assert settings.algorithm == Algorithm.CLASSIC
        assert settings.gamma == 0.85
        assert panel.charset_preset_combo.currentData() == "ascii_detailed"
        assert panel.font_preset_key == "monospace"
        assert panel.font_size_value == 9
        assert window._result.art.columns == 120
        assert window.ascii_view.toPlainText() == window._result.art.text
        assert window.export_png_action.isEnabled()
    finally:
        window.close()
        app.processEvents()


def test_initial_render_skips_the_edit_delay(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        # No wall-clock threshold. The request must be queued in the load handler.
        busy_at_load = []
        window._media.loaded.connect(
            lambda _: busy_at_load.append(window._render_controller._running)
        )
        wait_for_result(app, window)
        assert busy_at_load == [True]
        window._schedule_render()
        assert window._preview._edit_timer.isActive()
    finally:
        window.close()
        app.processEvents()


def test_missing_builtin_landscape_is_nonfatal(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    monkeypatch.setattr(main_window_module, "files", lambda package: tmp_path)
    monkeypatch.setattr(main_window_module.QMessageBox, "critical", lambda *args: None)
    window = MainWindow()
    try:
        assert window._image is None
        assert window._result is None
        wait_until(app, lambda: window.statusBar().currentMessage() == "Демонстрация недоступна.")
        assert not window.export_text_action.isEnabled()
    finally:
        window.close()
        app.processEvents()
