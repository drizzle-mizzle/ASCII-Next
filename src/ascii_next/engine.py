from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import replace

import cv2
import numpy as np
from PIL import Image

from .i18n import tr
from .models import Algorithm, AsciiArt, DitherMethod, RenderSettings, Resampling

_RESAMPLING = {
    Resampling.AREA: cv2.INTER_AREA,
    Resampling.LANCZOS: cv2.INTER_LANCZOS4,
    Resampling.NEAREST: cv2.INTER_NEAREST,
}
_LUMINANCE_WEIGHTS = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)

CancellationCheck = Callable[[], bool]
MAX_STILL_PREVIEW_EDGE = 1400


class RenderCancelled(Exception):
    """Interrupt rendering when a newer request supersedes the active one."""


def _check_cancelled(cancelled: CancellationCheck | None) -> None:
    if cancelled is not None and cancelled():
        raise RenderCancelled


def calculate_grid(
    image_size: tuple[int, int], columns: int, cell_aspect: float
) -> tuple[int, int]:
    """Return columns and rows, correcting for character cell proportions."""
    width, height = image_size
    if width <= 0 or height <= 0:
        raise ValueError(tr("Изображение имеет некорректные размеры."))
    if columns < 1:
        raise ValueError(tr("Ширина ASCII должна быть положительной."))
    if not math.isfinite(cell_aspect) or cell_aspect <= 0:
        raise ValueError(tr("Некорректные пропорции символа."))

    rows = max(1, round(columns * height / width * cell_aspect))
    if rows > 5000:
        raise ValueError(tr("Результат слишком высокий. Уменьшите ширину в символах."))
    return columns, rows


def _prepare_tone(image: Image.Image, settings: RenderSettings, rows: int) -> np.ndarray:
    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    resized = cv2.resize(
        rgb,
        (settings.columns, rows),
        interpolation=_RESAMPLING[settings.resampling],
    )

    srgb = resized.astype(np.float32) / 255.0
    linear = np.where(
        srgb <= 0.04045,
        srgb / 12.92,
        ((srgb + 0.055) / 1.055) ** 2.4,
    )
    luminance = np.sum(linear * _LUMINANCE_WEIGHTS, axis=2, dtype=np.float32)
    tone = np.power(np.clip(luminance, 0.0, 1.0), 1.0 / 2.2).astype(np.float32)

    if settings.smoothing > 0:
        smoothed = cv2.bilateralFilter(tone, 5, 0.12, 1.0)
        tone += (smoothed - tone) * settings.smoothing

    if settings.local_contrast > 0:
        quantized = np.rint(np.clip(tone, 0.0, 1.0) * 255.0).astype(np.uint8)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        local = clahe.apply(quantized).astype(np.float32) / 255.0
        tone += (local - tone) * settings.local_contrast

    if settings.sharpness > 0:
        blurred = cv2.GaussianBlur(tone, (0, 0), 0.8)
        tone = np.clip(tone + settings.sharpness * (tone - blurred), 0.0, 1.0)

    if settings.autocontrast:
        low, high = np.percentile(tone, [settings.cutoff, 100.0 - settings.cutoff])
        if high - low > 1e-6:
            tone = np.clip((tone - low) / (high - low), 0.0, 1.0)

    tone = (tone - 0.5) * settings.contrast + 0.5 + settings.brightness
    tone = np.power(np.clip(tone, 0.0, 1.0), settings.gamma)
    if settings.posterize_levels:
        levels = settings.posterize_levels
        tone = np.rint(np.clip(tone, 0.0, 1.0) * (levels - 1)) / (levels - 1)
    if settings.invert:
        tone = 1.0 - tone
    return tone.astype(np.float32)


def render_processed_preview(
    image: Image.Image,
    settings: RenderSettings,
    *,
    cancelled: CancellationCheck | None = None,
    maximum_edge: int = MAX_STILL_PREVIEW_EDGE,
) -> Image.Image:
    """Return the actual grayscale tone supplied to the character algorithms."""
    _check_cancelled(cancelled)
    settings.validate()
    if image.width <= 0 or image.height <= 0:
        raise ValueError(tr("Изображение имеет некорректные размеры."))
    scale = min(1.0, maximum_edge / max(image.size))
    width = max(1, round(image.width * scale))
    height = max(1, round(image.height * scale))
    preview_settings = replace(settings, columns=width)
    tone = _prepare_tone(image, preview_settings, height)
    _check_cancelled(cancelled)
    pixels = np.rint(np.clip(tone, 0.0, 1.0) * 255.0).astype(np.uint8)
    return Image.fromarray(pixels, "L")


def _quantize(tone: np.ndarray, levels: int) -> np.ndarray:
    return np.rint(np.clip(tone, 0.0, 1.0) * (levels - 1)).astype(np.int32)


