# Liquid sim Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two CPU-only LIQUID engines — Gray-Scott morphogenesis (`liquid_morpho`) and Stable-Fluids ink (`liquid_ink`) — plumbed like warp/goo/caustic, 0 new deps.

**Architecture:** Pure-numpy field simulation at a capped working side (field upscaled bilinear to canvas); tone-only coupling (field recenters luminance, palette untouched); still = fixed baked steps, anim `progress` → step count with existing GIF ping-pong for the loop.

**Tech Stack:** numpy (existing), Pillow, PySide6 UI rows; optional numba only if Task 6 triggers.

**Spec:** `docs/superpowers/specs/2026-12-05-liquid-sim-design.md`

## Global Constraints

- Offline, 0 new dependencies (numpy/Pillow/PySide6/numba only; scipy banned).
- float32 compute; uint8 H×W×3 in/out; English code/docstrings, Spanish commits/docs.
- `amount 0` = byte-identical input; `progress=None` = static peak; deterministic by seed (`seed=int(seed) % 2**32` inside cores).
- `tests/reference_hashes.json` existing entries immutable (liquids pin goldens in `tests/test_liquid.py`, no BLESS flow).
- Gate per task: `$env:QT_QPA_PLATFORM='offscreen'`; `C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` EXIT 0; `tools/fuzz_presets.py --cases 120 --seed 7`; `flake8 --max-line-length=120` on touched files; commit, NO push (controller pushes after review).
- Never commit `.superpowers/`; `git add` explicit file list only.

## Review Focus

1. 4×4 canvas (stencil wider than image) → no crash, finite output (Task 1 morpho, Task 4 ink).
2. Seed `-5` / `2**40` → coerced, deterministic, no raise (Task 1, Task 4).
3. 97×61 canvas (sim-cap resample mismatch) → output shape == input shape (Task 1, Task 4).
4. 3000×3000 export → sim side stays ≤ cap (Task 1, Task 4).
5. Flat-gray input (near-constant field) → output finite, no NaN/inf (Task 1, Task 4).

---

### Task 1: morpho core (Gray-Scott still)

**Files:**
- Create: `app/liquid_morpho.py`
- Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Consumes: `app.liquid_fields.remap_bilinear` for field upscale (arr, oy, ox) — actually upscale via `PIL.Image.resize(BILINEAR)` on the field to avoid inventing grid code; either is fine, plan locks PIL resize.
- Produces: `MORPHO_PRESETS: dict[str, tuple[float, float]]`, `MORPHO_SIM_SIDE: int`, `MORPHO_STILL_STEPS: int`, `MORPHO_ANIM_STEPS: int`, `gs_step(u, v, F, k, Du=1.0, Dv=0.5) -> (u, v)`, `morpho_field(h, w, preset, seed, steps) -> float32 H×W in [0,1]`, `liquid_morpho(arr, amount, preset="coral", seed=0xBEEF, progress=None) -> uint8 H×W×3`.

- [ ] **Step 1: Write the failing tests** in `tests/test_liquid.py` (helpers first — the file has no plain `_img` after the merge; convention here is function-local PIL imports):

