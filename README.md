# <img src="src/ascii_next/assets/icon.png" alt="ASCII Next" width="96" valign="middle"> ASCII Next – ASCII Art Generator

ASCII Next turns images, GIFs, and videos into ASCII art. Preview changes as you edit. Save frames as PNG or TXT and animations as looping GIFs.

[Download the latest Windows x64 build](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest).

[🇷🇺 Русская версия](README.ru.md)

<p align="center">
  <img src="docs/images/ascii-next-interface.jpg" alt="Moonlit Dark and the preset panel" width="270">
  <img src="docs/images/ascii-next-crop.jpg" alt="Moonlit Light and cropping" width="270">
  <img src="docs/images/ascii-next-monochrome.jpg" alt="ASCII theme with glyph controls" width="270">
</p>

## Features

- Classic, Edges, and Dithering modes with built-in and custom character sets, font choices, and image filters.
- Live ASCII preview, cropping, axis scaling, and source comparison. Open files or paste images from the clipboard.
- Playback and trimming for GIF, animated WebP, APNG, animated AVIF when supported by Pillow, and video.
- Custom presets and three themes. Use ↻ to restore a field to its preset value or **Reset all** to restore the left panel defaults.
- Copy ASCII, save a frame as PNG or TXT, or export a segment as a looping GIF with optional transparency.

## Example

Universal preset.

| Source image | PNG export |
| :---: | :---: |
| ![Source image](docs/images/example-source.png) | ![ASCII art exported as PNG](docs/images/example-ascii.png) |

## Development

The interface uses PySide6. Image and video processing use Pillow and OpenCV.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root.

```bash
uv sync --frozen --extra dev --python 3.12
uv run --no-sync python -m ascii_next
```

### Tests and checks

```bash
uv run --no-sync python -m pytest -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

CI runs pytest on Ubuntu and Windows with Python 3.11 and 3.12, and Ruff on Ubuntu with Python 3.12.

## Standalone builds

### Windows — `dist\ASCII-Next.exe`

```powershell
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
uv run --no-sync python scripts/verify_windows_bundle.py
Get-FileHash -Algorithm SHA256 dist/ASCII-Next.exe
```

### Linux — `dist/ASCII-Next`

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
chmod +x dist/ASCII-Next
./dist/ASCII-Next
```

### macOS — `dist/ASCII-Next.app`

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
open dist/ASCII-Next.app
```

No Python installation is required to run the builds. Windows and Linux builds are single-file executables; macOS builds produce a portable `.app` bundle.

### Linux desktop entry

Install the executable in a directory on your desktop session’s PATH.

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

## Limitations

- MP4, MOV, MKV, AVI, WebM, M4V, MPG, MPEG, and WMV require a compatible OpenCV decoder. The video timeline assumes constant frame rates, so variable-frame-rate video may trim or play at inaccurate times. Audio is unavailable. The OpenCV video decoder supplies opaque frames.
- Video and GIF decode with bounded frame buffers. Pillow reads the compressed WebP and AVIF containers into memory, so those formats have a 256 MiB input limit. Decoded animation is limited to 8,192 pixels per edge and about 33.2 MP. The working preview caps the longest edge at 1,280 pixels. Stills are limited to 16,384 pixels per edge, 40 MP, and 256 MiB.
- Live preview displays up to 15 FPS and reports the measured output rate. The preview pauses when the grid exceeds the limit for the selected algorithm. For timed image formats, long frame holds are preserved and short frames may be skipped to respect the selected FPS.
- A stalled decoder can delay application exit.
- Builds are native to the operating system and architecture on which they are created.
- Single-file builds unpack their contents into a temporary directory at startup.
- Linux builds depend on glibc and system graphics libraries. For broader compatibility, build on an older supported LTS distribution.
- Installers, code signing, macOS notarization, and automatic updates are not provided.

---

<sup><img src=".github/codex-icon.png" alt="" width="14" height="14" valign="middle"> &nbsp;Built with Codex</sup>
