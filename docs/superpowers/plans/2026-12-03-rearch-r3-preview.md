# R3 Preview/Anim Unificados Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un solo `to_canvas` + redondeos intactos + cachés con fachada coherente.

**Architecture:** Sin cambiar ningún redondeo; `preview_controller` delega al pipeline real; `mp4` exact solo donde ya existe; 4 cachés tras una fachada con claves coherentes.

**Tech Stack:** Python, PySide6, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-03-rearch-design.md`

## Global Constraints

- Offline, sin deps; commits en español; flake8 120.
- Export/preview intactos (sin cambios de redondeo).
- Puerta por parte: suite `not slow` + fuzz 120/seed 7 + flake8 0.
- `git add` explícito.

## Review Focus

- `contain` en preview ya no sobreestima vs pipeline — pinear.
- Still y anim con mismo preset dan mismo crop — pinear.
- `9:16` 1080 mp4 sigue dando 594x1056 (exact ya existente) — pinear sin cambiar.
- Caché invalidada al cambiar receta/dims — pinear.
- Upscale display sigue NEAREST capped (sin cambios visuales) — suite.

---

### Task 1: Unificar dims + fachada de caché

**Files:**
- Modify: `app/ui/preview_controller.py`, `app/ui/preview_worker.py`, `app/services/render_service.py`, `app/gpu.py`, `app/ui/qt_image.py`, `app/anim/plan.py`, `app/anim/frames.py`
- Test: `tests/test_preview_unified.py` (nuevo)

- [ ] **Step 1: Tests (contain capa igual que pipeline; still==anim crop; mp4 exact intacto; invalidación)**

```python
def test_contain_matches_pipeline(): ...
def test_still_anim_same_crop(): ...
def test_mp4_exact_unchanged(): ...
def test_cache_invalidates_on_recipe_change(): ...
```

- [ ] **Step 2: Delegar dims al pipeline + fachada de caché (claves coherentes, sin cambiar redondeos)**
- [ ] **Step 3: Puerta + commit + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_preview_unified.py tests/test_ui_export.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/preview_controller.py app/services/render_service.py app/gpu.py app/anim/plan.py
git add app/ui/preview_controller.py app/ui/preview_worker.py app/services/render_service.py app/gpu.py app/ui/qt_image.py app/anim/plan.py app/anim/frames.py tests/test_preview_unified.py
git commit -m "refactor(rearch-r3): preview/anim unificados sin cambiar redondeos"
git push origin main
```
