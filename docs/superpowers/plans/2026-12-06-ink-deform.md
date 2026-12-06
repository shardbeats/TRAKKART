# LIQUID ink: deformación de la imagen por el flujo — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hacer que el flujo real de `liquid_ink` deforme la foto (no solo la oscurezca), con un control `Deform 0–1`, conservando el pigmento, `amount=0`, `pre_ink=0`, la continuación bit a bit y el look actual en `Deform=0`.

**Architecture:** El solver arrastra un mapa de coordenadas por la malla de dye con el mismo muestreo semi-Lagrangiano que el tinte; al final el offset acumulado se limita con `tanh`, se aplica un fade de borde y se usa para remapear la foto antes del pigmento. El mapa solo se calcula con `Deform > 0` y vive en la caché de continuación bajo una clave con flag `carry_map`. El parámetro viaja por `Preset` → `preset_schema` → `preset_store` → `RenderSpec`/`meta` → `liquid_ink`, y la UI añade una fila curada.

**Tech Stack:** Python 3, NumPy, Pillow, PySide6, pytest, flake8. Sin dependencias nuevas, CPU/offline.

**Spec:** `docs/superpowers/specs/2026-12-06-ink-deform-design.md`

## Global Constraints

- Trabajar **nativamente en esta sesión**: sin subagentes.
- Código y docstrings en inglés; planes, docs, changelog y commits en español.
- Sin dependencias nuevas, sin GPU, sin red.
- No tocar `tests/reference_hashes.json`, morpho, warp, goo, caustic ni el orden LIQUID.
- `amount=0` identidad; `pre_ink=0` no altera bytes; `progress=None` pico still.
- `Deform=0` debe ser byte-idéntico al look actual (golden `feec9a4d…399f5e`).
- Presets legacy sin `ink_deform` cargan el default; schema sigue en 3.
- Gate antes de commit/push:
  - `pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` → EXIT 0
  - `python tools/fuzz_presets.py --cases 120 --seed 7` → `120 ok`
  - `flake8 --max-line-length=120 <archivos tocados>` → sin salida
- **No commit ni push hasta que el usuario apruebe el look final.** Los tasks 1–4 se verifican en local; el único commit va al final del Task 5.
- Durante los tasks 1–3 el default de `ink_deform` es **0.0** para no cambiar el golden ni la puerta; el Task 4 fija el valor aprobado y actualiza el golden.

## Review Focus

1. **Canvas diminutos** (16²–24²) con `deform=1`: sin división por cero, sin NaN y con forma correcta. Test en Task 1.
2. **Flujo agresivo** (`flow=2.5`, `cfl=3`, `vorticity=0`) con `deform=1`: el cap `tanh` y el fade evitan desgarros; salida finita. Test en Task 1.
3. **Continuación animada y alternancia `deform 0 ↔ >0`**: los bytes deben coincidir con una corrida fresca; una clave no puede reutilizar el estado de la otra. Test en Task 1.
4. **Muros opt-in**: dentro del muro la imagen queda intacta y el pigmento a cero; la deformación no mueve contenido sólido. Test en Task 1.
5. **Canvas no cuadrado + `dye_side` menor que el lienzo**: el escalado `h/dh` y `w/dw` no debe deformar de forma anisotrópica ni romper la forma. Test en Task 1.

---

### Task 1: Motor — mapa de flujo y remapeo de la foto

**Files:**
- Modify: `app/liquid_ink.py` (constantes ~L47-62, `_step` ~L402, `_empty_state` ~L442, `_snapshot` ~L448, `ink_dye` ~L453, `liquid_ink` ~L512)
- Test: `tests/test_liquid.py` (sección ink, ~L1530-1850)

**Interfaces:**
- Consumes: `_sample`, `_resize_float`, `_coerce_walls`, `sample_blobs`; añade `remap_bilinear` de `app.liquid_fields`.
- Produces:
  - `_INK_DEFORM: float` (0.0 provisional), `_INK_DEFORM_CAP = 0.15`, `_INK_DEFORM_FADE = 0.08`.
  - `_bake(h, w, seed, steps, walls=None, splats=None, *, carry_map=False, spread=None, scale=1.0, flow=_INK_FLOW, swirl=1.0, dye_gain=None, splat_sigma=None, vorticity=None, vel_diss=None, dye_diss=None, cfl=None, pressure=None, vel_side=None) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]` — devuelve `(dye_crudo, off_y, off_x)`; offsets en píxeles de la malla de dye o `None`.
  - `_step(..., Sy, Sx, ..., carry_map=False)` — devuelve `(u, v, dye)` o `(u, v, dye, Sy, Sx)`.
  - `liquid_ink(..., deform=_INK_DEFORM)` keyword-only.
