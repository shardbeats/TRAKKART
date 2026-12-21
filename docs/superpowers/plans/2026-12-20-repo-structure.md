# Estructura determinista del repo — Plan de implementación (Enfoque A)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dejar el mapa único del repo (`docs/STRUCTURE.md`, `docs/TEST_MAP.md`) y los scripts deterministas `scripts/gate.py`, `scripts/check_secrets.py`, `scripts/check_release.py`, sin mover código ni documentación existente (etapas 3–5 fuera de alcance).

**Architecture:** `scripts/gate.py` contiene la única tabla ejecutable área→tests (targets pytest con `-k` opcional); `docs/TEST_MAP.md` resume esa tabla y remite a `gate.py --list`. Los tres scripts son stdlib-only, cargan rutas con `importlib` desde `tests/test_repo_scripts.py` para sus tests puros, y fijan `QT_QPA_PLATFORM=offscreen` en los subprocess del gate.

**Tech Stack:** Python 3.11+ stdlib (`argparse`, `re`, `subprocess`, `pathlib`), pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-20-repo-structure-design.md`

## Global Constraints

- Offline, sin dependencias pip nuevas; solo stdlib + `git` + pytest/flake8 ya fijados.
- Código y docstrings en inglés; commits en español.
- `tests/reference_hashes.json` byte-idéntico: el gate falla (exit 2, sin correr nada) si está en el diff y falta `--allow-hash-bless`.
- No mover ficheros de `app/`, `docs/`, `tools/` ni `.md` de raíz en este plan (etapas 3–5 con OK separado).
- `STRUCTURE.md` no describe como existentes las subcarpetas futuras de `tools/` (bench/measure/audit/spikes).
- Gate = subset afectado + `flake8 app tests --max-line-length=120`; nunca la suite completa por defecto.

## Review Focus

- Ruta desconocida en el diff → fallback core anunciado, nunca "nada que correr" silencioso (Task 2).
- Diff solo-docs → puerta verde sin pytest, con flake8 (Task 2).
- `tests/reference_hashes.json` tocado sin `--allow-hash-bless` → exit 2 antes de pytest (Task 2).
- Línea añadida con placeholder (`<your-token>`, `example`) → no debe marcar como secreto (Task 3).
- Versión en `app/__init__.py` ausente del encabezado del CHANGELOG → exit 1 (Task 3).

---

### Task 1: Mapa del repo (`STRUCTURE.md` + `TEST_MAP.md` + enlaces)

**Files:**
- Create: `docs/STRUCTURE.md`
- Create: `docs/TEST_MAP.md`
- Modify: `AGENTS.md` (tabla "Topic rules": dos filas nuevas, sin duplicar detalle)

**Interfaces:**
- Produces: rutas citadas por Tasks 2–4 (`docs/STRUCTURE.md`, `docs/TEST_MAP.md`); la tabla área→tests que Task 2 codifica en `scripts/gate.py` (esta task la escribe primero como resumen humano).

- [ ] **Step 1: Escribir `docs/TEST_MAP.md`** con la tabla área → targets (resumen de la del spec, remitiendo a `python scripts/gate.py --list` como fuente ejecutable):

| Área (ruta) | Targets pytest |
|---|---|
| `app/gif.py`, `app/gif_compress.py`, `app/anim/` | `tests/test_gif.py`, `tests/test_gif_compress.py` |
| `app/clip*.py`, `app/video_io.py` | `tests/test_clip.py`, `tests/test_clip_session.py` |
| `app/ui/clip*`, `app/ui/video*`, `app/ui/window_video.py` | `tests/test_ui_video.py -k "video_spec or video_toggle or video_top or video_fps or video_on or video_done or video_start or video_worker"` |
| `app/preset*`, `app/presets.py` | `tests/test_presets.py`, `tests/test_pipeline.py`, `tests/test_reference_hashes.py`, `tests/test_meta_map.py` |
| `app/pipeline.py`, `app/render_params.py` | `tests/test_pipeline.py`, `tests/test_preview.py`, `tests/test_smoke_matrix.py` |
| `app/liquid*`, `app/liquids.py`, `app/accelerate.py`, `app/gpu*.py` | `tests/test_liquid.py`, `tests/test_gpu_parity.py`, `tests/test_numba_parity.py`, `tests/test_ink_resize_kernel.py`, `tests/test_accelerate.py` |
| FX/dither/color (`app/fx*.py`, `app/dither.py`, `app/color*.py`, `app/cmyk.py`, `app/riso.py`, `app/grade.py`, `app/adjust.py`, `app/glitch.py`, `app/mosh.py`) | `tests/test_fx.py`, `tests/test_dither.py`, `tests/test_color.py`, `tests/test_pipeline.py`, `tests/test_reference_hashes.py` |
| `app/services/`, `app/headless.py`, `app/cli.py`, `app/mcp.py` | `tests/test_headless.py`, `tests/test_interfaces.py` |
| `app/exporter.py`, `app/export_writers.py`, `app/export_prefs.py` | `tests/test_export.py`, `tests/test_export_sizes.py`, `tests/test_resolve_out.py` |
| resto de `app/ui/` | `tests/test_window.py`, `tests/test_ui_basics.py`, `tests/test_ux.py` |
| `tests/test_X.py` cambiado | el propio `tests/test_X.py` |
| `scripts/` | `tests/test_repo_scripts.py` |
| `features/` | `tests/test_e2e.py` |
| solo `.md`/docs | — (sin pytest; flake8 sí) |
| desconocido | fallback core: `test_smoke_matrix`, `test_pipeline`, `test_reference_hashes` (con aviso) |

- [ ] **Step 2: Escribir `docs/STRUCTURE.md`** (inglés, como el resto de `docs/` de gobierno): zonas y qué vive en cada una; convenciones de prefijos reales de `app/ui/` (`window_`, `export_flow_`, `*_sections_`, `clip_`, `params_`) y familias de `app/` plano; runtime solo vía `app/paths.py` con la tabla data-dir (`trakkart.db`, `out/`, `clip_proxies/`, `presets/`, `palettes/`) vs assets del repo (`presets/`, `palettes/`, `third_party/`); prohibidos (escribir en raíz del repo, mover `app/` plano, tocar hashes sin BLESS, describir `tools/bench|measure|audit|spikes/` como existentes — son etapa 4 futura); dónde va cada tipo de cambio nuevo (6 pasos de `ARCHITECTURE.md` enlazados, no duplicados).
- [ ] **Step 3: Enlazar desde `AGENTS.md`**: filas en "Topic rules" → `docs/STRUCTURE.md` ("Where things live, naming, prohibitions") y `docs/TEST_MAP.md` ("Per-commit test subset by area"); en "Quality gate", una línea que remite a `scripts/gate.py` tras el bloque de comandos.
- [ ] **Step 4: Verificar enlaces**: cada ruta citada en ambos docs existe (o es futura declarada): `git ls-files docs/STRUCTURE.md docs/TEST_MAP.md` + grep de rutas.
- [ ] **Step 5: Commit** — `docs: mapa del repo y de tests por área — STRUCTURE y TEST_MAP (T1)` + push.

### Task 2: `scripts/gate.py` determinista (TDD)

**Files:**
- Create: `scripts/gate.py`
- Test: `tests/test_repo_scripts.py` (nuevo; carga `scripts/gate.py` con `importlib.util.spec_from_file_location`)

**Interfaces:**
- Consumes: tabla de Task 1.
- Produces: `match_area(relpath: str) -> str`, `TEST_TARGETS: dict[str, list[str]]` (tokens alternos fichero/`-k`/expr), `collect_targets(paths: list[str]) -> tuple[list[list[str]], list[str]]` (targets, avisos), `parse_porcelain(text: str) -> list[str]`, `hash_guard(paths, allow_bless) -> bool`, `main(argv=None) -> int` con flags `--files`, `--list`, `--full`, `--allow-hash-bless`, `--no-flake`.

- [ ] **Step 1: Tests RED** en `tests/test_repo_scripts.py`:

```python
def test_match_area_known_and_fallback(): ...
    # app/clip_session.py -> "clip"; app/ui/clip_export.py -> "clip-ui";
    # ruta inventada "app/zapato.py" -> "core"; "MANUAL.md" -> "docs"
