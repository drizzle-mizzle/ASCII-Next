## ASCII Next 1.0

- Turn images and video into ASCII art with live preview, cropping, and independent width and height scaling.
- Open GIF, animated WebP, APNG, and animated AVIF when the decoder is available. Paste images, animations, or local files from the clipboard.
- Export a frame as PNG or TXT, or save a looping GIF with trim, speed, frame rate, and optional transparency.
- Choose from three themes, save named presets, and reset the left panel in one step.
- PNG exports always use PNG encoding. GIF exports honor the duration discovered at the end of videos. Temporary files created for clipboard animations are released when playback and export finish.
- Fixed GIF and video previews pausing automatically on complex frames. Playback now slows down to match the render time.
- Removed the 15 FPS limit. Auto follows source timing, and the live preview throttles under load. GIF export uses the selected timing with 10 ms precision.
- The source panel shows frame rate, duration, frame count, and file size when available. GIF export shows output dimensions and duration before saving, estimates the file size as it writes, and reports the final size.

The Windows x64 download is a standalone executable. The SHA-256 checksum is provided alongside it. See the README for Linux and macOS build commands.
