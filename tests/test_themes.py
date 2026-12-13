from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPointF, QSettings, Qt
from PySide6.QtGui import QColor, QFont, QImage, QMouseEvent, QPalette
from PySide6.QtWidgets import QApplication, QDialog
from tests.support import configure_test_settings, wait_for_result

import ascii_next.main_window as main_window_module
from ascii_next.exporters import export_png, export_text
from ascii_next.i18n import set_language
from ascii_next.main_window import MainWindow
from ascii_next.models import AsciiArt
from ascii_next.settings_dialog import AppSettingsDialog
from ascii_next.themes import THEMES, ThemeManager


@pytest.mark.parametrize("language", ["en", "ru"])
@pytest.mark.parametrize("key", THEMES)
def test_theme_applies_to_preview_popup_icons_and_export(app, tmp_path, key, language) -> None:
    configure_test_settings(tmp_path)
    QSettings().setValue("language", language)
    window = MainWindow()
    window.show()
    try:
        wait_for_result(app, window)
        art = window._result.art
        before = window.settings_panel.settings()
        font_before = window.ascii_view.document().defaultFont()
        icon = window.crop_button.icon().cacheKey()
        ThemeManager.for_app().apply(key)
        app.processEvents()
        theme = THEMES[key]
        assert app.palette().color(QPalette.ColorRole.Window) == QColor(theme.window)
        assert window.image_view.backgroundBrush().color() == QColor(theme.preview)
        assert window.settings_panel.settings() == before
        assert window.ascii_view.document().defaultFont() == font_before
        assert window.ascii_view.toPlainText() == art.text
        assert window.fit_button.text() in {"Fit to view", "Вписать"}
        if key != "moonlit_dark":
            assert window.crop_button.icon().cacheKey() != icon
        if key == "ascii":
            assert "check-checked.png" in app.styleSheet()
            assert "slider-False.png" in app.styleSheet()
        window.squeeze_button.click()
        assert window.squeeze_popup.isVisible()
        window.squeeze_popup.hide()

        png = tmp_path / "theme.png"
        txt = tmp_path / "theme.txt"
        export_png(AsciiArt("MMMM", 4, 1), window.ascii_view.font(), png)
        export_text(art, txt)
        image = QImage(str(png))
        assert image.pixelColor(0, 0) == QColor(theme.preview)
        assert any(
            image.pixelColor(x, y) != QColor(theme.preview)
            for y in range(16, min(55, image.height()))
            for x in range(16, image.width(), 2)
        )
        assert txt.read_bytes() == (art.text + "\n").encode()
    finally:
        window.close()
        app.processEvents()
        ThemeManager.for_app().apply("moonlit_dark")


def test_settings_theme_accept_cancel_and_restart(app, tmp_path, monkeypatch) -> None:
    configure_test_settings(tmp_path)
    QSettings().setValue("remember_settings", False)
    window = MainWindow()
    try:
        real_dialog = AppSettingsDialog(window, "ru", False, "moonlit_dark")
        ascii_index = real_dialog.theme_combo.findData("ascii")
        assert real_dialog.theme_combo.itemText(ascii_index) == "ASCII"
        real_dialog.language_combo.setCurrentIndex(real_dialog.language_combo.findData("en"))
        assert real_dialog.theme_combo.itemText(0) == "Moonlit Dark"
        assert real_dialog.theme_combo.itemText(ascii_index) == "ASCII"
        outcomes = iter((QDialog.DialogCode.Rejected, QDialog.DialogCode.Accepted))

        def exec_dialog(dialog):
            dialog.theme_combo.setCurrentIndex(dialog.theme_combo.findData("ascii"))
            return next(outcomes)

        monkeypatch.setattr(main_window_module.AppSettingsDialog, "exec", exec_dialog)
        window.show_settings()
        assert window._theme_key == "moonlit_dark"
        window.show_settings()
        assert window._theme_key == "ascii"
    finally:
        window.close()
        app.processEvents()
    restored = MainWindow()
    try:
        assert restored._theme_key == "ascii"
        assert not restored._remember_settings
    finally:
        restored.close()
        app.processEvents()


def test_hover_highlights_a_theme_without_selecting_it(app, tmp_path) -> None:
    configure_test_settings(tmp_path)
    window = MainWindow()
    dialog = AppSettingsDialog(window, "ru", True, "moonlit_dark")
    try:
        dialog.show()
        combo = dialog.theme_combo
        combo.showPopup()
        app.processEvents()
        view = combo.view()
        index = view.model().index(1, 0)
        position = view.visualRect(index).center()
        hover = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(position),
            QPointF(view.viewport().mapToGlobal(position)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(view.viewport(), hover)
        assert view.currentIndex() == index
        assert combo.currentData() == "moonlit_dark"
    finally:
        dialog.theme_combo.hidePopup()
        dialog.close()
        window.close()
        app.processEvents()


def test_png_error_paths_are_english(app, tmp_path) -> None:
    set_language("en")
    art = AsciiArt("##", 2, 1)
    with pytest.raises(OSError, match="Qt could not save the PNG file"):
        export_png(art, QFont(), tmp_path / "missing" / "test.png")
    with pytest.raises(OSError, match="Could not write the TXT file"):
        export_text(art, tmp_path / "missing" / "test.txt")
    with pytest.raises(ValueError, match="PNG dimensions exceed"):
        export_png(art, QFont(), tmp_path / "large.png", padding=20_000)
