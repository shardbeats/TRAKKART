# Stage cache Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Solo-preview: cambiar el final de la pila no recalcula dither+color.

**Architecture:** `pipeline.render_spec` se parte en `render_base` + `apply_stack` (delegación mecánica, byte-identical); `render_service.render_preview_small` cachea la base (max 2, lock) con clave de contenido + `BASE_FIELDS`; export no toca la caché.

**Tech Stack:** Python, Pillow, numpy, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-stage-cache-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto: `render`/`render_spec`/`render_full` byte-identical; la caché solo vive en `render_preview_small`.
- Base compartida read-only; lock; cota 2; `git add` explícito; no `.superpowers/`.

## Review Focus

- Un campo base fuera de `BASE_FIELDS` pinta stale — el test de bust (cambiar method/paleta/threshold recalcula) lo caza por campo.
- El stack nunca muta la base cacheada — test de doble render con distinto stack + igualdad con render directo.
- La caché no crece sin cota ni rompe hilos — max 2 + lock, test de forma.
- Sin numba / imagen pequeña el comportamiento es el mismo — la caché es agnóstica al backend.
- Export no usa la caché aunque el preset sea el mismo — `render_full` no referencia `_STAGE_CACHE`.

---

### Task 1: Split `render_spec` en base + stack

**Files:**
- Modify: `app/pipeline.py`
- Test: `tests/test_preview_perf.py` (o `tests/test_pipeline.py` si existe el pin mejor)

**Interfaces:**
- Consumes: nada nuevo (reordena código existente: `to_canvas`, `apply_pre`, `gradient_map`, `_grade_posterize`, `resolve_palette`, `apply_method`, `replace_white`, `normalize_stack`, `_apply_fx`).
- Produces: `render_base(img, spec) -> Image`, `apply_stack(base, spec) -> Image`, `BASE_FIELDS: tuple[str, ...]` (para Task 2).

- [ ] **Step 1: Write the failing test**

```python
def test_split_is_byte_identical():
    from app.pipeline import RenderSpec, apply_stack, render_base, render_spec
    spec = RenderSpec(method="floyd", palette="SLIME")
    img = Image.new("RGB", (64, 48), (120, 40, 200))
    assert list(render_spec(img, spec).getdata()) == list(apply_stack(render_base(img, spec), spec).getdata())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_perf.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (nombres no definidos).

- [ ] **Step 3: Implement el split en `app/pipeline.py`**

Corte mecánico: `render_base(img, spec)` = todo `render_spec` hasta `replace_white` incluido; `apply_stack(base, spec)` = el loop `normalize_stack` + `_apply_fx`; `render_spec` = `return apply_stack(render_base(img, spec), spec)`. `BASE_FIELDS`: tupla con los nombres de campo de `RenderSpec` que lee `render_base` (canvas, drift, liquids, pre, grade-duotone/posterize, palette, dither, replace… — el implementador la fija leyendo el cuerpo). Sin cambios de lógica.

- [ ] **Step 4: Run tests**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_perf.py tests/test_pipeline.py tests/test_gif.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: flake8 + commit**

Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/pipeline.py`
Expected: EXIT 0.

```bash
git add app/pipeline.py tests/test_preview_perf.py
git commit -m "perf(stage): parte render_spec en base + stack (byte-identical)"
```

### Task 2: Caché de bases en el preview + docs + puerta

**Files:**
- Modify: `app/services/render_service.py`
- Test: `tests/test_preview_perf.py`
- Modify: `MANUAL.md`, `ROADMAP.md`, `CHANGELOG.md` (una línea cada uno)

**Interfaces:**
- Consumes: `render_base`, `apply_stack`, `BASE_FIELDS` (Task 1), `RenderSpec`, `_downscale_cache_key`.
- Produces: `clear_stage_cache()` (para tests); nada más público.

- [ ] **Step 1: Write the failing tests**

```python
def test_stage_cache_reuses_base_on_stack_only_change(monkeypatch):
    # contar bases: monkeypatch apply_method; dos previews mismo preset salvo stack -> 1 base
def test_stage_cache_busts_on_method_change():
    # cambiar method -> 2 bases, y resultado == render directo
```

(El implementador escribe las aserciones exactas con `render_preview_small` + `Preset`; valores: imagen 64×48, `method="floyd"` vs `"bayer4"`, stacks con distinto orden.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_perf.py -q -p no:cacheprovider --no-cov`
Expected: FAIL.

- [ ] **Step 3: Implement `_STAGE_CACHE` en `app/services/render_service.py`**

`_STAGE_CACHE_MAX = 2`, `_STAGE_CACHE_LOCK`, `_stage_key(img, max_side, spec)` = `(_downscale_cache_key(img, max_side), tuple(getattr(spec, f) para f en BASE_FIELDS con normalización a tipos hasheables))`. `render_preview_small`: downscale → kwargs → `RenderSpec(**kwargs)` → key → miss: `base = render_base(small, spec)`, guardar (evicta oldest); hit: base cacheada → `return apply_stack(base, spec)` (si el stack es vacío/neutro devuelve contenido igual a la base; nunca mutar la base). `clear_stage_cache()` vacía el dict (tests). Export (`render_full`) sin tocar.

- [ ] **Step 4: Docs (una línea cada uno)**

`MANUAL.md`: "El preview cachea la base pre-stack: tocar solo el final de la pila reaplica sin redither." `ROADMAP.md`: marcar caché de etapas hecha. `CHANGELOG.md` bajo `[2.20.0]`: línea de stage cache.

- [ ] **Step 5: Puerta completa + commit + push**

Run: suite `not slow` EXIT 0; fuzz 120 ok; flake8 trackeados 0.

```bash
git add app/services/render_service.py tests/test_preview_perf.py MANUAL.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-stage-cache.md docs/superpowers/specs/2026-12-02-stage-cache-design.md
git commit -m "perf(stage): cache de base pre-stack en preview + docs"
git push origin main
```
