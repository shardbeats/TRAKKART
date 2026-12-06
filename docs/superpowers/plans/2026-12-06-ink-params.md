# Ink personalizable (curados + Advanced) — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Exponer 16 parámetros nuevos de ink (8 curados + 8 avanzados), conservando determinismo, `amount=0`, `pre_ink=0` y la continuación bit a bit; re-tunear el look base con aprobación visual y actualizar el golden de ink.

**Architecture:** `app/liquid_ink.py` gana un `InkParams` frozen con los valores del solver; los globals actuales pasan a defaults y las firmas públicas ganan keyword-only args. El plumbing sigue el patrón de warp/goo: `Preset` → `preset_schema` → `preset_store` → `RenderSpec`/`meta` → `liquid_ink`. La UI añade filas curadas y un grupo Advanced plegable. `Density` y `Detail` son solo de salida (no invalidan la caché de simulación).

**Tech Stack:** Python 3, NumPy, Pillow, PySide6, pytest, flake8. Sin dependencias nuevas, CPU/offline.

**Spec:** `docs/superpowers/specs/2026-12-06-ink-params-design.md`

## Global Constraints

- Trabajar **nativamente en esta sesión**: sin subagentes.
- Código y docstrings en inglés; planes, docs, changelog y commits en español.
- Sin dependencias nuevas, sin GPU, sin red.
- No tocar `tests/reference_hashes.json`, morpho, warp, goo, caustic ni el orden LIQUID.
- `amount=0` identidad; `pre_ink=0` no altera bytes; `progress=None` pico still.
- Presets legacy sin las claves nuevas cargan defaults; schema sigue en 3.
- Gate antes de commit/push:
  - `pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` → EXIT 0
  - `python tools/fuzz_presets.py --cases 120 --seed 7` → `120 ok`
  - `flake8 --max-line-length=120 <archivos tocados>` → sin salida
- **No commit ni push hasta que el usuario apruebe el look final.** Los tasks 1–4 se verifican en local; el único commit va al final del Task 5.
- Defaults de partida = look actual (golden `22cb7436…8011e` verde). El re-tuneo del Task 5 es el único que cambia el golden, y solo con aprobación visual.

## Review Focus

1. **Combinaciones extremas** (`scale=2.5`, `splats=24`, `spread=4`, `dye_side=640`): el motor debe terminar sin NaN, sin explosión de memoria y con forma correcta. Test en Task 1.
2. **Mallas cruzadas y canvas diminutos** (`vel_side > dye_side`, canvas 4×4/97×61): `_vel_size` nunca debe superar la malla de tinte ni caer por debajo de 4. Test en Task 1.
3. **API directa con 0/negativos/None** (`scale=0`, `splats=0`, `cfl=0`, `pressure=0`, `detail=None`): clamp silencioso, nunca excepción ni NaN. Test en Task 1.
4. **Caché con parámetros**: reanudar a mitad con params no-default debe ser bit a bit idéntico; cambiar params no debe reutilizar snapshots de otra clave. Test en Task 1.
5. **Presets viejos/null y `pre_ink=0` con params nuevos**: cargan defaults y renderizan byte-idéntico al pipeline sin ink. Tests en Tasks 2 y 3.

---

### Task 1: Motor `liquid_ink` con parámetros

**Files:**
- Modify: `app/liquid_ink.py`
- Test: `tests/test_liquid.py` (sección ink, junto a los tests actuales ~L1530-1760)

**Interfaces:**
- Consumes: `sample_blobs`, `_sample`, `_resize_float`, `_coerce_walls`, `_wall_fingerprint`.
- Produces:
  - `InkParams` (frozen dataclass): `splats: int`, `spread: int`, `scale: float`, `flow: float`, `swirl: float`, `dye_gain: float`, `splat_sigma: float`, `vorticity: float`, `vel_diss: float`, `dye_diss: float`, `cfl: float`, `pressure: int`, `vel_side: int`.
  - `ink_dye(h, w, seed, steps, walls=None, splats=None, *, spread=None, scale=1.0, flow=1.0, swirl=1.0, dye_gain=None, splat_sigma=None, vorticity=None, vel_diss=None, dye_diss=None, cfl=None, pressure=None, vel_side=None, detail=None) -> np.ndarray`
  - `liquid_ink(arr, amount, seed=0x1CE, progress=None, walls=None, *, scale=1.0, flow=1.0, swirl=1.0, density=0.5, splats=None, spread=None, detail=0.2, vorticity=None, vel_diss=None, dye_diss=None, dye_gain=None, splat_sigma=None, pressure=None, cfl=None, vel_side=None, dye_side=None)`

