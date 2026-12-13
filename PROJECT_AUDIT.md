# ASCII Live — Project Audit and Implementation Handoff

## Scope and verification

This audit covers the **current working tree**, including its modified and untracked source files, rather than only commit `95d0391`. No production source file was changed during the audit.

Observed checks:

- `pytest -rs`: **81 passed, 5 skipped**. All five skips concern font tests because the offscreen Qt backend exposed no font database.
- `ruff check .`: passed.
- `ruff format --check .`: passed; 45 files were already formatted.
- `git diff --check`: passed.
- Runtime probes reproduced GIF timeline errors, repeated video seeks, acceptance of a non-finite trim value, silent model-to-widget clamping, and unnecessary processed-preview invalidation.
- A local 500,000-cell render took **0.046 s** with ordered Bayer dithering and **1.702 s** with Floyd–Steinberg. These are indicative single-machine measurements, not universal benchmarks.

The existing working tree must be preserved. An implementing agent must not use `git reset --hard`, broad checkouts, or cleaning commands that discard the current work.

## Executive assessment

ASCII Live has a solid small-application foundation: immutable settings objects, a Qt-independent rendering engine, bounded worker pools, latest-request-wins rendering, one-frame-at-a-time decoding, useful tests, and consistent formatting. The comment style is generally concise and useful; a wholesale comment cleanup is unnecessary.

The main risks are not formatting problems. They are:

1. **Playback correctness and performance:** incorrect GIF timing, seek-heavy video downsampling, an unreachable 15 FPS target under the current scheduling path, and a uniform animation-cell limit that does not represent algorithm cost.
2. **Architectural concentration:** `MainWindow` coordinates media, rendering, playback, crop/squeeze, export, persistence, translation, and UI construction. Media capabilities are selected using concrete `VideoSource` type checks.
3. **Configuration drift:** defaults and valid ranges are duplicated across the domain model, built-in presets, and widgets and do not always agree.
4. **Scalability assumptions:** compressed file size, duration, and GIF frame count are being used as safety proxies even though streamed decoding does not require whole-file retention. Meanwhile, expensive metadata probing and image loading run on the GUI thread.
5. **Theme and persistence coupling:** colors are spread across QSS, palettes, views, icons, and exporters, which must be consolidated before adding three themes and user presets.

No critical security vulnerability or data-loss defect was established by this audit. The highest-priority work is correctness, bounded scheduling, and regression tests before refactoring.

## Priority register

| ID | Priority | Finding | Required direction |
|---|---|---|---|
| M1 | High | Downsampling video by frame index causes explicit seeks between output frames. | Decode sequentially and discard/skips frames as appropriate; seek only for trim changes, loops, or explicit user navigation. |
| M2 | High | GIF duration and timestamps are wrong for variable frame delays. | Track cumulative per-frame timestamps and derive duration from all delays, or expose unknown duration without guessing. |
| M3 | High | The 70 ms animation render debounce and pre-render timestamp prevent accurate playback pacing. | Separate user-edit debouncing from frame rendering and use a monotonic, deadline-aware playback clock. |
| M4 | High | The 500,000-cell animation limit is safe neither perceptually nor computationally for expensive algorithms. | Add algorithm-aware render-budget controls, actual-FPS reporting, and benchmarks; preserve still-render quality. |
| L1 | Medium | Model and widget ranges disagree, causing silent clamping. | Define defaults, bounds, and steps once and bind both validation and controls to that metadata. |
| L2 | Medium | Non-finite trim values can pass validation and fail later during frame-index conversion. | Validate every numeric boundary with `math.isfinite` and reject booleans where numeric fields require real numbers. |
| M5 | Medium | Media opening, probing, and still-image decoding can block the GUI thread. | Move open/probe/load operations to bounded cancellable workers and make source replacement generation-safe. |
| M6 | Medium | Shutdown waits are synchronous and their timeout result is ignored before decoder closure. | Never close a decoder while its read is active; define cancellation, late-task, and timeout ownership semantics. |
| L3 | Medium | Identical grid updates clear the processed overlay. | Make geometry updates idempotent and invalidate only when source region or sampling geometry actually changes. |
| U1 | Medium | Some export errors remain Russian in the English UI. | Route every user-visible message through the translation system and test runtime error paths. |
| A1 | Medium | `MainWindow` is a coordination hub and media behavior depends on concrete classes. | Extract session/playback coordination and expose capabilities through protocols or abstract interfaces. |
| D1 | Medium | CI resolves unpinned dependency ranges instead of using the lock file. | Make CI and release builds consume the frozen lock or an explicit constraints file. |

---

## 1. Code style, comments, and naming

### What is already good

