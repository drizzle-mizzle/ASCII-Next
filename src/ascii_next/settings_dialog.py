from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from . import __version__
from .controls import enable_combo_hover
from .i18n import tr
from .themes import THEME_NAMES, theme_name


class AppSettingsDialog(QDialog):
    def __init__(self, parent, language: str, remember_settings: bool, theme: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Настройки"))
        self.setModal(True)
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        self.language_combo = QComboBox()
        enable_combo_hover(self.language_combo)
        self.language_combo.addItem("Русский", "ru")
        self.language_combo.addItem("English", "en")
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(language)))
        form.addRow(tr("Язык"), self.language_combo)

        self.theme_combo = QComboBox()
        enable_combo_hover(self.theme_combo)
        for key in THEME_NAMES:
            self.theme_combo.addItem(theme_name(key, language), key)
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(theme)))
        self.theme_combo.setAccessibleName(tr("Тема"))
        form.addRow(tr("Тема"), self.theme_combo)
        self.language_combo.currentIndexChanged.connect(self._translate_theme_names)

        self.remember_checkbox = QCheckBox(tr("Запоминать настройки"))
        self.remember_checkbox.setChecked(remember_settings)
        form.addRow("", self.remember_checkbox)
        explanation = QLabel(
            tr(
                "При следующем запуске восстановятся настройки редактора, шрифт и расположение панелей."
            )
        )
        explanation.setWordWrap(True)
        explanation.setObjectName("mutedLabel")
        form.addRow("", explanation)
        layout.addLayout(form)

        if parent.updates is not None:
            updates = parent.updates
            group = QGroupBox(tr("Обновления"))
            controls = QVBoxLayout(group)
            self.check_updates = QCheckBox(tr("Проверять обновления автоматически"))
            self.check_updates.setChecked(updates.enabled)
            controls.addWidget(self.check_updates)
            self.install_updates = QCheckBox(tr("Скачивать обновления и устанавливать при выходе"))
            self.install_updates.setChecked(updates.automatic)
            self.install_updates.setEnabled(updates.enabled)
            self.check_updates.toggled.connect(self.install_updates.setEnabled)
            if updates.installed:
                controls.addWidget(self.install_updates)
            self.update_status = QLabel()
            self.update_status.setWordWrap(True)
            self.update_status.setObjectName("mutedLabel")
            controls.addWidget(self.update_status)
            self.update_button = QPushButton()
            self.update_button.clicked.connect(updates.action)
            controls.addWidget(self.update_button)
            layout.addWidget(group)
            updates.changed.connect(self._update_status)
            self._update_status()
            self.accepted.connect(self._save_updates)

        self.about_button = QPushButton(tr("О программе"))
        self.about_button.clicked.connect(parent.show_about)
        layout.addWidget(self.about_button)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("ОК"))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr("Отмена"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_status(self) -> None:
        updates = self.parent().updates
        self.update_status.setText(updates.message or tr("Версия") + f" {__version__}")
        self.update_button.setText(updates.action_text())

    def _save_updates(self) -> None:
        self.parent().updates.configure(
            self.check_updates.isChecked(), self.install_updates.isChecked()
        )

    @property
    def selected_language(self) -> str:
        return self.language_combo.currentData()

    @property
    def remember_settings(self) -> bool:
        return self.remember_checkbox.isChecked()

    @property
    def selected_theme(self) -> str:
        return self.theme_combo.currentData()

    def _translate_theme_names(self) -> None:
        for index in range(self.theme_combo.count()):
            key = self.theme_combo.itemData(index)
            self.theme_combo.setItemText(index, theme_name(key, self.selected_language))