def test_collect_targets_dedupes_and_warns_fallback(): ...
    # dos rutas del área gif -> targets sin duplicar; ruta core -> aviso en lista
def test_docs_only_has_no_pytest_targets(): ...
def test_parse_porcelain_handles_rename_and_quoting(): ...
    # "R  viejo.py -> nuevo.py" y ruta entrecomillada -> toma destino, sin comillas
def test_hash_guard_blocks_unblessed(): ...
    # ["tests/reference_hashes.json"], False -> False; con True -> True
```

- [ ] **Step 2: Ejecutar RED** — `pytest tests/test_repo_scripts.py -q` → FAIL (módulo inexistente).
- [ ] **Step 3: Implementar `scripts/gate.py`**: `RULES` ordenadas (prefijo posix → área) según Task 1; `tests/test_X.py` → área `"self"` con target = la propia ruta; `changed_paths()` = `git status --porcelain` parseado + `git diff --name-only HEAD` (dedup); `main` corre cada target con `[sys.executable, "-m", "pytest", *tokens, "-q"]`, `QT_QPA_PLATFORM=offscreen` por defecto en env, y al final `flake8 app tests --max-line-length=120` salvo `--no-flake`; `--full` corre `pytest tests -m "not slow" -n 4` (con aviso de que puede colgar); exit = primer código ≠ 0 (2 si la guarda de hashes bloquea).
- [ ] **Step 4: GREEN** — `pytest tests/test_repo_scripts.py -q` PASS; `python scripts/gate.py --list` imprime la tabla.
- [ ] **Step 5: Commit** — `feat: gate determinista por área — scripts/gate.py (T2)` + push.

### Task 3: Guardas mecánicas `check_secrets.py` + `check_release.py` (TDD)

**Files:**
- Create: `scripts/check_secrets.py`
- Create: `scripts/check_release.py`
- Test: `tests/test_repo_scripts.py` (añadir casos; mismo módulo mantiene ambos cargadores)

**Interfaces:**
- `check_secrets.find_secret_lines(lines: list[str]) -> list[tuple[int, str]]` (nº de línea 1-based, etiqueta); `main()->int` lee `git diff HEAD -U0`, filtra líneas `+` (no `+++`), exit 1 si hay hits.
- `check_release.read_version(init_text: str) -> str | None`; `version_in_changelog(text: str, version: str) -> bool` (busca `[version]` en líneas `## [`); `main()->int` compara `app/__init__.py` vs `CHANGELOG.md`, imprime estado del tag `v<version>` (informativo), exit 1 solo por mismatch.

