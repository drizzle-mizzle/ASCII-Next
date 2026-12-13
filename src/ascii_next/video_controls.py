from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLabel, QSpinBox, QWidget

from .i18n import tr
from .image_io import MAX_ANIMATION_FPS, PlaybackSettings


class VideoControls(QWidget):
    """Compact playback header for video sources, with centisecond trimming."""

    playbackEdited = Signal(object, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration = 0.0
        self._updating = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 2)
        layout.setSpacing(6)

        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, MAX_ANIMATION_FPS)
        self.fps_spin.setValue(15)
        self.fps_spin.setToolTip("FPS")
        layout.addWidget(QLabel("FPS"))
        layout.addWidget(self.fps_spin)

        self.speed_label = QLabel(tr("Скорость"))
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.25, 2.0)
        self.speed_spin.setSingleStep(0.25)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setSuffix("×")
        self.speed_spin.setValue(1.0)
        layout.addWidget(self.speed_label)
        layout.addWidget(self.speed_spin)

        self.start_label = QLabel(tr("Начало"))
        self.start_spin = self._time_spin()
        layout.addWidget(self.start_label)
        layout.addWidget(self.start_spin)
        self.end_label = QLabel(tr("Конец"))
        self.end_spin = self._time_spin()
        layout.addWidget(self.end_label)
        layout.addWidget(self.end_spin)
        layout.addStretch(1)

        self.fps_spin.valueChanged.connect(self._playback_changed)
        self.speed_spin.valueChanged.connect(self._playback_changed)
        self.start_spin.valueChanged.connect(self._segment_changed)
        self.end_spin.valueChanged.connect(self._segment_changed)
        self.retranslate()

    def _time_spin(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(2)
        spin.setSingleStep(0.01)
        spin.setMinimumWidth(86)
        spin.setKeyboardTracking(False)
        return spin

    def retranslate(self) -> None:
        self.speed_label.setText(tr("Скорость"))
        self.start_label.setText(tr("Начало"))
        self.end_label.setText(tr("Конец"))
        self.speed_spin.setAccessibleName(tr("Скорость"))
        self.start_spin.setAccessibleName(tr("Начало"))
        self.end_spin.setAccessibleName(tr("Конец"))
        suffix = tr(" с")
        self.start_spin.setSuffix(suffix)
        self.end_spin.setSuffix(suffix)

    def configure(self, duration: float, source_fps: float) -> None:
        self._updating = True
        try:
            self._duration = duration
            self.fps_spin.setValue(max(1, min(MAX_ANIMATION_FPS, round(source_fps))))
            self.speed_spin.setValue(1.0)
            self.start_spin.setRange(0.0, max(0.0, duration - 0.01))
            self.end_spin.setRange(min(0.01, duration), duration)
            self.start_spin.setValue(0.0)
            self.end_spin.setValue(round(duration, 2))
        finally:
            self._updating = False

    def settings(self) -> PlaybackSettings:
        return PlaybackSettings(
            output_fps=self.fps_spin.value(),
            speed=self.speed_spin.value(),
            start=self.start_spin.value(),
            end=self.end_spin.value(),
        )

    def _playback_changed(self) -> None:
        if not self._updating:
            self.playbackEdited.emit(self.settings(), False)

    def _segment_changed(self) -> None:
        if self._updating:
            return
        start = self.start_spin.value()
        end = self.end_spin.value()
        if end <= start:
            self._updating = True
            try:
                if self.sender() is self.start_spin:
                    self.end_spin.setValue(min(self._duration, start + 0.01))
                else:
                    self.start_spin.setValue(max(0.0, end - 0.01))
            finally:
                self._updating = False
        self.playbackEdited.emit(self.settings(), True)
