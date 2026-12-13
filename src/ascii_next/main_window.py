from __future__ import annotations

from dataclasses import replace
from importlib.resources import files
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
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .animation_export import GifExport, gif_canvas_size, gif_duration
from .app import application_icon
from .ascii_view import AsciiView
from .charsets import CHARSET_PRESETS, charset_preset_key
from .clipboard_media import pasted_media
from .controls import SqueezePopup, ZoomControl
from .engine import MAX_STILL_PREVIEW_EDGE, calculate_grid
from .exporters import MAX_PNG_PIXELS, export_png, export_text, png_canvas_size
from .file_dialogs import file_picker_options, image_export_options
from .frame_geometry import crop_frame, relative_crop, scale_frame
from .gif_export_flow import GifExportFlow
from .i18n import current_language, set_language, tr
from .icons import action_icon, crop_icon, squeeze_icon
from .image_io import (
    ANIMATED_IMAGE_EXTENSIONS,
    STILL_EXTENSIONS,
    VIDEO_EXTENSIONS,
    AnimationInfo,
    AnimationSource,
    ClipboardFile,
    DecodedFrame,
    PlaybackControllable,
    PlaybackSettings,
)
from .image_view import ImageView
from .media_labels import format_duration, format_fps, format_size
from .media_session import MediaLoad, MediaSessionController
from .models import RenderResult, RenderSettings
from .playback_controls import PlaybackControls
from .preview_playback import MAX_LIVE_FILTER_EDGE, PreviewPlaybackController
from .qt_locale import localize_qt
from .settings_dialog import AppSettingsDialog
from .settings_panel import SettingsPanel
from .settings_store import AppPreferences, SettingsStore
from .themes import Theme, ThemeManager, current_theme

_IMAGE_PATTERN = " ".join(f"*{extension}" for extension in sorted(STILL_EXTENSIONS))
_VIDEO_PATTERN = " ".join(f"*{extension}" for extension in sorted(VIDEO_EXTENSIONS))
_ANIMATION_PATTERN = " ".join(f"*{extension}" for extension in sorted(ANIMATED_IMAGE_EXTENSIONS))
_FORMAT_LABEL = ", ".join(
    extension[1:].upper() for extension in sorted(STILL_EXTENSIONS | VIDEO_EXTENSIONS)
)