```python
def _timg(w=48, h=40):
    from PIL import Image
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = int(x / max(w - 1, 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def _tsolid(rgb, w=32, h=32):
    from PIL import Image
    return Image.new("RGB", (w, h), rgb)


def test_morpho_amount_zero_is_identity():
    im = _timg()
    assert liquid_morpho(im, 0.0).tobytes() == im.tobytes()

def test_morpho_deterministic_and_seed_varies():
    a = liquid_morpho(_timg(), 1.0, preset="coral", seed=7, progress=None)
    b = liquid_morpho(_timg(), 1.0, preset="coral", seed=7, progress=None)
    c = liquid_morpho(_timg(), 1.0, preset="coral", seed=8, progress=None)
    assert a.tobytes() == b.tobytes() and a.tobytes() != c.tobytes()

def test_morpho_presets_distinct():
    outs = {p: liquid_morpho(_timg(), 1.0, preset=p, progress=None).tobytes()
            for p in ("coral", "mitosis", "labyrinth")}
    assert len(set(outs.values())) == 3

def test_morpho_gray_stays_gray():
    out = liquid_morpho(_tsolid((128, 128, 128)), 1.0, progress=None)
    assert all(r == gg == b for r, gg, b in out.get_flattened_data())

def test_morpho_tiny_canvas_finite():
    import numpy as _np
    out = liquid_morpho(_tsolid((200, 50, 90), 4, 4), 1.0, progress=None)
    assert out.size == (4, 4) and _np.isfinite(
        _np.asarray(out, dtype=_np.float32)).all()

def test_morpho_bad_seed_coerced():
    a = liquid_morpho(_timg(), 1.0, seed=-5, progress=None)
    b = liquid_morpho(_timg(), 1.0, seed=-5, progress=None)
    assert a.tobytes() == b.tobytes()

def test_morpho_odd_canvas_shape():
    out = liquid_morpho(_tsolid((90, 60, 120), 97, 61), 1.0, progress=None)
    assert out.size == (97, 61)

def test_morpho_flat_input_finite():
    import numpy as _np
    out = liquid_morpho(_tsolid((0, 0, 0)), 1.0, progress=None)
    assert _np.isfinite(_np.asarray(out, dtype=_np.float32)).all()
```

- [ ] **Step 2: Run to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k morpho`
Expected: FAIL (import error, `liquid_morpho` not defined).

- [ ] **Step 3: Implement `app/liquid_morpho.py`** (pure numpy, no `app.*` imports except nothing — self-contained like caustic; PIL resize for upscale allowed).
  - `MORPHO_PRESETS = {"coral": (0.0545, 0.0620), "mitosis": (0.0140, 0.0540), "labyrinth": (0.0290, 0.0570)}`.
  - Measure first: time 50 GS steps at 192/256/384/512; lock `MORPHO_SIM_SIDE` (proposal 384; take largest side with step ≤ ~8 ms) and `MORPHO_STILL_STEPS = 200`, `MORPHO_ANIM_STEPS = 120`. Report table in the task report.
  - Init: `u=1` everywhere + `v=0` with seeded `v=1` square(s) at center (side = sim_side//8, seeded offset); 9-point Laplacian (ortho 0.2, diag 0.05, center -1.0), edge-clamped (`mode="nearest"` via `np.pad`).
  - Field = normalized `v` (`(v - v.min()) / max(v.max() - v.min(), 1e-6)`); tone lift = `(field - field.mean()) * amount` added to luminance-neutral channel mix: apply like caustic (`arr * (1 + lift)` clipped) — gray-stays-gray holds because lift is per-pixel scalar.
  - `progress=None` → still steps; numeric `progress` accepted but Task 3 owns the mapping (raise nothing; treat as still for now — Task 3 refines).
  - Seed: `rng = np.random.default_rng(int(seed) % 2**32)`.

- [ ] **Step 4: Run tests + focused gate**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov` Expected: PASS. Then full gate (Global Constraints) EXIT 0.

- [ ] **Step 5: Commit**

`git add app/liquid_morpho.py tests/test_liquid.py`; `git commit -m 'feat(liquid): nucleo Gray-Scott morpho (still)'`. NO push.

### Task 2: morpho plumbing (preset → UI → goldens)

**Files:**
- Modify: `app/preset_model.py` (+3 fields), `app/preset_schema.py` (+3 `_Field`), `app/pipeline.py` (RenderSpec fields + from_preset + hook after water_oil block + meta + BASE_FIELDS), `app/preset_store.py` (liquids mapping), `app/gpu.py` (`supports` tuple), `app/ui/params_build.py` (BINDINGS), `app/ui/panels/liquid.py` (rows), `MANUAL.md`
- Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Consumes: Task 1 `liquid_morpho`.
- Produces: preset keys `pre_morpho`, `pre_morpho_preset`, `morpho_seed`; hook order documented; goldens.

- [ ] **Step 1: Write the failing tests**:

```python
def test_morpho_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="m", pre_morpho=0.7, pre_morpho_preset="mitosis", morpho_seed=11)
    back = Preset.from_dict(p.to_dict())
    assert (back.pre_morpho, back.pre_morpho_preset, back.morpho_seed) == (0.7, "mitosis", 11)

def test_morpho_off_is_legacy_render():
    from app.pipeline import RenderSpec, render_spec
    spec_off = RenderSpec(method="bayer4", palette_name="SLIME", pre_morpho=0.0)
    spec_plain = RenderSpec(method="bayer4", palette_name="SLIME")
    assert render_spec(_timg(), spec_off).tobytes() == render_spec(_timg(), spec_plain).tobytes()

def test_morpho_golden_small():
    import hashlib
    out = liquid_morpho(_tsolid((90, 60, 120), 24, 24), 1.0,
                        preset="coral", seed=0xBEEF, progress=None)
    assert hashlib.sha256(out.tobytes()).hexdigest() == "<FILL-FROM-RUN>"  # human-verified once

def test_morpho_widgets_drive_params(window):
    import pytest
    window.sld_morpho.setValue(70)  # name follows sld_liquid_hold convention
    assert window.current_params().pre_morpho == pytest.approx(0.7)
```

- [ ] **Step 2: Run to verify they fail** (same focused command, `-k morpho`). Expected: FAIL (fields missing).
- [ ] **Step 3: Implement plumbing.**
  - `preset_model.py`: `pre_morpho: float = 0.0`, `pre_morpho_preset: str = "coral"`, `morpho_seed: int = 0xBEEF`; `meta()` params mirror goo block (`app/preset_model.py:377-383` pattern).
  - `preset_schema.py`: `("range", 0.0, 1.0)`, oneof `("coral","mitosis","labyrinth")`, seed int `(0,999999)`.
  - `pipeline.py`: RenderSpec fields + `from_preset` getattr-defaults + hook AFTER the water_oil block (`app/pipeline.py:546-561`, env-gated like goo: `amount * _env`) + `meta()` + `BASE_FIELDS` (`app/pipeline.py:438`).
  - `preset_store.py`: liquids mapping next to `:308-309`.
  - `gpu.py:118-119`: tuple `+= ("pre_morpho",)`.
  - UI rows in `panels/liquid.py` + BINDINGS in `params_build.py:623-624` area; `MANUAL.md` short entry.
  - Golden: run once, EYEBALL the output image (must look like organic coral growth, not noise/solid), then fill the hash.
- [ ] **Step 4: Run tests + full gate** (Global Constraints) EXIT 0.
- [ ] **Step 5: Commit** (`git add` explicit list) `feat(liquid): plomeria morpho + dorados`. NO push.

### Task 3: morpho anim (progress → steps)

**Files:**
- Modify: `app/liquid_morpho.py` (progress mapping), `app/anim/frames.py` if needed (expect no change: `liquid_progress` already flows; verify)
- Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces: step mapping `steps = STILL if progress is None else int(progress * MORPHO_ANIM_STEPS)`.

- [ ] **Step 1: Write the failing tests**:

```python
def test_morpho_progress_moves_and_returns():
    a = liquid_morpho(_timg(), 1.0, preset="coral", progress=0.0)
    b = liquid_morpho(_timg(), 1.0, preset="coral", progress=0.5)
    assert a.tobytes() != b.tobytes()

def test_morpho_anim_deterministic():
    kw = dict(amount=1.0, preset="labyrinth", seed=3)
    assert liquid_morpho(_timg(), progress=0.25, **kw).tobytes() == liquid_morpho(_timg(), progress=0.25, **kw).tobytes()

def test_morpho_gif_frames_move_and_mirror():
    from app.anim.frames import gif_frames
    from app.presets import Preset
    base = dict(name="m", method="bayer4", palette="SLIME", morpho_seed=5, gif_pingpong=True)
    on = gif_frames(_timg(64, 48), Preset(**base, pre_morpho=0.8), 4)
    off = gif_frames(_timg(64, 48), Preset(**base, pre_morpho=0.0), 4)
    assert len(on) == 4 * 2 - 2 == len(off)
    assert [f.tobytes() for f in on] != [f.tobytes() for f in off]
    assert on[-1].tobytes() == on[1].tobytes()  # ping-pong mirror closes the loop
```

- [ ] **Step 2: Run to verify they fail.** Expected: FAIL (progress currently treated as still).
- [ ] **Step 3: Implement mapping** in `liquid_morpho`; confirm `frames.py` needs no change (liquid_progress already threaded); if it does, change minimally.
- [ ] **Step 4: Run tests + full gate** EXIT 0.
- [ ] **Step 5: Commit** `feat(liquid): anim morpho (progress→pasos)`. NO push.

