from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import QSettings

from ascii_next.main_window import MainWindow


def configure_test_settings(tmp_path) -> None:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(tmp_path / "settings"),
    )
    QSettings().clear()
    QSettings().setValue("language", "ru")


def wait_until(app, predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not predicate():
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert predicate(), "Timed out while waiting for a Qt condition"


def wait_for_result(app, window: MainWindow, timeout: float = 5.0) -> None:
    wait_until(app, lambda: window._result is not None, timeout)


def process_events_for(app, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
