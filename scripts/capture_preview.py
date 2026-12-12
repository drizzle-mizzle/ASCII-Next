from __future__ import annotations

import os
import time
from pathlib import Path

from PIL import Image, ImageDraw


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from ascii_live.app import apply_dark_theme
from ascii_live.exporters import export_png, export_text
from ascii_live.main_window import MainWindow


ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"


def create_sample(path: Path) -> None:
    width, height = 900, 560
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        ratio = y / (height - 1)
        if ratio < 0.65:
            local = ratio / 0.65
            color = (
                int(22 + 75 * local),
                int(39 + 47 * local),
                int(72 + 38 * local),
            )
        else:
            local = (ratio - 0.65) / 0.35
            color = (int(20 + 13 * local), int(48 + 25 * local), int(69 + 29 * local))
        for x in range(width):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image)
    draw.ellipse((635, 90, 765, 220), fill=(244, 190, 103))
    draw.polygon(
        [(0, 375), (125, 210), (220, 340), (360, 165), (530, 375)],
        fill=(42, 53, 75),
    )
    draw.polygon(
        [(260, 375), (505, 225), (630, 340), (760, 200), (900, 365), (900, 420), (0, 420)],
        fill=(31, 43, 58),
    )
    draw.polygon([(0, 395), (170, 320), (310, 405), (510, 305), (700, 400), (900, 330), (900, 450), (0, 450)], fill=(22, 34, 43))
    for y in range(440, 555, 12):
        offset = (y * 7) % 90
        for x in range(-offset, width, 115):
            length = 28 + (x + y) % 55
            draw.line((x, y, x + length, y), fill=(62, 91, 104), width=2)
    for x, tree_height in ((75, 115), (135, 85), (810, 125), (855, 90)):
        base = 440
        draw.rectangle((x - 3, base - tree_height // 3, x + 3, base), fill=(12, 20, 25))
        for level in range(4):
            top = base - tree_height + level * tree_height // 5
            half = 15 + level * 9
            draw.polygon([(x, top), (x - half, top + 55), (x + half, top + 55)], fill=(13, 27, 31))
    image.save(path)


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
    sample_path = ARTIFACTS / "verification-sample.png"
    create_sample(sample_path)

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
    window.load_path(sample_path)
    wait_for_result(application, window)
    application.processEvents()
    time.sleep(0.1)
    application.processEvents()

    screenshot_path = ARTIFACTS / "ascii-live-window.png"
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
