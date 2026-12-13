from __future__ import annotations

import ast
import re
from pathlib import Path
from string import Formatter
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QLocale, QSettings
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QLabel,
    QPushButton,
    QToolButton,
)
from tests.support import configure_test_settings, wait_for_result

import ascii_next.i18n as i18n
import ascii_next.main_window as main_window_module
import ascii_next.qt_locale as qt_locale
from ascii_next.i18n import current_language, set_language
from ascii_next.main_window import MainWindow
from ascii_next.settings_store import SettingsStore


@pytest.mark.parametrize(
    ("system_language", "expected"),
    [
        (QLocale.Language.Russian, "ru"),
        (QLocale.Language.Belarusian, "en"),
        (QLocale.Language.Ukrainian, "en"),
        (QLocale.Language.English, "en"),
        (QLocale.Language.German, "en"),
    ],
)
def test_system_language_mapping(monkeypatch, system_language, expected) -> None:
    monkeypatch.setattr(
        qt_locale.QLocale,
        "system",
        lambda: SimpleNamespace(language=lambda: system_language),
    )
    assert qt_locale.detect_system_language() == expected


def test_all_literal_translation_keys_have_english() -> None:
    source = Path(__file__).parents[1] / "src" / "ascii_next"
    keys = set()
    for path in source.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                keys.add(node.args[0].value)
    assert not keys - set(i18n._ENGLISH), (
        f"Missing translations: {sorted(keys - set(i18n._ENGLISH))}"
    )


def test_translations_preserve_all_placeholders() -> None:
    def placeholders(text):
        return sorted((key, spec) for _, key, spec, _ in Formatter().parse(text) if key)

    for russian, english in i18n._ENGLISH.items():
        assert placeholders(russian) == placeholders(english), russian


def test_qt_file_dialog_uses_the_selected_language(app) -> None:
    try:
        for language, expected in (("ru", "Сохранить"), ("en", "Save")):
            qt_locale.localize_qt(language)
            dialog = QFileDialog()
            dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            buttons = dialog.findChild(QDialogButtonBox)
            assert expected in {button.text().replace("&", "") for button in buttons.buttons()}
            dialog.close()
    finally:
        qt_locale.localize_qt("ru")


def test_window_retranslates_controls_and_preserves_values(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        window.settings_panel.columns_field.spin_box.setValue(135)
        set_language("en")
        window.retranslate()
        assert window.open_action.text() == "Open…"
        assert window.settings_action.text() == "Settings"
        assert window.settings_panel.groups["mode"].title() == "Mode"
        wait_for_result(app, window)
        assert window.file_label.text() == "Built-in moonlit landscape"
        assert window.settings_panel.columns_field.value() == 135

        cyrillic = re.compile(r"[А-Яа-яЁё]")
        texts = []
        for widget_type in (QLabel, QPushButton, QToolButton, QCheckBox):
            for widget in window.findChildren(widget_type):
                texts.append(widget.text())
        texts.extend(group.title() for group in window.findChildren(QGroupBox))
        for action in window.findChildren(QAction):
            texts.append(action.text())
        for combo in window.findChildren(QComboBox):
            if combo is not window.settings_panel.font_combo:
                texts.extend(combo.itemText(index) for index in range(combo.count()))
        assert not [text for text in texts if cyrillic.search(text)]

        set_language("ru")
        window.retranslate()
        assert window.settings_panel.groups["mode"].title() == "Режим"
        assert window.settings_panel.columns_field.value() == 135
    finally:
        window.close()
        app.processEvents()


def test_settings_dialog_switches_language_and_disables_persistence(
    app, tmp_path, monkeypatch
) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    window.settings_panel.columns_field.spin_box.setValue(155)

    class FakeDialog:
        selected_language = "en"
        remember_settings = False
        selected_theme = "moonlit_dark"

        def __init__(self, parent, language, remember_settings, theme) -> None:
            pass

        def exec(self) -> int:
            return 1

    monkeypatch.setattr(main_window_module, "AppSettingsDialog", FakeDialog)
    window.show_settings()
    assert current_language() == "en"
    assert window.open_action.text() == "Open…"
    assert not window._remember_settings
    assert not QSettings().value("remember_settings", True, type=bool)
    window.close()
    app.processEvents()

    restored = MainWindow()
    try:
        assert restored.settings_panel.columns_field.value() == 120
        assert restored.settings_panel.font_size_value == 9
        assert restored.open_action.text() == "Open…"
        assert not restored._remember_settings
    finally:
        restored.close()
        app.processEvents()


def test_about_describes_advanced_editor(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    captured = []
    monkeypatch.setattr(
        main_window_module.QMessageBox,
        "about",
        lambda *args: captured.extend(args),
    )
    set_language("en")
    window.show_about()
    assert "ASCII art generator for images and video" in captured[-1]
    window.close()
    app.processEvents()


def test_disabled_persistence_ignores_saved_geometry(tmp_path) -> None:
    configure_test_settings(tmp_path)
    QSettings().setValue("remember_settings", False)
    QSettings().setValue("geometry", "old geometry")
    store = SettingsStore()
    assert store.load_geometry() == {}
    preferences = store.load_preferences()
    assert preferences.editor is None