- [ ] **Step 1: Escribir los tests RED**

En `tests/test_liquid.py`, añadir:

```python
def test_ink_params_clamp_bad_values():
    # 0/negativos no deben lanzar ni producir NaN.
    from app.liquid_ink import ink_dye
    d = ink_dye(16, 16, 3, 10, splats=0, spread=0, scale=0.0, flow=-1.0,
                swirl=-1.0, cfl=0.0, pressure=0, vel_side=0, detail=None)
    assert d.shape == (16, 16)
    assert np.isfinite(d).all()

def test_ink_scale_changes_field():
    from app.liquid_ink import ink_dye
    a = ink_dye(96, 96, 11, 60, scale=0.4)
    b = ink_dye(96, 96, 11, 60, scale=2.0)
    assert a.tobytes() != b.tobytes()

def test_ink_flow_swirl_change_field():
    from app.liquid_ink import ink_dye
    base = ink_dye(96, 96, 11, 60)
    assert base.tobytes() != ink_dye(96, 96, 11, 60, flow=2.2).tobytes()
    assert base.tobytes() != ink_dye(96, 96, 11, 60, swirl=0.0).tobytes()

def test_ink_splats_and_spread_change_plan():
    from app.liquid_ink import ink_dye
    base = ink_dye(96, 96, 11, 60)
    assert base.tobytes() != ink_dye(96, 96, 11, 60, splats=4).tobytes()
    assert base.tobytes() != ink_dye(96, 96, 11, 60, spread=6).tobytes()

def test_ink_advanced_params_change_field():
    from app.liquid_ink import ink_dye
    base = ink_dye(96, 96, 11, 60)
    for kw in ({"vorticity": 0.0}, {"vorticity": 40.0},
               {"vel_diss": 0.0}, {"vel_diss": 0.9},
               {"dye_diss": 0.0}, {"dye_diss": 0.9},
               {"dye_gain": 1.0}, {"dye_gain": 5.0},
               {"splat_sigma": 0.3}, {"splat_sigma": 1.5},
               {"pressure": 8}, {"pressure": 48},
               {"cfl": 0.5}, {"cfl": 2.5},
               {"vel_side": 96}, {"vel_side": 160}):
        assert base.tobytes() != ink_dye(96, 96, 11, 60, **kw).tobytes(), kw

def test_ink_density_changes_alpha():
    from app.liquid_ink import liquid_ink
    base = _tsolid((200, 200, 200), 96, 96)
    light = liquid_ink(base, 1.0, progress=None, density=0.1)
    heavy = liquid_ink(base, 1.0, progress=None, density=0.9)
    assert np.asarray(heavy).mean() < np.asarray(light).mean()

def test_ink_detail_changes_sharpness():
    from app.liquid_ink import ink_dye
    soft = ink_dye(96, 96, 11, 60, detail=0.0)
    crisp = ink_dye(96, 96, 11, 60, detail=1.0)
    gs = np.hypot(*np.gradient(_ink_alpha(soft))).mean()
    gc = np.hypot(*np.gradient(_ink_alpha(crisp))).mean()
    assert gc > gs

def test_ink_continuation_with_params_is_bitwise_identical():
    from app.liquid_ink import _reset_state_cache, ink_dye
    kw = dict(splats=20, spread=25, scale=1.3, flow=1.4, swirl=0.7,
              vorticity=30.0, vel_diss=0.1, dye_diss=0.2, dye_gain=3.0,
              splat_sigma=1.0, pressure=32, cfl=1.5, vel_side=160)
    _reset_state_cache()
    ink_dye(64, 64, 5, 60, **kw)
    mid = ink_dye(64, 64, 5, 25, **kw)
    _reset_state_cache()
    want = ink_dye(64, 64, 5, 25, **kw)
    assert mid.tobytes() == want.tobytes()

def test_ink_cache_not_poisoned_by_other_params():
    from app.liquid_ink import _reset_state_cache, ink_dye
    _reset_state_cache()
    ink_dye(64, 64, 5, 60, scale=1.4)
    got = ink_dye(64, 64, 5, 25, scale=0.7)
    _reset_state_cache()
    want = ink_dye(64, 64, 5, 25, scale=0.7)
    assert got.tobytes() == want.tobytes()
```

- [ ] **Step 2: Ejecutar y confirmar que fallan**

