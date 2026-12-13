from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

from ..i18n import tr
from ..setting_specs import is_finite_number

TRANSPARENT_BACKGROUND = (16, 18, 22, 255)

MAX_IMAGE_EDGE = 16_384
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_FILE_BYTES = 256 * 1024**2
MAX_VIDEO_EDGE = 8_192
MAX_VIDEO_PIXELS = 7680 * 4320
MAX_ANIMATION_WORKING_EDGE = 1280


def validate_file_size(path: Path, maximum: int | None = None, label: str = "") -> None:
    size = path.stat().st_size
    if size == 0:
        raise ValueError(tr("Файл пуст."))
    if maximum is not None and size > maximum:
        raise ValueError(
            tr(
                "{label} слишком большой: {size:.1f} МиБ. Лимит — {maximum:.0f} МиБ.",
                label=label,
                size=size / 1024**2,
                maximum=maximum / 1024**2,
            )
        )


def validate_dimensions(
    size: tuple[int, int], maximum_edge: int, maximum_pixels: int, label: str
) -> None:
    width, height = size
    if not all(is_finite_number(value) and value > 0 for value in size):
        raise ValueError(tr("{label} имеет некорректные размеры.", label=label))
    if max(width, height) > maximum_edge:
        raise ValueError(
            tr(
                "{label} имеет разрешение {width} × {height} px. "
                "Максимум по любой стороне — {maximum} px.",
                label=label,
                width=width,
                height=height,
                maximum=maximum_edge,
            )
        )
    if width * height > maximum_pixels:
        raise ValueError(
            tr(
                "{label} содержит слишком много пикселей: {pixels:.1f} Мп. "
                "Лимит — {maximum:.1f} Мп для защиты памяти.",
                label=label,
                pixels=width * height / 1_000_000,
                maximum=maximum_pixels / 1_000_000,
            )
        )


def working_size(size: tuple[int, int], maximum_edge: int) -> tuple[int, int]:
    width, height = size
    scale = min(1.0, maximum_edge / max(size))
    return max(1, round(width * scale)), max(1, round(height * scale))


def normalized_pixels(
    image: Image.Image, maximum_edge: int | None = None
) -> tuple[Image.Image, Image.Image | None]:
    target = working_size(image.size, maximum_edge) if maximum_edge is not None else image.size
    has_alpha = "A" in image.getbands() or "transparency" in image.info
    pixels = image.convert("RGBA" if has_alpha else "RGB")
    if pixels.size != target:
        pixels = pixels.resize(target, Image.Resampling.LANCZOS)
    if not has_alpha:
        return pixels, None
    alpha = pixels.getchannel("A")
    background = Image.new("RGBA", pixels.size, TRANSPARENT_BACKGROUND)
    background.alpha_composite(pixels)
    return background.convert("RGB"), alpha if alpha.getextrema() != (255, 255) else None


def normalize_still_image(source: Image.Image) -> Image.Image:
    validate_dimensions(source.size, MAX_IMAGE_EDGE, MAX_IMAGE_PIXELS, tr("Изображение"))
    image = ImageOps.exif_transpose(source)
    image.load()
    return normalized_pixels(image)[0]
