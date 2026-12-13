from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QFontInfo
from PySide6.QtWidgets import QApplication

from . import __version__
from .main_window import MainWindow
from .themes import THEMES, ThemeManager


def verify_bundle(report: Path) -> int:
    application = QApplication([])
    application.setOrganizationName("ASCII-Next-Smoke")
    application.setApplicationName("ASCII-Next-Smoke")
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(report.parent))
    settings = QSettings()
    settings.clear()
    settings.setValue("language", "en")
    settings.setValue("remember_settings", False)
    window = MainWindow()
    window.show()

    def wait_until(predicate) -> None:
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            application.processEvents()
            if predicate():
                return
            time.sleep(0.005)
        raise TimeoutError("The bundled preview did not become ready")

    try:
        wait_until(lambda: window._result is not None)
        assert window._is_default_example and not window.windowIcon().isNull()
        font = QFontInfo(window.ascii_view.font())
        assert font.fixedPitch() and font.family()
        for key, theme in THEMES.items():
            ThemeManager.for_app().apply(key)
            application.processEvents()
            assert window.image_view.backgroundBrush().color() == QColor(theme.preview)
            assert not window.crop_button.icon().isNull()

        window.settings_panel.columns_field.spin_box.setValue(28)
        window.processed_checkbox.setChecked(False)
        gif = report.parent / "variable-delay.gif"
        red, blue, green = (Image.new("RGB", (96, 48), color) for color in ("red", "blue", "green"))
        red.save(gif, save_all=True, append_images=[blue, green], duration=[40, 200, 120])
        assert window.load_path(gif)
        wait_until(lambda: window._animation_frame_serial >= 4)
        info = window.animation_player.source.info
        assert info.frame_count == 3 and abs(info.duration - 0.36) < 1e-6

        video = report.parent / "60fps.mp4"
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 60.0, (96, 48))
        try:
            assert writer.isOpened(), "The bundle could not encode the smoke fixture"
            for index in range(60):
                writer.write(np.full((48, 96, 3), 4 * index, dtype=np.uint8))
        finally:
            writer.release()
        assert window.load_path(video)
        wait_until(lambda: window._source_path == video and window._animation_frame_serial >= 3)
        assert window.animation_player.source.info.fps == 60
        assert window.video_controls.fps_spin.value() == 15
        assert window._result.art.columns == 28
        report.write_text(
            json.dumps(
                {
                    "version": __version__,
                    "font": font.family(),
                    "themes": list(THEMES),
                    "gif_duration": info.duration,
                    "video_fps": 60,
                    "status": "passed",
                }
            ),
            encoding="utf-8",
        )
        return 0
    except Exception:
        report.write_text(json.dumps({"error": traceback.format_exc()}), encoding="utf-8")
        return 1
    finally:
        window.close()
        application.processEvents()
