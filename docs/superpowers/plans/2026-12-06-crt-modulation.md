# CRT modulation (entrega 1: modo `mod` + blend Color) — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Agregar un modo de animación `mod` que solo mueve el `threshold` del dither y un blend Color opcional (croma de la fuente sobre la luma del dither), con defaults que no cambian ningún byte existente.

**Architecture:** `mod` vive entero en `app/anim/frames.py` (rama no-partícula de `iter_plain_frames`) y consume `Preset.mod_step`; no entra a `RenderSpec` ni al pipeline. `color_blend` es un campo de `RenderSpec` leído al final de `render_base` (después de `replace_color`) por una función pura nueva en `app/fx.py`; GPU cae a CPU cuando está encendido. Preset, schema, metadata y UI se cablean por las tablas existentes (`FIELDS`, `BINDINGS`, `meta_dict`/`preset_from_metadata`).

**Tech Stack:** Python 3, Pillow, numpy, pytest, PySide6 (UI), dataclasses. Sin dependencias nuevas.

**Spec:** `docs/superpowers/specs/2026-12-06-crt-modulation-design.md` (aprobado).

## Global Constraints

- Offline, CPU, cero dependencias nuevas (numpy/Pillow/numba ya están).
- Código y docstrings en inglés; documentación, CHANGELOG y mensajes de commit en español.
- Defaults apagados: `mod_step=6.0` no afecta a ningún modo existente; `color_blend=0.0` devuelve el frame intacto (fast path, sin numpy).
- No tocar morpho, warp, goo, caustic, orden LIQUID, `tests/reference_hashes.json` ni los goldens de tinta.
- No subir `SCHEMA_VERSION` ni `FORMAT_VERSION`.
- Gate antes de cada commit: `pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` con EXIT 0; al cerrar la entrega: `python tools/fuzz_presets.py --cases 120 --seed 7` y `flake8 --max-line-length=120`.
- `Preset.__dataclass_fields__` debe seguir igual a `FIELDS`; todo campo de `RenderSpec` debe estar en `SCALE_POLICY` o `NON_SIZE_FIELDS`; todo campo que lea `render_base` debe estar en `BASE_FIELDS`.
- Python del proyecto: `C:\venvs\dev\Scripts\python.exe`. Tests Qt con `$env:QT_QPA_PLATFORM="offscreen"`.
- No se toca `docs/animations/README.md`: documenta el skill de animación frontend, no los modos GIF de TRAKKART.

## Review Focus

1. **Preset con drift/liquid/grain + `mod`.** El usuario espera que solo cambie el dither; si `_one` reutiliza la rama genérica, el líquido se mueve y el grano brilla. Test en Task 2 (`test_mod_freezes_drift_liquid_and_grain`).
2. **`threshold` en los bordes.** `base=1`, `mod_step=64`, `motion_amount=3` debe clampear a 0/255 y repetir frames sin excepción. Test en Task 2 (`test_mod_threshold_clamps`).
3. **`n=2` y `n=64`.** El span de la rampa no puede dividir por cero ni salirse del rango de frames. Test en Task 2 (`test_mod_ramp_two_frames`, `test_mod_ramp_last_frame`).
4. **Fuente no RGB o de otro tamaño en el blend.** `apply_color_blend` debe convertir a RGB y redimensionar sin crash. Test en Task 3 (`test_color_blend_accepts_l_and_mismatched_source`).
5. **`_metadata.json` viejo sin las claves nuevas.** Debe cargar con defaults, no reventar. Test en Task 4 (`test_metadata_without_new_keys_uses_defaults`).

---

### Task 1: Campos de preset y schema (`mod_step`, `color_blend`)

**Files:**
- Modify: `app/preset_model.py` (final de la dataclass, después de `chaos_seed`)
- Modify: `app/preset_schema.py` (`FIELDS`, junto a los campos de animación/grade)
- Test: `tests/test_crt_mod.py` (crear)

**Interfaces:**
- Consumes: `Preset`, `FIELDS`, `SCHEMA_VERSION = 3` existentes.
- Produces: `Preset.mod_step: float = 6.0`, `Preset.color_blend: float = 0.0`; entradas `FIELDS` con rangos 0–64 y 0–100.

