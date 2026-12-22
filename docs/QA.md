# QA — TRAKKART

Verification procedures (TRAKK standard).

## Fast loop (dev)

Local `.venv` only. The commands below use `.venv`.

```
.venv\Scripts\python -m pytest tests -q -p no:cacheprovider --no-cov -m "not slow" -n auto
```

`-n auto` (pytest-xdist `>=3.9.0`, pinned in `requirements-dev.txt`) is the big lever: ~11x faster locally
(6.4 min → ~35 s). Without it, use `-n 4` or nothing.

### CI rules (test seams)

Two failures that only show up on runners and are easy to reintroduce:

- **No absolute local paths in tests.** Subprocess `cwd`/commands must use the
  repo root (`Path(__file__).resolve().parents[1]`), never a dev path such as
  `D:\...`. A local path makes CI fail with `NotADirectoryError`.
- **Patch stable seams, not moving backends.** UI/debounce tests patch
  `app.ui.preview_controller.render_still` (the single function `refresh()`
  calls). Do not patch `render_service.render_full` or `app.gpu.*`: preview
  routing (CPU ↔ GPU ↔ worker) moves those, the mock counts 0, and CI fails
  while the feature is healthy (CI #148, `test_debounce_coalesces_renders`).
  Count the seam and delegate to the real function.

Quick guard:

```
.venv\Scripts\python -m pytest tests/test_stability.py::test_debounce_coalesces_renders -q
```

### Per-commit subset gate (deterministic)

```
python scripts/gate.py            # affected subset from the diff + flake8
python scripts/gate.py --list     # area -> targets table (source of truth)
```

`scripts/gate.py` resolves the per-commit subset by area (see
`docs/TEST_MAP.md`); it refuses (exit 2) when `tests/reference_hashes.json`
is in the diff without `--allow-hash-bless`. Pre-commit/pre-release guards:
`scripts/check_secrets.py` (added-line secret scan) and
`scripts/check_release.py` (version vs CHANGELOG/tag).

## Full suite + coverage

```
.venv\Scripts\python -m pytest tests -q -n auto
.venv\Scripts\python -m pytest tests -q -n auto --cov=app --cov-branch --cov-report=term-missing --cov-report=html:data/quality_html
.venv\Scripts\python -m flake8 app tests tools main.py build_installer.py
```

> `coverage run` misses xdist workers (separate processes) — always go through `pytest-cov` as above.

## Smoke matrix (motor×paleta)

```
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_smoke_matrix.py -q -p no:cacheprovider --no-cov
```

165 casos en ~1.6s: `METHODS` × `[None, SLIME, VAPOR, EMBER]` a 32px + fila ED × `serpentine=True` (asserts de humo: `Image`, dimensiones, `convert("RGB")`). Es `not slow`: corre dentro de la puerta (`pytest tests -m 'not slow'`).

## Reference hashes (puerta de píxeles)

```
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_reference_hashes.py -q -s -p no:cacheprovider --no-cov
```

38 hashes (`METHODS` sin hardcodear, 32px + `SLIME`, `serpentine=False`) en `tests/reference_hashes.json`: sin `BLESS` compara y falla listando motores (nunca regenera en silencio); con `BLESS=1` (+ `-s` para ver el diff impreso) re-bendice a decisión humana. Es `not slow`: corre dentro de la puerta (`pytest tests -m 'not slow'`). Re-bendice tras cambio intencional de píxeles o upgrade de Pillow/numpy, mirando el diff antes de commitear el JSON.

Puerta luz lineal (P10, opt-in): ON cambia los píxeles ED/ordered/hilbert (gradiente floyd lineal ≠ gamma, ambos válidos); OFF es byte-idéntico (hashes de arriba verdes sin re-bless). Pines en `tests/test_engines.py` (EOTF roundtrip, ON-difiere, OFF-idéntico, specials ignoran el flag).

Puerta sRGB ICC (P11, opt-in): OFF es byte-idéntico (sin flag == `icc=False` en PNG/JPG/WebP/TIFF); ON embebe el blob sRGB (`info["icc_profile"]` releído del fichero, igual al generado). Pines en `tests/test_export.py` (blob válido, OFF-idéntico, ON-embebe PNG/JPG) + `tests/test_export.py` (roundtrip `ExportOptions.icc`, prefs mirror-DPI, checkbox del diálogo).

## Motors grid (dic-2026)

```
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_dither.py -q -p no:cacheprovider --no-cov
```

6 tests: el diálogo levanta 38 celdas (`METHODS`), `fill_all` las rellena, el clic en una celda aplica el método (`cmb_method` + refresh, sin cerrar) y sin imagen no abre (status honesto).

## Re-arquitectura R0–R4 (dic-2026, cerrada)

Sin cambios de UX ni de píxeles. Dueños tras el cierre: dims → `app/canvas.py::doc_dimensions` (el canvas vivo manda; `Preset.export_size` es propiedad derivada `max(canvas_w, canvas_h)`); export → `app/services/export_service.py::export_full` con firma keyword-only única (`run_export`/`_run_export_sync`/`ExportWorker` en el mismo orden `size, format, quality, …, social, dpi, icc, …`; el tamaño siempre sale del canvas vivo, las prefs nunca guardan tamaño); UI → `MainWindow` fachada fina (184 nombres públicos intactos, cuerpos en `ui/*_controller|flow|assembly` + `ui/panels/`); preview/anim → un solo `to_canvas` + fachada de cachés coherente, redondeos intactos. Puerta de cierre: cero llamadas posicionales a `run_export`/`export_full` (grep), `tests/reference_hashes.json` sin re-bless, suite `not slow` + `tools/audit/fuzz_presets.py --cases 120 --seed 7` + flake8 120, `main==origin/main`.

## Oleadas split (dic-2026, cerradas)

Splits mecánicos, cuerpos verbatim, cero UX y cero píxeles. Tras el cierre: `params_controller` (SIM A: `params_build` + `morph_chain` + `recipe_undo` + `method_stepping`), `contain`/`stretch` delegan al pipeline (SIM B), sin muertos ni bypass de fachada (SIM C); `export_dialog` → ensamblaje + `export_plan` + 4 `export_sections_*` (D), `clip_controller` → fachada + 6 `clip_*` (E), `presets` → fachada + `preset_schema/model/store` (F); `main_window` → 11 grupos movidos a 5 `window_*` (G), `export_flow` → fachada + 5 `export_flow_*` (H), `settings_dialog` → ensamblaje + 4 `settings_sections_*` (I), `app/clip` → fachada + `clip_probe/read/dither/mux` (J), `app/exporter` → fachada + `export_names/estimate/writers` (K). Reglas de aceptación por pieza: fachada re-exporta todos los nombres usados fuera (incluidos `_privados` y constantes; diff de inventario vacío), cuerpos AST-idénticos salvo indirecciones de fachada declaradas para pines `monkeypatch`, sin tocar importadores ni tests. Puerta por pieza: suite `not slow` con `-n auto` (los conteos a mano no valen; re-correr ante la duda) + fuzz 120/semilla 7 + flake8 120 en trackeados + push, `main==origin/main`. Aparcados con ruling: `params_build`, `pipeline`, `particles/engine`, `anim/frames` quedan enteros (una cohesión cada uno); `closeEvent` explícito (import circular si usa `super`); `tools/make_slideshow.py` sin trackear fuera del gate.

## Gates (release)

```
.venv\Scripts\python tools\quality_metrics.py
```

Must pass all 5 gates and write `data/quality_report.json`.
If `coverage` fails, check the HTML report for uncovered lines in `app/`.

## Gherkin

```
features/dither.feature   :: 3 scenarios (B&W Bayer, palette Bayer, dispatch)
features/floyd.feature    :: 1 scenario (B&W Floyd)
features/export.feature   :: 4 scenarios (palettes, main image + thumb, smoke 500B, apng mirrors gif)
features/presets.feature  :: 2 scenarios (roundtrip, bundled never overwritten)
features/batch.feature    :: 1 scenario (3-image batch, 2 PNGs each)
features/adjust_text.feature :: 2 scenarios (brightness differs, valid metadata)
features/history.feature  :: 1 scenario (export gets logged)
features/dnd.feature      :: 2 scenarios (blob is not batch, http download)
features/canvas.feature   :: 3 scenarios (9:16 export, crop clamp, free Custom 1920x800)
features/kernels.feature  :: 7 scenarios (Atkinson, blue-noise, halftone, JJN, numba parity, new kernels, Hilbert)
features/fx.feature       :: 4 scenarios (scanlines, replace-color, duotone, halftone)
features/vector.feature   :: 2 scenarios (valid SVG with rects, layered ink groups)
features/flow.feature     :: 4 scenarios (chromatic aberration, deterministic slice, pixel sort, mosh modes)
features/gif.feature      :: 3 scenarios (N frames, glitch animates ED, mix ping-pong loop)
features/safety.feature   :: 2 scenarios (giant image, huge vector)
features/color_pro.feature :: 3 scenarios (auto-extract, source/depth, daltonism deterministic)
features/fx_stack.feature :: 3 scenarios (stack order, jpeg neutral, gradient map)
features/engines3.feature :: 3 scenarios (cmyk/ascii/edges, motif, vector-pro)
features/motion.feature   :: 5 scenarios (drift determinism, paste-up neutral, motion freeze, backend-missing skip, crt drift)
features/morph_modes.feature :: 11 scenarios (burst determinism, stagger-off legacy, blocks ends assembled, elastic loop + fat-dot joints, match-travel pour, tint, trail, shade, point-cap density, ...)
features/ux.feature       :: 2 scenarios (viewport modes, heavy presets)
features/clip.feature     :: 12 scenarios (clip dither deterministic, trim inclusive range, in-point seek, empty envelopes identical, grain ramp moves, full-length plan, quiet vs noisy estimate, envelope key, short track warns, strip layout, proxy vs source estimate, xfade opt-in)
```

Total: 81/81. Steps live in `tests/bdd/test_steps_*.py` by domain (scenarios bound per module), shared givens in `tests/bdd/conftest.py`, `ctx` fixture in `tests/conftest.py`.
Current suite: 1458 tests (1306 fast + 152 slow; `slow` = whole files with `pytestmark = pytest.mark.slow`, excluded with `-m "not slow"` in the fast loop). Test files were consolidated dic-2026 (fusión por área, 0 tests borrados): 46 files = 26 merged areas + 20 standalone (oracles, UI suites, BDD stays separate).
`tools/bench/bench.py` is manual (not a gate): B&W 960px ~0.01s, color 960px ~0.02s with numba.
If you add a scenario, update the `gherkin` gate in `tools/audit/quality_metrics.py` and this file.

## Modulation matrix (v2.21)

Matrix coverage lives in pytest (`tests/test_modulation.py`: engine
normalize/eval/resolve/apply; `tests/test_mod_ui.py`: panel routes,
curve editor, scrub, `M` badges, live hint) + the standard gate
(`pytest -m "not slow" -n auto` + flake8). No new Gherkin scenarios by
design. The legacy session-envelopes engine (`app/envelopes.py`,
`dither_clip(..., envelopes=...)`, `clip.feature` scenarios) stays
pinned for compatibility; the panel now edits the matrix, and session
envelopes stay out of preset meta.

## Clip import + v2.1 crash hunt (nov-2026)

```
python -m pytest tests/test_v21_bughunt.py tests/test_clip.py -q -p no:cacheprovider --no-cov
```

- **Root cause of the "load a video then clear" crash:** a running
  `QThread` was dropped (refcount 0) and Qt aborted the process with
  `QThread: Destroyed while thread is still running` (fast-fail
  `0xC0000409`, no traceback in `trakkart.log`). Three paths did it:
  `preview_controller.on_done/on_error` (cleared `_preview_worker`
  while the render was still emitting), `new_project` (nulled it on a
  live thread) and `closeEvent` (blocked signals but never waited, so
  the wrapper died at interpreter exit).
- **Guard:** `app/ui/thread_safe.py` — `retire()` deletes idle workers
  and *holds* live ones until their `finished` signal; `stop()` blocks
  signals, waits up to 5s and orphans a stuck render instead of
  destroying it. Reproduced on v2.0 with a still image (exit 0 now).
  The same pattern was also fixed in the export worker (`on_export_done`
  / `on_export_error`, the heaviest path), the watch cycle
  (`watch_stop`) and the Settings extra installer.
- **New project** now closes the session clip (frees ≤120 proxy frames
  + dither cache), cancels the in-flight preview safely and bumps the
  video token so a late VIDEO result cannot resurrect frames after the
  wipe.
- **Clip cache:** opening another clip clears `_clip_dither_cache`
  (it is keyed by frame index, so frame 0 of clip B used to show clip
  A's cached bitmap when the recipe was unchanged).
- **MP4 truncation notice:** imageio reports `nframes=inf` for long
  MP4s; the cap flag is no longer overwritten, so a 54-min video now
  says "truncated/capped at 120f" (measured: 2GB import now 0.5s,
  120f dither 1.05s ≈ 9ms/frame).
- **Proxy scaling lives in ffmpeg** (nov-2026 research): the reader
  gets `size=`/`-s` after a header-only probe, so 4K frames never cross
  the pipe at native size. Measured: 4K/452MB 12.9s → 1.2s (11x),
  2GB 5.4s → 0.5s, 1080p 3.3s → 1.1s, identical 720x405 proxy and
  120f cap. Do not "optimize" by calling `count_frames` (decodes the
  whole file); `nframes=inf` is expected. Autorotate is already handled
  by ffmpeg (phone display matrix); VFR sources still duplicate frames
  (roadmap item).
- **Soundtrack mux:** the output is cut at the *video* duration
  (`-t`), so a 0.4s track no longer shrinks a 2s clip; `-af apad
  -shortest` over a copied video stream **hangs** ffmpeg (never use
  it). Writes `*.part` and renames; a failed mux keeps the silent MP4
  instead of deleting the encoded video.
- **Backend detection:** `has_video()` now also checks the bundled
  ffmpeg binary, so `imageio` present + binary missing shows the clean
  `VideoBackendMissing` message instead of a raw ffmpeg failure.
- **Clip exports never overwrite** (stills already renamed): GIF/ZIP/MP4
  pick the first free name (`base_2`, `base_3`…), so re-exporting does
  not destroy an earlier render.
- **VFR normalization:** the MP4 reader always passes `-vf fps=N`
  (N = rounded source fps, clamped 2–60). CFR is a passthrough
  (byte-identical frames); VFR collapses to an honest CFR (30 real →
  29 reads ≈ duration × N instead of 57 duplicates). `info` fps is the
  effective rate; no UI change (automatic).
- **Unified clip UX (user request):** clip export moved out of the
  panel into the Export window (Clip section: GIF/MP4/ZIP + fps + track
  picker, honest `(clip, rendered at export)` plan rows, collision
  aware, clip-only with no still open, no prefs/quick pollution). The
  panel is watch-only: ▶ Play loops the dithered trim, slider scrubs,
  canvas always dithered. Shared render core (`render_clip_export`).
- Pins: `tests/test_v21_bughunt.py` (28: thread life-cycle for preview
  / export / watch / pip, project wipe, cache hygiene, corrupt input,
  unknown nframes, ffmpeg-side proxy (`_proxy_dims`), short-track mux,
  partial-file cleanup for mux + encode, collision rename) +
  `tests/test_clip.py` (3: GIF in-point skip, MP4 input `-ss` + clamps,
  VFR normalization) + `tests/test_ui_export.py` (3: clip dialog
  section/plan/options, clip-only stills-off, real GIF via
  `export_flow`) + `tests/test_ux.py` (+2: MOTION source XOR, Details,
  titles; clip follows still Crop) + `tests/test_ui_render.py` (+1: W×H
  aspect link). Gherkin 68 (+1 in-point seek).
- Unified MOTION line (user request): source radios Animate still XOR
  Clip footage (one box visible, canvas titles `MOTION · …`); opening a
  clip selects footage, enabling Animate returns to the still; both
  timers/painters guard the other side. Timing + proxy collapsed under
  Details (stale Rebuild stays visible).

## Canvas invariants (nov-2026 bug hunt)

```
.venv\Scripts\python -m pytest tests/test_canvas.py tests/test_vector.py tests/test_export.py -q -p no:cacheprovider --no-cov
```

- `contain` caps the working canvas at the document long side (or the source
  long side when no doc is known): no more 4000x7111 sheets of black bars,
  and SVG grids stay inside the cell cap on large sources.
- `cover` never returns a 0-pixel side (1px source + extreme custom ratio).
- Exports reject empty renders before writing and build the thumb first
  (no partial bundles).
- Changing ratio inside the crop editor fills W/H (same rule as CANVAS);
  label, export and metadata agree.
- Preview canvas: Fit fills the viewport, 100% renders full/document pixels
  on demand (async when heavy), wheel zooms at the cursor, drag pans,
  double-click fits. A big pixmap never drives the window minimum. Wipe
  100% keeps the framed original (no raw-source jump) and safe-area guides
  stay on the wipe.
- Adaptive proxy: 640px floor, viewport-sized up to 1600px (HiDPI aware);
  resizing the window schedules one debounced re-render in Live.
- Wipe is draggable on the canvas (left drag; middle-drag pans); the slider
  and canvas stay in sync.
- Crop editor contain/stretch/blur cache their canvas + pixmap (repaints
  are ~1-4ms on a 12MP photo instead of 160-520ms).

## Output budget, tiny sources, zoom badge (nov-2026)

```
.venv\Scripts\python -m pytest tests/test_canvas.py tests/test_window.py -q -p no:cacheprovider --no-cov
```

- `OUTPUT_MP_BUDGET` (36 MP): the Document panel and the export dialog show
  an amber `⚠ <n> MP` and a tooltip when the doc is bigger. Soft warning
  only: the render/export still runs (the user asked for that size).
  `output_megapixels()` / `output_budget_note()` are the single source.
- Sources at or below `TINY_SOURCE_SIDE` (64px) use NEAREST in
  stretch/blur frames, so a 4px checkerboard keeps its two ink colors
  instead of blending into intermediate hues.
- Blur radius is `max(1, min(w, h) / 24)` instead of the old 8px floor:
  a 16x9 canvas no longer becomes one flat smear and the backdrop stays
  readable behind the sharp foreground.
- The zoom badge in the preview title row is clickable: Fit <-> 100%
  (same `_full_preview` flags as View -> Fit / 100%).

## Particle density: canvas-relative cap (nov-2026)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "point_cap or particle_density"
```

- Root cause of "color/form lost at Full/doc": `MAX_POINTS` was a fixed
  120k cap. A 3000px morph dither (~8.4M ink points with a palette) was
  subsampled to 120k dots = 1.3% of the area, while a 1600px preview used
  the same 120k on 2.56M px = 4.7% (3.5x denser).
- `point_cap(side)` keeps the 120k budget at the 1200px reference and scales
  it by area, clamped at `MAX_POINTS_HARD` (900k, reached at ~3300px).
  Measured 1:1 ink density: 9.0% (1600px) vs 9.3% (3000px); before it was
  5.2% vs 1.6%. Render cost at 750k points: ~31ms/frame; travel matching
  ~240ms per leg (background worker; export sizes <=1080 stay cheap).
- Small canvases (<=1200px) are byte-identical to the old cap: the floor is
  `MAX_POINTS`, so GIF/MP4 exports do not change.

## Particle disperse (v1.6, solo dispersion)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov
```

Engine: `app/particles/` (BW dither -> points -> breathe `sin(pi*frac)`, loop-perfect; `app/disintegrate.py` is a shim).
GIF bridge: `app/anim/frames.py::gif_dissolve_frames` (reuses `save_gif` + `video_io.write_mp4`; `app/gif.py` is a shim).
Presets: `ASH_WIND` (wind) + `DUST_RANDOM` (random) via `dissolve_*` fields.

## Morph A->B + dissolve UI (v1.7)

MOTION modes `dissolve` (one image loop) + `morph` (A->B through one cloud).
Second image: `Morph image...` button in MOTION (session-only, `win.morph_src`).
Without B, `morph` falls back to a dissolve of A (hint in `lbl_compat`).
`gif_frames(..., img_b=...)` dispatches both; preview (`VideoWorker`), export
(`export_full(morph_src=...)`) and batch share the path. Strict 0=off holds.

## Morph chain + MORPH page (v1.8)

`morph_chain_frames([A,B,C...])` splits frames per segment (cap 6 total: A + 5);
`gif_morph_frames`/`gif_frames(img_b=list)` accept lists. Batch without chain
images falls back to dissolve.
MORPH accordion page owns dissolve params + playlist (Add/Remove/Up/Down/Clear,
`win.morph_list` + `morph_src` alias); MOTION keeps Mode/Frames/FPS/Length.
Morph needs chain images (hint); live preview auto-enables video on pick, and
the video bar scrubs A->B->... without exporting.

## Morph aspect fit + per-image crop (v1.10)

Chain images no longer stretch: each B..F is cover-fit to A's canvas with its
own focus (X/Y 0-100) + zoom (1-4x) — same `crop_cover` semantics as IMAGE.
A honors the preset canvas (ratio/crop/focus/zoom). MORPH page has Crop X/Y/Zoom
sliders bound to the selected chain row; session-only (not in preset).

## Morph timing: holds + per-segment budget (v1.9)

Research: ImageMagick `-set delay "%[fx:(t==0||t==n-1) ? 150 : 8]"` (pause only
assembled ends), ComfyUI `still_image_delay_ms` (default 2500ms per end),
Pillow per-frame `duration=[...]` list.
Here (v1.9–v1.15, sacred Length): `dissolve_hold` seconds per end (MORPH Hold slider 0-3s, default 1.0)
-> duplicated assembled frames (GIF uniform fps + MP4 + preview scrub all work,
no duration-list quirks). Transition budget: morph reserves 2 frames minimum per
segment so every form appears assembled; joints sample `q=j/(nk-1)` (no pop);
holds shrink to fit the 64-frame cap (transitions win). The Length spin
is the readout (the old duration label was removed 2026-12-01 as clutter);
hint when a segment gets < 8 frames.

## Sacred Length (editable total, no pad)

Hold-manda stays the engine rule (total = transitions + requested
holds, never padded), but the Length spin is editable again (0.5–60s,
was read-only): it is the sacred total for every MOTION mode.
Particle (dissolve/morph): editing Length solves the Hold needed
(clamped 0–3s, honest short-message when unreachable); dragging Hold
still adds time and Length follows. Rest (phase/hue/both/glitch/mix):
editing Length sets n = Length x FPS (capped at 900f, honest message,
FPS never lowered); FPS changes keep the seconds and only gain/lose
frames (quality).
`dissolve_length` stays in presets for compat but is ignored; no new
preset fields — Length derives from Frames/FPS/Hold. Holds only
shrink against the output cap (900 GIF list/preview, 3600 MP4
streaming); transitions always win. Non-particle MP4 over the GIF cap
streams forward-only (no ping-pong expansion, long-clip precedent);
MP4-only over the RAM budget skips the list entirely.

## Social delivery (R1+R2, Spotify Canvas shaped)

- R1 recipe `CANVAS_916`: 9:16, export long side 1920 (= 1080x1920),
  dissolve 64f/30fps/Hold 2.7s → 226f = 7.53s closed loop (inside the
  3–8s window, under the ~7.9s rejection reports). Faststart + exact
  dims come from R5+R6 underneath.
- R2 Canvas check (split by data locality): the export dialog warns
  when a 9:16 doc would export MP4 at full-doc size or outside 3–8s
  (the old VIDEO duration-label hint was removed 2026-12-01 with the label).
- R3 beat grid REMOVED (too fiddly): no more ♫ BPM/Bars row, no
  `hold_for_target`. Sacred Length (editable spin) covers every mode
  instead — particle solves Hold, rest derive n = Length x FPS.

## Animated WebP (R7)

```
.venv\Scripts\python -m pytest tests/test_gaps.py::test_save_webp_roundtrip_and_estimate tests/test_gaps.py::test_export_service_webp -q -p no:cacheprovider --no-cov
```

`save_webp()` = `save_gif()` mirrored to full color (no 128 quantize);
`estimate_webp` = GIF//3 (hold-aware since R8). Dialog-only like
MP4 (batch stays GIF): checkbox + plan + collisions + `export_full(webp=True)`.
Unit-covered, no new Gherkin scenarios (gates stay 52).

## Honest weight (R8)

`estimate_gif(n_trans, w, h, n_hold_forms)` = transitions at full
cost + 1f per still form (Pillow merges identical holds; measured
114f→1f). Migrated: duration label (mirrored ping-pong no longer doubles),
dialog (900f plan once for GIF+WebP) and `_estimate_bytes`
(extra gif_trans/gif_forms, default = old shape for batch).

## Ink separations (R9)

```
.venv\Scripts\python -m pytest tests/test_export_sizes.py -q -p no:cacheprovider --no-cov
```

`app/separations.py`: nearest-color plates (L, black ink on
white, row-chunked) + crosshair-in-circle per corner on every
ink + `effective_palette` (same resolution as the pipeline:
custom > SOURCE extracted > BW > named+depth). Separated from the
exported main ("separate what you see", same size). Dialog-only
(checkbox + plan + collisions); no batch. Unit-covered, Gherkin 52.

## Morph F1: fields × stagger × ease (§7.7)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py tests/bdd/test_steps_morph.py -q -p no:cacheprovider --no-cov
```

11 fields (`wind/random` legacy + burst/suction/vortex/rain/rise/
wave/ripple/flow/blocks), 5 staggers (off/rank/radial/scan/sweep,
joint-pinned: joints stay assembled under holds), 3 eases
(sine/cubic/linear; elastic/bounce = F2). Legacy triple
wind/off/sine byte-identical (fast path). 3 preset fields with
migration (defaults = legacy). Gherkin 55 (`morph_modes.feature`).
Deviations from research noted in §7.7 (rise+linear in F1, flow
closed-form not baked, blocks 15% peak anchor).

## Morph F2: elastic/bounce + dot-size + preset pack (§7.7)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "f2 or preset_pack or elastic"
```

elastic/bounce close the loop (peak ≤1, joints at 0);
`dissolve_dotsize` 1-4 swells dots with the envelope (joints at 1px,
MORPH slider); bundled EMBER_RISE (rise/floyd), GRAVITY_DROP
(rain/bayer8), POUR_FAKE (flow+rank+amount 0.5). 4th Gherkin
(elastic loop + fat-dot joints). Gates 56.

## Morph F3: travel/pour A->B (§7.6)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "f3 or travel"
```

`dissolve_travel` 0-1 (default 1 = pour; 0 = legacy cloud byte-identical) +
MORPH Travel slider; `match_travel()` seeded-greedy 1:1 (grid +
expanding rings, padded counts, empty-safe fallback); pour mixer =
smootherstep over stagger-shifted q (joints exact, no seam jump),
cloud gated by the ease envelope; strict 0=off hard-cuts even with
travel on; blocks ignores travel. 5º Gherkin (pour ends + seam).
Gates 57.

## Morph F4: color particles (§7.6)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "f4 or tint"
```

`dissolve_tint` 0-1 (default 0 = legacy BW) + MORPH Tint slider;
`sample_colors()` per-dot source hues (travel legs lerp src→dst),
`tint_strength()` = preset x loop envelope (joints land black =
byte-exact stills), `tint_dots()` None at 0 (legacy rasterizer
untouched; all-black equals the L path pixel for pixel);
`render_points(..., colors)` vectorized RGB path (kxk blocks incl.);
strict 0=off gates tint off (frozen stills). 6º Gherkin
(tinted mid + black ends). Gates 58.

## Morph F5: motion trails (§7.6)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "f5 or trail"
```

`dissolve_trail` 0-8 (default 0 = legacy) + MORPH Trail slider;
`trail_decay()` age falloff × envelope (`ghost_entries()` oldest→
newest, joints ghost-free = byte-exact stills); `render_points(...,
trail)` paints ghosts before the core (gray ints / faded hues,
kxk sizes kept); per-leg deque reset, O(K·n) RAM-bounded; strict
0=off skips ghosts. 7º Gherkin (ghosts mid + clean joints).
Gates 59.

## Morph F6: Heckel shade (§7.6)

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "f6 or shade"
```

`dissolve_shade` bool (default off = uniform) + MORPH Shade checkbox;
`darkness_map()` per-dot source darkness, `frame_dot_sizes(...,
shade=)` scales 1..dotsize by darkness x envelope (joints stay 1px);
length mismatches fall back to uniform; Dots=1 keeps the legacy None
path; strict 0=off untouched (frozen stills need no sizes). 8º Gherkin
(dark dots bigger + sharp joints). Gates 60.

## Morph F7: palette following

```
.venv\Scripts\python -m pytest tests/test_disintegrate.py -q -p no:cacheprovider --no-cov -k "f7 or ink or paint"
```

`morph_ink()` renders the form's still first (BW dither = legacy,
palette = palette-dithered still, `inked_points()` dark-dot extract +
per-dot ink colors); `dissolve adjust` grades the dots, COLOR palette
prints the inks at full strength (joints = ink stills = holds, no
pop); BW presets keep every byte identical; strict 0=off holds.
9º Gherkin (ink dots + ink ends). Gates 61.

## ASCII mode integration: columns-rule config end to end

```
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_config.py tests/bdd/test_steps_dither.py -q -p no:cacheprovider --no-cov
```

`ascii` dict on Preset/RenderSpec/meta (`normalize_config` clamps:
columns 20-300, gamma 0.5-2.5, dither 0-100, mono/source/palette);
`render_spec` passes it to `ascii_render` (batch/CLI inherit via
`to_render_kwargs`); DITHER ASCII box (preset + custom, columns,
gamma, color, ink/bg, invert, dither, ramp preview, unsupported-glyph
warning) visible only for `ascii`; `pixel_size` ignored by design.
10º Gherkin (ASCII keeps size + deterministic). Gates 62.

## Perf round (measured, nov-2026)

| Lever | Before | After | How verified |
|---|---|---|---|
| GIF RAM peak (226f@1080x1920) | ~1.9GB transient (rgb+P lists) | ~0.5GB (incremental quantize) | code read + determinism test |
| Absurd GIF (3000px/424f) | OOM kill (~9GB) | fail-fast MemoryError (`MAX_GIF_PIXELS` 1.2GP) | trip tests (save + builder) |
| Startup (dev import) | 0.86s (numba 47%) | 0.39s (lazy import, compile at 1st ED render) | importtime + fresh-interp test |
| `test_history_prune` | 14–29s (fsync ×1010 commits) | 0.76s (bulk seed + prune-when-needed) | durations |
| MP4 downscale 226f | ~12s bicubic | ~7s bilinear | microbench x5 |
| Median-cut on frame 0 | 2× (waste) | 1× (palette reused, byte-identical) | determinism test |
| `-pix_fmt` duplicate | ffmpeg warning | gone (imageio adds yuv420p; meta asserts it) | immeta check |

Deliberately NOT done: numpy ED paths (dead code in practice —
numba ships in requirements+exe, fallback+parity cover it);
touching batch/proxy/debounce (already right); exe-size audit
(needs a rebuild to measure; UPX rejected for SmartScreen).

## Polish (R12+R13)

```
.venv\Scripts\python -m pytest tests/test_ux.py -q -p no:cacheprovider --no-cov
```

- R12: 9:16 still previews (sync + async) + crop editor frame show
  250px chrome bands + dashed amber edges (fractions of height, any
  scale); View → Safe areas 9:16 default ON, display-only. Video
  frames excluded (per-frame cost).
- R13: Wipe slider under the preview (ORIGINAL left / result right,
  amber divider, 0 = off); original aligned through the live canvas;
  display-size composite; hold wins while held; video ignores it;
  survives refreshes via the `redisplay` router. Manual: drag wipe on
  a 9:16 cover, toggle safe areas, hold-to-compare still shows pure
  ORIGINAL.

## Headless CLI (R10)

```
python main.py --cli --list-presets
python main.py --cli --preset SLIME_FS --in cover.png --out out
python main.py --cli --preset SLIME_FS --in covers --out out
.venv\Scripts\python -m pytest tests/test_interfaces.py -q -p no:cacheprovider --no-cov
```

`--out` is always a folder; bundle = batch UI; skip-existing;
safety guard on single; stateless (no history); jobs=1 fixed
(spawn-free in exe). `--cli` dispatches before importing Qt
(fresh-interpreter test asserts it). Exit 0/1/2.

## Watch folder (R11)

```
.venv\Scripts\python -m pytest tests/test_watch.py -q -p no:cacheprovider --no-cov
```

File → Watch folder… (checkable): input/output + fixed preset by
name (reloaded each cycle: edit it and it applies). QFileSystemWatcher
+ 2s debounce + 3s settle (never bakes partial copies) +
idempotent skip-existing + BatchWorker jobs=1 + stateless (no
history) + zero modals (status only). Stop: same menu, close app,
or deleted preset. Unit-covered with synchronous worker stub (no
event-loop waits), Gherkin 52.

## Morph loop + equal holds + honest MP4 (v1.15)

- Loop (MORPH "Loop (last → first)", default ON, `dissolve_loop` preset):
  last form morphs back into A through one cloud; opening and closing
  frames are byte-identical A; A's hold share splits across both ends.
  With loop closed, ping-pong is skipped (already seamless).
- Holds are shared equally across forms (≤1f apart);
  `hold_joint` accepts a per-joint list end-to-end. (Length pad removed
  since Hold-manda: total = transitions + holds.)
- MP4 size (Export dialog): Canvas/1080p/720p, default 1080p (stills stay
  full-doc). Estimate is content-aware (noisy transitions vs duplicated
  holds, calibrated with x264); hints above ~100MB, warning above ~400MB.
- Export dialog animation spec always follows the live VIDEO section;
  stale prefs can no longer smuggle a morph mode into a mix export.

## v1.7 datamosh codec + segments + export hygiene
```
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_transitions.py tests/test_motion.py tests/test_export.py tests/test_gaps.py -q -p no:cacheprovider --no-cov
```

- 10 flavors (`MOSH_MODES`): 7 classic + `bleed`/`hold`/`tear`. Same rules
  for every mode: `(img, amount, seed, size)`, amount 0 = off,
  deterministic, unknown mode -> `blocks`; old presets byte-identical.
  The combo, FX stack and GIF mix dispatch by `mosh_mode`.
- Repeat ×1-8 per morph leg (`plan_segments` + `repeats`): frame count =
  `segment_total`, replay is byte-identical, clamps at 1/8, session-only
  (not a preset field). GIF and streamed MP4 report the same count.
- Stale preview badge: `clip_fingerprint()` covers source + preset meta +
  chain repeat + anim spec; the ⚠ + Rebuild appear only when VIDEO frames
  predate current inputs. Exports always re-render, so MP4s never go stale.
- Encoder: MP4 defaults to software H.264 (`libx264`, bundled). The
  opt-in "Hardware MP4 encode" checkbox (F3) probes NVENC/QSV/AMF with
  a real frame at export; probe/encode failure falls back to libx264
  with an honest note (`tests/test_hw_encode.py`, incl. real NVENC when
  present). Default off: MP4 bytes identical to before.
- GPU post-FX (F4, preview only): `supports_post` all-or-nothing gate;
  candidate stack parity ≤1 LSB in `tests/test_gpu_parity.py`; any
  active non-candidate (grain/dust/mosh/jpeg/blur/pixelsort/…) keeps
  the whole tail on CPU. Export/batch/CLI/video never use the GPU tail.
- GPU export (G8, opt-in): `gpu_export` pref (default off) renders the
  still and plain animation frames via the GPU full chain at document
  size when supported, CPU fallback per still/frame with an honest
  `notify` note; dissolve/morph stay CPU. Gate:
  `tests/test_gpu_export.py` (prefs/plumbing, GL-absent fallback
  byte-identical in stills and frames, real-GPU render when present).
  Default off: export bytes identical, `reference_hashes.json` intact.
- Preview optimizations (Plan H, preview only): H4 debounce restarts on
  every change; H1 proxy GPU stage cache (separate from the CPU stage
  cache) + final-result memo (exact A/B tweaks instant, export-sized
  renders bypass both); H3 segmented post tail — mixed stacks run maximal
  GPU stretches between CPU-locked entries with per-segment CPU replay on
  GL failure, parity ≤1 LSB per segment
  (`tests/test_gpu_segmented_tail.py`, real GL); H2 draft tier while the
  last interaction is recent (proxy side ≤480, Ink grids capped
  dye≤256/vel≤96/pressure≤12 only with `pre_ink>0`, idle refine to
  document size on settle; exports never see draft) and `pre_ink>0` counts
  as heavy so Ink never renders synchronously on the GUI thread
  (`tests/test_preview_draft.py`); H5 njit bilinear resize bit-identical
  to PIL for Ink float fields (Lanczos stays on PIL; full 640px Ink bake
  +24.8% measured vs PIL) (`tests/test_ink_resize_kernel.py`).
- Missing video extra (`imageio`/`imageio-ffmpeg` absent): `has_video()`
  is False, `write_mp4*` raises `VideoBackendMissing` with pip
  instructions (no ImportError traceback); stills/GIF keep working.
- Portable QA (release): build `dist\TRAKKART-portable-<version>.zip`,
  unzip into a clean folder, and check (1) it opens with no Python
  installed, `data/` stays next to the exe; (2) DATAMOSH lists 10 flavors
  and `bleed/hold/tear` animate in VIDEO + export; (3) MORPH Repeat ×2
  doubles only that leg and Length follows; loop still meets assembled;
  (4) change preset with VIDEO on -> ⚠ badge, Rebuild clears it;
  (5) export a short MP4 from the dialog (software `libx264`, playable);
  (6) open a PNG, save a preset and reopen it from the portable
  folder (mosh seed/mode/size + hold/loop survive).

## LIQUID effects (v2.16, E1: warp)

```
.venv\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov
```

- Warp off (0px) = byte-identical render; on = displaces with the seeded
  field; loop closes (frac 0 == 1); still shows the peak (None == 0.25).
- LIQUID page drives the preset (slider → current_params roundtrip);
  Warp: displacement px + scale + seed + Rise 0-1 (lava ascendente,
  0 = legacy byte-exacto) + Drift/Twist 0-1 (fuerza de subida/enredo,
  default 1.0 = pleno); Goo: lift + blobs + merge + seed;
  Caustic: amount + scale + seed. Old JSON without liquids keys loads with defaults (0/2.0/seed; drift/twist 1.0).
- LIQUID v2.17: Method Water + Motion (Flow/Speed/Hold). Recetas
  Water+Oil/Motor aparcadas 2026-11-30 (nota parked): sin selector;
  motores dormidos en `app/liquid_mix.py`, preset conserva los campos.
  Flow sine/linear/pingpong + Speed 1-4×
  close the loop (defaults = legacy progress); Hold appends joint
  stills MORPH-style (total pause; still = peak).
  GPU preview falls back to CPU when any liquid amount > 0 or method != water (no GPU code).
- LIQUID v2.17 (dic-2026, rama `feat/liquids` mergeada): `Rise` calmado
  (ruido quintico + bilineal, dos velocidades, lattice tileable
  anti-tearing, fade de bordes 8%; `Rise=0` intacto); `Drift`/`Twist`
  doman la subida y el enredo por imagen; Full-random re-rola solo el
  detalle (`twist_seed`, flujo lento estable; `Twist=0` ≡ seeded);
  motor Water+Oil aterrizado. MOTION: FPS + Length siempre a la vista
  (Frames solo en dissolve/morph).

## A11y Fase E (v2.17, dic-2026; fix E3 en v2.17.1)

```
.venv\Scripts\python.exe -m pytest tests/test_ui_a11y.py -q -p no:cacheprovider --no-cov
.venv\Scripts\python.exe tools/audit/audit_contrast.py
```

- E1: todo slider/spin/combo/check de la ventana tiene `accessibleName`
  (barrido `backfill_a11y_names` + nombres explícitos en builders,
  transporte y canvas); canvas nombrado "Vista previa del resultado".
- E2: canvas con foco: `+`/`-` zoom, `0` fit, flechas pan.
- E3: atajo `P` play/pausa (editable, sin secuestrar tecleo en campos
  de texto); con `TRAKKART_REDUCED_MOTION=1` Animate arranca en pausa.
  v2.17.1: el pin del campo editable es determinista (mock de
  `focusWidget`; la ventana de tests no se muestra en offscreen).
- E4: aviso fotosensible en MOTION con phase/hue/both/mix a ≥30fps
  (solo informa, nunca limita).
- E5: `tools/audit/audit_contrast.py` pinea los 14 pares del tema único
  (mínimos 4.5 texto / 3.0 deshabilitado); el test exige que cada
  token exista en `theme.qss`.

## Resto a11y (dic-2026; cierra §12 tras Fase E)

```
.venv\Scripts\python.exe -m pytest tests/test_ui_a11y.py -q -p no:cacheprovider --no-cov -k "icon_buttons or tab_order"
```

- Auditoría: todo botón solo-símbolo (≤2 chars no alfanuméricos)
  exige `accessibleName` espejo del tooltip (pin
  `test_icon_buttons_have_accessible_names`, recorre la ventana +
  diálogos de paleta y export).
- Tab pineado en la fila del stepper: anterior → método → siguiente
  → Motores… (pin `test_method_row_tab_order`, mueve foco real con Tab).

## Manual GUI checklist (before each release)

1. `run.bat` opens without traceback and leaves no console window behind (windowless pythonw launch; logs still go to data/trakkart.log; offscreen in CI: `QT_QPA_PLATFORM=offscreen`).
2. Open PNG/JPG → single-canvas preview updates when moving threshold/pixel/method/palette/brightness/ratio. Hold "Hold to compare" (or Space) shows ORIGINAL; release returns to result. CUSTOM PALETTE loads named palettes as editable swatches (dirty shows "(Custom)"); 🎲 generates harmonious ramps.
2b. VIDEO mode: animated preview plays (Draft 360p default: pinta el draft primero con badge honesto, refina detrás); switching to Full (doc) re-renders bigger; FPS change does NOT re-render (only retimes). `P` toggles play/pause (editable); typing `P` in a text field does NOT toggle. Canvas keys: `+`/`-` zoom, `0` fit, arrows pan. Risky combo (phase/hue/both/mix ≥30fps) shows the photosensitivity line in MOTION.
3. Preset saves, reloads and applies sliders (incl. grade/texture/glitch + canvas W/H + anim).
3b. CANVAS → ratio presets fill W/H; typing W/H flips Ratio to Custom. "Adjust crop..." opens the visual editor (frame + grid, drag pans, wheel zooms, Rotate/Reset/ratio/mode incl. Custom with free frame); Done applies, Cancel keeps values. `SPOTIFY_916`: "Spotify 9:16" leaves 9:16 + 576×1024 + 5s loop with recipe/method/palette untouched (pin `test_spotify_button_leaves_canvas_ready`); "Social 1:1"/"Bandcamp 1:1" leave 1:1 + 1080×1080/1400×1400 with recipe/method/palette and Length untouched (pins `test_social_button_leaves_recipe_and_length`, `test_bandcamp_button_leaves_recipe_and_length`). `.TRAKK`: File → Save/Open project round-trips image + recipe + envelopes + morph + clip-ref; missing media warns, rest loads. Recipe undo: slider drag = one Ctrl+Shift+Z step back to pre-drag; image undo (Ctrl+Z) untouched. Crash: with a live recipe, kill the app without closing → next launch offers the autosave (accept restores, decline clears).
4. Export dialog generates `<base>.png|jpg|webp` at the canvas W×H + optional `*_thumb1080p`, `*_vector.svg`, `*_gif.gif`, `*_vid.mp4`, `*_metadata.json` in the chosen folder (no size spin: size comes from CANVAS). MP4 defaults to 1080p (selector: Canvas/1080p/720p); the animation line shows the live VIDEO mode + honest `~MB` estimate.
4. `*_thumb1080p` opens directly in TRAKKOUT with no odd cropping.
5. `build_portable.py` produces a portable `dist/TRAKKART-portable-<v>.zip` (one-dir `TRAKKART/TRAKKART.exe`) that starts on double-click.
5b. Release extras: `build_installer.py` builds the Inno Setup installer (needs `dist/TRAKKART.exe` + ISCC); session smoke = open image → close → reopen restores it; Edit → Redo (Ctrl+Y) after Undo; Settings Export…/Import… round-trips the JSON; Settings → Extras shows accel/MP4 state (all included in the exe); F1 opens MANUAL.md; Help → Show logs folder reveals data dir.

## Perf (manual, before release)

- Floyd B&W 3000px < 30s, Floyd color 1080px < 12s (measured in dev with `tools/bench/bench.py` if present).
- If Floyd color gets close to the limit, raise the preset `pixel_size` before touching the algorithm.
- Video preview: 6 mix frames at Draft 360p < 1s (draft-first + hue njit + hoist del prefijo); Full-doc render may take seconds on ED presets (background thread, debounced) — expected, not a freeze.
- GIF exports at canvas size: check the `~MB` plan estimate in the export dialog before writing 12f 3000px+ GIFs.