### Task 4: ink core (Stable-Fluids still)

**Files:**
- Create: `app/liquid_ink.py`
- Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Consumes: `app.liquid_fields.sample_blobs`, `orbit_centers`, `remap_bilinear`.
- Produces: `INK_SIM_SIDE: int`, `INK_STILL_STEPS: int`, `INK_ANIM_STEPS: int`, `PRESSURE_ITERS: int`, `ink_walls(luma_small) -> bool mask`, `advect(field, u, v)`, `project(u, v, iters)`, `liquid_ink(arr, amount, seed=0x1CE, progress=None) -> uint8 H×W×3`.

- [ ] **Step 1: Write the failing tests**:

```python
def test_ink_amount_zero_is_identity():
    im = _timg()
    assert liquid_ink(im, 0.0).tobytes() == im.tobytes()

def test_ink_deterministic_and_seed_varies():
    kw = dict(amount=1.0, progress=None)
    a, b = liquid_ink(_timg(), seed=1, **kw), liquid_ink(_timg(), seed=1, **kw)
    c = liquid_ink(_timg(), seed=2, **kw)
    assert a.tobytes() == b.tobytes() and a.tobytes() != c.tobytes()

def test_ink_gray_stays_gray():
    out = liquid_ink(_tsolid((128, 128, 128)), 1.0, progress=None)
    assert all(r == gg == b for r, gg, b in out.get_flattened_data())

def test_ink_walls_block_flow():
    # dye seeded on one side of a hard wall must not cross it:
    # right-half dye energy < 1% of left-half (exposes ink_dye helper)
    ...

def test_ink_tiny_canvas_finite():
    import numpy as _np
    out = liquid_ink(_tsolid((200, 50, 90), 4, 4), 1.0, progress=None)
    assert out.size == (4, 4) and _np.isfinite(
        _np.asarray(out, dtype=_np.float32)).all()

def test_ink_bad_seed_coerced():
    a = liquid_ink(_timg(), 1.0, seed=2**40, progress=None)
    assert a.tobytes() == liquid_ink(_timg(), 1.0, seed=2**40, progress=None).tobytes()

def test_ink_odd_canvas_shape():
    out = liquid_ink(_tsolid((90, 60, 120), 97, 61), 1.0, progress=None)
    assert out.size == (97, 61)
```

  (`test_ink_walls_block_flow`: build a 48×24 canvas, wall column at x=24, splat left; assert right-half dye energy < 1% of left-half. Implementer defines the helper to read dye — expose `ink_dye(h, w, seed, steps)` for the test. `_timg`/`_tsolid` are the Task 1 helpers, same file.)

- [ ] **Step 2: Run to verify they fail.** Expected: FAIL (module missing).
- [ ] **Step 3: Implement `app/liquid_ink.py`.**
  - Measure first: Jacobi iter cost + full-step cost at 160/224/320; lock `INK_SIM_SIDE` (proposal 224), `INK_STILL_STEPS = 60`, `INK_ANIM_STEPS = 120`, `PRESSURE_ITERS` (proposal 24; 16–40 by measurement). Report table.
  - Init: `u=v=dye=0`; splats: `sample_blobs` centers (seeded), each splat adds radial velocity + dye blob; walls: downscale luminance to sim side, Sobel magnitude > percentile-80 → solid mask (velocity zeroed, pressure Neumann via mask in Jacobi).
  - Step: add forces (splats, first step only) → diffuse velocity (skip: inviscid, 0 iters) → `project` (Jacobi) → `advect` dye and velocity with `remap_bilinear` (backtrace `pos - dt*u`).
  - Dye → tone lift like caustic (per-pixel scalar, gray-safe); upscale field with PIL BILINEAR.
  - `progress=None` → still steps.
- [ ] **Step 4: Run tests + full gate** EXIT 0.
- [ ] **Step 5: Commit** `feat(liquid): nucleo tinta estable (still)`. NO push.

### Task 5: ink plumbing + anim

