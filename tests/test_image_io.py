from __future__ import annotations

from PIL import Image

from ascii_live.image_io import load_image


def test_exif_orientation_is_applied(tmp_path) -> None:
    path = tmp_path / "oriented.jpg"
    image = Image.new("RGB", (20, 40), "white")
    exif = image.getexif()
    exif[274] = 6
    image.save(path, exif=exif)

    loaded = load_image(path)
    assert loaded.size == (40, 20)
    assert loaded.mode == "RGB"


def test_transparency_is_composited(tmp_path) -> None:
    path = tmp_path / "transparent.png"
    image = Image.new("RGBA", (8, 8), (255, 0, 0, 0))
    image.save(path)

    loaded = load_image(path)
    assert loaded.mode == "RGB"
    assert loaded.getpixel((0, 0)) == (16, 18, 22)