Run: `python -m pytest tests/test_liquid.py -k "ink_params_clamp or ink_scale_changes or ink_density_changes or ink_detail_changes or ink_continuation_with_params" -q`
Expected: FAIL por `TypeError` de kwargs no soportados o `InkParams` ausente.

- [ ] **Step 3: Implementar el motor**

En `app/liquid_ink.py`:

1. Añadir constantes `_INK_DENSITY = 0.5`, `_INK_DETAIL = 0.2`; conservar `_INK_ALPHA_E0/E1`.
2. Añadir `@dataclass(frozen=True) class InkParams` con los 13 campos y defaults tomados de los globals actuales.
3. `_ink_params(...)` normaliza y clampa:
   - `splats=max(1,int)`, `spread=max(1,int)`, `pressure=max(0,int)`, `vel_side=max(4,int)`
   - `scale=max(1e-3,float)`, `flow/swirl/dye_gain/vorticity/vel_diss/dye_diss/max(0.0,float)`, `splat_sigma=max(1e-3,float)`, `cfl=max(1e-3,float)`.
4. `_vel_size(h, w, vel_side=INK_VEL_SIDE)` usa el argumento.
5. `_splat_specs(dh, dw, vh, vw, s, P)`:
   - `n = P.splats`, `step = round(i * P.spread / n)`
   - `base_sigma = clip(r * P.splat_sigma, sig_lo, sig_hi)`
   - `sigma = clip(base_sigma * P.scale, sig_lo * min(P.scale, 1.0), 0.30 * base)`
   - `amp = P.flow * _INK_SPLAT_FORCE * unit * gain`
   - `swing = P.swirl * _INK_SPLAT_SWIRL * unit * swirl * gain`
   - spec de 8 campos `(step, cy, cx, sigma, fx, fy, swing, P.dye_gain)`.
6. `_inject` usa `dye_gain` del spec; `_vorticity(u,v,P)` usa `P.vorticity`; `_step(..., P)` usa `P.cfl`, `P.pressure`, `P.vel_diss`, `P.dye_diss`.
7. `_sharpen(dye, gain)` recibe la ganancia; helper `_detail_sharpen(detail)` = `_INK_SHARPEN * (clamp(detail,0,1) / _INK_DETAIL)` (default 0.2 → 0.1 exacto).
8. `ink_dye` construye `P`, incluye `P` en la clave de caché, pasa `P` a todo y aplica `_sharpen(dye, _detail_sharpen(detail))` al final (después de `_cache_store`).
9. `liquid_ink` renombra el `scale` local de la malla de tinte a `fit`; capa con `dye_side` (default 512), pasa todos los kwargs a `ink_dye` y calcula el alfa con `_alpha_edges(density)`:
   ```python
   k = 0.5 - clamp(density, 0, 1)
   e0 = _INK_ALPHA_E0 + k * 0.60
   e1 = _INK_ALPHA_E1 + k * 0.66
   ```
   (density 0.5 → 0.30/0.62 exactos).

- [ ] **Step 4: Ejecutar los tests**

Run: `python -m pytest tests/test_liquid.py -q`
Expected: PASS, incluido `test_ink_golden_small` (defaults conservan bytes) y los tests de muros/continuación.

- [ ] **Step 5: flake8**

Run: `python -m flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py`
Expected: sin salida.

---

### Task 2: Preset, schema y store

**Files:**
- Modify: `app/preset_model.py` (campos ~L67-69 y `to_recipe`/`liquids` ~L375-404)
- Modify: `app/preset_schema.py` (~L249-251)
- Modify: `app/preset_store.py` (~L311-312)
- Test: `tests/test_liquid.py`

**Interfaces:**
- Consumes: `Preset`, `FIELDS`, `preset_from_metadata`.
- Produces: los 16 campos en `Preset`/`Preset.to_dict()`/`Preset.meta()` y en el dict `liquids` con claves idénticas a los campos.

- [ ] **Step 1: Tests RED**

