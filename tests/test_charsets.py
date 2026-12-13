from __future__ import annotations

from PIL import Image
from tests.support import configure_test_settings, wait_for_result

from ascii_next.charsets import CHARSET_PRESETS
from ascii_next.engine import render_ascii
from ascii_next.exporters import export_text
from ascii_next.main_window import MainWindow
from ascii_next.models import RenderSettings
from ascii_next.presets import RENDER_PRESETS

BRAILLE = CHARSET_PRESETS["braille"][1]


def test_braille_charset_is_complete_and_ordered() -> None:
    assert len(BRAILLE) == 256
    assert len(set(BRAILLE)) == 256
    assert set(BRAILLE) == {chr(codepoint) for codepoint in range(0x2800, 0x2900)}
    assert BRAILLE[0] == "⠀"
    assert BRAILLE[-1] == "⣿"
    dot_counts = [(ord(character) - 0x2800).bit_count() for character in BRAILLE]
    assert dot_counts == sorted(dot_counts)

    example = "⡇⢸⣿⠟⠉⣠⠂⠀⢀⡔⠒⠢⣀⠛⢻⣦⡤⣸⡀⠙⢿⡏⠠⠆⠘⠿"
    assert set(example) <= set(BRAILLE)


def test_braille_render_export_and_settings_round_trip(tmp_path) -> None:
    image = Image.linear_gradient("L").resize((64, 32)).convert("RGB")
    settings = RenderSettings(
        columns=16,
        charset=BRAILLE,
        autocontrast=False,
        contrast=1.0,
        sharpness=0.0,
    )
    art = render_ascii(image, settings, 0.5)
    assert set(art.text) <= set(BRAILLE + "\n")
    white_art = render_ascii(Image.new("RGB", (64, 32), "white"), settings, 0.5)
    assert set(white_art.text) <= {"⣿", "\n"}
    assert RenderSettings.from_dict(settings.to_dict()) == settings

    path = tmp_path / "braille.txt"
    export_text(art, path)
    assert path.read_text(encoding="utf-8") == art.text + "\n"


def test_charset_preset_ui_and_custom_sync(app, tmp_path) -> None:
    configure_test_settings(tmp_path)

    window = MainWindow()
    try:
        window.show()
        wait_for_result(app, window)
        window.settings_panel.charset_preset_combo.setCurrentIndex(
            window.settings_panel.charset_preset_combo.findData("braille")
        )
        wait_for_result(app, window)

        assert window.settings_panel.charset_edit.text() == BRAILLE
        assert window.settings_panel.charset_preset_combo.currentData() == "braille"
        assert window._current_settings().charset == BRAILLE
        assert set(window._result.art.text) <= set(BRAILLE + "\n")
        assert window.settings_panel.preset_combo.currentData() == "universal"
        assert window.settings_panel.preset_combo.currentText().endswith(" *")

        window.settings_panel.charset_edit.setText(" .#")
        wait_for_result(app, window)
        assert window.settings_panel.charset_preset_combo.currentData() is None
        assert window._current_settings().charset == " .#"

        window.settings_panel.preset_combo.setCurrentIndex(
            window.settings_panel.preset_combo.findData("cinema")
        )
        wait_for_result(app, window)
        assert window.settings_panel.charset_preset_combo.currentData() == "ascii_detailed"
        assert window.settings_panel.charset_edit.text() == RENDER_PRESETS["cinema"][1].charset
    finally:
        window.close()
        app.processEvents()
