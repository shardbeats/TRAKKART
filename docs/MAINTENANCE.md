# MAINTENANCE — TRAKKART

## Versioning

Single source at runtime/build: `app/__init__.py` (`__version__`).
`main.py`, `app/exporter.py`, `app/ui/about_dialog.py`,
`app/ui/window_assembly.py`, `build_portable.py` and `build_installer.py`
read it — do not hardcode the version there.

Manual bump per release (1.6.0 → 1.7.0 ...), files to touch:
1. `app/__init__.py` → `__version__` (required, what runs and logs).
2. `pyproject.toml` → `version` (required, package metadata; hardcoded today).
3. `installer/trakkart.iss` → both `MyVersion` lines (fallback default only;
   the real build passes `/DMyVersion` from `__version__`, keep in sync anyway).
4. `CHANGELOG.md` → new `## [X.Y.Z]` entry.
5. `MANUAL.md` / `ROADMAP.md` → only if the change alters a documented flow.

## Dependencies

- Runtime: `requirements.txt` (PySide6, Pillow, numpy, numba, imageio-ffmpeg). No OpenCV/GPU. Numba ships in the bundle; numpy fallback stays for safety (`has_numba()` probe, parity tested).
- Dev: `requirements-dev.txt` (pytest, pytest-bdd, pytest-cov, coverage).
- Install dev: `.venv\Scripts\python -m pip install -r requirements-dev.txt`
- The gate needs RUNTIME deps too (`requirements.txt`, incl. `numba`):
  without numba, `should_render_async` goes async on large images and
  `test_lazy_import_defers_numba` / `test_still_preview_uses_proxy_except_full`
  fail with F. Env issue, not app regression (fixed 2026-11-12 by installing
  numba; both tests green again, no code change).

## CI pins (known incident 2026-10-30)

- `requirements-dev.txt` pins `pytest>=8.0,<9.2` on purpose.
- Incident: scheduled `CI` runs `41036412295` (2026-10-30), `40852105381` (2026-10-29),
  `40664875487` (2026-10-28) failed in both `fast` and `full` jobs with:
  `AttributeError: 'FixtureManager' object has no attribute '_arg2fixturedefs'`
  at `pytest_bdd/scenario.py:65` in `find_fixturedefs_for_step`.
- Root cause: upstream `pytest 9.2.0` removed/renamed the private `_arg2fixturedefs`
  API used by `pytest-bdd 9.0.0`. Last green scheduled run `40476374579` (2026-10-27)
  used `pytest 9.1.1 + pytest-bdd 9.0.0`. Not an app regression.
- Fix commit: `fix(ci): pin pytest below 9.2 for pytest-bdd compat`.
  Verified by push run `41093063744` (`fast` green in 3m27s, installs `pytest 9.1.1`).
- To lift the pin: upgrade `pytest-bdd` to a release that supports `pytest>=9.2`,
  then remove the `<9.2` upper bound and watch one `schedule` + one `workflow_dispatch` run.

## CI test seams (known incident 2026-11-08)

- `CI` #148 (`6d0b95c`) failed only in `full` on
  `tests/test_stability.py::test_debounce_coalesces_renders` with
  `AssertionError: debounce roto: 0 renders`.
- Root cause: stale mock. Since `5ea3e58` the still preview renders through
  `app.gpu.render_proxy_or_cpu` / `render_full_or_cpu`, but the test patched
  `app.services.render_service.render_full`, so the counter never moved.
  The debounce itself was healthy.
- Fix: patch `app.ui.preview_controller.render_still` (the seam `refresh()`
  calls) and delegate to the real function. Never patch a specific render
  backend (`render_service.render_full`, `app.gpu.*`): preview routing can
  move it under you.
- Tests never hardcode absolute local paths. Subprocess `cwd` is
  `Path(__file__).resolve().parents[1]` (see `64e5d0c`); a dev path fails CI
  with `NotADirectoryError`.

## Serial-suite F (known incident 2026-11-11)

- Symptom: `build_portable.py --full-tests` (serial, no xdist) stopped
  with one `F` around 88% (`tests/test_ui_render.py::
  test_export_bundle_from_ui`: `assert [] == [trakkart_cover.png, ...]`),
  then crawled — 4h wall on a loaded machine (Telegram/Spotify/rustdesk/
  GCC + Defender scanning `dist/`).
- Root cause: behavior change, not engine. Since "nothing pre-ticked"
  the accepted dialog exports zero files, so the test's `glob("*.png")`
  came back empty. The parallel gate stayed green the whole time
  because xdist isolates files (no shared order).
- Fix: tick Main image + thumb in the test's dialog hook (commit
  `6749ead`). Rule going forward: any dialog-accept test must tick the
  outputs it asserts — empty selection is now a legal state (Export
  button disables).
