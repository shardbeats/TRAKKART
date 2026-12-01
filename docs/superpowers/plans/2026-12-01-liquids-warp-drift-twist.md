# Warp Rise Drift + Twist Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** El camino Rise expone `Drift` (flujo lento) y `Twist` (detalle rápido) como receta + UI, defaults 1.0 = look actual.

**Architecture:** Parametrizar las 4 ganancias hardcodeadas de la rama `rise>0` (`0.35/1.6/0.25/0.25`) con dos factores; cablear preset→spec→hook→BINDINGS→sliders siguiendo el patrón exacto de `pre_warp_rise`.

**Tech Stack:** Python, numpy, Pillow, PySide6, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-01-liquids-warp-drift-twist-design.md`

## Global Constraints
- Offline, determinista, Pillow+numpy; motor sin imports `app.*` nuevos a nivel módulo; loop-perfect; still = pico; `0 = off`.
- Rama `feat/liquids`; venv `C:\venvs\dev`; pytest con `-p no:cacheprovider --no-cov`; UI tests con `$env:QT_QPA_PLATFORM='offscreen'`; flake8 `--max-line-length=120` limpio.
- Docs/commits en español; `git add` explícito por fichero, nunca `git add -A` (worktree con `M app/liquid_mix.py` ajeno, no tocar).
- Sin duplicar la rama calmada: un solo camino con gains multiplicadas.

## Review Focus
- `rise=0` con drift/twist arbitrarios sigue byte-idéntico al legacy → pin `test_warp_rise_zero_ignores_gains` (Task 1).
- Recetas viejas sin claves `warp_drift/warp_twist` rinden el look actual (keyless 1.0) → pin keyless (Task 2).
- `drift=twist=0` con rise>0 es identidad exacta, no crash → pin (Task 1).
- `drift=NaN` no rompe (→1.0); `drift=2.0` ≡ 1.0; `twist=-1.0` ≡ 0.0 → pin clamps (Task 1).
- Frame no-cuadrado con gains parciales no falla (fade 2D + roll) → pin no-cuadrado con drift 0.5/twist 0.5 (Task 1).

---

### Task 1: Motor con drift/twist + pines

**Files:**
- Modify: `app/liquid_warp.py`
- Test: `tests/test_liquid_warp.py`

**Interfaces:**
- Consumes: rama `rise>0` actual (slow tileable rolado + fast morph + fade 2D + `remap_bilinear`).
- Produces: `liquid_warp(arr, amount_px, scale, seed, progress, rise=0.0, drift=1.0, twist=1.0)`; `dx = sdx*0.35*drift + tdx*0.25*twist`, `dy = sdy*1.6*drift + tdy*0.25*twist`; clamp [0,1], NaN→1.0.

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_warp.py`):
```python
def test_warp_gains_default_is_current():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=1.0, twist=1.0)
    assert a.tobytes() == b.tobytes()

def test_warp_gains_zero_is_identity():
    arr = _img()
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=0.0, twist=0.0)
    assert out.tobytes() == arr.tobytes()

def test_warp_drift_scales_output():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0, twist=1.0)
    full = liquid_warp(arr, drift=1.0, **kw)
    half = liquid_warp(arr, drift=0.5, **kw)
    none = liquid_warp(arr, drift=0.0, **kw)
    assert half.tobytes() not in (full.tobytes(), none.tobytes())

def test_warp_twist_scales_output():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0, drift=1.0)
    full = liquid_warp(arr, twist=1.0, **kw)
    half = liquid_warp(arr, twist=0.5, **kw)
    none = liquid_warp(arr, twist=0.0, **kw)
    assert half.tobytes() not in (full.tobytes(), none.tobytes())

def test_warp_gains_clamps():
    arr = _img()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    assert (liquid_warp(arr, drift=2.0, twist=1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=1.0, **kw).tobytes())
    assert (liquid_warp(arr, drift=1.0, twist=-1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=0.0, **kw).tobytes())
    assert (liquid_warp(arr, drift=float("nan"), twist=1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=1.0, **kw).tobytes())

def test_warp_rise_zero_ignores_gains():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0, drift=0.2, twist=0.3)
    assert a.tobytes() == b.tobytes()

def test_warp_gains_nonsquare():
    import numpy as np
    arr = np.random.default_rng(3).integers(0, 256, (48, 32, 3)).astype(np.uint8)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=0.5, twist=0.5)
    assert out.shape == arr.shape and out.dtype == np.uint8
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov -k "gains_default or gains_zero or drift_scales or twist_scales or gains_clamps or zero_ignores_gains or gains_nonsquare"`
Expected: FAIL (TypeError: `drift`/`twist` kwargs no existen).
- [ ] **Step 3: Implement en `app/liquid_warp.py`**

