from __future__ import annotations

import os

import pytest

from ascii_next.i18n import set_language


@pytest.fixture(autouse=True)
def default_test_language():
    set_language("ru")
    yield
    set_language("ru")


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication

    application = QApplication.instance() or QApplication([])
    application.setOrganizationName("ASCII-Next-Tests")
    application.setApplicationName("ASCII-Next-Tests")
    yield application
    application.processEvents()


@pytest.fixture
def font_families(app):
    from PySide6.QtGui import QFontDatabase

    families = QFontDatabase.families()
    if not families:
        pytest.skip("The offscreen Qt backend has no font database on this system")
    return families
