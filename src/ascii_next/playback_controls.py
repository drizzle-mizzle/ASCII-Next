from __future__ import annotations

import re

from PySide6.QtCore import Signal
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLabel, QSpinBox, QWidget

from .i18n import tr
from .image_io import MAX_ANIMATION_FPS, PlaybackSettings


class TrimTime(QDoubleSpinBox):
    timecode = False

    def textFromValue(self, value: float) -> str:
        if not self.timecode:
            return super().textFromValue(value)
        seconds, fraction = divmod(round(value * 100), 100)
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        return f"{hours:02}:{minutes:02}:{seconds:02}{self.locale().decimalPoint()}{fraction:02}"

    def valueFromText(self, text: str) -> float:
        if self.timecode and ":" in text:
            text = text.strip().replace(",", ".")
            return sum(
                float(part) * 60**index for index, part in enumerate(reversed(text.split(":")))
            )
        return super().valueFromText(text)

    def validate(self, text: str, position: int) -> tuple[QValidator.State, str, int]:
        if not self.timecode or ":" not in text:
            return super().validate(text, position)
        state = QValidator.State.Invalid
        if re.fullmatch(r"[0-9:.,]*", text) and text.count(":") <= 2:
            state = QValidator.State.Intermediate
            if re.fullmatch(r"\d+:[0-5]\d:[0-5]\d(?:[.,]\d{0,2})?", text):
                value = self.valueFromText(text)
                if self.minimum() <= value <= self.maximum():
                    state = QValidator.State.Acceptable
        return state, text, position


class PlaybackControls(QWidget):
    """Playback controls shared by animated images and video."""

    playbackEdited = Signal(object, bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._duration: float | None = None
        self._updating = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 2)
        layout.setSpacing(6)

        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(1, MAX_ANIMATION_FPS)
        self.fps_spin.setValue(15)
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

    def _time_spin(self) -> TrimTime:
        spin = TrimTime()
        spin.setDecimals(2)
        spin.setSingleStep(0.01)
        spin.setMinimumWidth(86)
        spin.setKeyboardTracking(False)
        return spin

    def retranslate(self) -> None:
        self.fps_spin.setToolTip(tr("Предельная частота кадров при воспроизведении и экспорте."))
        self.speed_label.setText(tr("Скорость"))
        self.start_label.setText(tr("Начало"))
        self.end_label.setText(tr("Конец"))
        self.speed_spin.setAccessibleName(tr("Скорость"))
        self.start_spin.setAccessibleName(tr("Начало фрагмента"))
        self.end_spin.setAccessibleName(tr("Конец фрагмента"))
        self._translate_trim()

    def _translate_trim(self) -> None:
        for spin in (self.start_spin, self.end_spin):
            spin.setSuffix("" if spin.timecode else tr(" с"))

    def configure(self, duration: float | None, source_fps: float, speed: float = 1.0) -> None:
        self._updating = True
        try:
            self._duration = duration
            limit = duration or 0
            self.start_spin.timecode = self.end_spin.timecode = limit >= 3600
            self._translate_trim()
            self.fps_spin.setValue(max(1, min(MAX_ANIMATION_FPS, round(source_fps))))
            self.speed_spin.setValue(speed)
            self.start_spin.setEnabled(limit > 0.01)
            self.end_spin.setEnabled(limit > 0.01)
            self.start_spin.setRange(0.0, max(0.0, limit - 0.01))
            self.end_spin.setRange(min(0.01, limit), limit)
            self.start_spin.setValue(0.0)
            self.end_spin.setValue(round(limit, 2))
        finally:
            self._updating = False

    def settings(self) -> PlaybackSettings:
        end = self.end_spin.value()
        return PlaybackSettings(
            output_fps=self.fps_spin.value(),
            speed=self.speed_spin.value(),
            start=self.start_spin.value(),
            end=self._duration
            if not self.end_spin.isEnabled() or end == self.end_spin.maximum()
            else end,
        )

    def _playback_changed(self) -> None:
        if not self._updating:
            self.playbackEdited.emit(self.settings(), False)

    def _segment_changed(self) -> None:
        if self._updating or self._duration is None:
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
