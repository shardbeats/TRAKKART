# Lava-vía-warp (Rise) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Revertir el motor E4 `liquid_lava` y darle a `liquid_warp` un parámetro `Rise` que produce lava como deformación ascendente.

**Architecture:** `liquid_warp` gana `rise: float = 0.0`; con `rise==0` ejecuta el código legacy tal cual (byte-idéntico). Con `rise>0` atenúa dx, amplifica dy y hace scroll vertical con wrap de 1 vuelta por loop. Receta: `pre_warp_rise` (meta key `warp_rise`) sustituye a `pre_lava`/`lava_seed`/`lava_random` en preset, pipeline, UI y tests.

**Tech Stack:** Python, numpy, Pillow, PySide6 (solo UI), pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-01-liquids-lava-warp-design.md`

## Global Constraints
- Offline, determinista, Pillow+numpy (+image-ffmpeg solo donde vídeo ya lo usa); batch stills-only.
- Motores sin imports `app.*`; `0 = off`; seeded; loop-perfect; still = pico (`progress=None` → frac 0.25); envolvente/juntas existentes intactas.
- Rama `feat/liquids`; venv `C:\venvs\dev`; pytest con `-p no:cacheprovider --no-cov`; UI tests con `$env:QT_QPA_PLATFORM='offscreen'`; flake8 `--max-line-length=120` limpio.
- Docs/commits en español; `git add` explícito por fichero, nunca `git add -A` (el worktree trae cambios ajenos sin commitear: `M app/liquid_mix.py` + docs motor aparcado).
- Sin páginas web nuevas; sin tablas kernel nuevas; nada a `requirements.txt` sin GO.

## Review Focus
- `rise=0` en cualquier superficie (motor, still, GIF, clip) debe ser byte-idéntico al warp legacy → pines en Task 1 (motor) + Task 3 (pipeline).
- Scroll vertical con wrap nunca debe envolver píxeles de imagen (solo se rola el campo baked) ni crashear en no-cuadradas → pines Task 1 (no-cuadrada + clamp).
- Presets viejos / exports con claves `lava` deben cargar con defaults sin romper → pines Task 2 (key-less + fuzzer).
- `warp_random` en still sigue seeded/reproducible con rise activo → pin Task 2/3 vía tabla compartida sin entrada lava.
- Frame a tamaño documento completo debe seguir CPU-razonable (vectorizado, sin loops Python por píxel) → inspección + suite existente; sin pin de tiempo nuevo.

---

### Task 1: `Rise` en el motor `liquid_warp`

**Files:**
- Modify: `app/liquid_warp.py`
- Test: `tests/test_liquid_warp.py`

**Interfaces:**
- Consumes: `_warp_field(h, w, scale, seed) -> (dx, dy)` (existe, con caché); `FIELD_B_XOR` (existe).
- Produces: `liquid_warp(arr, amount_px, scale, seed, progress, rise=0.0) -> np.ndarray` — `rise` float 0.0–1.0, default 0.0; con `rise==0` el cuerpo ejecuta el camino legacy exacto (mismo orden de ops).

- [ ] **Step 1: Write the failing tests** en `tests/test_liquid_warp.py` (añadir al final):
```python
def test_warp_rise_zero_is_legacy():
    arr = _img()
    for f in (None, 0.1, 0.25, 0.4):
        a = liquid_warp(arr, 12.0, 2.0, 0x51A7, f)
        b = liquid_warp(arr, 12.0, 2.0, 0x51A7, f, rise=0.0)
        assert a.tobytes() == b.tobytes()

def test_warp_rise_changes_output():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, None, rise=1.0)
    assert a.tobytes() != b.tobytes()

def test_warp_rise_loop():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 1.0, rise=1.0)
    assert a.tobytes() == b.tobytes()

def test_warp_rise_none_is_peak():
    arr = _img()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None, rise=0.7)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.25, rise=0.7)
    assert a.tobytes() == b.tobytes()
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (TypeError: unexpected keyword `rise`).
- [ ] **Step 3: Implement `rise` in `app/liquid_warp.py`**

