# LIQUID morpho/ink visibles — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que `morpho` e `ink` llenen el frame y se noten de verdad a `amount 1.0`, sin tocar pipeline, preset, UI ni dependencias.

**Architecture:** Morpho pasa de **un** cuadrado semilla central a una rejilla determinista **6×6**; ink pasa de **6** a **20** splats y expone `splats=` en `ink_dye` para que los tests de muros sigan pudiendo aislar una región. El acoplamiento tonal (lift multiplicativo, "gris sigue gris") y toda la plomería existente quedan intactos.

**Tech Stack:** numpy, Pillow, pytest (sin deps nuevas).

**Spec:** `docs/superpowers/specs/2026-12-05-liquid-sim-design.md` (motores originales). Este plan fija el delta de visibilidad con las medidas de la sección siguiente.

## Medidas que justifican el cambio

Imagen sintética tipo foto de 900×900, `amount=1.0`, comparada contra el render sin el motor:

| caso | cobertura del campo (>0.2) | píxeles con diff >8 |
|---|---|---|
| morpho actual (1 semilla, 384/200) | 1.6 % | 2.9 % |
| morpho rejilla 6×6 (384/200) | 29.6 % | 38.2 % |
| ink actual (6 splats, 224/60) | 18.0 % | 10.1 % |
| ink 20 splats (224/60) | 63.1 % | 20.6 % |

Caso plano 128 gris a 160×160 (`liquid_*` directo): morpho pasa de 4.5 % a **91.4 %** de píxeles con diff >8; ink sube el diff medio de 17.0 a 28.6. La rejilla 6×6 ya cubre 24 % a los 30 pasos, así que **no** hace falta tocar `MORPHO_ANIM_STEPS` (120 sigue bastando).

## Global Constraints

- Offline, 0 dependencias nuevas (numpy/Pillow/pytest ya presentes).
- float32 en la simulación; uint8 H×W×3 in/out; código y docstrings en inglés, docs/commits en español.
- `amount 0` = byte-idéntico a la entrada; `progress=None` = pico estático; determinista por semilla.
- `tests/reference_hashes.json` no se toca (solo pinean motores de dither). Los goldens LIQUID viven en `tests/test_liquid.py` y **sí** se actualizan aquí, de forma deliberada y verificada.
- Gate por tarea: `$env:QT_QPA_PLATFORM='offscreen'`; `C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov` (EXIT 0); `C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7`; `C:\venvs\dev\Scripts\python.exe -m flake8 --max-line-length=120` sobre los archivos tocados.
- `git add` explícito; commit por tarea; **NO push** (el controller pushea tras la revisión). Nunca commitear `.superpowers/`, `PRODUCT.md`, `DESIGN.md`, `.impeccable/` ni estos planes/specs untracked.

## Review Focus

1. Canvas 4×4 (rejilla 6×6 más grande que la imagen) → sin crash, salida finita y del tamaño pedido.
2. Canvas 24×24 de los goldens (semillas de 1 px) → determinista y estable entre ejecuciones.
3. Canvas no cuadrado 97×61 → todas las semillas dentro de límites, forma de salida intacta.
4. Canvas 3000×3000 → la rejilla de semillas vive en la malla acotada (384/224); el coste no crece con el canvas.
5. Frame 0 de animación (`progress=0`) → ya muestra semillas (morpho) y splats (ink), no una identidad; el ping-pong sigue cerrando el loop.
6. Tests de muros de ink con `splats=6` → el default de producción sigue siendo 20 y el caso forzado no comparte estado de caché.

---

### Task 1: Morpho con rejilla 6×6

**Files:**
- Modify: `app/liquid_morpho.py:28-30` (constantes), `app/liquid_morpho.py:85-99` (`_initial_state`), `app/liquid_morpho.py:135-143` (docstring de `morpho_field`).
- Test: `tests/test_liquid.py` (sección morpho, tras `test_morpho_flat_input_finite`).
- Modify: `CHANGELOG.md:11` (entrada 2.20.0).

**Interfaces:**
- Consumes: `morpho_field(h, w, preset="coral", seed=0xBEEF, steps=MORPHO_STILL_STEPS)`, `liquid_morpho(...)` (sin cambios de firma).
- Produces: `MORPHO_SEED_GRID: int = 6`, `MORPHO_SEED_DIV: int = 16`; `_initial_state(sh: int, sw: int, s: int) -> tuple[np.ndarray, np.ndarray]` con la misma firma y la clave de caché `(F, k, sh, sw, s)` intacta.

- [ ] **Step 1: Escribir los tests que fallan** en `tests/test_liquid.py`, después de `test_morpho_flat_input_finite`:

