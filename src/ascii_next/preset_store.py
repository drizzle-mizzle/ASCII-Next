from __future__ import annotations

import json

from PySide6.QtCore import QSettings

from .editor_settings import EditorSettings
from .i18n import tr
from .presets import RENDER_PRESETS

_KEY = "editor_presets"


class PresetStore:
    def __init__(self, backend: QSettings) -> None:
        self._settings = backend
        self._document = {"version": 1, "presets": []}
        self._raw: dict[str, dict] = {}
        self.entries: dict[str, tuple[str, EditorSettings]] = {}
        self.invalid_count = 0
        self.read_only = False
        stored = backend.value(_KEY, "", type=str)
        if stored:
            self._read(stored)

    def _read(self, stored: str) -> None:
        try:
            decoded = json.loads(stored)
            if not isinstance(decoded, dict) or type(decoded.get("version")) is not int:
                raise ValueError
            if decoded["version"] != 1:
                self.read_only = True
                self.invalid_count = 1
                return
            if not isinstance(decoded.get("presets"), list):
                raise ValueError
        except (ValueError, RecursionError):
            self.invalid_count = 1
            return
        self._document = decoded
        for item in decoded["presets"]:
            try:
                if not isinstance(item, dict):
                    raise ValueError
                name = self.normalize_name(item.get("name"))
                key = self.key(name)
                if key in self.entries:
                    raise ValueError
                settings = EditorSettings.from_dict(item.get("settings"))
            except (TypeError, ValueError):
                self.invalid_count += 1
            else:
                self._raw[key] = item
                self.entries[key] = name, settings

    @staticmethod
    def key(name: str) -> str:
        return f"user:{name.casefold()}"

    @staticmethod
    def normalize_name(name: object) -> str:
        if (
            not isinstance(name, str)
            or not name.strip()
            or any(not character.isprintable() for character in name.strip())
        ):
            raise ValueError(tr("Введите имя пресета."))
        return name.strip()

    @staticmethod
    def is_builtin_name(name: str) -> bool:
        return any(
            name.casefold()
            in {key.casefold(), title.casefold(), tr(title, language="en").casefold()}
            for key, (title, _) in RENDER_PRESETS.items()
        )

    def save(self, name: str, settings: EditorSettings, *, overwrite: bool = False) -> str:
        if self.read_only:
            raise ValueError(tr("Пресеты сохранены в более новой версии формата."))
        name = self.normalize_name(name)
        if self.is_builtin_name(name):
            raise ValueError(tr("Встроенные пресеты доступны только для чтения."))
        key = self.key(name)
        if key in self.entries and not overwrite:
            raise ValueError(tr("Пресет с таким именем уже существует."))
        serialized = settings.to_dict()
        EditorSettings.from_dict(serialized)
        previous = self._raw.get(key, {})
        previous_settings = previous.get("settings", {})
        serialized["render"] = {**previous_settings.get("render", {}), **serialized["render"]}
        entry = {
            **previous,
            "name": name,
            "settings": {**previous_settings, **serialized},
        }
        self._write({**self._raw, key: entry})
        self.entries[key] = name, settings
        return key

    def delete(self, key: str) -> None:
        if self.read_only or key not in self.entries:
            return
        self._write({name: entry for name, entry in self._raw.items() if name != key})
        del self.entries[key]

    def _write(self, entries: dict[str, dict]) -> None:
        document = {**self._document, "presets": list(entries.values())}
        self._settings.setValue(_KEY, json.dumps(document, ensure_ascii=False))
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError:
            raise OSError(tr("Не удалось сохранить пресеты."))
        self._document = document
        self._raw = entries