Firma: `def liquid_warp(arr, amount_px, scale, seed, progress, rise: float = 0.0)`. Reglas: `rise = max(0.0, min(1.0, float(rise or 0.0)))`; si `rise == 0.0`, camino legacy sin tocar (mismo orden de ops que hoy). Si `rise > 0`: tras el blend A↔B existente, `dx *= (1.0 - 0.7 * rise)`, `dy *= (1.0 + 1.5 * rise)`, y rolar ambos campos con `np.roll(campo, -round(frac * h), axis=0)` (frac ya normalizado; still usa 0.25). El resto (amp `sin`, joints `amp==0 → identidad`, clamp de bordes, nearest) intacto. Actualizar docstring (1 línea rise).
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py tests/test_liquid_fields.py -q -p no:cacheprovider --no-cov`
Expected: PASS. Más: `flake8 --max-line-length=120 app/liquid_warp.py tests/test_liquid_warp.py` limpio.
- [ ] **Step 5: Commit**

```bash
git add app/liquid_warp.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): parametro Rise (deformacion ascendente, 0 = legacy)"
```

### Task 2: Receta `pre_warp_rise` en preset + revert receta lava

**Files:**
- Modify: `app/presets.py` (schema `_Field`, dataclass, `meta()`, `preset_from_metadata`)
- Modify: `app/liquid_fields.py` (quitar entrada lava de `LIQUID_RANDOM_SEEDS`)
- Test: `tests/test_liquid_warp.py` (roundtrip), `tools/fuzz_presets.py` (validación existente)

**Interfaces:**
- Consumes: nada de Task 1.
- Produces: attr `Preset.pre_warp_rise: float = 0.0`, meta key `warp_rise`; claves `lava`/`lava_seed` desaparecen de `meta()` y del loader (dicts viejos con `lava` cargan defaults).

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_warp.py`):
```python
def test_warp_rise_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_rise=0.7)
    assert Preset.from_dict(p.to_dict()).pre_warp_rise == 0.7
    assert preset_from_metadata({"params": p.meta()}).pre_warp_rise == 0.7
    old = Preset.from_dict({"name": "o", "method": "bayer4",
                            "pre_lava": 0.8, "lava_seed": 41})
    assert (old.pre_warp, old.pre_warp_rise) == (0.0, 0.0)
    old2 = preset_from_metadata({"params": {"liquids": {"warp": 5.0, "lava": 0.8}}})
    assert (old2.pre_warp, old2.pre_warp_rise) == (5.0, 0.0)
```
- [ ] **Step 2: Run test to verify it fails**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py::test_warp_rise_preset_roundtrip_and_keyless -q -p no:cacheprovider --no-cov`
Expected: FAIL (TypeError: unexpected kwarg `pre_warp_rise`).
- [ ] **Step 3: Implement en `app/presets.py` + `app/liquid_fields.py`**

En `presets.py`: añadir `_Field("pre_warp_rise", "float", ("range", 0.0, 1.0))` tras `warp_random`; dataclass `pre_warp_rise: float = 0.0`; en `meta()["liquids"]` añadir `"warp_rise": float(self.pre_warp_rise)` y borrar las 2 líneas `lava`/`lava_seed`; en el dict-comprehension de randoms cambiar `("warp","goo","caustic","lava")` → `("warp","goo","caustic")`; en `preset_from_metadata` añadir `"pre_warp_rise": _get(liquids, "warp_rise", 0.0)` y borrar las 2 líneas `pre_lava`/`lava_seed`. En `liquid_fields.py`: quitar `("lava_random", "lava_seed"),` de `LIQUID_RANDOM_SEEDS`.
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py tests/test_presets.py tests/test_liquid_mix.py -q -p no:cacheprovider --no-cov` + `C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 20 --seed 7`
Expected: PASS + `fuzz: 20 ok`. Más flake8 limpio en los ficheros tocados.
- [ ] **Step 5: Commit**

```bash
git add app/presets.py app/liquid_fields.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): receta pre_warp_rise, fuera receta lava"
```

### Task 3: Pipeline — pasar `rise` al hook warp + borrar bloque lava

**Files:**
- Modify: `app/pipeline.py` (`RenderSpec` attrs, `from_preset`, `meta()`, hooks)
- Test: `tests/test_liquid_warp.py` (pines de pipeline)

**Interfaces:**
- Consumes: `liquid_warp(..., rise)` de Task 1; `Preset.pre_warp_rise` de Task 2.
- Produces: `RenderSpec.pre_warp_rise`; hook warp pasa `rise=`; bloque `pre_lava` eliminado; `RenderSpec.meta()["liquids"]` lleva `warp_rise`, sin `lava`.

- [ ] **Step 1: Write the failing tests** (añadir a `tests/test_liquid_warp.py`):
```python
def test_warp_rise_zero_hook_is_legacy():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b", pre_warp=12.0)))
    same = render_spec(img, RenderSpec.from_preset(Preset(name="b", pre_warp=12.0, pre_warp_rise=0.0)))
    assert same.tobytes() == base.tobytes()

def test_warp_rise_joint_is_clean():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    joint = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0), liquid_progress=0.0, liquid_env=0.0))
    assert joint.tobytes() == clean.tobytes()
    mid = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0), liquid_progress=0.25, liquid_env=1.0))
    assert mid.tobytes() != clean.tobytes()

def test_warp_rise_spec_meta_keeps_recipe():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    m = RenderSpec.from_preset(Preset(name="x", pre_warp=12.0, pre_warp_rise=0.7)).meta()
    assert m["liquids"]["warp_rise"] == 0.7
    assert "lava" not in m["liquids"] and "lava_seed" not in m["liquids"]
```
- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov -k "rise_zero_hook or rise_joint or rise_spec_meta"`
Expected: FAIL (TypeError en `Preset(...)` por `pre_warp_rise` si Task 2 pendiente, o KeyError/hook sin rise en caso contrario).
- [ ] **Step 3: Implement en `app/pipeline.py`**

Attrs: añadir `pre_warp_rise: float = 0.0` tras `warp_seed`; borrar `pre_lava`/`lava_seed`. `from_preset`: añadir `pre_warp_rise=float(getattr(preset, "pre_warp_rise", 0.0) or 0.0)` y borrar las 2 líneas lava. Hook warp: añadir `rise=float(getattr(s, "pre_warp_rise", 0.0) or 0.0)` a la llamada `liquid_warp`. Borrar el bloque `if pre_lava ...` entero. `meta()["liquids"]`: añadir `"warp_rise"` y borrar las 2 líneas `lava`/`lava_seed`. GPU (`app/gpu.py`): sin cambios (el fallback ya cubre `pre_warp > 0`; rise viaja con warp).
- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py tests/test_liquid_mix.py tests/test_liquid_goo.py -q -p no:cacheprovider --no-cov`
Expected: PASS + flake8 limpio.
- [ ] **Step 5: Commit**

