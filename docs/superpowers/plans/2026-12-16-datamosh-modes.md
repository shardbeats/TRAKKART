# DATAMOSH Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `vsort` / `drip` / `prism` mosh modes and move pixel sort (code + UI) to DATAMOSH with byte-identical legacy output.

**Architecture:** New modes follow the existing `mosh_*` flavor pattern in `app/mosh.py` (numpy, seeded, identity at amount <= 0); the pixel-sort move is a verbatim relocation with thin compat wrappers and unchanged widget names.

**Tech Stack:** Python, numpy + Pillow, PySide6 (UI relocation only).

**Spec:** `docs/superpowers/specs/2026-12-16-datamosh-modes-design.md`

## Global Constraints

- Offline, CPU-local, numpy+Pillow only; no new pip deps.
- GPL-3.0-only: reimplement, copy no code.
- Every mode: identity at amount <= 0, seeded deterministic, `size` scales features with 100 = classic.
- No preset-key renames, no schema renames (only additive oneof), `tests/reference_hashes.json` untouched.
- EN UI strings / tooltips; plan + commits in Spanish.
- Per-commit gate: focused pytest + `flake8 app tests --max-line-length=120`; Qt tests need `$env:QT_QPA_PLATFORM='offscreen'`.

## Review Focus

- Retrato 540x960 + `vsort` a amount 100: expect salida valida del mismo tamaño, sin crash. Test pinned in Task 2.
- 32x32 image + new modes at amount 100 / size 200: expect valid output, no empty-dim crash (min-clamps). Test pinned in Task 2.
- Old preset JSON with `pixelsort=200` renders identical bytes after the move (zero migration). Test pinned in Task 1.
- `gif_frames` with `mosh_mode="vsort"`: expect animated mosh with no fallback to blocks. Test pinned in Task 2.
- `prism` on a grayscale base: expect visible block displacement (luma moves even with no chroma). Test pinned in Task 2.

---

### Task 1: Mover `pixel_sort` a `mosh.py` con compat intacta

**Files:**
- Modify: `app/mosh.py` (append verbatim `pixel_sort`)
- Modify: `app/glitch.py` (thin wrapper, same signature)
- Modify: `app/fx_dispatch.py:109-113` (import from `app.mosh`)
- Test: `tests/test_transitions.py` (existing pixelsort pins)

**Interfaces:**
- Consumes: nothing new.
- Produces: `app.mosh.pixel_sort(img: Image.Image, threshold: int = 0, seed: int = 0x9150) -> Image.Image` for Tasks 2-4; `app.glitch.pixel_sort` keeps working.

- [ ] **Step 1: Confirmar el pin actual en verde**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_transitions.py -q -p no:cacheprovider --no-cov -k "pixelsort or mosh"`
Expected: PASS (baseline antes del traslado).

- [ ] **Step 2: Mover la implementacion verbatim y el wrapper**

Copiar `pixel_sort` de `app/glitch.py:51-89` a `app/mosh.py` sin cambiar ni una linea de logica; en `app/glitch.py` dejar `def pixel_sort(img, threshold=0, seed=0x9150)` que delega a `app.mosh.pixel_sort`; en `app/fx_dispatch.py` cambiar el import a `from app.mosh import pixel_sort`.

- [ ] **Step 3: Test de identidad de bytes tras el traslado**

```python
def test_pixelsort_move_byte_identical():
    from app.mosh import pixel_sort as moved
    from app.glitch import pixel_sort as legacy
    out_moved = moved(_img_glitch(), threshold=200)
    assert _flat_glitch(out_moved) == _flat_glitch(legacy(_img_glitch(), threshold=200))
    assert _flat_glitch(moved(_img_glitch(), threshold=200, seed=7)) != _flat_glitch(moved(_img_glitch(), threshold=200))
```

- [ ] **Step 4: Correr pins + flake8**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_transitions.py tests/test_fx.py tests/test_gaps.py -q -p no:cacheprovider --no-cov` + `C:\venvs\dev\Scripts\python.exe -m flake8 app tests --max-line-length=120`
Expected: PASS + clean.

- [ ] **Step 5: Commit**

```bash
git add app/mosh.py app/glitch.py app/fx_dispatch.py tests/test_transitions.py
git commit -m "refactor: pixel_sort se muda a mosh.py con wrapper compat (bytes identicos)"
```

### Task 2: Tres modos nuevos `vsort` / `drip` / `prism`

**Files:**
- Modify: `app/mosh.py` (3 funciones + `MOSH_MODES`, `_SEEDS`, `_FNS`)
- Modify: `app/preset_schema.py:186-188` (oneof += 3 modos)
- Test: `tests/test_transitions.py` (seccion mosh)

**Interfaces:**
- Consumes: `app.mosh.pixel_sort` (Task 1, como referencia de estilo row-sort), `_scale`, `_SEEDS`.
- Produces: `mosh_vsort`, `mosh_drip`, `mosh_prism` con firma `fn(img: Image.Image, amount: float = 0.0, seed: int, size: int = 100) -> Image.Image`; seeds fijos: vsort `0x7507`, drip `0xD217`, prism `0x9715`.

- [ ] **Step 1: Escribir los tests que fallan**