- [ ] **Step 1: Escribir los tests que fallan**

```python
# tests/test_crt_mod.py
"""Delivery 1: `mod` animation mode + Color blend (2026-12-06)."""

from app.presets import Preset


def test_new_fields_roundtrip_through_dict():
    p = Preset(name="crt", mod_step=12.0, color_blend=42.0)
    back = Preset.from_dict(p.to_dict())
    assert back.mod_step == 12.0
    assert back.color_blend == 42.0


def test_new_fields_default_off_for_legacy_dicts():
    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    assert p.mod_step == 6.0
    assert p.color_blend == 0.0


def test_new_fields_validate_inside_schema_ranges():
    Preset(name="a", mod_step=0.0, color_blend=0.0).validate()
    Preset(name="b", mod_step=64.0, color_blend=100.0).validate()
    try:
        Preset(name="c", mod_step=65.0).validate()
    except ValueError:
        pass
    else:
        raise AssertionError("mod_step > 64 must fail validate()")
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py -q -p no:cacheprovider --no-cov`
Expected: FAIL con `TypeError: Preset.__init__() got an unexpected keyword argument 'mod_step'`.

- [ ] **Step 3: Agregar los campos**

En `app/preset_model.py`, al final de la dataclass (después de `chaos_seed`):

```python
    # -- v2.20 CRT modulation + Color blend --
    mod_step: float = 6.0  # gif `mod` mode: total threshold travel 0-64
    color_blend: float = 0.0  # 0-100: source chroma over dither luma
```

En `app/preset_schema.py`, después de `_Field("motion_amount", ...)`:

```python
    _Field("mod_step", "float", ("range", 0.0, 64.0)),
    _Field("color_blend", "float", ("range", 0.0, 100.0)),
```

No tocar `SCHEMA_VERSION`.

- [ ] **Step 4: Correr y verificar que pasa**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py tests/test_presets.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/preset_model.py app/preset_schema.py tests/test_crt_mod.py
git commit -m "feat(preset): agrega mod_step y color_blend (defaults apagados)"
```

---

### Task 2: Modo de animación `mod`

**Files:**
- Modify: `app/anim/limits.py:9` (`GIF_MODES`)
- Modify: `app/anim/frames.py` (`GIF_MODE_INFO`, helper puro, `iter_plain_frames`)
- Modify: `tests/test_gif.py:283` (set exacto de modos)
- Test: `tests/test_crt_mod.py`

**Interfaces:**
- Consumes: `Preset.mod_step`, `Preset.motion_amount`, `Preset.threshold` (Task 1).
- Produces: `mod_threshold(base: float, step: float, amount: float, i: int, n: int) -> float`; `"mod"` en `GIF_MODES` y en `GIF_MODE_INFO`.

- [ ] **Step 1: Escribir los tests que fallan**

Agregar a `tests/test_crt_mod.py`:

```python
import hashlib

import numpy as np
from PIL import Image

from app.anim.frames import GIF_MODE_INFO, mod_threshold
from app.gif import GIF_MODES, gif_frames, mode_desc, mode_label


def _img(size: int = 64) -> Image.Image:
    rng = np.random.default_rng(7)
    return Image.fromarray(rng.integers(0, 256, (size, size, 3), dtype=np.uint8))


def _preset(**over) -> Preset:
    base = dict(name="mod", method="bayer4", palette="SLIME", pixel_size=2,
                gif_size=64, threshold=128)
    base.update(over)
    return Preset(**base)


def _hashes(frames) -> list[str]:
    return [hashlib.sha256(f.convert("RGB").tobytes()).hexdigest() for f in frames]


def test_mod_is_registered():
    assert "mod" in GIF_MODES
    assert mode_label("mod") == "CRT modulation"
    assert "knob" in mode_desc("mod").lower() or "threshold" in mode_desc("mod").lower()
    assert set(GIF_MODE_INFO) == set(GIF_MODES)


def test_mod_threshold_ramp_is_linear():
    assert [mod_threshold(100, 2, 1.0, i, 3) for i in range(3)] == [100.0, 101.0, 102.0]