- `ink_dye` conserva firma y retorno (`np.ndarray`).

- [ ] **Step 1: Escribir los tests RED**

En `tests/test_liquid.py`, añadir junto a los tests de ink:

```python
def test_ink_deform_zero_matches_current_golden():
    import hashlib
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_tsolid((90, 60, 120), 24, 24), 1.0, seed=0x1CE,
                     progress=None, deform=0.0)
    assert hashlib.sha256(out.tobytes()).hexdigest() == (
        "feec9a4d1395889e6535d080e90d6ce306d1b1f357fd0146cf20bec805399f5e")


def test_ink_deform_moves_image():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg()
    still = liquid_ink(src, 1.0, progress=None, deform=0.0)
    moved = liquid_ink(src, 1.0, progress=None, deform=1.0)
    assert moved.tobytes() != still.tobytes()
    diff = np.abs(np.asarray(moved, dtype=np.int16)
                  - np.asarray(still, dtype=np.int16))
    assert float(diff.mean()) > 2.0


def test_ink_deform_identity_and_clamp():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg()
    assert liquid_ink(src, 0.0, deform=1.0) is src
    for d in (-1.0, 2.0):
        out = np.asarray(liquid_ink(src, 1.0, deform=d))
        assert out.shape == (40, 48, 3)
        assert np.isfinite(out).all()


def test_ink_deform_continuation_bitwise():
    from app.liquid_ink import _reset_state_cache, liquid_ink
    img = _timg(64, 64)
    _reset_state_cache()
    liquid_ink(img, 1.0, progress=0.2, deform=0.6)
    long = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    _reset_state_cache()
    want = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    assert long.tobytes() == want.tobytes()


def test_ink_deform_cache_switch_is_clean():
    from app.liquid_ink import _reset_state_cache, liquid_ink
    img = _timg(64, 64)
    _reset_state_cache()
    liquid_ink(img, 1.0, progress=0.2, deform=0.0)
    got = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    _reset_state_cache()
    want = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    assert got.tobytes() == want.tobytes()


def test_ink_deform_respects_walls():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg(96, 96)
    wall = np.zeros((96, 96), dtype=bool)
    wall[:, :48] = True
    out = np.asarray(liquid_ink(src, 1.0, progress=None, deform=1.0,
                                walls=wall))
    base = np.asarray(src)
    assert np.array_equal(out[:, :48], base[:, :48])


def test_ink_deform_non_square():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg(80, 48)
    out = np.asarray(liquid_ink(src, 1.0, progress=None, deform=1.0,
                                dye_side=32))
    assert out.shape == (48, 80, 3)
    assert np.isfinite(out).all()


def test_ink_deform_extreme_flow_is_finite():
    import numpy as np
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_timg(64, 64), 1.0, progress=None, deform=1.0,
                     flow=2.5, cfl=3.0, vorticity=0.0)
    assert np.isfinite(np.asarray(out)).all()
```

- [ ] **Step 2: Verificar que fallan**

Run: `python -m pytest tests/test_liquid.py -k "ink_deform" -q -p no:cacheprovider --no-cov`
Expected: FAIL con `TypeError: liquid_ink() got an unexpected keyword argument 'deform'`.

- [ ] **Step 3: Implementar el mapa en `app/liquid_ink.py`**

Constantes nuevas (junto a las de ink):

```python
_INK_DEFORM = 0.0       # provisional; Task 4 fija el valor aprobado
_INK_DEFORM_CAP = 0.15  # desplazamiento máximo como fracción del lado menor
_INK_DEFORM_FADE = 0.08  # fade de borde para no dejar estrías en el marco
```

Import: `from app.liquid_fields import remap_bilinear, sample_blobs`.

`_empty_state` gana `carry_map=False`; con `True` devuelve también
`Sy = yy_d.copy()` y `Sx = xx_d.copy()` (float32, forma `(dh, dw)`).

`_step` gana los argumentos `Sy, Sx` y `carry_map=False`. Tras calcular
`ud`, `vd`, usa **el mismo** `sy_d`/`sx_d` que el dye:

```python
sy_d = yy_d - vd * INK_DT
sx_d = xx_d - ud * INK_DT
dye = (_sample(dye, sy_d, sx_d) * keep_d).astype(np.float32)
if carry_map:
    Sy = _sample(Sy, sy_d, sx_d).astype(np.float32)
    Sx = _sample(Sx, sy_d, sx_d).astype(np.float32)
```

