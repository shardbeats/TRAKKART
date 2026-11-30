# LIQUID v2.17 — Water+Oil method + liquid timeline — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship v2.17 on `feat/liquids`: frozen `Water+Oil` method (two-phase oil relief over the legacy warp/caustic chain, zero hardcoded color) plus a liquid timeline (`Flow` envelope, integer `Speed` 1–4×, `Hold` dwell) shared by all liquid engines. Structure B (approved): new `app/liquid_mix.py` over shared toolkit `app/liquid_fields.py`; `liquid_goo.py` refactored to the toolkit; `warp`/`caustic` untouched.

**Architecture:** Pure-numpy engine modules with zero `app.*` imports (portable, revertible); `liquid_fields.py` is shared infra (like `app/dither`), NOT revertible per-effect — reverting `mix` = delete `app/liquid_mix.py` + pipeline hook. Thin wiring into the existing pre chain (drift → warp → goo → caustic → **mix** → `apply_pre` …); one `liquid_progress` threaded like `drift_progress`, envelope-mapped at the two producers (`anim/frames.py`, `clip.py`). `liquid_method="water"` (default) = legacy chain byte-identical; `"water_oil"` adds the oil phase.

**Tech Stack:** Python, numpy, Pillow (engine I/O at the boundary only), PySide6 (UI), pytest + pytest-bdd.

**Spec:** `docs/superpowers/specs/2026-11-30-liquids-water-oil-design.md` (option 2 + structure B approved; no hardcoded color; Speed int; Hold dwell; Length untouched). Prior art: `docs/research/liquids/11-fluid-interaction-math.md` (frozen recipe: 4 blobs, thresh 0.55, lift 0.7, meniscus 0.35; no tint).

## Global Constraints

- Offline, Pillow+numpy only in engines (+imageio-ffmpeg only where video already uses it — not here).
- Deterministic: seeded RNG only, no wall-clock, no `random` in render paths.
- Strict `0 = off` (byte-identity); loop-perfect (`frac 0 == frac 1`); still = peak (`None`).
- Branch `feat/liquids` (kept, never deleted); one isolated footprint per effect; engines import nothing from `app.*`.
- No hardcoded color anywhere in `mix` (spike lesson, owner-gated): oil relief only; palette owns color. Pinned by test.
- `warp`/`caustic` files NEVER touched (no overlap, per design).
- Spanish commits; code/comments in English (repo convention).
- 5/5 gates (`tools/quality_metrics.py`) + fuzzer + `flake8 --max-line-length=120` clean before each task's commit.
- Batch stays stills-only (inherits peak via `render_preset`; only `SEED_FIELDS += mix_seed`).

## Review Focus

1. Goo refactor changes pixels → `tests/test_liquid_goo.py` (unchanged file) must pass byte-identical; abort extraction if any goo pin falls.
2. Mix tints the image → `test_mix_no_tint` (gray in → gray out, channels equal).
3. Timeline breaks legacy loop → `test_frac_defaults_identity` (`liquid_frac(p) == p` on a grid) + all existing warp/goo/caustic loop pins stay green.
4. Fractional speed breaks the joint → Speed is `oneof (1,2,3,4)` in FIELDS; `liquid_frac` coerces anything else to 1.
5. Old preset/metadata JSON without the 5 new keys drops the effect or crashes → roundtrip + key-less + metadata tests in Task 3/4.

---

### Task 1: `liquid_fields` toolkit + goo refactor (zero duplication)

**Files:**
- Create: `app/liquid_fields.py`
- Modify: `app/liquid_goo.py` (mechanical: import from toolkit, delete moved code)
- Test: `tests/test_liquid_fields.py` (new, small); `tests/test_liquid_goo.py` UNCHANGED (parity pins)