- Ruff covers imports, modernization, likely bugs, simplification, and formatting, and the repository passes it.
- Frozen, slotted dataclasses for settings and results make value semantics explicit.
- Qt signal names follow Qt conventions while ordinary methods remain Pythonic.
- Comments such as the Sobel tangent explanation in `engine.py:185` and decoder-thread rationale in `image_io.py:233` explain non-obvious decisions. These should remain.
- There is no meaningful pattern of self-narrating or conversational comments. Do not mass-delete concise public docstrings merely to reduce line counts.

### Changes worth making

**Centralize setting metadata.** `models.py:31-49`, `models.py:63-74`, `settings_panel.py:89-176`, and `presets.py:7-44` repeat defaults and ranges. They already disagree:

| Setting | Model | UI |
|---|---:|---:|
| Columns | 1–1000 | 20–400 |
| Contrast | 0.05–5.0 | 0.2–3.0 |
| Gamma | 0.1–5.0 | 0.3–3.0 |
| Sharpness | 0–3.0 | 0–2.0 |
| Cutoff | 0–20% | 0–10% |
| Dither strength | 0–2.0 | 0–1.5 |
| Edge strength | 0–5.0 | 0–3.0 |
| Edge threshold | 0.001–1.0 | 0.01–1.0 |

A runtime probe confirmed that `RenderSettings(columns=1000)` validates but the widget stores `400`. This is silent data transformation during settings restoration. Introduce a small field-specification table containing default, minimum, maximum, step, decimals, and UI kind. Generate validation and widget binding from it without building an overly generic UI framework.

**Clarify state names.** In `MainWindow`, `_image`, `_display_image`, and `_source_size` switch meaning between still images and video frames. Names such as `_current_source_image`, `_scaled_working_image`, and `_original_media_size`, or a small `MediaSessionState` dataclass, would make the lifecycle clearer.

**Use precise media types.** `_set_animation(self, path, source)` in `main_window.py:738` has no source annotation. It should accept `AnimationSource` or, preferably, a capability-based playback interface.

**Reduce duplicated icon drawing.** `icons.py` repeats pixmap/painter/ratio setup in both functions. A shared drawing helper is useful; a new icon dependency is not.

**Avoid compatibility aliases without a consumer.** `Mp4Source` is only a backward-compatible alias for `VideoSource` (`image_io.py:362-363`) and is used by tests. Since this is primarily an application rather than a documented decoding library, either document the public alias or remove it and update tests.

### Comment policy for future work

Keep comments only for invariants, non-obvious coordinate/timing conversions, external library workarounds, and resource-ownership decisions. Do not add comments that narrate a refactor, restate a method name, or record a conversation. Commit messages and the report are the places for historical narrative.

## 2. Architecture

### Preserve these patterns

- `RenderController` coalesces requests and prevents stale results from replacing current output.
- `AnimationPlayer` bounds decoding and deliberately avoids an ever-growing frame queue.
- `engine.py` has no Qt dependency and is straightforward to test.
- `AnimationSource` provides a useful abstraction boundary.

### Reduce `MainWindow` responsibility

`main_window.py` is 958 lines. It builds the interface, loads media, owns current-frame state, schedules rendering, maps processed images, controls playback, handles crop and squeeze, exports, restores state, translates, and shuts down workers. This is the primary maintainability bottleneck.

A proportionate refactor would introduce:

1. **`MediaSessionController`** — owns current source, generation/source replacement, open/load completion, and still-versus-animation state.
2. **`PreviewPlaybackController`** — coordinates `AnimationPlayer` and `RenderController`, including render completion, pause/resume, minimization, and scheduling.
3. **`EditorSettings` / `PresetService`** — captures render, font, charset, grid, selected preset, and persistence separately from Qt widgets.
4. **`ThemeManager`** — owns theme identifiers, palettes, QSS, icon recoloring, and change notifications.

Keep menu/action slots and file dialogs in `MainWindow`. Do not create separate services for every button or introduce a full MVC/MVVM framework.

### Replace concrete media checks with capabilities

`main_window.py:421-427` and `main_window.py:753-757` use `isinstance(source, VideoSource)` to decide whether playback controls exist. This couples UI behavior to one implementation and makes GIF playback controls or another decoder harder to add.

Use a small capability interface, for example:

- `AnimationSource`: frame reading and closure.
- `PlaybackControllable`: playback settings, trim range, speed, and output-rate support.
- Optional `PlaybackCapabilities` metadata for UI construction.

The UI should ask what a source supports, not which concrete class it is.

### Make persistence versioned and intentional

`settings_store.py` currently stores a JSON render-settings blob plus unrelated QSettings keys. It is resilient to missing fields, but the transient-key list duplicates storage knowledge. New presets require a versioned schema, validation, migration, and corruption handling.