- [ ] **Step 1: Tests RED**:

```python
def test_secrets_detect_key_and_assignment(): ...
    # "-----BEGIN RSA PRIVATE KEY-----" y "api_key = 'x'" -> hits etiquetados
def test_secrets_ignore_placeholders(): ...
    # "api_key = '<your-token>'", "example password=demo" -> sin hits
def test_release_version_found_and_missing(): ...
    # read_version parsea __version__ = "2.22.0"; changelog con [2.22.0] -> True; [9.9.9] -> False
```

- [ ] **Step 2: Ejecutar RED** → FAIL (módulos inexistentes).
- [ ] **Step 3: Implementar** ambos scripts stdlib-only; patrones de secretos: clave privada, `(api[_-]?key|token|password|passwd|secret)\s*[:=]\s*['"][^'"]+['"]` con marcadores placeholder excluyentes (`<...>`, `example`, `your-`, `demo`, `changeme`, `xxx`).
- [ ] **Step 4: GREEN** — `pytest tests/test_repo_scripts.py -q` PASS; correr `python scripts/check_secrets.py` y `python scripts/check_release.py` en el repo real → exit 0.
- [ ] **Step 5: Commit** — `feat: guardas mecánicas de secretos y versión — scripts/check_*.py (T3)` + push.

### Task 4: Cableado en `AGENTS.md`/`QA.md` y gate final

**Files:**
- Modify: `QA.md` (sección de gate: remitir a `scripts/gate.py`, sin reescribir la política)
- Modify: `docs/superpowers/plans/2026-12-20-repo-structure.md` (sección "Estado de cierre")

**Interfaces:**
- Consumes: Tasks 1–3. Produces: estado de cierre con hashes y evidencia.

- [ ] **Step 1:** En `QA.md`, tras el comando de gate vigente, añadir que el subset por área lo resuelve `scripts/gate.py` (ver `docs/TEST_MAP.md`) y que `check_secrets.py`/`check_release.py` son previos al commit/release. Nada más.
- [ ] **Step 2: Gate final**: `python scripts/gate.py --files app/clip_session.py scripts/gate.py tests/test_repo_scripts.py MANUAL.md` (con `QT_QPA_PLATFORM=offscreen` vía el propio script) verde; `flake8 app tests --max-line-length=120` = 0; `git diff --stat tests/reference_hashes.json` vacío; `import app` sigue en `2.22.0`; sin tag `v2.22.0`.
- [ ] **Step 3:** Añadir "Estado de cierre" a este plan (hashes T1–T4, comandos de evidencia, recordatorio de etapas 3–5 pendientes de OK).
- [ ] **Step 4: Commit** — `docs: gate cableado en QA y cierre del plan de estructura (T4)` + push. Sin tag/release.

## Estado de cierre

Etapas 1–2 (T1–T4) completadas en `main`, sin mover ficheros existentes,
sin cablear CI todavía, sin tag/release.

- T1 (`51a2cca`): `docs/STRUCTURE.md` + `docs/TEST_MAP.md` + enlaces en
  `AGENTS.md`. Verificación: cada ruta citada existe o es futura declarada
  (los únicos ausentes eran `scripts/gate.py` y `tests/test_repo_scripts.py`,
  creados en T2).
- T2 (`3f596bb`): `scripts/gate.py` TDD RED→GREEN (9 tests en
  `tests/test_repo_scripts.py` tras T3; 6 en T2). `--list` imprimía la tabla;
  flake8 de los ficheros nuevos = 0.