**Interfaces:**
- Consumes: nothing from `app.*` (numpy only).
- Produces:
  ```python
  def sample_blobs(h: int, w: int, n: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]
  """Blob centers (yx), radii, orbit phases. Deterministic per seed. (moved verbatim from goo)"""

  def blob_field(h: int, w: int, centers: np.ndarray, radii: np.ndarray) -> np.ndarray
  """Merged field in [0,1]. Finite cutoff (3 sigma) per blob. (moved verbatim from goo)"""

  def orbit_centers(centers: np.ndarray, phi: np.ndarray, hw_min: float, frac: float) -> np.ndarray
  """Closed-loop orbit: orb = 0.03*hw_min*sin(2π·frac); ang = 2π·frac + phi. (extracted from goo body)"""

  def phase_mask(phase: np.ndarray, thresh: float) -> np.ndarray
  """Oil coverage mask in [0,1]: clip((phase - (thresh - 0.1)) / 0.15). (from spike)"""

  def meniscus_edge(phase: np.ndarray) -> np.ndarray
  """Normalized edge weight in [0,1]: clip(|∇phase| * 6.0). (from spike)"""

  def composite(base: np.ndarray, top: np.ndarray, mask: np.ndarray, darken: np.ndarray) -> np.ndarray
  """uint8 out = clip((base*(1-mask) + top*mask) * (1-darken)). All H×W×3 / H×W float32."""

  LIQUID_FLOWS = ("sine", "linear", "pingpong")  # (Task 4 adds liquid_frac here)
  ```
- `liquid_goo.liquid_goo` signature UNCHANGED; body calls `sample_blobs` / `blob_field` / `orbit_centers`.