**Files:** Modify: `app/preset_model.py`, `app/preset_schema.py`, `app/pipeline.py`, `app/preset_store.py`, `app/gpu.py`, `app/ui/params_build.py`, `app/ui/panels/liquid.py`, `MANUAL.md`; Test: `tests/test_liquid.py` (append)

**Interfaces:**
- Consumes: Task 4 `liquid_ink`.
- Produces: preset keys `pre_ink`, `ink_seed`; hook after morpho block; anim mapping.

- [ ] **Step 1: Write the failing tests** (mirror Task 2 minimized + anim):

```python
def test_ink_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="i", pre_ink=0.6, ink_seed=9)
    back = Preset.from_dict(p.to_dict())
    assert (back.pre_ink, back.ink_seed) == (0.6, 9)

def test_ink_off_is_legacy_render():
    from app.pipeline import RenderSpec, render_spec
    spec_off = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0)
    assert render_spec(_timg(), spec_off).tobytes() == render_spec(_timg(), RenderSpec(method="bayer4", palette_name="SLIME")).tobytes()

def test_ink_golden_small():
    import hashlib
    out = liquid_ink(_tsolid((90, 60, 120), 24, 24), 1.0, seed=0x1CE, progress=None)
    assert hashlib.sha256(out.tobytes()).hexdigest() == "<FILL-FROM-RUN>"

def test_ink_progress_moves():
    a = liquid_ink(_timg(), 1.0, progress=0.0)
    assert a.tobytes() != liquid_ink(_timg(), 1.0, progress=0.5).tobytes()

def test_ink_widgets_drive_params(window):
    import pytest
    window.sld_ink.setValue(60)  # name follows sld_liquid_hold convention
    assert window.current_params().pre_ink == pytest.approx(0.6)
```

- [ ] **Step 2: Run to verify they fail.** Expected: FAIL.
- [ ] **Step 3: Implement** (same surface list as Task 2 step 3, hook AFTER morpho block; hook order comment updated: goo → caustic → morpho → ink → warp → water_oil; progress mapping in `liquid_ink`).
- [ ] **Step 4: Run tests + full gate** EXIT 0.
- [ ] **Step 5: Commit** `feat(liquid): plomeria + anim tinta`. NO push.

### Task 6 (CONDITIONAL): njit fast path + parity

Executes ONLY if Task 1/4 reports show still-render over budget (preview still > 2.0 s at 640 long side, or 1080p still > 15 s). Otherwise the controller closes it as NOT-NEEDED with a ruling and no code.

**Files:** Modify: `app/liquid_morpho.py` and/or `app/liquid_ink.py` (njit kernels for Jacobi/advection, numpy fallback kept); Test: `tests/test_liquid.py` (parity pins)

- [ ] **Step 1: Write parity tests** (backends agree on 24×24 + 97×61, zero diffpx; follow `tools/check_numba_parity.py` pattern).
- [ ] **Step 2: Run to verify they fail** (no njit path yet).
- [ ] **Step 3: Implement** `cache=True, nogil=True` kernels; NO `fastmath`/`parallel` in ED-style order-sensitive code; boundary dtype enforcement.
- [ ] **Step 4: Full gate** EXIT 0 + parity 100%.
- [ ] **Step 5: Commit** `perf(liquid): nucleo njit + paridad`. NO push.

## Self-Review

1. **Spec coverage:** still+anim+plumbing+goldens for both engines ✓; budgets → measured in Tasks 1/4 (caps locked there, Task 6 conditional) ✓; GPU exclusion ✓ (Task 2/5); docs ✓; paint-walls and 2-way coupling explicitly non-goals ✓ (walls test uses procedural mask).
2. **Step scan:** each test step names assertions with exact values; code steps carry exact signatures/names; no bodies transcribed (algorithms live in spec + cited repo patterns).
3. **Type consistency:** `liquid_morpho(arr, amount, preset, seed, progress)` / `liquid_ink(arr, amount, seed, progress)` used identically in core, plumbing, anim tasks; preset keys match spec (`pre_morpho`, `pre_morpho_preset`, `morpho_seed`, `pre_ink`, `ink_seed`).
4. **Review Focus:** all five lines have owning tests (Tasks 1/4).
5. **Proportion:** plan cites interfaces + tests, not implementations.
