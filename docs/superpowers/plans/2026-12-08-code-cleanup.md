# Code Cleanup (modular, limpio, mantenible) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reduce duplication and god-file size across render core, UI, liquid systems and export engine without changing render bytes, preset schema, or public behavior.

**Architecture:** Risk-ordered phases (pure extractions → UI sweep → engine splits → declarative unifications → optional surgery). Each task moves code behind identical semantics, pins it with characterization tests first, and commits independently shippable. New shared modules (`app/coerce.py`, `app/color.py`, `app/headless.py`) own exactly one concern each.

**Tech Stack:** Python, PySide6 (Qt offscreen tests), numpy/numba (parity-pinned), Inno Setup build unaffected.

**Spec:** Four read-only scout reports (2026-12-08, session context): render-core, UI-layer, newer-systems, export-persistence — every file:line below comes from them. MCP stays (user decision 2026-12-08).

## Global Constraints

- Offline, CPU-local, no new dependencies.
- Code and docstrings in English; plan/commits in Spanish.
- `tests/reference_hashes.json` byte-identical after every task (any diff = stop, report, do not bless).
- No `SCHEMA_VERSION` / `FORMAT_VERSION` bump; no preset-key renames; `win.*` and BINDINGS names frozen unless the task says otherwise.
- Qt tests run with `$env:QT_QPA_PLATFORM="offscreen"`; pytest with `-p no:cacheprovider --no-cov`.
- Gate before each commit: `pytest tests -m "not slow" -n auto` + `flake8 app tests --max-line-length=120` (full serial/fuzz only if render bytes touched — they are not, so skipped with reason).

## Pre-recorded Rulings (do not re-decide)

- **R1 luma:** inline Rec.601 expressions unify into `luma_rec601`; `arr.mean(axis=2)` and `convert("L")` paths are NOT identical — leave untouched, document as intentional variants.
- **R2 parse_hex:** `app/color.py::parse_hex(s)` returns `None` on garbage (fx/grade semantics); `texture.py` keeps its raise at its own call site. No behavior change anywhere.
- **R3 seeds:** lenient everywhere (`bad → 0`, `% 2**32`, i.e. ink semantics). Preset normalization already guarantees valid ints, so valid-preset render bytes cannot change; pin new behavior with unit tests.
- **R4 envelopes:** UI wiring is dead (`build_envelope_section` never called, `read_envelopes` always `{}`) but the ENGINE is live (`anim/frames.py`, `clip_dither.py`). Delete UI-side only, after caller audit; engine untouched.
- **R5 studio spacing:** `panels/studio.py` 4px → 8px is an intentional visual change (consistency); UI-only, pin `spacing == 8` in structure tests.
- **R6 liquid irow:** the compact Splats/Spread double row stays 56px (pinned by plan `2026-12-08-liquid-section.md`); the sweep must not touch it.
- **R7 MCP:** stays as-is (user decision); only its `_seed`/`_single` sharing moves (T3).

## Review Focus

- A "unified" luma/gray path silently changes dither bytes — every color task must keep `reference_hashes.json` green, and R1 variants stay separate.
- Lenient seed coercion (R3) turning a former `ValueError` into `0` — unit tests must pin `coerce_seed("garbage") == 0` so the change is visible, not accidental.
- Envelope UI deletion (T6) must not remove the engine path frames/clip still call — caller audit step is mandatory, not optional.
- Budget unification (T13) risks RAM-guard calibration drift — it is optional and needs an idle-machine measurement before merge.
- GPU parity after preamble sharing (T10): `tests/test_gpu*.py` must run in that task's gate even though the global gate is `-m "not slow"`.

---

### Task 1: `app/coerce.py` + `app/color.py` (identical-only)

**Files:**
- Create: `app/coerce.py` (`num(v, default)`, `clamp(v, lo, hi)`, `coerce_seed(v) -> int` per R3, `coerce_float/coerce_int(v, default)`), `app/color.py` (`parse_hex(s) -> tuple|None` per R2, `luma_rec601(arr)`, `ensure_rgb(img)`).
- Modify: `app/modulation.py` (`_num/_clamp` → import), `app/envelopes.py` (`_num/_clamp` → import), `app/liquid_ink.py` (`_as_float/_as_int` → import), `app/liquid_warp.py` (inline try/float → import), `app/fx.py` + `app/grade.py` + `app/texture.py` (`parse_hex`, `_rgb`, `smoothstep`), `app/dither.py` (inline Rec.601 only — R1).
- Test: `tests/test_coerce_color.py` (new).