```python
INK_NEW_DEFAULTS = {
    "ink_scale": 1.0, "ink_flow": 1.0, "ink_swirl": 1.0,
    "ink_density": 0.5, "ink_splats": 12, "ink_spread": 30,
    "ink_detail": 0.2, "ink_vorticity": 20.0, "ink_vel_diss": 0.18,
    "ink_dye_diss": 0.30, "ink_dye_gain": 2.5, "ink_splat_sigma": 0.8,
    "ink_pressure": 24, "ink_cfl": 1.2, "ink_vel_side": 128,
    "ink_dye_side": 512,
}

def test_ink_params_preset_defaults():
    from app.presets import Preset
    p = Preset(name="ink-defaults")
    for k, v in INK_NEW_DEFAULTS.items():
        assert getattr(p, k) == v

def test_ink_params_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="ink", **{k: v for k, v in INK_NEW_DEFAULTS.items()
                             if k not in ("ink_scale", "ink_splats", "ink_vel_side")},
               ink_scale=1.7, ink_splats=20, ink_vel_side=160)
    back = Preset.from_dict(p.to_dict())
    for k in INK_NEW_DEFAULTS:
        assert getattr(back, k) == getattr(p, k)

def test_ink_params_legacy_dict_uses_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    for k, v in INK_NEW_DEFAULTS.items():
        assert getattr(p, k) == v

def test_ink_params_meta_roundtrip():
    from app.preset_store import preset_from_metadata
    from app.presets import Preset
    p = Preset(name="ink", pre_ink=0.6, ink_scale=1.4, ink_density=0.7,
               ink_splats=18, ink_vel_side=160, ink_dye_side=640)
    back = preset_from_metadata({"params": p.meta()})
    for k in ("ink_scale", "ink_density", "ink_splats", "ink_vel_side", "ink_dye_side"):
        assert getattr(back, k) == getattr(p, k)
```

- [ ] **Step 2: Ejecutar y confirmar fallo**

Run: `python -m pytest tests/test_liquid.py -k "ink_params_preset or ink_params_legacy or ink_params_meta" -q`
Expected: FAIL por atributos ausentes.

- [ ] **Step 3: Implementar**

- `preset_model.py`: 16 campos con defaults de la tabla, junto a `pre_ink`/`ink_seed`; añadir las 16 claves al dict `m["liquids"]` (mismos nombres) y a `Preset.meta()` (delegado en `meta_dict`).
- `preset_schema.py`: `_Field` con:
  - float range: scale (0.25, 2.5), flow (0.1, 2.5), swirl (0.0, 2.5), density (0.0, 1.0), detail (0.0, 1.0), vorticity (0.0, 60.0), vel_diss (0.0, 1.0), dye_diss (0.0, 1.0), dye_gain (0.5, 5.0), splat_sigma (0.3, 1.5), cfl (0.5, 3.0).
  - int range: splats (3, 24), spread (4, 60), pressure (8, 48).
  - int oneof: vel_side (96, 128, 160), dye_side (256, 384, 512, 640).
- `preset_store.py`: `_get(liquids, "<clave>", default)` para las 16.
- Cuidado con los campos que admiten 0: no usar `or default` en `ink_swirl`, `ink_density`, `ink_detail`, `ink_vorticity`, `ink_vel_diss`, `ink_dye_diss`; usar comprobación de `None`.

- [ ] **Step 4: Ejecutar**

Run: `python -m pytest tests/test_liquid.py -k "ink" -q`
Expected: PASS.

---

### Task 3: RenderSpec, pipeline, metadata y preview

**Files:**
- Modify: `app/pipeline.py` (RenderSpec ~L91, `from_preset` ~L217, `meta()` ~L412, `BASE_FIELDS` ~L456, llamada ink ~L592)
- Modify: `app/services/render_service.py` (`NON_SIZE_FIELDS`)
- Test: `tests/test_liquid.py`, `tests/test_preview.py`

**Interfaces:**
- Consumes: los campos del Task 2.
- Produces: `RenderSpec` con los 16 campos; `RenderSpec.from_preset` los mapea con defaults; `RenderSpec.meta()["liquids"]` los publica; `BASE_FIELDS` los incluye; `render_base` los pasa a `liquid_ink`.

- [ ] **Step 1: Tests RED**

```python
def test_ink_params_from_preset_and_meta():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    p = Preset(name="ink", pre_ink=0.5, ink_scale=1.6, ink_flow=0.8,
               ink_swirl=1.4, ink_density=0.75, ink_splats=18,
               ink_spread=20, ink_detail=0.6, ink_vorticity=35.0,
               ink_vel_diss=0.1, ink_dye_diss=0.22, ink_dye_gain=3.5,
               ink_splat_sigma=1.1, ink_pressure=36, ink_cfl=2.0,
               ink_vel_side=160, ink_dye_side=640)
    s = RenderSpec.from_preset(p)
    for k in INK_NEW_DEFAULTS:
        assert getattr(s, k) == getattr(p, k)
    liq = s.meta()["liquids"]
    for k in INK_NEW_DEFAULTS:
        assert liq[k] == getattr(p, k)

def test_ink_off_ignores_new_params():
    from app.pipeline import RenderSpec, render_spec
    base = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0)
    tuned = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0,
                       ink_scale=2.0, ink_density=1.0, ink_splats=24,
                       ink_vel_side=160, ink_dye_side=640)
    assert render_spec(_timg(), tuned).tobytes() == render_spec(_timg(), base).tobytes()
```

