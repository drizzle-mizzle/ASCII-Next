from __future__ import annotations

import os

import pytest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setOrganizationName("ASCII-Live-Tests")
    application.setApplicationName("ASCII-Live-Tests")
    yield application
    application.processEvents()
