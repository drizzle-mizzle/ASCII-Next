from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from dataclasses import replace as replace_fields
from os import replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event
from time import monotonic

import numpy as np
from PIL import GifImagePlugin, Image, ImageChops
from PySide6.QtCore import QObject, QRunnable, Qt, Signal, Slot
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage

from .background import WorkerResults, background_pool, worker_results
from .engine import RenderCancelled, calculate_grid, render_ascii
from .exporters import (
    EXPORT_PADDING,
    MAX_GIF_PIXELS,
    fit_export_rect,
    paint_ascii,
    valid_export_size,
)
from .frame_geometry import RelativeCrop, crop_frame, pixel_crop, scale_frame
from .i18n import tr
from .image_io import (
    AnimationSource,
    ClipboardFile,
    DecodedFrame,
    PlaybackControllable,
    PlaybackSettings,
    open_animation,
)
from .models import RenderSettings


@dataclass(frozen=True, slots=True)
class GifExport:
    source: Path | ClipboardFile
    destination: Path
    playback: PlaybackSettings
    render: RenderSettings
    font: QFont
    cell_aspect: float
    foreground: str
    background: str
    transparent: bool
    scale: tuple[float, float] = (1, 1)
    crop: RelativeCrop | None = None
    resolution: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class GifExportProgress:
    percent: int | None
    bytes_written: int
    estimated_bytes: int | None = None


@dataclass(frozen=True, slots=True)
class GifExportResult:
    cancelled: bool
    error: str | None
    byte_size: int | None


def gif_duration(playback: PlaybackSettings, source_duration: float | None) -> float | None:
    end = playback.end if playback.end is not None else source_duration
    return (end - playback.start) / playback.speed if end is not None else None


def _working_frame(
    frame: DecodedFrame, request: GifExport
) -> tuple[Image.Image, Image.Image | None]:
    image = scale_frame(frame.image, request.scale)
    box = pixel_crop(request.crop, image.size) if request.crop is not None else None
    alpha = None
    if request.transparent and frame.alpha is not None:
        alpha = crop_frame(scale_frame(frame.alpha, request.scale), box)
    return crop_frame(image, box), alpha


def _export_frames(
    source: AnimationSource, playback: PlaybackSettings, cancelled: Callable[[], bool] | None
) -> Iterator[DecodedFrame]:
    # For unknown-length video, EOF can shorten the last sampled frame's hold.
    pending = None
    elapsed = 0.0
    while True:
        if cancelled is not None and cancelled():
            raise RenderCancelled
        try:
            frame = source.read_next()
        except EOFError:
            break
        if source.info.duration is not None and pending is None:
            yield frame
            continue
        if pending is not None:
            yield pending
            elapsed += pending.duration
        pending = frame
    if pending is not None:
        duration = source.info.duration
        if duration is not None:
            remaining = (duration - playback.start) / playback.speed - elapsed
            if remaining <= 0:
                return
            pending = replace_fields(pending, duration=min(pending.duration, remaining))
        yield pending


def gif_canvas_size(request: GifExport, size: tuple[int, int]) -> tuple[int, int]:
    columns, rows = calculate_grid(size, request.render.columns, request.cell_aspect)
    metrics = QFontMetrics(request.font)
    widest_cell = max(metrics.horizontalAdvance(char) for char in request.render.charset)
    width = max(1, widest_cell) * columns
    height = rows * max(1, metrics.lineSpacing())
    return width + 2 * EXPORT_PADDING, height + 2 * EXPORT_PADDING


def _palette(request: GifExport) -> list[int]:
    background = QColor(request.background).getRgb()[:3]
    foreground = QColor(request.foreground).getRgb()[:3]
    return [
        round(start + (end - start) * level / 255)
        for level in range(256)
        for start, end in zip(background, foreground, strict=True)
    ]


def _gif_frame(
    request: GifExport,
    image: Image.Image,
    alpha: Image.Image | None,
    canvas: QImage,
    natural_size: tuple[int, int],
    palette: list[int],
    cancelled: Callable[[], bool] | None,
) -> Image.Image:
    art = render_ascii(image, request.render, request.cell_aspect, cancelled=cancelled)
    canvas.fill(Qt.GlobalColor.transparent)
    paint_ascii(canvas, art, request.font, QColor(request.foreground), natural_size)
    pixels = np.frombuffer(canvas.constBits(), dtype=np.uint8).reshape(
        canvas.height(), canvas.width(), 4
    )
    mask = Image.fromarray(pixels[:, :, 3])
    if request.transparent:
        if alpha is not None:
            rect = fit_export_rect(
                (canvas.width(), canvas.height()), natural_size, EXPORT_PADDING
            ).toAlignedRect()
            stencil = Image.new("L", (canvas.width(), canvas.height()))
            stencil.paste(
                alpha.resize((rect.width(), rect.height()), Image.Resampling.LANCZOS),
                (rect.x(), rect.y()),
            )
            mask = ImageChops.multiply(mask, stencil)
        mask = mask.point([0] * 128 + [255] * 128)
    mask.putpalette(palette)
    return mask