```bash
git add app/pipeline.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): hook Rise en cadena, fuera bloque lava"
```

### Task 4: UI — slider Rise en Warp + fuera sección Lava

**Files:**
- Modify: `app/ui/panels/liquid.py` (añadir slider Rise bajo Scale; borrar sección Lava)
- Modify: `app/ui/params_controller.py` (BINDINGS: añadir `pre_warp_rise`, borrar 3 filas lava)
- Test: `tests/test_liquid_warp.py` (widgets)

**Interfaces:**
- Consumes: `Preset.pre_warp_rise` (Task 2).
- Produces: widgets `sld_warp_rise`; `current_params().pre_warp_rise` en 0.0–1.0.

- [ ] **Step 1: Write the failing test** (añadir a `tests/test_liquid_warp.py`):
```python
def test_warp_rise_widgets_drive_params(window):
    window.sld_warp_rise.setValue(70)
    assert window.current_params().pre_warp_rise == 0.7
```
- [ ] **Step 2: Run test to verify it fails**

Run con `$env:QT_QPA_PLATFORM='offscreen'`: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py::test_warp_rise_widgets_drive_params -q -p no:cacheprovider --no-cov`
Expected: FAIL (AttributeError: `sld_warp_rise`).
- [ ] **Step 3: Implement UI + BINDINGS**

En `liquid.py`: bajo el slider Scale de Warp añadir `win.sld_warp_rise, _ = labeled_slider(win, g, "Rise:", 0, 100, 0, "Upward lava drift 0-1.0 (0 = classic marble)", div=100.0, unit="×")`; borrar el bloque `hlab("Lava...")` + `sld_lava` + `seed_row lava` + `random_checkbox lava` (4 widgets). En `params_controller.py`: añadir `("pre_warp_rise",) + _slider("sld_warp_rise", 100.0),` tras la fila `pre_warp_scale`; borrar las 3 filas lava.
- [ ] **Step 4: Run tests to verify they pass**

Run (offscreen): `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid_warp.py -q -p no:cacheprovider --no-cov`
Expected: PASS + flake8 limpio en ambos ficheros UI.
- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/liquid.py app/ui/params_controller.py tests/test_liquid_warp.py
git commit -m "feat(liquids/warp): slider Rise en Warp, fuera seccion Lava"
```

### Task 5: Revert E4 + docs + puerta final

**Files:**
- Delete: `app/liquid_lava.py`, `tests/test_liquid_lava.py`
- Modify: `tests/test_liquid_mix.py` (quitar caso `lava_random` del test unificado en bucle)
- Modify: `MANUAL.md`, `CHANGELOG.md`
- Test: suite completa + `tools/fuzz_presets.py --cases 120` + flake8

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces: cero rastros `lava` en `app/` + `tests/` (grep vacío salvo CHANGELOG histórico); docs ES actualizadas.

- [ ] **Step 1: Borrar y ajustar** — `git rm app/liquid_lava.py tests/test_liquid_lava.py`; en `tests/test_liquid_mix.py` quitar la tupla `("lava_random", {"pre_lava": 0.8})` del test unificado; grep de verificación: `lava` solo en CHANGELOG/diseños históricos.
- [ ] **Step 2: Docs** — MANUAL.md: fila LIQUID, Warp pasa a `Warp (domain-warp px + Scale + Seed + Rise 0-1 lava ascendente + Full-random opt-in)` y se elimina mención Lava. CHANGELOG.md: entrada v2.17 (revert E4 por duplicar Goo a petición del dueño; lava ahora es `Rise` de warp, deformación sin brillo).
- [ ] **Step 3: Puerta final** — `$env:QT_QPA_PLATFORM='offscreen'`; `pytest tests -m "not slow" -n auto -p no:cacheprovider --no-cov` (esperado: todo PASS), `tools/fuzz_presets.py --cases 120 --seed 7` (esperado: `120 ok`), `flake8 --max-line-length=120 app tests tools` (esperado: vacío).
- [ ] **Step 4: Commit + push**

```bash
git add tests/test_liquid_mix.py MANUAL.md CHANGELOG.md
git commit -m "feat(liquids/warp): revert E4 lava + docs (lava = Rise de warp)"
git push origin feat/liquids
```
