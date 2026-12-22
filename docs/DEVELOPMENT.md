# TRAKKART — Development

Developer reference for TRAKKART (offline cover art studio, GPL-3.0-only; see `LICENSING.md` for pre-2026-11-23 terms).
User documentation lives in `../README.md` and `../MANUAL.md`.

```
Image → canvas (ratio preset or free Custom W×H + cover/contain/stretch/blur)
→ method (38 methods) + palette + pixel + threshold → still/video preview → export
→ main image (canvas W×H + format you choose) + optional 1080p thumb + metadata.json
+ optional vector SVG (logos/merch) + animated GIF (phase/hue/glitch/mix, socials)
```

## Quick start

```
start.bat      :: setup (local .venv) + launch (windowless via pythonw)
run.bat        :: launches with the local .venv (windowless via pythonw)
py -m pytest tests -q -n auto -m "not slow"   :: fast loop (~35 s with xdist)
```

## Layout

```
main.py                  :: entry point
app/__init__.py          :: single-source version
app/dither.py            :: 21 ordered + 13 ED + hilbert + stencil/riso/warp_lines + cmyk/ascii/edges (41 total, 38 visible: shiaufan/sierra/diag are aliases)
app/kernels.py           :: error-diffusion kernels + Hilbert order/diffusion
app/ordered_maps.py      :: ordered threshold maps (bayer/cross/bluenoise/halftone/...)
app/accelerate.py        :: optional numba backend (bit-identical output, falls back to numpy)
                             :: caché en disco vía NUMBA_CACHE_DIR -> <data dir>/numba_cache (la del usuario manda)
app/adjust.py            :: brightness / contrast / saturation / midtones / highlights
app/canvas.py            :: ratios + free Custom W×H + cover/contain/stretch/blur
app/fx.py                :: pre/post fx + replace-color + custom palette
app/fx_dispatch.py       :: stack FX dispatch (one function per effect)
app/fx_stack.py          :: ordered stack model + effect labels
app/fx_jpeg.py           :: JPEG glitch effect (recompress, deterministic)
app/grade.py             :: duotone / posterize / split-tone / fade
app/texture.py           :: halftone / dust / border / letterbox
app/glitch.py            :: chroma / slice / pixelsort / wave / grille (+datamosh compat)
app/mosh.py              :: 7 datamosh flavors + dispatcher (blocks legacy byte-identical)
app/drift.py             :: Signal Drift patterns (seeded pre-dither noise)
app/pasteup.py           :: paper overlay (post-dither stack FX)
app/motif.py             :: custom pattern builder (4 bands -> shape/size)
app/ascii.py             :: ASCII engine (charset ramp, phase-animable)
app/cmyk.py              :: CMYK halftone (print ink, threshold = dot gain)
app/palettes.py          :: original TRAKK palettes (BW/SLIME/VAPOR/EMBER)
app/palette_library.py   :: named palette JSONs (bundled + user) + BW equivalence
app/palette_gen.py       :: random ramp/harmony palettes in Oklch (seedable)
app/palette_extract.py   :: median-cut auto-extract (numpy only)
app/presets.py           :: facade (SPLIT F): JSON presets + FIELDS schema in preset_schema.py, model in preset_model.py, store IO in preset_store.py
app/batch.py             :: offline folder batch (sequential/multiprocess + cancel + history)
app/exporter.py          :: facade (SPLIT K): names in export_names.py, plan+estimates in export_estimate.py, writers in export_writers.py
app/export_prefs.py      :: last-config prefs (incl. recent files + src_name guard)
app/names.py             :: filename sanitizers (single home)
app/recent.py            :: recent files (capped, prefs-backed)
app/pipeline.py          :: RenderSpec (single ~40-param dataclass) + render_spec/render
app/render_params.py     :: shared normalizers (delegates to RenderSpec.from_preset)
app/vector.py            :: SVG renderer (gridded re-render + RLE)
app/gif.py               :: shim (R2 split): GIF modes live in app/anim/ (limits/plan/io/frames)
app/anim/                :: limits + plan (budgets) + io (save_gif/webp) + frames (builders)
app/disintegrate.py      :: shim (R2 split): particles live in app/particles/ (modes/fields/color/raster/travel/engine)
app/separations.py       :: RISO/screen spot plates (nearest-color + register marks + effective palette)
app/cli.py               :: headless --cli (no Qt): preset over file/folder, exit 0/1/2
app/video_io.py          :: MP4 backend (imageio-ffmpeg, ships in the bundle)
app/clip.py              :: facade (SPLIT J): probe in clip_probe.py, read in clip_read.py, dither in clip_dither.py, mux in clip_mux.py
app/viewport.py          :: Full/Live/Still modes + fast/slow debounce
app/tutorial.py          :: tour steps + offline sample pack
app/paths.py             :: portable data dir (env / frozen data/ / APPDATA)
app/history.py           :: SQLite export history (capped)
app/log.py               :: rotating file log + crash hook source
app/safety.py            :: image/vector size guards (TooBigError)
app/dnd.py               :: drop classifier (image/data/url/folder)
app/ops.py               :: rotate/flip/invert + undo stack
app/services/            :: render / export / image_io services
app/ui/main_window.py    :: MainWindow facade (R2 + SPLIT G): setup + refresh router + delegation; view-logic groups in window_preview/video/keys/dialogs/clip.py
app/ui/clip_controller.py :: facade (SPLIT E): state/strip/io/playback/recipe/export in clip_state/strip/io/playback/recipe/export.py
app/ui/window_assembly.py:: frame, 6-page accordion, action bar, single-canvas preview
app/ui/menus.py          :: File/Edit/View/Help menus
app/ui/panels/           :: accordion builders (IMAGE/DITHER/COLOR/FX/DATAMOSH/MOTION)
app/ui/params_controller.py :: facade (SIM A): widgets<->Preset bindings in params_bindings.py, build in params_build.py, morph in morph_chain.py, recipe undo in recipe_undo.py, method stepping in method_stepping.py
app/ui/params_binding.py :: widget get/set factories
app/ui/video_controller.py  :: animated preview + Draft/HD/Full proxy player + Length readout
app/ui/preview_controller.py:: still preview (adaptive proxy 640-1600 / full-doc 100%)
app/ui/preview_canvas.py :: fit/zoom/pan canvas (wheel, drag, 100%, no layout clipping)
app/ui/compare_controller.py:: hold-to-compare (Space/button shows ORIGINAL) + wipe + safe toggle
app/ui/safeareas.py        :: R12 chrome guides 9:16 (display-only paint)
app/ui/watch_flow.py       :: watch folder (debounce + settle + fixed preset, no modals)
app/ui/export_flow.py    :: facade (SPLIT H): opts/dialog/stills/clip/done in export_flow_{opts,dialog,stills,clip,done}.py
app/ui/export_dialog.py  :: assembly (SPLIT D): sections in export_sections_{stills,motion,clip,print}.py, plan in export_plan.py
app/ui/settings_dialog.py :: assembly (SPLIT I): sections in settings_sections_{output,export,general,extras}.py
app/ui/settings_flow.py   :: Settings orchestration (dialog + save + apply, win delegates)
app/ui/session_flow.py    :: session restore (last image + preset, silent + opt-out)
app/extras.py             :: accel/MP4 detection + pip install (dev; frozen → full build)
app/ui/dialog_fields.py   :: shared dialog builders (format/quality, jobs, folder row, gif-spec)
app/ui/batch_flow.py     :: batch dialog + worker + progress/ETA
app/ui/image_flow.py     :: open/drop/clipboard/zoom/ops/crop editor
app/ui/color_actions.py  :: brand/duotone/border + custom palette strip/library
app/ui/crop_editor.py    :: CropEditorDialog (visual crop, owned box, cached paint)
app/ui/palette_dialog.py :: palette editor (swatches, locks, shuffle)
app/ui/about_dialog.py   :: About (version, GPL, offline note)
app/ui/shortcuts_dialog.py :: shortcut reference table
app/ui/fx_stack_controller.py :: stack list sync (reorder/enable/add)
app/ui/theme.qss        :: static dark stylesheet (tokens #151617/#F5A623, no switching)
app/ui/widgets.py        :: ValueSlider with reset on double-click
app/ui/workers.py        :: BatchWorker QThread
app/ui/preview_worker.py :: PreviewWorker + VideoWorker (tokens, drops stale renders)
features/*.feature       :: 61 Gherkin acceptance scenarios (pytest-bdd)
tools/audit/quality_metrics.py :: 5 quality gates -> data/quality_report.json
```

