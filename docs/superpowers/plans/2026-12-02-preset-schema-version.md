# Preset Schema Version Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Los presets llevan `"schema": 1`; los viejos migran igual que hoy y los futuros cargan lo conocido sin elevar.

**Architecture:** Constante `SCHEMA_VERSION = 1` en `app/presets.py`; `to_dict` añade la clave, `from_dict` la lee (`0` = legacy → migración canvas existente; `>1` = best-effort sin elevar); verificación de que toda lectura de presets persistidos pasa por `from_dict`; tests en `tests/test_presets.py`.

**Tech Stack:** Python stdlib, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-preset-schema-version-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; presets de usuario, `.trakk` y sesión siguen cargando.
- `git add` explícito; no `.superpowers/`.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- `to_dict` con `"schema"` no rompe asserts exactos de dicts en la suite (actualizar, no borrar).
- Ninguna lectura directa de dicts de preset fuera de `from_dict` (grep `preset_dict`/`load_preset`/sesión: todo pasa por el migrador).
- `schema` futuro desconocido carga best-effort — nunca eleva por la versión (solo `validate()` puede elevar, como hoy).
- La migración legacy `0 → 1` (canvas W/H) se comporta igual que hoy para dicts sin `schema`.
- `.trakk` viejos (preset_dict sin schema) abren sin cambios en `app/trakk.py`.

---

### Task 1: `SCHEMA_VERSION` + `to_dict`/`from_dict` + tests

**Files:**
- Modify: `app/presets.py` (constante + `to_dict` + `from_dict` + docstring cadena `0 → 1`)
- Test: `tests/test_presets.py` (añadir `test_preset_schema_*`)

**Interfaces:**
- Consumes: `FIELDS`, `_coerce`, `_field_default`, migración canvas existente (`app.canvas.doc_dimensions`).
- Produces: `SCHEMA_VERSION: int = 1`; `to_dict() -> dict` con `"schema"`; `from_dict(d) -> Preset` tolerante.

- [ ] **Step 1: Write the failing tests**

```python
def test_preset_schema_roundtrip():
    from app.presets import Preset, SCHEMA_VERSION
    d = Preset().to_dict()
    assert d["schema"] == SCHEMA_VERSION == 1
    assert Preset.from_dict(d).to_dict() == d  # idempotente

def test_preset_schema_legacy_migrates():
    from app.presets import Preset
    d = Preset().to_dict(); d.pop("schema"); d.pop("canvas_w"); d.pop("canvas_h")
    p = Preset.from_dict(d)  # no eleva; canvas_w/h reconstruidos como hoy
    assert p.canvas_w > 0 and p.canvas_h > 0

def test_preset_schema_future_best_effort():
    from app.presets import Preset
    d = Preset().to_dict(); d["schema"] = 99
    p = Preset.from_dict(d)  # carga lo conocido, no eleva
    assert p.validate() is None or True  # el implementador pine el contrato real de validate()
```

(El implementador fija la última aserción según lo que `validate()` devuelva hoy — leerla antes, no adivinar.)

- [ ] **Step 2: Run tests to verify they fail** — FAIL (`SCHEMA_VERSION` / `"schema"` no existen).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_presets.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Implement en `app/presets.py`**

`SCHEMA_VERSION = 1` a nivel de módulo. `to_dict`: `d["schema"] = SCHEMA_VERSION` tras el loop de FIELDS. `from_dict`: `schema = d.get("schema", 0)`; si `0`, ejecuta el bloque legacy canvas existente; si `> SCHEMA_VERSION`, sigue (best-effort, sin warning ruidoso: los campos conocidos mandan y `validate()` cierra). Docstring breve de la cadena `0 → 1`. Grep de lecturas directas: `preset_dict`, `load_preset`, sesión (`export_prefs.last_preset`): todas deben pasar por `from_dict` (si alguna construye `Preset(**dict)` directo, migrarla).

- [ ] **Step 4: Run tests to verify they pass** (fichero + fuzz + suites que comparan dicts)

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_presets.py tests/test_preset_fuzz.py tests/test_trakk.py tests/test_session.py -q -p no:cacheprovider --no-cov
```

Expected: PASS (si un assert exacto de dict rompe por la clave nueva, actualizarlo al dict con `"schema"`, no borrarlo).

- [ ] **Step 5: Commit**

```bash
git add app/presets.py tests/test_presets.py
git commit -m "feat(presets): schema version 1 (legacy migra, futuro best-effort)"
```

### Task 2: Docs + puerta + push

**Files:**
- Modify: `docs/DEVELOPMENT.md` (sección presets: cadena de migraciones), `CHANGELOG.md`, `ROADMAP.md`

- [ ] **Step 1: Docs** — DEVELOPMENT: dónde vive `SCHEMA_VERSION` y regla (toda lectura por `from_dict`; bump + migración al añadir/cambiar campos). CHANGELOG entrada en curso. ROADMAP: tachar ítem.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add docs/DEVELOPMENT.md CHANGELOG.md ROADMAP.md docs/superpowers/plans/2026-12-02-preset-schema-version.md docs/superpowers/specs/2026-12-02-preset-schema-version-design.md
git commit -m "docs(presets): cadena de migraciones schema 1"
git push origin main
```
