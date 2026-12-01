# LIQUID Lava Motor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the LAVA convection motor (rising/falling/merging blobs, lamp heat below) as the 4th water-chain pre-dither effect.

**Architecture:** Pure-numpy engine `app/liquid_lava.py` over the shared `app/liquid_fields.py` toolkit (structure B precedent: goo refactored onto it byte-identical); recipe in `Preset` (`pre_lava`/`lava_seed`/`lava_random`); hook in `render_spec` after caustic; motion via the existing `liquid_progress`/`liquid_env` producers; UI section reusing `seed_row`/`random_checkbox`/`_check`.

**Tech Stack:** Python, Pillow + numpy (no new deps), PySide6 (existing widgets only), pytest + flake8 (max-line-length 120).

**Spec:** `docs/superpowers/specs/2026-12-01-liquids-lava-design.md`

## Global Constraints

- Offline, deterministic, Pillow+numpy only (no new requirements without explicit GO).
- `0 = off` strict (amount 0 returns the input untouched); seeded; loop-perfect; still = peak (`progress=None` renders frac 0.25).
- No color/tint from the engine (luminance lift only; look comes from palette + glow).
- Hold 0 = OFF (env 1, native loop); Hold > 0 = MORPH hold_start joints (producers untouched).
- Presets: roundtrip + key-less defaults + BINDINGS row per field; docs/commits in Spanish.
- No duplication: extend `LIQUID_RANDOM_SEEDS`, the `*_random` loops, and the unified random test table — never copy-paste per-engine blocks.
- Before any commit: targeted tests + `flake8 --max-line-length=120` clean; final task runs the full gate (suite `-m "not slow" -n auto`, fuzzer 120, flake8) before push. Venv: `C:\venvs\dev`; UI tests need `$env:QT_QPA_PLATFORM='offscreen'`.

## Review Focus

- Blobs oscillating ±18% vertically leave the frame top/bottom → must clip silently, never wrap or crash (owning task: 1; test: centers far outside still render `blob_field` without error).
- `pre_lava = 0` anywhere (still, GIF, clip, batch) must be byte-identical to no-lava (owning task: 2; test: zero-identity at pipeline level).
- `lava_random` on the still path must stay seeded/reproducible (owning task: 5; test: still pin already in unified table).
- Old preset dicts / exports without lava keys load with `pre_lava = 0.0` (owning task: 3; test: key-less pin).
- Full-document-size lava frame stays CPU-reasonable (no per-pixel Python loops; vectorized like goo) (owning task: 2; test: 256×256 render completes — wall-time sanity inside the heat test, no hard threshold).

---

### Task 1: Shared toolkit (`sample_lava` + `rise_centers`)

**Files:**
- Modify: `app/liquid_fields.py`
- Test: `tests/test_liquid_fields.py` (append)

**Interfaces:**
- Consumes: `sample_blobs`, `blob_field` (existing, unchanged).
- Produces: `sample_lava(h: int, w: int, n: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]` (centers (n,2) yx float, radii (n,) float, phases (n,) float); `rise_centers(centers: np.ndarray, phi: np.ndarray, hw_min: float, frac: float) -> np.ndarray` (same shape, vertical-first ellipses, 1 cycle/loop).

