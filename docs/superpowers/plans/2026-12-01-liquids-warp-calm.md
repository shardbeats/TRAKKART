# Warp calmado (lava creíble) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** El camino `Rise>0` de `liquid_warp` deforma con masas suaves de dos velocidades, sin costura de roll ni estrías de borde; `Rise=0` intacto.

**Architecture:** Nuevo helper `_noise_smooth` (quintic + lattice periódico opcional) solo para el camino Rise; la rama `rise>0` combina campo lento tileable rolado + campo rápido tenue, remuestrea con `remap_bilinear` y aplica fade de bordes. La rama `rise==0` no se toca.

**Tech Stack:** Python, numpy, Pillow, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-01-liquids-warp-calm-design.md`

## Global Constraints
- Offline, determinista, Pillow+numpy; motores sin imports `app.*`; loop-perfect; still = pico (`progress=None` → frac 0.25); `0 = off`.
- Rama `feat/liquids`; venv `C:\venvs\dev`; pytest con `-p no:cacheprovider --no-cov`; UI tests con `$env:QT_QPA_PLATFORM='offscreen'`; flake8 `--max-line-length=120` limpio.
- Docs/commits en español; `git add` explícito por fichero, nunca `git add -A` (worktree con cambios ajenos sin commitear).
- Sin campos nuevos de preset, sin cambios de UI, sin tocar el pipeline.

## Review Focus
- `rise=0` en cualquier superficie sigue byte-idéntico al legacy → pines existentes `test_warp_rise_zero_is_legacy` + `test_warp_golden_legacy_byte_identical` (Task 1, solo re-verificar).
- `rise` fuera de rango (`2.0`, `-0.5`, `NaN`-like) debe acotarse, nunca romper → pin `test_warp_rise_clamps` (Task 1).
- No-cuadradas con rise (roll por `axis=0`, fade por filas) sin crash → smoke pin no-cuadrado (Task 1).
- Frame a tamaño documento con rise sigue CPU-razonable (vectorizado, sin loops Python) → inspección + suite; sin pin de tiempo nuevo.
- Recetas viejas sin cambios (cero schema) → goldens + fuzzer en la puerta final (Task 2).

---

### Task 1: Camino Rise calmado (smooth + dos velocidades + tileable)

**Files:**
- Modify: `app/liquid_warp.py`
- Test: `tests/test_liquid_warp.py`

**Interfaces:**
- Consumes: `remap_bilinear` de `app.liquid_fields` (existe); `_warp_field`, `FIELD_B_XOR` (existen, camino legacy intacto).
- Produces: `_noise_smooth(h, w, cells, seed, tileable_y=False) -> np.ndarray` float32 en [-1,1]; rama `rise>0` reescrita (lento tileable rolado + rápido tenue + bilineal).

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_warp.py`):
```python
def test_smooth_field_tiles_vertically():
    from app.liquid_warp import _noise_smooth
    f = _noise_smooth(64, 64, 4, 0x51A7, tileable_y=True)
    assert f[0].tobytes() == f[-1].tobytes()

def test_warp_rise_deterministic():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    assert a.tobytes() == b.tobytes()

def test_warp_rise_clamps():
    arr = _img()
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=2.0).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0).tobytes())
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=-0.5).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0).tobytes())
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=float("nan")).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0).tobytes())

def test_warp_rise_nonsquare():
    import numpy as np
    arr = np.random.default_rng(3).integers(0, 256, (48, 32, 3)).astype(np.uint8)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    assert out.shape == arr.shape and out.dtype == np.uint8
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov -k "tiles_vertically or rise_deterministic or rise_clamps or rise_nonsquare"`
Expected: FAIL (ImportError/TypeError: `_noise_smooth` no existe; `rise_clamps` con `2.0` difiere porque el clamp aún no existe).
- [ ] **Step 3: Implement en `app/liquid_warp.py`**