Firma `rise: float = 0.0, drift: float = 1.0, twist: float = 1.0`; clamp defensivo igual que rise (`float(...) or 0.0` con try, NaN→1.0, [0,1]); rama `rise>0`: `dx = sdx * (0.35 * drift) + tdx * (0.25 * twist)`, `dy = sdy * (1.6 * drift) + tdy * (0.25 * twist)`. Nada más cambia (fade, roll, envolvente intactos). Docstring: documenta drift/twist + defaults.
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov`
Expected: PASS todo (incluidos legacy). Más: `flake8 --max-line-length=120 app/liquid_warp.py tests/test_liquid_warp.py` limpio.
- [ ] **Step 5: Commit**

```bash
git add app/liquid_warp.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): Drift + Twist parametrizan el camino Rise"
```

### Task 2: Receta + pipeline + UI + docs + puerta final

**Files:**
- Modify: `app/presets.py` (`_Field` ×2, defaults ×2, `meta()` ×2, keyless ×2), `app/pipeline.py` (RenderSpec ×2, `from_preset` ×2, hook pass ×2, spec-meta ×2), `app/ui/panels/liquid.py` (sliders ×2), `app/ui/params_controller.py` (BINDINGS ×2), `tests/test_liquid_warp.py` (roundtrip/keyless/widgets/hook), `MANUAL.md`, `CHANGELOG.md`

**Interfaces:**
- Consumes: `drift`/`twist` del motor (Task 1); patrón `pre_warp_rise` en cada fichero.
- Produces: sliders `sld_warp_drift`/`sld_warp_twist` 0–100 default 100; preset `pre_warp_drift`/`pre_warp_twist` 0–1 default 1.0.

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_warp.py`):
```python
def test_warp_gains_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_drift=0.4, pre_warp_twist=0.6)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_warp_drift, q.pre_warp_twist) == (0.4, 0.6)
    assert preset_from_metadata({"params": p.meta()}).pre_warp_drift == 0.4
    old = Preset.from_dict({"name": "o", "method": "bayer4"})
    assert (old.pre_warp_drift, old.pre_warp_twist) == (1.0, 1.0)
    old2 = preset_from_metadata({"params": {"liquids": {"warp": 5.0, "warp_rise": 0.7}}})
    assert (old2.pre_warp_drift, old2.pre_warp_twist) == (1.0, 1.0)

def test_warp_gains_widgets_drive_params(window):
    window.sld_warp_drift.setValue(40)
    window.sld_warp_twist.setValue(60)
    p = window.current_params()
    assert (p.pre_warp_drift, p.pre_warp_twist) == (0.4, 0.6)

def test_warp_gains_spec_meta_keeps_recipe():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    m = RenderSpec.from_preset(Preset(name="x", pre_warp=12.0, pre_warp_drift=0.4,
                                      pre_warp_twist=0.6)).meta()
    assert m["liquids"]["warp_drift"] == 0.4 and m["liquids"]["warp_twist"] == 0.6

def test_warp_gains_zero_hook_is_identity():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img())
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    still = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0,
               pre_warp_drift=0.0, pre_warp_twist=0.0),
        liquid_progress=0.25, liquid_env=1.0))
    assert still.tobytes() == clean.tobytes()
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov -k "gains_preset or gains_widgets or gains_spec or gains_zero_hook"`
Expected: FAIL (TypeError: `Preset()` got unexpected keyword / `current_params` sin attrs).
- [ ] **Step 3: Implement el cableado** (patrón `pre_warp_rise` en los 4 ficheros)

`presets.py`: `_Field("pre_warp_drift", "float", ("range", 0.0, 1.0))` y twist; attrs `= 1.0`; `meta()` `"warp_drift": float(getattr(self, "pre_warp_drift", 1.0) or 0.0)` (ojo: `or 0.0` convierte 0.0→0.0 bien y None→0.0; pero prefierir `if ... is None` si el patrón rise usa `or` — seguir el patrón rise exacto con default 1.0: `float(getattr(self, "pre_warp_drift", 1.0) if getattr(self, "pre_warp_drift", 1.0) is not None else 1.0)`; más limpio: replicar la línea rise cambiando nombres y el default a 1.0); keyless `_get(liquids, "warp_drift", 1.0)`. `pipeline.py`: RenderSpec attrs `= 1.0`, `from_preset` con `getattr(preset, ..., 1.0)`, hook `drift=`/`twist=`, spec-meta igual. `liquid.py`: tras el slider Rise, `sld_warp_drift` ("Drift:", 0,100,100, tooltip ES, div=100.0, unit="×") y `sld_warp_twist` ("Twist:", ...). `params_controller.py`: BINDINGS `("pre_warp_drift",) + _slider("sld_warp_drift", 100.0)` y twist tras la línea rise.
- [ ] **Step 4: Docs + puerta final**

MANUAL fila LIQUID (`+ Drift/Twist 0-1`); CHANGELOG entrada v2.17. Puerta: `$env:QT_QPA_PLATFORM='offscreen'`; `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` (todo PASS), `tools/fuzz_presets.py --cases 120 --seed 7` (`120 ok`), `flake8 --max-line-length=120 app tests tools` (vacío).
- [ ] **Step 5: Commit + push**

```bash
git add app/presets.py app/pipeline.py app/ui/panels/liquid.py app/ui/params_controller.py tests/test_liquid_warp.py MANUAL.md CHANGELOG.md docs/superpowers/specs/2026-12-01-liquids-warp-drift-twist-design.md docs/superpowers/plans/2026-12-01-liquids-warp-drift-twist.md
git commit -m "feat(liquids/warp): sliders Drift + Twist en Warp"
git push origin feat/liquids
```
