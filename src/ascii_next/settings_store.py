from __future__ import annotations

import json
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from .i18n import detect_system_language, normalize_language
from .models import RenderSettings

_TRANSIENT_KEYS = (
    "render_settings",
    "font_family",
    "font_preset",
    "font_size",
    "grid_visible",
    "preview_processed",
    "last_directory",
    "geometry",
    "main_splitter",
    "right_splitter",
)


@dataclass(frozen=True, slots=True)
class AppPreferences:
    render_settings: RenderSettings | None
    font_family: str
    font_preset: str | None
    font_size: int
    grid_visible: bool
    processed_visible: bool
    last_directory: str
    language: str = ""
    remember_settings: bool = True


class SettingsStore:
    def __init__(self, backend: QSettings | None = None) -> None:
        self._settings = backend or QSettings()

    def load_preferences(self) -> AppPreferences:
        remember = self._settings.value("remember_settings", True, type=bool)
        saved_language = self._settings.value("language", "", type=str)
        language = (
            normalize_language(saved_language) if saved_language else detect_system_language()
        )
        if not remember:
            return AppPreferences(
                render_settings=None,
                font_family="",
                font_preset=None,
                font_size=11,
                grid_visible=True,
                processed_visible=True,
                last_directory=str(Path.home()),
                language=language,
                remember_settings=False,
            )

        render_settings = None
        raw_settings = self._settings.value("render_settings", "", type=str)
        if raw_settings:
            with suppress(ValueError, TypeError):
                render_settings = RenderSettings.from_dict(json.loads(raw_settings))

        font_preset = self._settings.value("font_preset", "", type=str)
        return AppPreferences(
            render_settings=render_settings,
            font_family=self._settings.value("font_family", "", type=str),
            font_preset=font_preset or None,
            font_size=self._settings.value("font_size", 11, type=int),
            grid_visible=self._settings.value("grid_visible", True, type=bool),
            processed_visible=self._settings.value("preview_processed", True, type=bool),
            last_directory=self._settings.value("last_directory", str(Path.home()), type=str),
            language=language,
            remember_settings=True,
        )

    def save_app_options(self, language: str, remember_settings: bool) -> None:
        self._settings.setValue("language", normalize_language(language))
        self._settings.setValue("remember_settings", remember_settings)

    def save_preferences(self, preferences: AppPreferences) -> None:
        self.save_app_options(preferences.language, preferences.remember_settings)
        if not preferences.remember_settings:
            for key in _TRANSIENT_KEYS:
                self._settings.remove(key)
            return
        if preferences.render_settings is not None:
            serialized = json.dumps(
                preferences.render_settings.to_dict(),
                ensure_ascii=False,
            )
            self._settings.setValue("render_settings", serialized)
        self._settings.setValue("font_family", preferences.font_family)
        self._settings.setValue("font_preset", preferences.font_preset)
        self._settings.setValue("font_size", preferences.font_size)
        self._settings.setValue("grid_visible", preferences.grid_visible)
        self._settings.setValue("preview_processed", preferences.processed_visible)
        self._settings.setValue("last_directory", preferences.last_directory)

    def load_geometry(self) -> dict[str, QByteArray]:
        if not self._settings.value("remember_settings", True, type=bool):
            return {}
        geometry = {}
        for name in ("geometry", "main_splitter", "right_splitter"):
            value = self._settings.value(name)
            if isinstance(value, QByteArray):
                geometry[name] = value
        return geometry

    def save_geometry(
        self,
        geometry: QByteArray,
        main_splitter: QByteArray,
        right_splitter: QByteArray,
    ) -> None:
        if not self._settings.value("remember_settings", True, type=bool):
            for key in ("geometry", "main_splitter", "right_splitter"):
                self._settings.remove(key)
            return
        self._settings.setValue("geometry", geometry)
        self._settings.setValue("main_splitter", main_splitter)
        self._settings.setValue("right_splitter", right_splitter)

    def sync(self) -> None:
        self._settings.sync()
