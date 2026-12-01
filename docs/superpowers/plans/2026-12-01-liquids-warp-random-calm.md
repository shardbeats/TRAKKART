# Warp full-random calmado Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Con `Full random + Rise>0` el flujo lento es estable (semilla del preset) y solo el detalle se re-rola por frame vía `twist_seed`.

**Architecture:** Parámetro opcional `twist_seed` en el motor (rápidos lo usan, lentos no) + `RenderSpec.twist_seed` por-frame (fuera de meta) + rama en los dos inyectores random (`frames.py`, `clip.py`): calm→sortear `twist_seed`, legacy→sortear `warp_seed` como hoy.

**Tech Stack:** Python, numpy, Pillow, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-01-liquids-warp-random-calm-design.md`

## Global Constraints
- Offline, determinista salvo opt-in random (documentado); Pillow+numpy; loop-perfect en seeded; still = pico; `0 = off`.
- Rama `feat/liquids`; venv `C:\venvs\dev`; pytest con `-p no:cacheprovider --no-cov`; UI tests con `$env:QT_QPA_PLATFORM='offscreen'`; flake8 `--max-line-length=120` limpio.
- Docs/commits en español; `git add` explícito por fichero, nunca `git add -A` (`M app/liquid_mix.py` ajeno, no tocar).
- `twist_seed` no es receta: no en Preset, no en meta(), no en keyless.

## Review Focus
- `twist_seed=None` ≡ llamada sin arg (look actual al byte) → pin Task 1.
- `twist_seed` basura (str/None/float) no rompe: coacción defensiva → pin Task 1 (str numérico ≡ int; None ≡ ausente).
- `Rise=0` + `twist_seed` pasado a mano se ignora (legacy intacto) → pin Task 1.
- Stills con `warp_random` siguen siendo el pico seeded (inyectores solo tocan frames) → pin frames Task 2 (still == seeded still).
- Recetas viejas sin claves no cambian; meta sin `twist_seed` → pin Task 2 (meta lacks key + keyless).

---

### Task 1: `twist_seed` en el motor

**Files:**
- Modify: `app/liquid_warp.py`
- Test: `tests/test_liquid_warp.py`

**Interfaces:**
- Consumes: rama `rise>0` actual (slow `seed`, fast `seed^0x11/0x22/0x33/0x44`).
- Produces: `liquid_warp(..., twist_seed: int | None = None)`; `ts = seed si None si no int(twist_seed)`; los 4 bakes rápidos usan `ts`; docstring.

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_warp.py`):
```python
def test_warp_twist_seed_none_is_current():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, twist_seed=None)
    assert a.tobytes() == b.tobytes()

def test_warp_twist_seed_deterministic_and_varies():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    a = liquid_warp(arr, twist_seed=11, **kw)
    b = liquid_warp(arr, twist_seed=11, **kw)
    c = liquid_warp(arr, twist_seed=22, **kw)
    d = liquid_warp(arr, **kw)
    assert a.tobytes() == b.tobytes()
    assert c.tobytes() not in (a.tobytes(), d.tobytes())

def test_warp_twist_seed_coerces():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    assert (liquid_warp(arr, twist_seed="11", **kw).tobytes()
            == liquid_warp(arr, twist_seed=11, **kw).tobytes())

def test_warp_twist_seed_ignored_when_rise_zero():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0, twist_seed=99)
    assert a.tobytes() == b.tobytes()

def test_warp_slow_stable_jumps_less_than_fresh():
    import numpy as np
    from PIL import Image as Img, ImageDraw as Draw
    img = Img.new("RGB", (128, 128), (18, 20, 34))
    d = Draw.Draw(img)
    d.ellipse([30, 30, 80, 80], fill=(200, 90, 60))
    d.ellipse([70, 65, 110, 105], fill=(70, 160, 140))
    arr = np.asarray(img)
    kw = dict(amount_px=16.0, scale=2.0, seed=0x51A7, rise=1.0, drift=0.5, twist=0.3)
    stable = [liquid_warp(arr, progress=f, twist_seed=s, **kw) for f, s in ((0.3, 11), (0.35, 22))]
    fresh = [liquid_warp(arr, progress=f, seed=s, **kw) for f, s in ((0.3, 11), (0.35, 22))]
    dj = lambda pair: np.abs(pair[1].astype(np.int16) - pair[0].astype(np.int16)).mean()
    assert dj(stable) < dj(fresh)
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov -k "twist_seed or slow_stable"`
Expected: FAIL (TypeError: `twist_seed` kwarg no existe).
- [ ] **Step 3: Implement en `app/liquid_warp.py`**