- [ ] **Step 1: Write the failing tests** in `tests/test_liquid_fields.py`:
```python
def test_rise_centers_vertical_first_and_loop():
    import numpy as np
    from app.liquid_fields import rise_centers
    c = np.array([[32.0, 32.0]])
    a = rise_centers(c, np.array([0.0]), 64.0, 0.0)
    b = rise_centers(c, np.array([0.0]), 64.0, 1.0)
    assert a.tobytes() == b.tobytes()
    ys = [rise_centers(c, np.array([0.0]), 64.0, f)[0, 0] for f in (0.0, 0.25, 0.5, 0.75)]
    xs = [rise_centers(c, np.array([0.0]), 64.0, f)[0, 1] for f in (0.0, 0.25, 0.5, 0.75)]
    assert (max(ys) - min(ys)) > 3 * (max(xs) - min(xs))


def test_sample_lava_has_satellites():
    from app.liquid_fields import sample_lava
    _, r, _ = sample_lava(64, 64, 12, 21)
    assert (r < 0.05 * 64).sum() >= 2  # small satellite blobs exist
```
- [ ] **Step 2: Run to verify they fail** — Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov` — Expected: FAIL (names not defined).
- [ ] **Step 3: Implement** `sample_lava` (centers uniform via `default_rng(seed)`, radii 70% `uniform(0.06, 0.14)` + 30% `uniform(0.02, 0.05)` times `min(h, w)`, phases `uniform(0, 2π)`) and `rise_centers` (`y += 0.18*hw_min*sin(2π*frac + φ)`, `x += 0.04*hw_min*sin(2π*frac + φ + π/2)`).
- [ ] **Step 4: Run tests** — same command — Expected: PASS.
- [ ] **Step 5: Commit** — `git add app/liquid_fields.py tests/test_liquid_fields.py` + `git commit -m 'feat(liquids/lava): sample_lava + rise_centers en fields'`.

### Task 2: Engine `app/liquid_lava.py`

**Files:**
- Create: `app/liquid_lava.py`
- Test: `tests/test_liquid_lava.py` (new, mirrors `tests/test_liquid_goo.py` style)

**Interfaces:**
- Consumes: `sample_lava`, `rise_centers`, `blob_field` from `app.liquid_fields`.
- Produces: `liquid_lava(arr: np.ndarray, amount: float, seed: int, progress: float | None) -> np.ndarray` (H×W×3 uint8; `amount = 0` returns input; `None` renders frac 0.25).

- [ ] **Step 1: Write the failing tests** (names + key assertions):
  - `test_lava_zero_is_identity` (amount 0 → input bytes back, `None` and `0.3`).
  - `test_lava_deterministic`, `test_lava_seed_varies`, `test_lava_loop` (`0.0` vs `1.0` equal), `test_lava_none_is_peak` (`None` vs `0.25` equal).
  - `test_lava_heat_bottom`: fixed seed/size, `amount = 0.8`, mean lift of bottom-third rows > top-third rows.
  - `test_lava_offscreen_safe`: seed forcing travel — render 32×32 at fracs `0.0/0.25/0.5/0.75`, assert shape/dtype, no exception (blobs may leave the frame).
- [ ] **Step 2: Run to verify they fail** — Run: `pytest tests/test_liquid_lava.py -q -p no:cacheprovider --no-cov` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** per spec §Diseño/Motor: `frac = 0.25 if progress is None else float(progress)`; `n = 12`; `field = blob_field(...)`; `lift = (field - 0.5) * amount * 255`; `warm = field * (1 - yy/h) * 0.5 * amount * 255`; `clip(arr + lift + warm)` to uint8. Early return `arr` when `not amount`.
- [ ] **Step 4: Run tests** — Expected: PASS. Also run `tests/test_liquid_fields.py`.
- [ ] **Step 5: Commit** — `git commit -m 'feat(liquids/lava): motor liquid_lava (conveccion loop-perfect)'`.

### Task 3: Preset schema

**Files:**
- Modify: `app/presets.py` (`FIELDS`, dataclass, `meta()`, nested builder)

**Interfaces:**
- Consumes: `LIQUID_RANDOM_SEEDS` order (append `("lava_random", "lava_seed")` there in Task 5 — schema names must match exactly).
- Produces: fields `pre_lava: float = 0.0` (range 0.0–1.0), `lava_seed: int = 0x1A6A`, `lava_random: bool = False`, with roundtrip + key-less + validate.

- [ ] **Step 1: Write the failing test** (append to `tests/test_liquid_mix.py` unified table — no, table extension belongs to Task 5; here add to `tests/test_liquid_lava.py`):
```python
def test_lava_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_lava=0.8, lava_seed=41, lava_random=True)
    assert Preset.from_dict(p.to_dict()).pre_lava == 0.8
    assert preset_from_metadata({"params": p.meta()}).lava_seed == 41
    assert Preset.from_dict({"name": "o", "method": "bayer4"}).pre_lava == 0.0
```
- [ ] **Step 2: Run to verify it fails** — Expected: FAIL (`Preset.__init__` unexpected kwargs).
- [ ] **Step 3: Implement**: `_Field("pre_lava", "float", ("range", 0.0, 1.0))`, `_Field("lava_seed", "int", ("range", 0, 999999))`, `_Field("lava_random", "bool")`; dataclass defaults; extend the two `("warp","goo","caustic")` loops (meta + flat builder) to `("warp","goo","caustic","lava")`.
- [ ] **Step 4: Run tests** (`test_liquid_lava.py`, `test_presets.py`, fuzzer short: `python tools/fuzz_presets.py --cases 20 --seed 7`) — Expected: PASS / 20 ok.
- [ ] **Step 5: Commit** — `git commit -m 'feat(liquids/lava): receta pre_lava en preset'`.

### Task 4: Pipeline hook + GPU fallback

**Files:**
- Modify: `app/pipeline.py` (`render_spec` lava block after caustic), `app/gpu.py` (liquids check tuple)

**Interfaces:**
- Consumes: `liquid_lava` (Task 2), `RenderSpec.pre_lava/lava_seed/liquid_env/liquid_progress` (Task 3 fields flow through `from_preset` — check how caustic threads its amount/seed and mirror it; if `RenderSpec` needs new attrs, add them mirroring `pre_caustic`/`caustic_seed`).
- Produces: lava rendered in the water chain when `pre_lava > 0`, scaled by `liquid_env`, peak on `None`.

- [ ] **Step 1: Write the failing tests** (in `tests/test_liquid_lava.py`):
```python
def test_lava_hook_off_is_legacy():
    # pre_lava 0 (default) renders byte-identical to a preset without lava.
