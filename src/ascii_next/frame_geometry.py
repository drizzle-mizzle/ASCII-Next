from __future__ import annotations

from PIL import Image

CropBox = tuple[int, int, int, int]
RelativeCrop = tuple[float, float, float, float]


def scale_frame(image: Image.Image, scale: tuple[float, float]) -> Image.Image:
    horizontal, vertical = scale
    size = (max(1, round(image.width * horizontal)), max(1, round(image.height * vertical)))
    return image if size == image.size else image.resize(size, Image.Resampling.LANCZOS)


def relative_crop(box: CropBox, size: tuple[int, int]) -> RelativeCrop:
    left, top, right, bottom = box
    width, height = size
    return left / width, top / height, right / width, bottom / height


def pixel_crop(box: RelativeCrop, size: tuple[int, int]) -> CropBox:
    left, top, right, bottom = box
    width, height = size
    x, y = min(width - 1, round(left * width)), min(height - 1, round(top * height))
    return x, y, max(x + 1, round(right * width)), max(y + 1, round(bottom * height))


def crop_frame(image: Image.Image, box: CropBox | None) -> Image.Image:
    return image if box is None else image.crop(box)
