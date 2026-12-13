from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .exporters import MAX_EXPORT_EDGE, valid_export_size
from .i18n import tr
from .media_labels import format_duration


def file_picker_options() -> QFileDialog.Option:
    if sys.platform == "win32":
        return QFileDialog.Option(0)
    return QFileDialog.Option.DontUseNativeDialog


@dataclass(frozen=True, slots=True)
class ImageExportOptions:
    resolution: tuple[int, int]
    transparent: bool = False


def image_export_options(
    parent: QWidget | None,
    title: str,
    natural_size: tuple[int, int],
    pixel_limit: int,
    *,
    gif: bool = False,
    duration: float | None = None,
) -> ImageExportOptions | None:
    dialog = QDialog(parent)
    dialog.setMinimumWidth(360)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    if duration is not None:
        layout.addWidget(QLabel(tr("Длительность: {time}", time=format_duration(duration))))

    fields = QFormLayout()
    width = QSpinBox()
    height = QSpinBox()
    for field, initial in zip((width, height), natural_size, strict=True):
        field.setRange(1, MAX_EXPORT_EDGE)
        field.setValue(initial)
        field.setSuffix(" px")
    fields.addRow(tr("Ширина"), width)
    fields.addRow(tr("Высота"), height)
    layout.addLayout(fields)

    note = QLabel()
    note.setWordWrap(True)
    layout.addWidget(note)
    transparency = QCheckBox(tr("Прозрачный фон"))
    if gif:
        transparency.setToolTip(
            tr("В GIF каждый пиксель либо полностью прозрачный, либо непрозрачный.")
        )
        layout.addWidget(transparency)

    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok
        | QDialogButtonBox.StandardButton.Cancel
        | QDialogButtonBox.StandardButton.Reset
    )
    proceed = buttons.button(QDialogButtonBox.StandardButton.Ok)
    proceed.setText(tr("Далее"))
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Отмена"))
    reset = buttons.button(QDialogButtonBox.StandardButton.Reset)
    reset.setText(tr("Восстановить размер"))

    def restore_size() -> None:
        width.setValue(natural_size[0])
        height.setValue(natural_size[1])

    def update_note() -> None:
        valid = valid_export_size((width.value(), height.value()), pixel_limit)
        proceed.setEnabled(valid)
        note.setText(
            tr("Изображение впишется в заданный размер без искажений.")
            if valid
            else tr("Уменьшите ширину или высоту изображения.")
        )

    reset.clicked.connect(restore_size)
    width.valueChanged.connect(update_note)
    height.valueChanged.connect(update_note)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    update_note()

    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return ImageExportOptions((width.value(), height.value()), transparency.isChecked())
