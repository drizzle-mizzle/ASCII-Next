from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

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
