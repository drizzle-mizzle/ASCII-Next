# <img src="src/ascii_next/assets/icon.png" alt="" width="56" align="middle"> ASCII Next | Advanced ASCII Art Generator

**Turn images and video into ASCII art.**

[![Code quality](https://github.com/drizzle-mizzle/ASCII-Next/actions/workflows/code-style.yml/badge.svg?branch=main)](https://github.com/drizzle-mizzle/ASCII-Next/actions/workflows/code-style.yml)

**English** | [Русский](README.ru.md) <sup><img src=".github/flag-ru.svg" alt="" width="18" height="12" align="middle"></sup>

Crop images, adjust tone and contrast, and try different character sets in a live preview. Save a single frame or export an animation as a looping GIF.

**[Download for Windows x64](https://github.com/drizzle-mizzle/ASCII-Next/releases/latest/download/ASCII-Next.exe)** · [All releases](https://github.com/drizzle-mizzle/ASCII-Next/releases) · [Build from source](#build-from-source)

<p align="center">
  <img src="docs/images/ascii-next-live-preview.jpg" alt="The full-color moonlit landscape above its live ASCII preview in ASCII Next" width="820">
</p>

<p align="center">
  <img src="docs/images/ascii-next-animation-preview.gif" alt="The animation and its live ASCII preview playing together in ASCII Next" width="680">
</p>

## Features

- **Rendering.** Choose Classic, Dithering, or Edges. Use ASCII, block, Braille, or custom characters with a font of your choice.
- **Editing.** Crop and scale each axis independently, compare the filtered preview with the source, and save settings as presets. Choose from three interface themes.
- **Playback.** Open or paste images and animations. Adjust the speed, frame rate, and trim points for video, GIF, animated WebP, APNG, and animated AVIF when the decoder is available.
- **Export.** Copy or save ASCII as TXT. Choose a resolution for PNG frames and looping GIFs, with optional transparency for GIF.

## Examples

| Original animation | ASCII GIF export |
| :---: | :---: |
| <img src="docs/images/femme-source.gif" alt="The original color animation of Femme" width="350"> | <img src="docs/images/femme-ascii.gif" alt="Femme animation exported from ASCII Next as a GIF" width="350"> |

| Source image | Universal preset |
| :---: | :---: |
| ![Source image](docs/images/example-source.png) | ![PNG exported from ASCII Next](docs/images/example-ascii.png) |

## Run from source

The app uses Python and PySide6, with Pillow and OpenCV for media processing. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root.

```bash
uv sync --frozen --extra dev --python 3.12
uv run --no-sync python -m ascii_next
```

### Tests

```bash
uv run --no-sync python -m pytest -rs
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

CI runs pytest on Ubuntu and Windows with Python 3.11 and 3.12. Ruff runs on Ubuntu with Python 3.12.

## Build from source

The release includes a standalone Windows x64 executable and its SHA-256 checksum. Use the development environment above to build for your operating system and architecture.

```bash
uv run --no-sync pyinstaller --noconfirm --clean ascii_next.spec
```

| Platform | Output | Run or verify |
| --- | --- | --- |
| Windows | `dist/ASCII-Next.exe` | `uv run --no-sync python scripts/verify_windows_bundle.py` |
| Linux | `dist/ASCII-Next` | `./dist/ASCII-Next` |
| macOS | `dist/ASCII-Next.app` | `open dist/ASCII-Next.app` |

Standalone builds run without a separate Python installation. Linux builds depend on the target system's glibc and graphics libraries.

<details>
<summary>Add ASCII Next to the Linux application menu</summary>

Put the executable on your desktop session's `PATH`, then install the icon and desktop entry.

```bash
install -Dm644 src/ascii_next/assets/icon.png ~/.local/share/icons/hicolor/512x512/apps/ascii-next.png
install -Dm644 packaging/ASCII-Next.desktop ~/.local/share/applications/ascii-next.desktop
```

</details>

## Format and preview limits

- Video decoding depends on the available OpenCV codecs. Playback is silent, video frames are opaque, and variable-frame-rate clips may have imprecise trim points.
- By default, the live preview follows the source timing and slows down when rendering complex frames. A manual FPS setting can skip short frames while preserving longer holds.

<details>
<summary>File and frame size limits</summary>

| Input | Limits |
| --- | --- |
| Still images | 256 MiB, 40 MP, 16,384 px per side |
| Video and animated images | 33.2 MP, 8,192 px per side. The preview scales the longer side down to 1,280 px. |
| WebP and AVIF | 256 MiB. Pillow reads the compressed file into memory. |

</details>

---

<sup><img src=".github/codex-icon.png" alt="" width="14" height="14" align="middle"> &nbsp;Built with Codex</sup>
