# <img src="src/ascii_next/assets/icon.png" alt="ASCII Next" width="96" valign="middle"> ASCII Next – Advanced ASCII Art Generator

Cross-platform desktop editor for images and video with live ASCII preview and flexible processing, built with Python, PySide6, and OpenCV.

[🇷🇺 Русская версия](README.ru.md)

<p align="center">
  <img src="docs/images/ascii-next-interface.jpg" alt="ASCII Next main window" width="400">
  <img src="docs/images/ascii-next-crop.jpg" alt="Cropping and filter preview in ASCII Next" width="400">
</p>

## Features

- Classic, dithered, and structural rendering modes; Floyd–Steinberg and Bayer 8×8 dithering.
- ASCII, block, and Braille character sets; custom characters, system fonts, and font presets.
- Brightness, contrast, gamma, sharpness, and automatic contrast controls.
- Bilateral smoothing, CLAHE, and posterization with 2–16 levels.
- Live ASCII preview, sampling grid, source comparison, cropping, and independent horizontal/vertical squeeze.
- Animated GIF and common video formats (MP4, MOV, MKV, AVI, WebM, M4V, MPG, MPEG, WMV) with live preview, pause, and resource limits.
- Video FPS, playback speed, and trim controls with 0.01-second precision; centered ASCII and 5%-step zoom sliders in both previews.
- English and Russian interfaces, automatic system-language detection, and optional settings persistence.
- Export to TXT and PNG, or copy the result to the clipboard.

## Example

| Source image | PNG export |
| :---: | :---: |
| ![Source image](docs/images/example-source.png) | ![ASCII art exported as PNG](docs/images/example-ascii.png) |

## Download

[Download the latest Windows x64 build](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest).

## Development

Python 3.11 or newer is required. The commands below use Python 3.12.

### Windows

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e '.[dev]'
python -m ascii_next
```

### Linux and macOS

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m ascii_next
```

For a reproducible environment with locked dependencies, use `uv`:

```bash
uv sync --frozen --extra dev
uv run python -m ascii_next
```

### Tests and checks

```bash
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m pre_commit run --all-files
```

CI runs Ruff and pytest on Ubuntu and Windows with Python 3.11 and 3.12.

## Standalone builds

After installing the development dependencies, run PyInstaller:

### Windows — `dist\ASCII-Next.exe`

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean ascii_next.spec
```

### Linux — `dist/ASCII-Next`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_next.spec
chmod +x dist/ASCII-Next
./dist/ASCII-Next
```

### macOS — `dist/ASCII-Next.app`

```bash
.venv/bin/python -m PyInstaller --noconfirm --clean ascii_next.spec
open dist/ASCII-Next.app
```

No Python installation is required to run the builds. Windows and Linux builds are single-file executables; macOS builds produce a portable `.app` bundle.

### Linux desktop entry

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

## Limitations

- Builds are native to the operating system and architecture on which they are created.
- Single-file builds unpack their contents into a temporary directory at startup.
- Linux builds depend on glibc and system graphics libraries. For broader compatibility, build on an older supported LTS distribution.
- Installers, code signing, macOS notarization, and automatic updates are not provided.