- Note: serial full takes hours under load; the release gate is the
  parallel suite (`-m "not slow" -n auto`, green). Use `--full-tests`
  only on an idle machine, and read the F with `-v -u` instead of
  re-running blind.

## Layout

```
main.py                  :: entry
app/__init__.py          :: version
app/cli.py               :: headless --cli (no Qt): preset over file/folder, exit 0/1/2
app/dither.py :: 21 ordered + 13 ED + hilbert + stencil/riso/warp_lines + cmyk/ascii/edges (41 total, 38 visible: shiaufan/sierra/diag are aliases)
app/gpu.py :: offscreen GPU dither backend (moderngl): supports() gate + render_proxy_kwargs (CPU grade, GPU ordered/cmyk/edges dither, CPU brand/stack) + render_full_kwargs (doc-size Full stills, display-only) + CPU fallback
app/gpu_shaders.py :: VERT_330 + DITHER_330 (procedural ordered maps + baked-mask LUTs + cmyk/edges + nearest-palette)
app/kernels.py           :: COEFFS (13 kernels) + diffuse_* (numpy/numba) + Hilbert order/diffusion
app/ordered_maps.py      :: ordered threshold maps
app/accelerate.py        :: optional njit + fallback (bit-identical parity)
app/canvas.py            :: ratios + free Custom WxH + cover/contain/stretch/blur (crop_box_for delegates)
app/adjust.py            :: brightness/contrast/saturation/midtones/highlights
app/fx.py                :: pre (hue/denoise/smooth) + post + replace + custom
app/fx_dispatch.py       :: stack FX dispatch (one function per effect)
app/fx_stack.py          :: ordered stack model + effect labels
app/fx_jpeg.py           :: JPEG glitch effect (recompress, deterministic)
app/grade.py             :: duotone/posterize/split-tone/fade (pre/post dither)
app/texture.py           :: halftone/dust/border/letterbox (post-dither)
app/glitch.py            :: chroma/slice + pixelsort/wave/grille (+datamosh compat)
app/mosh.py              :: 7 datamosh flavors + dispatcher (blocks legacy byte-identical)
app/drift.py             :: Signal Drift patterns (seeded pre-dither noise)
app/pasteup.py           :: paper overlay (post-dither stack FX)
app/motif.py             :: custom pattern builder (4 bands)
app/ascii.py             :: ASCII engine (charset ramp, phase-animable)
app/cmyk.py              :: CMYK halftone (print ink)
app/pipeline.py          :: RenderSpec + render_spec/render + meta_dict (no text since v0.14); liquids via app.liquids, preamble via dither._prepared
app/render_params.py     :: shared normalizers (delegates to RenderSpec.from_preset)
app/modulation.py          :: preset modulation matrix (pure: normalize sources/routes, eval LFO/env/macro/S&H at t/u, resolve+apply to RenderSpec/kwargs; 28 targets, schema 4)
app/palettes.py          :: original palettes
app/palette_library.py   :: named palette JSONs (bundled + user) + BW equivalence
app/palette_gen.py       :: random ramp/harmony palettes in Oklch (seedable)
app/palette_extract.py   :: median-cut auto-extract (numpy only)
app/presets.py           :: facade (SPLIT F): schema in preset_schema.py, model in preset_model.py, store IO in preset_store.py; schema v4 adds the preset modulation matrix (`mod`, default None = off)
app/batch.py             :: sequential/multiprocess batch (fallback + cancel) + history
app/exporter.py          :: facade (SPLIT K): names in export_names.py, plan+estimates in export_estimate.py, writers in export_writers.py
app/export_prefs.py      :: last-config prefs (recent + src_name guard, always-rename)
app/names.py             :: filename sanitizers (single home)
app/recent.py            :: recent files (capped, prefs-backed)
app/vector.py            :: grid re-render + RLE + SVG
app/gif.py               :: shim (R2 split): GIF modes live in app/anim/ (limits/plan/io/frames)
app/anim/                :: limits (caps) + plan (budgets/estimates) + io (save_gif/webp) + frames (builders)
app/disintegrate.py      :: shim (R2 split): particle engine lives in app/particles/ (see below)
app/particles/           :: modes + fields (stagger/ease/offset) + color (dots/inks/tint)
                            + raster (sizes/trail/paint) + travel (match/pour/disperse) + engine (iterators)
app/separations.py       :: RISO/screen spot plates (nearest-color + register marks + effective palette)
app/video_io.py          :: MP4 backend (imageio-ffmpeg, ships in the bundle)
app/clip.py              :: facade (SPLIT J): probe in clip_probe.py, read in clip_read.py, dither in clip_dither.py, mux in clip_mux.py
app/viewport.py          :: Full/Live/Still modes + fast/slow debounce
app/tutorial.py          :: tour steps + offline sample pack
app/paths.py             :: portable data (env/frozen/APPDATA)
app/history.py           :: SQLite export history
app/log.py               :: rotating file log
app/dnd.py               :: drop classification (http/data/blob/local/ignore)
app/safety.py            :: size/vector guards (TooBigError)
app/ops.py               :: rotate/flip/invert + undo cap 20
app/services/            :: render / export / image_io services
app/ui/main_window.py    :: MainWindow facade (R2 + SPLIT G): setup + refresh router + delegation; session defaults in window_state.WindowState; view-logic groups in window_preview/video/keys/dialogs/clip.py
app/ui/clip_controller.py :: facade (SPLIT E): state/strip/io/playback/recipe/export in clip_state/strip/io/playback/recipe/export.py
app/ui/window_assembly.py:: frame + 6-page accordion + action bar + single-canvas preview
app/ui/menus.py          :: File/Edit/View/Help menus
app/ui/panels/           :: accordion builders (IMAGE/DITHER/COLOR/FX/DATAMOSH/MOTION)
app/ui/params_controller.py :: facade (SIM A): bindings in params_bindings.py, build in params_build.py, morph in morph_chain.py, recipe undo in recipe_undo.py, method stepping in method_stepping.py
app/ui/mod_controller.py :: modulation matrix panel (route list + per-source editor + session scrub + M badges + live hint)
app/ui/curve_editor.py   :: point-envelope curve editor (CurveEditor widget, 2..32 points)
app/ui/params_binding.py :: widget get/set factories
app/ui/video_controller.py  :: animated preview + Draft/HD/Full proxy + Length readout
app/ui/preview_controller.py:: still preview (sync or background thread)
app/ui/compare_controller.py:: hold-to-compare (Space/button) + wipe + safe toggle
app/ui/safeareas.py          :: R12 chrome guides 9:16 (display-only paint)
app/ui/export_flow.py    :: facade (SPLIT H): opts/dialog/stills/clip/done in export_flow_{opts,dialog,stills,clip,done}.py
app/ui/export_dialog.py  :: assembly (SPLIT D): plan in export_plan.py, sections in export_sections_{stills,motion,clip,print}.py
app/ui/settings_dialog.py :: assembly (SPLIT I): sections in settings_sections_{output,export,general,extras}.py
app/ui/settings_flow.py   :: Settings orchestration (dialog + save + apply, win delegates)
app/ui/session_flow.py    :: session restore (last image + preset, silent + opt-out)
app/extras.py             :: accel/MP4 detection + pip install (dev; frozen → full build)
app/ui/dialog_fields.py   :: shared dialog builders (format/quality, jobs, folder row, gif-spec)
app/ui/batch_flow.py     :: batch dialog + worker + progress/ETA
app/ui/watch_flow.py     :: watch folder (debounce + settle + fixed preset, no modals)
app/ui/image_flow.py     :: open/drop/clipboard/zoom/ops/crop editor
app/ui/color_actions.py  :: brand/duotone/border + custom palette strip/library
app/ui/crop_editor.py    :: CropEditorDialog (visual crop, owned box, cached paint)
app/ui/palette_dialog.py :: palette editor (swatches, locks, shuffle)
app/ui/about_dialog.py   :: About (version, GPL, offline note)
app/ui/shortcuts_dialog.py :: shortcut reference table
app/ui/fx_stack_controller.py :: stack list sync (reorder/enable/add)
app/ui/theme.qss         :: static dark stylesheet (tokens #151617/#F5A623, no switching)
app/ui/workers.py        :: BatchWorker QThread (jobs + cancel)
app/ui/preview_worker.py :: PreviewWorker + VideoWorker (tokens, stale drops)
app/ui/widgets.py        :: ValueSlider (value + double-click reset)
presets/*.json           :: 13 bundled (never overwritten)
features/*.feature       :: 61 Gherkin scenarios
tests/                   :: unit + bdd/ (pytest-bdd per domain)
tools/audit/quality_metrics.py :: gates → data/quality_report.json
tools/spikes/gpu_spike_preview.py :: manual GPU spike (Bayer+grade parity/bench/show, not a gate)
```

## Do not commit

`data/` (includes `quality_report.json`, `coverage.json`, `quality_html/`), `out/`, `*.db`, `dist/`, `build/`, `.venv/`, `.pytest_cache/`.

## Distribution

Portable: `build_portable.py` → `dist\TRAKKART-portable-<version>.zip`
(one-dir: instant startup, nothing extracted to `%TMP%`).
Installer: `build_installer.py` → `dist-installer\TRAKKART-Setup-<version>.exe`
(Inno Setup 6, installs the same one-dir folder).
The app is offline, no admin rights needed.
