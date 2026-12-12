from __future__ import annotations

from importlib.resources import as_file, files
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QDragEnterEvent, QDropEvent, QGuiApplication, QImage
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStyle,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .app import application_icon
from .engine import calculate_grid
from .exporters import export_png, export_text
from .icons import crop_icon
from .image_io import load_image
from .image_view import ImageView
from .models import RenderResult, RenderSettings
from .settings_panel import SettingsPanel
from .settings_store import AppPreferences, SettingsStore
from .workers import RenderController

_IMAGE_FILTER = "Изображения (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff *.gif);;Все файлы (*)"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._image: Image.Image | None = None
        self._source_path: Path | None = None
        self._result: RenderResult | None = None
        self._last_directory = str(Path.home())
        self._settings = SettingsStore()

        self.setWindowTitle("ASCII Live")
        self.setWindowIcon(application_icon())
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
        self.ascii_view.setFont(self.settings_panel.ascii_font())
        self._connect_signals()
        self._restore_state()
        self._update_export_actions()

        # Start with a ready-to-use example without changing the user's last folder.
        saved_directory = self._last_directory
        resource = files("ascii_live").joinpath("assets/default_landscape.png")
        with as_file(resource) as default_path:
            if not self.load_path(default_path):
                self.statusBar().showMessage("Демонстрация недоступна.")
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

        left_layout.addWidget(self._build_drop_zone())
        self.settings_panel = SettingsPanel()
        left_layout.addWidget(self.settings_panel)
        left_layout.addStretch(1)

        self.right_splitter = QSplitter(Qt.Orientation.Vertical)
        self.right_splitter.setChildrenCollapsible(False)
        self.main_splitter.addWidget(self.right_splitter)
        self.main_splitter.setStretchFactor(0, 0)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([350, 970])
        self.right_splitter.addWidget(self._build_original_panel())
        self.right_splitter.addWidget(self._build_ascii_panel())
        self.right_splitter.setSizes([420, 430])

    def _build_drop_zone(self) -> QFrame:
        drop_zone = QFrame()
        drop_zone.setObjectName("dropZone")
        layout = QVBoxLayout(drop_zone)
        label = QLabel("Перетащите изображение сюда")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        layout.addWidget(label)
        self.open_button = QPushButton("Выбрать файл…")
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_file)
        layout.addWidget(self.open_button)
        self.file_label = QLabel("PNG, JPEG, WebP, BMP, TIFF или GIF")
        self.file_label.setObjectName("mutedLabel")
        self.file_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.file_label.setWordWrap(True)
        layout.addWidget(self.file_label)
        return drop_zone

    def _build_original_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("previewPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(5, 4, 5, 5)
        header = QHBoxLayout()
        title = QLabel("Оригинал")
        title.setObjectName("panelTitle")
        header.addWidget(title)
        self.original_size_label = QLabel("Изображение не загружено")
        self.original_size_label.setObjectName("mutedLabel")
        header.addWidget(self.original_size_label)
        header.addStretch(1)
        self.processed_checkbox = QCheckBox("Предпросмотр фильтров")
        self.processed_checkbox.setChecked(True)
        self.processed_checkbox.setAccessibleName("Предпросмотр фильтров")
        self.processed_checkbox.setToolTip(
            "Показывать яркость после фильтров поверх оригинала. "
            "Снимите галочку для сравнения с исходником. "
            "ASCII дополнительно рассчитывается на символьной сетке."
        )
        header.addWidget(self.processed_checkbox)
        self.crop_button = QToolButton()
        self.crop_button.setObjectName("cropButton")
        self.crop_button.setIcon(crop_icon())
        self.crop_button.setIconSize(QSize(18, 18))
        self.crop_button.setFixedSize(34, 32)
        self.crop_button.setCheckable(True)
        self.crop_button.setEnabled(False)
        self.crop_button.setToolTip("Кадрировать: перетащите рамку или её края")
        self.crop_button.setAccessibleName("Кадрировать изображение")
        header.addWidget(self.crop_button)
        fit_button = QPushButton("Вписать")
        fit_button.clicked.connect(self._fit_original)
        header.addWidget(fit_button)
        actual_button = QPushButton("1:1")
        actual_button.clicked.connect(self._actual_size_original)
        header.addWidget(actual_button)
        layout.addLayout(header)
        self.image_view = ImageView()
        layout.addWidget(self.image_view, 1)
        return panel

    def _build_ascii_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("previewPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(5, 4, 5, 5)
        header = QHBoxLayout()
        title = QLabel("ASCII — live")
        title.setObjectName("panelTitle")
        header.addWidget(title)
        self.result_label = QLabel("Ожидание изображения")
        self.result_label.setObjectName("mutedLabel")
        header.addWidget(self.result_label)
        header.addStretch(1)
        layout.addLayout(header)

        self.ascii_view = QPlainTextEdit()
        self.ascii_view.setReadOnly(True)
        self.ascii_view.setUndoRedoEnabled(False)
        self.ascii_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.ascii_view.setPlaceholderText("Здесь появится ASCII-изображение")
        self.ascii_view.setMinimumHeight(220)
        self.ascii_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.ascii_view, 1)
        return panel

    def _connect_signals(self) -> None:
        self.settings_panel.settingsChanged.connect(self._schedule_render)
        self.settings_panel.asciiFontChanged.connect(self._on_font_changed)
        self.settings_panel.grid_checkbox.toggled.connect(self.image_view.set_grid_visible)
        self.processed_checkbox.toggled.connect(self._on_processed_toggled)
        self.crop_button.toggled.connect(self._crop_toggled)
        self.image_view.cropChanged.connect(self._crop_changed)

    def _on_processed_toggled(self, visible: bool) -> None:
        self.image_view.set_processed_visible(visible)
        preview_missing = self._result is not None and self._result.processed_preview is None
        if self._image is not None and (self._result is None or (visible and preview_missing)):
            self._schedule_render()

    def _on_font_changed(self) -> None:
        self.ascii_view.setFont(self.settings_panel.ascii_font())
        self._schedule_render()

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

    def _current_settings(self) -> RenderSettings:
        return self.settings_panel.settings()

    def _cell_aspect(self) -> float:
        return self.settings_panel.cell_aspect()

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
        columns = int(self.settings_panel.columns_field.value())
        try:
            _, rows = calculate_grid(
                self._render_source_size(),
                columns,
                self._cell_aspect(),
            )
            self.image_view.set_grid(columns, rows)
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
            columns, rows = calculate_grid(image.size, settings.columns, self._cell_aspect())
        except ValueError as error:
            self._on_render_error(str(error))
            return

        self.image_view.set_grid(columns, rows)
        self._render_controller.request(
            image,
            settings,
            self._cell_aspect(),
            include_preview=self.processed_checkbox.isChecked(),
        )

    def _on_result(self, result: RenderResult) -> None:
        self._result = result
        vertical = self.ascii_view.verticalScrollBar().value()
        horizontal = self.ascii_view.horizontalScrollBar().value()
        self.ascii_view.setPlainText(result.art.text)
        self.ascii_view.verticalScrollBar().setValue(vertical)
        self.ascii_view.horizontalScrollBar().setValue(horizontal)
        if result.processed_preview is not None:
            preview = result.processed_preview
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
            f"{result.art.columns} × {result.art.rows} символов · {result.elapsed_ms:.1f} мс"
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

    def load_path(self, path: str | Path) -> bool:
        path = Path(path)
        try:
            image = load_image(path)
        except Exception as error:
            QMessageBox.critical(
                self,
                "Не удалось открыть изображение",
                f"{path}\n\n{error}",
            )
            return False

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
        self.image_view.set_grid_visible(self.settings_panel.grid_checkbox.isChecked())
        self._update_original_size_label()
        self.file_label.setText(path.name)
        self.file_label.setToolTip(str(path))
        self.setWindowTitle(f"{path.name} — ASCII Live")
        self.ascii_view.clear()
        self.result_label.setText("Выполняется преобразование…")
        self._schedule_render()
        return True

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
            export_png(self._result.art, self.settings_panel.ascii_font(), path)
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
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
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
        preferences = self._settings.load_preferences()
        if preferences.render_settings is not None:
            self.settings_panel.apply_settings(preferences.render_settings, None)
        self.settings_panel.apply_font_preferences(
            preferences.font_family,
            preferences.font_preset,
            preferences.font_size,
        )
        self.settings_panel.grid_checkbox.setChecked(preferences.grid_visible)
        self.processed_checkbox.setChecked(preferences.processed_visible)
        self._last_directory = preferences.last_directory

        geometry = self._settings.load_geometry()
        if "geometry" in geometry:
            self.restoreGeometry(geometry["geometry"])
        if "main_splitter" in geometry:
            self.main_splitter.restoreState(geometry["main_splitter"])
        if "right_splitter" in geometry:
            self.right_splitter.restoreState(geometry["right_splitter"])

    def closeEvent(self, event: QCloseEvent) -> None:
        self._render_timer.stop()
        self._settings.save_preferences(
            AppPreferences(
                render_settings=self._current_settings(),
                font_family=self.settings_panel.font_family,
                font_preset=self.settings_panel.font_preset_key,
                font_size=self.settings_panel.font_size_value,
                grid_visible=self.settings_panel.grid_checkbox.isChecked(),
                processed_visible=self.processed_checkbox.isChecked(),
                last_directory=self._last_directory,
            )
        )
        self._settings.save_geometry(
            self.saveGeometry(),
            self.main_splitter.saveState(),
            self.right_splitter.saveState(),
        )
        self._settings.sync()
        self._render_controller.shutdown()
        super().closeEvent(event)
