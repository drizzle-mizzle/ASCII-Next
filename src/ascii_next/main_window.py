from __future__ import annotations

from importlib.resources import as_file, files
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QDragEnterEvent, QDropEvent, QGuiApplication, QImage
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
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

from . import __version__
from .animation import AnimationPlayer
from .app import application_icon
from .ascii_view import AsciiView
from .controls import SqueezePopup, ZoomControl
from .engine import calculate_grid
from .exporters import export_png, export_text
from .i18n import current_language, set_language, tr
from .icons import crop_icon, squeeze_icon
from .image_io import (
    ANIMATION_EXTENSIONS,
    DecodedFrame,
    PlaybackSettings,
    VideoSource,
    load_image,
    open_animation,
)
from .image_view import ImageView
from .models import RenderResult, RenderSettings
from .settings_dialog import AppSettingsDialog
from .settings_panel import SettingsPanel
from .settings_store import AppPreferences, SettingsStore
from .video_controls import VideoControls
from .workers import RenderController

_IMAGE_PATTERN = "*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff"
_VIDEO_PATTERN = " ".join(f"*{extension}" for extension in sorted(ANIMATION_EXTENSIONS))
_MAX_ANIMATION_CELLS = 500_000


def _file_filter() -> str:
    return (
        f"{tr('Изображения и видео')} ({_IMAGE_PATTERN} {_VIDEO_PATTERN});;"
        f"{tr('Изображения')} ({_IMAGE_PATTERN});;"
        f"{tr('Анимация и видео')} ({_VIDEO_PATTERN});;{tr('Все файлы (*)')}"
    )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._image: Image.Image | None = None
        self._display_image: Image.Image | None = None
        self._source_size: tuple[int, int] | None = None
        self._source_path: Path | None = None
        self._result: RenderResult | None = None
        self._last_directory = str(Path.home())
        self._squeeze_horizontal = 1.0
        self._squeeze_vertical = 1.0
        self._animation_frame_index = -1
        self._animation_frame_serial = 0
        self._resume_after_minimize = False
        self._ascii_zoom_percent = 100
        self._is_default_example = False
        self._settings = SettingsStore()
        self._preferences = self._settings.load_preferences()
        self._remember_settings = self._preferences.remember_settings
        set_language(self._preferences.language)

        self.setWindowTitle("ASCII Next")
        self.setWindowIcon(application_icon())
        self.setMinimumSize(900, 650)
        self.resize(1320, 900)
        self.setAcceptDrops(True)

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(70)
        self._render_timer.timeout.connect(self._request_render)

        self._squeeze_timer = QTimer(self)
        self._squeeze_timer.setSingleShot(True)
        self._squeeze_timer.setInterval(80)
        self._squeeze_timer.timeout.connect(self._refresh_display_image)

        self._render_controller = RenderController(self)
        self._render_controller.resultReady.connect(self._on_result)
        self._render_controller.renderingError.connect(self._on_render_error)
        self._render_controller.busyChanged.connect(self._on_busy_changed)

        self.animation_player = AnimationPlayer(self)
        self.animation_player.frameReady.connect(self._on_animation_frame)
        self.animation_player.error.connect(self._on_animation_error)
        self.animation_player.playbackChanged.connect(self._on_playback_changed)

        self._create_actions()
        self._build_interface()
        self._update_ascii_font()
        self._connect_signals()
        self._restore_state()
        self.retranslate()
        self._update_export_actions()

        saved_directory = self._last_directory
        resource = files("ascii_next").joinpath("assets/default_landscape.png")
        with as_file(resource) as default_path:
            if not self.load_path(default_path):
                self.statusBar().showMessage(tr("Демонстрация недоступна."))
            else:
                self._is_default_example = True
        self._last_directory = saved_directory
        self._update_source_presentation()

    def _create_actions(self) -> None:
        self.open_action = QAction(self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton)
        )
        self.open_action.triggered.connect(self.open_file)

        self.export_text_action = QAction(self)
        self.export_text_action.setShortcut("Ctrl+S")
        self.export_text_action.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton)
        )
        self.export_text_action.triggered.connect(self.save_text)

        self.export_png_action = QAction(self)
        self.export_png_action.setShortcut("Ctrl+Shift+S")
        self.export_png_action.triggered.connect(self.save_png)

        self.copy_action = QAction(self)
        self.copy_action.setShortcut("Ctrl+Shift+C")
        self.copy_action.triggered.connect(self.copy_ascii)

        self.settings_action = QAction(self)
        self.settings_action.setIcon(
            self.style().standardIcon(QStyle.StandardPixmap.SP_FileDialogDetailedView)
        )
        self.settings_action.triggered.connect(self.show_settings)

        self.toolbar = QToolBar()
        self.toolbar.setMovable(False)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(self.toolbar)
        self.toolbar.addAction(self.open_action)
        self.toolbar.addSeparator()
        self.toolbar.addAction(self.export_text_action)
        self.toolbar.addAction(self.export_png_action)
        self.toolbar.addAction(self.copy_action)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.toolbar.addWidget(spacer)
        self.toolbar.addAction(self.settings_action)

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
        self.drop_label = QLabel()
        self.drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.drop_label.setWordWrap(True)
        layout.addWidget(self.drop_label)
        self.open_button = QPushButton()
        self.open_button.setObjectName("primaryButton")
        self.open_button.clicked.connect(self.open_file)
        layout.addWidget(self.open_button)
        self.file_label = QLabel()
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
        self.original_title = QLabel()
        self.original_title.setObjectName("panelTitle")
        header.addWidget(self.original_title)
        self.original_size_label = QLabel()
        self.original_size_label.setObjectName("mutedLabel")
        header.addWidget(self.original_size_label)
        header.addStretch(1)
        self.playback_button = QPushButton()
        self.playback_button.setVisible(False)
        header.addWidget(self.playback_button)
        self.processed_checkbox = QCheckBox()
        self.processed_checkbox.setChecked(True)
        header.addWidget(self.processed_checkbox)
        self.crop_button = QToolButton()
        self.crop_button.setObjectName("cropButton")
        self.crop_button.setIcon(crop_icon())
        self.crop_button.setIconSize(QSize(18, 18))
        self.crop_button.setFixedSize(34, 32)
        self.crop_button.setCheckable(True)
        self.crop_button.setEnabled(False)
        header.addWidget(self.crop_button)

        self.squeeze_popup = SqueezePopup(self)
        self.squeeze_button = QToolButton()
        self.squeeze_button.setObjectName("squeezeButton")
        self.squeeze_button.setIcon(squeeze_icon())
        self.squeeze_button.setIconSize(QSize(18, 18))
        self.squeeze_button.setFixedSize(34, 32)
        self.squeeze_button.setEnabled(False)
        header.addWidget(self.squeeze_button)

        self.fit_button = QPushButton()
        self.fit_button.clicked.connect(self._fit_original)
        header.addWidget(self.fit_button)
        self.actual_button = QPushButton("1:1")
        self.actual_button.clicked.connect(self._actual_size_original)
        header.addWidget(self.actual_button)
        layout.addLayout(header)
        self.image_view = ImageView()
        layout.addWidget(self.image_view, 1)
        zoom_layout = QHBoxLayout()
        self.original_zoom = ZoomControl()
        zoom_layout.addWidget(self.original_zoom, 0, Qt.AlignmentFlag.AlignLeft)
        zoom_layout.addStretch(1)
        layout.addLayout(zoom_layout)
        return panel

    def _build_ascii_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("previewPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(5, 4, 5, 5)
        header = QHBoxLayout()
        self.ascii_title = QLabel()
        self.ascii_title.setObjectName("panelTitle")
        header.addWidget(self.ascii_title)
        self.result_label = QLabel()
        self.result_label.setObjectName("mutedLabel")
        header.addStretch(1)
        header.addWidget(self.result_label)
        layout.addLayout(header)

        self.video_controls = VideoControls()
        self.video_controls.setVisible(False)
        layout.addWidget(self.video_controls)

        self.ascii_view = AsciiView()
        self.ascii_view.setReadOnly(True)
        self.ascii_view.setUndoRedoEnabled(False)
        self.ascii_view.setLineWrapMode(AsciiView.LineWrapMode.NoWrap)
        self.ascii_view.setMinimumHeight(220)
        self.ascii_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.ascii_view, 1)
        zoom_layout = QHBoxLayout()
        self.ascii_zoom = ZoomControl(10, 400)
        zoom_layout.addWidget(self.ascii_zoom, 0, Qt.AlignmentFlag.AlignLeft)
        zoom_layout.addStretch(1)
        layout.addLayout(zoom_layout)
        return panel

    def _connect_signals(self) -> None:
        self.settings_panel.settingsChanged.connect(self._schedule_render)
        self.settings_panel.asciiFontChanged.connect(self._on_font_changed)
        self.settings_panel.grid_checkbox.toggled.connect(self.image_view.set_grid_visible)
        self.processed_checkbox.toggled.connect(self._on_processed_toggled)
        self.crop_button.toggled.connect(self._crop_toggled)
        self.squeeze_popup.scaleChanged.connect(self._squeeze_changed)
        self.squeeze_button.clicked.connect(self._show_squeeze_popup)
        self.playback_button.clicked.connect(self.animation_player.toggle)
        self.image_view.cropChanged.connect(self._crop_changed)
        self.image_view.zoomChanged.connect(self.original_zoom.set_zoom_percent)
        self.original_zoom.zoomChanged.connect(self.image_view.set_zoom_percent)
        self.ascii_zoom.zoomChanged.connect(self._ascii_zoom_changed)
        self.video_controls.playbackEdited.connect(self._video_playback_edited)

    def retranslate(self) -> None:
        self.open_action.setText(tr("Открыть…"))
        self.export_text_action.setText(tr("Экспорт TXT"))
        self.export_png_action.setText(tr("Экспорт PNG"))
        self.copy_action.setText(tr("Копировать ASCII"))
        self.settings_action.setText(tr("Настройки"))
        self.toolbar.setWindowTitle(tr("Основные действия"))
        self.drop_label.setText(tr("Перетащите изображение или видео сюда"))
        self.open_button.setText(tr("Выбрать файл…"))
        self.original_title.setText(tr("Оригинал"))
        self.ascii_title.setText(tr("ASCII — live"))
        self.playback_button.setToolTip(tr("Приостановить или продолжить живой предпросмотр"))
        self.processed_checkbox.setText(tr("Предпросмотр фильтров"))
        self.processed_checkbox.setAccessibleName(tr("Предпросмотр фильтров"))
        self.processed_checkbox.setToolTip(
            tr(
                "Показывать яркость после фильтров поверх оригинала. "
                "Снимите галочку для сравнения с исходником. "
                "ASCII дополнительно рассчитывается на символьной сетке."
            )
        )
        self.crop_button.setToolTip(tr("Кадрировать: перетащите рамку или её края"))
        self.crop_button.setAccessibleName(tr("Кадрировать изображение"))
        self.squeeze_button.setAccessibleName(tr("Ужать изображение"))
        self._update_squeeze_tooltip()
        self.fit_button.setText(tr("Вписать"))
        self.ascii_view.setPlaceholderText(tr("Здесь появится ASCII-изображение"))
        self.settings_panel.retranslate()
        self.squeeze_popup.retranslate()
        self.video_controls.retranslate()
        self.original_zoom.retranslate()
        self.ascii_zoom.retranslate()
        self._on_playback_changed(self.animation_player.is_playing)
        self._update_source_presentation()
        self._update_original_size_label()
        self._update_result_label()

    def show_settings(self) -> None:
        dialog = AppSettingsDialog(self, current_language(), self._remember_settings)
        if not dialog.exec():
            return
        self._remember_settings = dialog.remember_settings
        selected_language = dialog.selected_language
        self._settings.save_app_options(selected_language, self._remember_settings)
        if selected_language != current_language():
            set_language(selected_language)
            self.retranslate()

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            tr("О программе"),
            f"<h3>ASCII Next – Advanced ASCII Art Generator</h3><p>{tr('Продвинутый редактор изображений и видео с живым ASCII‑превью и гибкой обработкой.')}</p>"
            f"<p>{tr('Версия')} {__version__}</p><p>Python · PySide6 · OpenCV</p>",
        )

    def _update_source_presentation(self) -> None:
        if self._is_default_example:
            self.file_label.setText(tr("Встроенный пейзаж с луной"))
            self.file_label.setToolTip(tr("Откройте или перетащите своё изображение или видео"))
            self.setWindowTitle(tr("Пейзаж с луной — ASCII Next"))
        elif self._source_path is not None:
            self.file_label.setText(self._source_path.name)
            self.file_label.setToolTip(str(self._source_path))
            self.setWindowTitle(f"{self._source_path.name} — ASCII Next")
        else:
            self.file_label.setText("PNG, JPEG, WebP, BMP, TIFF, GIF, MP4, MOV, MKV, AVI, WebM")
            self.setWindowTitle("ASCII Next")

    def _on_processed_toggled(self, visible: bool) -> None:
        self.image_view.set_processed_visible(visible)
        preview_missing = self._result is not None and self._result.processed_preview is None
        if self._image is not None and (self._result is None or (visible and preview_missing)):
            self._schedule_render()

    def _update_ascii_font(self) -> None:
        font = self.settings_panel.ascii_font()
        scale = self._ascii_zoom_percent / 100.0
        if font.pointSizeF() > 0:
            font.setPointSizeF(max(1.0, font.pointSizeF() * scale))
        else:
            font.setPixelSize(max(1, round(font.pixelSize() * scale)))
        self.ascii_view.setFont(font)

    def _on_font_changed(self) -> None:
        self._update_ascii_font()
        self._schedule_render()

    def _ascii_zoom_changed(self, percent: int) -> None:
        self._ascii_zoom_percent = percent
        self._update_ascii_font()

    def _video_playback_edited(self, settings: PlaybackSettings, restart: bool) -> None:
        source = self.animation_player.source
        if isinstance(source, VideoSource):
            try:
                source.set_playback(settings, restart=restart)
            except ValueError as error:
                self.statusBar().showMessage(str(error), 5000)

    def _crop_toggled(self, enabled: bool) -> None:
        self.image_view.set_crop_enabled(enabled)
        if self._display_image is None:
            return
        if enabled:
            self.statusBar().showMessage(
                tr("Перетащите рамку, её края или нарисуйте новую область"), 5000
            )
        else:
            self.statusBar().showMessage(tr("Используется всё изображение"), 2500)

    def _crop_changed(self) -> None:
        self._update_original_size_label()
        self._schedule_render()

    def _reset_squeeze(self) -> None:
        self._squeeze_timer.stop()
        self._squeeze_horizontal = 1.0
        self._squeeze_vertical = 1.0
        self.squeeze_popup.set_scales(1.0, 1.0)
        self._update_squeeze_tooltip()

    def _update_squeeze_tooltip(self) -> None:
        if self._squeeze_horizontal == 1.0 and self._squeeze_vertical == 1.0:
            self.squeeze_button.setToolTip(tr("Ужимка по ширине и высоте"))
        else:
            self.squeeze_button.setToolTip(
                tr(
                    "Ужимка: ширина {horizontal:.0%}, высота {vertical:.0%}. Нажмите для настройки.",
                    horizontal=self._squeeze_horizontal,
                    vertical=self._squeeze_vertical,
                )
            )

    def _squeeze_changed(self, horizontal: float, vertical: float) -> None:
        if (horizontal, vertical) == (self._squeeze_horizontal, self._squeeze_vertical):
            return
        self._squeeze_horizontal = horizontal
        self._squeeze_vertical = vertical
        self._update_squeeze_tooltip()
        self._result = None
        self._render_controller.invalidate()
        self._update_export_actions()
        self.result_label.setText(tr("Пересчёт…"))
        self._squeeze_timer.start()
        self.statusBar().showMessage(
            tr(
                "Ужимка: ширина {horizontal:.0%}, высота {vertical:.0%}",
                horizontal=horizontal,
                vertical=vertical,
            ),
            2500,
        )

    def _squeeze_image(self, image: Image.Image) -> Image.Image:
        width = max(1, round(image.width * self._squeeze_horizontal))
        height = max(1, round(image.height * self._squeeze_vertical))
        if (width, height) == image.size:
            return image
        return image.resize((width, height), Image.Resampling.LANCZOS)

    def _refresh_display_image(self) -> None:
        if self._image is None:
            return
        self._display_image = self._squeeze_image(self._image)
        self.image_view.update_image(self._to_qimage(self._display_image))
        self._update_original_size_label()
        self._schedule_render()

    def _show_squeeze_popup(self) -> None:
        self.squeeze_popup.adjustSize()
        position = self.squeeze_button.mapToGlobal(QPoint(0, self.squeeze_button.height() + 5))
        screen = QGuiApplication.screenAt(position) or QGuiApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            position.setX(
                min(
                    max(position.x(), available.left()),
                    available.right() - self.squeeze_popup.width(),
                )
            )
            position.setY(
                min(
                    max(position.y(), available.top()),
                    available.bottom() - self.squeeze_popup.height(),
                )
            )
        self.squeeze_popup.move(position)
        self.squeeze_popup.show()
        self.squeeze_popup.raise_()

    def _on_playback_changed(self, playing: bool) -> None:
        self.playback_button.setText(tr("Пауза") if playing else tr("Продолжить"))
        self.playback_button.setAccessibleName(
            tr("Приостановить предпросмотр") if playing else tr("Продолжить предпросмотр")
        )

    def _current_settings(self) -> RenderSettings:
        return self.settings_panel.settings()

    def _cell_aspect(self) -> float:
        return self.settings_panel.cell_aspect()

    def _render_source(self) -> Image.Image:
        if self._display_image is None:
            raise ValueError(tr("Изображение не загружено."))
        crop_box = self.image_view.crop_box()
        return self._display_image.crop(crop_box) if crop_box is not None else self._display_image

    def _render_source_size(self) -> tuple[int, int]:
        if self._display_image is None:
            raise ValueError(tr("Изображение не загружено."))
        crop_box = self.image_view.crop_box()
        if crop_box is None:
            return self._display_image.size
        left, top, right, bottom = crop_box
        return right - left, bottom - top

    def _update_original_size_label(self) -> None:
        if self._image is None or self._display_image is None or self._source_size is None:
            self.original_size_label.setText(tr("Изображение не загружено"))
            return
        text = f"{self._source_size[0]} × {self._source_size[1]} px"
        if self._image.size != self._source_size:
            text += tr(
                " · превью {width} × {height} px",
                width=self._image.width,
                height=self._image.height,
            )
        if self._display_image.size != self._image.size:
            text += tr(
                " · ужимка {width} × {height} px",
                width=self._display_image.width,
                height=self._display_image.height,
            )
        crop_box = self.image_view.crop_box()
        if crop_box is not None:
            left, top, right, bottom = crop_box
            text += tr(
                " · кроп {width} × {height} px",
                width=right - left,
                height=bottom - top,
            )
        self.original_size_label.setText(text)

    def _schedule_render(self) -> None:
        if self._display_image is None:
            return
        self._result = None
        self._render_controller.invalidate()
        self._update_export_actions()
        self.result_label.setText(tr("Пересчёт…"))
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
        if self._display_image is None:
            return
        try:
            image = self._render_source()
            settings = self._current_settings()
            settings.validate()
            columns, rows = calculate_grid(image.size, settings.columns, self._cell_aspect())
            if self.animation_player.source is not None and columns * rows > _MAX_ANIMATION_CELLS:
                raise ValueError(
                    tr(
                        "Для живого предпросмотра результат ограничен 500 000 символами. "
                        "Уменьшите ширину ASCII или выберите меньшую область."
                    )
                )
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

    def _update_result_label(self) -> None:
        if self._result is not None:
            self.result_label.setText(
                tr(
                    "{columns} × {rows} символов · {elapsed:.1f} мс",
                    columns=self._result.art.columns,
                    rows=self._result.art.rows,
                    elapsed=self._result.elapsed_ms,
                )
            )
        elif self._display_image is None:
            self.result_label.setText(tr("Ожидание изображения"))
        else:
            self.result_label.setText(tr("Пересчёт…"))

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
            elif self._display_image is not None:
                target_rect = QRectF(0, 0, self._display_image.width, self._display_image.height)
            else:
                target_rect = None
            self.image_view.set_processed_image(qimage, target_rect)
        else:
            self.image_view.set_processed_image(None)
        self._update_result_label()
        self.statusBar().showMessage(tr("Готово"), 2500)
        self._update_export_actions()
        self.animation_player.notify_render_complete()

    def _on_render_error(self, message: str) -> None:
        self._result = None
        self.image_view.set_processed_image(None)
        self.result_label.setText(tr("Превью не обновлено — проверьте параметры"))
        self.statusBar().showMessage(tr("Ошибка: {message}", message=message), 6000)
        self._update_export_actions()
        self.animation_player.notify_render_complete()
        if self.animation_player.source is not None:
            self.animation_player.pause()

    def _on_busy_changed(self, busy: bool) -> None:
        if busy:
            self.statusBar().showMessage(tr("Обработка…"))

    def _update_export_actions(self) -> None:
        enabled = self._result is not None
        self.export_text_action.setEnabled(enabled)
        self.export_png_action.setEnabled(enabled)
        self.copy_action.setEnabled(enabled)

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Открыть изображение или видео"), self._last_directory, _file_filter()
        )
        if path:
            self.load_path(path)

    @staticmethod
    def _to_qimage(image: Image.Image) -> QImage:
        data = image.tobytes("raw", "RGB")
        return QImage(
            data,
            image.width,
            image.height,
            image.width * 3,
            QImage.Format.Format_RGB888,
        ).copy()

    def _set_source_details(self, path: Path) -> None:
        self._is_default_example = False
        self._source_path = path
        self._result = None
        self._last_directory = str(path.parent)
        self._update_source_presentation()
        self.ascii_view.clear()
        self._update_export_actions()

    def _set_still_image(self, path: Path, image: Image.Image) -> bool:
        self.animation_player.stop()
        self._render_timer.stop()
        self._image = image
        self._source_size = image.size
        self._display_image = image
        self._animation_frame_index = -1
        self._animation_frame_serial = 0
        self._set_source_details(path)
        self._reset_squeeze()
        self.playback_button.setVisible(False)
        self.video_controls.setVisible(False)

        self.image_view.set_image(self._to_qimage(image))
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(True)
        self.squeeze_button.setEnabled(True)
        self.image_view.set_grid_visible(self.settings_panel.grid_checkbox.isChecked())
        self._update_original_size_label()
        self.result_label.setText(tr("Выполняется преобразование…"))
        self._schedule_render()
        return True

    def _set_animation(self, path: Path, source) -> None:
        self._render_timer.stop()
        self._render_controller.invalidate()
        self._image = None
        self._display_image = None
        self._source_size = source.info.source_size
        self._animation_frame_index = -1
        self._animation_frame_serial = 0
        self._set_source_details(path)
        self._reset_squeeze()
        self.image_view.set_image(QImage())
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(False)
        self.squeeze_button.setEnabled(False)
        self.playback_button.setVisible(True)
        is_video = isinstance(source, VideoSource)
        self.video_controls.setVisible(is_video)
        if is_video:
            self.video_controls.configure(source.info.duration, source.info.fps)
            self._video_playback_edited(self.video_controls.settings(), True)
        self.original_size_label.setText(
            f"{source.info.source_size[0]} × {source.info.source_size[1]} px · "
            + tr("декодирование…")
        )
        self.result_label.setText(tr("Декодирование первого кадра…"))
        self.animation_player.set_source(source)

    def load_path(self, path: str | Path) -> bool:
        path = Path(path)
        try:
            if path.suffix.lower() in ANIMATION_EXTENSIONS:
                source = open_animation(path)
                is_short_video = isinstance(source, VideoSource) and source.info.duration < 0.01
                if source.info.frame_count <= 1 or is_short_video:
                    if isinstance(source, VideoSource):
                        try:
                            image = source.read_next().image
                        finally:
                            source.close()
                    else:
                        source.close()
                        image = load_image(path)
                    return self._set_still_image(path, image)
                self._set_animation(path, source)
                return True
            image = load_image(path)
        except Exception as error:
            QMessageBox.critical(
                self,
                tr("Не удалось открыть файл"),
                f"{path}\n\n{error}",
            )
            return False
        return self._set_still_image(path, image)

    def _on_animation_frame(self, frame: DecodedFrame) -> None:
        source = self.animation_player.source
        if source is None:
            return
        self._squeeze_timer.stop()
        first_frame = self._image is None
        self._image = frame.image
        self._source_size = source.info.source_size
        self._display_image = self._squeeze_image(frame.image)
        if first_frame:
            self.image_view.set_image(self._to_qimage(self._display_image))
            self.crop_button.setEnabled(True)
            self.squeeze_button.setEnabled(True)
            self.image_view.set_grid_visible(self.settings_panel.grid_checkbox.isChecked())
        else:
            self.image_view.update_image(self._to_qimage(self._display_image))
        self._animation_frame_index = frame.index
        self._animation_frame_serial += 1
        self.playback_button.setToolTip(
            tr(
                "{kind}: кадр {index} из {count}. Нажмите для паузы или продолжения.",
                kind=source.info.kind,
                index=frame.index + 1,
                count=source.info.frame_count,
            )
        )
        self._update_original_size_label()
        self._schedule_render()

    def _on_animation_error(self, message: str) -> None:
        self.animation_player.stop()
        self._render_timer.stop()
        self._squeeze_timer.stop()
        self._render_controller.invalidate()
        self._image = None
        self._display_image = None
        self._source_size = None
        self._result = None
        self.image_view.set_image(QImage())
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(False)
        self.squeeze_button.setEnabled(False)
        self.squeeze_popup.hide()
        self.playback_button.setVisible(False)
        self.video_controls.setVisible(False)
        self._update_original_size_label()
        self._update_export_actions()
        self.result_label.setText(tr("Воспроизведение остановлено"))
        QMessageBox.critical(self, tr("Ошибка живого предпросмотра"), message)

    def save_text(self) -> None:
        if self._result is None:
            return
        stem = self._source_path.stem if self._source_path else "ascii"
        suggested = str(Path(self._last_directory) / f"{stem}_ascii.txt")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Сохранить ASCII"), suggested, tr("Текстовый файл (*.txt)")
        )
        if not path:
            return
        try:
            export_text(self._result.art, path)
        except OSError as error:
            QMessageBox.critical(self, tr("Ошибка экспорта"), str(error))
            return
        self.statusBar().showMessage(tr("Сохранено: {path}", path=path), 5000)

    def save_png(self) -> None:
        if self._result is None:
            return
        stem = self._source_path.stem if self._source_path else "ascii"
        suggested = str(Path(self._last_directory) / f"{stem}_ascii.png")
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Сохранить PNG"), suggested, tr("Изображение PNG (*.png)")
        )
        if not path:
            return
        try:
            export_png(self._result.art, self.settings_panel.ascii_font(), path)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, tr("Ошибка экспорта"), str(error))
            return
        self.statusBar().showMessage(tr("Сохранено: {path}", path=path), 5000)

    def copy_ascii(self) -> None:
        if self._result is not None:
            QGuiApplication.clipboard().setText(self._result.art.text)
            self.statusBar().showMessage(tr("ASCII скопирован в буфер обмена"), 3000)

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
        preferences = self._preferences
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

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self._resume_after_minimize = self.animation_player.is_playing
                self.animation_player.pause()
            elif self._resume_after_minimize:
                self._resume_after_minimize = False
                self.animation_player.play()
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._resume_after_minimize = False
        self._render_timer.stop()
        self._squeeze_timer.stop()
        self.animation_player.shutdown()
        self._settings.save_preferences(
            AppPreferences(
                render_settings=self._current_settings(),
                font_family=self.settings_panel.font_family,
                font_preset=self.settings_panel.font_preset_key,
                font_size=self.settings_panel.font_size_value,
                grid_visible=self.settings_panel.grid_checkbox.isChecked(),
                processed_visible=self.processed_checkbox.isChecked(),
                last_directory=self._last_directory,
                language=current_language(),
                remember_settings=self._remember_settings,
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
