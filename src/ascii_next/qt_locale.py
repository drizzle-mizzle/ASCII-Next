from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator


def detect_system_language() -> str:
    return "ru" if QLocale.system().language() == QLocale.Language.Russian else "en"


def localize_qt(language: str) -> None:
    application = QCoreApplication.instance()
    translator = application.findChild(QTranslator, "qtbase_ru")
    if language == "ru" and translator is None:
        translator = QTranslator(application)
        translator.setObjectName("qtbase_ru")
        directory = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load("qtbase_ru", directory):
            application.installTranslator(translator)
        else:
            translator.deleteLater()
    elif language != "ru" and translator is not None:
        application.removeTranslator(translator)
        translator.setObjectName("")
        translator.deleteLater()