- [ ] **Step 2: Ejecutar y confirmar fallo**

Run: `python -m pytest tests/test_liquid.py -k "ink_params_from_preset or ink_off_ignores" -q`
Expected: FAIL por `TypeError`/atributo ausente.

- [ ] **Step 3: Implementar**

- `RenderSpec`: 16 campos con los mismos defaults.
- `from_preset`: mapear cada campo (None → default; 0 válido donde corresponda).
- `meta()["liquids"]`: añadir las 16 claves.
- `BASE_FIELDS`: añadir las 16 (afectan `render_base`).
- `render_base` (bloque `pre_ink > 0`): pasar `scale`, `flow`, `swirl`, `density`, `splats`, `spread`, `detail`, `vorticity`, `vel_diss`, `dye_diss`, `dye_gain`, `splat_sigma`, `pressure`, `cfl`, `vel_side`, `dye_side` a `liquid_ink`.
- `NON_SIZE_FIELDS`: añadir las 16 con comentario (relativas, no px). El test de exhaustividad de `test_preview.py` debe pasar.

- [ ] **Step 4: Ejecutar**

Run: `python -m pytest tests/test_liquid.py tests/test_preview.py -q`
Expected: PASS (incluye `test_scale_policy_covers_size_sensitive_params`).

---

### Task 4: UI (panel + BINDINGS + Advanced)

**Files:**
- Modify: `app/ui/panels/widgets.py` (nuevo `collapsible_group`)
- Modify: `app/ui/panels/liquid.py` (sección Ink)
- Modify: `app/ui/params_build.py` (BINDINGS)
- Test: `tests/test_liquid.py`, `tests/test_preview.py`

**Interfaces:**
- Consumes: `labeled_slider`, `spin_row`, `seed_row`, `random_checkbox`, `_slider`, `_spin`, `_combo`.
- Produces: widgets `sld_ink_scale`, `sld_ink_flow`, `sld_ink_swirl`, `sld_ink_density`, `spn_ink_splats`, `spn_ink_spread`, `sld_ink_detail`, `sld_ink_vorticity`, `sld_ink_vel_diss`, `sld_ink_dye_diss`, `sld_ink_dye_gain`, `sld_ink_sigma`, `spn_ink_pressure`, `sld_ink_cfl`, `cmb_ink_vel_side`, `cmb_ink_dye_side`; helper `collapsible_group(parent, title, expanded=False)`.

- [ ] **Step 1: Test RED**

```python
def test_ink_widgets_drive_new_params(window):
    import pytest
    window.sld_ink_scale.setValue(180)
    window.sld_ink_density.setValue(80)
    window.sld_ink_flow.setValue(40)
    window.spn_ink_splats.setValue(20)
    window.spn_ink_pressure.setValue(36)
    window.cmb_ink_vel_side.setCurrentText("160")
    p = window.current_params()
    assert p.ink_scale == pytest.approx(1.8)
    assert p.ink_density == pytest.approx(0.8)
    assert p.ink_flow == pytest.approx(0.4)
    assert p.ink_splats == 20 and p.ink_pressure == 36
    assert p.ink_vel_side == 160
```

- [ ] **Step 2: Ejecutar y confirmar fallo**

Run: `QT_QPA_PLATFORM=offscreen python -m pytest tests/test_liquid.py -k "ink_widgets_drive_new" -q`
Expected: FAIL por atributo de widget ausente.

- [ ] **Step 3: Implementar**

- `widgets.py`: `collapsible_group` con `QPushButton` checkable (objectName "accordion"), `QWidget` + `QVBoxLayout`, visible según `expanded`, texto `▸/▾`.
- `liquid.py` bajo "Ink (Stable-Fluids):":
  - Ink (existente), Scale (25-250, 100, div 100), Flow (10-250, 100), Swirl (0-250, 100), Density (0-100, 50), Detail (0-100, 20).
  - `spin_row` Splats (3-24, 12), Spread (4-60, 30).
  - Seed + Roll, Full random (existentes).
  - `collapsible_group(g, "Advanced")`: Vorticity (0-600, 200, div 10), Vel. fade (0-100, 18, div 100), Dye fade (0-100, 30, div 100), Dye gain (50-500, 250, div 100), Splat size (30-150, 80, div 100), Pressure (8-48, 24), CFL (50-300, 120, div 100), Velocity grid combo ("96","128","160", default "128"), Dye grid combo ("256","384","512","640", default "512").
  - Tooltips claros y `tight()` en los combos.
