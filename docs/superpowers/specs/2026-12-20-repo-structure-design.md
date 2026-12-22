# Diseño — Estructura determinista del repo (enfoque A)

Fecha: 2026-12-20 · Estado: aprobado por el dueño (enfoque A, "documentar primero, mover después")

## Intención y porqué

Antes de agregar más agentes/automatización compleja, la base debe ser una estructura
de carpetas clara, determinista y autoexplicativa. Auditoría sobre `main@origin`
(commits P0–P5 del plan de clips): las capas de código ya están bien
(`app/ui → app/services → core`, DI por constructor en `main.py` + `window_assembly.py`,
ver `docs/ARCHITECTURE.md`). La ambigüedad real está en documentación raíz (15 `.md`),
`tools/` plano, convenciones de nombres no escritas, selección manual de tests por
commit (la suite completa se cuelga ~96% en esta máquina) y reglas de secretos/hashes
que hoy dependen de memoria del agente.

Objetivo: que un humano o agente nuevo responda "¿dónde va esto?", "¿qué tests
corro?" y "¿qué está prohibido?" leyendo **un** mapa y ejecutando **un** script,
sin juicio improvisado.

## Metas / No-metas / Anti-metas

Metas:
1. `docs/STRUCTURE.md`: mapa único de zonas, convenciones de nombres y prohibiciones.
2. `docs/TEST_MAP.md` + `scripts/gate.py`: selección determinista de tests por área.
3. `scripts/check_secrets.py` y `scripts/check_release.py`: guardas mecánicas
   (secretos en el diff, versión/CHANGELOG/tag, hashes).
4. `AGENTS.md` enlaza lo nuevo sin duplicar detalle (sigue siendo índice).

No-metas (enfoque A, etapas 3–5 quedan **fuera** de esta implementación y requieren
OK explícito del dueño por etapa):
- Mover `.md` internos de raíz a `docs/` ni `tools/` a subcarpetas (etapas 3–4).
- Tocar `.superpowers/` ni la política de logs (etapa 5).
- Mover `app/*.py` o `app/ui/` a subpaquetes: no-goal vigente en `docs/ARCHITECTURE.md`.

Anti-metas: que el script de gate se convierta en un segundo sistema de build;
que `TEST_MAP.md` y el script diverjan sin que nadie lo note; que la estructura
documentada describa carpetas que aún no existen como si existieran.

## Restricciones

- Offline, sin dependencias pip nuevas: solo stdlib + `git` + `pytest`/`flake8` ya fijados.
- Código/docstrings en inglés; planes/commits pueden ir en español (regla de `AGENTS.md`).
- `tests/reference_hashes.json` byte-idéntico por defecto; el gate debe fallar si el
  diff lo toca salvo `--allow-hash-bless` explícito con revisión humana.
- `MANUAL.md`/`MANUAL_EN.md`/`CHANGELOG.md`/licencias se quedan en raíz:
  `app/paths.py:bundle_path` los busca ahí en builds frozen.
- Gate por commit sigue siendo subset afectado + flake8 (evidencia: suite completa y
  `tests/test_ui_video.py` entero se cuelgan en este entorno; corridas aisladas `-k` verdes).

## Enfoques considerados

- **A (elegido) — Documentar primero, mover después.** Etapas 0–2 ya; 3–5 con OK por
  etapa. Riesgo mínimo; desambigua sin tocar código ni build.
- B — Higiene completa de una vez (A + etapas 3–5). Menos deuda de enlaces, más churn.
- C — Solo `STRUCTURE.md`. No resuelve la selección de tests, fuente real de ambigüedad.

## Lo decidido (de la conversación de diseño)

Estructura objetivo (sin mover código):
- Raíz = lo legal/de usuario (`README`, `CHANGELOG`, `MANUAL*`, `LICENSE`, notices).
- `docs/` = gobierno interno: `ARCHITECTURE`, `ENVIRONMENTS`, `SECURITY`, `STRUCTURE`,
  `TEST_MAP`, `superpowers/` (specs/planes fechados), `research/`, `perf/`.
- `app/` intacto; se documentan sus convenciones reales de prefijos (`window_*`,
  `export_flow_*`, `*_sections_*`, `clip_*`, `params_*` en `app/ui/`; familias
  `liquid_*`, `fx_*`, `clip_*`, `preset_*` en `app/` plano).
- Datos runtime solo vía `app/paths.py` (`get_data_dir()`); assets del repo
  (`presets/`, `palettes/`, `third_party/`) ≠ datos de usuario sembrados.
- `tools/` hoy plano; la categorización bench/measure/audit/spikes es etapa 4 futura
  y `STRUCTURE.md` debe decirlo como futuro, no como presente.
- `features/` (BDD) se queda en raíz, declarado como superficie de QA en el mapa.

Tareas que pasan de "agente" a script determinista: elegir tests (gate), guardar
hashes (falla si hay diff sin flag), escanear secretos, checklist de versión/tag.
El LLM conserva solo: diseño/spec, veredicto GO/NO-GO de spikes, revisión del diff
contra el plan, y redacción nueva dentro de las convenciones.

## Interfaz del gate (decisión del builder, dentro del diseño)

- `scripts/gate.py [--files PATH...] [--list] [--full] [--allow-hash-bless]`
  - Sin `--files`: lee cambios de `git status --porcelain` + `git diff --name-only HEAD`.
  - Mapa área → targets pytest con `-k` opcional codificado en el propio script
    (única fuente de verdad ejecutable); `docs/TEST_MAP.md` resume y remite a `--list`.
  - Área desconocida → set core de fallback (`test_smoke_matrix`, `test_pipeline`,
    `test_reference_hashes`) y aviso impreso. Solo-docs → no pytest; flake8 igual.
  - Fija `QT_QPA_PLATFORM=offscreen` en el entorno de los subprocess; exit code = el peor.
  - Si `tests/reference_hashes.json` está en el diff y no hay `--allow-hash-bless`: exit 2 sin correr nada.
- `scripts/check_secrets.py`: escanea líneas añadidas del diff contra patrones
  (claves privadas, `api[_-]?key|token|password\s*=`, placeholders excluidos) y exit 1 si hay hits.
- `scripts/check_release.py`: `app.__version__` presente en el encabezado `[x.y.z]` del
  CHANGELOG; informa si el tag `v<version>` existe; exit 1 solo por mismatch de versión.

## Qué se deja al builder

- La tabla área→tests exacta (reglas por prefijo de ruta, ordenadas, con fallback).
- Dónde vive cada script (`scripts/` nuevo, citado desde `AGENTS.md`/`QA.md` según aplique).
- Tests de los scripts: puros y rápidos (mapeo de rutas, parses, escaneo) en `tests/`.
