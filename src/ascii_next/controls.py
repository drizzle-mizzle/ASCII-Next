from __future__ import annotations

from decimal import Decimal

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractSlider,
    QAbstractSpinBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSlider,
    QWidget,
)

from .i18n import tr
from .setting_specs import RENDER_NUMERIC

MIN_ZOOM_PERCENT = 1
MAX_ZOOM_PERCENT = 2000


def enable_combo_hover(combo: QComboBox) -> None:
    view = combo.view()
    view.setMouseTracking(True)
    view.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
    view.entered.connect(view.setCurrentIndex)


class ScrollWheelGuard(QObject):
    def __init__(self, panel: QWidget) -> None:
        super().__init__(panel)
        self._panel = panel
        QCoreApplication.instance().installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Wheel or not isinstance(watched, QWidget):
            return False
        widget = watched
        guarded = False
        while widget is not None and widget is not self._panel:
            if isinstance(widget, QAbstractItemView) or widget.isWindow():
                return False
            guarded |= isinstance(widget, (QAbstractSlider, QAbstractSpinBox, QComboBox))
            widget = widget.parentWidget()
        if widget is None or not guarded:
            return False
        scroll = self._panel.parentWidget()
        while scroll is not None and not isinstance(scroll, QScrollArea):
            scroll = scroll.parentWidget()
        if scroll is not None:
            viewport = scroll.viewport()
            forwarded = QWheelEvent(
                QPointF(viewport.mapFromGlobal(event.globalPosition().toPoint())),
                event.globalPosition(),
                event.pixelDelta(),
                event.angleDelta(),
                event.buttons(),
                event.modifiers(),
                event.phase(),
                event.inverted(),
                event.source(),
                event.pointingDevice(),
            )
            QCoreApplication.sendEvent(viewport, forwarded)
        return True


class SliderField(QWidget):
    """A slider synchronized with a numeric spin box."""

    valueChanged = Signal(float)

    def __init__(
        self,
        minimum: float,
        maximum: float,
        step: float,
        value: float,
        *,
        decimals: int = 2,
        scale: float = 100.0,
        suffix: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.scale = scale
        self._decimals = decimals

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(round(minimum * scale), round(maximum * scale))
        self.slider.setSingleStep(max(1, round(step * scale)))
        self.slider.setPageStep(max(1, round(step * scale * 5)))

        self.spin_box = QDoubleSpinBox()
        self.spin_box.setDecimals(decimals)
        self.spin_box.setRange(minimum, maximum)
        self.spin_box.setSingleStep(step)
        self.spin_box.setSuffix(suffix)
        self.spin_box.setKeyboardTracking(False)
        self.spin_box.setAccelerated(True)
        self.spin_box.setMinimumWidth(68)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.spin_box)

        self.slider.valueChanged.connect(self._from_slider)
        self.spin_box.valueChanged.connect(self._from_spin_box)
        self.set_value(value)

    def _from_slider(self, raw_value: int) -> None:
        value = raw_value / self.scale
        with QSignalBlocker(self.spin_box):
            self.spin_box.setValue(value)
        self.valueChanged.emit(float(self.spin_box.value()))

    def _from_spin_box(self, value: float) -> None:
        with QSignalBlocker(self.slider):
            self.slider.setValue(round(value * self.scale))
        self.valueChanged.emit(float(value))

    def value(self) -> float:
        return float(self.spin_box.value())

    def set_value(self, value: float) -> None:
        with QSignalBlocker(self.slider), QSignalBlocker(self.spin_box):
            decimals = min(323, max(self._decimals, -Decimal(str(value)).as_tuple().exponent))
            self.spin_box.setDecimals(decimals)
            self.slider.setValue(round(value * self.scale))
            self.spin_box.setValue(value)

    @classmethod
    def for_setting(cls, name: str) -> SliderField:
        spec = RENDER_NUMERIC[name]
        return cls(
            spec.minimum,
            spec.maximum,
            spec.step,
            spec.default,
            decimals=spec.decimals,
            scale=10**spec.decimals,
            suffix=spec.suffix,
        )