## Vocabulary (preset / recipe / .trakk / MOTION)

- `preset`: a saved JSON (bundled or user). The 13 bundled ones are the
  `factory presets` and are never overwritten.
- `recipe`: the live working values in the window (preset fields plus
  session-only state: envelopes, morph-chain, clip reference).
- `.trakk`: the offline project bundle (image + full recipe + session).
- `MOTION panel`: the UI accordion page (it owns the video preview).
  Docs must never call it the VIDEO panel; `VIDEO_*` code identifiers
  (`VIDEO_DEFAULT_SIZE`, `build_video_section`) stay as they are.

## Presets — schema chain

- `SCHEMA_VERSION` lives in `app/preset_schema.py` (re-exported by `app/presets.py`; currently `2`); the chain
  `0 → 1` is documented next to the constant.
- `Preset.to_dict()` stamps `{"schema": SCHEMA_VERSION}`; `Preset.from_dict()`
  reads `d.get("schema", 0)`: `0` runs the legacy canvas W/H migration,
  an unknown future version loads known fields best-effort (never raises
  for the version itself; `validate()` rules the known fields).
- Rule: every read of a persisted preset dict (user presets, `.trakk`
  `preset_dict`, session) goes through `Preset.from_dict` — never build
  `Preset(**dict)` from stored data.