**Interfaces:**
- Consumes: nothing (first task).
- Produces: `coerce.num/clamp/coerce_seed/coerce_float/coerce_int`, `color.parse_hex/luma_rec601/ensure_rgb` for Tasks 2, 10.

- [ ] **Step 1: Write failing tests** — `tests/test_coerce_color.py`: `coerce_seed("garbage") == 0`, `coerce_seed(-5) == (2**32 - 5) % 2**32`, `parse_hex("#ff0000") == (255,0,0)`, `parse_hex("nope") is None`, `luma_rec601` equals the literal `0.299r+0.587g+0.114b` expression on a fixture array.
- [ ] **Step 2: Run to verify they fail** — `pytest tests/test_coerce_color.py -q -p no:cacheprovider --no-cov`. Expected: FAIL (modules do not exist).
- [ ] **Step 3: Implement** `app/coerce.py` + `app/color.py` with the exact signatures above; rewire callers to imports with zero logic change (texture.py keeps its raise at call site per R2; mean/`convert("L")` luma untouched per R1).
- [ ] **Step 4: Run gate** — new tests + `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` + `flake8 app tests --max-line-length=120`. Expected: PASS, hashes untouched.
- [ ] **Step 5: Commit** — `git add app/coerce.py app/color.py <callers> tests/test_coerce_color.py; git commit -m "refactor: coerce/color compartidos (cero cambios de bytes)"`.

---

### Task 2: `liquid_fields` consolidation (peak/blob/cache)

**Files:**
- Modify: `app/liquid_fields.py` (add `peak_frac(progress)`, `blob_phase(h, w, n, seed, frac)`, `class ContinuationCache` with `_reset/_lookup/_store` + stride/max config), `app/liquid_mix.py`, `app/liquid_goo.py`, `app/liquid_caustic.py`, `app/liquid_warp.py` (peak idiom ×5 → `peak_frac`; blob triplet ×3 → `blob_phase`), `app/liquid_morpho.py` + `app/liquid_ink.py` (cache → `ContinuationCache`; coercions → Task 1 `coerce`).
- Test: extend `tests/test_liquid.py` (characterization: cache hit/miss sequence, `peak_frac(None) == 0.25`).

**Interfaces:**
- Consumes: Task 1 (`coerce.*`).
- Produces: `liquid_fields.peak_frac/blob_phase/ContinuationCache` for Task 10.

- [ ] **Step 1: Write failing tests** — cache class unit test (store → lookup hit; eviction at max) + `peak_frac` values; run, see FAIL (no class).
- [ ] **Step 2: Run to verify they fail** — `pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k "continuation or peak_frac"`. Expected: FAIL.
- [ ] **Step 3: Implement** — add the three members to `liquid_fields.py`; migrate the 5 peak sites, 3 blob sites and both caches call-by-call; each migrated call site keeps its exact constants (`_STRIDE/_MAX_*` move into the class as constructor args).
- [ ] **Step 4: Run gate** — full gate per Global Constraints. Expected: PASS, hashes untouched.
- [ ] **Step 5: Commit** — `git commit -m "refactor: peak/blob/cache compartidos en liquid_fields"`.

---

### Task 3: `app/headless.py` (CLI/MCP contract único)

**Files:**
- Create: `app/headless.py` (`seed_bundled()` from `mcp._seed`/`cli` seeding, `single_bundle(src, dst, preset)` thin over `cli._single`).
- Modify: `app/mcp.py` (use both), `app/cli.py` (use `seed_bundled`).
- Test: `tests/test_mcp.py` (existing 7 must pass unmodified) + `tests/test_interfaces.py` (unmodified).

**Interfaces:**
- Consumes: nothing new.
- Produces: `headless.seed_bundled/single_bundle`.

- [ ] **Step 1: Write failing test** — `tests/test_headless.py::test_seed_bundled_idempotent` (call twice, bundled presets listed both times) + `test_single_bundle_matches_cli_single` (same image/preset → identical outputs dict keys).
- [ ] **Step 2: Run to verify they fail** — Expected: FAIL (no module).
- [ ] **Step 3: Implement** `headless.py` by moving (not copying) the bodies; rewire `mcp.py:73-80,107` and `cli.py:87-92`.
- [ ] **Step 4: Run gate** — full gate. Expected: PASS, `--mcp` without Qt still holds.
- [ ] **Step 5: Commit** — `git commit -m "refactor: contrato headless compartido CLI/MCP"`.