def test_mod_threshold_clamps():
    assert mod_threshold(1.0, 64, 3.0, 0, 64) == 1.0
    assert mod_threshold(254.0, 64, 3.0, 63, 64) == 255.0


def test_mod_ramp_two_frames():
    assert mod_threshold(128, 6, 1.0, 0, 2) == 128.0
    assert mod_threshold(128, 6, 1.0, 1, 2) == 134.0


def test_mod_ramp_last_frame():
    assert mod_threshold(0, 64, 3.0, 63, 64) == 192.0


def test_mod_motion_zero_freezes():
    frames = gif_frames(_img(), _preset(motion_amount=0.0), frames=4, mode="mod")
    assert len(set(_hashes(frames))) == 1


def test_mod_step_zero_freezes():
    frames = gif_frames(_img(), _preset(mod_step=0.0), frames=4, mode="mod")
    assert len(set(_hashes(frames))) == 1


def test_mod_freezes_drift_liquid_and_grain():
    p = _preset(mod_step=0.0, grain=20.0, drift_pattern="snow",
                drift_amount=30.0, pre_warp=5.0)
    frames = gif_frames(_img(), p, frames=4, mode="mod")
    assert len(set(_hashes(frames))) == 1
    moving = gif_frames(_img(), _preset(mod_step=8.0, grain=20.0,
                                        drift_pattern="snow", drift_amount=30.0,
                                        pre_warp=5.0), frames=4, mode="mod")
    assert len(set(_hashes(moving))) > 1


def test_mod_is_deterministic():
    a = _hashes(gif_frames(_img(), _preset(mod_step=6.0), frames=4, mode="mod"))
    b = _hashes(gif_frames(_img(), _preset(mod_step=6.0), frames=4, mode="mod"))
    assert a == b
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py -q -p no:cacheprovider --no-cov`
Expected: FAIL en importación (`mod_threshold`) y en `"mod" in GIF_MODES`.

- [ ] **Step 3: Implementar**

`app/anim/limits.py` línea 9:

```python
GIF_MODES = ("phase", "hue", "both", "glitch", "mix", "crt", "dissolve", "morph", "mod")
```

`app/anim/frames.py`, en `GIF_MODE_INFO` al final:

```python
    "mod": ("CRT modulation",
            "One dither knob steps across the clip; everything else holds still. "
            "Pair it with glow and a Color tint."),
```

Helper puro (arriba de `iter_plain_frames`):

```python
def mod_threshold(base: float, step: float, amount: float, i: int, n: int) -> float:
    """Frame `i` of a `mod` clip: total `step` travel across n frames, clamped."""
    span = max(1, int(n) - 1)
    delta = float(step) * float(amount) * (float(i) / float(span))
    return min(255.0, max(0.0, float(base) + delta))
```

En `iter_plain_frames`:

1. Después de `want_crt`, agregar `want_mod = mode == "mod"`.
2. Antes del loop de frames: `base_mod_step = float(getattr(preset, "mod_step", 6.0) or 0.0)`.
3. En `_one(i)`, el bloque de envelope (`if _env_on:`) debe respetar `mod` primero:

```python
        if want_mod:
            amt = base_amt
            drift_amt = base_drift_amt
            grain_base = float(base_grain or 0.0)
        elif _env_on:
            ...
```

4. Después de asignar `kwargs["drift_amount"]`, envolver todo lo que varía por frame:

```python
        if want_mod:
            kwargs["threshold"] = mod_threshold(
                float(preset.threshold), base_mod_step, amt, i, n)
            kwargs["drift_progress"] = None
            kwargs["liquid_progress"] = None
            kwargs["liquid_env"] = None
        else:
            kwargs["drift_progress"] = float(i) / float(n)
            kwargs["liquid_progress"] = _liquid_frac(...)
            for _flag, _seed_attr in _rand_flags:
                ...
            if _hold_s <= 0.0:
                kwargs["liquid_env"] = 1.0
            else:
                ...