Distinguish:

- **Explicit user data:** named presets and the selected application theme/language. These should persist because the user deliberately saved them.
- **Restorable session state:** current working settings, font, geometry, crop-related UI state, and last directory. These should honor “Remember settings.”

Disabling “Remember settings” must not silently delete deliberately saved named presets.

### Keep error boundaries consistent

Core models and decoders currently construct localized Russian-source strings. That is pragmatic for a small application, but it makes translation coverage a cross-layer responsibility. Either retain this convention strictly and test every visible exception, or use stable error codes/domain exceptions translated at the UI boundary. Do not mix the two approaches arbitrarily.

## 3. File structure and namespaces

The current flat package was reasonable initially. With animation, dialogs, widgets, themes, and presets, clear domains have emerged. A moderate structure is now preferable:

```text
src/ascii_live/
    app.py
    main_window.py
    core/
        models.py
        engine.py
        charsets.py
        presets.py
    media/
        models.py
        stills.py
        animation.py
        gif_source.py
        video_source.py
    rendering/
        workers.py
        exporters.py
    settings/
        models.py
        store.py
        presets.py
    ui/
        controls.py
        settings_panel.py
        settings_dialog.py
        video_controls.py
        ascii_view.py
        image_view.py
        icons.py
        themes.py
    i18n.py
    assets/
```

This is a suggested responsibility map, not a requirement to maximize directory count. Keep `media/__init__.py` as a small public facade if it simplifies imports. Split `image_io.py` because still images, GIF, and video now have different lifecycle and timing rules. Split `app.py` styling before adding themes.

Tests may remain mostly flat, but media timing, presets, themes, and widgets deserve focused test modules. If the translation completeness test remains AST-based, change `source.glob("*.py")` in `tests/test_i18n_settings.py:50` to recursive discovery so refactoring does not silently reduce coverage.

## 4. UI text and interaction quality

### Terminology improvements

| Current Russian | Current English | Recommended Russian | Recommended English | Reason |
|---|---|---|---|---|
| Предустановка | Preset | Пресет | Preset | Consistent with “Пресет шрифта” and common editor terminology. |
| ASCII — live | ASCII — live | Живой ASCII | Live ASCII | Avoids an unnecessary mixed-language label. |
| Ужимка | Squeeze | Масштаб по осям | Axis scaling | More precise and less colloquial; supports non-proportional scaling. |
| Вписать | Fit | По размеру области | Fit to view | Conventional view command. |
| Ширина | Width | Ширина, симв. | Columns | States the actual unit. |
| Размер | Size | Размер шрифта | Font size | Removes ambiguity. |
| Набор | Charset | Набор символов | Character set | “Набор” alone is too broad. |
| Символы | Characters | Пользовательский набор | Custom characters | Distinguishes the editable value from the preset selector. |
| Детализация | Sharpness | Резкость | Sharpness | Matches the unsharp-mask operation and conventional image-editor wording. |
| Сила | Strength | Интенсивность | Intensity | Better for dithering and edges; include the group name in accessible text. |
| Отсечение | Cutoff | Отсечение гистограммы | Histogram clipping | Explains what is clipped and why the value is a percentage. |
| Семплинг | Resampling | Метод пересэмплирования | Resampling method | More explicit; “Метод масштабирования” is a simpler user-facing alternative. |
| Оригинал | Source | Исходное изображение / Исходный кадр | Source image / Source frame | The panel can show a processed overlay and animated frames. |

Avoid abbreviating “Лок. контраст” when layout permits. “Local contrast” fits the English UI and “Локальный контраст” is clearer in Russian.

### Concrete copy issues

- `exporters.py:34` and `exporters.py:53` emit Russian errors directly and are absent from the English catalog. Translate them and add an English-locale error-path test.
- `main_window.py:395` hardcodes a partial supported-format list and omits M4V, MPG, MPEG, and WMV even though the decoder routes them. Generate display text from shared format metadata.
- “No image loaded” should become “No media loaded” in states that also cover failed video/GIF playback.
- “Reset to Universal mode” resets render settings, not every left-panel preference. “Reset render settings” is more accurate once per-field reset buttons exist.
- Mapping Belarusian and Ukrainian system locales to Russian (`i18n.py:206-212`) is a product assumption, not neutral language detection. Default to Russian only for Russian locales unless regional research explicitly supports the current behavior.
- The “Steam — reviews” font preset is unrelated to the product’s editing domain. Prefer a compact set of useful presets: recommended monospace, system UI, common serif/sans choices, and custom. Do not let preset labels duplicate near-identical Arial/Helvetica choices.

### Interaction consistency