---

### Task 4: Quarantine parked Motor (honest pipeline)

**Files:**
- Create: `app/liquid_motor.py` (move `MOTOR_OIL`, `liquid_motor_oil`, `_rainbow`, `_oil_film` from `app/liquid_mix.py:117-158` — not imported by `pipeline.py`).
- Modify: `app/liquid_mix.py` (delete moved block), `tests/test_liquid.py:621+` (import from new home; mark session-only).
- Test: existing motor tests, unmodified in assertions.

**Interfaces:** Consumes: Task 2 (`peak_frac` if motor uses it — keep as-is import). Produces: nothing.

- [ ] **Step 1: Verify zero prod callers** — `grep -rn "motor_oil\|MOTOR_OIL\|_rainbow\|_oil_film" app/ --include=*.py` must show only `liquid_mix.py` + tests. Record output in commit message.
- [ ] **Step 2: Move + retarget tests**, run `pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k motor`. Expected: PASS.
- [ ] **Step 3: Run gate** — full gate. Expected: PASS.
- [ ] **Step 4: Commit** — `git commit -m "refactor: motor aparcado a liquid_motor (pipeline honesto)"`.

---

### Task 5: UI helper sweep (widths/spacing/spins/seeds)

**Files:**
- Modify: `app/ui/panels/widgets.py` (add `LABEL_W = 120`, `SPIN_W = 56`, `ROW_SPACING = 8`; `spin_row`/`seed_row` already exist — no signature change), `app/ui/panels/grade.py` (9 hand spins → `spin_row`), `app/ui/panels/document.py:283,294`, `app/ui/panels/studio.py` (spins + seed row + 5× spacing 4→8 per R5), `app/ui/panels/liquid.py:200-203`, `app/ui/window_assembly.py:218`, `app/ui/mod_controller.py:707-712` (seed → `seed_row`).
- Test: extend `tests/test_liquid_section.py` + `tests/test_motion_section.py` pattern into `tests/test_ui_geometry.py` (new): every `QHBoxLayout` in touched panels has `spacing() == 8`; labels measure 120 or 56 only.

**Interfaces:** Consumes: none. Produces: geometry constants for future panels.

- [ ] **Step 1: Write failing tests** — `test_ui_geometry.py` asserting spacing/label widths on grade/document/studio/mod panels. Expected: FAIL (4px sites, hand widths).
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** — constants + rewires; DO NOT touch liquid irow (R6); `animate.py:140-149` mini-slider stays hand-built (different widget, not a spin).
- [ ] **Step 4: Run gate** — full gate (offscreen). Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: barrido UI a helpers y constantes (8px/120/56)"`.

---

### Task 6: Dead UI legacy removal (envelopes wiring only)

**Files:**
- Modify (delete): `app/ui/envelope_controller.py::build_envelope_section` (+ `read/sync/clear/_write` if caller audit proves dead), `app/ui/project_flow.py:60,195-234,264-268` envelope write path.
- Test: existing `tests/test_mod_ui.py` + full gate; add `test_no_envelope_ui_wiring` asserting `build_envelope_section` import fails (documents intent).

**Interfaces:** Consumes: R4. Produces: single modulation authoring path.

- [ ] **Step 1: Caller audit** — grep all `envelope_controller|read_envelopes|_write_envelopes|win._envelopes` references in `app/`; list live engine callers (`frames.py`, `clip_dither.py`) vs dead UI callers in the commit message. Engine callers must remain.
- [ ] **Step 2: Write failing test** — `test_no_envelope_ui_wiring` (asserts the UI entry points are gone while `app.envelopes.frame_values` still imports). Expected: FAIL (still present).
- [ ] **Step 3: Delete UI-side only.** Keep `app/envelopes.py` 100% intact.
- [ ] **Step 4: Run gate** — full gate. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: retira UI legacy de envelopes (motor intacto)"`.

---

### Task 7: EN tooltip audit (UI copy)

