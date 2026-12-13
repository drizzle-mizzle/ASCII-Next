from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QFontInfo
from PySide6.QtWidgets import QApplication

from ascii_next.app import application_icon, apply_dark_theme
from ascii_next.exporters import export_png, export_text
from ascii_next.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
IMAGES = ROOT / "docs" / "images"
DEMO_COLUMNS = 120


def wait_for_result(application: QApplication, window: MainWindow) -> None:
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        application.processEvents()
        if window._result is not None and window._result.art.columns == DEMO_COLUMNS:
            return
        time.sleep(0.01)
    raise RuntimeError("Timed out while waiting for ASCII preview")


def main() -> None:
    ARTIFACTS.mkdir(exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)

    application = QApplication([])
    application.setOrganizationName("ASCII-Next-Visual")
    application.setApplicationName("ASCII-Next-Visual")
    application.setWindowIcon(application_icon())
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.UserScope,
        str(ARTIFACTS / "settings"),
    )
    QSettings().clear()
    apply_dark_theme(application)

    window = MainWindow()
    window.resize(1440, 960)
    window.show()
    window.settings_panel.preset_combo.setCurrentIndex(
        window.settings_panel.preset_combo.findData("universal")
    )
    window.settings_panel.columns_field.spin_box.setValue(DEMO_COLUMNS)
    window.settings_panel.font_size.setValue(9)
    window.settings_panel.font_preset_combo.setCurrentIndex(
        window.settings_panel.font_preset_combo.findData("monospace")
    )
    window.settings_panel.charset_preset_combo.setCurrentIndex(
        window.settings_panel.charset_preset_combo.findData("ascii_detailed")
    )
    window.settings_panel.contrast_field.spin_box.setValue(1.05)
    window.settings_panel.gamma_field.spin_box.setValue(0.75)
    window.settings_panel.cutoff_field.spin_box.setValue(0.0)
    window.processed_checkbox.setChecked(False)
    wait_for_result(application, window)

    assert not window.crop_button.isChecked()
    assert not window.processed_checkbox.isChecked()
    assert not window.image_view._processed_item.isVisible()
    assert QFontInfo(window.ascii_view.font()).fixedPitch()
    window.right_splitter.setSizes([340, 570])
    window.ascii_view.verticalScrollBar().setValue(0)
    window.ascii_view.horizontalScrollBar().setValue(0)
    left_scroll = window.main_splitter.widget(0)
    left_scroll.verticalScrollBar().setValue(330)
    application.processEvents()
    time.sleep(0.1)
    application.processEvents()

    screenshot_path = IMAGES / "ascii-next-interface.jpg"
    if not window.grab().save(str(screenshot_path)):
        raise RuntimeError("Could not save application screenshot")
    assert window._result is not None
    assert window._image is not None
    ascii_path = IMAGES / "example-ascii.png"
    source_path = IMAGES / "example-source.png"
    export_png(window._result.art, window.ascii_view.font(), ascii_path)
    export_text(window._result.art, ARTIFACTS / "verification-ascii.txt")
    window._image.save(source_path)
    print(
        f"Rendered {window._result.art.columns} × {window._result.art.rows} "
        f"in {window._result.elapsed_ms:.2f} ms"
    )
    for path in (screenshot_path, ascii_path, source_path):
        print(f"{path.name}: {path.stat().st_size} bytes")

    window.close()
    application.processEvents()


if __name__ == "__main__":
    main()