`_bake` es el cuerpo actual de `ink_dye` sin el sharpening final. La clave
incluye `bool(carry_map)` y no incluye `deform`. Al deserializar un
snapshot, usa `state[:3]` y, si `carry_map`, `state[3:5]`. Al terminar,
devuelve `(np.array(dye, copy=True), off_y, off_x)` con
`off_y = Sy - yy_d` y `off_x = Sx - xx_d` (float32, copiados).

`ink_dye` delega en `_bake(..., carry_map=False)` y aplica
`_sharpen(dye, _detail_sharpen(detail))` como ahora.

`liquid_ink` gana `deform=_INK_DEFORM` y:

```python
d = 0.0 if deform is None else max(0.0, min(1.0, _as_float(deform, _INK_DEFORM)))
carry = d > 0.0
dye, off_y, off_x = _bake(dh, dw, seed, steps, walls=walls, splats=splats,
                          carry_map=carry, spread=spread, scale=scale,
                          flow=flow, swirl=swirl, dye_gain=dye_gain,
                          splat_sigma=splat_sigma, vorticity=vorticity,
                          vel_diss=vel_diss, dye_diss=dye_diss, cfl=cfl,
                          pressure=pressure, vel_side=vel_side)
dye = _sharpen(dye, _detail_sharpen(detail))  # alpha, como hoy
dye[_coerce_walls(walls, dh, dw)] = 0.0       # el muro no se pigmenta
```

`_bake` devuelve el dye crudo (los pasos ya dejan el muro a cero); el
sharpening y el re-zero del muro siguen siendo de salida, fuera de la
caché, igual que hoy.

Antes del bloque de pigmento, si `carry`:

```python
orig = np.asarray(arr)
oy = _resize_float(off_y, w, h) * (float(h) / float(dh))
ox = _resize_float(off_x, w, h) * (float(w) / float(dw))
cap = _INK_DEFORM_CAP * float(min(h, w))
oy = cap * np.tanh(oy / cap)
ox = cap * np.tanh(ox / cap)
yn = np.arange(h, dtype=np.float32)[:, None] / max(h - 1, 1)
xn = np.arange(w, dtype=np.float32)[None, :] / max(w - 1, 1)

def _ss(t):
    t = np.clip(t / _INK_DEFORM_FADE, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

edge = (_ss(yn) * _ss(1.0 - yn)) * (_ss(xn) * _ss(1.0 - xn))
base = remap_bilinear(orig, oy * d * edge, ox * d * edge)
if walls is not None:
    base = np.where(_coerce_walls(walls, h, w)[..., None], orig, base)
```

Después sigue el cálculo de alpha y `base * (1 - alpha)`; el pigmento usa
`base` (remapeado o no). `amount=0` sigue devolviendo `arr` antes de todo.

Actualiza la anotación de `_STATE` para aceptar tuplas de 3 o 5 arrays.

- [ ] **Step 4: Verificar en verde**

Run: `python -m pytest tests/test_liquid.py -k "ink" -q -p no:cacheprovider --no-cov`
Expected: PASS (incluye `test_ink_golden_small`, que sigue con `deform` default 0.0).

Run: `python -m flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py`
Expected: sin salida.

---

### Task 2: Plumbing — Preset, schema, store, RenderSpec, metadata y escala

**Files:**
- Modify: `app/preset_model.py` (fields ~L85, `m["liquids"]` ~L427)
- Modify: `app/preset_schema.py` (~L267)
- Modify: `app/preset_store.py` (~L328)
- Modify: `app/pipeline.py` (`RenderSpec` ~L108, `from_preset` ~L250, `meta()` ~L461, `BASE_FIELDS` ~L508, llamada ~L665)
- Modify: `app/services/render_service.py` (`NON_SIZE_FIELDS` ~L271)
- Test: `tests/test_liquid.py`, `tests/test_preview.py`

**Interfaces:**
- Consumes: `liquid_ink(..., deform=)` del Task 1.
- Produces: `ink_deform: float = 0.0` en `Preset` y `RenderSpec`; `meta()["liquids"]["ink_deform"]`; `BASE_FIELDS` y `NON_SIZE_FIELDS` lo cubren; `render_base` pasa `deform=`.

- [ ] **Step 1: Tests RED**

Añadir `"ink_deform": 0.0` a `INK_NEW_DEFAULTS` y:

```python
def test_ink_deform_from_preset_and_meta():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    p = Preset(name="ink", pre_ink=0.6, ink_deform=0.7)
    s = RenderSpec.from_preset(p)
    assert s.ink_deform == 0.7
    assert s.meta()["liquids"]["ink_deform"] == 0.7


def test_ink_off_ignores_deform():
    from app.pipeline import RenderSpec, render_spec
    base = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0)
    tuned = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0,
                       ink_deform=1.0)
    assert render_spec(_timg(), tuned).tobytes() == render_spec(_timg(), base).tobytes()
```