def _file_filter() -> str:
    return (
        f"{tr('Изображения и видео')} ({_IMAGE_PATTERN} {_VIDEO_PATTERN});;"
        f"{tr('Изображения')} ({_IMAGE_PATTERN});;"
        f"{tr('Анимация и видео')} ({_ANIMATION_PATTERN} {_VIDEO_PATTERN});;{tr('Все файлы (*)')}"
    )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.updates = None
        self._image: Image.Image | None = None
        self._scaled_frame: Image.Image | None = None
        self._source_size: tuple[int, int] | None = None
        self._source_info: AnimationInfo | None = None
        self._source_byte_size: int | None = None
        self._source_path: Path | None = None
        self._from_clipboard = False
        self._clipboard_file: ClipboardFile | None = None
        self._result: RenderResult | None = None
        self._last_directory = str(Path.home())
        self._squeeze_horizontal = 1.0
        self._squeeze_vertical = 1.0
        self._animation_frame_index = -1
        self._animation_frame_serial = 0
        self._pending_frame: DecodedFrame | None = None
        self._ascii_zoom_percent = 100
        self._is_default_example = False
        self._settings = SettingsStore()
        self._presets = self._settings.presets()
        self._preferences = self._settings.load_preferences()
        self._remember_settings = self._preferences.remember_settings
        set_language(self._preferences.language)
        self._theme_key = self._settings.load_theme()
        self._themes = ThemeManager.for_app()
        self._themes.apply(self._theme_key)

        self.setWindowTitle("ASCII Next")
        self.setWindowIcon(application_icon())
        self.setMinimumSize(900, 650)
        self.resize(1320, 900)
        self.setAcceptDrops(True)

        self._media = MediaSessionController(self)
        self._media.loaded.connect(self._on_media_loaded)
        self._resume_after_open_error = False
        self._preview = PreviewPlaybackController(self)
        self._preview.renderRequested.connect(self._request_render)
        self._preview.presented.connect(self._on_result)

        self._squeeze_timer = QTimer(self)
        self._squeeze_timer.setSingleShot(True)
        self._squeeze_timer.setInterval(80)
        self._squeeze_timer.timeout.connect(self._refresh_scaled_frame)

        self._render_controller = self._preview.renderer
        self._render_controller.renderingError.connect(self._on_render_error)
        self._render_controller.busyChanged.connect(self._on_busy_changed)

        self.animation_player = self._preview.player
        self.animation_player.frameReady.connect(self._on_animation_frame)
        self.animation_player.framePresented.connect(self._update_frame_timing)
        self.animation_player.error.connect(self._on_animation_error)
        self.animation_player.playbackChanged.connect(self._on_playback_changed)

        self._gif_export = GifExportFlow(self)
        self._gif_export.changed.connect(self._update_export_actions)
        self._create_actions()
        self._build_interface()
        self._themes.changed.connect(self._apply_theme)
        self._apply_theme(current_theme())
        self._connect_signals()
        self._restore_state()
        self.retranslate()
        self._update_export_actions()

        resource = files("ascii_next").joinpath("assets/default_landscape.png")
        self._media.open(resource, example=True)

    def _create_actions(self) -> None:
        self.open_action = QAction(self)
        self.open_action.setShortcut("Ctrl+O")
        self.open_action.triggered.connect(self.open_file)

        self.export_text_action = QAction(self)
        self.export_text_action.setShortcut("Ctrl+S")
        self.export_text_action.triggered.connect(self.save_text)

        self.export_png_action = QAction(self)
        self.export_png_action.setShortcut("Ctrl+Shift+S")
        self.export_png_action.triggered.connect(self.save_png)

        self.export_gif_action = QAction(self)
        self.export_gif_action.triggered.connect(self.save_gif)

        self.paste_action = QAction(self)
        self.paste_action.setShortcut("Ctrl+V")
        self.paste_action.triggered.connect(self.paste_media)
        self.addAction(self.paste_action)

        self.copy_action = QAction(self)
        self.copy_action.setShortcut("Ctrl+Shift+C")
        self.copy_action.triggered.connect(self.copy_ascii)

        self.settings_action = QAction(self)
        self.settings_action.triggered.connect(self.show_settings)

        self.toolbar = QToolBar()
        self.toolbar.setMovable(False)
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(self.toolbar)
        self.toolbar.addAction(self.open_action)
        self.toolbar.addSeparator()
        self.toolbar.addAction(self.export_text_action)
        self.toolbar.addAction(self.export_png_action)
        self.toolbar.addAction(self.export_gif_action)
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
        self.settings_panel = SettingsPanel(self._presets)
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
        self.paste_button = QPushButton()
        self.paste_button.setObjectName("clipboardButton")
        self.paste_button.clicked.connect(self.paste_media)
        layout.addWidget(self.paste_button)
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
        self.crop_button.setIconSize(QSize(18, 18))
        self.crop_button.setFixedSize(34, 32)
        self.crop_button.setCheckable(True)
        self.crop_button.setEnabled(False)
        header.addWidget(self.crop_button)

        self.squeeze_popup = SqueezePopup(self)
        self.squeeze_button = QToolButton()
        self.squeeze_button.setObjectName("squeezeButton")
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
        self.source_metadata_label = QLabel()
        self.source_metadata_label.setObjectName("mutedLabel")
        self.source_metadata_label.setWordWrap(True)
        self.source_metadata_label.hide()
        layout.addWidget(self.source_metadata_label)
        self.image_view = ImageView()
        layout.addWidget(self.image_view, 1)
        zoom_layout = QHBoxLayout()
        self.original_zoom = ZoomControl()
        zoom_layout.addStretch(1)
        zoom_layout.addWidget(self.original_zoom)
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

        self.playback_controls = PlaybackControls()
        self.playback_controls.setVisible(False)
        layout.addWidget(self.playback_controls)

        self.ascii_view = AsciiView()
        self.ascii_view.setReadOnly(True)
        self.ascii_view.setUndoRedoEnabled(False)
        self.ascii_view.setLineWrapMode(AsciiView.LineWrapMode.NoWrap)
        self.ascii_view.setMinimumHeight(220)
        self.ascii_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.ascii_view, 1)
        zoom_layout = QHBoxLayout()
        self.ascii_zoom = ZoomControl(10, 400)
        zoom_layout.addStretch(1)
        zoom_layout.addWidget(self.ascii_zoom)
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
        self.playback_controls.playbackEdited.connect(self._playback_edited)

    def retranslate(self) -> None:
        localize_qt(current_language())
        if self.updates is not None:
            self.updates.retranslate()
        self.open_action.setText(tr("Открыть…"))
        self.export_text_action.setText(tr("Сохранить кадр как TXT…"))
        self.export_png_action.setText(tr("Сохранить кадр как PNG…"))
        self.export_gif_action.setText(tr("Сохранить GIF…"))
        self.paste_action.setText(tr("Вставить из буфера обмена"))
        self.paste_button.setText(self.paste_action.text())
        self.copy_action.setText(tr("Копировать ASCII"))
        self.settings_action.setText(tr("Настройки"))
        self.toolbar.setWindowTitle(tr("Основные действия"))
        self.drop_label.setText(tr("Перетащите изображение или видео сюда"))
        self.open_button.setText(tr("Выбрать файл…"))
        self.ascii_title.setText(tr("Предпросмотр ASCII"))
        self.playback_button.setToolTip(tr("Приостановить или продолжить воспроизведение"))
        self.processed_checkbox.setText(tr("Показать результат фильтров"))
        self.processed_checkbox.setAccessibleName(tr("Показать результат фильтров"))
        self.processed_checkbox.setToolTip(
            tr("Показывает, как фильтры меняют яркость исходного изображения.")
        )
        self.crop_button.setToolTip(tr("Кадрировать: перетащите рамку или её края"))
        self.crop_button.setAccessibleName(tr("Кадрировать изображение"))
        self.squeeze_button.setAccessibleName(tr("Масштаб по осям"))
        self._update_squeeze_tooltip()
        self.fit_button.setText(tr("Вписать"))
        self.ascii_view.setPlaceholderText(tr("Здесь появится ASCII-изображение"))
        self.settings_panel.retranslate()
        self.squeeze_popup.retranslate()
        self.playback_controls.retranslate()
        self.original_zoom.retranslate()
        self.ascii_zoom.retranslate()
        self._on_playback_changed(self.animation_player.is_playing)
        self._update_source_presentation()
        self._update_original_size_label()
        self._update_source_metadata()
        self._update_result_label()

    def show_settings(self) -> None:
        dialog = AppSettingsDialog(
            self, current_language(), self._remember_settings, self._theme_key
        )
        if not dialog.exec():
            return
        self._remember_settings = dialog.remember_settings
        selected_language = dialog.selected_language
        self._settings.save_app_options(selected_language, self._remember_settings)
        self._theme_key = dialog.selected_theme
        self._settings.save_theme(self._theme_key)
        self._themes.apply(self._theme_key)
        if selected_language != current_language():
            set_language(selected_language)
            self.retranslate()

    def _apply_theme(self, theme: Theme) -> None:
        self.open_action.setIcon(action_icon("open"))
        self.export_text_action.setIcon(action_icon("text"))
        self.export_png_action.setIcon(action_icon("png"))
        self.export_gif_action.setIcon(action_icon("gif"))
        self.copy_action.setIcon(action_icon("copy"))
        self.settings_action.setIcon(action_icon("settings"))
        self.image_view.apply_theme(theme)
        self.crop_button.setIcon(crop_icon())
        self.squeeze_button.setIcon(squeeze_icon())
        self.settings_panel.apply_theme()
        self._update_ascii_font()

    def show_about(self) -> None:
        QMessageBox.about(
            self,
            tr("О программе"),
            f"<h3>ASCII Next</h3><p>{tr('Генератор ASCII-арта из изображений и видео со встроенными инструментами обработки и живым предпросмотром.')}</p>"
            f"<p>{tr('Версия')} {__version__}</p><p>Python · PySide6 · OpenCV</p>",
        )

    def _update_source_presentation(self) -> None:
        self.original_title.setText(
            tr("Исходный кадр")
            if self.animation_player.source is not None
            else tr("Исходное изображение")
        )
        if self._is_default_example:
            self.file_label.setText(tr("Встроенный пейзаж с луной"))
            self.file_label.setToolTip(tr("Откройте или перетащите своё изображение или видео"))
            self.setWindowTitle(tr("Пейзаж с луной — ASCII Next"))
        elif self._from_clipboard:
            self.file_label.setText(tr("Буфер обмена"))
            self.file_label.setToolTip(tr("Из буфера обмена"))
            self.setWindowTitle(f"{tr('Буфер обмена')} — ASCII Next")
        elif self._source_path is not None:
            self.file_label.setText(self._source_path.name)
            self.file_label.setToolTip(str(self._source_path))
            self.setWindowTitle(f"{self._source_path.name} — ASCII Next")
        else:
            self.file_label.setText(_FORMAT_LABEL)
            self.setWindowTitle("ASCII Next")

    def _update_source_metadata(self) -> None:
        parts = []
        if (info := self._source_info) is not None:
            parts.append(info.kind)
            if info.fps is not None:
                fps = format_fps(info.fps)
                parts.append(
                    tr("В среднем {fps} FPS", fps=fps) if info.average_fps else f"{fps} FPS"
                )
            if info.duration is not None:
                parts.append(tr("Длительность: {time}", time=format_duration(info.duration)))
            if info.frame_count is not None:
                parts.append(tr("Кадров: {count}", count=info.frame_count))
        if self._source_byte_size is not None:
            parts.append(format_size(self._source_byte_size))
        self.source_metadata_label.setText(" · ".join(parts))
        self.source_metadata_label.setVisible(bool(parts))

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

    def _ascii_zoom_changed(self, percent: int) -> None:
        self._ascii_zoom_percent = percent
        self._update_ascii_font()

    def _playback_edited(self, settings: PlaybackSettings, restart: bool) -> None:
        try:
            self.animation_player.set_playback(settings, restart)
        except ValueError as error:
            self.statusBar().showMessage(str(error), 5000)
        else:
            if restart:
                self._preview.invalidate()

    def _crop_toggled(self, enabled: bool) -> None:
        self.image_view.set_crop_enabled(enabled)
        if self._scaled_frame is None:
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
            self.squeeze_button.setToolTip(tr("Масштаб по ширине и высоте"))
        else:
            self.squeeze_button.setToolTip(
                tr(
                    "Масштаб: ширина {horizontal:.0%}, высота {vertical:.0%}. Нажмите для настройки.",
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
        self._update_export_actions()
        self.result_label.setText(tr("Пересчёт…"))
        self._squeeze_timer.start()
        self.statusBar().showMessage(
            tr(
                "Масштаб: ширина {horizontal:.0%}, высота {vertical:.0%}",
                horizontal=horizontal,
                vertical=vertical,
            ),
            2500,
        )

    def _refresh_scaled_frame(self) -> None:
        image = self._pending_frame.image if self._pending_frame is not None else self._image
        if image is None:
            return
        self._scaled_frame = scale_frame(image, (self._squeeze_horizontal, self._squeeze_vertical))
        self.image_view.update_image(self._to_qimage(self._scaled_frame))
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
            tr("Приостановить воспроизведение") if playing else tr("Продолжить воспроизведение")
        )
        if self._result is not None:
            self._update_result_label()

    def _current_settings(self) -> RenderSettings:
        return self.settings_panel.settings()

    def _cell_aspect(self) -> float:
        return self.settings_panel.cell_aspect()

    def _render_source(self) -> Image.Image:
        if self._scaled_frame is None:
            raise ValueError(tr("Медиа не загружено."))
        return crop_frame(self._scaled_frame, self.image_view.crop_box())

    def _render_source_size(self) -> tuple[int, int]:
        if self._scaled_frame is None:
            raise ValueError(tr("Медиа не загружено."))
        crop_box = self.image_view.crop_box()
        if crop_box is None:
            return self._scaled_frame.size
        left, top, right, bottom = crop_box
        return right - left, bottom - top

    def _update_original_size_label(self) -> None:
        if self._image is None or self._scaled_frame is None or self._source_size is None:
            self.original_size_label.setText(tr("Медиа не загружено"))
            return
        text = f"{self._source_size[0]} × {self._source_size[1]} px"
        if self._image.size != self._source_size:
            text += tr(
                " · превью {width} × {height} px",
                width=self._image.width,
                height=self._image.height,
            )
        if self._scaled_frame.size != self._image.size:
            text += tr(
                " · масштаб {width} × {height} px",
                width=self._scaled_frame.width,
                height=self._scaled_frame.height,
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
        if self._scaled_frame is None:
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
        self._preview.edit()

    def _request_render(self) -> None:
        if self._scaled_frame is None:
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
            preview_edge=MAX_LIVE_FILTER_EDGE
            if self.animation_player.is_playing
            else MAX_STILL_PREVIEW_EDGE,
        )

    def _update_result_label(self) -> None:
        if self._result is not None:
            text = tr(
                "{columns} × {rows} символов · {elapsed:.1f} мс",
                columns=self._result.art.columns,
                rows=self._result.art.rows,
                elapsed=self._result.elapsed_ms,
            )
            fps = self.animation_player.actual_fps
            if self.animation_player.is_playing and fps is not None:
                text += tr(" · {fps:.1f} кадр/с", fps=fps)
            self.result_label.setText(text)
        elif self._scaled_frame is None:
            self.result_label.setText(tr("Файл не выбран"))
        else:
            self.result_label.setText(tr("Пересчёт…"))

    def _on_result(self, result: RenderResult) -> None:
        if self._pending_frame is not None:
            frame, self._pending_frame = self._pending_frame, None
            self._image = frame.image
            self._animation_frame_index = frame.index
            self._animation_frame_serial += 1
            self.image_view.update_image(self._to_qimage(self._scaled_frame))
            self._update_original_size_label()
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
            elif self._scaled_frame is not None:
                target_rect = QRectF(0, 0, self._scaled_frame.width, self._scaled_frame.height)
            else:
                target_rect = None
            self.image_view.set_processed_image(qimage, target_rect)
        else:
            self.image_view.set_processed_image(None)
        self._update_result_label()
        if self.statusBar().currentMessage() == tr("Обработка…"):
            self.statusBar().showMessage(tr("Готово"), 2500)
        self._update_export_actions()

    def _update_frame_timing(self) -> None:
        result = self._result
        player = self.animation_player
        if result is not None:
            self.result_label.setToolTip(
                tr(
                    "Декодирование {decode:.1f} мс · ASCII {ascii:.1f} мс · фильтры {preview:.1f} мс · "
                    "интерфейс {paint:.1f} мс · всего {total:.1f} мс",
                    decode=player.decode_ms,
                    ascii=result.ascii_ms,
                    preview=result.preview_ms,
                    paint=player.presentation_ms,
                    total=player.total_ms,
                )
            )

    def _on_render_error(self, message: str) -> None:
        self._result = None
        self.image_view.set_processed_image(None)
        self.result_label.setText(tr("Не удалось обновить предпросмотр. Проверьте настройки."))
        self.statusBar().showMessage(tr("Ошибка: {message}", message=message), 6000)
        self._update_export_actions()
        self.animation_player.abandon_frame()
        if self.animation_player.source is not None:
            self.animation_player.pause()

    def _on_busy_changed(self, busy: bool) -> None:
        if busy and not self.statusBar().currentMessage():
            self.statusBar().showMessage(tr("Обработка…"))

    def _update_export_actions(self) -> None:
        enabled = self._result is not None
        self.export_text_action.setEnabled(enabled)
        self.export_png_action.setEnabled(enabled)
        animated = isinstance(self.animation_player.source, PlaybackControllable)
        self.export_gif_action.setVisible(animated)
        self.export_gif_action.setEnabled(enabled and animated and not self._gif_export.busy)
        self.copy_action.setEnabled(enabled)

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            tr("Открыть изображение или видео"),
            self._last_directory,
            _file_filter(),
            options=file_picker_options(),
        )
        if path:
            self.load_path(path)

    def paste_media(self) -> None:
        try:
            media = pasted_media(QGuiApplication.clipboard())
            if isinstance(media, Image.Image):
                self._media.cancel()
                self._resume_after_open_error = False
                self._set_still_image(None, media, from_clipboard=True)
            elif media is not None:
                self.load_path(media)
            else:
                self.statusBar().showMessage(tr("В буфере обмена нет изображения или файла."), 4500)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr("Не удалось вставить из буфера обмена"), str(error))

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

    def _set_source_details(
        self, path: Path | None, *, example: bool = False, from_clipboard: bool = False
    ) -> None:
        self._is_default_example = example
        self._from_clipboard = from_clipboard
        self._source_path = path
        self._result = None
        self._pending_frame = None
        self.result_label.setToolTip("")
        if path is not None and not example and not from_clipboard:
            self._last_directory = str(path.parent)
        self._update_source_presentation()
        self.ascii_view.clear()
        self._update_export_actions()

    def _set_still_image(
        self,
        path: Path | None,
        image: Image.Image,
        *,
        example: bool = False,
        from_clipboard: bool = False,
        byte_size: int | None = None,
    ) -> None:
        self.animation_player.stop()
        self._clipboard_file = None
        self._preview.invalidate()
        self._image = image
        self._source_size = image.size
        self._source_info = None
        self._source_byte_size = byte_size
        self._scaled_frame = image
        self._animation_frame_index = -1
        self._animation_frame_serial = 0
        self._set_source_details(path, example=example, from_clipboard=from_clipboard)
        self._reset_squeeze()
        self.playback_button.setVisible(False)
        self.playback_controls.setVisible(False)

        self.image_view.set_image(self._to_qimage(image))
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(True)
        self.squeeze_button.setEnabled(True)
        self.image_view.set_grid_visible(self.settings_panel.grid_checkbox.isChecked())
        self._update_original_size_label()
        self._update_source_metadata()
        self.result_label.setText(tr("Выполняется преобразование…"))
        # A newly loaded image is ready to render. Only rapid edits need debouncing.
        self._request_render()

    def _set_animation(
        self,
        path: Path,
        source: AnimationSource,
        clipboard_file: ClipboardFile | None,
        byte_size: int | None,
    ) -> None:
        self._preview.invalidate()
        self._image = None
        self._scaled_frame = None
        self._source_size = source.info.source_size
        self._source_info = source.info
        self._source_byte_size = byte_size
        self._animation_frame_index = -1
        self._animation_frame_serial = 0
        self._clipboard_file = clipboard_file
        self._set_source_details(path, from_clipboard=clipboard_file is not None)
        self._reset_squeeze()
        self.image_view.set_image(QImage())
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(False)
        self.squeeze_button.setEnabled(False)
        self.playback_button.setVisible(True)
        controllable = isinstance(source, PlaybackControllable)
        self.playback_controls.setVisible(controllable)
        if controllable:
            self.playback_controls.configure(source.info.duration, source.playback.output_fps)
        self.original_size_label.setText(
            f"{source.info.source_size[0]} × {source.info.source_size[1]} px · "
            + tr("декодирование…")
        )
        self.result_label.setText(tr("Загрузка первого кадра…"))
        self.animation_player.set_source(source)
        self._update_source_presentation()
        self._update_source_metadata()
        self._update_export_actions()

    def load_path(self, path: str | Path | ClipboardFile) -> bool:
        self._resume_after_open_error |= self.animation_player.is_playing
        self._preview.invalidate()
        self.animation_player.abandon_frame()
        self.animation_player.pause()
        self._result = None
        self._update_export_actions()
        self.statusBar().showMessage(tr("Открытие файла…"))
        return self._media.open(path if isinstance(path, ClipboardFile) else Path(path))

    def _on_media_loaded(self, result: MediaLoad) -> None:
        resume, self._resume_after_open_error = self._resume_after_open_error, False
        self.statusBar().clearMessage()
        if result.error is not None:
            if result.example:
                self.statusBar().showMessage(tr("Демонстрация недоступна."))
                return
            QMessageBox.critical(
                self, tr("Не удалось открыть файл"), f"{result.path}\n\n{result.error}"
            )
            if resume:
                self.animation_player.play()
            self._schedule_render()
        elif isinstance(result.content, Image.Image):
            self._set_still_image(
                result.path if result.clipboard_file is None else None,
                result.content,
                example=result.example,
                from_clipboard=result.clipboard_file is not None,
                byte_size=result.byte_size,
            )
            if result.example and self._presets.invalid_count:
                self.statusBar().showMessage(
                    tr("Не удалось загрузить некоторые сохранённые пресеты."), 8000
                )
        elif result.content is not None:
            self._set_animation(
                result.path, result.content, result.clipboard_file, result.byte_size
            )
            if self.isMinimized():
                self._preview.set_minimized(True)

    def _on_animation_frame(self, frame: DecodedFrame) -> None:
        source = self.animation_player.source
        if source is None:
            return
        if source.info is not self._source_info:
            self._source_info = source.info
            self._update_source_metadata()
        if (
            isinstance(source, PlaybackControllable)
            and source.info.duration is not None
            and self.playback_controls.settings().end is None
        ):
            self.playback_controls.configure(
                source.info.duration, source.playback.output_fps, source.playback.speed
            )
        self._squeeze_timer.stop()
        first_frame = self._image is None
        previous_size = self._scaled_frame.size if self._scaled_frame is not None else None
        self._source_size = source.info.source_size
        self._scaled_frame = scale_frame(
            frame.image, (self._squeeze_horizontal, self._squeeze_vertical)
        )
        if first_frame:
            self.image_view.set_image(self._to_qimage(self._scaled_frame))
            self.crop_button.setEnabled(True)
            self.squeeze_button.setEnabled(True)
            self.image_view.set_grid_visible(self.settings_panel.grid_checkbox.isChecked())
        elif self._scaled_frame.size != previous_size:
            self.image_view.update_image(self._to_qimage(self._scaled_frame))
        self._pending_frame = frame
        count = source.info.frame_count
        tooltip = (
            tr(
                "{kind}: кадр {index} из {count}. Нажмите для паузы или продолжения.",
                kind=source.info.kind,
                index=frame.index + 1,
                count=count,
            )
            if count is not None
            else tr("{kind}: кадр {index}", kind=source.info.kind, index=frame.index + 1)
        )
        self.playback_button.setToolTip(tooltip)
        self._preview.frame()

    def _on_animation_error(self, message: str) -> None:
        self.animation_player.stop()
        self._clipboard_file = None
        self._preview.invalidate()
        self._squeeze_timer.stop()
        self._render_controller.invalidate()
        self._image = None
        self._scaled_frame = None
        self._source_size = None
        self._source_info = None
        self._source_byte_size = None
        self._update_source_metadata()
        self._pending_frame = None
        self._result = None
        self.image_view.set_image(QImage())
        self.crop_button.setChecked(False)
        self.crop_button.setEnabled(False)
        self.squeeze_button.setEnabled(False)
        self.squeeze_popup.hide()
        self.playback_button.setVisible(False)
        self.playback_controls.setVisible(False)
        self._update_original_size_label()
        self._update_export_actions()
        self._update_source_presentation()
        self.result_label.setText(tr("Воспроизведение остановлено"))
        QMessageBox.critical(self, tr("Ошибка предпросмотра"), message)

    def _export_stem(self) -> str:
        if self._source_path is None or self._from_clipboard:
            return "ascii"
        return self._source_path.stem

    def save_gif(self) -> None:
        source, path = self.animation_player.source, self._source_path
        if (
            not isinstance(source, PlaybackControllable)
            or path is None
            or self._scaled_frame is None
            or self._gif_export.busy
        ):
            return
        suggested = Path(self._last_directory) / f"{self._export_stem()}_ascii.gif"
        theme = current_theme()
        box = self.image_view.crop_box()
        crop = relative_crop(box, self._scaled_frame.size) if box is not None else None
        request = GifExport(
            source=self._clipboard_file or path,
            destination=suggested,
            playback=source.playback,
            render=self._current_settings(),
            font=self.settings_panel.ascii_font(),
            cell_aspect=self._cell_aspect(),
            foreground=theme.text,
            background=theme.preview,
            transparent=False,
            scale=(self._squeeze_horizontal, self._squeeze_vertical),
            crop=crop,
        )
        duration = gif_duration(request.playback, source.info.duration)
        try:
            size = gif_canvas_size(request, self._render_source_size())
        except ValueError as error:
            QMessageBox.critical(self, tr("Ошибка экспорта"), str(error))
            return
        options = self._gif_export.options(size, duration)
        if options is None:
            return
        output = self._gif_export.select_destination(suggested)
        if not output or source is not self.animation_player.source:
            return
        self._gif_export.start(
            replace(
                request,
                destination=output,
                transparent=options.transparent,
                resolution=options.resolution,
            ),
            duration_known=duration is not None,
        )

    def save_text(self) -> None:
        if self._result is None:
            return
        art = self._result.art
        stem = self._export_stem()
        suggested = str(Path(self._last_directory) / f"{stem}_ascii.txt")
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Сохранить ASCII"),
            suggested,
            tr("Текстовый файл (*.txt)"),
            options=file_picker_options(),
        )
        if not path:
            return
        try:
            export_text(art, path)
        except OSError as error:
            QMessageBox.critical(self, tr("Ошибка экспорта"), str(error))
            return
        self.statusBar().showMessage(tr("Сохранено: {path}", path=path), 5000)

    def save_png(self) -> None:
        if self._result is None:
            return
        font = self.settings_panel.ascii_font()
        art = self._result.art
        options = image_export_options(
            self, tr("Сохранить PNG"), png_canvas_size(art, font), MAX_PNG_PIXELS
        )
        if options is None:
            return
        stem = self._export_stem()
        suggested = str(Path(self._last_directory) / f"{stem}_ascii.png")
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("Сохранить PNG"),
            suggested,
            tr("Изображение PNG (*.png)"),
            options=file_picker_options(),
        )
        if not path:
            return
        if Path(path).suffix.lower() != ".png":
            QMessageBox.warning(
                self, tr("Ошибка экспорта"), tr("Укажите имя файла с расширением .png.")
            )
            return
        try:
            export_png(art, font, path, resolution=options.resolution)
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
        if (editor := preferences.editor) is not None:
            render = editor.render
            charset = editor.charset_preset
            if charset == "custom":
                charset = None
            elif charset not in CHARSET_PRESETS or CHARSET_PRESETS[charset][1] != render.charset:
                charset = charset_preset_key(render.charset)
            self.settings_panel.apply_editor_settings(
                replace(editor, charset_preset=charset),
                preferences.editor_preset,
                restore=True,
            )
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
            self._preview.set_minimized(self.isMinimized())
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._squeeze_timer.stop()
        self._media.shutdown()
        self._gif_export.cancel()
        self._preview.shutdown()
        self._clipboard_file = None
        editor = self.settings_panel.editor_settings()
        self._settings.save_preferences(
            AppPreferences(
                editor=editor,
                processed_visible=self.processed_checkbox.isChecked(),
                last_directory=self._last_directory,
                language=current_language(),
                remember_settings=self._remember_settings,
                editor_preset=self.settings_panel.preset_key,
            )
        )
        self._settings.save_geometry(
            self.saveGeometry(),
            self.main_splitter.saveState(),
            self.right_splitter.saveState(),
        )
        self._settings.sync()
        super().closeEvent(event)
