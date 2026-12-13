from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtGui import QClipboard, QImage

from .i18n import tr
from .image_io import (
    MAX_IMAGE_EDGE,
    MAX_IMAGE_FILE_BYTES,
    MAX_IMAGE_PIXELS,
    ClipboardFile,
    normalize_still_image,
)

_ENCODED_IMAGES = {
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/avif": ".avif",
    "image/apng": ".apng",
    "image/png": ".png",
}


def pasted_media(clipboard: QClipboard) -> Path | ClipboardFile | Image.Image | None:
    mime = clipboard.mimeData()
    if mime is None:
        return None
    for url in mime.urls():
        if url.isLocalFile():
            file = Path(url.toLocalFile())
            if file.is_file():
                return file
    for mimetype, suffix in _ENCODED_IMAGES.items():
        if mime.hasFormat(mimetype):
            payload = mime.data(mimetype)
            if payload.size() > MAX_IMAGE_FILE_BYTES:
                raise ValueError(tr("Изображение из буфера обмена слишком велико."))
            if not payload.isEmpty():
                return ClipboardFile(suffix, bytes(payload))
    image = clipboard.image()
    if image.isNull():
        return None
    width, height = image.width(), image.height()
    if max(width, height) > MAX_IMAGE_EDGE or width * height > MAX_IMAGE_PIXELS:
        raise ValueError(tr("Изображение из буфера обмена слишком велико."))
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    source = Image.frombytes("RGBA", (width, height), bytes(rgba.constBits()))
    return normalize_still_image(source)