- When adding/changing fields: bump `SCHEMA_VERSION` and add the migration
  in `from_dict`.

## Quality gates

100% tests passing, >=80% branch coverage, Gherkin scenarios green,
export smoke (>500B per PNG), no-leak scan (no personal data).
Runtime deps are pinned in `requirements.lock.txt` — the reference Windows venv.
`build_portable.py` installs that lock and fails the build when the installed
versions drift; `tests/test_dependency_lock.py` also fails on drift (update the
lock deliberately).

```
.venv\Scripts\python tools\quality_metrics.py
```

## Reference hashes (pixel pins)

- `tests/reference_hashes.json`: `{method: sha256}` of `apply_method`
  over a fixed 32px gradient + `SLIME` palette (`serpentine=False`,
  the canonical config). One hash per engine, no hardcoded list
  (iterates `METHODS`).
- `tests/test_reference_hashes.py` compares and fails listing the
  changed engines (never regenerates silently); `BLESS=1` regenerates
  the JSON and prints the diff — run with `-s` so the diff is visible:
  ```
  $env:BLESS='1'; .venv\Scripts\python -m pytest tests/test_reference_hashes.py -q -s -p no:cacheprovider --no-cov
  ```
- Rule: eyeball the BLESS diff before committing the JSON (the
  committed JSON is the standing blessing; CI/dev never sets
  `BLESS=1` on its own).
- Re-bless after an intentional pixel change or a Pillow/numpy
  upgrade (dependency drift can move bytes).
- Notes: duplicate hashes across engines (e.g. `diag==pattern`) are
  EXPECTED when engines are equivalent under the canonical config —
  not a bug, no action needed. The test is `not slow`: it runs in the
  gate (`pytest tests -m 'not slow'`).
