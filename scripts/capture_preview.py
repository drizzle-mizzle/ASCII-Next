from __future__ import annotations

import argparse
import time
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFontInfo
from PySide6.QtWidgets import QApplication

from ascii_next.app import application_icon
from ascii_next.exporters import export_png
from ascii_next.main_window import MainWindow
from ascii_next.themes import ThemeManager

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
IMAGES = ROOT / "docs" / "images"
DEMO_COLUMNS = 120


def wait_for_result(application: QApplication, window: MainWindow) -> None:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        application.processEvents()
        if window._result is not None and window._result.art.columns == DEMO_COLUMNS:
            return
        time.sleep(0.01)
    raise RuntimeError("Timed out while waiting for ASCII preview")


def capture(application: QApplication, window: MainWindow, destination: Path) -> None:
    application.processEvents()
    if not window.grab().save(str(destination), quality=92):
        raise RuntimeError(f"Could not save {destination}")
    print(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture ASCII Next on the native Qt backend.")
    parser.add_argument("--language", choices=["en", "ru"], default="en")
    parser.add_argument("--output", type=Path, default=IMAGES)
    parser.add_argument("--review", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    application = QApplication([])
    application.setOrganizationName("ASCII-Next-Visual")
    application.setApplicationName("ASCII-Next-Visual")
    application.setWindowIcon(application_icon())
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.UserScope, str(ARTIFACTS / "settings"))
    settings = QSettings()
    settings.clear()
    settings.setValue("language", args.language)
    settings.setValue("remember_settings", False)

    window = MainWindow()
    window.resize(1440, 960)
    window.show()
    panel = window.settings_panel
    panel.font_size.setValue(9)
    panel.charset_preset_combo.setCurrentIndex(
        panel.charset_preset_combo.findData("ascii_detailed")
    )
    panel.gamma_field.spin_box.setValue(0.85)
    window.processed_checkbox.setChecked(False)
    wait_for_result(application, window)
    assert QFontInfo(window.ascii_view.font()).fixedPitch()
    window.main_splitter.setSizes([355, 1085])
    window.right_splitter.setSizes([365, 525])
    window.ascii_zoom.slider.setValue(88)
    window.ascii_view.verticalScrollBar().setValue(0)
    capture(application, window, args.output / "ascii-next-interface.jpg")
    export_png(window._result.art, window.ascii_view.font(), args.output / "example-ascii.png")

    manager = ThemeManager.for_app()
    manager.apply("moonlit_light")
    window.crop_button.setChecked(True)
    window.processed_checkbox.setChecked(True)
    wait_for_result(application, window)
    capture(application, window, args.output / "ascii-next-crop.jpg")

    manager.apply("ascii")
    window.crop_button.setChecked(False)
    window.processed_checkbox.setChecked(False)
    wait_for_result(application, window)
    capture(application, window, args.output / "ascii-next-monochrome.jpg")
    manager.apply("moonlit_dark")
    if args.review:
        application.exec()
    else:
        window.close()
        application.processEvents()


if __name__ == "__main__":
    main()
