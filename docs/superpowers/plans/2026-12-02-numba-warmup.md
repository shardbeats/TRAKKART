# Numba warmup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La primera preview ED/hue no se congela: warmup en hilo de fondo al arrancar.

**Architecture:** Nueva `warmup()` en `app/accelerate.py` que pre-compila los 3 kernels con dummies de 32px tragando toda excepción; `MainWindow.__init__` la lanza una vez vía `threading.Thread(daemon=True)`. Sin cambios de fallback ni de API.

**Tech Stack:** Python, numpy, numba opcional (lazy), PySide6, pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-numba-warmup-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Nunca eleva: `warmup()` envuelta en try/except total; sin mensajes de estado.
- Hilo `daemon`, una sola vez; no alarga el arranque ni rompe el modo sin numba.
- `git add` explícito; no commitear `.superpowers/`.

## Review Focus

- Sin numba instalado el warmup no hace nada y no rompe nada — test con `_NUMBA=False` que no eleva y no deja `_compiled` a medias.
- Doble llamada a `warmup()` no compila dos veces ni rompe el lock — segunda llamada es no-op barato.
- Importar `app.accelerate` sigue sin importar numba (lazy intacto) — el plan no mueve el import al top.
- El hilo de arranque nunca bloquea ni eleva aunque Qt ya haya cerrado — daemon + try/except en el lanzador.
- Paridad intacta: el warmup no cambia ni un píxel (solo pre-compila) — suite `test_accelerate` + `test_fx_hue` verde.

---

### Task 1: `warmup()` en `app/accelerate.py`

**Files:**
- Modify: `app/accelerate.py`
- Test: `tests/test_accelerate.py`

**Interfaces:**
- Consumes: `_dispatch(name, args)`, `_IMPLS`, `coeffs_to_arrays`, `COEFFS["floyd"]` (solo en test), `has_numba()`.
- Produces: `warmup() -> None` (nuevo, exportado en `__all__`); `start_warmup_thread() -> threading.Thread | None` (lanzador, devuelve el hilo o None si ya corrió).

- [ ] **Step 1: Write the failing test**

```python
def test_warmup_is_silent_without_numba(monkeypatch):
    import app.accelerate as acc
    monkeypatch.setattr(acc, "_NUMBA", False)
    acc._compiled.clear()
    assert acc.warmup() is None  # no eleva, no compila

def test_warmup_precompiles_all_kernels():
    import app.accelerate as acc
    acc._compiled.clear()
    acc.warmup()
    assert set(acc._compiled) >= {"bw", "color", "hue"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_accelerate.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with "warmup not defined" (AttributeError).

- [ ] **Step 3: Implement `warmup() -> None` + `start_warmup_thread()` en `app/accelerate.py`**

Firma exacta; el cuerpo lo escribe el implementador con estos valores fijos: dummies 32px (`lum (32,32) float32`, `arr (32,32,3) float32`, `pal` 2 colores, `src (32,32,3) uint8`), `dys/dx s/wts` de `[(1,0,0.5)]` vía `coeffs_to_arrays`, `threshold=128.0`, `shift=0.1`; todo dentro de un único try/except que traga `Exception`; sin numba retorna `None` sin tocar `_compiled`. `start_warmup_thread()` con guard de una-sola-vez (flag de módulo + `_lock`), crea `threading.Thread(target=warmup, daemon=True)`, `start()`, devuelve el hilo; si ya corrió devuelve `None`; nunca eleva.

- [ ] **Step 4: Run tests to verify they pass**

Run: `C:\venvs\dev\Scripts\python.exe -m pytest tests/test_accelerate.py tests/test_fx_hue.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: flake8 del archivo**

Run: `C:\venvs\dev\Scripts\flake8 --max-line-length=120 app/accelerate.py tests/test_accelerate.py`
Expected: EXIT 0.

- [ ] **Step 6: Commit**

```bash
git add app/accelerate.py tests/test_accelerate.py
git commit -m "feat(warmup): pre-compila kernels numba en fondo al arrancar"
```

### Task 2: Lanzamiento único desde el arranque + docs

**Files:**
- Modify: `app/ui/main_window.py` (una llamada al final de `__init__`, tras `restore`)
- Modify: `MANUAL.md`, `ROADMAP.md`, `CHANGELOG.md` (una línea cada uno)

**Interfaces:**
- Consumes: `app.accelerate.start_warmup_thread` (de Task 1; import perezoso dentro de try/except).
- Produces: nada (efecto lateral al arrancar).

- [ ] **Step 1: Añadir la llamada en `MainWindow.__init__`**

En `app/ui/main_window.py`, tras el bloque `restore` (línea ~226) y antes de `_maybe_first_run()`: try/except con import perezoso `from app.accelerate import start_warmup_thread as _ww`, llamada `_ww()` sin guardar referencia; nunca eleva, sin estado visible. Exacto:

```python
try:
    from app.accelerate import start_warmup_thread as _ww
    _ww()
except Exception:  # noqa: BLE001
    pass
```

- [ ] **Step 2: Docs (una línea cada uno)**

`MANUAL.md` (junto al párrafo del proxy/draft): "El arranque pre-compila los kernels numba en segundo plano (warmup silencioso): la primera preview ED/hue no se congela." `ROADMAP.md` (tech-debt warmup si existe, si no en el bloque de rendimiento): marcar warmup hecho. `CHANGELOG.md`: entrada `## [2.20.1] (sin publicar) — Warmup numba` con 2 líneas. Sin bump de versión en `pyproject`/`__init__` (parche menor dentro de 2.20.0: NO crear 2.20.1 en archivos de versión).

- [ ] **Step 3: Verificación completa**

Run: `$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` EXIT 0; `C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7` 120 ok; `C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)` EXIT 0.

- [ ] **Step 4: Commit + push**

```bash
git add app/ui/main_window.py MANUAL.md ROADMAP.md CHANGELOG.md
git commit -m "feat(warmup): lanza pre-compilacion en fondo + docs"
git push origin main
```
