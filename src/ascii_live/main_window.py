from __future__ import annotations

import json
from importlib.resources import as_file, files
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QByteArray, QRectF, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QFontInfo,
    QGuiApplication,
    QIcon,
    QImage,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStyle,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .charsets import CHARSET_PRESETS, charset_preset_key
from .controls import SliderField
from .engine import calculate_grid
from .exporters import export_png, export_text
from .fonts import FONT_PRESETS, matching_font_preset, resolve_font
from .icons import crop_icon
from .image_io import load_image
from .image_view import ImageView
from .models import (
    Algorithm,
    DitherMethod,
    RenderResult,
    RenderSettings,
    Resampling,
)
from .presets import PRESETS
from .workers import RenderController


_IMAGE_FILTER = (
    "Изображения (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.gif);;"
    "Все файлы (*)"
)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._image: Image.Image | None = None
        self._source_path: Path | None = None
        self._result: RenderResult | None = None
        self._loading_controls = False
        self._last_directory = str(Path.home())
        self._qsettings = QSettings()

        self.setWindowTitle("ASCII Live")
        resource = files("ascii_live").joinpath("assets/icon.png")
        with as_file(resource) as icon_path:
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setMinimumSize(900, 650)
        self.resize(1320, 900)
        self.setAcceptDrops(True)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(70)
        self._render_timer.timeout.connect(self._request_render)

        self._render_controller = RenderController(self)
        self._render_controller.resultReady.connect(self._on_result)
        self._render_controller.renderingError.connect(self._on_render_error)
        self._render_controller.busyChanged.connect(self._on_busy_changed)

        self._create_actions()
        self._build_interface()
        self._initialize_font()
        self._connect_signals()
        self._apply_settings(PRESETS["universal"][1], "universal")
        self._restore_state()
        self._update_dynamic_enabled()
        self._update_export_actions()

        # Start with a ready-to-use example without changing the user's last folder.
        saved_directory = self._last_directory
        try:
            resource = files("ascii_live").joinpath("assets/default_landscape.png")
            with as_file(resource) as default_path:
                self.load_path(default_path)
        except OSError as error:
            self.statusBar().showMessage(f"Демонстрация недоступна: {error}")
        self._last_directory = saved_directory
        if self._image is not None:
            self.file_label.setText("Встроенный пейзаж с луной")
            self.file_label.setToolTip("Откройте или перетащите своё изображение")
            self.setWindowTitle("Пейзаж с луной — ASCII Live")

    def _create_actions(self) -> None:
        self.open_action = QAction("Открыть…", self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
        )
        self.open_action.triggered.connect(self.open_file)

        self.export_text_action = QAction("Экспорт TXT", self)
        self.export_text_action.setShortcut("Ctrl+S")
        self.export_text_action.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton)
        )
        self.export_text_action.triggered.connect(self.save_text)

        self.export_png_action = QAction("Экспорт PNG", self)
        self.export_png_action.setShortcut("Ctrl+Shift+S")
        self.export_png_action.triggered.connect(self.save_png)

        self.copy_action = QAction("Копировать ASCII", self)
        self.copy_action.setShortcut("Ctrl+Shift+C")
        self.copy_action.triggered.connect(self.copy_ascii)

        toolbar = QToolBar("Основные действия")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(toolbar)
        toolbar.addAction(self.open_action)
        toolbar.addSeparator()
        toolbar.addAction(self.export_text_action)
        toolbar.addAction(self.export_png_action)
        toolbar.addAction(self.copy_action)

    def _build_interface(self) -> None:
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.setCentralWidget(self.main_splitter)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_scroll.setMinimumWidth(315)
        left_scroll.setMaximumWidth(470)

        left_panel = QWidget()
        left_panel.setObjectName("leftPanel")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(12, 12, 12, 12)
        left_layout.setSpacing(10)
        left_scroll.setWidget(left_panel)
        self.main_splitter.addWidget(left_scroll)

        drop_zone = QFrame()
        drop_zone.setObjectName("dropZone")
        drop_layout = QVBoxLayout(drop_zone)
        drop_label = QLabel("Перетащите изображение сюда")
        drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_label.setWordWrap(True)
        drop_layout.addWidget(drop_label)
        self.open_button = QPushButton("Выбрать файл…")
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_file)
        drop_layout.addWidget(self.open_button)
        self.file_label = QLabel("PNG, JPEG, WebP, BMP, TIFF или GIF")
        self.file_label.setObjectName("mutedLabel")
        self.file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.file_label.setWordWrap(True)
        drop_layout.addWidget(self.file_label)
        left_layout.addWidget(drop_zone)

        mode_group = QGroupBox("Режим")
        mode_form = self._make_form(mode_group)
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("Пользовательский", None)
        for key, (title, _) in PRESETS.items():
            self.preset_combo.addItem(title, key)
        mode_form.addRow("Предустановка", self.preset_combo)

        self.algorithm_combo = QComboBox()
        self.algorithm_combo.addItem("Классический", Algorithm.CLASSIC.value)
        self.algorithm_combo.addItem("Дизеринг", Algorithm.DITHERED.value)
        self.algorithm_combo.addItem("Контуры", Algorithm.STRUCTURAL.value)
        mode_form.addRow("Алгоритм", self.algorithm_combo)

        self.resampling_combo = QComboBox()
        self.resampling_combo.addItem("Area — усреднение", Resampling.AREA.value)
        self.resampling_combo.addItem("Lanczos — гладкий", Resampling.LANCZOS.value)
        self.resampling_combo.addItem("Nearest — пиксели", Resampling.NEAREST.value)
        mode_form.addRow("Семплинг", self.resampling_combo)
        left_layout.addWidget(mode_group)

        format_group = QGroupBox("Символы и шрифт")
        format_form = self._make_form(format_group)
        self.columns_field = SliderField(
            20, 400, 5, 120, decimals=0, scale=1.0
        )
        format_form.addRow("Ширина", self.columns_field)

        self.font_preset_combo = QComboBox()
        self.font_preset_combo.addItem("Пользовательский", None)
        for key, preset in FONT_PRESETS.items():
            self.font_preset_combo.addItem(preset.title, key)
        self.font_preset_combo.setAccessibleName("Пресет шрифта")
        format_form.addRow("Пресет шрифта", self.font_preset_combo)

        self.font_combo = QFontComboBox()
        self.font_combo.setFontFilters(QFontComboBox.FontFilter.AllFonts)
        self.font_combo.setToolTip("Можно выбрать любой установленный шрифт")
        self.font_combo.setAccessibleName("Семейство шрифта")
        format_form.addRow("Шрифт", self.font_combo)

        self.font_size = QSpinBox()
        self.font_size.setRange(6, 32)
        self.font_size.setValue(11)
        self.font_size.setSuffix(" pt")
        format_form.addRow("Размер", self.font_size)

        self.font_notice_label = QLabel(
            "Пропорциональный шрифт: колонки могут быть неровными, "
            "сетка приблизительна."
        )
        self.font_notice_label.setObjectName("fontNoticeLabel")
        self.font_notice_label.setAccessibleName("Предупреждение о шрифте")
        self.font_notice_label.setWordWrap(True)
        self.font_notice_label.setVisible(False)
        format_form.addRow("", self.font_notice_label)

        self.charset_preset_combo = QComboBox()
        self.charset_preset_combo.addItem("Пользовательский", None)
        for key, (title, _) in CHARSET_PRESETS.items():
            self.charset_preset_combo.addItem(title, key)
        self.charset_preset_combo.setToolTip(
            "Готовый набор символов, упорядоченный от тёмного к светлому"
        )
        self.charset_preset_combo.setAccessibleName("Набор символов")
        format_form.addRow("Набор", self.charset_preset_combo)

        self.charset_edit = QLineEdit()
        self.charset_edit.setClearButtonEnabled(True)
        self.charset_edit.setToolTip("Символы от тёмного к светлому")
        self.charset_edit.setAccessibleName("Строка символов")
        format_form.addRow("Символы", self.charset_edit)

        self.grid_checkbox = QCheckBox("Показывать сетку на оригинале")
        self.grid_checkbox.setChecked(True)
        format_form.addRow("", self.grid_checkbox)
        left_layout.addWidget(format_group)

        tone_group = QGroupBox("Тон и детализация")
        tone_form = self._make_form(tone_group)
        self.brightness_field = SliderField(-1.0, 1.0, 0.05, 0.0)
        tone_form.addRow("Яркость", self.brightness_field)
        self.contrast_field = SliderField(0.2, 3.0, 0.05, 1.1)
        tone_form.addRow("Контраст", self.contrast_field)
        self.gamma_field = SliderField(0.3, 3.0, 0.05, 1.0)
        tone_form.addRow("Гамма", self.gamma_field)
        self.smoothing_field = SliderField(0.0, 1.0, 0.05, 0.0)
        self.smoothing_field.setToolTip(
            "Билатеральный фильтр: подавляет шум и мелкую текстуру, сохраняя края"
        )
        tone_form.addRow("Сглаживание", self.smoothing_field)
        self.local_contrast_field = SliderField(0.0, 1.0, 0.05, 0.0)
        self.local_contrast_field.setToolTip(
            "CLAHE: локально повышает контраст и проявляет детали в тенях"
        )
        tone_form.addRow("Лок. контраст", self.local_contrast_field)
        self.sharpness_field = SliderField(0.0, 2.0, 0.05, 0.2)
        tone_form.addRow("Детализация", self.sharpness_field)
        self.posterize_combo = QComboBox()
        self.posterize_combo.addItem("Выкл", 0)
        for levels in range(2, 17):
            self.posterize_combo.addItem(str(levels), levels)
        self.posterize_combo.setToolTip(
            "Число уровней яркости: меньше уровней — проще формы и ровнее заливки"
        )
        self.posterize_combo.setAccessibleName("Постеризация")
        tone_form.addRow("Постеризация", self.posterize_combo)
        self.autocontrast_checkbox = QCheckBox("Автоконтраст")
        tone_form.addRow("", self.autocontrast_checkbox)
        self.cutoff_field = SliderField(
            0.0, 10.0, 0.5, 1.0, decimals=1, suffix=" %"
        )
        tone_form.addRow("Отсечение", self.cutoff_field)
        self.invert_checkbox = QCheckBox("Инвертировать яркость")
        tone_form.addRow("", self.invert_checkbox)
        left_layout.addWidget(tone_group)

        self.dither_group = QGroupBox("Дизеринг")
        dither_form = self._make_form(self.dither_group)
        self.dither_method_combo = QComboBox()
        self.dither_method_combo.addItem(
            "Floyd–Steinberg", DitherMethod.FLOYD_STEINBERG.value
        )
        self.dither_method_combo.addItem("Bayer 8×8", DitherMethod.ORDERED.value)
        dither_form.addRow("Метод", self.dither_method_combo)
        self.dither_strength_field = SliderField(0.0, 1.5, 0.05, 0.75)
        dither_form.addRow("Сила", self.dither_strength_field)
        left_layout.addWidget(self.dither_group)

        self.edge_group = QGroupBox("Контуры")
        edge_form = self._make_form(self.edge_group)
        self.edge_strength_field = SliderField(0.0, 3.0, 0.05, 1.4)
        edge_form.addRow("Сила", self.edge_strength_field)
        self.edge_threshold_field = SliderField(0.01, 1.0, 0.01, 0.12)
        edge_form.addRow("Порог", self.edge_threshold_field)
        left_layout.addWidget(self.edge_group)

        self.reset_button = QPushButton("Сбросить к универсальному режиму")
        self.reset_button.clicked.connect(self.reset_settings)
        left_layout.addWidget(self.reset_button)
        left_layout.addStretch(1)

        self.right_splitter = QSplitter(Qt.Orientation.Vertical)
        self.right_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(self.right_splitter)
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([350, 970])

        original_panel = QFrame()
        original_panel.setObjectName("previewPanel")
        original_layout = QVBoxLayout(original_panel)
        original_layout.setContentsMargins(5, 4, 5, 5)
        original_header = QHBoxLayout()
        original_title = QLabel("Оригинал")
        original_title.setObjectName("panelTitle")
        original_header.addWidget(original_title)
        self.original_size_label = QLabel("Изображение не загружено")
        self.original_size_label.setObjectName("mutedLabel")
        original_header.addWidget(self.original_size_label)
        original_header.addStretch(1)
        self.processed_checkbox = QCheckBox("Предпросмотр фильтров")
        self.processed_checkbox.setChecked(True)
        self.processed_checkbox.setAccessibleName("Предпросмотр фильтров")
        self.processed_checkbox.setToolTip(
            "Показывать яркость после фильтров поверх оригинала. "
            "Снимите галочку для сравнения с исходником. "
            "ASCII дополнительно рассчитывается на символьной сетке."
        )
        original_header.addWidget(self.processed_checkbox)
        self.crop_button = QToolButton()
        self.crop_button.setObjectName("cropButton")
        self.crop_button.setIcon(crop_icon())
        self.crop_button.setIconSize(QSize(18, 18))
        self.crop_button.setFixedSize(34, 32)
        self.crop_button.setCheckable(True)
        self.crop_button.setEnabled(False)
        self.crop_button.setToolTip("Кадрировать: перетащите рамку или её края")
        self.crop_button.setAccessibleName("Кадрировать изображение")
        original_header.addWidget(self.crop_button)
        fit_button = QPushButton("Вписать")
        fit_button.clicked.connect(self._fit_original)
        original_header.addWidget(fit_button)
        actual_button = QPushButton("1:1")
        actual_button.clicked.connect(self._actual_size_original)
        original_header.addWidget(actual_button)
        original_layout.addLayout(original_header)
        self.image_view = ImageView()
        original_layout.addWidget(self.image_view, 1)
        self.right_splitter.addWidget(original_panel)

        ascii_panel = QFrame()
        ascii_panel.setObjectName("previewPanel")
        ascii_layout = QVBoxLayout(ascii_panel)
        ascii_layout.setContentsMargins(5, 4, 5, 5)
        ascii_header = QHBoxLayout()
        ascii_title = QLabel("ASCII — live")
        ascii_title.setObjectName("panelTitle")
        ascii_header.addWidget(ascii_title)
        self.result_label = QLabel("Ожидание изображения")
        self.result_label.setObjectName("mutedLabel")
        ascii_header.addWidget(self.result_label)
        ascii_header.addStretch(1)
        ascii_layout.addLayout(ascii_header)

        self.ascii_view = QPlainTextEdit()
        self.ascii_view.setReadOnly(True)
        self.ascii_view.setUndoRedoEnabled(False)
        self.ascii_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.ascii_view.setPlaceholderText("Здесь появится ASCII-изображение")
        self.ascii_view.setMinimumHeight(220)
        self.ascii_view.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        ascii_layout.addWidget(self.ascii_view, 1)
        self.right_splitter.addWidget(ascii_panel)
        self.right_splitter.setSizes([420, 430])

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
        for combo in (
            self.algorithm_combo,
            self.resampling_combo,
            self.posterize_combo,
        ):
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

        self.dither_method_combo.currentIndexChanged.connect(
            self._dither_parameter_changed
        )
        self.dither_strength_field.valueChanged.connect(self._dither_parameter_changed)
        self.edge_strength_field.valueChanged.connect(self._edge_parameter_changed)
        self.edge_threshold_field.valueChanged.connect(self._edge_parameter_changed)
        self.dither_group.setToolTip(
            "Изменение параметра автоматически выбирает алгоритм «Дизеринг»"
        )
        self.edge_group.setToolTip(
            "Изменение параметра автоматически выбирает алгоритм «Контуры»"
        )

        self.charset_preset_combo.currentIndexChanged.connect(
            self._charset_preset_selected
        )
        self.charset_edit.textChanged.connect(self._on_charset_changed)
        self.autocontrast_checkbox.toggled.connect(self._on_parameter_changed)
        self.invert_checkbox.toggled.connect(self._on_parameter_changed)
        self.grid_checkbox.toggled.connect(self.image_view.set_grid_visible)
        self.processed_checkbox.toggled.connect(self.image_view.set_processed_visible)
        self.font_preset_combo.currentIndexChanged.connect(self._font_preset_selected)
        self.font_combo.currentFontChanged.connect(self._on_font_changed)
        self.font_size.valueChanged.connect(self._on_font_changed)
        self.crop_button.toggled.connect(self._crop_toggled)
        self.image_view.cropChanged.connect(self._crop_changed)

    def _initialize_font(self) -> None:
        # Signals are connected later, so select the initial family explicitly.
        self.font_combo.setCurrentFont(resolve_font(FONT_PRESETS["monospace"]))
        self._sync_font_preset("monospace")
        self._update_ascii_font()

    def _font_preset_matches(self, key: str | None, family: str) -> bool:
        return (
            key in FONT_PRESETS
            and resolve_font(FONT_PRESETS[key]).family().casefold()
            == family.casefold()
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
        self.font_preset_combo.blockSignals(True)
        self.font_preset_combo.setCurrentIndex(max(0, index))
        self.font_preset_combo.blockSignals(False)
        if key in FONT_PRESETS:
            preset = FONT_PRESETS[key]
            self.font_preset_combo.setToolTip(
                f"{preset.description}\nИспользуется: {family}"
            )
        else:
            self.font_preset_combo.setToolTip(
                "Выбрано отдельное установленное семейство шрифта"
            )

    def _font_preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.font_preset_combo.currentData()
        if key not in FONT_PRESETS:
            return
        # Let QFontComboBox process the change even before its first show.
        self.font_combo.setCurrentFont(resolve_font(FONT_PRESETS[key]))
        self._sync_font_preset(key)
        self._on_font_changed()

    def _on_font_changed(self, *args) -> None:
        self._sync_font_preset()
        self._update_ascii_font()
        self._schedule_render()

    def _update_ascii_font(self) -> None:
        font = QFont(self.font_combo.currentFont())
        font.setPointSize(self.font_size.value())
        self.ascii_view.setFont(font)
        self.font_notice_label.setVisible(not QFontInfo(font).fixedPitch())

    def _on_parameter_changed(self, *args) -> None:
        if self._loading_controls:
            return
        self._mark_custom_preset()
        self._update_dynamic_enabled()
        self._schedule_render()

    def _detail_parameter_changed(self, algorithm: Algorithm) -> None:
        if self._loading_controls:
            return
        self.algorithm_combo.blockSignals(True)
        self._select_data(self.algorithm_combo, algorithm.value)
        self.algorithm_combo.blockSignals(False)
        self._on_parameter_changed()

    def _dither_parameter_changed(self, *args) -> None:
        self._detail_parameter_changed(Algorithm.DITHERED)

    def _edge_parameter_changed(self, *args) -> None:
        self._detail_parameter_changed(Algorithm.STRUCTURAL)

    def _sync_charset_preset(self) -> None:
        key = charset_preset_key(self.charset_edit.text())
        index = self.charset_preset_combo.findData(key)
        self.charset_preset_combo.blockSignals(True)
        self.charset_preset_combo.setCurrentIndex(max(0, index))
        self.charset_preset_combo.blockSignals(False)

    def _on_charset_changed(self) -> None:
        self._sync_charset_preset()
        self._on_parameter_changed()

    def _charset_preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.charset_preset_combo.currentData()
        if key in CHARSET_PRESETS:
            self.charset_edit.setText(CHARSET_PRESETS[key][1])

    def _crop_toggled(self, enabled: bool) -> None:
        self.image_view.set_crop_enabled(enabled)
        if self._image is None:
            return
        if enabled:
            self.statusBar().showMessage(
                "Перетащите рамку, её края или нарисуйте новую область", 5000
            )
        else:
            self.statusBar().showMessage("Используется всё изображение", 2500)

    def _crop_changed(self) -> None:
        self._update_original_size_label()
        self._schedule_render()

    def _mark_custom_preset(self) -> None:
        self.preset_combo.blockSignals(True)
        self.preset_combo.setCurrentIndex(0)
        self.preset_combo.blockSignals(False)

    def _update_dynamic_enabled(self) -> None:
        self.cutoff_field.setEnabled(self.autocontrast_checkbox.isChecked())

    def _preset_selected(self) -> None:
        if self._loading_controls:
            return
        key = self.preset_combo.currentData()
        if key in PRESETS:
            self._apply_settings(PRESETS[key][1], key)

    @staticmethod
    def _select_data(combo: QComboBox, value: object) -> None:
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _apply_settings(self, settings: RenderSettings, preset_key: str | None) -> None:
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
        self._schedule_render()

    def reset_settings(self) -> None:
        self._apply_settings(PRESETS["universal"][1], "universal")

    def _current_settings(self) -> RenderSettings:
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

    def _cell_aspect(self) -> float:
        metrics = self.ascii_view.fontMetrics()
        if QFontInfo(self.ascii_view.font()).fixedPitch():
            character_width = metrics.horizontalAdvance("M")
        else:
            # A proportional font has no true cell width; use a stable estimate.
            character_width = max(1, metrics.averageCharWidth())
        return character_width / max(1, metrics.lineSpacing())

    def _render_source(self) -> Image.Image:
        if self._image is None:
            raise ValueError("Изображение не загружено.")
        crop_box = self.image_view.crop_box()
        return self._image.crop(crop_box) if crop_box is not None else self._image

    def _render_source_size(self) -> tuple[int, int]:
        if self._image is None:
            raise ValueError("Изображение не загружено.")
        crop_box = self.image_view.crop_box()
        if crop_box is None:
            return self._image.size
        left, top, right, bottom = crop_box
        return right - left, bottom - top

    def _update_original_size_label(self) -> None:
        if self._image is None:
            self.original_size_label.setText("Изображение не загружено")
            return
        text = f"{self._image.width} × {self._image.height} px"
        crop_box = self.image_view.crop_box()
        if crop_box is not None:
            left, top, right, bottom = crop_box
            text += f" · кроп {right - left} × {bottom - top} px"
        self.original_size_label.setText(text)

    def _schedule_render(self) -> None:
        if self._image is None:
            return
        self._result = None
        self._render_controller.invalidate()
        self._update_export_actions()
        self.result_label.setText("Пересчёт…")
        try:
            _, rows = calculate_grid(
                self._render_source_size(),
                int(self.columns_field.value()),
                self._cell_aspect(),
            )
            self.image_view.set_grid(int(self.columns_field.value()), rows)
        except ValueError as error:
            self.statusBar().showMessage(str(error))
        self._render_timer.start()

    def _request_render(self) -> None:
        if self._image is None:
            return
        try:
            image = self._render_source()
            settings = self._current_settings()
            settings.validate()
            columns, rows = calculate_grid(
                image.size, settings.columns, self._cell_aspect()
            )
        except ValueError as error:
            self._on_render_error(str(error))
            return

        self.image_view.set_grid(columns, rows)
        self._render_controller.request(image, settings, self._cell_aspect())

    def _on_result(self, result: RenderResult) -> None:
        self._result = result
        vertical = self.ascii_view.verticalScrollBar().value()
        horizontal = self.ascii_view.horizontalScrollBar().value()
        self.ascii_view.setPlainText(result.art.text)
        self.ascii_view.verticalScrollBar().setValue(vertical)
        self.ascii_view.horizontalScrollBar().setValue(horizontal)
        if result.preview is not None:
            preview = result.preview
            data = preview.tobytes()
            qimage = QImage(
                data,
                preview.width,
                preview.height,
                preview.width,
                QImage.Format.Format_Grayscale8,
            ).copy()
            crop_box = self.image_view.crop_box()
            if crop_box is not None:
                left, top, right, bottom = crop_box
                target_rect = QRectF(left, top, right - left, bottom - top)
            elif self._image is not None:
                target_rect = QRectF(0, 0, self._image.width, self._image.height)
            else:
                target_rect = None
            self.image_view.set_processed_image(qimage, target_rect)
        else:
            self.image_view.set_processed_image(None)
        self.result_label.setText(
            f"{result.art.columns} × {result.art.rows} символов · "
            f"{result.elapsed_ms:.1f} мс"
        )
        self.statusBar().showMessage("Готово", 2500)
        self._update_export_actions()

    def _on_render_error(self, message: str) -> None:
        self._result = None
        self.image_view.set_processed_image(None)
        self.result_label.setText("Превью не обновлено — проверьте параметры")
        self.statusBar().showMessage(f"Ошибка: {message}", 6000)
        self._update_export_actions()

    def _on_busy_changed(self, busy: bool) -> None:
        if busy:
            self.statusBar().showMessage("Обработка…")

    def _update_export_actions(self) -> None:
        enabled = self._result is not None
        self.export_text_action.setEnabled(enabled)
        self.export_png_action.setEnabled(enabled)
        self.copy_action.setEnabled(enabled)

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Открыть изображение", self._last_directory, _IMAGE_FILTER
        )
        if path:
            self.load_path(path)

    def load_path(self, path: str | Path) -> None:
        path = Path(path)
        try:
            image = load_image(path)
        except Exception as error:
            QMessageBox.critical(
                self,
                "Не удалось открыть изображение",
                f"{path}\n\n{error}",
            )
            return

        self._image = image
        self._source_path = path
        self._result = None
        self._last_directory = str(path.parent)
        self._update_export_actions()

        data = image.tobytes("raw", "RGB")
        qimage = QImage(
            data,
            image.width,
            image.height,
            image.width * 3,
            QImage.Format.Format_RGB888,
        ).copy()
        self.image_view.set_image(qimage)
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(True)
        self.image_view.set_grid_visible(self.grid_checkbox.isChecked())
        self._update_original_size_label()
        self.file_label.setText(path.name)
        self.file_label.setToolTip(str(path))
        self.setWindowTitle(f"{path.name} — ASCII Live")
        self.ascii_view.clear()
        self.result_label.setText("Выполняется преобразование…")
        self._request_render()

    def save_text(self) -> None:
        if self._result is None:
            return
        stem = self._source_path.stem if self._source_path else "ascii"
        suggested = str(Path(self._last_directory) / f"{stem}_ascii.txt")
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить ASCII", suggested, "Текстовый файл (*.txt)"
        )
        if not path:
            return
        try:
            export_text(self._result.art, path)
        except OSError as error:
            QMessageBox.critical(self, "Ошибка экспорта", str(error))
            return
        self.statusBar().showMessage(f"Сохранено: {path}", 5000)

    def save_png(self) -> None:
        if self._result is None:
            return
        stem = self._source_path.stem if self._source_path else "ascii"
        suggested = str(Path(self._last_directory) / f"{stem}_ascii.png")
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить PNG", suggested, "Изображение PNG (*.png)"
        )
        if not path:
            return
        try:
            export_png(self._result.art, self.ascii_view.font(), path)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Ошибка экспорта", str(error))
            return
        self.statusBar().showMessage(f"Сохранено: {path}", 5000)

    def copy_ascii(self) -> None:
        if self._result is not None:
            QGuiApplication.clipboard().setText(self._result.art.text)
            self.statusBar().showMessage("ASCII скопирован в буфер обмена", 3000)

    def _fit_original(self) -> None:
        self.image_view.fit_image()

    def _actual_size_original(self) -> None:
        self.image_view.actual_size()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() and any(
            url.isLocalFile() for url in event.mimeData().urls()
        ):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.load_path(url.toLocalFile())
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _restore_state(self) -> None:
        raw_settings = self._qsettings.value("render_settings", "", type=str)
        if raw_settings:
            try:
                settings = RenderSettings.from_dict(json.loads(raw_settings))
                self._apply_settings(settings, None)
            except (ValueError, TypeError, json.JSONDecodeError):
                pass

        font_family = self._qsettings.value("font_family", "", type=str)
        if font_family:
            self.font_combo.setCurrentFont(QFont(font_family))
        self.font_size.setValue(self._qsettings.value("font_size", 11, type=int))
        self.grid_checkbox.setChecked(
            self._qsettings.value("grid_visible", True, type=bool)
        )
        self.processed_checkbox.setChecked(
            self._qsettings.value("preview_processed", True, type=bool)
        )
        self._last_directory = self._qsettings.value(
            "last_directory", str(Path.home()), type=str
        )
        font_preset = self._qsettings.value("font_preset", "", type=str)
        self._sync_font_preset(font_preset or None)
        self._update_ascii_font()

        geometry = self._qsettings.value("geometry")
        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)
        for name, splitter in (
            ("main_splitter", self.main_splitter),
            ("right_splitter", self.right_splitter),
        ):
            state = self._qsettings.value(name)
            if isinstance(state, QByteArray):
                splitter.restoreState(state)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._render_timer.stop()
        self._qsettings.setValue(
            "render_settings",
            json.dumps(self._current_settings().to_dict(), ensure_ascii=False),
        )
        self._qsettings.setValue("font_family", self.ascii_view.font().family())
        self._qsettings.setValue("font_preset", self.font_preset_combo.currentData())
        self._qsettings.setValue("font_size", self.font_size.value())
        self._qsettings.setValue("grid_visible", self.grid_checkbox.isChecked())
        self._qsettings.setValue(
            "preview_processed", self.processed_checkbox.isChecked()
        )
        self._qsettings.setValue("last_directory", self._last_directory)
        self._qsettings.setValue("geometry", self.saveGeometry())
        self._qsettings.setValue("main_splitter", self.main_splitter.saveState())
        self._qsettings.setValue("right_splitter", self.right_splitter.saveState())
        self._qsettings.sync()
        self._render_controller.shutdown()
        super().closeEvent(event)
