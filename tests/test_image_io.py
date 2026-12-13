from __future__ import annotations

import pytest
from PIL import Image

import ascii_next.image_io as image_io
from ascii_next.image_io import load_image
from ascii_next.media import pixels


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


def test_image_edge_limit_is_enforced(tmp_path) -> None:
    path = tmp_path / "too-wide.png"
    Image.new("RGB", (image_io.MAX_IMAGE_EDGE + 1, 1), "black").save(path)
    with pytest.raises(ValueError, match="Максимум по любой стороне"):
        load_image(path)


def test_image_pixel_budget_is_enforced(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(pixels, "MAX_IMAGE_PIXELS", 100)
    path = tmp_path / "too-many-pixels.png"
    Image.new("RGB", (20, 20), "black").save(path)
    with pytest.raises(ValueError, match="для защиты памяти"):
        load_image(path)


def test_image_file_size_budget_is_enforced(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(image_io, "MAX_IMAGE_FILE_BYTES", 8)
    path = tmp_path / "large-file.png"
    Image.new("RGB", (8, 8), "black").save(path)
    with pytest.raises(ValueError, match="Лимит"):
        load_image(path)