- Original-image wheel zoom is clamped to 5%–2000% in `image_view.py:466-477`, while the slider permits 1% (`controls.py:158-160`). Use shared zoom bounds.
- A 0.01-second spin-box step is control resolution, not frame-accurate trimming. Documentation and tooltips must not imply frame accuracy. Multi-hour support will need a timecode editor rather than a large raw-seconds value.
- Every icon-only reset button needs an accessible name, tooltip, keyboard focus, and a hit target that does not make the narrow panel unusable.

## 5. Dependencies and build reproducibility

| Dependency | Assessment | Recommendation |
|---|---|---|
| PySide6-Essentials | Appropriate. It provides the required desktop UI without pulling the full PySide6 distribution. | Keep. Use QPalette, QSS, and QProxyStyle/custom painting for themes rather than adding a theme package. |
| NumPy | Appropriate for tone arrays, quantization, and grid operations. | Keep. Do not add Numba/Cython without a measured need and a packaging plan. |
| opencv-python-headless | Appropriate for image operations and avoids OpenCV’s own GUI backend conflicting with Qt. | Keep for image processing. Reassess only its video-decoding role. |
| Pillow | Appropriate for still-image loading, EXIF, GIF, and format support. | Keep. Fix GIF timing rather than replacing the library. |
| PyInstaller | Appropriate for the existing standalone release route. | Keep. Verify any new media backend and resource files inside the actual bundle. |
| pytest + custom Qt helpers | Adequate for the current suite. | `pytest-qt` is optional, not an automatic improvement. Do not add it solely for convention. |
| Ruff + pre-commit | Well configured and currently passing. | Keep versions synchronized between `pyproject.toml` and `.pre-commit-config.yaml`. |

### Video decoder choice

OpenCV is acceptable for constant-frame-rate, sequentially read video, but the current implementation relies on nominal FPS/frame count and explicit frame-index positioning. **PyAV** is the better candidate when real PTS/DTS handling, variable-frame-rate streams, demuxing control, and chronological decode/discard behavior are required. It adds FFmpeg libraries and PyInstaller complexity, so adopt it only after a small cross-platform packaging spike.

A valid alternative is to retain OpenCV, use sequential `grab`/`retrieve` or read/discard logic, seek only on deliberate timeline jumps, and explicitly document unsupported VFR cases. Do not switch to MoviePy merely for playback; it would add unnecessary high-level dependencies.

### Lock and release policy

The project has `uv.lock`, but CI installs with `pip install -e '.[dev]'` (`code-style.yml:58-62`), which ignores the lock and resolves the latest versions allowed by broad lower bounds. The observed environment currently works with PySide6-Essentials 6.12.1, NumPy 2.5.5, OpenCV 5.1.0.95, and Pillow 13.0.0; there is no observed need to downgrade.

Instead:

- Use `uv sync --frozen --extra dev` in CI and release builds, or generate and enforce constraints.
- Test dependency updates in a separate change rather than combining them with the feature release.
- `requires-python = ">=3.11"` promises more than the CI matrix of 3.11/3.12 verifies. Add newer supported interpreters to CI or narrow the support statement.
- Ensure new QSS, translation catalogs, theme resources, and media backend libraries are included by package-data and PyInstaller configuration.
- A manual, verified GitHub release is sufficient. A complex deployment pipeline is not required by the current project size.

## 6. Program logic and performance

### Confirmed configuration and UI defects

1. **Model/widget drift:** confirmed 1000 columns becoming 400 in the widget. Fix through shared metadata and round-trip tests for every bound.
2. **Preview invalidation:** `ImageView._refresh_grid()` always calls `set_processed_image(None)` (`image_view.py:185-189`). `MainWindow._schedule_render()` calls `set_grid()` for every frame (`main_window.py:574-591`), even when dimensions are unchanged. A probe confirmed that repeating the same grid removes the processed pixmap. This can produce overlay flicker and extra state churn. Compare old/new geometry before invalidating.
3. **Numeric validation:** numeric fields in `RenderSettings.validate()` should reject booleans and non-real types deliberately. `PlaybackSettings.start` and `.end` need finite checks before comparisons and before any conversion to frame indices.
4. **Persistence edge case:** `SettingsStore.save_preferences()` leaves an old `render_settings` value in place when called with `None` while remembering is enabled. Either remove the key or define why `None` means “leave unchanged.”
5. **Zoom consistency:** share zoom limits between mouse and slider paths.

### Render-cost findings