def export_gif(
    request: GifExport,
    cancelled: Callable[[], bool] | None = None,
    progress: Callable[[GifExportProgress], None] | None = None,
) -> int:
    source_path = (
        request.source.path if isinstance(request.source, ClipboardFile) else request.source
    )
    if source_path.resolve() == request.destination.resolve():
        raise ValueError(tr("Выберите другое имя для экспортируемого GIF."))
    request.render.validate()
    source = open_animation(request.source, loop=False, cancelled=cancelled)
    temporary = None
    try:
        if isinstance(source, PlaybackControllable):
            source.set_playback(request.playback, restart=True)
        length = gif_duration(request.playback, source.info.duration)
        palette = _palette(request)
        options = {"transparency": 0} if request.transparent else {}
        elapsed, ticks, frame_count = 0.0, 0, 0
        last_report = float("-inf")
        with NamedTemporaryFile(
            dir=request.destination.parent, suffix=".gif", delete=False
        ) as file:
            temporary = Path(file.name)
            canvas = None
            for decoded in _export_frames(source, request.playback, cancelled):
                elapsed += decoded.duration
                delay = round(elapsed * 100) - ticks
                # GIF delays are in centiseconds. Skip samples that would extend the clip.
                if delay <= 0 and canvas is not None:
                    continue
                delay = max(1, delay)
                image, alpha = _working_frame(decoded, request)
                first = canvas is None
                if first:
                    work_size = image.size
                    natural_size = gif_canvas_size(request, work_size)
                    size = natural_size if request.resolution is None else request.resolution
                    if not valid_export_size(size, MAX_GIF_PIXELS):
                        raise ValueError(tr("Размер GIF слишком велик. Уменьшите разрешение."))
                    canvas = QImage(*size, QImage.Format.Format_RGBA8888)
                    if canvas.isNull():
                        raise OSError(tr("Не удалось создать кадр GIF."))
                if image.size != work_size:
                    image = image.resize(work_size, Image.Resampling.LANCZOS)
                frame = _gif_frame(request, image, alpha, canvas, natural_size, palette, cancelled)
                if first:
                    blocks, _ = GifImagePlugin.getheader(
                        frame, info={"loop": 0, "optimize": False, **options}
                    )
                    file.writelines(blocks)
                    header_bytes = file.tell()
                frame_count += 1
                ticks += delay
                while delay:
                    piece = min(delay, 65535)
                    file.writelines(
                        GifImagePlugin.getdata(frame, duration=piece * 10, disposal=2, **options)
                    )
                    delay -= piece
                now = monotonic()
                if progress is not None and now - last_report >= 0.25:
                    written = file.tell()
                    percent = min(99, int(elapsed / length * 100)) if length else None
                    estimate = None
                    if length and elapsed > 0 and frame_count >= 3:
                        estimated_frames = round(
                            (written - header_bytes) * max(1, length / elapsed)
                        )
                        estimate = header_bytes + estimated_frames + 1
                    progress(GifExportProgress(percent, written, estimate))
                    last_report = now
            if canvas is None:
                raise ValueError(tr("В файле нет кадров анимации."))
            file.write(b";")
            byte_size = file.tell()
        if cancelled is not None and cancelled():
            raise RenderCancelled
        replace(temporary, request.destination)
        return byte_size
    finally:
        try:
            source.close()
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


class GifExportTask(QRunnable):
    def __init__(
        self, request: GifExport, cancel: Event, owner: object, results: WorkerResults
    ) -> None:
        super().__init__()
        self.request = request
        self.cancel = cancel
        self.owner = owner
        self.results = results

    @Slot()
    def run(self) -> None:
        error = None
        cancelled = False
        byte_size = None
        try:
            byte_size = export_gif(
                self.request,
                cancelled=self.cancel.is_set,
                progress=lambda value: self.results.finished.emit((self.owner, value, None)),
            )
        except (RenderCancelled, InterruptedError):
            cancelled = True
        except Exception as failure:
            cancelled = self.cancel.is_set()
            if not cancelled:
                error = str(failure)
        self.results.finished.emit((self.owner, None, GifExportResult(cancelled, error, byte_size)))


class GifExportController(QObject):
    progress = Signal(object)
    finished = Signal(object)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._pool = background_pool("gifExportPool")
        self._results = worker_results(self._pool)
        self._results.finished.connect(self._receive, Qt.ConnectionType.QueuedConnection)
        self._owner = object()
        self._cancel: Event | None = None

    @property
    def busy(self) -> bool:
        return self._cancel is not None

    def start(self, request: GifExport) -> None:
        if not self.busy:
            self._cancel = Event()
            self._pool.start(GifExportTask(request, self._cancel, self._owner, self._results))

    def cancel(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    @Slot(object)
    def _receive(self, payload: object) -> None:
        owner, value, outcome = payload
        if owner is self._owner and self._cancel is not None:
            if value is not None:
                self.progress.emit(value)
            else:
                self._cancel = None
                self.finished.emit(outcome)
