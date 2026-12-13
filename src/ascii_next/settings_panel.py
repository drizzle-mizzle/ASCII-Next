from __future__ import annotations

from dataclasses import replace
from typing import NamedTuple

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase, QFontInfo, QFontMetrics
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .charsets import CHARSET_PRESETS, charset_preset_key
from .controls import ScrollWheelGuard, SliderField, enable_combo_hover
from .editor_settings import EditorSettings
from .fonts import FONT_PRESETS, matching_font_preset, normalize_font_preset, resolve_font
from .i18n import tr
from .icons import reset_icon
from .models import Algorithm, DitherMethod, RenderSettings, Resampling
from .preset_store import PresetStore
from .presets import RENDER_PRESETS
from .setting_specs import DEFAULT_FONT_PRESET, FONT_SIZE, POSTERIZE_LEVELS

_TRANSLATION_ROLE = Qt.ItemDataRole.UserRole + 1


class FieldBinding(NamedTuple):
    widget: QWidget
    reset_button: QToolButton | None
    label: QLabel | None
    title: str


class SettingsPanel(QWidget):
    settingsChanged = Signal()
    asciiFontChanged = Signal()

    def __init__(self, presets: PresetStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._presets = presets
        self._loading_controls = False
        self._base_key: str | None = "universal"
        self._base = EditorSettings()
        self._ascii_font = QFont()
        self.groups: dict[str, QGroupBox] = {}
        self.forms: dict[str, QFormLayout] = {}
        self._fields: dict[str, FieldBinding] = {}
        self._wheel_guard = ScrollWheelGuard(self)
        self._build_interface()
        self._defaults = EditorSettings(
            charset_preset=charset_preset_key(RenderSettings().charset),
            font_family=resolve_font(FONT_PRESETS[DEFAULT_FONT_PRESET]).family(),
        )
        self.retranslate()
        self.apply_editor_settings(self._defaults, "universal")

    def _build_interface(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.preset_combo = self._combo()
        self.preset_combo.currentIndexChanged.connect(self._preset_selected)
        layout.addWidget(self.preset_combo)
        bar = QHBoxLayout()
        self.save_preset_button = QPushButton()
        self.save_preset_button.clicked.connect(self._save_preset)
        self.save_preset_button.setEnabled(not self._presets.read_only)
        self.delete_preset_button = QPushButton()
        self.delete_preset_button.clicked.connect(self._delete_preset)
        bar.addWidget(self.save_preset_button)
        bar.addWidget(self.delete_preset_button)
        layout.addLayout(bar)

        self._group(layout, "mode")
        self.algorithm_combo = self._add(
            "mode",
            "algorithm",
            "Алгоритм",
            self._combo(
                {
                    Algorithm.CLASSIC.value: "Классический",
                    Algorithm.DITHERED.value: "Дизеринг",
                    Algorithm.STRUCTURAL.value: "Контуры",
                }
            ),
        )
        self.resampling_combo = self._add(
            "mode",
            "resampling",
            "Метод масштабирования",
            self._combo(
                {
                    Resampling.AREA.value: "Area — усреднение",
                    Resampling.LANCZOS.value: "Lanczos — гладкий",
                    Resampling.NEAREST.value: "Nearest — пиксели",
                }
            ),
        )

        self._group(layout, "format")
        self.columns_field = self._slider("format", "columns", "Столбцы")
        self.font_preset_combo = self._add(
            "format",
            "font_preset",
            "Пресет шрифта",
            self._combo(
                {
                    None: "Пользовательский",
                    **{key: preset.title for key, preset in FONT_PRESETS.items()},
                }
            ),
        )
        font_combo = QFontComboBox()
        enable_combo_hover(font_combo)
        font_combo.setFontFilters(QFontComboBox.FontFilter.AllFonts)
        font_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        font_combo.setMinimumContentsLength(8)
        self.font_combo = self._add("format", "font_family", "Шрифт", font_combo)
        font_size = QSpinBox()
        font_size.setRange(FONT_SIZE.minimum, FONT_SIZE.maximum)
        font_size.setSingleStep(FONT_SIZE.step)
        font_size.setSuffix(FONT_SIZE.suffix)
        self.font_size = self._add("format", "font_size", "Размер шрифта", font_size)
        self.font_notice_label = QLabel()
        self.font_notice_label.setObjectName("fontNoticeLabel")
        self.font_notice_label.setWordWrap(True)
        self.font_notice_label.hide()
        self.forms["format"].addRow(self.font_notice_label)

        self.charset_preset_combo = self._add(
            "format",
            "charset_preset",
            "Набор символов",
            self._combo(
                {
                    None: "Пользовательский",
                    **{key: title for key, (title, _) in CHARSET_PRESETS.items()},
                }
            ),
        )
        charset_edit = QLineEdit()
        charset_edit.setClearButtonEnabled(True)
        self.charset_edit = self._add("format", "charset", "Пользовательский набор", charset_edit)
        self.grid_checkbox = self._add(
            "format", "grid_visible", "Показывать сетку на оригинале", QCheckBox()
        )

        self._group(layout, "tone")
        self.brightness_field = self._slider("tone", "brightness", "Яркость")
        self.contrast_field = self._slider("tone", "contrast", "Контраст")
        self.gamma_field = self._slider("tone", "gamma", "Гамма")
        self.smoothing_field = self._slider("tone", "smoothing", "Сглаживание")
        self.local_contrast_field = self._slider("tone", "local_contrast", "Локальный контраст")
        self.sharpness_field = self._slider("tone", "sharpness", "Резкость")
        self.posterize_combo = self._add(
            "tone",
            "posterize_levels",
            "Постеризация",
            self._combo({value: str(value) if value else "Выкл" for value in POSTERIZE_LEVELS}),
        )
        self.autocontrast_checkbox = self._add("tone", "autocontrast", "Автоконтраст", QCheckBox())
        self.cutoff_field = self._slider("tone", "cutoff", "Отсечение гистограммы")
        self.invert_checkbox = self._add("tone", "invert", "Инвертировать яркость", QCheckBox())

        self.dither_group = self._group(layout, "dither")
        self.dither_method_combo = self._add(
            "dither",
            "dither_method",
            "Метод",
            self._combo(
                {
                    DitherMethod.FLOYD_STEINBERG.value: "Floyd–Steinberg",
                    DitherMethod.ORDERED.value: "Bayer 8×8",
                }
            ),
        )
        self.dither_strength_field = self._slider("dither", "dither_strength", "Интенсивность")
        self.edge_group = self._group(layout, "edge")
        self.edge_strength_field = self._slider("edge", "edge_strength", "Интенсивность")
        self.edge_threshold_field = self._slider("edge", "edge_threshold", "Порог")

        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self.reset_settings)
        layout.addWidget(self.reset_button)

    def _group(self, layout: QVBoxLayout, key: str) -> QGroupBox:
        group = QGroupBox()
        form = QFormLayout(group)
        form.setContentsMargins(7, 12, 7, 7)
        form.setHorizontalSpacing(6)
        form.setVerticalSpacing(7)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.groups[key], self.forms[key] = group, form
        layout.addWidget(group)
        return group

    @staticmethod
    def _combo(options: dict | None = None) -> QComboBox:
        combo = QComboBox()
        enable_combo_hover(combo)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(7)
        for key, title in (options or {}).items():
            combo.addItem(title, key)
            combo.setItemData(combo.count() - 1, title, _TRANSLATION_ROLE)
        return combo

    def _slider(self, group: str, key: str, title: str) -> SliderField:
        return self._add(group, key, title, SliderField.for_setting(key))

    def _add(self, group: str, key: str, title: str, widget: QWidget) -> QWidget:
        if isinstance(widget, QCheckBox):
            self.forms[group].addRow(widget)
            self._fields[key] = FieldBinding(widget, None, None, title)
            widget.toggled.connect(lambda: self._field_changed(key))
            return widget
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        button = QToolButton()
        button.setObjectName("resetSettingButton")
        button.setIconSize(QSize(18, 18))
        button.setFixedSize(26, 26)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.clicked.connect(lambda: self._reset_field(key))
        layout.addWidget(widget, 1)
        layout.addWidget(button)
        label = QLabel(title)
        label.setWordWrap(True)
        label.setBuddy(widget.spin_box if isinstance(widget, SliderField) else widget)
        self.forms[group].addRow(label, row)
        if isinstance(widget, QFontComboBox):
            signal = widget.currentFontChanged
        elif isinstance(widget, QComboBox):
            signal = widget.currentIndexChanged
        elif isinstance(widget, QLineEdit):
            signal = widget.textChanged
        else:
            signal = widget.valueChanged
        self._fields[key] = FieldBinding(widget, button, label, title)
        signal.connect(lambda *args: self._field_changed(key))
        return widget

    def apply_theme(self) -> None:
        icon = reset_icon()
        for field in self._fields.values():
            if field.reset_button is not None:
                field.reset_button.setIcon(icon)

    def _value(self, key: str):
        widget = self._fields[key].widget
        if isinstance(widget, QFontComboBox):
            return widget.currentFont().family()
        if isinstance(widget, QComboBox):
            return widget.currentData()
        if isinstance(widget, QCheckBox):
            return widget.isChecked()
        if isinstance(widget, QLineEdit):
            return widget.text()
        if key == "columns":
            return int(widget.value())
        return widget.value()

    def _set_value(self, key: str, value) -> None:
        widget = self._fields[key].widget
        if isinstance(widget, QFontComboBox):
            widget.setCurrentFont(QFont(value))
        elif isinstance(widget, QComboBox):
            index = widget.findData(value)
            if index >= 0:
                widget.setCurrentIndex(index)
        elif isinstance(widget, QCheckBox):
            widget.setChecked(value)
        elif isinstance(widget, QLineEdit):
            widget.setText(value)
        elif isinstance(widget, SliderField):
            widget.set_value(value)
        else:
            widget.setValue(value)

    def _field_changed(self, key: str) -> None:
        if self._loading_controls:
            return
        self._loading_controls = True
        try:
            if key == "charset_preset":
                preset = self._value(key)
                if preset in CHARSET_PRESETS:
                    self._set_value("charset", CHARSET_PRESETS[preset][1])
            elif key == "charset":
                self._set_value("charset_preset", charset_preset_key(self.charset_edit.text()))
            elif key == "font_preset":
                preset = self._value(key)
                if preset in FONT_PRESETS:
                    self._set_value("font_family", resolve_font(FONT_PRESETS[preset]).family())
            elif key == "font_family":
                family = self._value(key)
                current = self._value("font_preset")
                if (
                    current is None
                    or resolve_font(FONT_PRESETS[current]).family().casefold() != family.casefold()
                ):
                    self._set_value("font_preset", matching_font_preset(family))
            elif key.startswith("dither_"):
                self._set_value("algorithm", Algorithm.DITHERED.value)
            elif key.startswith("edge_"):
                self._set_value("algorithm", Algorithm.STRUCTURAL.value)
        finally:
            self._loading_controls = False
        self._controls_updated(render=key != "grid_visible")

    def _controls_updated(self, *, render: bool = True) -> None:
        previous_font = self._ascii_font
        self._ascii_font = QFont(self.font_combo.currentFont())
        self._ascii_font.setPointSize(self.font_size.value())
        self.font_notice_label.setVisible(not QFontInfo(self._ascii_font).fixedPitch())
        self._update_font_tooltip()
        self.cutoff_field.setEnabled(self.autocontrast_checkbox.isChecked())
        self._update_reset_buttons()
        self._update_preset_label()
        if previous_font != self._ascii_font:
            self.asciiFontChanged.emit()
        if render:
            self.settingsChanged.emit()

    def _update_reset_buttons(self) -> None:
        base = self._base_values()
        for key, (widget, button, label, title) in self._fields.items():
            if button is None:
                widget.setText(tr(title))
                continue
            value = base[key]
            name = self._field_title(key, title)
            reset = tr("Сбросить: {setting}", setting=name)
            button.setAccessibleName(reset)
            display = self._reset_value_text(widget, value)
            button.setToolTip(f"{reset} — {display}" if display else reset)
            button.setEnabled(self._value(key) != value)
            if label is not None:
                label.setText(tr(title))

    def _field_title(self, key: str, title: str) -> str:
        if key == "edge_strength":
            return tr("Интенсивность контуров")
        if key == "dither_strength":
            return tr("Интенсивность дизеринга")
        return tr(title)

    def _update_font_tooltip(self) -> None:
        key = self._value("font_preset")
        if key in FONT_PRESETS:
            self.font_preset_combo.setToolTip(
                f"{tr(FONT_PRESETS[key].description)}\n{tr('Используется')}: {self._value('font_family')}"
            )
        else:
            self.font_preset_combo.setToolTip(
                tr("Выбрано отдельное установленное семейство шрифта")
            )

    @staticmethod
    def _reset_value_text(widget: QWidget, value) -> str:
        if isinstance(widget, QComboBox) and not isinstance(widget, QFontComboBox):
            index = widget.findData(value)
            return widget.itemText(index) if index >= 0 else ""
        if isinstance(value, bool):
            return tr("Вкл") if value else tr("Выкл")
        if isinstance(value, str) and len(value) > 40:
            return f"{value[:38]}…"
        return str(value) if value is not None else ""

    def _base_values(self) -> dict:
        base = self._base.to_dict()
        return {**base, **base["render"]}

    def _reset_field(self, key: str) -> None:
        base = self._base_values()
        self._loading_controls = True
        try:
            self._set_value(key, base[key])
            if key in {"charset", "charset_preset"}:
                self._set_value("charset", base["charset"])
                self._set_value("charset_preset", base["charset_preset"])
            elif key in {"font_family", "font_preset"}:
                self._set_value("font_family", base["font_family"])
                self._set_value("font_preset", base["font_preset"])
        finally:
            self._loading_controls = False
        self._controls_updated(render=key != "grid_visible")

    @property
    def preset_key(self) -> str | None:
        return self._base_key

    def _preset_snapshot(self, key: str | None) -> EditorSettings:
        if key in RENDER_PRESETS:
            render = RENDER_PRESETS[key][1]
            return replace(
                self._defaults, render=render, charset_preset=charset_preset_key(render.charset)
            )
        if key in self._presets.entries:
            return self._presets.entries[key][1]
        return self._defaults

    def _preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.preset_combo.currentData()
        if key is None:
            self._base_key = None
            self._base = self._defaults
            self._update_reset_buttons()
            self._update_preset_label()
        else:
            self.apply_editor_settings(self._preset_snapshot(key), key)

    def _refresh_preset_choices(self) -> None:
        with QSignalBlocker(self.preset_combo):
            self.preset_combo.clear()
            self.preset_combo.addItem(tr("Пользовательский"), None)
            for key, (title, _) in RENDER_PRESETS.items():
                self.preset_combo.addItem(tr(title), key)
            for key, (name, _) in sorted(self._presets.entries.items()):
                self.preset_combo.addItem(name, key)
            self._update_preset_label()

    def _update_preset_label(self) -> None:
        with QSignalBlocker(self.preset_combo):
            for index in range(1, self.preset_combo.count()):
                key = self.preset_combo.itemData(index)
                name = (
                    tr(RENDER_PRESETS[key][0])
                    if key in RENDER_PRESETS
                    else self._presets.entries[key][0]
                )
                if key == self._base_key and self.editor_settings() != self._base:
                    name += " *"
                self.preset_combo.setItemText(index, name)
            self.preset_combo.setCurrentIndex(max(0, self.preset_combo.findData(self._base_key)))
        self.delete_preset_button.setEnabled(self._base_key in self._presets.entries)

    def _save_preset(self) -> None:
        current = self._presets.entries.get(self._base_key)
        name, accepted = QInputDialog.getText(
            self, tr("Сохранить пресет"), tr("Имя пресета"), text=current[0] if current else ""
        )
        if not accepted:
            return
        try:
            name = self._presets.normalize_name(name)
            existing = self._presets.entries.get(self._presets.key(name))
            if existing and not self._confirm(
                tr("Заменить пресет"), tr("Заменить пресет «{name}»?", name=existing[0])
            ):
                return
            settings = self.editor_settings()
            self._base_key = self._presets.save(name, settings, overwrite=existing is not None)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr("Пресеты"), str(error))
            return
        self._base = settings
        self._refresh_preset_choices()
        self._update_reset_buttons()

    def _delete_preset(self) -> None:
        key = self._base_key
        current = self._presets.entries.get(key)
        if current is None or not self._confirm(
            tr("Удалить пресет"), tr("Удалить пресет «{name}»?", name=current[0])
        ):
            return
        try:
            self._presets.delete(key)
        except OSError as error:
            QMessageBox.warning(self, tr("Пресеты"), str(error))
            return
        self._base_key = None
        self._base = self._defaults
        self._refresh_preset_choices()
        self._update_reset_buttons()

    def _confirm(self, title: str, message: str) -> bool:
        buttons = QMessageBox.StandardButton
        return (
            QMessageBox.question(self, title, message, buttons.Yes | buttons.No, buttons.No)
            == buttons.Yes
        )

    def retranslate(self) -> None:
        titles = {
            "mode": tr("Режим"),
            "format": tr("Символы и шрифт"),
            "tone": tr("Тон и детализация"),
            "dither": tr("Дизеринг"),
            "edge": tr("Контуры"),
        }
        for key, group in self.groups.items():
            group.setTitle(titles[key])
        self.reset_button.setText(tr("Сбросить всё"))
        self.reset_button.setToolTip(tr("Вернуть настройки левой панели к значениям по умолчанию."))
        self.preset_combo.setAccessibleName(tr("Пресет"))
        self.save_preset_button.setText(tr("Сохранить как…"))
        self.delete_preset_button.setText(tr("Удалить…"))
        self._refresh_preset_choices()
        for field in self._fields.values():
            widget = field.widget
            if isinstance(widget, QComboBox) and not isinstance(widget, QFontComboBox):
                with QSignalBlocker(widget):
                    for index in range(widget.count()):
                        widget.setItemText(index, tr(widget.itemData(index, _TRANSLATION_ROLE)))
        for key, (widget, _, _, title) in self._fields.items():
            name = self._field_title(key, title)
            widget.setAccessibleName(name)
            if isinstance(widget, SliderField):
                widget.slider.setAccessibleName(name)
                widget.spin_box.setAccessibleName(name)
        self.font_notice_label.setText(
            tr("Пропорциональный шрифт: колонки могут быть неровными, сетка приблизительна.")
        )
        self.font_combo.setToolTip(tr("Можно выбрать любой установленный шрифт"))
        self._update_font_tooltip()
        self.charset_preset_combo.setToolTip(
            tr("Готовый набор символов, упорядоченный от тёмного к светлому")
        )
        self.charset_edit.setToolTip(tr("Символы от тёмного к светлому"))
        self.smoothing_field.setToolTip(
            tr("Билатеральный фильтр: подавляет шум и мелкую текстуру, сохраняя края")
        )
        self.local_contrast_field.setToolTip(
            tr("CLAHE: локально повышает контраст и проявляет детали в тенях")
        )
        self.posterize_combo.setToolTip(
            tr("Число уровней яркости: меньше уровней — проще формы и ровнее заливки")
        )
        self.dither_group.setToolTip(
            tr("Изменение параметра автоматически выбирает алгоритм «Дизеринг»")
        )
        self.edge_group.setToolTip(
            tr("Изменение параметра автоматически выбирает алгоритм «Контуры»")
        )
        self._update_reset_buttons()

    def _apply_render(self, settings: RenderSettings) -> None:
        for key, value in settings.to_dict().items():
            self._set_value(key, value)

    def apply_settings(self, settings: RenderSettings, preset_key: str | None) -> None:
        self.apply_editor_settings(
            replace(
                self.editor_settings(),
                render=settings,
                charset_preset=charset_preset_key(settings.charset),
            ),
            preset_key,
        )

    def apply_editor_settings(
        self, settings: EditorSettings, preset_key: str | None, *, restore: bool = False
    ) -> None:
        self._loading_controls = True
        try:
            self._apply_render(settings.render)
            self._set_value("charset_preset", settings.charset_preset)
            self._apply_font(settings.font_family, settings.font_preset, settings.font_size)
            self._set_value("grid_visible", settings.grid_visible)
        finally:
            self._loading_controls = False
        self._base_key = (
            preset_key
            if preset_key in RENDER_PRESETS or preset_key in self._presets.entries
            else None
        )
        if self._base_key is None:
            self._base = self._defaults
        elif restore:
            self._base = self._preset_snapshot(self._base_key)
        else:
            self._base = self.editor_settings()
        self._controls_updated()

    def reset_settings(self) -> None:
        self.apply_editor_settings(self._defaults, "universal")

    def _apply_font(self, family: str, preset_key: str | None, size: int) -> None:
        key = normalize_font_preset(preset_key)
        if not family or (
            key in FONT_PRESETS
            and family.casefold() not in {name.casefold() for name in QFontDatabase.families()}
        ):
            key = key if key in FONT_PRESETS else DEFAULT_FONT_PRESET
            family = resolve_font(FONT_PRESETS[key]).family()
        self._set_value("font_family", family)
        self.font_combo.lineEdit().setCursorPosition(0)
        self._set_value("font_preset", key if key in FONT_PRESETS else None)
        self._set_value("font_size", size if FONT_SIZE.contains(size) else FONT_SIZE.default)

    def settings(self) -> RenderSettings:
        values = {key: self._value(key) for key in RenderSettings.__dataclass_fields__}
        values["algorithm"] = Algorithm(values["algorithm"])
        values["resampling"] = Resampling(values["resampling"])
        values["dither_method"] = DitherMethod(values["dither_method"])
        return RenderSettings(**values)

    def editor_settings(self) -> EditorSettings:
        return EditorSettings(
            self.settings(),
            self._value("charset_preset"),
            self._value("font_family"),
            self._value("font_preset"),
            self.font_size.value(),
            self.grid_checkbox.isChecked(),
        )

    def ascii_font(self) -> QFont:
        return QFont(self._ascii_font)

    @property
    def font_family(self) -> str:
        return self._ascii_font.family()

    @property
    def font_preset_key(self) -> str | None:
        return self._value("font_preset")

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
