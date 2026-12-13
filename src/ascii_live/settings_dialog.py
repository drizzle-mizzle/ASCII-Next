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

from .i18n import tr


class AppSettingsDialog(QDialog):
    def __init__(self, parent, language: str, remember_settings: bool) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Настройки"))
        self.setModal(True)
        self.setMinimumWidth(390)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        self.language_combo = QComboBox()
        self.language_combo.addItem("Русский", "ru")
        self.language_combo.addItem("English", "en")
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(language)))
        form.addRow(tr("Язык"), self.language_combo)

        self.remember_checkbox = QCheckBox(tr("Запоминать настройки"))
        self.remember_checkbox.setChecked(remember_settings)
        form.addRow("", self.remember_checkbox)
        explanation = QLabel(
            tr("Сохранять параметры редактора, шрифт и раскладку окна между запусками.")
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
