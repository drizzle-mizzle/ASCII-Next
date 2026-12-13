from __future__ import annotations

import time

from PIL import Image, ImageDraw
from tests.support import configure_test_settings, wait_for_result

import ascii_next.workers as workers
from ascii_next.app import apply_dark_theme
from ascii_next.main_window import MainWindow
from ascii_next.models import AsciiArt


def test_load_render_update_and_copy(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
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

        window.settings_panel.columns_field.spin_box.setValue(45)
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
    configure_test_settings(tmp_path)
    path = tmp_path / "sample.png"
    Image.new("RGB", (80, 80), "gray").save(path)
    window = MainWindow()
    try:
        window.load_path(path)
        wait_for_result(app, window)
        assert window._result is not None

        window.settings_panel.charset_edit.setText("")
        deadline = time.monotonic() + 2.0
        while window._result is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert window._result is None
        assert not window.export_text_action.isEnabled()
    finally:
        window.close()
        app.processEvents()


def test_processing_controls_and_preview_flag_survive_restart(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    window.settings_panel.smoothing_field.spin_box.setValue(0.55)
    window.settings_panel.local_contrast_field.spin_box.setValue(0.35)
    window.settings_panel.posterize_combo.setCurrentIndex(
        window.settings_panel.posterize_combo.findData(6)
    )
    window.processed_checkbox.setChecked(False)
    assert window._current_settings().smoothing == 0.55
    assert window._current_settings().local_contrast == 0.35
    assert window._current_settings().posterize_levels == 6
    window.close()
    app.processEvents()

    restored = MainWindow()
    try:
        settings = restored._current_settings()
        assert settings.smoothing == 0.55
        assert settings.local_contrast == 0.35
        assert settings.posterize_levels == 6
        assert not restored.processed_checkbox.isChecked()
        assert not restored.image_view._processed_visible
    finally:
        restored.close()
        app.processEvents()


def test_detail_controls_stay_enabled_and_select_their_algorithm(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        assert window.settings_panel.dither_group.isEnabled()
        assert window.settings_panel.edge_group.isEnabled()

        window.settings_panel.dither_strength_field.spin_box.setValue(0.55)
        assert window.settings_panel.algorithm_combo.currentData() == "dithered"
        assert window._current_settings().dither_strength == 0.55
        assert window.settings_panel.edge_group.isEnabled()

        window.settings_panel.edge_strength_field.spin_box.setValue(1.25)
        assert window.settings_panel.algorithm_combo.currentData() == "structural"
        assert window._current_settings().edge_strength == 1.25
        assert window.settings_panel.dither_group.isEnabled()

        window.settings_panel.dither_method_combo.setCurrentIndex(
            window.settings_panel.dither_method_combo.findData("ordered")
        )
        assert window.settings_panel.algorithm_combo.currentData() == "dithered"
        assert window._current_settings().dither_method.value == "ordered"
        assert window.settings_panel.preset_combo.currentData() == "universal"
        assert window.settings_panel.preset_combo.currentText().endswith(" *")
    finally:
        window.close()
        app.processEvents()


def test_load_coalesces_a_scheduled_render(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    path = tmp_path / "sample.png"
    Image.new("RGB", (80, 80), "gray").save(path)
    window = MainWindow()
    try:
        window.load_path(path)
        wait_for_result(app, window)
        assert window._result is not None

        requests = []
        original_request = window._render_controller.request

        def counted_request(*args, **kwargs) -> None:
            requests.append(args)
            original_request(*args, **kwargs)

        monkeypatch.setattr(window._render_controller, "request", counted_request)
        window._schedule_render()
        assert window.load_path(path)

        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert len(requests) == 1
    finally:
        window.close()
        app.processEvents()


def test_failed_new_render_rejects_the_previous_result(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    normal_path = tmp_path / "normal.png"
    extreme_path = tmp_path / "extreme.png"
    Image.new("RGB", (80, 80), "gray").save(normal_path)
    Image.new("RGB", (1, 10000), "gray").save(extreme_path)
    window = MainWindow()
    try:
        window.load_path(normal_path)
        wait_for_result(app, window)
        assert window._image is not None
        old_image = window._image.copy()
        old_settings = window._current_settings()
        old_aspect = window._cell_aspect()

        def delayed_old_render(image, settings, cell_aspect, cancelled) -> AsciiArt:
            time.sleep(0.2)
            return AsciiArt("OLD", 3, 1)

        monkeypatch.setattr(workers, "render_ascii", delayed_old_render)
        monkeypatch.setattr(
            workers,
            "render_processed_preview",
            lambda image, settings, **kwargs: Image.new("L", (1, 1), 128),
        )
        window._render_controller.request(old_image, old_settings, old_aspect)
        assert window.load_path(extreme_path)

        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert window._source_path == extreme_path
        assert window._result is None
        assert not window.export_text_action.isEnabled()
        assert not window.export_png_action.isEnabled()
    finally:
        window.close()
        app.processEvents()
