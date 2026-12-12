from __future__ import annotations

from PySide6.QtCore import QLineF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QSizePolicy,
)


class GridOverlay(QGraphicsItem):
    def __init__(self) -> None:
        super().__init__()
        self._rect = QRectF()
        self._columns = 0
        self._rows = 0
        self.setZValue(10)

    def set_geometry(self, rect: QRectF, columns: int, rows: int) -> None:
        self.prepareGeometryChange()
        self._rect = QRectF(rect)
        self._columns = columns
        self._rows = rows
        self.update()

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(self, painter: QPainter, option, widget=None) -> None:
        if self._columns < 1 or self._rows < 1 or self._rect.isEmpty():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(QColor(0, 0, 0, 175))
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
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self._pixmap_item = QGraphicsPixmapItem()
        self._pixmap_item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self._scene.addItem(self._pixmap_item)
        self._grid = GridOverlay()
        self._scene.addItem(self._grid)
        self._has_image = False
        self._auto_fit = True

        self.setBackgroundBrush(QColor("#0c0e12"))
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(220)

    def set_image(self, image: QImage) -> None:
        pixmap = QPixmap.fromImage(image)
        self._pixmap_item.setPixmap(pixmap)
        rect = QRectF(pixmap.rect())
        self._scene.setSceneRect(rect)
        self._grid.set_geometry(rect, 0, 0)
        self._has_image = not pixmap.isNull()
        self._auto_fit = True
        self.fit_image()

    def set_grid(self, columns: int, rows: int) -> None:
        self._grid.set_geometry(self._scene.sceneRect(), columns, rows)

    def set_grid_visible(self, visible: bool) -> None:
        self._grid.setVisible(visible)

    def fit_image(self) -> None:
        if not self._has_image:
            return
        self.resetTransform()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self._auto_fit = True

    def actual_size(self) -> None:
        if not self._has_image:
            return
        self.resetTransform()
        self._auto_fit = False

    def wheelEvent(self, event) -> None:
        if not self._has_image:
            super().wheelEvent(event)
            return
        factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
        current_scale = self.transform().m11()
        next_scale = current_scale * factor
        if 0.05 <= next_scale <= 20.0:
            self.scale(factor, factor)
            self._auto_fit = False
        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._auto_fit:
            self.fit_image()
