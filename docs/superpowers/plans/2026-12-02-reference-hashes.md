# Reference Hashes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cada motor pinea su salida canónica en `reference_hashes.json`; `BLESS=1` re-bendice a decisión humana; la puerta falla ante cambios de píxeles involuntarios.

**Architecture:** `tests/test_reference_hashes.py` (itera `METHODS`, render 32px + `SLIME`, sha256 de `tobytes`, compara o regenera según `BLESS`) + `tests/reference_hashes.json` commiteado + docs en DEVELOPMENT/QA/ROADMAP/CHANGELOG.

**Tech Stack:** Python, hashlib (stdlib), Pillow, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-reference-hashes-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; `not slow` (corre en la puerta).
- Mismo hash con y sin numba (contrato bit-identical; si difiere, investigar, no duplicar hashes).
- `git add` explícito; no `.superpowers/`, no scratch.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- Sin `BLESS` el test COMPARA y falla listando motores (no regenera en silencio jamás).
- Con `BLESS=1` regenera, imprime el diff (qué cambió) y pasa; el JSON resultante se commitea a mano, nunca en la puerta.
- Un solo hash por motor (config canónica); sin hardcodear la lista (itera `METHODS`).
- Determinismo verificado: doble pasada idéntica + (si hay numba en el venv) mismo hash forzando fallback numpy (vía `_NUMBA=False` o sin numba) — el implementador lo demuestra.
- Tiempo total <60s para no romper la puerta.

---

### Task 1: Test + bless + JSON inicial

**Files:**
- Create: `tests/test_reference_hashes.py`, `tests/reference_hashes.json`
- Test: (el fichero es el test)

**Interfaces:**
- Consumes: `app.dither.METHODS` + `apply_method`, `app.palettes.PALETTES`.
- Produces: `test_reference_hashes()` (+ bless por env), `tests/reference_hashes.json`.

- [ ] **Step 1: Write the test (comparación; el JSON aún no existe)**

```python
import hashlib, json, os
import pytest
from app.dither import METHODS, apply_method
from app.palettes import PALETTES

def _img(size=32): ...  # determinista, mismo patrón que humo/dither

def test_reference_hashes(tmp_path):
    ...  # BLESS=1 → regenera JSON del repo + imprime diff + pasa; si no → carga JSON, compara, falla listando
```

(El implementador fija detalles: shape exacto del JSON `{method: hex}`, ruta del JSON resuelta desde `__file__`, mensaje de fallo. TDD adaptado: primero el test comparando contra JSON vacío/inexistente → falla; luego bless inicial.)

- [ ] **Step 2: Run test to verify it fails** — FAIL (JSON ausente).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Bless inicial + verificación de determinismo**

```bash
$env:BLESS='1'; C:\venvs\dev\Scripts\python.exe -m pytest tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov  # genera
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov  # compara: PASS
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_reference_hashes.py -q -p no:cacheprovider --no-cov  # doble pasada: PASS idéntico
```

Más prueba backend: con numba disponible, forzar fallback numpy (monkeypatch `app.accelerate._NUMBA=False` en una pasada ad hoc, NO en el test final) y confirmar mismos hashes; documentar el resultado en el report.

- [ ] **Step 4: Commit (test + JSON)**

```bash
git add tests/test_reference_hashes.py tests/reference_hashes.json
git commit -m "test(hashes): pines de referencia por motor + bless"
```

### Task 2: Docs + puerta + push

**Files:**
- Modify: `docs/DEVELOPMENT.md` (dónde viven, cómo bendecir, cuándo re-bless), `QA.md` (gate), `ROADMAP.md` (hashes → done), `CHANGELOG.md` (entrada en curso)

- [ ] **Step 1: Docs** — DEVELOPMENT sección (JSON + `BLESS=1` + regla: mirar el diff antes de commitear el JSON; re-bless tras cambio intencional o upgrade Pillow/numpy). QA línea de gate. ROADMAP done-note. CHANGELOG entrada.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add docs/DEVELOPMENT.md QA.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-reference-hashes.md docs/superpowers/specs/2026-12-02-reference-hashes-design.md
git commit -m "docs(hashes): workflow bless + puerta"
git push origin main
```

Si el gate falla por causa ajena: reintentar una vez, con el fallo exacto.