```

5. En la cola de efectos (donde hoy se aplica `grain`/`dust` con `sin(t)`), antes de `if mode == "mix":`:

```python
        if want_mod:
            if base_grain > 0 and amt > 0:
                frame = _grain_fn(frame, amount=float(base_grain) * amt,
                                  seed=grain_seed_v)
            if base_dust > 0 and amt > 0:
                frame = _dust_fn(frame, amount=float(base_dust) * amt,
                                 seed=dust_seed_v)
            return frame
```

Decisión registrada: `mod` mantiene el grano/polvo del preset **estático** (misma cantidad y semilla en todos los frames, sin `sin(t)`); no los elimina. Así el frame sigue luciendo el preset y, con `mod_step=0`, todos los frames son idénticos. `mod` también ignora `envelopes` (usa `base_amt`): una envolvente movería `motion_amount` por frame y rompería el contrato "solo cambia el threshold".

Golden local (spec §4). Una vez implementado, capturar el hash y dejarlo pinneado en el mismo archivo:

```powershell
& 'C:\venvs\dev\Scripts\python.exe' -c "import hashlib; from tests.test_crt_mod import _img, _preset; from app.gif import gif_frames; f=gif_frames(_img(), _preset(), frames=3, mode='mod')[0]; print(hashlib.sha256(f.convert('RGB').tobytes()).hexdigest())"
```

Agregar al test (con el valor impreso en `MOD_GOLDEN`; no va a `tests/reference_hashes.json`):

```python
MOD_GOLDEN = "<hash impreso>"


def test_mod_golden_small():
    frames = gif_frames(_img(), _preset(), frames=3, mode="mod")
    assert _hashes(frames)[0] == MOD_GOLDEN
```

Actualizar el pin exacto en `tests/test_gif.py:283`:

```python
    assert set(GIF_MODES) == {"phase", "hue", "both", "glitch", "mix", "crt",
                              "dissolve", "morph", "mod"}
```

- [ ] **Step 4: Correr y verificar que pasa**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py tests/test_gif.py tests/test_motion.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/anim/limits.py app/anim/frames.py tests/test_gif.py tests/test_crt_mod.py
git commit -m "feat(anim): agrega el modo mod (modulación de threshold por frame)"
```

---

### Task 3: Blend Color (`color_blend`)

**Files:**
- Modify: `app/fx.py` (nueva función pura)
- Modify: `app/pipeline.py` (`RenderSpec`, `from_preset`, `BASE_FIELDS`, `render_base`)
- Modify: `app/services/render_service.py` (`NON_SIZE_FIELDS`)
- Modify: `app/gpu.py` (`supports`)
- Modify: `tests/test_gpu_parity.py`
- Test: `tests/test_crt_mod.py`

**Interfaces:**
- Consumes: `Preset.color_blend` (Task 1); `canvas` y `dithered` dentro de `render_base`.
- Produces: `apply_color_blend(base: Image.Image, source: Image.Image, opacity: float) -> Image.Image`; `RenderSpec.color_blend: float = 0.0`; `"color_blend"` en `BASE_FIELDS` y `NON_SIZE_FIELDS`; `gpu.supports(...)` falso con blend > 0.

- [ ] **Step 1: Escribir los tests que fallan**

Agregar a `tests/test_crt_mod.py`:

