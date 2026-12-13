from __future__ import annotations

import pytest
from PIL import Image
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent
from PySide6.QtWidgets import QApplication
from tests.support import configure_test_settings, wait_for_result

from ascii_next.app import apply_dark_theme
from ascii_next.engine import calculate_grid
from ascii_next.image_view import ImageView
from ascii_next.main_window import MainWindow


def send_mouse(
    view: ImageView,
    event_type: QEvent.Type,
    scene_point: tuple[float, float],
    button: Qt.MouseButton,
    buttons: Qt.MouseButton,
) -> None:
    viewport_point = view.mapFromScene(QPointF(*scene_point))
    event = QMouseEvent(
        event_type,
        QPointF(viewport_point),
        QPointF(view.viewport().mapToGlobal(viewport_point)),
        button,
        buttons,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(view.viewport(), event)


def drag(
    view: ImageView,
    start: tuple[float, float],
    end: tuple[float, float],
) -> None:
    send_mouse(
        view,
        QEvent.Type.MouseButtonPress,
        start,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
    )
    send_mouse(
        view,
        QEvent.Type.MouseMove,
        end,
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
    )
    send_mouse(
        view,
        QEvent.Type.MouseButtonRelease,
        end,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
    )


def test_crop_overlay_shading_resize_and_move(app) -> None:
    image = QImage(200, 100, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    view = ImageView()
    view.resize(800, 450)
    view.show()
    view.set_image(image)
    view.set_grid(40, 10)
    app.processEvents()

    view.set_crop_enabled(True)
    app.processEvents()
    assert view.crop_box() == (20, 10, 180, 90)
    assert view._grid._rect == view._crop_rect

    outside = view.mapFromScene(QPointF(5, 50))
    inside = view.mapFromScene(QPointF(100, 50))
    view.set_grid_visible(False)
    app.processEvents()
    pixels = view.viewport().grab().toImage()
    assert pixels.pixelColor(outside).value() < pixels.pixelColor(inside).value() - 50

    drag(view, (20, 10), (40, 25))
    assert view._crop_rect.left() == pytest.approx(40, abs=1)
    assert view._crop_rect.top() == pytest.approx(25, abs=1)
    assert view._crop_rect.right() == pytest.approx(180, abs=1)
    assert view._crop_rect.bottom() == pytest.approx(90, abs=1)

    view.set_crop_rect(QRectF(40, 25, 140, 65))
    original_size = view._crop_rect.size()
    drag(view, (110, 55), (140, 75))
    assert view._crop_rect.size() == original_size
    assert view._crop_rect.right() <= 200
    assert view._crop_rect.bottom() <= 100
    assert view._crop_rect.left() > 40
    assert view._crop_rect.top() > 25

    drag(view, (5, 5), (30, 20))
    assert view._crop_rect.left() == pytest.approx(5, abs=1)
    assert view._crop_rect.top() == pytest.approx(5, abs=1)
    assert view._crop_rect.width() >= 20
    assert view._crop_rect.height() >= 10

    view.set_crop_enabled(False)
    assert view.crop_box() is None
    assert view._grid._rect == view._scene.sceneRect()
    view.close()


def test_identical_grid_preserves_the_processed_preview(app) -> None:
    image = QImage(30, 20, QImage.Format.Format_RGB32)
    image.fill(QColor("gray"))
    view = ImageView()
    view.set_image(image)
    view.set_grid(12, 4)
    view.set_processed_image(image)
    before = view._processed_item.pixmap().cacheKey()
    view.set_grid(12, 4)
    assert view._processed_item.pixmap().cacheKey() == before
    view.set_grid(13, 4)
    assert view._processed_item.pixmap().isNull()
    view.close()


def test_crop_drives_render_and_resets_on_new_image(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    apply_dark_theme(app)

    path = tmp_path / "halves.png"
    image = Image.new("RGB", (200, 100), "black")
    image.paste("white", (100, 0, 200, 100))
    image.save(path)

    window = MainWindow()
    try:
        window.show()
        window.load_path(path)
        wait_for_result(app, window)
        assert not window.crop_button.icon().isNull()

        window.crop_button.click()
        window.image_view.set_crop_rect(QRectF(0, 0, 100, 100))
        wait_for_result(app, window)

        assert window.crop_button.isChecked()
        assert window.image_view.crop_box() == (0, 0, 100, 100)
        assert window._render_source().size == (100, 100)
        assert set(window._result.art.text) <= {" ", "\n"}
        _, expected_rows = calculate_grid((100, 100), 120, window._cell_aspect())
        assert window._result.art.rows == expected_rows
        assert window.image_view._grid._rows == expected_rows
        assert window.original_size_label.text() == "200 × 100 px · кроп 100 × 100 px"
        assert window.export_text_action.isEnabled()
        assert window.export_png_action.isEnabled()

        window.image_view.set_crop_rect(QRectF(100, 0, 100, 100))
        wait_for_result(app, window)
        assert set(window._result.art.text) <= {"@", "\n"}

        window.crop_button.click()
        wait_for_result(app, window)
        assert window.image_view.crop_box() is None
        assert window._render_source().size == (200, 100)
        _, full_rows = calculate_grid((200, 100), 120, window._cell_aspect())
        assert window._result.art.rows == full_rows
        assert window.original_size_label.text() == "200 × 100 px"

        window.crop_button.click()
        assert window.image_view.crop_enabled
        window.load_path(path)
        wait_for_result(app, window)
        assert not window.crop_button.isChecked()
        assert not window.image_view.crop_enabled
        assert window.image_view.crop_box() is None
    finally:
        window.close()
        app.processEvents()


def test_processed_preview_matches_crop_and_toggles_without_rerender(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    apply_dark_theme(app)

    path = tmp_path / "halves.png"
    image = Image.new("RGB", (200, 100), "black")
    image.paste("white", (100, 0, 200, 100))
    image.save(path)

    window = MainWindow()
    try:
        window.show()
        window.load_path(path)
        wait_for_result(app, window)
        scene_rect = QRectF(window.image_view._scene.sceneRect())
        item = window.image_view._processed_item
        assert window._result.processed_preview is not None
        assert window._result.processed_preview.mode == "L"
        assert item.pixmap().width() == 200
        assert item.pixmap().height() == 100
        assert item.isVisible()

        result = window._result
        text = window.ascii_view.toPlainText()
        window.processed_checkbox.click()
        assert not item.isVisible()
        assert window._result is result
        assert window.ascii_view.toPlainText() == text
        window.processed_checkbox.click()
        assert item.isVisible()
        assert window._result is result

        window.crop_button.click()
        window.image_view.set_crop_rect(QRectF(0, 0, 100, 100))
        assert item.pixmap().isNull()
        wait_for_result(app, window)
        assert item.pos() == QPointF(0, 0)
        assert item.pixmap().width() == 100
        assert item.pixmap().height() == 100
        assert item.pixmap().toImage().pixelColor(50, 50).value() == 0
        assert window.image_view._scene.sceneRect() == scene_rect

        window.image_view.set_crop_rect(QRectF(100, 0, 100, 100))
        assert item.pixmap().isNull()
        wait_for_result(app, window)
        assert item.pos() == QPointF(100, 0)
        assert item.pixmap().toImage().pixelColor(50, 50).value() == 255
        assert item.zValue() < window.image_view._grid.zValue()
        assert window.image_view._scene.sceneRect() == scene_rect
    finally:
        window.close()
        app.processEvents()


def test_large_processed_preview_exactly_covers_crop(app, tmp_path) -> None:
    configure_test_settings(tmp_path)

    path = tmp_path / "large-halves.png"
    image = Image.new("RGB", (4000, 1000), "black")
    image.paste("white", (2000, 0, 4000, 1000))
    image.save(path)

    window = MainWindow()
    try:
        window.load_path(path)
        wait_for_result(app, window)
        item = window.image_view._processed_item
        scene_rect = window.image_view._scene.sceneRect()
        assert scene_rect == QRectF(0, 0, 4000, 1000)
        assert item.pixmap().width() == 1400
        assert item.sceneBoundingRect() == scene_rect

        window.crop_button.click()
        window.image_view.set_crop_rect(QRectF(2000, 0, 2000, 1000))
        wait_for_result(app, window)
        assert item.pixmap().width() == 1400
        assert item.sceneBoundingRect() == QRectF(2000, 0, 2000, 1000)
        assert window.image_view._scene.sceneRect() == scene_rect
    finally:
        window.close()
        app.processEvents()


def test_hidden_preview_is_computed_only_when_enabled(app, tmp_path) -> None:
    configure_test_settings(tmp_path)

    path = tmp_path / "sample.png"
    Image.new("RGB", (80, 80), "gray").save(path)
    window = MainWindow()
    try:
        window.processed_checkbox.setChecked(False)
        window.load_path(path)
        wait_for_result(app, window)
        assert window._result.processed_preview is None
        assert not window.image_view._processed_item.isVisible()

        result = window._result
        window.processed_checkbox.setChecked(True)
        assert window._result is None
        wait_for_result(app, window)
        assert window._result is not result
        assert window._result.processed_preview is not None
        assert window.image_view._processed_item.isVisible()
    finally:
        window.close()
        app.processEvents()