**Files:**
- Modify: `app/ui/window_assembly.py:507`, `app/ui/motors_dialog.py:31`, `app/ui/qt_image.py:89` + any other ES tooltip the audit finds (`grep -rn "[áéíóúñ¿¡]" app/ui --include=*.py`, triage user-facing only; code comments stay).
- Test: `tests/test_tooltips_english.py` (new): collect all `setToolTip` strings from touched files, assert no `ñ/¿/¡/á/é/í/ó/ú` outside an allowlist.

**Interfaces:** Consumes: none. Produces: EN-only UI copy baseline.

- [ ] **Step 1: Write failing test** with allowlist `[]`. Expected: FAIL on the 3 known sites.
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Translate** the 3 + audit hits (user-facing tooltips only).
- [ ] **Step 4: Run gate** — full gate. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: tooltips ES restantes a EN"`.

---

### Task 8: `export_full` split + `resolve_out` único

**Files:**
- Modify: `app/services/export_service.py:84-490` → `export_full` orchestrator + `_still_bundle()`, `_anim_list()`, `_extra_bundle(kind)` for webp/apng/tiff/social/sep/sp404; add `resolve_out(path, mode, suffix_fn)` replacing the 6 overwrite loops (`export_service.py:297-480`, `export_writers.py:135-141`).
- Test: existing `tests/test_export*.py`, `tests/test_delivery.py` unmodified (characterization); new `tests/test_resolve_out.py` (rename/skip/overwrite matrix).

**Interfaces:** Consumes: none. Produces: `resolve_out` for future writers.

- [ ] **Step 1: Write failing tests** — `test_resolve_out.py`: existing-file + rename → suffixed path; skip mode → `None`; overwrite → same path. Expected: FAIL (no helper).
- [ ] **Step 2: Run to verify they fail.**
- [ ] **Step 3: Implement** — extract helpers one format at a time, keeping branch order and messages byte-identical; then swap the 6 loops to `resolve_out`.
- [ ] **Step 4: Run gate** — full gate. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: export_full por formatos + resolve_out único"`.

---

### Task 9: `params_build.py` split (tabla vs lógica)

**Files:**
- Create: `app/ui/params_bindings.py` (move `BINDINGS:621-767` table + normalization helpers verbatim).
- Modify: `app/ui/params_build.py` (import table; keep `build/apply/read/write_*`, `apply_preset_obj:935-1040` untouched in behavior).
- Test: existing params/binding tests unmodified.

**Interfaces:** Consumes: none. Produces: `params_bindings.BINDINGS`.

- [ ] **Step 1: Prove equivalence harness** — new `tests/test_bindings_split.py` asserting `params_bindings.BINDINGS is params_build.BINDINGS` object identity after split. Expected: FAIL (no module).
- [ ] **Step 2: Run to verify it fails.**
- [ ] **Step 3: Move table verbatim** (no edits inside the table — diff must show pure move); rewire import.
- [ ] **Step 4: Run gate** — full gate. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: BINDINGS a params_bindings (movimiento puro)"`.

---

### Task 10: `pipeline.py` liquids extract + preamble

**Files:**
- Modify: `app/pipeline.py` (`render_base:566-744` → `apply_liquids(canvas, s)` in new `app/liquids.py` + `_liquid_env(s, name)` killing the 6× clamp at :603-675; `from_preset:187` stays but `__import__("copy")` ×7 → top-level `import copy`; pixel down/upscale preamble → `dither._prepared(img, pixel_size, adjust)` shared with `gpu.py:339-349`).
- Test: existing render/hash/gpu tests unmodified (they are the characterization); GPU parity gate runs here even under `-m "not slow"`.

**Interfaces:** Consumes: Tasks 1–2 (`coerce`, `peak_frac/blob_phase`). Produces: `liquids.apply_liquids`, `dither._prepared`.

- [ ] **Step 1: Characterization lock** — run `pytest tests/test_liquid.py tests/test_dither.py tests/test_gpu*.py -q -p no:cacheprovider --no-cov`, record green baseline in commit message.
- [ ] **Step 2: Extract** `apply_liquids` + `_liquid_env` (mechanical move, constants unchanged); `import copy` hoist; `_prepared` extraction shared GPU-side.
- [ ] **Step 3: Run gate + GPU tests** — full gate. Expected: PASS, hashes untouched.
- [ ] **Step 4: Commit** — `git commit -m "refactor: apply_liquids + _prepared compartido (paridad GPU)"`.