```python
def test_morpho_seeds_cover_canvas_at_step_zero():
    from app.liquid_morpho import morpho_field

    field = morpho_field(256, 256, preset="coral", seed=0xBEEF, steps=0)
    assert float((field > 0.5).mean()) > 0.05


def test_morpho_field_covers_canvas():
    from app.liquid_morpho import morpho_field

    field = morpho_field(256, 256, preset="coral", seed=0xBEEF, steps=200)
    assert float((field > 0.2).mean()) > 0.15


def test_morpho_visible_on_flat_gray():
    import numpy as _np

    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((128, 128, 128), 160, 160), 1.0, progress=None)
    diff = _np.abs(_np.asarray(out, dtype=_np.int16) - 128)
    assert float((diff > 8).mean()) > 0.20
```

- [ ] **Step 2: Ejecutar y comprobar que fallan**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k "seeds_cover_canvas or field_covers_canvas or visible_on_flat_gray"`

Expected: 3 FAILED. Los valores actuales medidos son 1.56 % (>0.5 en step 0), 2.42 % (>0.2 a 200 pasos) y 4.45 % (diff >8), todos por debajo de los umbrales.

- [ ] **Step 3: Implementar la rejilla** en `app/liquid_morpho.py`

Constantes junto a las existentes:

```python
MORPHO_SIM_SIDE = 384
MORPHO_STILL_STEPS = 200
MORPHO_ANIM_STEPS = 120
MORPHO_SEED_GRID = 6
MORPHO_SEED_DIV = 16
```

Sustituir el cuerpo de `_initial_state` por:

```python
def _initial_state(sh: int, sw: int, s: int) -> tuple[np.ndarray, np.ndarray]:
    """Step-0 state (u, v) with a jittered grid of seeded squares.

    The grid is MORPHO_SEED_GRID x MORPHO_SEED_GRID (clamped so every
    square fits), each square side = min(sh, sw) // MORPHO_SEED_DIV
    (at least 1 px). One center seed only covered ~1.5% of the frame;
    the grid makes the reaction-diffusion pattern span the canvas.
    """
    rng = np.random.default_rng(s)
    u = np.ones((sh, sw), dtype=np.float32)
    v = np.zeros((sh, sw), dtype=np.float32)
    side = max(1, min(sh, sw) // MORPHO_SEED_DIV)
    grid = max(1, min(MORPHO_SEED_GRID, sh // side, sw // side))
    for gy in range(grid):
        for gx in range(grid):
            cy = int((gy + 0.5) * sh / grid)
            cx = int((gx + 0.5) * sw / grid)
            y0 = max(0, min(sh - side, cy - side // 2))
            x0 = max(0, min(sw - side, cx - side // 2))
            v[y0:y0 + side, x0:x0 + side] = (
                0.95 + 0.05 * rng.random((side, side)).astype(np.float32))
    return u, v
```

Actualizar el docstring de `morpho_field` para decir que el init es `u=1 + v=0` con una rejilla 6×6 de cuadrados `v≈1` (lado `min_dim//16`, mínimo 1 px, jitter por celda).

- [ ] **Step 4: Verificar que pasan los tests nuevos y la sección morpho**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k morpho`

Expected: PASS. `test_morpho_seeds_cover_canvas_at_step_zero` debe dar ~14.1 % y `test_morpho_field_covers_canvas` ~43.9 % a 256×256.

- [ ] **Step 5: Actualizar el golden de morpho**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py::test_morpho_golden_small -q -p no:cacheprovider --no-cov`

Expected: FAIL mostrando el sha256 nuevo. Copiar ese digest al assert de `test_morpho_golden_small`. Volver a ejecutar dos veces seguidas y comprobar que pasa ambas (determinismo + caché de continuación).

- [ ] **Step 6: CHANGELOG**

Añadir al bullet LIQUID sim de `CHANGELOG.md:11`:

> Morpho siembra ahora una rejilla 6×6 (antes un único cuadrado central): el patrón pasa de ~1.5 % a ~30 % de cobertura del frame y se aprecia a amount 1.0; el coste de simulación no cambia (misma malla acotada).

- [ ] **Step 7: Gate de la tarea**

Run:
```
$env:QT_QPA_PLATFORM='offscreen'
C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\python.exe -m flake8 --max-line-length=120 app/liquid_morpho.py tests/test_liquid.py
```
Expected: pytest EXIT 0, fuzz `ok` con 120 casos, flake8 sin salida.

- [ ] **Step 8: Commit**

```bash
git add app/liquid_morpho.py tests/test_liquid.py CHANGELOG.md
git commit -m "fix(liquid): morpho siembra 6x6 para que el patron llene el frame"
```

NO push.

---

### Task 2: Ink con 20 splats

**Files:**
- Modify: `app/liquid_ink.py:29-36` (constante), `app/liquid_ink.py:191-215` (`_initial_state`), `app/liquid_ink.py:231-262` (`ink_dye`), docstrings del módulo/entradas.
- Test: `tests/test_liquid.py`: `test_ink_walls_block_flow` y `test_ink_walls_block_flow_negative_control` (pasar `splats=6`), nuevo test de cobertura, golden de ink.
- Modify: `CHANGELOG.md:11`.

**Interfaces:**
- Consumes: `sample_blobs(h, w, n, seed)` de `app.liquid_fields`.
- Produces: `_INK_SPLATS: int = 20`; `ink_dye(h, w, seed, steps, walls=None, splats: int | None = None) -> np.ndarray` (`None` → `_INK_SPLATS`); `_initial_state(h, w, s, wall, splats)`.

- [ ] **Step 1: Escribir el test que falla** en `tests/test_liquid.py`, después de `test_ink_odd_canvas_shape`:

```python
def test_ink_field_covers_canvas():
    from app.liquid_ink import ink_dye

    dye = ink_dye(224, 224, 0x1CE, 60)
    span = float(dye.max()) - float(dye.min())
    field = (dye - float(dye.min())) / span
    assert float((field > 0.2).mean()) > 0.40
```

- [ ] **Step 2: Ejecutar y comprobar que falla**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py::test_ink_field_covers_canvas -q -p no:cacheprovider --no-cov`

Expected: FAIL con cobertura ~18 % (6 splats), por debajo de 0.40.

- [ ] **Step 3: Implementar los 20 splats** en `app/liquid_ink.py`

Constante:

```python
_INK_SPLATS = 20
```

`_initial_state` recibe el número de splats y lo usa en los tres consumos (`sample_blobs`, `rng.choice`, `rng.uniform`):

```python
def _initial_state(h: int, w: int, s: int, wall: np.ndarray,
                   splats: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Step-0 state (u, v, dye) with the seeded splats already applied."""
    n = max(1, int(splats))
    u = np.zeros((h, w), dtype=np.float32)
    v = np.zeros((h, w), dtype=np.float32)
    dye = np.zeros((h, w), dtype=np.float32)
    centers, radii, _phi = sample_blobs(h, w, n, s)
    rng = np.random.default_rng(s)
    signs = rng.choice(np.array([-1.0, 1.0], dtype=np.float32), size=n)
    gains = rng.uniform(0.5, 1.0, size=n).astype(np.float32)
    # ... resto del cuerpo actual, sin cambios ...
```

`ink_dye` gana el parámetro y lo mete en la clave de caché:

```python
def ink_dye(h, w, seed, steps, walls=None, splats: int | None = None) -> np.ndarray:
    """Baked dye field (float32 HxW): seeded splats + N inviscid steps.

    splats=None uses _INK_SPLATS (20). Tests that need to isolate a
    region pass a smaller count.
    """
    ...
    n_splats = _INK_SPLATS if splats is None else max(1, int(splats))
    wall = _coerce_walls(walls, h, w)
    key = (h, w, s, n_splats, _wall_fingerprint(wall))
    ...
    u, v, dye = _initial_state(h, w, s, wall, n_splats)
```

- [ ] **Step 4: Ajustar los tests de muros**

En `test_ink_walls_block_flow` y en `test_ink_walls_block_flow_negative_control`, pasar `splats=6` a cada llamada de `ink_dye` (el seed 1350 sigue aislando los splats a la izquierda del muro). No cambiar las aserciones.

- [ ] **Step 5: Verificar la sección ink**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py -q -p no:cacheprovider --no-cov -k ink`

Expected: PASS, incluido `test_ink_field_covers_canvas` con ~63 %.

- [ ] **Step 6: Actualizar el golden de ink**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_liquid.py::test_ink_golden_small -q -p no:cacheprovider --no-cov`

Expected: FAIL mostrando el sha256 nuevo. Copiarlo a `test_ink_golden_small` y ejecutar dos veces para confirmar estabilidad.

- [ ] **Step 7: CHANGELOG**

Añadir al mismo bullet LIQUID sim:

> Ink usa 20 splats (antes 6): la cobertura del campo sube de ~18 % a ~63 % con el mismo coste de simulación; `ink_dye` acepta `splats=` para los tests de muros.

- [ ] **Step 8: Gate de la tarea**

Run:
```
$env:QT_QPA_PLATFORM='offscreen'
C:\venvs\dev\Scripts\python.exe -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\python.exe -m flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py
```
Expected: pytest EXIT 0, fuzz ok (120), flake8 sin salida.

- [ ] **Step 9: Verificación visual (evidencia, sin commit)**

Renderizar 900×900 tipo foto con `pre_morpho=1.0` e `pre_ink=1.0` por separado, guardar PNGs en `F:\TEMP\temp\opencode\liquid-after\` y reportar la tabla cobertura/diff. Expected: morpho >25 % de cobertura de campo y >25 % de píxeles con diff >8; ink >50 % de cobertura y >15 % de píxeles con diff >8.

- [ ] **Step 10: Commit**

```bash
git add app/liquid_ink.py tests/test_liquid.py CHANGELOG.md
git commit -m "fix(liquid): ink usa 20 splats y mantiene los muros testeables"
```

NO push.
