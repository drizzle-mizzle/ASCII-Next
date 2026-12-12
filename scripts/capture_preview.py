from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from ascii_live.app import apply_dark_theme
from ascii_live.exporters import export_png, export_text
from ascii_live.main_window import MainWindow


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def wait_for_result(application: QApplication, window: MainWindow) -> None:
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        application.processEvents()
        if window._result is not None and window._result.art.columns == 110:
            return
        time.sleep(0.01)
    raise RuntimeError("Timed out while waiting for ASCII preview")


def main() -> None:
    ARTIFACTS.mkdir(exist_ok=True)

    application = QApplication([])
    application.setOrganizationName("ASCII-Live-Visual")
    application.setApplicationName("ASCII-Live-Visual")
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
    window.preset_combo.setCurrentIndex(window.preset_combo.findData("cinema"))
    window.columns_field.spin_box.setValue(110)
    window.font_size.setValue(9)
    window.font_preset_combo.setCurrentIndex(
        window.font_preset_combo.findData("steam_reviews")
    )
    window.charset_preset_combo.setCurrentIndex(
        window.charset_preset_combo.findData("ascii_detailed")
    )
    window.smoothing_field.spin_box.setValue(0.35)
    window.local_contrast_field.spin_box.setValue(0.25)
    wait_for_result(application, window)
    window.crop_button.click()
    wait_for_result(application, window)
    left_scroll = window.main_splitter.widget(0)
    left_scroll.verticalScrollBar().setValue(410)
    application.processEvents()
    time.sleep(0.1)
    application.processEvents()

    screenshot_path = ROOT / "docs" / "images" / "ascii-live-window.png"
    screenshot_path.parent.mkdir(parents=True, exist_ok=True)
    if not window.grab().save(str(screenshot_path)):
        raise RuntimeError("Could not save application screenshot")
    assert window._result is not None
    export_png(window._result.art, window.ascii_view.font(), ARTIFACTS / "verification-ascii.png")
    export_text(window._result.art, ARTIFACTS / "verification-ascii.txt")
    print(
        f"Rendered {window._result.art.columns} × {window._result.art.rows} "
        f"in {window._result.elapsed_ms:.2f} ms"
    )
    for path in (screenshot_path, ARTIFACTS / "verification-ascii.png"):
        print(f"{path.name}: {path.stat().st_size} bytes")

    window.close()
    application.processEvents()


if __name__ == "__main__":
    main()