class SqueezePopup(QFrame):
    """Compact popup with independent horizontal and vertical squeeze sliders."""

    scaleChanged = Signal(float, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("squeezePopup")
        layout = QGridLayout(self)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setHorizontalSpacing(9)
        layout.setVerticalSpacing(8)

        self.title = QLabel(tr("Масштаб по осям"))
        self.title.setObjectName("panelTitle")
        layout.addWidget(self.title, 0, 0, 1, 3)
        self.x_slider = self._make_slider()
        self.y_slider = self._make_slider()
        self.x_value = QLabel("100%")
        self.y_value = QLabel("100%")
        self.x_label = QLabel(tr("Ширина"))
        self.y_label = QLabel(tr("Высота"))
        layout.addWidget(self.x_label, 1, 0)
        layout.addWidget(self.x_slider, 1, 1)
        layout.addWidget(self.x_value, 1, 2)
        layout.addWidget(self.y_label, 2, 0)
        layout.addWidget(self.y_slider, 2, 1)
        layout.addWidget(self.y_value, 2, 2)

        self.reset_button = QPushButton(tr("Сбросить"))
        self.reset_button.clicked.connect(self.reset)
        layout.addWidget(self.reset_button, 3, 0, 1, 3)
        self.x_slider.valueChanged.connect(self._changed)
        self.y_slider.valueChanged.connect(self._changed)
        self.retranslate()

    @staticmethod
    def _make_slider() -> QSlider:
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(10, 100)
        slider.setValue(100)
        slider.setSingleStep(1)
        slider.setPageStep(10)
        slider.setMinimumWidth(170)
        return slider

    def retranslate(self) -> None:
        self.title.setText(tr("Масштаб по осям"))
        self.x_label.setText(tr("Ширина"))
        self.y_label.setText(tr("Высота"))
        self.reset_button.setText(tr("Сбросить"))
        self.x_slider.setAccessibleName(tr("Масштаб по ширине"))
        self.y_slider.setAccessibleName(tr("Масштаб по высоте"))

    def _changed(self) -> None:
        self.x_value.setText(f"{self.x_slider.value()}%")
        self.y_value.setText(f"{self.y_slider.value()}%")
        self.scaleChanged.emit(self.x_slider.value() / 100.0, self.y_slider.value() / 100.0)

    def set_scales(self, horizontal: float, vertical: float) -> None:
        with QSignalBlocker(self.x_slider), QSignalBlocker(self.y_slider):
            self.x_slider.setValue(round(horizontal * 100))
            self.y_slider.setValue(round(vertical * 100))
        self.x_value.setText(f"{self.x_slider.value()}%")
        self.y_value.setText(f"{self.y_slider.value()}%")

    def reset(self) -> None:
        self.set_scales(1.0, 1.0)
        self.scaleChanged.emit(1.0, 1.0)


class ZoomControl(QWidget):
    """A compact percentage slider synchronized with a preview."""

    zoomChanged = Signal(int)

    def __init__(
        self,
        minimum: int = MIN_ZOOM_PERCENT,
        maximum: int = MAX_ZOOM_PERCENT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(7)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(25)
        self.slider.setValue(100)
        self.slider.setFixedWidth(150)
        self.value_label = QLabel("100%")
        self.value_label.setMinimumWidth(42)
        layout.addWidget(self.slider)
        layout.addWidget(self.value_label)
        self.slider.valueChanged.connect(self._changed)
        self.retranslate()

    def _changed(self, value: int) -> None:
        self.value_label.setText(f"{value}%")
        self.zoomChanged.emit(value)

    def set_zoom_percent(self, value: int) -> None:
        with QSignalBlocker(self.slider):
            self.slider.setValue(value)
        self.value_label.setText(f"{self.slider.value()}%")

    def retranslate(self) -> None:
        self.slider.setAccessibleName(tr("Масштаб"))
        self.slider.setToolTip(tr("Плавное изменение масштаба с шагом 5 %"))
