from __future__ import annotations

from PySide6.QtGui import QFont, QFontInfo

from ascii_live.fonts import (
    FONT_PRESETS,
    resolve_font,
    resolve_font_family,
    resolve_installed_family,
)


def test_steam_preset_uses_the_store_body_font_stack() -> None:
    preset = FONT_PRESETS["steam_reviews"]
    assert preset.families == ("Arial", "Helvetica", "sans-serif")
    assert resolve_installed_family(preset, ["Verdana", "Helvetica"]) == "Helvetica"
    assert resolve_installed_family(preset, ["arial"]) == "arial"
    assert resolve_installed_family(preset, ["Verdana"]) is None


def test_all_presets_resolve_to_a_real_available_font(app, font_families) -> None:
    installed = set(font_families)
    for preset in FONT_PRESETS.values():
        family = resolve_font_family(preset)
        assert family in installed
        assert family not in {"sans-serif", "serif", "monospace"}
        assert QFontInfo(resolve_font(preset)).family() == family


def test_web_fonts_are_available_in_the_font_chooser(app, tmp_path, font_families) -> None:
    from tests.support import configure_test_settings

    from ascii_live.main_window import MainWindow

    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        assert not window.settings_panel.font_combo.fontFilters()
        assert window.settings_panel.font_preset_combo.currentData() == "monospace"
        assert window.ascii_view.font().family() == resolve_font_family(FONT_PRESETS["monospace"])
        window.show()
        app.processEvents()
        window.settings_panel.font_preset_combo.setCurrentIndex(
            window.settings_panel.font_preset_combo.findData("steam_reviews")
        )
        expected = resolve_font_family(FONT_PRESETS["steam_reviews"])
        assert window.ascii_view.font().family() == expected
        assert window.settings_panel.font_preset_combo.currentData() == "steam_reviews"
        assert not window.settings_panel.font_notice_label.isHidden()
        assert not QFontInfo(window.ascii_view.font()).fixedPitch()
        assert window._cell_aspect() == (
            window.ascii_view.fontMetrics().averageCharWidth()
            / window.ascii_view.fontMetrics().lineSpacing()
        )

        window.settings_panel.font_preset_combo.setCurrentIndex(
            window.settings_panel.font_preset_combo.findData("monospace")
        )
        assert window.settings_panel.font_notice_label.isHidden()
        assert window._cell_aspect() == (
            window.ascii_view.fontMetrics().horizontalAdvance("M")
            / window.ascii_view.fontMetrics().lineSpacing()
        )
    finally:
        window.close()
        app.processEvents()


def test_manual_font_marks_preset_custom(app, tmp_path, font_families) -> None:
    from tests.support import configure_test_settings

    from ascii_live.main_window import MainWindow

    configure_test_settings(tmp_path)
    window = MainWindow()
    try:
        preset_families = {
            resolve_font_family(preset).casefold() for preset in FONT_PRESETS.values()
        }
        custom_family = next(
            family for family in font_families if family.casefold() not in preset_families
        )
        window.settings_panel.font_combo.setCurrentFont(QFont(custom_family))
        assert window.settings_panel.font_preset_combo.currentData() is None
        assert window.ascii_view.font().family() == custom_family
    finally:
        window.close()
        app.processEvents()


def test_selected_font_preset_is_restored(app, tmp_path, font_families) -> None:
    from tests.support import configure_test_settings

    from ascii_live.main_window import MainWindow

    configure_test_settings(tmp_path)
    first = MainWindow()
    first.settings_panel.font_preset_combo.setCurrentIndex(
        first.settings_panel.font_preset_combo.findData("steam_reviews")
    )
    expected = first.ascii_view.font().family()
    first.close()
    app.processEvents()

    second = MainWindow()
    try:
        assert second.settings_panel.font_preset_combo.currentData() == "steam_reviews"
        assert second.ascii_view.font().family() == expected
    finally:
        second.close()
        app.processEvents()
