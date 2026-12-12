from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps


TRANSPARENT_BACKGROUND = (16, 18, 22, 255)


def load_image(path: str | Path) -> Image.Image:
    """Load the first frame, apply EXIF orientation and return an RGB image."""
    with Image.open(path) as source:
        source.seek(0)
        image = ImageOps.exif_transpose(source)
        image.load()

        has_alpha = image.mode in {"RGBA", "LA"} or "transparency" in image.info
        if has_alpha:
            rgba = image.convert("RGBA")
            background = Image.new("RGBA", rgba.size, TRANSPARENT_BACKGROUND)
            background.alpha_composite(rgba)
            return background.convert("RGB")

        return image.convert("RGB")
