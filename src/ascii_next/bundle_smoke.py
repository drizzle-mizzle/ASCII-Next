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
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog

from . import __version__
from .animation_export import GifExport
from .exporters import export_png
from .main_window import MainWindow
from .models import Algorithm
from .qt_locale import localize_qt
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
        png = report.parent / "export.png"
        export_png(
            window._result.art, window.settings_panel.ascii_font(), png, resolution=(320, 200)
        )
        with Image.open(png) as saved:
            assert saved.size == (320, 200)
        font = QFontInfo(window.ascii_view.font())
        assert font.fixedPitch() and font.family()
        localize_qt("ru")
        dialog = QFileDialog()
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        buttons = dialog.findChild(QDialogButtonBox)
        assert "Сохранить" in {button.text().replace("&", "") for button in buttons.buttons()}
        dialog.close()
        localize_qt("en")
        for key, theme in THEMES.items():
            ThemeManager.for_app().apply(key)
            application.processEvents()
            assert window.image_view.backgroundBrush().color() == QColor(theme.preview)
            assert not window.crop_button.icon().isNull()

        panel = window.settings_panel
        panel.columns_field.spin_box.setValue(180)
        panel.algorithm_combo.setCurrentIndex(
            panel.algorithm_combo.findData(Algorithm.DITHERED.value)
        )
        window.processed_checkbox.setChecked(False)
        gif = report.parent / "variable-delay.gif"
        red, blue, green = (
            Image.new("RGB", (80, 160), color) for color in ("red", "blue", "green")
        )
        red.save(gif, save_all=True, append_images=[blue, green], duration=[40, 200, 120])
        assert window.load_path(gif)
        wait_until(lambda: window._animation_frame_serial >= 4)
        assert window.animation_player.is_playing
        assert window._result.art.columns * window._result.art.rows > 12_000
        panel.algorithm_combo.setCurrentIndex(
            panel.algorithm_combo.findData(Algorithm.CLASSIC.value)
        )
        panel.columns_field.spin_box.setValue(28)
        info = window.animation_player.source.info
        assert info.frame_count == 3 and abs(info.duration - 0.36) < 1e-6

        transparent_frames = []
        for color in ("white", "gray"):
            frame = Image.new("RGBA", (96, 48))
            frame.paste(color, (0, 0, 48, 48))
            transparent_frames.append(frame)
        formats = []
        for extension, kind in (("webp", "WEBP"), ("png", "APNG"), ("avif", "AVIF")):
            fixture = report.parent / f"timed.{extension}"
            transparent_frames[0].save(
                fixture, save_all=True, append_images=transparent_frames[1:], duration=[100, 200]
            )
            assert window.load_path(fixture)
            wait_until(
                lambda fixture=fixture: (
                    window._source_path == fixture and window._result is not None
                )
            )
            assert window.animation_player.source.info.kind == kind
            assert window.export_gif_action.isEnabled() and not window.playback_controls.isHidden()
            formats.append(kind)
        export = report.parent / "export.gif"
        window._gif_export.start(
            GifExport(
                fixture,
                export,
                window.animation_player.source.playback,
                window.settings_panel.settings(),
                window.settings_panel.ascii_font(),
                window._cell_aspect(),
                "#F1F1F1",
                "#080808",
                True,
                resolution=(400, 240),
            ),
            duration_known=True,
        )
        wait_until(lambda: not window._gif_export.busy)
        with Image.open(export) as saved:
            assert saved.size == (400, 240)
            assert saved.n_frames == 2 and saved.convert("RGBA").getpixel((0, 0))[3] == 0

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
        assert window.playback_controls.settings().output_fps is None
        assert window._result.art.columns == 28
        report.write_text(
            json.dumps(
                {
                    "version": __version__,
                    "font": font.family(),
                    "themes": list(THEMES),
                    "gif_duration": info.duration,
                    "animated_images": formats,
                    "transparent_gif_export": True,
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
