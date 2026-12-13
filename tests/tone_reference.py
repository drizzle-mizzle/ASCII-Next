"""Original tone pipeline from a9ee65f for exact comparisons and benchmarks."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from ascii_next.models import RenderSettings, Resampling

_RESAMPLING = {
    Resampling.AREA: cv2.INTER_AREA,
    Resampling.LANCZOS: cv2.INTER_LANCZOS4,
    Resampling.NEAREST: cv2.INTER_NEAREST,
}
_LUMINANCE_WEIGHTS = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def original_prepare_tone(image: Image.Image, settings: RenderSettings, rows: int) -> np.ndarray:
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
