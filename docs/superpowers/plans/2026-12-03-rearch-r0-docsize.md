# R0 Núcleo Doc-Size Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un solo cálculo de dims autoritativo (`doc_dimensions`) con `Preset.export_size` derivada.

**Architecture:** Pinnes primero que clavan el comportamiento actual; después cada clon delega a `doc_dimensions` sin cambiar redondeos; `export_size` pasa a propiedad `max(canvas_w,h)`.

**Tech Stack:** Python, PySide6 (solo tests), pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-03-rearch-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto (byte-idéntico con flags OFF: P10 luz lineal OFF, P11 ICC OFF).
- Puerta por parte: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` + `tools/fuzz_presets.py --cases 120 --seed 7` + flake8 0 en trackeados.
- `git add` explícito; no `.superpowers/`, no scratch.

## Review Focus

- `custom` 1080x720 no cuadrado sigue dando (1080,720) y no (1080,1080) — pinear en R0-T1.
- Ratio desconocido: `resolve_frame` defaultea a 1:1 y `_main_dims` a (size,size) — pinear que tras unificar ambos dan lo mismo.
- `9:16` legacy inexacto (1688x3000) no cambia — pinear que el refactor no lo "arregla" en silencio.
- `Preset` viejo sin `canvas_w/h` (schema 0) migra igual que hoy — pinear roundtrip.
- `export_size` derivada no rompe `from_dict`/`to_dict` ni `.trakk` — pinear roundtrip.

---

### Task 1: Pinnes de dims (RED antes de mover código)

**Files:**
- Create: `tests/test_docsize_unified.py`
- Consumes: nada nuevo.

**Interfaces:**
- Consumes: `app.canvas.doc_dimensions`, `app.exporter._main_dims`, `app.vector.capped_canvas_dims`, `app.ui.preview_controller` (solo lectura).
- Produces: casos clavados que Task 2 debe mantener verdes.

- [ ] **Step 1: Escribir los tests que clavan el comportamiento actual**

```python
def test_main_dims_agrees_with_doc_dimensions_1_1(): ...
def test_custom_non_square_keeps_wh(): ...
def test_unknown_ratio_fallback_agrees(): ...
def test_legacy_916_rounding_unchanged(): ...
def test_export_size_derived_invariant(): ...
def test_vector_triple_clone_agrees(): ...
```

- [ ] **Step 2: Correr y verificar que pasan con el código actual (son pinnes, no RED funcional)**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_docsize_unified.py -q -p no:cacheprovider --no-cov
```

Esperado: PASS (clavan lo actual; si alguno falla, ajustar el valor al comportamiento real verificado, no al deseado).

- [ ] **Step 3: Commit**

```bash
git add tests/test_docsize_unified.py
git commit -m "test(rearch-r0): pinnes de dims antes de unificar"
```

### Task 2: Unificar cálculo + `export_size` derivada

**Files:**
- Modify: `app/canvas.py`, `app/exporter.py`, `app/vector.py`, `app/mcp.py`, `app/ui/preview_controller.py`, `app/presets.py`, `app/ui/params_controller.py`, `app/ui/export_flow.py`, `app/ui/batch_flow.py`
- Test: `tests/test_docsize_unified.py` + suite existente

**Interfaces:**
- Consumes: pinnes de Task 1.
- Produces: `doc_dimensions(ratio, long_side, canvas_w, canvas_h)` única verdad; `Preset.export_size` propiedad = `max(canvas_w, canvas_h)`; helper único `doc_vector_grid()` para el triple clon vector.

- [ ] **Step 1: Convertir `Preset.export_size` en propiedad derivada con migración en `from_dict`/`apply_preset_obj`/`build_params`**
- [ ] **Step 2: Hacer que `_main_dims`, `_write_legacy_bundle`, triple clon vector y preview `_full_dims`/`document_target` deleguen (sin cambiar redondeos)**
- [ ] **Step 3: Correr pinnes + puerta de la parte**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_docsize_unified.py tests/test_export.py tests/test_ui_export.py tests/test_gaps.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/canvas.py app/exporter.py app/vector.py app/mcp.py app/presets.py app/ui/params_controller.py app/ui/preview_controller.py app/ui/export_flow.py tests/test_docsize_unified.py
```

Esperado: todo verde, flake8 0.

- [ ] **Step 4: Commit + push**

```bash
git add app/canvas.py app/exporter.py app/vector.py app/mcp.py app/presets.py app/ui/params_controller.py app/ui/preview_controller.py app/ui/export_flow.py app/ui/batch_flow.py tests/test_docsize_unified.py
git commit -m "refactor(rearch-r0): dims autoritativos + export_size derivada"
git push origin main
```
