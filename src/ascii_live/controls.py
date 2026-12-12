from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QSlider, QWidget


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

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(round(minimum * scale), round(maximum * scale))
        self.slider.setSingleStep(max(1, round(step * scale)))
        self.slider.setPageStep(max(1, round(step * scale * 5)))

        self.spin_box = QDoubleSpinBox()
        self.spin_box.setRange(minimum, maximum)
        self.spin_box.setDecimals(decimals)
        self.spin_box.setSingleStep(step)
        self.spin_box.setSuffix(suffix)
        self.spin_box.setKeyboardTracking(False)
        self.spin_box.setAccelerated(True)
        self.spin_box.setMinimumWidth(82)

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
        self.spin_box.blockSignals(True)
        self.spin_box.setValue(value)
        self.spin_box.blockSignals(False)
        self.valueChanged.emit(float(self.spin_box.value()))

    def _from_spin_box(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round(value * self.scale))
        self.slider.blockSignals(False)
        self.valueChanged.emit(float(value))

    def value(self) -> float:
        return float(self.spin_box.value())

    def set_value(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.spin_box.blockSignals(True)
        self.slider.setValue(round(value * self.scale))
        self.spin_box.setValue(value)
        self.slider.blockSignals(False)
        self.spin_box.blockSignals(False)