Firma `twist_seed: int | None = None`; tras el clamp de drift/twist (dentro de `if rise > 0.0`): `ts = int(seed) if twist_seed is None else int(float(twist_seed))` con try/except → fallback `int(seed)` (cubre str numérico; basura → seed). Los 4 bakes rápidos usan `ts ^ 0x..` en vez de `int(seed) ^ 0x..`. Lentos intactos. Docstring: documenta `twist_seed`.
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov`
Expected: PASS. Más: `flake8 --max-line-length=120 app/liquid_warp.py tests/test_liquid_warp.py` limpio.
- [ ] **Step 5: Commit**

```bash
git add app/liquid_warp.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): twist_seed para random calmado"
```

### Task 2: Inyectores + tooltip + docs + puerta final

**Files:**
- Modify: `app/pipeline.py` (RenderSpec attr + hook pass, SIN meta), `app/anim/frames.py`, `app/clip.py`, `app/ui/panels/liquid.py` (tooltip warp), `tests/test_liquid_mix.py` (frames pins), `MANUAL.md`, `CHANGELOG.md`

**Interfaces:**
- Consumes: `twist_seed` del motor (Task 1).
- Produces: random calmado en video (still+clip); tooltip ES actualizado.

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_mix.py`):
```python
def test_warp_random_calm_twist_zero_matches_seeded():
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
    rnd = dict(pre_warp=16.0, pre_warp_rise=1.0, pre_warp_drift=0.5,
               pre_warp_twist=0.0, warp_random=True)
    _pyrandom.seed(7)
    a = gif_frames(img, Preset(name="w", **rnd), frames=4, mode="both", fps=2)
    b = gif_frames(img, Preset(name="w", **{k: v for k, v in rnd.items() if k != "warp_random"}),
                   frames=4, mode="both", fps=2)
    assert [f.tobytes() for f in a] == [f.tobytes() for f in b]

def test_warp_random_calm_reproducible_and_fresh():
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
    p = Preset(name="w", pre_warp=16.0, pre_warp_rise=1.0, warp_random=True)
    still = render_spec(img, RenderSpec.from_preset(p))
    assert render_spec(img, RenderSpec.from_preset(p)).tobytes() == still.tobytes()
    _pyrandom.seed(99)
    b = gif_frames(img, p, frames=4, mode="both", fps=2)
    _pyrandom.seed(99)
    c = gif_frames(img, p, frames=4, mode="both", fps=2)
    assert [f.tobytes() for f in b] == [f.tobytes() for f in c]
    d = gif_frames(img, p, frames=4, mode="both", fps=2)
    assert [f.tobytes() for f in d] != [f.tobytes() for f in b]
    assert "twist_seed" not in RenderSpec.from_preset(p).meta()["liquids"]
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_mix.py -q -p no:cacheprovider --no-cov -k "random_calm"`
Expected: FAIL (el still pasa pero `twist_zero_matches_seeded` falla: hoy random+rise re-rola todo el campo; y `meta` ya pasa — el fallo que importa es el primero).
- [ ] **Step 3: Implement el cableado**

`pipeline.py`: `twist_seed: int | None = None` junto a `pre_warp_twist`; hook `twist_seed=(None if getattr(s, "twist_seed", None) is None else int(getattr(s, "twist_seed")))`. Sin meta. `frames.py`: antes del loop `for _flag, _seed_attr in _RAND_SEEDS`, `_warp_calm = float(getattr(preset, "pre_warp_rise", 0.0) or 0.0) > 0.0`; dentro, si `_seed_attr == "warp_seed" and _warp_calm`: `kwargs["twist_seed"] = _random.randint(0, 999999)` si no: `kwargs[_seed_attr] = ...` (una rama, sin duplicar el loop). `clip.py`: espejo con `setattr(spec, ...)`. `liquid.py`: tooltip del checkbox warp → "Opt-in: fresh DETAIL every frame (slow flow stays stable). NOT loop-perfect, NOT reproducible (still keeps the seeded peak)."
- [ ] **Step 4: Docs + puerta final**

MANUAL fila LIQUID (`Full-random … detalle por frame, flujo estable`); CHANGELOG entrada v2.17. Puerta: `$env:QT_QPA_PLATFORM='offscreen'`; `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` (todo PASS), `tools/fuzz_presets.py --cases 120 --seed 7` (`120 ok`), `flake8 --max-line-length=120 app tests tools` (vacío).
- [ ] **Step 5: Commit + push**

```bash
git add app/pipeline.py app/anim/frames.py app/clip.py app/ui/panels/liquid.py tests/test_liquid_mix.py tests/test_liquid_warp.py MANUAL.md CHANGELOG.md docs/superpowers/specs/2026-12-01-liquids-warp-random-calm-design.md docs/superpowers/plans/2026-12-01-liquids-warp-random-calm.md
git commit -m "feat(liquids/warp): full-random calmado (detalle fresco, flujo estable)"
git push origin feat/liquids
```
