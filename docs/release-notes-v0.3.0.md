## ASCII Next 0.3.0

- GIF playback follows cumulative frame delays. Video downsampling decodes sequentially, with seeks reserved for timeline changes and loops. Media opens in the background, and decoder failures stop playback with an error.
- The live preview presents up to 15 FPS, reports the measured rate, and pauses above the selected algorithm’s live grid budget. Paused frames retain the selected render quality.
- Save, overwrite, and delete named presets. Use the curled-arrow controls to restore individual settings, and scroll the editor with the mouse wheel without changing values.
- Switch between Moonlit Dark, Moonlit Light, and ASCII Monochrome. PNG takes its colors from the active preview. TXT and PNG export the displayed frame.
- The release includes the standalone Windows x64 executable and its SHA-256 checksum. Linux and macOS builds are available from source using the PyInstaller spec.

Video playback uses OpenCV and assumes a constant frame rate. Codec availability varies, and variable-frame-rate media can have inaccurate timing. Audio and animation export are unavailable. Decoded frame dimensions and the working preview remain bounded.
