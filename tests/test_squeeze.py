from __future__ import annotations

from PIL import Image
from PySide6.QtCore import QRectF
from tests.support import configure_test_settings, wait_for_result

from ascii_next.main_window import MainWindow


def test_squeeze_popup_sliders_crop_and_reset(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    path = tmp_path / "sample.png"
    Image.new("RGB", (200, 100), "gray").save(path)
    window = MainWindow()
    try:
        window.show()
        window.load_path(path)
        wait_for_result(app, window)
        assert not window.squeeze_button.icon().isNull()

        window.squeeze_button.click()
        assert window.squeeze_popup.isVisible()
        window.squeeze_popup.x_slider.setValue(50)
        window.squeeze_popup.y_slider.setValue(40)
        wait_for_result(app, window)
        assert window._render_source().size == (100, 40)
        assert window.image_view._scene.sceneRect() == QRectF(0, 0, 100, 40)
        assert window.original_size_label.text() == "200 × 100 px · масштаб 100 × 40 px"
        assert window._result.art.columns == 120

        window.crop_button.click()
        window.image_view.set_crop_rect(QRectF(0, 0, 50, 40))
        wait_for_result(app, window)
        assert window._render_source().size == (50, 40)
        assert window._result.processed_preview is not None
        assert window.image_view._processed_item.sceneBoundingRect() == QRectF(0, 0, 50, 40)

        window.squeeze_popup.reset_button.click()
        wait_for_result(app, window)
        assert window._squeeze_horizontal == 1.0
        assert window._squeeze_vertical == 1.0
        assert window.squeeze_popup.x_slider.value() == 100
        assert window.squeeze_popup.y_slider.value() == 100
        assert window._display_image.size == (200, 100)
        assert window._render_source().size == (100, 100)
        assert window.image_view.crop_enabled
        assert window.original_size_label.text() == "200 × 100 px · кроп 100 × 100 px"

        window.load_path(path)
        wait_for_result(app, window)
        assert not window.image_view.crop_enabled
        assert window._render_source().size == (200, 100)
        assert window.squeeze_popup.x_slider.value() == 100
    finally:
        window.squeeze_popup.hide()
        window.close()
        app.processEvents()