- Floyd–Steinberg in `engine.py:133-170` is a Python loop per cell. The local 500,000-cell probe took 1.702 s, while ordered dithering took 0.046 s—approximately **37× faster** in that run.
- `RenderTask` can compute both ASCII and a separately sized processed preview (`workers.py:43-55`). For animation, the processed preview is enabled by default, adding another complete tone pipeline and large preview allocation.
- `AsciiView.setPlainText()` replaces the full text document for every result. At very large grids, Qt layout, centering, painting, and clipboard/export text all become part of the frame budget.
- `GridOverlay.paint()` constructs all grid lines (`image_view.py:44-51`). This is acceptable at normal sizes but should be included in high-cell benchmarks.

Required response:

1. Benchmark classic, ordered, Floyd–Steinberg, and structural modes with and without the processed overlay.
2. Track decode, ASCII render, preview render, Qt presentation, and total displayed-frame time separately.
3. Use an algorithm-aware live-preview budget. A paused still export may use the full user-requested size even when live playback cannot sustain it.
4. Prefer lowering actual playback rate or showing a clear performance warning over silently changing the selected algorithm or exported settings.
5. Consider updating the processed overlay at a lower cadence or only while paused for expensive media. Do not claim real-time playback when frames are being slowed to await rendering.
6. Optimize or replace the custom text view only after profiling; do not undertake a custom renderer speculatively.

### Test architecture concerns

The suite has good behavioral coverage, but many tests inspect private fields. A few private assertions are acceptable in Qt tests; excessive reliance on them will make the proposed refactor unnecessarily brittle. Prefer public state, signals, visible text, and exported output for new tests.

The five skipped font tests mean font behavior was not fully verified in this environment. Release verification needs at least one real Windows GUI run with installed fonts and bundle smoke testing.

## 7. Video and GIF business logic

### What is sound and should survive

- One decoder thread and one render thread are simple, predictable limits.
- Backpressure prevents unbounded frame accumulation.
- Frames are downscaled to a working size rather than retained as an animation history.
- A 15 FPS preview ceiling is conservative and reasonable until the pipeline is faster.
- The 1280-pixel working-edge default is sensible for an ASCII preview.
- Rejecting invalid dimensions and limiting decoded frame dimensions are real memory protections, unlike compressed-byte limits.

### M1 — Seek-heavy video downsampling

`VideoSource.read_next()` advances `_next_timestamp` by `speed / output_fps` (`image_io.py:337-355`). `_read_at()` seeks whenever the decoder’s next position differs from the requested index (`image_io.py:304-311`). At 60 FPS source and 15 FPS output, the requested indices are 0, 4, 8, 12, while a sequential read leaves the decoder at 1, 5, 9, and so on. Every skipped group therefore triggers `CAP_PROP_POS_FRAMES`.

An instrumented probe observed **three explicit seeks for four output frames**. On interframe codecs, repeated seeking can require keyframe lookup and substantial redundant decoding.

**Fix:** read chronologically, decode/discard intermediate frames when that is cheaper, and seek only on trim changes, loop restart, or an explicit jump. Add a fake-capture test asserting no seek during ordinary 60-to-15 FPS playback. With PyAV, use packet/frame timestamps and sequential demuxing.

### M2 — Broken variable-delay GIF timeline

`GifSource` derives `fps` and total `duration` from the first frame (`image_io.py:171-180`). `read_next()` returns `timestamp = index * duration`, using the current frame’s delay (`image_io.py:196-211`). Both are invalid when delays vary.

For a test GIF with delays `[40, 200, 120]` ms:

- Raw duration should be `0.360 s`.
- With the current 15 FPS minimum-delay clamp, total played duration should be approximately `0.386667 s`.
- The implementation reports `0.200 s`.
- It returns timestamps `[0.0, 0.2, 0.24]`; cumulative clamped timestamps should be `[0.0, 0.066667, 0.266667]`.

**Fix:** separate source timing from output throttling. Store each frame’s cumulative presentation timestamp, calculate duration from actual delays when available, and handle unknown totals honestly. Test variable delays, zero/missing delays, looping, and clamping policy.

### M3 — Playback clock and backpressure

`AnimationPlayer` records `_frame_shown_at` before `frameReady.emit()` (`animation.py:142-145`), but the ASCII result is not shown then. `MainWindow._on_animation_frame()` routes every frame through the 70 ms edit debounce (`main_window.py:793-820`, `574-591`). Even with zero decode/render cost, that alone limits output to about **14.3 FPS**, below the allowed 15 FPS. Actual decode and UI work lower it further.

For expensive renders, the player waits for completion and then immediately decodes the next frame. This avoids backlog but silently turns nominal real-time playback into slow motion because source timestamps still advance by the requested output cadence.

**Fix:**