def test_lava_joint_is_clean():
    # explicit liquid_env=0.0 with pre_lava on == clean render;
    # env=1.0 differs (mirrors test_liquid_joint_is_clean).
```
- [ ] **Step 2: Run to verify they fail** — Expected: FAIL (no hook → both renders equal).
- [ ] **Step 3: Implement** the hook mirroring the caustic block (env gate + `progress` None→peak mapping) and add `"pre_lava"` to the `gpu.py` liquids tuple so it falls back to CPU.
- [ ] **Step 4: Run tests** (`test_liquid_lava.py` + `tests/test_liquid_mix.py` to catch chain regressions) — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m 'feat(liquids/lava): hook en cadena + fallback GPU'`.

### Task 5: Random table + producers + unified pins

**Files:**
- Modify: `app/liquid_fields.py` (`LIQUID_RANDOM_SEEDS` += `("lava_random", "lava_seed")`), producers already loop it (no producer change needed — verify by reading `app/anim/frames.py` + `app/clip.py`)
- Modify: `tests/test_liquid_mix.py` (extend unified table with `("lava_random", {"pre_lava": 0.8})`)

**Interfaces:**
- Consumes: Tasks 2–3.
- Produces: per-frame fresh lava seeds when flagged; stills seeded.

- [ ] **Step 1: Extend the table + unified test cases** (one line each, no new test functions).
- [ ] **Step 2: Run** `pytest tests/test_liquid_mix.py -q -p no:cacheprovider --no-cov` — Expected: FAIL on the lava case (unknown flag → same bytes across reseed).
- [ ] **Step 3: Verify producers need no change** (they iterate the table); if a producer hardcodes the three pairs, convert it to the table loop instead of adding a fourth branch.
- [ ] **Step 4: Run tests** (`test_liquid_mix.py`, `test_clip.py`) — Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m 'feat(liquids/lava): lava_random en tabla compartida'`.

### Task 6: UI section + BINDINGS + docs + gate

**Files:**
- Modify: `app/ui/panels/liquid.py` (section reusing `seed_row` + `random_checkbox`), `app/ui/params_controller.py` (3 BINDINGS rows with `_slider`/`_spin`/`_check`), `MANUAL.md`, `CHANGELOG.md`
- Test: extend `tests/test_liquid_goo.py::test_goo_widgets_drive_params`-style — add `test_lava_widgets_drive_params` in `tests/test_liquid_lava.py` (set slider/seed/checkbox, assert `current_params()`)

**Interfaces:**
- Consumes: Tasks 3–4.
- Produces: visible Lava section; docs entries.

- [ ] **Step 1: Write the failing UI test** (checkbox `chk_lava_random` must exist).
- [ ] **Step 2: Run to verify it fails** — offscreen: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_liquid_lava.py -q -p no:cacheprovider --no-cov` — Expected: FAIL (AttributeError).
- [ ] **Step 3: Implement** UI + BINDINGS + docs (CHANGELOG bullet under 2.17.0, MANUAL LIQUID row: `+ Lava (rising blobs 0-1 + Seed + Full-random opt-in)`).
- [ ] **Step 4: Full gate** — suite: `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` (expect all pass, 2 skipped); fuzzer: `python tools/fuzz_presets.py --cases 120 --seed 7` (expect 120 ok); `flake8 --max-line-length=120 app tests tools` (expect clean).
- [ ] **Step 5: Commit + push** — `git add -A` (repo files only; spikes stay out) + `git commit -m 'feat(liquids/lava): seccion UI + docs'` + `git push origin feat/liquids`.

## Self-Review

1. **Spec coverage:** engine math → Tasks 1–2; loop/still/random → Tasks 2+5; preset/UI/pipeline/GPU → Tasks 3,4,6; envelope/hold/stills reuse (no code) → Task 4 joint pin; docs → Task 6. Covered.
2. **Step scan:** each test step carries names + assertions; code steps carry signatures + spec values; bodies only where the spec fixes them (lava lift formula). No TBD lines.
3. **Type consistency:** `rise_centers`/`sample_lava`/`liquid_lava` signatures identical in Tasks 1–2 and reused in Task 4; preset field names identical in Tasks 3–6 and the BINDINGS rows.
4. **Review Focus:** all five lines have owning tasks + tests above.
5. **Proportion:** plan ≈ spec length; code blocks are tests/assertions and one formula the spec fixes.
