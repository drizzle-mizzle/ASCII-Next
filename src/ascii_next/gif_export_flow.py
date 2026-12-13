from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QFileDialog, QMainWindow, QMessageBox, QProgressDialog

from .animation_export import GifExport, GifExportController, GifExportProgress, GifExportResult
from .exporters import MAX_GIF_PIXELS
from .file_dialogs import ImageExportOptions, file_picker_options, image_export_options
from .i18n import tr
from .media_labels import format_size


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

    def options(self, size: tuple[int, int], duration: float | None) -> ImageExportOptions | None:
        return image_export_options(
            self._window, tr("Экспорт GIF"), size, MAX_GIF_PIXELS, gif=True, duration=duration
        )

    def select_destination(self, suggested: Path) -> Path | None:
        output, _ = QFileDialog.getSaveFileName(
            self._window,
            tr("Экспорт GIF"),
            str(suggested),
            tr("Анимация GIF (*.gif)"),
            options=file_picker_options(),
        )
        return Path(output) if output else None

    def start(self, request: GifExport, *, duration_known: bool) -> None:
        self._output = request.destination
        self._dialog = QProgressDialog(
            tr("Экспорт GIF…"), tr("Отмена"), 0, 100 if duration_known else 0, self._window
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

    def _progress(self, progress: GifExportProgress) -> None:
        dialog = self._dialog
        if dialog is None or dialog.wasCanceled():
            return
        text = tr("Записано: {size}", size=format_size(progress.bytes_written))
        if progress.estimated_bytes is not None:
            text += "\n" + tr(
                "Примерный размер файла: {size}", size=format_size(progress.estimated_bytes)
            )
        dialog.setLabelText(tr("Экспорт GIF…") + "\n" + text)
        if progress.percent is not None:
            if dialog.maximum() == 0:
                dialog.setMaximum(100)
            dialog.setValue(progress.percent)

    def _finished(self, result: GifExportResult) -> None:
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.hide()
            dialog.deleteLater()
        self.changed.emit()
        if result.cancelled:
            return
        if result.error is not None:
            QMessageBox.critical(self._window, tr("Ошибка экспорта"), result.error)
        elif result.byte_size is not None:
            self._window.statusBar().showMessage(
                tr(
                    "Сохранено: {path} · {size}",
                    path=self._output,
                    size=format_size(result.byte_size),
                ),
                5000,
            )