- Bypass edit debouncing for already-decoded animation frames; retain coalescing for control edits.
- Use a monotonic presentation deadline based on when output is actually presented.
- Define whether lateness drops source frames, lowers actual output FPS, or pauses with a clear message. Do not silently relabel slow motion as requested-speed playback.
- Permit at most one bounded prefetch if it improves decode/render overlap; never introduce an unbounded queue.
- Use fake-clock tests for 15 FPS, slow renders, pause/resume, source replacement, looping, and minimization.

### M5/M6 — GUI blocking and shutdown ownership

`MainWindow.load_path()` calls `open_animation()` and `load_image()` synchronously (`main_window.py:765-791`). Large still decoding, GIF frame counting, decoder creation, and malformed-file probing can therefore freeze the interface. GIF `n_frames` probing may scan substantial input before playback.

`AnimationPlayer.shutdown()` waits up to five seconds, ignores the wait result, and then closes the active source (`animation.py:155-162`). `RenderController.shutdown()` can add another five-second wait (`workers.py:166-170`). Closing a native decoder while its read is still active is unsafe; a stuck codec also cannot be reliably cancelled by a Python flag.

**Fix:** asynchronous generation-safe opening, explicit cancellation/late-result handling, and no decoder closure until its active read has returned. Avoid long sequential GUI-thread waits. If hard timeout and crash isolation are product requirements, use a decoder worker **process** with bounded IPC/shared buffers; a `QRunnable` cannot safely terminate arbitrary native codec code.

### Error recovery and metadata

- `_decode_at()` catches any `OSError` and jumps to the segment start unless already there (`image_io.py:313-323`). This can conceal corruption as an unexpected loop. Distinguish deliberate loop/EOS handling from decoder failure.
- FPS/frame-count metadata is not sufficient for VFR. Prefer PTS; otherwise document CFR assumptions and actual behavior.
- Validate `start`, `end`, speed, FPS, dimensions, timestamps, and durations as finite and within explicit bounds. A probe confirmed that `NaN` start is accepted and later raises during `int()` conversion.
- End-of-stream should be based on decoder state as well as metadata, not only estimated frame count.

### Are the current restrictions reasonable?

| Current rule | Assessment | Recommended policy |
|---|---|---|
| Video/GIF file ≤ 512 MiB | Poor proxy for decoded memory; excludes ordinary large media even though playback is streamed. | Remove as a hard memory-safety limit for local streamed media. Optionally warn about slow storage/probing. |
| Video duration ≤ 600 s | Not inherently necessary for memory when frames are streamed. | Remove for sequential local playback; retain metadata sanity checks and a usable timecode UI. |
| GIF ≤ 10,000 frames | Not a meaningful memory bound if only current frames are retained; inconsistent with the video duration rule. | Permit lazy/unknown totals and stop at actual EOF; avoid eager full-file scans on the GUI thread. |
| Video edge ≤ 8192 and pixels ≤ 8K UHD | Real defensive bound, but an 8K BGR frame alone is about 94.9 MiB before decoder buffers/copies. | Keep a conservative default until native-memory measurements justify changes. Do not advertise unlimited resolution. |
| Working edge ≤ 1280 | Reasonable preview default. | Keep; optionally adapt with visible reporting, not silent export-setting changes. |
| Output FPS ≤ 15 | Reasonable ceiling, but current scheduling cannot reliably reach it. | Keep initially; fix timing and benchmarks before considering an increase. |
| Animation result ≤ 500,000 cells | Far too coarse as a universal cost model. | Use measured algorithm-aware budgets and actual-FPS feedback; allow heavier paused/still renders. |
| Speed 0.25×–2× | Reasonable UI scope for a preview. | Keep unless a product requirement says otherwise. |

Still-image limits also deserve memory-based documentation: 40 million RGB pixels are roughly 114 MiB for one RGB buffer, while RGBA conversion, NumPy arrays, Qt images, and temporary copies can multiply peak usage. The current limits should be described as conservative guards, not proof of a fixed memory ceiling.

### Can the application safely accept multi-gigabyte, multi-hour media?

**Yes for supported, well-formed local codecs and bounded frame dimensions—provided decoding remains sequential and bounded. No for an unconditional promise about every file.**

Required conditions:

1. Never load the whole file or retain all decoded frames.
2. Probe/open asynchronously and allow source replacement without stale callbacks.
3. Keep at most one decoding item, one presentation item, and optionally one explicit prefetch item.
4. Downscale immediately and bound native decoder threads/buffers where supported.
5. Use timestamps and sequential decode/discard; avoid seek-per-output-frame behavior.
6. Apply monotonic scheduling, backpressure, deadline-aware frame dropping or honest actual-FPS reporting.
7. Handle EOF, looping, corrupt frames, unknown duration, and slow/network storage explicitly.
8. Never close native decoder state while a read is active.
9. Keep dimension/decoded-memory guards and expose useful errors for unsupported codecs.
10. If the requirement includes hard timeouts or survival of native decoder crashes, isolate decoding in a process.

