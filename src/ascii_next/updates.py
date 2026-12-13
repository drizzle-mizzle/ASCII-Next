"""Windows update checks run on the Qt event loop, independently of rendering."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from . import __version__
from .i18n import tr
from .update_release import LATEST, Release, launch_installer, newer_release, registered_install

DAY = 86400
MAX_METADATA = 1024 * 1024
STATUS = QNetworkRequest.Attribute.HttpStatusCodeAttribute


def allowed_redirect(url: QUrl) -> bool:
    return (
        url.isValid()
        and url.scheme() == "https"
        and url.port(443) == 443
        and not url.userInfo()
        and url.host() in {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}
    )


class WindowsUpdates(QObject):
    changed = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.installed = registered_install()
        self.settings = QSettings()
        self.release: Release | None = None
        self.ready = False
        self.message = ""
        self._reply: QNetworkReply | None = None
        self._network = None
        self._metadata = bytearray()
        self._file = None
        self._automatic = False
        self._cache = (
            Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation)) / "updates"
        )
        self._button = QPushButton()
        self._button.hide()
        self._button.clicked.connect(self.action)
        window.statusBar().addPermanentWidget(self._button)
        self.changed.connect(self.retranslate)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._scheduled)
        self._timer.start(5000)

    @property
    def enabled(self) -> bool:
        return self.settings.value("updates/check", True, type=bool)

    @property
    def automatic(self) -> bool:
        return self.installed and self.settings.value("updates/install", False, type=bool)

    def configure(self, enabled: bool, automatic: bool) -> None:
        self.settings.setValue("updates/check", enabled)
        if self.installed:
            self.settings.setValue("updates/install", automatic)
        if self._automatic and (not enabled or (self._file and not self.automatic)):
            self.cancel()
        elif enabled and self.automatic and self.release and not self._reply and not self.ready:
            self._download(automatic=True)

    def _scheduled(self) -> None:
        self._timer.start(3_600_000)
        # A running installer cannot remove itself. Only clean up our old downloads.
        for path in self._cache.glob("ascii-next-*.exe"):
            try:
                if self._file is not None and path == Path(self._file.name):
                    continue
                if time.time() - path.stat().st_mtime > DAY:
                    path.unlink()
            except OSError:
                continue
        last = self.settings.value("updates/last", 0, type=int)
        if self.enabled and not 0 <= time.time() - last < DAY:
            self.check(manual=False)

    def retranslate(self) -> None:
        self._button.setVisible(self.release is not None)
        self._button.setText(self.action_text())

    def action_text(self) -> str:
        if self.ready:
            return tr("Отменить установку")
        if self._reply is not None:
            return tr("Отменить загрузку") if self.release else tr("Отменить проверку")
        if self.release:
            return tr("Скачать версию {version}", version=self.release.version)
        return tr("Проверить обновления")

    def action(self) -> None:
        if self._reply is not None or self.ready:
            self.cancel()
        elif self.release:
            if not self.installed:
                answer = QMessageBox.question(
                    QApplication.activeWindow(),
                    tr("Установка ASCII Next"),
                    tr(
                        "После выхода откроется установщик. Переносимая копия останется без изменений. Скачать обновление?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self._download(automatic=False)
        else:
            self.check(manual=True)

    def _status(self, message: str) -> None:
        if message == self.message and message:
            return
        self.message = message
        self.changed.emit()

    def check(self, *, manual: bool) -> None:
        if self._reply is not None or self.release:
            return
        self._automatic = not manual
        self._metadata.clear()
        self._get(LATEST)
        self._status(tr("Проверяем обновления…"))

    def _download(self, *, automatic: bool) -> None:
        self._automatic = automatic
        try:
            self._cache.mkdir(parents=True, exist_ok=True)
            # The download spans multiple readyRead signals.
            self._file = tempfile.NamedTemporaryFile(  # noqa: SIM115
                dir=self._cache, prefix="ascii-next-", suffix=".exe", delete=False
            )
        except OSError:
            self._failed()
            return
        self._get(self.release.url)
        self._status(tr("Загрузка обновления…"))

    def _get(self, url: str) -> None:
        if self._network is None:
            self._network = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", f"ASCII-Next/{__version__}".encode())
        request.setTransferTimeout(30000)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.UserVerifiedRedirectPolicy,
        )
        request.setMaximumRedirectsAllowed(3)
        reply = self._reply = self._network.get(request)
        reply.setReadBufferSize(512 * 1024)
        reply.redirected.connect(self._redirect)
        reply.readyRead.connect(self._read)
        reply.finished.connect(self._finished)

    def _redirect(self, target: QUrl) -> None:
        if self._reply is None:
            return
        if self.release and allowed_redirect(target):
            self._reply.redirectAllowed.emit()
        else:
            self._failed()

    def _read(self) -> None:
        reply = self._reply
        if reply is None:
            return
        if reply.attribute(STATUS) != 200:
            reply.readAll()
            return
        data = bytes(reply.readAll())
        if self.release is None:
            if len(self._metadata) + len(data) > MAX_METADATA:
                self._failed()
                return
            self._metadata.extend(data)
            return
        try:
            if self._file.tell() + len(data) > self.release.size:
                self._failed()
                return
            self._file.write(data)
            percent = self._file.tell() * 100 // self.release.size
            self._status(tr("Загрузка обновления… {percent} %", percent=percent))
        except OSError:
            self._failed()

    def _finished(self) -> None:
        reply = self._reply
        if reply is None:
            return
        if reply.error() != QNetworkReply.NetworkError.NoError or reply.attribute(STATUS) != 200:
            self._failed()
            return
        self._read()
        if self._reply is None:
            return
        self._reply = None
        reply.deleteLater()
        try:
            if self.release is None:
                self.release = newer_release(bytes(self._metadata), __version__)
                self.settings.setValue("updates/last", int(time.time()))
                if not self.release:
                    self._status(tr("Установлена последняя версия."))
                elif self._automatic and self.automatic:
                    self._download(automatic=True)
                else:
                    self._status(tr("Доступна версия {version}.", version=self.release.version))
                return
            self._file.close()
            if not self.release.verify(Path(self._file.name)):
                self._failed()
                return
        except (ValueError, RecursionError, OSError):
            self._failed()
            return
        self.ready = True
        message = (
            tr("Обновление установится при выходе.")
            if self.installed
            else tr("При выходе откроется установщик.")
        )
        self._status(message)
        self.parent().statusBar().showMessage(message, 10000)

    def cancel(self) -> None:
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.abort()
            reply.deleteLater()
        if self._file is not None:
            try:
                self._file.close()
                Path(self._file.name).unlink(missing_ok=True)
            except OSError:
                pass
            self._file = None
        self.ready = False
        self.release = None
        self._status("")

    def _failed(self) -> None:
        message = (
            tr("Не удалось скачать или проверить обновление. Попробуйте ещё раз.")
            if self.release
            else tr("Не удалось проверить обновления. Попробуйте ещё раз.")
        )
        self.cancel()
        self._status(message)

    def finish(self, normal_exit: bool) -> None:
        self._timer.stop()
        if not normal_exit or not self.ready:
            self.cancel()
            return
        path = Path(self._file.name)
        try:
            # The user may have kept the app open for hours after downloading.
            if not self.release.verify(path):
                raise OSError("Installer changed")
            launch_installer(path, self.installed)
        except OSError:
            self.cancel()
            QMessageBox.warning(
                None,
                tr("Обновление ASCII Next"),
                tr("Не удалось запустить обновление. Проверьте обновления ещё раз."),
            )
