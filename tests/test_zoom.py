from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from tests.support import configure_test_settings, wait_for_result

from ascii_next.main_window import MainWindow


def test_original_and_ascii_zoom_sliders_and_centering(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        window.show()
        wait_for_result(app, window)
        assert window.original_zoom.slider.singleStep() == 5
        assert window.ascii_zoom.slider.singleStep() == 5

        window.actual_button.click()
        window.original_zoom.slider.setValue(150)
        assert window.image_view.transform().m11() == pytest.approx(1.5)
        assert window.original_zoom.value_label.text() == "150%"
        window.fit_button.click()
        assert window.original_zoom.slider.value() == round(
            window.image_view.transform().m11() * 100
        )

        original_text = window.ascii_view.toPlainText()
        base_size = window.settings_panel.ascii_font().pointSizeF()
        window.ascii_zoom.slider.setValue(150)
        assert window.ascii_view.font().pointSizeF() == pytest.approx(base_size * 1.5)
        assert window.ascii_view.toPlainText() == original_text
        assert window.settings_panel.ascii_font().pointSizeF() == base_size
        assert window.ascii_view.document().defaultTextOption().alignment() == (
            Qt.AlignmentFlag.AlignHCenter
        )
        assert window.ascii_view.viewport().geometry().top() > 0
    finally:
        window.close()
        app.processEvents()
