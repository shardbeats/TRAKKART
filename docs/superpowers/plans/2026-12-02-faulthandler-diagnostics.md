# Faulthandler + Diagnóstico Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Los crashes nativos dejan traza y cada error report trae entorno (plataforma, Python, numba sí/no) sin preguntar al usuario.

**Architecture:** Helper `ensure_faulthandler()` en `app/log.py` (stdlib, idempotente) llamado en los tres entry points junto a la pieza 1; bloque `env:` en `format_report` con `find_spec` (sin importar numba), cada línea blindada con `unknown`.

**Tech Stack:** Python stdlib (`faulthandler`, `platform`, `sys`, `importlib.util`, `os`), pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-faulthandler-diagnostics-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; el path de error nunca importa numba ni Qt, nunca hace I/O.
- `git add` explícito; no `.superpowers/`.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- `format_report` con numba ausente/presente dice `missing`/`present` sin importar numba (un import aquí cuesta 0.4s o puede ser la causa del crash).
- Cada línea env está blindada — si `platform.platform()` eleva (raro pero posible), esa línea es `unknown` y el report sobrevive.
- `ensure_faulthandler()` en el .exe frozen sin consola no eleva (try/except) ni abre ficheros.
- El orden `version:` → `env:` → `action:` es estable para que los diffs de reports sean comparables.
- "Copy last error report" no cambia de UX (el bloque viaja dentro del texto).

---

### Task 1: `ensure_faulthandler()` + bloque env en `format_report`

**Files:**
- Modify: `app/log.py` (helper + env + `__all__`)
- Test: `tests/test_log.py` (añadir `test_faulthandler_*`, `test_format_report_env_*`)

**Interfaces:**
- Consumes: nada nuevo (stdlib).
- Produces: `ensure_faulthandler() -> bool`; `format_report` con 5 líneas env tras `version:`.

- [ ] **Step 1: Write the failing tests**

```python
def test_ensure_faulthandler_enabled():
    import faulthandler
    from app.log import ensure_faulthandler
    assert ensure_faulthandler() is True
    assert faulthandler.is_enabled()

def test_format_report_has_env_block():
    from app.log import format_report
    _, text = format_report("test-action", ValueError("boom"))
    for needle in ("platform:", "python:", "frozen:", "numba:", "cpus:"):
        assert needle in text

def test_format_report_numba_missing(monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda *a, **k: None)
    from app.log import format_report
    _, text = format_report("test-action", ValueError("boom"))
    assert "numba: missing" in text

def test_format_report_env_never_breaks_report(monkeypatch):
    import platform
    monkeypatch.setattr(platform, "platform", lambda: 1/0)
    from app.log import format_report
    _, text = format_report("test-action", ValueError("boom"))
    assert "platform: unknown" in text and "ValueError: boom" in text
```

- [ ] **Step 2: Run tests to verify they fail** — FAIL (nombres/líneas no existen).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_log.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Implement en `app/log.py`**

```python
def ensure_faulthandler() -> bool:
    try:
        import faulthandler
        faulthandler.enable()
        return faulthandler.is_enabled()
    except Exception:  # noqa: BLE001
        return False
```

En `format_report`, tras `version:` y antes de `action:`, helper interno `_env_lines() -> list[str]` que devuelve las 5 líneas, cada valor en su propio try/except con fallback `unknown`. numba: `importlib.util.find_spec("numba")` → `present` si no es None. Añadir `ensure_faulthandler` a `__all__`.

- [ ] **Step 4: Run tests to verify they pass**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_log.py -q -p no:cacheprovider --no-cov
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/log.py tests/test_log.py
git commit -m "feat(diag): faulthandler + bloque env en error reports (sin importar numba)"
```

### Task 2: Cablear entry points + docs + puerta + push

**Files:**
- Modify: `main.py`, `app/cli.py`, `app/mcp.py`, `MANUAL.md`, `CHANGELOG.md`, `ROADMAP.md`

**Interfaces:**
- Consumes: `app.log.ensure_faulthandler` (Task 1).
- Produces: (ninguna; efecto lateral al arrancar).

- [ ] **Step 1: Añadir la llamada en cada entry** — mismo patrón try/except que la pieza 1, en la misma zona (primera línea útil de `main()`, `run_cli()`, `run_mcp()`). Si la pieza 1 ya está implementada, fusionar en un solo bloque try con las dos llamadas.

- [ ] **Step 2: Docs** — MANUAL (sección del error report: lista qué trae ahora el bloque env). CHANGELOG entrada en curso. ROADMAP: tachar ítem.

- [ ] **Step 3: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add main.py app/cli.py app/mcp.py MANUAL.md CHANGELOG.md ROADMAP.md docs/superpowers/plans/2026-12-02-faulthandler-diagnostics.md docs/superpowers/specs/2026-12-02-faulthandler-diagnostics-design.md
git commit -m "feat(diag): faulthandler en arranques + docs"
git push origin main
```