```python
def test_new_modes_identity_and_determinism():
    from app.mosh import MOSH_MODES, apply_mosh
    for mode in ("vsort", "drip", "prism"):
        assert mode in MOSH_MODES
        assert apply_mosh(_img_mosh(), mode=mode, amount=0) is not None
        a = apply_mosh(_img_mosh(), mode=mode, amount=60)
        assert _flat_mosh(a) == _flat_mosh(apply_mosh(_img_mosh(), mode=mode, amount=60))
        assert _flat_mosh(a) != _flat_mosh(_img_mosh())

def test_vsort_is_columnar():
    from app.mosh import apply_mosh
    img = Image.fromarray((np.arange(64 * 48).reshape(48, 64) % 256).astype(np.uint8), mode="L").convert("RGB")
    assert _flat_mosh(apply_mosh(img, mode="vsort", amount=80)) != _flat_mosh(apply_mosh(img, mode="smear", amount=80))

def test_prism_moves_grayscale_blocks():
    from app.mosh import apply_mosh
    gray = Image.new("RGB", (64, 48), (120, 120, 120))
    assert _flat_mosh(apply_mosh(gray, mode="prism", amount=80)) != _flat_mosh(gray)

def test_new_modes_small_canvas_safe():
    from app.mosh import apply_mosh
    tiny = _img_mosh(32, 32)
    for mode in ("vsort", "drip", "prism"):
        assert apply_mosh(tiny, mode=mode, amount=100, size=200).size == (32, 32)
    big = _img_mosh(540, 960)
    assert apply_mosh(big, mode="vsort", amount=100).size == (540, 960)
```

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_transitions.py -q -p no:cacheprovider --no-cov -k "new_modes or vsort or prism"`
Expected: FAIL (modos no existen; `apply_mosh` cae a `blocks`, el test columnar falla).

- [ ] **Step 2: Implementar las 3 funciones en `app/mosh.py`**

`mosh_vsort`: espejo de `pixel_sort` por columnas (subset de columnas por amount via rng, runs brillantes >128 ordenados con tie-break rotado, `size` escala el numero de columnas). `mosh_drip`: transpuesta de `smear` (offsets suaves a lo largo de x, roll vertical por columna). `mosh_prism`: pocos bloques grandes con desplazamiento grande + split R/B en direcciones opuestas + ganancia de saturacion en el bloque. Registrar en `MOSH_MODES`, `_SEEDS`, `_FNS`; extender el oneof de `preset_schema.py`.

- [ ] **Step 3: Correr tests + Review Focus pins**

Run: mismo comando del Step 1 + `tests/test_gif.py -k "glitch or mosh"` (pipeline `mosh_mode="vsort"` sin fallback) + flake8.
Expected: PASS + clean.

- [ ] **Step 4: Commit**

```bash
git add app/mosh.py app/preset_schema.py tests/test_transitions.py
git commit -m "feat: modos DATAMOSH vsort/drip/prism (deterministas, off-safe)"
```

### Task 3: Mudar los controles de sort a la pagina DATAMOSH

**Files:**
- Modify: `app/ui/panels/grade.py` (quitar filas Sort + seed)
- Modify: `app/ui/panels/studio.py` (nueva seccion "Pixel Sort" en DATAMOSH + tooltip del combo con los 13 sabores)
- Test: `tests/test_ui_render.py`, `tests/test_preview.py`, `tests/test_config.py` (pins existentes de `spn_pixelsort`)

**Interfaces:**
- Consumes: nombres de widgets `spn_pixelsort`, `spn_pixelsort_seed`, `btn_pixelsort_dice` (sin cambios); `MOSH_MODES` de la Task 2 para el tooltip.
- Produces: pagina DATAMOSH completa (combo 13 modos + Sort); nada para Task 4 salvo tooltips.

- [ ] **Step 1: Confirmar pins UI en verde**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_render.py tests/test_config.py -q -p no:cacheprovider --no-cov -k "pixelsort or mosh or fx_pack"`
Expected: PASS (baseline).

- [ ] **Step 2: Mover las filas y actualizar el tooltip**

Recortar las filas Sort/seed de `grade.py` y pegarlas como seccion "Pixel Sort" tras la seccion mosh en `studio.py`, mismos nombres de widgets y mismos textos; tooltip de `cmb_mosh_mode` con los 13 sabores. Sin tocar bindings (`params_bindings.py` usa nombres, no paginas).

- [ ] **Step 3: Correr suite UI tocada + flake8**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_render.py tests/test_preview.py tests/test_config.py tests/test_ui_geometry.py -q -p no:cacheprovider --no-cov` + flake8.
Expected: PASS + clean.

- [ ] **Step 4: Commit**

```bash
git add app/ui/panels/grade.py app/ui/panels/studio.py
git commit -m "refactor: controles Pixel Sort de GRADE a DATAMOSH (mismos widgets)"
```

### Task 4: Manuales ES/EN (modos + receta del look referencia)

**Files:**
- Modify: `MANUAL.md`, `MANUAL_EN.md` (fila DATAMOSH + receta dos pasadas)

**Interfaces:**
- Consumes: nombres finales `vsort/drip/prism` (Task 2), receta corregida del diseno (5.6: dos pasadas, o `pixelsort` + un modo en una).
- Produces: nada (ultima tarea).

- [ ] **Step 1: Actualizar fila DATAMOSH y anadir receta**

ES: modos nuevos con una linea cada uno + receta "look referencia" (pasada 1: `vsort`; pasada 2: `prism`; alternativa en una pasada: `pixelsort` + `prism`). EN: mirror. Sin tocar codigo.

- [ ] **Step 2: Commit**

```bash
git add MANUAL.md MANUAL_EN.md
git commit -m "docs: modos DATAMOSH vsort/drip/prism + receta en MANUAL ES/EN"
```
