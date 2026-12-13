# <img src="src/ascii_next/assets/icon.png" alt="ASCII Next" width="96" valign="middle"> ASCII Next – Advanced ASCII Art Generator

Cross-platform desktop editor for images and video with live ASCII preview and flexible processing, built with Python, PySide6, and OpenCV.

[🇷🇺 Русская версия](README.ru.md)

<p align="center">
  <img src="docs/images/ascii-next-interface.jpg" alt="Moonlit Dark and the preset panel" width="270">
  <img src="docs/images/ascii-next-crop.jpg" alt="Moonlit Light and cropping" width="270">
  <img src="docs/images/ascii-next-monochrome.jpg" alt="ASCII Monochrome with glyph controls" width="270">
</p>

## Features

- Classic, dithered, and structural rendering modes; Floyd–Steinberg and Bayer 8×8 dithering.
- ASCII, block, and Braille character sets; custom characters, system fonts, and font presets.
- Brightness, contrast, gamma, sharpness, and automatic contrast controls.
- Bilateral smoothing, CLAHE, and posterization with 2–16 levels.
- Live ASCII preview, sampling grid, source comparison, cropping, and independent scaling on each axis.
- Variable-delay GIF and constant-frame-rate video preview with pause, speed, and trimming. Trim fields use 0.01-second steps and the source frame rate determines which frames are selected.
- Named presets capture every left-panel setting, including characters, font, and grid visibility. Built-ins are read-only. Overwriting or deleting a saved preset requires confirmation.
- The ↻ buttons restore the active preset's value, or the application default when the selector is set to Custom. An asterisk marks edits to the selected preset. The mouse wheel scrolls the panel without changing controls.
- Switch instantly between Moonlit Dark, Moonlit Light, and ASCII Monochrome. Saved presets, theme, and language persist independently of session remembering.
- Export the displayed frame as TXT or PNG, or copy its ASCII. PNG follows the preview colors and TXT is theme-independent.

## Example

| Source image | PNG export |
| :---: | :---: |
| ![Source image](docs/images/example-source.png) | ![ASCII art exported as PNG](docs/images/example-ascii.png) |

## Download

[Download the latest Windows x64 build](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest).

## Development

Python 3.11 and 3.12 are tested development runtimes. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root.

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

CI runs Ruff and pytest on Ubuntu and Windows with Python 3.11 and 3.12.

## Standalone builds

Build with the same frozen environment used for testing.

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

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

## Limitations

- MP4, MOV, MKV, AVI, WebM, M4V, MPG, MPEG, and WMV require a compatible OpenCV decoder. The video timeline assumes constant frame rates, so variable-frame-rate video may trim or play at inaccurate times. Audio and animated export are unavailable.
- Video and GIF decode sequentially with bounded frame buffers and no compressed-file or duration cap. Decoded animation is limited to 8,192 pixels per edge and about 33.2 MP. The working preview caps the longest edge at 1,280 pixels. Stills are limited to 16,384 pixels per edge, 40 MP, and 256 MiB.
- Live preview displays up to 15 FPS and reports the measured output rate. Slow frames slow playback. Each algorithm has a live cell budget. A grid above that budget pauses playback and renders the still preview at the selected quality. GIF delays shorter than 1/15 second are extended for display, while source duration uses the original delays.
- Media opens and decodes in the background. A stalled native decoder can delay process exit.
- Builds are native to the operating system and architecture on which they are created.
- Single-file builds unpack their contents into a temporary directory at startup.
- Linux builds depend on glibc and system graphics libraries. For broader compatibility, build on an older supported LTS distribution.
- Installers, code signing, macOS notarization, and automatic updates are not provided.