- `params_build.py`: 16 filas nuevas inmediatamente después de `("pre_ink",)`:
  - `_slider` con div: scale/flow/swirl/density/detail/vel_diss/dye_diss/dye_gain/splat_sigma/cfl → 100; vorticity → 10.
  - `_spin`: splats, spread, pressure.
  - `_combo`: vel_side, dye_side (devuelven str; el schema los coacciona a int).
- `tests/test_preview.py` `_ParamsWin`: añadir los 16 nombres a `_SPINS`/`_SLIDERS`/`_COMBOS` y valores no-default para los combos (`"128"`, `"512"`).

- [ ] **Step 4: Ejecutar**

Run: `QT_QPA_PLATFORM=offscreen python -m pytest tests/test_liquid.py tests/test_preview.py -q`
Expected: PASS.

---

### Task 5: Re-tuneo, golden, docs y gate

**Files:**
- Modify: `app/liquid_ink.py` (defaults finales)
- Modify: `tests/test_liquid.py` (golden de ink)
- Modify: `MANUAL.md` (línea LIQUID)
- Modify: `CHANGELOG.md` (entrada 2.20.0)
- Create (temporal, fuera del repo): `F:\TEMP\temp\opencode\ink-params\*.png`

**Interfaces:**
- Consumes: todo lo anterior.
- Produces: defaults aprobados, golden nuevo, docs actualizados, gate verde.

- [ ] **Step 1: Renderizar candidatos**

Script temporal (no se commitea) que genera, para cada candidato, un PNG 900² sobre blanco, gris 96 y la fuente sintética `F:\TEMP\temp\opencode\liquid-after\source.png`, con `pre_ink=1.0`, `bayer4+SLIME` y sin dither:
- A = actual (todos los defaults de la tabla).
- B = denso: `ink_density=0.60`, `ink_splats=14`, `ink_spread=32`, `ink_vorticity=22`, `ink_dye_diss=0.28`.
- C = filamentos: `ink_dye_diss=0.24`, `ink_detail=0.35`, `ink_flow=1.15`, `ink_detail` alto.

Run: script inline con `C:\venvs\dev\Scripts\python.exe`.
Expected: 9 PNGs en `F:\TEMP\temp\opencode\ink-params\` (3 candidatos × 3 fondos) + una hoja antes/después.

- [ ] **Step 2: Aprobación visual del usuario**

Mostrar las imágenes con `read` y preguntar qué candidato (A/B/C o ajuste) pasa a default. **No continuar sin respuesta.**

- [ ] **Step 3: Fijar defaults y golden**

- Aplicar los valores elegidos a las constantes de `app/liquid_ink.py` y a los defaults de `Preset`/`RenderSpec`/schema/UI (deben coincidir).
- Ejecutar `liquid_ink(_tsolid((90,60,120),24,24),1.0,seed=0x1CE,progress=None)` y actualizar el hash de `test_ink_golden_small`.
- Re-ejecutar `test_ink_field_covers_canvas`, `test_ink_has_filament_structure`, `test_ink_is_not_a_single_blob`; si el look aprobado queda fuera de las bandas actuales, ajustar solo el umbral justificado (nunca debilitar la gramática).

- [ ] **Step 4: Docs**

- `MANUAL.md` línea LIQUID: describir Ink con Scale/Flow/Swirl/Density/Splats/Spread/Detail + Advanced.
- `CHANGELOG.md` 2.20.0: entrada en español con el set de parámetros, defaults nuevos, golden actualizado y gates.

- [ ] **Step 5: Gate completo y commit**

```bash
pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov   # EXIT 0
python tools/fuzz_presets.py --cases 120 --seed 7                   # 120 ok
flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py \
       app/ui/panels/liquid.py app/ui/panels/widgets.py \
       app/ui/params_build.py app/preset_model.py app/preset_schema.py \
       app/preset_store.py app/pipeline.py app/services/render_service.py
```

Expected: todo verde. Mostrar diff/resumen y esperar aprobación; luego commit local en español (sin push).
