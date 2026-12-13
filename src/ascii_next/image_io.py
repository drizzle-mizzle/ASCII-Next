from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .i18n import tr
from .media.animated_image import ClipboardFile as ClipboardFile
from .media.animated_image import ImageAnimationSource as ImageAnimationSource
from .media.pixels import MAX_IMAGE_EDGE as MAX_IMAGE_EDGE
from .media.pixels import MAX_IMAGE_FILE_BYTES as MAX_IMAGE_FILE_BYTES
from .media.pixels import MAX_IMAGE_PIXELS as MAX_IMAGE_PIXELS
from .media.pixels import TRANSPARENT_BACKGROUND as TRANSPARENT_BACKGROUND
from .media.pixels import normalize_still_image as normalize_still_image
from .media.pixels import validate_file_size
from .media.playback import MAX_ANIMATION_FPS as MAX_ANIMATION_FPS
from .media.playback import MIN_FRAME_INTERVAL as MIN_FRAME_INTERVAL
from .media.playback import AnimationInfo as AnimationInfo
from .media.playback import AnimationSource as AnimationSource
from .media.playback import DecodedFrame as DecodedFrame
from .media.playback import PlaybackControllable as PlaybackControllable
from .media.playback import PlaybackSettings as PlaybackSettings
from .media.video import VideoSource as VideoSource

VIDEO_EXTENSIONS = frozenset(
    {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".wmv"}
)
ANIMATED_IMAGE_EXTENSIONS = frozenset({".apng", ".avif", ".gif", ".png", ".webp"})
STILL_EXTENSIONS = ANIMATED_IMAGE_EXTENSIONS | {".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
_TIMED_FORMATS = frozenset({"AVIF", "GIF", "PNG", "WEBP"})


def _open_image(path: Path) -> Image.Image:
    with path.open("rb") as file:
        header = file.read(64)
    # Pillow reads the compressed WebP and AVIF buffers into memory before decoding them.
    if header[8:12] == b"WEBP" or (
        header[4:8] == b"ftyp" and any(brand in header[8:64] for brand in (b"avif", b"avis"))
    ):
        validate_file_size(path, MAX_IMAGE_FILE_BYTES, tr("Файл изображения"))
    return Image.open(path)


def load_image(path: str | Path) -> Image.Image:
    path = Path(path)
    validate_file_size(path, MAX_IMAGE_FILE_BYTES, tr("Файл изображения"))
    with _open_image(path) as source:
        return normalize_still_image(source)


def load_media(
    path: str | Path | ClipboardFile,
    *,
    loop: bool = True,
    cancelled: Callable[[], bool] | None = None,
) -> Image.Image | AnimationSource:
    clipboard_file = path if isinstance(path, ClipboardFile) else None
    path = clipboard_file.path if clipboard_file is not None else Path(path)
    validate_file_size(path)
    try:
        image = _open_image(path)
    except UnidentifiedImageError:
        if path.suffix.lower() not in VIDEO_EXTENSIONS:
            raise
        video = VideoSource(path, loop=loop)
        if video.info.frame_count != 1:
            return video
        try:
            return video.read_next().image
        finally:
            video.close()
    try:
        animated = image.format in _TIMED_FORMATS and getattr(image, "is_animated", False)
        if animated:
            source = ImageAnimationSource(
                image, loop=loop, cancelled=cancelled, clipboard_file=clipboard_file
            )
            if source.info.frame_count > 1:
                return source
            image.seek(source._first)
        validate_file_size(path, MAX_IMAGE_FILE_BYTES, tr("Файл изображения"))
        still = normalize_still_image(image)
    except Exception:
        image.close()
        raise
    image.close()
    return still


def open_animation(
    path: str | Path | ClipboardFile,
    *,
    loop: bool = True,
    cancelled: Callable[[], bool] | None = None,
) -> AnimationSource:
    media = load_media(path, loop=loop, cancelled=cancelled)
    if isinstance(media, AnimationSource):
        return media
    media.close()
    raise ValueError(tr("В файле нет кадров анимации."))
