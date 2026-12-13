from __future__ import annotations

import math
from typing import ClassVar

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap, QRegion, QTransform
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QSizePolicy,
)

from .controls import MAX_ZOOM_PERCENT, MIN_ZOOM_PERCENT
from .themes import Theme, current_theme


class GridOverlay(QGraphicsItem):
    def __init__(self) -> None:
        super().__init__()
        self.theme = current_theme()
        self._rect = QRectF()
        self._columns = 0
        self._rows = 0
        self.setZValue(10)

    def set_geometry(self, rect: QRectF, columns: int, rows: int) -> bool:
        if (rect, columns, rows) == (self._rect, self._columns, self._rows):
            return False
        if rect != self._rect:
            self.prepareGeometryChange()
        self._rect = QRectF(rect)
        self._columns = columns
        self._rows = rows
        self.update()
        return True

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(self, painter: QPainter, option, widget=None) -> None:
        if self._columns < 1 or self._rows < 1 or self._rect.isEmpty():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(QColor(self.theme.grid))
        pen.setCosmetic(True)
        pen.setWidth(1)
        painter.setPen(pen)

        lines: list[QLineF] = []
        for column in range(1, self._columns):
            x = self._rect.left() + self._rect.width() * column / self._columns
            lines.append(QLineF(x, self._rect.top(), x, self._rect.bottom()))
        for row in range(1, self._rows):
            y = self._rect.top() + self._rect.height() * row / self._rows
            lines.append(QLineF(self._rect.left(), y, self._rect.right(), y))
        painter.drawLines(lines)