- [ ] **Step 2: Verificar que fallan**

Run: `python -m pytest tests/test_liquid.py -k "ink_deform_from_preset or ink_off_ignores_deform" -q -p no:cacheprovider --no-cov`
Expected: FAIL (`Preset` sin `ink_deform` / `RenderSpec` sin el campo).

- [ ] **Step 3: Implementar el plumbing**

- `preset_model.py`: `ink_deform: float = 0.0` tras `ink_dye_side`; en
  `m["liquids"]`, `"ink_deform": float(getattr(self, "ink_deform", 0.0))`.
- `preset_schema.py`: `_Field("ink_deform", "float", ("range", 0.0, 1.0))`.
- `preset_store.py`: `"ink_deform": _get(liquids, "ink_deform", 0.0)`.
- `pipeline.py`: campo en `RenderSpec`; en `from_preset`
  `ink_deform=float(getattr(preset, "ink_deform", 0.0))`; en `meta()`
  la misma línea con `self`; `"ink_deform"` en `BASE_FIELDS`; en
  `render_base`, `deform=float(getattr(s, "ink_deform", 0.0))`.
- `render_service.py`: `"ink_deform",  # photo drag fraction (dimensionless)`
  en `NON_SIZE_FIELDS`.

- [ ] **Step 4: Verificar**

Run: `python -m pytest tests/test_liquid.py tests/test_preview.py -q -p no:cacheprovider --no-cov`
Expected: PASS (incluye el pin de `SCALE_POLICY`/`NON_SIZE_FIELDS`).

Run: `python -m flake8 --max-line-length=120 app/preset_model.py app/preset_schema.py app/preset_store.py app/pipeline.py app/services/render_service.py tests/test_liquid.py`
Expected: sin salida.

---

### Task 3: UI — fila curada Deform

**Files:**
- Modify: `app/ui/panels/liquid.py` (~L163)
- Modify: `app/ui/params_build.py` (~L627)
- Test: `tests/test_liquid.py`, `tests/test_preview.py`

**Interfaces:**
- Consumes: `labeled_slider`, `_slider`.
- Produces: `win.sld_ink_deform` (0–100), binding `ink_deform`; default 0 durante el Task 3.

- [ ] **Step 1: Test RED**

```python
def test_ink_deform_widget_drives_param(window):
    import pytest
    assert window.sld_ink_deform.value() == 0
    window.sld_ink_deform.setValue(70)
    assert window.current_params().ink_deform == pytest.approx(0.7)
```

- [ ] **Step 2: Verificar que falla**

Run: `python -m pytest tests/test_liquid.py -k "ink_deform_widget" -q -p no:cacheprovider --no-cov`
Expected: FAIL (`MainWindow` sin `sld_ink_deform`).

- [ ] **Step 3: Implementar**

En `build_liquid_section`, justo después de `sld_ink`:

```python
win.sld_ink_deform, _ = labeled_slider(
    win, g, "Deform:", 0, 100, 0,
    "Arrastra la foto con el flujo 0-1 (0 = solo pigmento, 1 = imagen deformada)",
    div=100.0)
```

En `BINDINGS`, tras `("pre_ink",) + _slider("sld_ink", 100.0)`:
`("ink_deform",) + _slider("sld_ink_deform", 100.0)`.

En `tests/test_preview.py`: añadir `"sld_ink_deform"` a `_SLIDERS` y
`"sld_ink_deform": 70` al dict de `_ParamsWin`.

- [ ] **Step 4: Verificar**

