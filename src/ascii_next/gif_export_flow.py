from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QVBoxLayout,
)

from .animation_export import GifExport, GifExportController
from .i18n import tr


class GifExportFlow(QObject):
    changed = Signal()

    def __init__(self, window: QMainWindow) -> None:
        super().__init__(window)
        self._window = window
        self._controller = GifExportController(self)
        self._controller.progress.connect(self._progress)
        self._controller.finished.connect(self._finished)
        self._dialog: QProgressDialog | None = None
        self._output: Path | None = None

    @property
    def busy(self) -> bool:
        return self._controller.busy

    def options(self) -> bool | None:
        dialog = QDialog(self._window)
        dialog.setWindowTitle(tr("Экспорт GIF"))
        layout = QVBoxLayout(dialog)
        checkbox = QCheckBox(tr("Сохранить прозрачность"))
        checkbox.setToolTip(tr("Прозрачный фон и сохранение прозрачных областей исходника."))
        layout.addWidget(checkbox)
        label = QLabel(
            tr("GIF поддерживает полную прозрачность. Полупрозрачные пиксели округляются.")
        )
        label.setWordWrap(True)
        layout.addWidget(label)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Продолжить"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Отмена"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        return checkbox.isChecked() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def select_destination(self, suggested: Path) -> Path | None:
        output, _ = QFileDialog.getSaveFileName(
            self._window,
            tr("Экспорт GIF"),
            str(suggested),
            tr("Анимация GIF (*.gif)"),
            options=QFileDialog.Option.DontUseNativeDialog,
        )
        return Path(output) if output else None

    def start(self, request: GifExport, *, duration_known: bool) -> None:
        self._output = request.destination
        self._dialog = QProgressDialog(
            tr("Экспорт анимации…"), tr("Отмена"), 0, 100 if duration_known else 0, self._window
        )
        self._dialog.setWindowTitle(tr("Экспорт GIF"))
        self._dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self._dialog.setAutoClose(False)
        self._dialog.canceled.connect(self._controller.cancel)
        self._controller.start(request)
        self._dialog.setValue(0)
        self._dialog.show()
        self.changed.emit()

    def cancel(self) -> None:
        self._controller.cancel()

    def _progress(self, value: int) -> None:
        if self._dialog is not None and not self._dialog.wasCanceled():
            self._dialog.setValue(value)

    def _finished(self, result: tuple[bool, str | None]) -> None:
        cancelled, error = result
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.hide()
            dialog.deleteLater()
        self.changed.emit()
        if cancelled:
            return
        if error is not None:
            QMessageBox.critical(self._window, tr("Ошибка экспорта"), error)
        else:
            self._window.statusBar().showMessage(tr("Сохранено: {path}", path=self._output), 5000)