class ImageView(QGraphicsView):
    cropChanged = Signal()
    zoomChanged = Signal(int)

    _HANDLE_CURSORS: ClassVar[dict[str, Qt.CursorShape]] = {
        "top_left": Qt.CursorShape.SizeFDiagCursor,
        "bottom_right": Qt.CursorShape.SizeFDiagCursor,
        "top_right": Qt.CursorShape.SizeBDiagCursor,
        "bottom_left": Qt.CursorShape.SizeBDiagCursor,
        "left": Qt.CursorShape.SizeHorCursor,
        "right": Qt.CursorShape.SizeHorCursor,
        "top": Qt.CursorShape.SizeVerCursor,
        "bottom": Qt.CursorShape.SizeVerCursor,
    }

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item = QGraphicsPixmapItem()
        self._pixmap_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self._pixmap_item)
        self._processed_item = QGraphicsPixmapItem()
        self._processed_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._processed_item.setZValue(1)
        self._processed_item.setVisible(False)
        self._scene.addItem(self._processed_item)
        self._processed_visible = True
        self._grid = GridOverlay()
        self._scene.addItem(self._grid)
        self._has_image = False
        self._auto_fit = True
        self._grid_columns = 0
        self._grid_rows = 0
        self._crop_enabled = False
        self._crop_rect = QRectF()
        self._crop_drag: str | None = None
        self._crop_press_scene = QPointF()
        self._crop_press_rect = QRectF()
        self._crop_before_drag = QRectF()

        self.apply_theme(current_theme())
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(220)
        self.viewport().setMouseTracking(True)

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.setBackgroundBrush(QColor(theme.preview))
        self._grid.theme = theme
        self._grid.update()
        self.viewport().update()

    @property
    def crop_enabled(self) -> bool:
        return self._crop_enabled

    def set_image(self, image: QImage) -> None:
        self.set_processed_image(None)
        pixmap = QPixmap.fromImage(image)
        self._pixmap_item.setPixmap(pixmap)
        rect = QRectF(pixmap.rect())
        self._scene.setSceneRect(rect)
        self._has_image = not pixmap.isNull()
        self._auto_fit = True
        self._grid_columns = 0
        self._grid_rows = 0
        self._crop_enabled = False
        self._crop_rect = QRectF()
        self._crop_drag = None
        self._refresh_grid()
        self.viewport().unsetCursor()
        self.fit_image()

    def update_image(self, image: QImage) -> None:
        """Replace pixels without resetting zoom, and keep crop in relative coordinates."""
        old_rect = QRectF(self._scene.sceneRect())
        old_crop = QRectF(self._crop_rect)
        pixmap = QPixmap.fromImage(image)
        self._pixmap_item.setPixmap(pixmap)
        new_rect = QRectF(pixmap.rect())
        self._scene.setSceneRect(new_rect)
        self._has_image = not pixmap.isNull()
        if self._crop_enabled and not old_rect.isEmpty() and not new_rect.isEmpty():
            scale_x = new_rect.width() / old_rect.width()
            scale_y = new_rect.height() / old_rect.height()
            scaled = QRectF(
                old_crop.left() * scale_x,
                old_crop.top() * scale_y,
                old_crop.width() * scale_x,
                old_crop.height() * scale_y,
            ).intersected(new_rect)
            width = min(new_rect.width(), max(1.0, scaled.width()))
            height = min(new_rect.height(), max(1.0, scaled.height()))
            left = min(max(scaled.left(), new_rect.left()), new_rect.right() - width)
            top = min(max(scaled.top(), new_rect.top()), new_rect.bottom() - height)
            self._crop_rect = QRectF(left, top, width, height)
        self._crop_drag = None
        self._refresh_grid()
        if self._auto_fit and old_rect != new_rect:
            self.fit_image()
        self.viewport().update()

    def set_processed_image(self, image: QImage | None, target_rect: QRectF | None = None) -> None:
        """Scale the processed preview into its exact source-image rectangle."""
        if image is None or image.isNull():
            self._processed_item.setPixmap(QPixmap())
            self._processed_item.resetTransform()
            self._processed_item.setPos(0, 0)
            self._processed_item.setVisible(False)
            return
        if target_rect is None:
            target_rect = QRectF(0, 0, image.width(), image.height())
        self._processed_item.setPixmap(QPixmap.fromImage(image))
        self._processed_item.setTransform(
            QTransform.fromScale(
                target_rect.width() / image.width(),
                target_rect.height() / image.height(),
            )
        )
        self._processed_item.setPos(target_rect.topLeft())
        self._processed_item.setVisible(self._processed_visible)

    def set_processed_visible(self, visible: bool) -> None:
        self._processed_visible = visible
        self._processed_item.setVisible(visible and not self._processed_item.pixmap().isNull())

    def set_grid(self, columns: int, rows: int) -> None:
        self._grid_columns = columns
        self._grid_rows = rows
        self._refresh_grid()

    def _refresh_grid(self) -> None:
        rect = self._crop_rect if self._crop_enabled else self._scene.sceneRect()
        if self._grid.set_geometry(rect, self._grid_columns, self._grid_rows):
            self.set_processed_image(None)

    def set_grid_visible(self, visible: bool) -> None:
        self._grid.setVisible(visible)

    def set_crop_enabled(self, enabled: bool) -> None:
        enabled = enabled and self._has_image
        if self._crop_enabled == enabled:
            return
        self._crop_enabled = enabled
        self._crop_drag = None
        if enabled:
            bounds = self._scene.sceneRect()
            self._crop_rect = QRectF(
                bounds.left() + bounds.width() * 0.1,
                bounds.top() + bounds.height() * 0.1,
                bounds.width() * 0.8,
                bounds.height() * 0.8,
            )
        else:
            self._crop_rect = QRectF()
            self.viewport().unsetCursor()
        self._refresh_grid()
        self.viewport().update()
        self.cropChanged.emit()

    def set_crop_rect(self, rect: QRectF) -> None:
        """Set a crop rectangle in source-image coordinates."""
        if not self._crop_enabled:
            return
        normalized = rect.normalized().intersected(self._scene.sceneRect())
        if normalized.width() < 1 or normalized.height() < 1:
            return
        if normalized == self._crop_rect:
            return
        self._crop_rect = normalized
        self._refresh_grid()
        self.viewport().update()
        self.cropChanged.emit()

    def crop_box(self) -> tuple[int, int, int, int] | None:
        """Return the selected Pillow crop box, or None for the full image."""
        if not self._crop_enabled or not self._has_image:
            return None
        bounds = self._scene.sceneRect()
        rect = self._crop_rect.normalized().intersected(bounds)
        if rect.isEmpty():
            return None
        left = max(math.floor(bounds.left()), math.floor(rect.left()))
        top = max(math.floor(bounds.top()), math.floor(rect.top()))
        right = min(math.ceil(bounds.right()), math.ceil(rect.right()))
        bottom = min(math.ceil(bounds.bottom()), math.ceil(rect.bottom()))
        right = max(left + 1, right)
        bottom = max(top + 1, bottom)
        return left, top, right, bottom

    def fit_image(self) -> None:
        if not self._has_image:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        fit = self.transform().m11()
        limited = min(MAX_ZOOM_PERCENT / 100, max(MIN_ZOOM_PERCENT / 100, fit))
        if limited != fit:
            self.resetTransform()
            self.scale(limited, limited)
            self.centerOn(self._scene.sceneRect().center())
        self._auto_fit = True
        self._notify_zoom()

    def actual_size(self) -> None:
        if not self._has_image:
            return
        self.resetTransform()
        self._auto_fit = False
        self._notify_zoom()

    def set_zoom_percent(self, percent: int) -> None:
        if not self._has_image:
            return
        target = min(max(percent, MIN_ZOOM_PERCENT), MAX_ZOOM_PERCENT) / 100.0
        center = self.mapToScene(self.viewport().rect().center())
        self.resetTransform()
        self.scale(target, target)
        self.centerOn(center)
        self._auto_fit = False
        self._notify_zoom()

    def _notify_zoom(self) -> None:
        self.zoomChanged.emit(max(1, round(self.transform().m11() * 100)))

    def _viewport_rect(self, scene_rect: QRectF) -> QRectF:
        top_left = QPointF(self.mapFromScene(scene_rect.topLeft()))
        bottom_right = QPointF(self.mapFromScene(scene_rect.bottomRight()))
        return QRectF(top_left, bottom_right)

    def _viewport_crop_rect(self) -> QRectF:
        return self._viewport_rect(self._crop_rect)

    @staticmethod
    def _handle_centers(rect: QRectF) -> dict[str, QPointF]:
        x = rect.left()
        y = rect.top()
        middle_x = rect.center().x()
        middle_y = rect.center().y()
        right = rect.right()
        bottom = rect.bottom()
        return {
            "top_left": QPointF(x, y),
            "top": QPointF(middle_x, y),
            "top_right": QPointF(right, y),
            "right": QPointF(right, middle_y),
            "bottom_right": QPointF(right, bottom),
            "bottom": QPointF(middle_x, bottom),
            "bottom_left": QPointF(x, bottom),
            "left": QPointF(x, middle_y),
        }

    def _handle_at(self, position: QPointF) -> str | None:
        for name, center in self._handle_centers(self._viewport_crop_rect()).items():
            hit_rect = QRectF(center.x() - 7, center.y() - 7, 14, 14)
            if hit_rect.contains(position):
                return name
        return None

    def _update_crop_cursor(self, position: QPointF) -> None:
        handle = self._handle_at(position)
        if handle is not None:
            self.viewport().setCursor(self._HANDLE_CURSORS[handle])
        elif self._viewport_crop_rect().contains(position):
            self.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def _clamp_scene_point(self, point: QPointF) -> QPointF:
        bounds = self._scene.sceneRect()
        return QPointF(
            min(max(point.x(), bounds.left()), bounds.right()),
            min(max(point.y(), bounds.top()), bounds.bottom()),
        )

    def _minimum_crop_size(self) -> tuple[float, float]:
        scale = max(abs(self.transform().m11()), 0.0001)
        bounds = self._scene.sceneRect()
        return (
            min(bounds.width(), max(1.0, 8.0 / scale)),
            min(bounds.height(), max(1.0, 8.0 / scale)),
        )

    def _updated_crop_rect(self, scene_position: QPointF) -> QRectF:
        bounds = self._scene.sceneRect()
        original = self._crop_press_rect.normalized()
        minimum_width, minimum_height = self._minimum_crop_size()
        mode = self._crop_drag

        if mode == "move":
            delta = scene_position - self._crop_press_scene
            dx = min(
                max(delta.x(), bounds.left() - original.left()),
                bounds.right() - original.right(),
            )
            dy = min(
                max(delta.y(), bounds.top() - original.top()),
                bounds.bottom() - original.bottom(),
            )
            return original.translated(dx, dy)

        if mode == "new":
            anchor = self._crop_press_scene
            if scene_position.x() >= anchor.x():
                left = min(anchor.x(), bounds.right() - minimum_width)
                right = max(scene_position.x(), left + minimum_width)
            else:
                right = max(anchor.x(), bounds.left() + minimum_width)
                left = min(scene_position.x(), right - minimum_width)
            if scene_position.y() >= anchor.y():
                top = min(anchor.y(), bounds.bottom() - minimum_height)
                bottom = max(scene_position.y(), top + minimum_height)
            else:
                bottom = max(anchor.y(), bounds.top() + minimum_height)
                top = min(scene_position.y(), bottom - minimum_height)
            return QRectF(QPointF(left, top), QPointF(right, bottom))

        left = original.left()
        top = original.top()
        right = original.right()
        bottom = original.bottom()
        if mode and "left" in mode:
            left = min(max(scene_position.x(), bounds.left()), right - minimum_width)
        if mode and "right" in mode:
            right = max(min(scene_position.x(), bounds.right()), left + minimum_width)
        if mode and "top" in mode:
            top = min(max(scene_position.y(), bounds.top()), bottom - minimum_height)
        if mode and "bottom" in mode:
            bottom = max(min(scene_position.y(), bounds.bottom()), top + minimum_height)
        return QRectF(QPointF(left, top), QPointF(right, bottom))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self._crop_enabled or not self._has_image:
            return

        crop_rect = self._viewport_crop_rect()
        image_rect = self._viewport_rect(self._scene.sceneRect())
        painter = QPainter(self.viewport())
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            outside = QRegion(image_rect.toAlignedRect()).subtracted(
                QRegion(crop_rect.toAlignedRect())
            )
            painter.setClipRegion(outside)
            painter.fillRect(image_rect, QColor(self._theme.shade))
            painter.setClipping(False)

            painter.setPen(QPen(QColor(self._theme.crop_stroke), 3))
            painter.drawRect(crop_rect)
            painter.setPen(QPen(QColor(self._theme.crop_handle), 1))
            painter.drawRect(crop_rect)
            for center in self._handle_centers(crop_rect).values():
                handle = QRectF(center.x() - 4, center.y() - 4, 8, 8)
                painter.fillRect(handle, QColor(self._theme.crop_handle))
                painter.setPen(QPen(QColor(self._theme.crop_stroke), 1))
                painter.drawRect(handle)
        finally:
            painter.end()

    def mousePressEvent(self, event) -> None:
        if self._crop_enabled and event.button() == Qt.MouseButton.LeftButton:
            scene_position = self._clamp_scene_point(self.mapToScene(event.position().toPoint()))
            image_rect = self._viewport_rect(self._scene.sceneRect())
            if image_rect.contains(event.position()):
                handle = self._handle_at(event.position())
                self._crop_before_drag = QRectF(self._crop_rect)
                self._crop_press_scene = scene_position
                if handle is not None:
                    self._crop_drag = handle
                    self._crop_press_rect = QRectF(self._crop_rect)
                elif self._viewport_crop_rect().contains(event.position()):
                    self._crop_drag = "move"
                    self._crop_press_rect = QRectF(self._crop_rect)
                else:
                    self._crop_drag = "new"
                    self._crop_press_rect = QRectF()
                    self._crop_rect = QRectF(scene_position, scene_position)
                    self._refresh_grid()
                    self.viewport().update()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._crop_drag is not None:
            scene_position = self._clamp_scene_point(self.mapToScene(event.position().toPoint()))
            updated = self._updated_crop_rect(scene_position)
            if updated != self._crop_rect:
                self._crop_rect = updated
                self._refresh_grid()
                self.viewport().update()
                self.cropChanged.emit()
            event.accept()
            return
        if self._crop_enabled:
            self._update_crop_cursor(event.position())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._crop_drag is not None and event.button() == Qt.MouseButton.LeftButton:
            restore = self._crop_drag == "new" and self._crop_rect.isEmpty()
            self._crop_drag = None
            if restore:
                self._crop_rect = self._crop_before_drag
                self._refresh_grid()
                self.viewport().update()
                self.cropChanged.emit()
            self._update_crop_cursor(event.position())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        if not self._has_image:
            super().wheelEvent(event)
            return
        factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
        current_scale = self.transform().m11()
        next_scale = current_scale * factor
        limited = min(MAX_ZOOM_PERCENT / 100, max(MIN_ZOOM_PERCENT / 100, next_scale))
        if limited != self.transform().m11():
            factor = limited / self.transform().m11()
            self.scale(factor, factor)
            self._auto_fit = False
            self._notify_zoom()
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._auto_fit:
            self.fit_image()