- T3 (`fa9d4d9`): `scripts/check_secrets.py` + `scripts/check_release.py`
  TDD RED→GREEN. Ruling: el escáner excluye sus propios fixtures
  (`tests/test_repo_scripts.py`) vía pathspec, porque contienen secretos
  falsos deliberados; la función pura sigue cubierta por tests. En el repo
  real: `check_release` → versión 2.22.0 OK, tag `v2.22.0` ausente (esperado);
  `check_secrets` → limpio.
- T4 (este commit): `QA.md` remite a `scripts/gate.py`. Gate final:
  `python scripts/gate.py --files app/clip_session.py scripts/gate.py tests/test_repo_scripts.py MANUAL.md`
  → exit 0 (`test_clip` 48, `test_clip_session` 8, `test_repo_scripts` 9,
  flake8 120 = 0). `tests/reference_hashes.json` sin diff; `import app` sigue
  en `2.22.0`; sin tag `v2.22.0`.

Pendiente (OK explícito del dueño, una por etapa): 3) mover `.md` internos
de raíz a `docs/` con stubs de redirección; 4) subcarpetas `tools/`; 5)
política de `.superpowers/` y logs. Cablear CI (`gate.py` en workflows)
solo tras verde local sostenido.


## Extensión: etapas 3–5 (OK del dueño: "Etapas 3-5", 2026-12-20)

- Etapa 3 (`83ac1c6`): `QA.md`, `MAINTENANCE.md`, `ROADMAP.md`,
  `QUALITY_METRICS.md` → `docs/` con stubs de redirección en raíz.
  `DESIGN.md`/`PRODUCT.md` se quedan en raíz (los lee el tooling de
  diseño); referencias vivas actualizadas (`AGENTS.md`, `ARCHITECTURE.md`,
  `TEST_MAP.md`, `STRUCTURE.md`); historia fechada intacta. Gate exit 0.
- Etapa 4 (`43b5659`): `tools/` en `bench/` (bench, check_numba_parity),
  `measure/` (5× `measure_*`), `audit/` (audit_contrast, quality_metrics,
  fuzz_presets), `spikes/` (gpu_spike_preview); raíz conserva
  `capture_readme_shots.py`, `make_icon.py`, `release_check.bat`. Cada
  script movido resuelve ROOT con un nivel más (`parents[2]` /
  `parent.parent.parent`). Referencias funcionales actualizadas:
  `ci.yml`, `release_check.bat`, `test_bench_smoke.py`, `test_ui_a11y.py`,
  `test_pipeline.py` (import `tools.audit.fuzz_presets`, atrapado por el
  gate), docs vivos. Verificado por ejecución: bench `--help`, audit de
  contraste, fuzz `--cases 2`, py_compile de los 11 movidos, pytest
  (bench smoke + a11y + pipeline + repo scripts) exit 0. `scripts/gate.py`
  no tiene regla para `tools/` (cae a fallback core con warning) — deuda
  menor anotada, no bloqueante.
- Etapa 5 (este commit): stray
  `.superpowers/sdd/.../task-fixwave-report.md` →
  `docs/superpowers/reports/2026-12-10-gif-compression-task-fixwave-report.md`
  (verbatim); `git ls-files .superpowers/` vacío; `.superpowers/` añadido
  a `.gitignore`; política de logs/scratch documentada en
  `docs/STRUCTURE.md` (ya cubierta por `.gitignore`: `*.log`, `.coverage*`,
  `data/`, `out/`, `build/`, `dist/`).

Estado: etapas 1–5 completas. Sigue sin cablear CI (solo tras verde local
sostenido) y sin publicar v2.22.0 (versión 2.22.0, sin tag; OK explícito
pendiente).


## Cierre: gate en CI + bump 2.23.0 (2026-12-21)

- `scripts/gate.py` gana el área `tools/` (targets: `test_bench_smoke`,
  `test_pipeline` por el import de fuzz, `test_ui_a11y` por el de
  contraste; test RED→GREEN en `tests/test_repo_scripts.py`;
  `docs/TEST_MAP.md` actualizado). El job `gate` de
  `.github/workflows/ci.yml` corre en push/PR el subset afectado por los
  archivos tocados (fetch-depth 0; diff before..after o base..head),
  con el guard de `reference_hashes.json` activo. `375a066`.
- Bump a **2.23.0** por decisión explícita del dueño (el número de
  trabajo 2.22.0 nunca se publicó): `app.__version__`,
  `installer/trakkart.iss`, `THIRD-PARTY-NOTICES.md` y el heading de
  `CHANGELOG.md` renombrados, con bullets de estructura/gate añadidos.
  Sigue **sin publicar**: sin tag `v2.23.0`, sin builds, sin release —
  queda a espera de autorización explícita del dueño.