```python
from app.fx import apply_color_blend
from app.pipeline import BASE_FIELDS, RenderSpec, render
from app.services.render_service import NON_SIZE_FIELDS


def _luma(arr: np.ndarray) -> np.ndarray:
    a = arr.astype(np.float32)
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def test_color_blend_zero_is_identity():
    base = _img()
    src = Image.new("RGB", base.size, (255, 0, 0))
    assert apply_color_blend(base, src, 0.0) is base
    assert render(base, method="bayer4", palette_name="SLIME", color_blend=0.0).tobytes() == \
        render(base, method="bayer4", palette_name="SLIME").tobytes()


def test_color_blend_preserves_luma():
    # Mid gray base + source whose offsets stay inside 0-255 (no clip):
    # the Rec.601 luma of the output must equal the base luma.
    base = Image.new("RGB", (32, 32), (100, 100, 100))
    src = Image.new("RGB", (32, 32), (180, 20, 60))
    out = apply_color_blend(base, src, 100.0)
    assert np.max(np.abs(_luma(np.asarray(out)) - _luma(np.asarray(base)))) <= 1.0


def test_color_blend_gray_source_keeps_gray_base():
    base = Image.new("RGB", (32, 32), (128, 128, 128))
    src = Image.new("RGB", (32, 32), (90, 90, 90))
    out = apply_color_blend(base, src, 100.0)
    assert np.asarray(out).tolist() == np.asarray(base).tolist()


def test_color_blend_half_mixes_exactly():
    base = Image.new("RGB", (1, 1), (100, 150, 200))
    src = Image.new("RGB", (1, 1), (255, 0, 0))
    out = np.asarray(apply_color_blend(base, src, 50.0)).astype(int)[0, 0]
    yb = 0.299 * 100 + 0.587 * 150 + 0.114 * 200
    ys = 0.299 * 255
    tinted = np.clip(np.array([yb, yb, yb]) + np.array([255 - ys, -ys, -ys]), 0, 255)
    expected = np.clip(np.array([100, 150, 200]) * 0.5 + tinted * 0.5, 0, 255)
    assert np.max(np.abs(out - expected)) <= 1.5


def test_color_blend_accepts_l_and_mismatched_source():
    base = _img(32)
    src = Image.new("L", (16, 16), 128)
    out = apply_color_blend(base, src, 100.0)
    assert out.size == base.size and out.mode == "RGB"


def test_color_blend_plumbing():
    assert "color_blend" in BASE_FIELDS
    assert "color_blend" in NON_SIZE_FIELDS
    spec = RenderSpec.from_preset(Preset(name="x", color_blend=25.0))
    assert spec.color_blend == 25.0
```

En `tests/test_gpu_parity.py::test_supports_gate_needs_no_gl`, agregar:

```python
    assert gpu.supports(_kwargs("bayer8", color_blend=50.0)) is False
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py tests/test_gpu_parity.py::test_supports_gate_needs_no_gl -q -p no:cacheprovider --no-cov`
Expected: FAIL (`apply_color_blend` no existe; `color_blend` no está en `RenderSpec`).

- [ ] **Step 3: Implementar**

`app/fx.py` (después de `replace_white`):

```python
def apply_color_blend(base: Image.Image, source: Image.Image,
                      opacity: float) -> Image.Image:
    """Photoshop Color blend: source chroma + base (dither) luma.

    Rec.601 luma, float32 numpy. opacity is 0-100; 0 returns `base`
    untouched (fast path, no numpy). `source` is converted to RGB and
    resized only when its size differs.
    """
    try:
        op = max(0.0, min(100.0, float(opacity))) / 100.0
    except (TypeError, ValueError):
        return base
    if op <= 0.0:
        return base
    b = np.asarray(base.convert("RGB"), dtype=np.float32)
    s = source.convert("RGB")
    if s.size != base.size:
        s = s.resize(base.size, Image.BILINEAR)
    s = np.asarray(s, dtype=np.float32)
    yb = b[..., 0] * 0.299 + b[..., 1] * 0.587 + b[..., 2] * 0.114
    ys = s[..., 0] * 0.299 + s[..., 1] * 0.587 + s[..., 2] * 0.114
    tinted = np.clip(yb[..., None] + (s - ys[..., None]), 0.0, 255.0)
    out = b * (1.0 - op) + tinted * op
    return Image.fromarray(np.clip(out, 0.0, 255.0).astype(np.uint8))
```

`app/pipeline.py`:

- Importar `apply_color_blend` en el bloque `from app.fx import (...)`.
- En `RenderSpec`, después de `glow_threshold: int = 0`:

```python
    color_blend: float = 0.0
```

- En `RenderSpec.from_preset`, antes del cierre del constructor:

```python
            color_blend=float(getattr(preset, "color_blend", 0.0) or 0.0),
```

- En `BASE_FIELDS`, después de `"glow_threshold"` no está listado (los grade van en línea 516); agregar `"color_blend"` a la tupla, por ejemplo al final de la línea de grade:

```python
    "duotone_dark", "duotone_light", "duotone_mid", "posterize", "color_blend",
```

- Al final de `render_base`, después de `replace_color`:

```python
    if float(getattr(s, "color_blend", 0.0) or 0.0) > 0:
        dithered = apply_color_blend(dithered, canvas, float(s.color_blend))
    return dithered
```

`app/services/render_service.py`, en `NON_SIZE_FIELDS` junto a los porcentajes de grade:

```python
    "color_blend",      # source-chroma tint percent (0-100)
```

Decisión registrada sobre la fuente: se usa el `canvas` tal como entra al dither (después de pre/grade), **no** una copia con `Adjust` aplicado. Evita duplicar el ajuste por frame y sigue la letra del spec ("la fuente es el canvas pre-dither"). Consecuencia: los sliders de Adjust (brightness/contrast/saturation) no tiñen; el croma viene del encuadre y de los efectos previos (pre-hue, duotone, etc.). Si más adelante se quiere que Adjust también tiña, se cambia la llamada a `apply_color_blend(dithered, apply_adjust(canvas, s.adjust), ...)` en una tarea aparte.

`app/gpu.py::supports`, junto al gate de pre-efectos:

```python
    if float(_get(p, "color_blend", 0.0) or 0.0) > 0:
        return False  # Color blend is CPU-only (preview parity)
```

- [ ] **Step 4: Correr y verificar que pasa**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py tests/test_preview.py tests/test_gpu_parity.py -q -p no:cacheprovider --no-cov`
Expected: PASS (los tests GL se skipean sin contexto; el gate de `supports` corre igual).

- [ ] **Step 5: Commit**

```bash
git add app/fx.py app/pipeline.py app/services/render_service.py app/gpu.py tests/test_gpu_parity.py tests/test_crt_mod.py
git commit -m "feat(color): blend Color (croma de la fuente sobre la luma del dither)"
```

---

### Task 4: Metadata y UI

**Files:**
- Modify: `app/pipeline.py` (`meta_dict`)
- Modify: `app/preset_model.py` (`Preset.meta`)
- Modify: `app/preset_store.py` (`preset_from_metadata`)
- Modify: `app/ui/panels/animate.py` (slider `Mod step`)
- Modify: `app/ui/panels/grade.py` (slider `Color blend`)
- Modify: `app/ui/params_build.py` (`BINDINGS`)
- Modify: `app/ui/morph_chain.py` (`sync_anim_ui`)
- Modify: `tests/test_ux.py`
- Modify: `tests/test_ui_render.py`
- Test: `tests/test_crt_mod.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: `meta()["gif"]["mod_step"]`, `meta()["grade"]["color_blend"]`; widgets `win.sld_mod_step`, `win.lbl_mod_step`, `win.lbl_mod_step_value`, `win.sld_color_blend`; filas `("mod_step", ...)` y `("color_blend", ...)` en `BINDINGS`.

- [ ] **Step 1: Escribir los tests que fallan**

Agregar a `tests/test_crt_mod.py`:

```python
from app.presets import preset_from_metadata


def test_metadata_roundtrip_keeps_new_fields():
    p = Preset(name="meta", mod_step=9.0, color_blend=55.0)
    q = preset_from_metadata({"params": p.meta()})
    assert q.mod_step == 9.0
    assert q.color_blend == 55.0


def test_metadata_without_new_keys_uses_defaults():
    q = preset_from_metadata({"params": {"method": "bayer4", "palette": "SLIME"}})
    assert q.mod_step == 6.0
    assert q.color_blend == 0.0
```

En `tests/test_ux.py`:

```python
def test_mod_mode_shows_step_slider(window):
    modes = [window.cmb_video_mode.itemText(i)
             for i in range(window.cmb_video_mode.count())]
    assert "mod" in modes
    window.cmb_video_mode.setCurrentText("mod")
    window._sync_anim_ui()
    assert not window.sld_mod_step.isHidden()
    window.cmb_video_mode.setCurrentText("mix")
    window._sync_anim_ui()
    assert window.sld_mod_step.isHidden()
```

En `tests/test_ui_render.py`:

