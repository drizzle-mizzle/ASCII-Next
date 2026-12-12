"""Generate Windows, macOS and Qt icon resources from the supplied artwork."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
ASSETS = ROOT / "src" / "ascii_live" / "assets"
ARTIFACTS = ROOT / "artifacts"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def main() -> None:
    ARTIFACTS.mkdir(exist_ok=True)
    with Image.open(PACKAGING / "icon-source.png") as original:
        source = original.convert("RGBA")
    if source.width != source.height or source.width < 512:
        raise ValueError("Icon source must be square and at least 512 × 512 px")

    icon = source.resize((512, 512), Image.Resampling.LANCZOS)
    icon.save(ASSETS / "icon.png", optimize=True)
    icon.save(
        PACKAGING / "ascii-live.ico",
        format="ICO",
        sizes=[(size, size) for size in ICO_SIZES],
    )
    source.resize((1024, 1024), Image.Resampling.LANCZOS).save(
        PACKAGING / "ascii-live.icns", format="ICNS"
    )

    sheet = Image.new("RGBA", (1080, 575), "#222630")
    draw = ImageDraw.Draw(sheet)
    sheet.alpha_composite(icon, (32, 45))
    draw.text((32, 20), "ASCII Live / 512 px", fill="#e8ebf0")
    for row, background in enumerate(("#17191f", "#e8ebf0")):
        x = 585
        y = 55 + row * 170
        for size in (128, 64, 48, 32, 24, 16):
            tile = Image.new("RGBA", (size, size), background)
            resized = icon.resize((size, size), Image.Resampling.LANCZOS)
            tile.alpha_composite(resized)
            sheet.alpha_composite(tile, (x, y))
            caption = "#e8ebf0" if row == 0 else "#293542"
            draw.text((x, y + size + 10), f"{size} px", fill=caption)
            x += max(size + 23, 64)
    enlarged = icon.resize((32, 32), Image.Resampling.LANCZOS).resize(
        (128, 128), Image.Resampling.NEAREST
    )
    sheet.alpha_composite(enlarged, (750, 415))
    draw.text((750, 550), "32 px inspection", fill="#e8ebf0")
    sheet.convert("RGB").save(ARTIFACTS / "icon-preview.png")
    for path in (
        ASSETS / "icon.png",
        PACKAGING / "ascii-live.ico",
        PACKAGING / "ascii-live.icns",
    ):
        print(f"{path}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
