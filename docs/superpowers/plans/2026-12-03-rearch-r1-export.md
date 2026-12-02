# R1 Export Unificado Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un solo camino de export con firma keyword-only única; el canvas vivo siempre manda el tamaño.

**Architecture:** Pinnes de firmas + `init_size` vivo; ruptura migrada en un commit (sin shims, decisión D2 aprobada); quick y diálogo comparten assembly.

**Tech Stack:** Python, PySide6, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-03-rearch-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto (byte-idéntico con flags OFF).
- Puerta por parte: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` + `tools/fuzz_presets.py --cases 120 --seed 7` + flake8 0 en trackeados.
- `git add` explícito; no `.superpowers/`, no scratch.

## Review Focus

- Quick con canvas cambiado exporta el canvas vivo, no prefs viejas — pinear en T1.
- Llamada posicional a `run_export`/`export_full` ya no existe (todo keyword) — pinear que no quedan llamadas posicionales.
- `overwrite` sigue fijado a `rename` en quick — pinear.
- `black_vector` no se pierde en `to_selection` — pinear.
- Diálogo sin prefs (primera vez) propone canvas vivo — pinear.

---

### Task 1: Pinnes de export vivo + firmas

**Files:**
- Create: `tests/test_export_unified.py`
- Consumes: `app/ui/export_flow.py`, `app/ui/export_dialog.py`, `app/services/export_service.py`, `app/ui/workers.py`.

**Interfaces:**
- Consumes: R0 (`preset.export_size` derivada).
- Produces: pinnes que Task 2 mantiene verdes.

- [ ] **Step 1: Escribir tests (quick usa canvas vivo; diálogo ignora `prefs.size`; sin llamadas posicionales)**

```python
def test_quick_uses_live_canvas_not_prefs_size(): ...
def test_dialog_ignores_prefs_size(): ...
def test_no_positional_export_calls(): ...
```

- [ ] **Step 2: Correr y verificar**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_export_unified.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Commit**

```bash
git add tests/test_export_unified.py
git commit -m "test(rearch-r1): pinnes de export vivo + firmas"
```

### Task 2: Firma keyword-only única + assembly compartido

**Files:**
- Modify: `app/ui/export_flow.py`, `app/services/export_service.py`, `app/ui/workers.py`, `app/ui/export_dialog.py`, `app/export_prefs.py`
- Test: `tests/test_export_unified.py` + suite.

**Interfaces:**
- Consumes: pinnes T1; produce firma única `run_export(*, base, out_dir, selection, gif_opts, overwrite, size, format, quality, mp4, mp4_size, webp, apng, tiff, social, dpi, icc, sep, sep_trap, sp404, clip)` keyword-only y mismo orden en `export_full`/`ExportWorker`/`ExportDialog`.

- [ ] **Step 1: Migrar las 4 firmas a keyword-only con el mismo orden + assembly compartido quick/diálogo**
- [ ] **Step 2: Puerta de la parte**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/ui/export_flow.py app/services/export_service.py app/ui/workers.py app/ui/export_dialog.py app/export_prefs.py tests/test_export_unified.py
```

- [ ] **Step 3: Commit + push**

```bash
git add app/ui/export_flow.py app/services/export_service.py app/ui/workers.py app/ui/export_dialog.py app/export_prefs.py tests/test_export_unified.py
git commit -m "refactor(rearch-r1): export keyword-only unico + canvas vivo"
git push origin main
```