```python
def test_crt_mod_preset_roundtrip(window, isolated_presets, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    from app.presets import load_preset

    window.sld_mod_step.setValue(12)
    window.sld_color_blend.setValue(70)
    p = window.current_params()
    assert p.mod_step == 12.0 and p.color_blend == 70.0
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("WithMod", True))
    window.save_current_preset()
    back = load_preset("WithMod", isolated_presets)
    assert back.mod_step == 12.0 and back.color_blend == 70.0
```

- [ ] **Step 2: Correr y verificar que falla**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py tests/test_ux.py::test_mod_mode_shows_step_slider tests/test_ui_render.py::test_crt_mod_preset_roundtrip -q -p no:cacheprovider --no-cov`
Expected: FAIL (`KeyError: 'mod_step'`/attributo faltante y widgets inexistentes).

- [ ] **Step 3: Implementar**

`app/pipeline.py::meta_dict`:

- Agregar parámetros `mod_step: float = 6.0` y `color_blend: float = 0.0`.
- Pasar `color_blend=color_blend` al `RenderSpec(...)` que construye.
- En el dict final, agregar `"mod_step"` a `m["gif"]`:

```python
    m["gif"] = {"export": bool(gif_export), "frames": int(gif_frames),
                "mode": gif_mode, "fps": int(gif_fps), "size": int(gif_size),
                "pingpong": bool(gif_pingpong), "mod_step": float(mod_step)}
```

`app/pipeline.py::RenderSpec.meta`, dentro de `"grade"`:

```python
                "color_blend": float(getattr(self, "color_blend", 0.0) or 0.0),
```

`app/preset_model.py::Preset.meta`, en la llamada a `meta_dict(...)`, junto a los `gif_*`:

```python
            mod_step=float(getattr(self, "mod_step", 6.0) or 0.0),
            color_blend=float(getattr(self, "color_blend", 0.0) or 0.0),
```

`app/preset_store.py::preset_from_metadata`, en el dict `flat`:

```python
        "gif_pingpong": bool(_get(gif, "pingpong", False)),
        "mod_step": _get(gif, "mod_step", 6.0),
        ...
        "glow_threshold": _get(grade, "glow_threshold", 0),
        "color_blend": _get(grade, "color_blend", 0.0),
```

`app/ui/panels/animate.py`: importar `mini_slider` desde `app.ui.panels.widgets` y, después de `win.sld_motion, _ = labeled_slider(...)`:

```python
    mod_row = QHBoxLayout()
    win.lbl_mod_step = QLabel("Mod step:")
    win.lbl_mod_step.setMinimumWidth(120)
    win.sld_mod_step, win.lbl_mod_step_value = mini_slider(
        win, 0, 64, 6,
        "Mod mode: total threshold travel across the clip (0 = freeze)",
        label="Mod step")
    win.lbl_mod_step.setBuddy(win.sld_mod_step)
    mod_row.addWidget(win.lbl_mod_step)
    mod_row.addWidget(win.sld_mod_step, 1)
    mod_row.addWidget(win.lbl_mod_step_value)
    g.addLayout(mod_row)
    win._mod_step_widgets = (win.lbl_mod_step, win.sld_mod_step,
                             win.lbl_mod_step_value)
    for w in win._mod_step_widgets:
        w.setVisible(False)  # default mode is "mix"; sync_anim_ui shows them on "mod"
```

`app/ui/morph_chain.py::sync_anim_ui`, después de resolver `mode`:

```python
    try:
        for w in getattr(win, "_mod_step_widgets", ()):
            w.setVisible(mode == "mod")
    except Exception:  # noqa: BLE001
        pass
```

`app/ui/panels/grade.py::build_tint_section`, después del bloque Brand:

```python
    win.sld_color_blend, _ = labeled_slider(
        win, g, "Color blend:", 0, 100, 0,
        "Tint the dither with the source hue/sat (Color blend); 0 = off",
        unit="%")
```

`app/ui/params_build.py::BINDINGS`, junto a `motion_amount` y `duotone_mid`:

```python
    ("mod_step",) + _slider("sld_mod_step"),
    ("color_blend",) + _slider("sld_color_blend"),
