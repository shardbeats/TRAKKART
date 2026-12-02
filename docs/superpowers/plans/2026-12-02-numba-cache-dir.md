# NUMBA_CACHE_DIR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** La caché en disco de numba sobrevive entre arranques en el .exe instalado y la portable.

**Architecture:** Helper `ensure_numba_cache_dir()` en `app/accelerate.py` (stdlib + `get_data_dir`, nunca importa numba) llamado lo primero en los tres entry points (`main.py::main`, `app/cli.py::run_cli`, `app/mcp.py::run_mcp`); respeta `NUMBA_CACHE_DIR` predefinida y nunca eleva.

**Tech Stack:** Python stdlib (`os`, `pathlib`), `app/paths.py::get_data_dir`, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-numba-cache-dir-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; arranque/tests nunca bloqueados (try/except en entry points).
- `git add` explícito; no `.superpowers/`.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- El helper no importa numba ni nada que lo importe — va antes del primer `njit`; un import aquí anula el valor del warmup perezoso.
- `NUMBA_CACHE_DIR` definida por el usuario manda — nunca se sobrescribe.
- Data dir no escribible (instalado sin permiso): no eleva, no deja env a medias, numba sigue funcionando sin caché.
- La llamada en entry points es lo primero útil (antes de `setup_logging`, warmup thread y cualquier render).
- Doble llamada / segundo arranque en el mismo proceso es idempotente.

---

### Task 1: `ensure_numba_cache_dir()` + tests

**Files:**
- Modify: `app/accelerate.py` (añadir helper + export en `__all__`)
- Test: `tests/test_accelerate.py` (añadir `test_numba_cache_dir_*`)

**Interfaces:**
- Consumes: `app.paths.get_data_dir` (respeta `TRAKKART_DATA_DIR`; el conftest ya aísla).
- Produces: `ensure_numba_cache_dir(data_dir: Path | str | None = None) -> Path`.

- [ ] **Step 1: Write the failing tests**

```python
def test_numba_cache_dir_respects_existing_env(monkeypatch, tmp_path):
    monkeypatch.setenv("NUMBA_CACHE_DIR", str(tmp_path / "mine"))
    from app.accelerate import ensure_numba_cache_dir
    assert ensure_numba_cache_dir() == tmp_path / "mine"

def test_numba_cache_dir_creates_under_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("NUMBA_CACHE_DIR", raising=False)
    monkeypatch.setenv("TRAKKART_DATA_DIR", str(tmp_path))
    from app.accelerate import ensure_numba_cache_dir
    out = ensure_numba_cache_dir()
    assert out == tmp_path / "numba_cache" and out.is_dir()
    import os
    assert os.environ["NUMBA_CACHE_DIR"] == str(out)

def test_numba_cache_dir_idempotent(monkeypatch, tmp_path):
    ...  # segunda llamada devuelve lo mismo sin elevar

def test_numba_cache_dir_unwritable_never_raises(monkeypatch, tmp_path):
    ...  # data_dir bajo un fichero (no dir): no eleva, env intacto

def test_numba_cache_dir_imports_no_numba():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-c",
        "from app.accelerate import ensure_numba_cache_dir; "
        "ensure_numba_cache_dir(); import sys; "
        "raise SystemExit(1 if 'numba' in sys.modules else 0)"])
    assert r.returncode == 0
```

- [ ] **Step 2: Run tests to verify they fail** — FAIL (`ensure_numba_cache_dir` no definida).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_accelerate.py -q -p no:cacheprovider --no-cov
```

- [ ] **Step 3: Implement `ensure_numba_cache_dir(data_dir=None) -> Path` en `app/accelerate.py`**

Con env definido y no vacío → `return Path(env)` sin tocar nada. Sin env → `target = (Path(data_dir) if data_dir else get_data_dir()) / "numba_cache"` (import perezoso de `get_data_dir` dentro de la función para no acoplar imports de módulo); `mkdir(parents=True, exist_ok=True)`; `os.environ["NUMBA_CACHE_DIR"] = str(target)`. `OSError` en mkdir → no toca el env, devuelve `target`. Añadir a `__all__`.

- [ ] **Step 4: Run tests to verify they pass**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_accelerate.py -q -p no:cacheprovider --no-cov
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/accelerate.py tests/test_accelerate.py
git commit -m "feat(numba): helper NUMBA_CACHE_DIR al data dir (respeta env, nunca eleva)"
```

### Task 2: Cablear los tres entry points

**Files:**
- Modify: `main.py`, `app/cli.py`, `app/mcp.py`

**Interfaces:**
- Consumes: `app.accelerate.ensure_numba_cache_dir` (Task 1).
- Produces: (ninguna; efecto lateral al arrancar).

- [ ] **Step 1: Añadir la llamada lo primero en cada entry**

`main.py::main()`: antes de `setup_logging()`. `app/cli.py::run_cli()`: primera línea útil. `app/mcp.py::run_mcp()`: primera línea útil. Patrón idéntico:

```python
try:
    from app.accelerate import ensure_numba_cache_dir
    ensure_numba_cache_dir()
except Exception:  # noqa: BLE001
    pass
```

En `main.py` el import top-level de `app.__version__` se queda (no toca numba); la llamada va dentro de `main()`.

- [ ] **Step 2: Verificar arranque headless + GUI-import sin numba**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe main.py --cli --list-presets 2>&1 | Select-Object -First 3
C:\venvs\dev\Scripts\python.exe -c "import main; print('import ok')"
```

Expected: el CLI lista presets (EXIT 0); importar `main` no eleva ni importa numba.

- [ ] **Step 3: flake8 + commit**

```bash
C:\venvs\dev\Scripts\flake8 --max-line-length=120 main.py app/cli.py app/mcp.py app/accelerate.py
git add main.py app/cli.py app/mcp.py
git commit -m "feat(numba): redirige caché al data dir en GUI/CLI/MCP"
```

### Task 3: Docs + puerta + push

**Files:**
- Modify: `CHANGELOG.md`, `docs/DEVELOPMENT.md` (nota caché numba donde hable del warmup/aceleración), `ROADMAP.md`

- [ ] **Step 1: Docs** — CHANGELOG entrada `[2.20.0]` (o versión en curso): caché numba persistente en instalado/portable. DEVELOPMENT: una línea (dónde escribe numba ahora + que `NUMBA_CACHE_DIR` del usuario manda). ROADMAP: tachar ítem.

- [ ] **Step 2: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add CHANGELOG.md docs/DEVELOPMENT.md ROADMAP.md docs/superpowers/plans/2026-12-02-numba-cache-dir.md docs/superpowers/specs/2026-12-02-numba-cache-dir-design.md
git commit -m "docs(numba): caché persistente + puerta"  # solo si hay cambios pendientes de docs
git push origin main
```