Long duration and large compressed size then primarily affect waiting/seeking cost, not steady-state memory. Arbitrary malformed files, huge native frame buffers, unavailable codecs, and blocking storage still prevent an absolute safety guarantee.

### Export semantics

TXT/PNG export currently exports the current rendered frame, not an animation. Make this explicit in labels or documentation, for example “Export current frame as PNG.” Do not imply GIF/video export. A future animated exporter should be a separate disk-streaming job with its own cancellation and storage limits, not an extension of the live-preview frame queue.

---

## Required feature specifications

### FR-1 — Disable mouse-wheel changes in the left settings panel

Install a reusable wheel guard on every value-changing input in the left panel, including sliders, spin boxes, double spin boxes, combo boxes, and font combo boxes added now or later.

Acceptance criteria:

- Wheel input never changes a left-panel setting, regardless of focus or hover.
- Keyboard arrows, typing, slider dragging, and accessibility actions still work.
- Wheel scrolling over a control should continue to scroll the containing settings area where practical; merely swallowing every wheel event is a weaker fallback and must be documented.
- Tests cover each widget family and verify both unchanged values and preserved panel scrolling.

### FR-2 — Named user presets

Place a preset bar at the very top of the left settings block, above the current Mode group. It contains a selector, **Save as…**, and **Delete…**.

A saved preset includes all left-panel editor settings: `RenderSettings`, character-set selection/custom characters, font family/preset/size, and grid visibility. Crop, squeeze, source media, and right-side playback trim are session/media state and are not part of a preset.

Behavior:

- Built-in rendering presets remain available and are read-only.
- Saving prompts for a trimmed, non-empty name. Reject case-insensitive duplicates or ask for explicit overwrite confirmation.
- Selecting a preset applies every captured setting atomically and triggers at most one render.
- Editing after selection shows a dirty marker while retaining the base-preset identity.
- Delete is enabled only for user presets and always asks for confirmation containing the preset name.
- Persist explicit presets even when session “Remember settings” is disabled.
- Use a versioned schema, validate loaded values, skip/report corrupt entries without crashing, and preserve unknown future-compatible data where practical.
- Add restart round-trip, overwrite, cancel, delete-confirm, delete-cancel, invalid-name, corrupt-storage, and atomic-render tests.

### FR-3 — Per-setting reset buttons

Add a small curled-arrow button to the right of every actual setting control, including sliders, numeric fields, combo boxes, font controls, character-set controls, and checkboxes. The preset bar itself does not need a reset icon.

Behavior:

- Use a theme-aware `↻`-style icon and a stable 24–28 px target that does not overflow the 315–470 px panel.
- Accessible name example: “Reset Brightness.” Tooltip should include the restored value where useful.
- Reset means the active preset’s value; for a custom/dirty setting with no corresponding base value, use the application default. Apply this rule consistently and document it.
- Keep buttons visible but disabled when already at the reset value, or use another consistent non-layout-shifting state.
- Related controls synchronize correctly: algorithm/dither/edge selection, charset preset/edit, font preset/family, autocontrast/cutoff enablement.
- A reset emits one logical change and does not cause a render storm.
- Retain a clearly named global “Reset render settings” action if desired; do not confuse it with resetting every application preference.

### FR-4 — Theme switcher in Settings

Add a theme combo box to `AppSettingsDialog` with:

- **Moonlit Dark** / **Лунная ночь**
- **Moonlit Light** / **Лунный день**
- **ASCII Monochrome** / **ASCII — монохром**

Apply the selected theme on dialog acceptance without restart, persist it as an explicit application preference, retranslate names on language changes, and leave the existing theme unchanged on cancel.

All hardcoded colors in `app.py`, `image_view.py`, `icons.py`, and exporter defaults must be routed through theme tokens or explicit parameters. Focus, hover, pressed, checked, disabled, selection, scrollbar, tooltip, dialog, popup, and reset-button states need coverage.

### FR-5 — Rebuild the dark theme from the moon example

The source image provides a coherent palette: deep blue-green `#16222B`, slate `#1F2B3A`, elevated blue `#2A354B`, silhouette `#0D1B1F`, moon amber `#F4BE67`, reflection `#3E5B68`, and water blues such as `#204861`.

Recommended starting tokens:

| Token | Value | Use |
|---|---|---|
| `window` | `#16222B` | Main window and left panel |
| `panel` | `#1F2B3A` | Toolbar/cards |
| `elevated` | `#2A354B` | Inputs and elevated surfaces |
| `preview` | `#0D1B1F` | Preview base |
| `border` | `#3E5B68` | Borders and inactive structure |
| `accent` | `#F4BE67` | Moon-inspired primary/focus accent |
| `accentText` | `#16222B` | Text on amber |
| `secondaryAccent` | `#204861` | Selection/checked alternatives |
| `text` | `#E8EBF0` | Primary neutral text |
| `mutedText` | `#A7B5C0` | Secondary text; verify contrast |

Replace the unrelated periwinkle accents with moon amber and water tones. Use dark text on amber primary buttons. The exact neutrals may be adjusted after contrast testing; target at least 4.5:1 for normal text and 3:1 for large text, icons, and focus indicators.

### FR-6 — Light counterpart

Create a true light theme, not an inverted filter. Suggested starting tokens are warm off-white `#F5F1E8` for the window, white/near-white panels, cool pale preview surfaces, dark slate `#1F2B3A` for text, and a darker amber for focus/icons where `#F4BE67` would lack contrast.

It must share layout and behavior with the dark theme, preserve readable disabled states, and avoid pure-white text on pale amber. Test all control states and both language layouts.

### FR-7 — Playful ASCII monochrome theme

Use grayscale colors, monospace typography, square/compact geometry, and text-glyph-based decoration. Examples:

- Checkbox indicators: `[ ]` and `[x]`.
- Slider groove/handle: `-----#-----` or `=====@-----`.
- Focus/selection: inverse video plus visible brackets or an outline.
- Borders and separators: `+`, `-`, `|`, and `=`.
- Buttons may use ASCII-inspired framing while retaining normal readable labels.

QSS alone cannot express every glyph-based subcontrol cleanly. Use small custom-painted controls or a targeted `QProxyStyle`; generated glyph pixmaps are also acceptable. Keep keyboard navigation, accessible names, hit targets, scrolling, and DPI scaling intact. The joke must not make values unreadable or hide focus/disabled/error states.

The ASCII theme changes presentation only, never the generated ASCII text. Theme-aware icons must update immediately.

### Theme-aware export

The recommended behavior is WYSIWYG: PNG export uses the active preview’s foreground and background unless explicit export colors are supplied. TXT output remains identical across themes. Add one export test per theme and ensure the ASCII theme still produces a legible image.

---

## Regression and release test plan

### Unit and integration tests

1. Parameterize every setting specification through model validation, widget round-trip, preset serialization, and per-field reset.
2. Test GIF variable delays, cumulative timestamps, zero/missing delays, looping, and unknown totals.
3. Assert sequential 60-to-15 FPS playback performs no per-frame seek.
4. Test CFR, VFR if supported, actual EOF, corrupt frame failure, trim restart, loop boundaries, speed, and finite-value validation.
5. Use a fake clock to verify presentation cadence, lateness policy, pause/resume, minimization, and no post-shutdown callback.
6. Verify bounded queue/source ownership under a slow renderer and during rapid source replacement.
7. Test large-file/long-duration policy with fake metadata so CI does not need multi-gigabyte fixtures. Keep optional real-media stress tests outside the default suite.
8. Test wheel guarding, preset persistence/confirmation flows, every reset binding, all themes, and PNG theme behavior.
9. Scan source recursively for untranslated user-visible strings and exercise actual export/decoder errors in English.
10. Update the Windows bundle smoke script so it does not depend on one Russian window title; verify default resources, themes, fonts, and a tiny real video/GIF inside the packaged app.

### Quality gates before release

- Ruff lint and format checks pass.
- Full pytest suite passes on Ubuntu and Windows for every advertised Python version.
- No new unexplained skips; font and media codec coverage is checked in a real Windows environment.
- The three themes are manually inspected at normal and high DPI in both languages.
- A real 60 FPS video, a variable-delay GIF, a large-dimension still, and a long streamed input are exercised without unbounded memory growth.
- The standalone executable is built from the exact tagged commit and passes the bundle smoke test.
- README.md and README.ru.md describe current-frame export, actual media limits, presets, reset behavior, and themes; screenshots are refreshed.
- Release notes list correctness fixes, performance changes, new UI features, supported platforms, and any remaining codec limitations.

## Recommended implementation order

1. Add characterization/regression tests for current timing, validation, and settings behavior.
2. Fix GIF timing, sequential decode, numeric validation, preview invalidation, and shutdown ownership.
3. Consolidate setting metadata and persistence; implement wheel guard, user presets, and per-field resets.
4. Extract theme tokens and implement the three themes with visual/accessibility tests.
5. Refactor `MainWindow` only along the established media/playback/settings boundaries.
6. Profile and tune animation budgets; decide on PyAV only after a packaging spike.
7. Update documentation, run all quality gates, build, tag, push, and publish the release.