def _ordered_dither(tone: np.ndarray, levels: int, strength: float) -> np.ndarray:
    matrix = np.array([[0, 2], [3, 1]], dtype=np.float32)
    while matrix.shape[0] < 8:
        matrix = np.block([[4 * matrix, 4 * matrix + 2], [4 * matrix + 3, 4 * matrix + 1]])
    thresholds = (matrix + 0.5) / matrix.size - 0.5
    tiled = np.tile(thresholds, (math.ceil(tone.shape[0] / 8), math.ceil(tone.shape[1] / 8)))
    tiled = tiled[: tone.shape[0], : tone.shape[1]]
    amplitude = strength / max(1, levels - 1)
    return _quantize(tone + tiled * amplitude, levels)


def _floyd_steinberg(
    tone: np.ndarray,
    levels: int,
    strength: float,
    cancelled: CancellationCheck | None = None,
) -> np.ndarray:
    """Serpentine Floyd–Steinberg quantization with adjustable error diffusion."""
    work = tone.astype(np.float32).copy()
    rows, columns = work.shape
    result = np.zeros((rows, columns), dtype=np.int32)
    maximum = levels - 1

    for y in range(rows):
        _check_cancelled(cancelled)
        left_to_right = y % 2 == 0
        coordinates = range(columns) if left_to_right else range(columns - 1, -1, -1)
        direction = 1 if left_to_right else -1

        for x in coordinates:
            old = float(work[y, x])
            index = int(np.rint(np.clip(old, 0.0, 1.0) * maximum))
            result[y, x] = index
            error = (old - index / maximum) * strength

            next_x = x + direction
            if 0 <= next_x < columns:
                work[y, next_x] += error * (7.0 / 16.0)

            if y + 1 < rows:
                behind = x - direction
                forward = x + direction
                if 0 <= behind < columns:
                    work[y + 1, behind] += error * (3.0 / 16.0)
                work[y + 1, x] += error * (5.0 / 16.0)
                if 0 <= forward < columns:
                    work[y + 1, forward] += error * (1.0 / 16.0)

    return result


def _structural_characters(tone: np.ndarray, charset: str, settings: RenderSettings) -> np.ndarray:
    characters = np.asarray(list(charset), dtype="<U1")
    result = characters[_quantize(tone, len(charset))]
    if settings.edge_strength <= 0:
        return result

    smoothed = cv2.bilateralFilter(tone, 5, 0.12, 1.0)
    gradient_x = cv2.Sobel(smoothed, cv2.CV_32F, 1, 0, ksize=3)
    gradient_y = cv2.Sobel(smoothed, cv2.CV_32F, 0, 1, ksize=3)
    magnitude = np.hypot(gradient_x, gradient_y) / 4.0
    mask = magnitude * settings.edge_strength >= settings.edge_threshold

    # Sobel gradients are normal to an edge; rotate by 90 degrees for its tangent.
    angles = (np.degrees(np.arctan2(gradient_y, gradient_x)) + 90.0) % 180.0
    directions = np.full(tone.shape, "-", dtype="<U1")
    directions[(angles >= 22.5) & (angles < 67.5)] = "\\"
    directions[(angles >= 67.5) & (angles < 112.5)] = "|"
    directions[(angles >= 112.5) & (angles < 157.5)] = "/"
    result[mask] = directions[mask]
    return result


def render_ascii(
    image: Image.Image,
    settings: RenderSettings,
    cell_aspect: float,
    *,
    cancelled: CancellationCheck | None = None,
) -> AsciiArt:
    """Convert a Pillow image to ASCII without depending on Qt."""
    _check_cancelled(cancelled)
    settings.validate()
    _, rows = calculate_grid(image.size, settings.columns, cell_aspect)
    tone = _prepare_tone(image, settings, rows)
    _check_cancelled(cancelled)
    levels = len(settings.charset)

    if settings.algorithm is Algorithm.DITHERED and settings.dither_strength > 0:
        if settings.dither_method is DitherMethod.ORDERED:
            indices = _ordered_dither(tone, levels, settings.dither_strength)
        else:
            indices = _floyd_steinberg(
                tone,
                levels,
                settings.dither_strength,
                cancelled,
            )
        characters = np.asarray(list(settings.charset), dtype="<U1")[indices]
    elif settings.algorithm is Algorithm.STRUCTURAL:
        characters = _structural_characters(tone, settings.charset, settings)
    else:
        characters = np.asarray(list(settings.charset), dtype="<U1")[_quantize(tone, levels)]

    _check_cancelled(cancelled)
    lines = ["".join(row.tolist()) for row in characters]
    return AsciiArt("\n".join(lines), settings.columns, rows)