```

No hace falta tocar `apply_preset_obj`: recorre `BINDINGS` y restaura los dos sliders para undo/.trakk.

- [ ] **Step 4: Correr y verificar que pasa**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_crt_mod.py tests/test_ux.py tests/test_ui_render.py tests/test_presets.py tests/test_config.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/pipeline.py app/preset_model.py app/preset_store.py app/ui/panels/animate.py app/ui/panels/grade.py app/ui/params_build.py app/ui/morph_chain.py tests/test_ux.py tests/test_ui_render.py tests/test_crt_mod.py
git commit -m "feat(ui): mod step en MOTION, Color blend en COLOR y metadata"
```

---

### Task 5: CHANGELOG y gate completo

**Files:**
- Modify: `CHANGELOG.md` (bajo `## [2.20.0] (sin publicar)`, como viñeta nueva)
- Test: suite completa + fuzz + flake8

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: entrega cerrada con gate verde y una viñeta en español.

- [ ] **Step 1: Agregar la viñeta del CHANGELOG**

Al inicio de la lista de `## [2.20.0] (sin publicar)`:

```markdown
- Modulación CRT y blend Color (dic-2026, entrega 1): nuevo modo de animación `mod` que varía solo el `threshold` del dither en una rampa lineal (`mod_step` 0-64, recorrido total del clip; `motion_amount=0` congela) y `color_blend` 0-100, que aplica el croma del canvas pre-dither sobre la luma del frame ya ditherado (blend Color tipo Photoshop, Rec.601). Ambos apagados por defecto: `mod_step` no afecta a los modos existentes y `color_blend=0` devuelve el frame intacto. `mod` congela drift/líquidos/grano por frame (solo cambia el umbral) y el blend cae a CPU en preview para mantener paridad con el export. Sin bump de schema; pines nuevos en `tests/test_crt_mod.py`.
```

- [ ] **Step 2: Correr el gate rápido**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov`
Expected: EXIT 0, sin fallos.

- [ ] **Step 3: Correr fuzz y flake8**

Run: `& 'C:\venvs\dev\Scripts\python.exe' tools/fuzz_presets.py --cases 120 --seed 7`
Expected: EXIT 0.

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m flake8 app tests --max-line-length=120`
Expected: EXIT 0.

- [ ] **Step 4: Medir el coste del blend (no es gate)**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -c "import time, numpy as np; from PIL import Image; from app.fx import apply_color_blend; b=Image.fromarray(np.random.default_rng(0).integers(0,256,(1080,1080,3),dtype=np.uint8)); s=b.copy(); t=time.perf_counter(); apply_color_blend(b,s,100.0); print('1080^2', round(time.perf_counter()-t,4),'s')"`
Expected: un número; anotarlo en la descripción del PR/commit. Si a 3000² domina el frame, abrir tarea aparte para kernel numba con paridad bit a bit (no bloquea esta entrega).

- [ ] **Step 5: Commit**

```bash
git add CHANGELOG.md
git commit -m "docs(changelog): modulación CRT y blend Color (entrega 1)"
```

---

## Self-Review

- **Spec coverage:** modo `mod` + fórmula de threshold (Task 2); `GIF_MODE_INFO`/combo (Tasks 2 y 4); blend Color con la matemática exacta del spec (Task 3); `color_blend` en `RenderSpec`/`BASE_FIELDS`/`NON_SIZE_FIELDS` (Task 3); preset/schema sin bump (Task 1); metadata y UI (Task 4); CHANGELOG (Task 5). El fondo/alfa queda fuera por diseño (entrega 2).
- **Step scan:** cada paso deja una sola acción verificable; los cuerpos solo aparecen donde el algoritmo está fijado por el spec (rampa y blend).
- **Type consistency:** `mod_threshold(base, step, amount, i, n)` se usa igual en Task 2 y sus tests; `apply_color_blend(base, source, opacity)` en Task 3; `Preset.mod_step`/`color_blend` en Tasks 1–4; claves `m["gif"]["mod_step"]` y `m["grade"]["color_blend"]` coinciden en producto y consumidor.
- **Review Focus:** los cinco casos tienen test en la tarea que posee el código (Task 2: 1–3; Task 3: 4; Task 4: 5).
- **Proporción:** el plan decide nombres, archivos, firmas y tests; no transcribe el resto del pipeline.