---

### Task 11: `MainWindow` state dataclass (API-stable)

**Files:**
- Create: `app/ui/window_state.py` (`@dataclass WindowState` holding the ~60 `win.*` session-field defaults from `MainWindow.__init__:41-275`).
- Modify: `app/ui/main_window.py` (construct state, keep every `win.*` attribute name working — delegation or property passthrough; `zoom` property and `_render_kwargs:408-410,1095-1101` unchanged in behavior).
- Test: existing `tests/test_window.py`, `tests/test_state.py` unmodified.

**Interfaces:** Consumes: none. Produces: `window_state.WindowState`.

- [ ] **Step 1: Write failing test** — `WindowState()` defaults equal a fresh `MainWindow`'s session fields for 10 representative attrs. Expected: FAIL (no module).
- [ ] **Step 2: Run to verify it fails.**
- [ ] **Step 3: Implement** + rewire `__init__`; no controller changes.
- [ ] **Step 4: Run gate** — full gate (offscreen). Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: estado de MainWindow a dataclass (API estable)"`.

---

### Task 12: `preset_from_metadata` table-driven (med)

**Files:**
- Modify: `app/preset_store.py:208-430` → `META_MAP = ((preset_key, section, key, default), ...)` + single loop; `app/export_prefs.py:99-157` normalize uses same row shape where overlapping.
- Test: existing preset/store/meta roundtrip tests unmodified + new `tests/test_meta_map.py` (every `FIELDS` key in `preset_schema.py:98-282` has a META_MAP row or an explicit exemption comment).

**Interfaces:** Consumes: Task 9 pattern (table + logic split). Produces: nothing.

- [ ] **Step 1: Write failing test** — coverage test over `FIELDS` vs `META_MAP`. Expected: FAIL.
- [ ] **Step 2: Run to verify it fails.**
- [ ] **Step 3: Implement** table + loop; row order must preserve current override precedence (document the order rule in a comment).
- [ ] **Step 4: Run gate** — full gate. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "refactor: preset_from_metadata declarativo (META_MAP)"`.

---

### Task 13 (OPTIONAL): single RAM-guard `budget.py`

Only if Task 8 is green and an idle machine is available: merge `export_estimate._estimate_bytes` + `services/export_service._list_budget_over` + `gif plan estimate_*` into `app/budget.py::budget_over(dw, dh, n)`. Needs measured calibration (serial run on idle hardware) before merge — otherwise SKIP and leave the three paths documented.

### Task 14 (OPTIONAL): compat shims → aliases

`dither.ordered_bayer/floyd_steinberg`, `glitch.datamosh` → re-export aliases with deprecation note; delete unreachable `render_params.py:95-96 d==1`. Only after grepping all callers incl. tests/features. SKIP if any external caller exists.

### Task 15 (OPTIONAL): god-function surgery + param objects

Per-function approval only: `frames.iter_plain_frames/_one` → `frame_kwargs + post_fx`; `particles.engine._iter_morph_chain_core` → `fit_chain/leg_plan/render_leg`; `dither.apply_method` 19 params → `DitherOpts`; `RenderSpec.meta/from_preset` table-driven. Each needs its own characterization gate + reviewer. Default: DEFER.

## Self-Review Notes

- Spec coverage: render dup/gods (T1, T2, T10, T15); UI gods/dup/dead/i18n (T5, T6, T7, T9, T11); liquid overlap/parked (T2, T4); export gods/dup/legacy (T8, T12, T13); headless sharing (T3). Legacy `export_bundle` quarantine folded into T8's area — explicit follow-up: move `_LEGACY_SUFFIXES/_write_legacy_bundle` to `export_legacy.py` inside T8 Step 3 if the existing tests allow, else leave with comment.
- Step scan: every test step names the test and its assertions; code steps give exact signatures and anchor lines; verification steps give commands + expected output.
- Type consistency: `coerce.*` and `color.*` names defined once in T1 and reused verbatim in T2/T10; `resolve_out(path, mode, suffix_fn)` defined once in T8; `META_MAP` row shape `(preset_key, section, key, default)` defined once in T12.
- Proportion: 12 mandatory + 3 optional tasks for ~15 files touched; no bodies transcribed — implementers write them from signatures + characterization tests.