- [ ] **Step 1: Write failing tests** in `tests/test_liquid_fields.py`: `test_fields_match_goo` (sample+field+orbit vs old goo internals on 32×32 seed 99 — import goo's CURRENT functions BEFORE refactor as oracle, or hardcode one golden array), `test_phase_mask_range` ([0,1], all-0 below, all-1 above), `test_meniscus_range` ([0,1], flat field → 0), `test_composite_identity` (mask 0 → base bytes; mask 1 + darken 0 → top bytes).
- [ ] **Step 2: Run to verify they fail** — `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov` (FAIL: module missing).
- [ ] **Step 3: Implement** `app/liquid_fields.py` (move goo code verbatim; new fns per spike) + refactor `app/liquid_goo.py` to import it.
- [ ] **Step 4: Run** same command + `pytest tests/test_liquid_goo.py -q` (ALL green, goo byte-identical) + flake8 on touched files. If ANY goo pin falls → abort extraction, restore goo, stop and report.
- [ ] **Step 5: Commit** (`git add app/liquid_fields.py app/liquid_goo.py tests/test_liquid_fields.py`, message `feat(liquids/fields): shared blob toolkit, goo refactored onto it`).

### Task 2: `liquid_mix` engine (frozen Water+Oil, no tint)

**Files:**
- Create: `app/liquid_mix.py`
- Test: `tests/test_liquid_mix.py`

**Interfaces:**
- Consumes: `app/liquid_fields.py` only (numpy + fields; NO `app.*`, NO goo/warp/caustic imports).
- Produces:
  ```python
  WATER_OIL: dict = {"amount": 0.7, "blobs": 4, "thresh": 0.55, "edge": 0.35}
  """Frozen v2.17 recipe (spike-approved, tint removed). Custom (v2.18) will expose these."""

  def liquid_mix(arr: np.ndarray, amount: float, blobs: int, thresh: float,
                 edge: float, seed: int, progress: float | None) -> np.ndarray
  """Two-phase oil relief over arr (H×W×3 uint8). amount 0 = identity.
  frac = 0.25 if progress is None else float(progress) (still = peak, like goo).
  Oil = arr + (phase - thresh)*amount*255; out = composite(arr, oil, phase_mask(phase, thresh),
  edge * meniscus_edge(phase)). Loop-perfect via closed orbit. NO color ops."""
  ```

- [ ] **Step 1: Write failing tests** in `tests/test_liquid_mix.py`: `test_mix_zero_is_identity`, `test_mix_deterministic`, `test_mix_seed_varies`, `test_mix_loop` (0.0 == 1.0), `test_mix_none_is_peak` (None == 0.25), `test_mix_no_tint` (mid-gray 48×48 in → R==G==B per pixel out), `test_mix_extremes_no_crash` (blobs 1/24, thresh 0/1, edge 0/1: shape uint8, no NaN), `test_mix_changes_image_when_on` (recipe vs input differ).
  ```python
  def test_mix_no_tint():
      import numpy as np
      from app.liquid_mix import WATER_OIL, liquid_mix
      gray = np.full((48, 48, 3), 128, dtype=np.uint8)
      out = liquid_mix(gray, progress=None, seed=21, **WATER_OIL)
      assert (out[..., 0] == out[..., 1]).all() and (out[..., 1] == out[..., 2]).all()
  ```
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement** `app/liquid_mix.py` per Interfaces (spike algorithm, tint deleted).
- [ ] **Step 4: Run, expect PASS** + flake8.
- [ ] **Step 5: Commit** (`feat(liquids/mix): frozen Water+Oil two-phase engine + pins`).

### Task 3: preset/spec/meta/batch/gpu wiring (5 new fields)

**Files:**
- Modify: `app/presets.py` (FIELDS + Preset defaults + `Preset.meta()` liquids + `preset_from_metadata`), `app/pipeline.py` (RenderSpec fields + `from_preset` + `meta()` liquids), `app/batch.py` (SEED_FIELDS), `app/gpu.py` (supports)
- Test: extend `tests/test_liquid_mix.py` (roundtrip/key-less/metadata/render-on)

**Interfaces:**
- Consumes: Task 2 `WATER_OIL` (not yet hooked; stills render unchanged).
- Produces: Preset fields `liquid_method: str = "water"` (`oneof ("water","water_oil")`), `pre_liquid_flow: str = "sine"` (`oneof ("sine","linear","pingpong")`), `liquid_speed: int = 1` (`oneof (1,2,3,4)`), `liquid_hold: float = 0.0` (`range 0-3`), `mix_seed: int = 0x6D17` (`range 0-999999`); RenderSpec mirrors as `liquid_method / liquid_flow / liquid_speed / liquid_hold / mix_seed`; `meta()["liquids"] += {method, flow, speed, hold, mix_seed}`; `preset_from_metadata` maps them back; `SEED_FIELDS += ("mix_seed",)`; `supports()` False when `liquid_method != "water"`.

- [ ] **Step 1: Add FIELDS + Preset defaults** (mirror `pre_caustic`/`caustic_seed` lines ~308-310/~365-367) + `meta()` liquids dict entries + `preset_from_metadata` liquids mappings + `SEED_FIELDS` + RenderSpec 5 fields + `from_preset` mapping (mirror `drift_*`: getattr-or-default + flow/speed sanitized to sine/1) + `meta()` liquids entries + gpu `supports` method check.
- [ ] **Step 2: Add tests** in `tests/test_liquid_mix.py`: `test_mix_preset_roundtrip` (all 5 fields survive `to_dict`/`from_dict`), `test_mix_keyless_dict_loads_defaults` (`water/sine/1/0.0/int seed`), `test_mix_metadata_roundtrip` (via `p.meta()`), `test_mix_invalid_flow_speed_sanitized` (`from_preset` with flow `"swirl"` → sine, speed 7 → 1), `test_mix_off_is_legacy_render` (default preset render byte-identical before/after this task).
- [ ] **Step 3: Run** `pytest tests/test_liquid_mix.py tests/test_presets.py -q` + flake8, expect green + 0.
- [ ] **Step 4: Commit** (`feat(liquids/mix): preset/spec/meta/batch/gpu wiring`).

### Task 4: timeline envelope + producers + pipeline hook

**Files:**
- Modify: `app/liquid_fields.py` (+`liquid_frac`), `app/anim/frames.py`, `app/clip.py`, `app/pipeline.py` (mix hook after caustic)
- Test: extend `tests/test_liquid_fields.py` + `tests/test_liquid_mix.py`

**Interfaces:**
- Consumes: Tasks 1-3.
- Produces:
  ```python
  def liquid_frac(progress: float | None, flow: str = "sine", speed: int = 1, hold: float = 0.0) -> float | None
  """Envelope-mapped liquid phase. None -> None (engines render peak).
  speed s: fs = (f*s) % 1 (int 1-4 enforced, else 1). flow: sine -> fs;
  linear -> (asin(clamp(2*tri(fs)-1)) / 2π) % 1, tri = 1-|1-2fs| (constant-speed traverse);
  pingpong -> tri(fs)/4 (there-and-back per clip). hold h (0-3s nominal):
  dwell d = clamp(h/3)*0.85, fe = (fe - d*sin(2π·fe)/2π) % 1 (frena en juntas).
  All branches loop-perfect; (sine,1,0.0) is identity."""
  ```
  `frames.py`: `kwargs["liquid_progress"] = liquid_frac(progress, flow=..., speed=..., hold=...)` reading `pre_liquid_flow/liquid_speed/liquid_hold` off the preset (import from `app.liquid_fields`). `clip._spec_for`: same mapping. `pipeline.render_spec`: after the caustic block, `if liquid_method == "water_oil": canvas = mix(canvas, **WATER_OIL, seed=mix_seed, progress=s.liquid_progress)`.

- [ ] **Step 1: Implement** `liquid_frac` + replace the two `liquid_progress = progress` producers + add the mix hook (mirror caustic block, exact WATER_OIL spread).
- [ ] **Step 2: Add tests**: fields: `test_frac_none_is_none`, `test_frac_defaults_identity` (grid of p in [0,1): sine/1/0 → p), `test_frac_speed_loops` (0.0 == 1.0 for speeds 1-4; traverses: frac(0.25,s=2) == frac(0.75,s=2)... plus mid differs from speed 1), `test_frac_flows_loop_and_differ` (linear/pingpong close the loop, differ from sine at 0.125), `test_frac_hold_dwell` (endpoints fixed, mid slowed: |f(0.1)-0.1| grows with hold, monotonic on (0,0.5)), `test_frac_sanitizes` (flow "swirl"→sine behavior, speed 7/0→1); mix: `test_mix_hook_water_is_legacy` (method water + all liquids on renders as before hook... i.e. hook not taken), `test_mix_hook_oil_changes_render` (water_oil preset renders ≠ water preset), `test_mix_still_is_peak` (render None == explicit frac 0.25).
- [ ] **Step 3: Run** `pytest tests/test_liquid_fields.py tests/test_liquid_mix.py tests/test_liquid_warp.py tests/test_liquid_goo.py tests/test_liquid_caustic.py -q` + flake8, expect green + 0.
- [ ] **Step 4: Commit** (`feat(liquids/mix): timeline envelope + producers + pipeline hook`).

### Task 5: LIQUID UI — Method + Motion block + BINDINGS

**Files:**
- Modify: `app/ui/panels/liquid.py`, `app/ui/params_controller.py` (BINDINGS only)
- Test: extend `tests/test_liquid_mix.py` (`window` fixture)

**Interfaces:**
- Consumes: Tasks 1-4.
- Produces: Method combo `cmb_liquid_method` ["water","water_oil"] + Motion header + Flow combo `cmb_liquid_flow` ["sine","linear","pingpong"] + Speed spin `spn_liquid_speed` 1-4 + Hold slider `sld_liquid_hold` 0-30 div 10.0 (0-3.0s, mirror dissolve_hold) + mix seed row (`spn_mix_seed` default `0x6D17`, dice, `roll_seed` pattern); 5 BINDINGS rows (`_combo`/`_spin`/`_slider` from `params_binding`, mirror dissolve rows).

- [ ] **Step 1: Build controls** (mirror existing warp/caustic blocks + dissolve_hold binding for Hold).
- [ ] **Step 2: Add tests**: `test_mix_widgets_drive_params` (set method/flow/speed/hold/seed → `current_params()` returns them).
- [ ] **Step 3: Run** `pytest tests/test_liquid_mix.py -q` (needs `window` fixture = Qt offscreen, like goo widget test) + flake8, expect green.
- [ ] **Step 4: Commit** (`feat(liquids/mix): LIQUID Method + Motion UI + bindings`).

### Task 6: Gherkin + MANUAL/QA + CHANGELOG/ROADMAP

**Files:**
- Modify: `features/liquids.feature`, `tests/bdd/test_steps_looks.py`, `MANUAL.md` (LIQUID row), `QA.md` (LIQUID gate), `CHANGELOG.md` ([Unreleased]), `ROADMAP.md` (v2.17)

**Interfaces:**
- Consumes: Tasks 1-5.
- Produces: 2 scenarios (mix determinism/off/loop/no-tint; timeline: defaults==legacy + speed/flow loop close) + step defs + doc rows + release notes.

- [ ] **Step 1: Append scenarios**:
  ```gherkin
  Scenario: Mix is deterministic and adds no color
    Given a 48x48 gradient image
    When I mix twice with the Water+Oil recipe and once with amount 0
    Then the mixes match, amount 0 is the input, and gray stays gray

  Scenario: Liquid timeline closes the loop
    Given a 48x48 gradient image
    When I map progress with default, speed 3 and pingpong flow
    Then defaults match the raw progress and all variants loop
  ```
  + step defs in `test_steps_looks.py` (mirror warp/goo steps); MANUAL LIQUID row += `Method Water/Water+Oil + Motion (Flow Sine/Linear/Ping-pong, Speed 1-4×, Hold dwell 0-3s; still = peak)`; QA.md += mix + timeline gate lines; CHANGELOG [Unreleased] += v2.17 entry; ROADMAP §v2.17 (method + timeline + files + recipe, DONE when gates pass).
- [ ] **Step 2: Run** fast gate (`C:\venvs\dev\Scripts\python.exe -m pytest tests -q -m "not slow" -p no:cacheprovider --no-cov`) + flake8, expect green + 0.
- [ ] **Step 3: Commit** (`docs(liquids/mix): Gherkin + MANUAL/QA + release notes`).

### Task 7: full gates + closeout (merge-ready, NO merge)

**Files:**
- Modify: `ROADMAP.md` (v2.17 → DONE) if needed.

**Interfaces:**
- Consumes: Tasks 1-6 on `feat/liquids`.
- Produces: proven-revertible branch + full gates green.

- [ ] **Step 1: Revert drill** on a scratch worktree: `git worktree add ../TRAKKART-revert-mix feat/liquids`, there `git revert -n <mix-engine-commit> <hook-commit>` (newest→oldest, per T8 lesson), run `pytest tests/test_liquid_mix.py tests/test_layout.py -q` expecting collection ERRORS only for the removed module + `test_presets` green, then `git worktree remove --force ../TRAKKART-revert-mix`.
- [ ] **Step 2: Run FULL gates**: `C:\venvs\dev\Scripts\python.exe tools/quality_metrics.py` (5/5), `C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7` (120 ok), `flake8 --max-line-length=120` equiv-CI line. Expect all green.
- [ ] **Step 3: Commit** (`feat(liquids): v2.17 Water+Oil + timeline closeout`) and push `feat/liquids`. Do NOT merge, do NOT delete the branch.

## Self-Review

1. Spec coverage: frozen Water+Oil (T2+recipe) ✓; no-tint law (T2 test + T4 hook) ✓; Flow/Speed-int/Hold-dwell (T4 + UI T5) ✓; still=peak/loop/0=off (T2/T4 tests) ✓; fields shared, warp/caustic untouched (T1) ✓; preset roundtrip/meta/BINDINGS/pins (T3/T5/T6) ✓; batch stills-only + GPU fallback (T3) ✓. Non-goals respected (no Custom, no sheen, no Length change) ✓.
2. Step scan: each step names one artifact or one command; all signatures defined in Interfaces; tests reference only those.
3. Type consistency: `progress: float | None` everywhere; field names match the design verbatim (`liquid_method`, `pre_liquid_flow`, `liquid_speed`, `liquid_hold`, `mix_seed`); hook order warp→goo→caustic→mix everywhere.
4. Review Focus: all 5 pinned to owning tasks ✓.
5. Proportion: signatures + test names, not bodies (orbit/mask/meniscus math stays with implementers under the stated contracts).