Run: `python -m pytest tests/test_liquid.py tests/test_preview.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

Run: `python -m flake8 --max-line-length=120 app/ui/panels/liquid.py app/ui/params_build.py tests/test_preview.py`
Expected: sin salida.

---

### Task 4: Candidatos visuales, default aprobado y golden

**Files:**
- Modify: `app/liquid_ink.py` (default final)
- Modify: `app/preset_model.py`, `app/preset_schema.py`, `app/preset_store.py`, `app/pipeline.py`, `app/ui/panels/liquid.py`, `tests/test_liquid.py`
- Create temporal fuera del repo: `F:\TEMP\temp\opencode\ink-deform\*.png`

**Interfaces:**
- Consumes: todos los tasks anteriores.
- Produces: `ink_deform` default aprobado, coherente en motor/preset/spec/UI; golden de ink actualizado.

- [ ] **Step 1: Renderizar candidatos**

Script temporal (no se commitea) sobre `F:\TEMP\temp\opencode\liquid-after\source.png`,
900², `pre_ink=1.0`, filamentos actuales, para `deform` 0.0 / 0.25 / 0.5 / 0.75
sobre blanco, gris 96 y la fuente. Genera 12 PNGs + hoja de contactos.

Run: script inline con `C:\venvs\dev\Scripts\python.exe`.
Expected: 12 PNGs + `contact_sheet.png` en `F:\TEMP\temp\opencode\ink-deform\`.

- [ ] **Step 2: Aprobación visual del usuario**

Mostrar la hoja y preguntar qué `deform` pasa a default. **No continuar sin respuesta.**

- [ ] **Step 3: Fijar el default y el golden**

Con el valor `V` aprobado (p. ej. 0.5), actualizar a la vez:

- `app/liquid_ink.py`: `_INK_DEFORM = V` y el default de `liquid_ink(deform=_INK_DEFORM)`.
- `app/preset_model.py`: `ink_deform: float = V` y el fallback de `m["liquids"]`.
- `app/preset_store.py` y `app/pipeline.py`: fallbacks `V` en store,
  `from_preset`, `meta()` y `render_base`.
- `app/ui/panels/liquid.py`: slider `val=int(round(V * 100))`.
- `tests/test_liquid.py`: `INK_NEW_DEFAULTS["ink_deform"] = V` y
  `test_ink_deform_widget_drives_param` espera
  `value() == int(round(V * 100))` (antes 0).

Calcular el hash nuevo:

Run:
`python -c "import hashlib; from PIL import Image; from app.liquid_ink import liquid_ink; out=liquid_ink(Image.new('RGB',(24,24),(90,60,120)),1.0,seed=0x1CE,progress=None); print(hashlib.sha256(out.tobytes()).hexdigest())"`

Actualizar `test_ink_golden_small` con ese hash. `test_ink_deform_zero_matches_current_golden`
debe seguir verde sin cambios.

- [ ] **Step 4: Gramática del look**

Run: `python -m pytest tests/test_liquid.py -k "ink_has_filament or ink_is_not_a_single_blob or ink_field_covers or ink_darkens" -q -p no:cacheprovider --no-cov`
Expected: PASS. Si el look aprobado cae fuera de una banda, ajustar **solo** el umbral justificado y con comentario; nunca quitar la gramática.

- [ ] **Step 5: Verificar**

Run: `python -m pytest tests/test_liquid.py tests/test_preview.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

---

### Task 5: Docs, gate completo y commit

**Files:**
- Modify: `MANUAL.md` (fila LIQUID)
- Modify: `CHANGELOG.md` (2.20.0)
- Modify: `docs/superpowers/specs/2026-12-06-ink-deform-design.md` (default final)
- Include: `docs/superpowers/plans/2026-12-06-ink-deform.md`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: docs en español, gate verde, commit local sin push.

- [ ] **Step 1: Docs**

- `MANUAL.md`, entrada Ink: añadir `Deform 0-1` (la foto se arrastra con
  el flujo; 0 = solo pigmento) antes de Scale.
- `CHANGELOG.md` 2.20.0: entrada en español con el mapa de flujo, el cap
  `tanh`, el fade de borde, el control Deform, el default aprobado, el
  coste (solo con Deform > 0) y el golden actualizado.
- Spec: anotar la decisión del default aprobado.

- [ ] **Step 2: Gate completo**

```bash
pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov   # EXIT 0
python tools/fuzz_presets.py --cases 120 --seed 7                   # 120 ok
flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py \
       app/ui/panels/liquid.py app/ui/panels/widgets.py \
       app/ui/params_build.py app/preset_model.py app/preset_schema.py \
       app/preset_store.py app/pipeline.py app/services/render_service.py \
       tests/test_preview.py
```

Expected: todo verde.

- [ ] **Step 3: Mostrar resumen y esperar aprobación**

Mostrar diff/resumen y esperar aprobación explícita antes de commitear.

- [ ] **Step 4: Commit local (sin push)**

```bash
git add CHANGELOG.md MANUAL.md app/liquid_ink.py app/pipeline.py \
        app/preset_model.py app/preset_schema.py app/preset_store.py \
        app/services/render_service.py app/ui/panels/liquid.py \
        app/ui/params_build.py tests/test_liquid.py tests/test_preview.py \
        docs/superpowers/plans/2026-12-06-ink-deform.md \
        docs/superpowers/specs/2026-12-06-ink-deform-design.md
git commit -m "feat(liquid): ink deforma la foto con el flujo real"
```

Expected: commit creado en `main`; sin push.
