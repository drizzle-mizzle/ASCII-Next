from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QSettings, QUrl, Signal
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtWidgets import QMainWindow, QMessageBox
from tests.support import configure_test_settings

import ascii_next.updates as updates
from ascii_next.i18n import set_language
from ascii_next.settings_dialog import AppSettingsDialog
from ascii_next.update_release import INSTALLER, LATEST, MAX_INSTALLER_BYTES, Release, newer_release

PAYLOAD = b"test installer"
RELEASE = Release("1.10.0", len(PAYLOAD), hashlib.sha256(PAYLOAD).hexdigest())


def metadata(**changes):
    return json.dumps(
        {
            "draft": False,
            "prerelease": False,
            "tag_name": "v1.10.0",
            "assets": [
                {
                    "name": INSTALLER,
                    "state": "uploaded",
                    "digest": "sha256:" + RELEASE.sha256,
                    "size": RELEASE.size,
                    "browser_download_url": RELEASE.url,
                    **changes,
                }
            ],
        }
    ).encode()


def test_stable_releases_only():
    assert newer_release(metadata(), "1.9.9") == RELEASE
    assert newer_release(metadata(), "1.10.0") is None
    assert newer_release(metadata(), "2.0.0") is None
    for bad in (
        b"not json",
        metadata().replace(b"false", b"true"),
        metadata().replace(b"v1.10.0", b"v1.10.0-rc"),
        metadata(size=-1),
        metadata(size=MAX_INSTALLER_BYTES + 1),
        metadata(digest=None),
        metadata(digest="sha256:0"),
        metadata(name="ASCII-Next.exe"),
        metadata(state="open"),
        metadata(browser_download_url="https://github.com/other/project/setup.exe"),
    ):
        with pytest.raises(ValueError):
            newer_release(bad, "1.9.0")


class Reply(QObject):
    readyRead = Signal()
    finished = Signal()
    redirected = Signal(QUrl)
    redirectAllowed = Signal()

    def __init__(self, request):
        super().__init__()
        self.url = request.url().toString()
        self.data = b""
        self.status = 200

    def setReadBufferSize(self, size):
        self.limit = size

    def attribute(self, key):
        return self.status

    def error(self):
        return QNetworkReply.NetworkError.NoError

    def readAll(self):
        data, self.data = self.data, b""
        return data

    def send(self, data):
        self.data = data
        self.readyRead.emit()

    def abort(self):
        self.finished.emit()


class Network:
    def __init__(self):
        self.requests = []

    def get(self, request):
        reply = Reply(request)
        self.requests.append(reply)
        return reply


@pytest.fixture
def controller(app, tmp_path, monkeypatch):
    configure_test_settings(tmp_path)
    set_language("en")
    monkeypatch.setattr(updates, "__version__", "1.9.0")
    monkeypatch.setattr(updates, "registered_install", lambda: True)
    window = QMainWindow()
    ctl = updates.WindowsUpdates(window)
    ctl._cache = tmp_path / "cache"
    ctl._network = Network()
    window.updates = ctl
    window.show_about = lambda: None
    yield ctl
    ctl.finish(False)
    window.close()


def begin_download(ctl):
    ctl.configure(True, True)
    ctl._scheduled()
    assert ctl._reply.url == LATEST
    ctl._reply.send(metadata())
    ctl._reply.finished.emit()
    assert ctl._reply.url == RELEASE.url
    return ctl._reply


def test_update_waits_for_exit_and_checks_hash_again(controller, monkeypatch):
    launches = []
    monkeypatch.setattr(
        updates,
        "launch_installer",
        lambda path, installed: launches.append((path.read_bytes(), installed)),
    )
    reply = begin_download(controller)
    reply.redirected.emit(QUrl("https://release-assets.githubusercontent.com/download"))
    reply.send(PAYLOAD[:4])
    reply.send(PAYLOAD[4:])
    reply.finished.emit()
    assert controller.ready and not launches
    controller.finish(True)
    assert launches == [(PAYLOAD, True)]


def test_installer_changed_after_download(controller, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *_: None)
    monkeypatch.setattr(updates, "launch_installer", lambda *_: pytest.fail("unverified file"))
    reply = begin_download(controller)
    reply.send(PAYLOAD)
    reply.finished.emit()
    Path(controller._file.name).write_bytes(b"x" * len(PAYLOAD))
    controller.finish(True)
    assert not list(controller._cache.iterdir())


@pytest.mark.parametrize("data", [PAYLOAD[:-1], PAYLOAD + b"!", b"x" * len(PAYLOAD)])
def test_bad_download_discarded(controller, data):
    reply = begin_download(controller)
    reply.send(data)
    if controller._reply:
        reply.finished.emit()
    assert not controller.ready
    assert not list(controller._cache.iterdir())


@pytest.mark.parametrize(
    "url",
    ["http://release-assets.githubusercontent.com/a", "https://example.com/a", "file:///setup.exe"],
)
def test_unsafe_redirect_cancels_download(controller, url):
    begin_download(controller).redirected.emit(QUrl(url))
    assert controller._reply is None
    assert not list(controller._cache.iterdir())


def test_cancel_and_check_interval(controller):
    reply = begin_download(controller)
    reply.send(PAYLOAD[:1])
    controller.action()
    assert not list(controller._cache.iterdir())
    controller._scheduled()
    assert controller._reply is None
    controller.action()
    controller._reply.status = 403
    controller._reply.finished.emit()
    assert "Could not check" in controller.message
    controller.configure(False, False)
    QSettings().remove("updates/last")
    controller._scheduled()
    assert controller._reply is None


def test_portable_requires_consent(controller, monkeypatch):
    controller.installed = False
    controller.settings.setValue("updates/install", True)
    controller.configure(True, False)
    assert controller.settings.value("updates/install", type=bool)
    controller._scheduled()
    controller._reply.send(metadata())
    controller._reply.finished.emit()
    assert controller._reply is None and controller.release == RELEASE
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.No)
    controller.action()
    assert controller._file is None


def test_settings_apply_only_on_accept(controller):
    dialog = AppSettingsDialog(controller.parent(), "en", True, "moonlit_dark")
    dialog.install_updates.setChecked(True)
    assert not controller.automatic
    dialog.accept()
    assert controller.automatic
    begin_download(controller)
    controller.configure(False, False)
    assert controller._reply is None
    assert not list(controller._cache.iterdir())
