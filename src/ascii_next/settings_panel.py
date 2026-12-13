from __future__ import annotations

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtGui import QFont, QFontInfo, QFontMetrics
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .charsets import CHARSET_PRESETS, charset_preset_key
from .controls import SliderField
from .fonts import FONT_PRESETS, matching_font_preset, resolve_font
from .i18n import tr
from .models import Algorithm, DitherMethod, RenderSettings, Resampling
from .presets import RENDER_PRESETS


class SettingsPanel(QWidget):
    """Own render controls and their synchronization with the current settings."""

    settingsChanged = Signal()
    asciiFontChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._loading_controls = False
        self._ascii_font = QFont()
        self.groups: dict[str, QGroupBox] = {}
        self.forms: dict[str, QFormLayout] = {}
        self._build_interface()
        self._initialize_font()
        self._connect_signals()
        self.apply_settings(RENDER_PRESETS["universal"][1], "universal")
        self.retranslate()

    def _build_interface(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self._build_mode_group())
        layout.addWidget(self._build_format_group())
        layout.addWidget(self._build_tone_group())
        layout.addWidget(self._build_dither_group())
        layout.addWidget(self._build_edge_group())

        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self.reset_settings)
        layout.addWidget(self.reset_button)

    def _register_group(self, key: str) -> tuple[QGroupBox, QFormLayout]:
        group = QGroupBox()
        form = self._make_form(group)
        self.groups[key] = group
        self.forms[key] = form
        return group, form

    def _build_mode_group(self) -> QGroupBox:
        group, form = self._register_group("mode")
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("Пользовательский", None)
        for key, (title, _) in RENDER_PRESETS.items():
            self.preset_combo.addItem(title, key)
        form.addRow("Предустановка", self.preset_combo)

        self.algorithm_combo = QComboBox()
        self.algorithm_combo.addItem("Классический", Algorithm.CLASSIC.value)
        self.algorithm_combo.addItem("Дизеринг", Algorithm.DITHERED.value)
        self.algorithm_combo.addItem("Контуры", Algorithm.STRUCTURAL.value)
        form.addRow("Алгоритм", self.algorithm_combo)

        self.resampling_combo = QComboBox()
        self.resampling_combo.addItem("Area — усреднение", Resampling.AREA.value)
        self.resampling_combo.addItem("Lanczos — гладкий", Resampling.LANCZOS.value)
        self.resampling_combo.addItem("Nearest — пиксели", Resampling.NEAREST.value)
        form.addRow("Семплинг", self.resampling_combo)
        return group

    def _build_format_group(self) -> QGroupBox:
        group, form = self._register_group("format")
        self.columns_field = SliderField(20, 400, 5, 120, decimals=0, scale=1.0)
        form.addRow("Ширина", self.columns_field)

        self.font_preset_combo = QComboBox()
        self.font_preset_combo.addItem("Пользовательский", None)
        for key, preset in FONT_PRESETS.items():
            self.font_preset_combo.addItem(preset.title, key)
        form.addRow("Пресет шрифта", self.font_preset_combo)

        self.font_combo = QFontComboBox()
        self.font_combo.setFontFilters(QFontComboBox.FontFilter.AllFonts)
        form.addRow("Шрифт", self.font_combo)

        self.font_size = QSpinBox()
        self.font_size.setRange(6, 32)
        self.font_size.setValue(11)
        self.font_size.setSuffix(" pt")
        form.addRow("Размер", self.font_size)

        self.font_notice_label = self._build_font_notice()
        form.addRow("", self.font_notice_label)

        self.charset_preset_combo = QComboBox()
        self.charset_preset_combo.addItem("Пользовательский", None)
        for key, (title, _) in CHARSET_PRESETS.items():
            self.charset_preset_combo.addItem(title, key)
        form.addRow("Набор", self.charset_preset_combo)

        self.charset_edit = QLineEdit()
        self.charset_edit.setClearButtonEnabled(True)
        form.addRow("Символы", self.charset_edit)

        self.grid_checkbox = QCheckBox()
        self.grid_checkbox.setChecked(True)
        form.addRow("", self.grid_checkbox)
        return group

    @staticmethod
    def _build_font_notice() -> QLabel:
        label = QLabel()
        label.setObjectName("fontNoticeLabel")
        label.setWordWrap(True)
        label.setVisible(False)
        return label

    def _build_tone_group(self) -> QGroupBox:
        group, form = self._register_group("tone")
        self.brightness_field = SliderField(-1.0, 1.0, 0.05, 0.0)
        form.addRow("Яркость", self.brightness_field)
        self.contrast_field = SliderField(0.2, 3.0, 0.05, 1.1)
        form.addRow("Контраст", self.contrast_field)
        self.gamma_field = SliderField(0.3, 3.0, 0.05, 1.0)
        form.addRow("Гамма", self.gamma_field)
        self.smoothing_field = SliderField(0.0, 1.0, 0.05, 0.0)
        form.addRow("Сглаживание", self.smoothing_field)
        self.local_contrast_field = SliderField(0.0, 1.0, 0.05, 0.0)
        form.addRow("Лок. контраст", self.local_contrast_field)
        self.sharpness_field = SliderField(0.0, 2.0, 0.05, 0.2)
        form.addRow("Детализация", self.sharpness_field)
        self.posterize_combo = QComboBox()
        self.posterize_combo.addItem("Выкл", 0)
        for levels in range(2, 17):
            self.posterize_combo.addItem(str(levels), levels)
        form.addRow("Постеризация", self.posterize_combo)
        self.autocontrast_checkbox = QCheckBox()
        form.addRow("", self.autocontrast_checkbox)
        self.cutoff_field = SliderField(0.0, 10.0, 0.5, 1.0, decimals=1, suffix=" %")
        form.addRow("Отсечение", self.cutoff_field)
        self.invert_checkbox = QCheckBox()
        form.addRow("", self.invert_checkbox)
        return group

    def _build_dither_group(self) -> QGroupBox:
        self.dither_group, form = self._register_group("dither")
        self.dither_method_combo = QComboBox()
        self.dither_method_combo.addItem("Floyd–Steinberg", DitherMethod.FLOYD_STEINBERG.value)
        self.dither_method_combo.addItem("Bayer 8×8", DitherMethod.ORDERED.value)
        form.addRow("Метод", self.dither_method_combo)
        self.dither_strength_field = SliderField(0.0, 1.5, 0.05, 0.75)
        form.addRow("Сила", self.dither_strength_field)
        return self.dither_group

    def _build_edge_group(self) -> QGroupBox:
        self.edge_group, form = self._register_group("edge")
        self.edge_strength_field = SliderField(0.0, 3.0, 0.05, 1.4)
        form.addRow("Сила", self.edge_strength_field)
        self.edge_threshold_field = SliderField(0.01, 1.0, 0.01, 0.12)
        form.addRow("Порог", self.edge_threshold_field)
        return self.edge_group

    @staticmethod
    def _make_form(group: QGroupBox) -> QFormLayout:
        layout = QFormLayout(group)
        layout.setContentsMargins(9, 14, 9, 9)
        layout.setHorizontalSpacing(9)
        layout.setVerticalSpacing(9)
        layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return layout

    def _connect_signals(self) -> None:
        self.preset_combo.currentIndexChanged.connect(self._preset_selected)
        for combo in (self.algorithm_combo, self.resampling_combo, self.posterize_combo):
            combo.currentIndexChanged.connect(self._on_parameter_changed)
        for field in (
            self.columns_field,
            self.brightness_field,
            self.contrast_field,
            self.gamma_field,
            self.smoothing_field,
            self.local_contrast_field,
            self.sharpness_field,
            self.cutoff_field,
        ):
            field.valueChanged.connect(self._on_parameter_changed)

        self.dither_method_combo.currentIndexChanged.connect(self._dither_parameter_changed)
        self.dither_strength_field.valueChanged.connect(self._dither_parameter_changed)
        self.edge_strength_field.valueChanged.connect(self._edge_parameter_changed)
        self.edge_threshold_field.valueChanged.connect(self._edge_parameter_changed)
        self.charset_preset_combo.currentIndexChanged.connect(self._charset_preset_selected)
        self.charset_edit.textChanged.connect(self._on_charset_changed)
        self.autocontrast_checkbox.toggled.connect(self._on_parameter_changed)
        self.invert_checkbox.toggled.connect(self._on_parameter_changed)
        self.font_preset_combo.currentIndexChanged.connect(self._font_preset_selected)
        self.font_combo.currentFontChanged.connect(self._on_font_changed)
        self.font_size.valueChanged.connect(self._on_font_changed)

    def _initialize_font(self) -> None:
        self.font_combo.setCurrentFont(resolve_font(FONT_PRESETS["monospace"]))
        self._sync_font_preset("monospace")
        self._update_ascii_font()

    def _font_preset_matches(self, key: str | None, family: str) -> bool:
        return (
            key in FONT_PRESETS
            and resolve_font(FONT_PRESETS[key]).family().casefold() == family.casefold()
        )

    def _sync_font_preset(self, preferred_key: str | None = None) -> None:
        family = self.font_combo.currentFont().family()
        if self._font_preset_matches(preferred_key, family):
            key = preferred_key
        elif self._font_preset_matches(self.font_preset_combo.currentData(), family):
            key = self.font_preset_combo.currentData()
        else:
            key = matching_font_preset(family)
        index = self.font_preset_combo.findData(key)
        with QSignalBlocker(self.font_preset_combo):
            self.font_preset_combo.setCurrentIndex(max(0, index))
        if key in FONT_PRESETS:
            preset = FONT_PRESETS[key]
            self.font_preset_combo.setToolTip(
                f"{tr(preset.description)}\n{tr('Используется')}: {family}"
            )
        else:
            self.font_preset_combo.setToolTip(
                tr("Выбрано отдельное установленное семейство шрифта")
            )

    def _font_preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.font_preset_combo.currentData()
        if key not in FONT_PRESETS:
            return
        with QSignalBlocker(self.font_combo):
            self.font_combo.setCurrentFont(resolve_font(FONT_PRESETS[key]))
        self._sync_font_preset(key)
        self._on_font_changed()

    def _on_font_changed(self, *_args: object) -> None:
        self._sync_font_preset()
        self._update_ascii_font()

    def _update_ascii_font(self) -> None:
        self._ascii_font = QFont(self.font_combo.currentFont())
        self._ascii_font.setPointSize(self.font_size.value())
        self.font_notice_label.setVisible(not QFontInfo(self._ascii_font).fixedPitch())
        self.asciiFontChanged.emit()

    def _on_parameter_changed(self, *_args: object) -> None:
        if self._loading_controls:
            return
        self._mark_custom_preset()
        self._update_dynamic_enabled()
        self.settingsChanged.emit()

    def _detail_parameter_changed(self, algorithm: Algorithm) -> None:
        if self._loading_controls:
            return
        with QSignalBlocker(self.algorithm_combo):
            self._select_data(self.algorithm_combo, algorithm.value)
        self._on_parameter_changed()

    def _dither_parameter_changed(self, *_args: object) -> None:
        self._detail_parameter_changed(Algorithm.DITHERED)

    def _edge_parameter_changed(self, *_args: object) -> None:
        self._detail_parameter_changed(Algorithm.STRUCTURAL)

    def _sync_charset_preset(self) -> None:
        key = charset_preset_key(self.charset_edit.text())
        index = self.charset_preset_combo.findData(key)
        with QSignalBlocker(self.charset_preset_combo):
            self.charset_preset_combo.setCurrentIndex(max(0, index))

    def _on_charset_changed(self) -> None:
        self._sync_charset_preset()
        self._on_parameter_changed()

    def _charset_preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.charset_preset_combo.currentData()
        if key in CHARSET_PRESETS:
            self.charset_edit.setText(CHARSET_PRESETS[key][1])

    def _mark_custom_preset(self) -> None:
        with QSignalBlocker(self.preset_combo):
            self.preset_combo.setCurrentIndex(0)

    def _update_dynamic_enabled(self) -> None:
        self.cutoff_field.setEnabled(self.autocontrast_checkbox.isChecked())

    def _preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.preset_combo.currentData()
        if key in RENDER_PRESETS:
            self.apply_settings(RENDER_PRESETS[key][1], key)

    @staticmethod
    def _select_data(combo: QComboBox, value: object) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _form_label(self, form: str, field: QWidget, text: str) -> None:
        label = self.forms[form].labelForField(field)
        if label is not None:
            label.setText(tr(text))

    def retranslate(self) -> None:
        self.groups["mode"].setTitle(tr("Режим"))
        self.groups["format"].setTitle(tr("Символы и шрифт"))
        self.groups["tone"].setTitle(tr("Тон и детализация"))
        self.dither_group.setTitle(tr("Дизеринг"))
        self.edge_group.setTitle(tr("Контуры"))
        self.reset_button.setText(tr("Сбросить к универсальному режиму"))

        self.preset_combo.setItemText(0, tr("Пользовательский"))
        for index, (title, _) in enumerate(RENDER_PRESETS.values(), start=1):
            self.preset_combo.setItemText(index, tr(title))
        for index, text in enumerate(("Классический", "Дизеринг", "Контуры")):
            self.algorithm_combo.setItemText(index, tr(text))
        for index, text in enumerate(
            ("Area — усреднение", "Lanczos — гладкий", "Nearest — пиксели")
        ):
            self.resampling_combo.setItemText(index, tr(text))
        self.font_preset_combo.setItemText(0, tr("Пользовательский"))
        for index, preset in enumerate(FONT_PRESETS.values(), start=1):
            self.font_preset_combo.setItemText(index, tr(preset.title))
        self.charset_preset_combo.setItemText(0, tr("Пользовательский"))
        for index, (title, _) in enumerate(CHARSET_PRESETS.values(), start=1):
            self.charset_preset_combo.setItemText(index, tr(title))
        self.posterize_combo.setItemText(0, tr("Выкл"))

        self._form_label("mode", self.preset_combo, "Предустановка")
        self._form_label("mode", self.algorithm_combo, "Алгоритм")
        self._form_label("mode", self.resampling_combo, "Семплинг")
        self._form_label("format", self.columns_field, "Ширина")
        self._form_label("format", self.font_preset_combo, "Пресет шрифта")
        self._form_label("format", self.font_combo, "Шрифт")
        self._form_label("format", self.font_size, "Размер")
        self._form_label("format", self.charset_preset_combo, "Набор")
        self._form_label("format", self.charset_edit, "Символы")
        self._form_label("tone", self.brightness_field, "Яркость")
        self._form_label("tone", self.contrast_field, "Контраст")
        self._form_label("tone", self.gamma_field, "Гамма")
        self._form_label("tone", self.smoothing_field, "Сглаживание")
        self._form_label("tone", self.local_contrast_field, "Лок. контраст")
        self._form_label("tone", self.sharpness_field, "Детализация")
        self._form_label("tone", self.posterize_combo, "Постеризация")
        self._form_label("tone", self.cutoff_field, "Отсечение")
        self._form_label("dither", self.dither_method_combo, "Метод")
        self._form_label("dither", self.dither_strength_field, "Сила")
        self._form_label("edge", self.edge_strength_field, "Сила")
        self._form_label("edge", self.edge_threshold_field, "Порог")

        self.grid_checkbox.setText(tr("Показывать сетку на оригинале"))
        self.autocontrast_checkbox.setText(tr("Автоконтраст"))
        self.invert_checkbox.setText(tr("Инвертировать яркость"))
        self.font_notice_label.setText(
            tr("Пропорциональный шрифт: колонки могут быть неровными, сетка приблизительна.")
        )
        self.font_notice_label.setAccessibleName(tr("Предупреждение о шрифте"))
        self.font_preset_combo.setAccessibleName(tr("Пресет шрифта"))
        self.font_combo.setToolTip(tr("Можно выбрать любой установленный шрифт"))
        self.font_combo.setAccessibleName(tr("Семейство шрифта"))
        self.charset_preset_combo.setToolTip(
            tr("Готовый набор символов, упорядоченный от тёмного к светлому")
        )
        self.charset_preset_combo.setAccessibleName(tr("Набор символов"))
        self.charset_edit.setToolTip(tr("Символы от тёмного к светлому"))
        self.charset_edit.setAccessibleName(tr("Строка символов"))
        self.smoothing_field.setToolTip(
            tr("Билатеральный фильтр: подавляет шум и мелкую текстуру, сохраняя края")
        )
        self.local_contrast_field.setToolTip(
            tr("CLAHE: локально повышает контраст и проявляет детали в тенях")
        )
        self.posterize_combo.setToolTip(
            tr("Число уровней яркости: меньше уровней — проще формы и ровнее заливки")
        )
        self.posterize_combo.setAccessibleName(tr("Постеризация"))
        self.dither_group.setToolTip(
            tr("Изменение параметра автоматически выбирает алгоритм «Дизеринг»")
        )
        self.edge_group.setToolTip(
            tr("Изменение параметра автоматически выбирает алгоритм «Контуры»")
        )
        self._sync_font_preset()

    def apply_settings(self, settings: RenderSettings, preset_key: str | None) -> None:
        self._loading_controls = True
        try:
            index = self.preset_combo.findData(preset_key)
            self.preset_combo.setCurrentIndex(max(0, index))
            self._select_data(self.algorithm_combo, settings.algorithm.value)
            self._select_data(self.resampling_combo, settings.resampling.value)
            self._select_data(self.dither_method_combo, settings.dither_method.value)
            self._select_data(self.posterize_combo, settings.posterize_levels)
            self.columns_field.set_value(settings.columns)
            self.charset_edit.setText(settings.charset)
            self.brightness_field.set_value(settings.brightness)
            self.contrast_field.set_value(settings.contrast)
            self.gamma_field.set_value(settings.gamma)
            self.smoothing_field.set_value(settings.smoothing)
            self.local_contrast_field.set_value(settings.local_contrast)
            self.sharpness_field.set_value(settings.sharpness)
            self.autocontrast_checkbox.setChecked(settings.autocontrast)
            self.cutoff_field.set_value(settings.cutoff)
            self.invert_checkbox.setChecked(settings.invert)
            self.dither_strength_field.set_value(settings.dither_strength)
            self.edge_strength_field.set_value(settings.edge_strength)
            self.edge_threshold_field.set_value(settings.edge_threshold)
        finally:
            self._loading_controls = False
        self._update_dynamic_enabled()
        self.settingsChanged.emit()

    def reset_settings(self) -> None:
        self.apply_settings(RENDER_PRESETS["universal"][1], "universal")

    def apply_font_preferences(self, family: str, preset_key: str | None, size: int) -> None:
        with QSignalBlocker(self.font_combo), QSignalBlocker(self.font_size):
            if family:
                self.font_combo.setCurrentFont(QFont(family))
            self.font_size.setValue(size)
        self._sync_font_preset(preset_key)
        self._update_ascii_font()

    def settings(self) -> RenderSettings:
        return RenderSettings(
            columns=int(self.columns_field.value()),
            algorithm=Algorithm(self.algorithm_combo.currentData()),
            resampling=Resampling(self.resampling_combo.currentData()),
            dither_method=DitherMethod(self.dither_method_combo.currentData()),
            charset=self.charset_edit.text(),
            brightness=self.brightness_field.value(),
            contrast=self.contrast_field.value(),
            gamma=self.gamma_field.value(),
            smoothing=self.smoothing_field.value(),
            local_contrast=self.local_contrast_field.value(),
            sharpness=self.sharpness_field.value(),
            posterize_levels=int(self.posterize_combo.currentData()),
            autocontrast=self.autocontrast_checkbox.isChecked(),
            cutoff=self.cutoff_field.value(),
            invert=self.invert_checkbox.isChecked(),
            dither_strength=self.dither_strength_field.value(),
            edge_strength=self.edge_strength_field.value(),
            edge_threshold=self.edge_threshold_field.value(),
        )

    def ascii_font(self) -> QFont:
        return QFont(self._ascii_font)

    @property
    def font_family(self) -> str:
        return self._ascii_font.family()

    @property
    def font_preset_key(self) -> str | None:
        return self.font_preset_combo.currentData()

    @property
    def font_size_value(self) -> int:
        return self.font_size.value()

    def cell_aspect(self) -> float:
        metrics = QFontMetrics(self._ascii_font)
        if QFontInfo(self._ascii_font).fixedPitch():
            character_width = metrics.horizontalAdvance("M")
        else:
            character_width = max(1, metrics.averageCharWidth())
        return character_width / max(1, metrics.lineSpacing())