Añadir `_noise_smooth(h, w, cells, seed, tileable_y=False)`: como `_value_noise` pero fade quíntico `t³(t(6t−15)+10)`; si `tileable_y`, `coarse[gh, :] = coarse[0, :]` tras el muestreo. Reescribir solo la rama `rise > 0.0`: lento = `_noise_smooth(h, w, max(2, cells//2), seed, tileable_y=True)` con `cells = max(2, round(scale*4))`, rolado `-round((frac%1.0)*h)`; rápido = `_noise_smooth(h, w, cells*2, seed^0x11/0x22/0x33/0x44)` con el morph A↔B existente (mismos XOR que el spike: `0x11,0x22` para dx, `0x33,0x44` para dy); `dx = lento_dx*0.35 + rapido_dx*0.25`, `dy = lento_dy*1.6 + rapido_dy*0.25`; combinar con `amp = sin(2π·frac)` y remuestrear con `remap_bilinear(arr, dy*amount*amp, dx*amount*amp)` (import local dentro de la rama, como el resto del archivo que no importa `app.*` a nivel módulo). Clamp de `rise` a [0,1] antes de la rama legacy (incluye `NaN`→`0.0` con `math.isnan`). Rama `rise==0`, envolvente `amp==0→identidad`, y docstring legacy intactos.
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov`
Expected: PASS (incluidos los pines legacy `zero_is_legacy`, `golden`, `loop`, `none_is_peak`). Más: `flake8 --max-line-length=120 app/liquid_warp.py tests/test_liquid_warp.py` limpio.
- [ ] **Step 5: Commit**

```bash
git add app/liquid_warp.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): Rise calmado (suave + dos velocidades + tileable)"
```

### Task 2: Fade de bordes + docs + puerta final

**Files:**
- Modify: `app/liquid_warp.py` (fade en la rama rise), `tests/test_liquid_warp.py`, `MANUAL.md`, `CHANGELOG.md`

**Interfaces:**
- Consumes: rama `rise>0` de Task 1.
- Produces: fade de magnitud 8% en bordes; docs ES; rama verde + push.

- [ ] **Step 1: Write the failing test**:
```python
def test_warp_rise_edge_fade():
    import numpy as np
    yy = np.tile(np.linspace(0, 255, 128, dtype=np.uint8)[:, None], (1, 128))
    arr = np.repeat(yy[:, :, None], 3, axis=2)
    out = liquid_warp(arr, 48.0, 2.0, 0x51A7, 0.75, rise=1.0).astype(np.int16)
    diff = np.abs(out - arr.astype(np.int16)).mean(axis=(1, 2))
    assert diff[:8].mean() < diff[56:72].mean()
```
- [ ] **Step 2: Run test to verify it fails**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py::test_warp_rise_edge_fade -q -p no:cacheprovider --no-cov`
Expected: FAIL (sin fade, el borde se mueve tanto o más que el centro).
- [ ] **Step 3: Implement fade** en la rama `rise>0`: multiplicador `m = smoothstep(0, 0.08, yy/(h-1)) * smoothstep(0, 0.08, 1-yy/(h-1))` (smoothstep `t*t*(3-2t)` clamp 0..1) aplicado a `dx, dy` tras combinar lento+rápido. Puro numpy, sin loops.
- [ ] **Step 4: Docs + puerta final**

Docs: MANUAL fila LIQUID (`Rise 0-1 lava calma de dos velocidades`); CHANGELOG entrada v2.17 (warp calmado a petición del dueño: quíntico+bilineal, dos velocidades, lattice tileable anti-tearing, fade de bordes; `Rise=0` intacto).
Puerta: `$env:QT_QPA_PLATFORM='offscreen'`; `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` (todo PASS), `tools/fuzz_presets.py --cases 120 --seed 7` (`120 ok`), `flake8 --max-line-length=120 app tests tools` (vacío).
- [ ] **Step 5: Commit + push**

```bash
git add app/liquid_warp.py tests/test_liquid_warp.py MANUAL.md CHANGELOG.md
git commit -m "feat(liquids/warp): fade de bordes en Rise + docs"
git push origin feat/liquids
```
