# faulthandler + entorno en el report — diseño corto

## Intent
Un crash nativo (segfault en Qt/numba) deja de ser mudo, y cada error
reportado trae el entorno necesario para diagnosticar sin preguntar
al usuario (versión, plataforma, numba sí/no).

## Why
Hoy `app/log.py::format_report` lleva versión + traceback Python,
pero un crash nativo no deja traceback y el "¿tienes numba?" se
pregunta a mano en cada bug. `faulthandler` es stdlib y cuesta una
línea; el entorno cuesta líneas que nunca fallan.

## Goals
- `ensure_faulthandler() -> bool` en `app/log.py`: `faulthandler.enable()`
  en try/except, devuelve `faulthandler.is_enabled()`. Llamada al inicio
  de `main()`, `run_cli()` y `run_mcp()`.
- `format_report` añade bloque `env:` con `platform.platform()`,
  `python: sys.version.split()[0]`, `frozen: bool(getattr(sys,'frozen',False))`,
  `numba: present|missing` vía `importlib.util.find_spec` (NO importa
  numba), `cpus: os.cpu_count()`. Cada línea blindada: si algo falla,
  esa línea dice `unknown`, el report nunca se pierde.
- "Copy last error report" trae el bloque sin cambiar su UX.

## Non-goals / anti-goals
- Telemetría o subida de reports (offline; el usuario pega el texto).
- Volcar threads (`dump_traceback_later`) ni timeouts periódicos.
- Anti-goal: importar numba o Qt desde el path de error (lento,
  puede ser la causa del crash).

## Constraints
- Offline, stdlib solo; flake8 120; español; export intacto.
- El report se construye también en hilos workers: sin I/O, sin Qt.

## Approaches
- a) Helper en `log.py` + líneas en `format_report` — ELEGIDA: un
  solo sitio, testeable sin Qt ni subproceso (salvo faulthandler,
  que se testea directo: es idempotente).
- b) `faulthandler.enable()` suelto en cada entry sin helper: tres
  copias sin test. Rechazada.
- c) `find_spec` vs `import numba` para detectar: `find_spec` no
  ejecuta código; importar numba en un handler de error puede tardar
  0.4s o fallar. (a) usa `find_spec`.

## Design (a)
- `app/log.py`: `ensure_faulthandler()` + bloque env en `format_report`
  (tras `version:`, antes de `action:` para diffs estables).
- `main.py::main`, `app/cli.py::run_cli`, `app/mcp.py::run_mcp`:
  `try: ensure_faulthandler() except Exception: pass` junto a la
  llamada de caché numba (pieza 1).
- Tests en `tests/test_log.py`: report contiene las 5 líneas env;
  con numba bloqueado (`find_spec` mockeado a None) dice `missing`;
  `ensure_faulthandler()` devuelve True e `is_enabled()`.
- Builder decide: orden exacto de las líneas y texto `present/missing`.

## Open
- Ninguna bloqueante.
