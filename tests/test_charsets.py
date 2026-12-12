from __future__ import annotations

import time

from PIL import Image
from PySide6.QtCore import QSettings

from ascii_live.charsets import CHARSET_PRESETS
from ascii_live.exporters import export_text
from ascii_live.main_window import MainWindow
from ascii_live.models import RenderSettings
from ascii_live.presets import PRESETS
from ascii_live.engine import render_ascii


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


def wait_for_result(app, window: MainWindow, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while window._result is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert window._result is not None


def test_charset_preset_ui_and_custom_sync(app, tmp_path) -> None:
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(tmp_path / "settings"),
    )
    QSettings().clear()

    window = MainWindow()
    try:
        window.show()
        wait_for_result(app, window)
        window.charset_preset_combo.setCurrentIndex(
            window.charset_preset_combo.findData("braille")
        )
        wait_for_result(app, window)

        assert window.charset_edit.text() == BRAILLE
        assert window.charset_preset_combo.currentData() == "braille"
        assert window._current_settings().charset == BRAILLE
        assert set(window._result.art.text) <= set(BRAILLE + "\n")
        assert window.preset_combo.currentData() is None

        window.charset_edit.setText(" .#")
        wait_for_result(app, window)
        assert window.charset_preset_combo.currentData() is None
        assert window._current_settings().charset == " .#"

        window.preset_combo.setCurrentIndex(window.preset_combo.findData("cinema"))
        wait_for_result(app, window)
        assert window.charset_preset_combo.currentData() == "ascii_detailed"
        assert window.charset_edit.text() == PRESETS["cinema"][1].charset
    finally:
        window.close()
        app.processEvents()
