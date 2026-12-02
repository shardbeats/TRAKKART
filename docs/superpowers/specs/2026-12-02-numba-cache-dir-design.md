# NUMBA_CACHE_DIR al data dir — diseño corto

## Intent
La caché en disco de numba (`cache=True`) sobrevive entre arranques
también en el .exe instalado y en la portable, en vez de recompilar
los kernels ED/hue en cada arranque.

## Why
Hoy `njit(..., cache=True)` escribe en la ubicación por defecto de
numba. En el .exe instalado (Program Files, no escribible) esa
escritura falla en silencio y el warmup que cerramos en W recompila
siempre: pagamos la compilación en cada arranque instalado, justo
donde más duele. El data dir (`app/paths.py::get_data_dir`) ya es la
ubicación escribible por definición (env > frozen data/ > APPDATA).

## Goals
- `ensure_numba_cache_dir()` en `app/accelerate.py`: si
  `NUMBA_CACHE_DIR` ya está definida la respeta (usuario manda);
  si no, apunta a `get_data_dir()/"numba_cache"` (crea el dir) y
  devuelve el path. Nunca importa numba, nunca eleva.
- Llamada al inicio de los tres entry points (`main.py::main`,
  `app/cli.py::run_cli`, `app/mcp.py::run_mcp`), antes de la primera
  compilación (antes del warmup thread y de cualquier render).
- El .exe instalado y la portable comparten comportamiento: compilar
  una vez, reusar siempre.

## Non-goals / anti-goals
- Cambiar flags de compilación ni `cache=True` (ya está).
- Limpiar cachés viejas de la ubicación por defecto.
- Anti-goal: bloquear o retrasar el arranque (todo try/except;
  si el data dir no es escribible, se sigue sin caché).

## Constraints
- Offline, sin deps; stdlib (`os`, `pathlib`) + `get_data_dir`.
- Debe ejecutarse antes del primer `import numba` efectivo: la
  llamada va lo primero en cada entry point, y el helper no importa
  numba ni nada que lo importe.
- flake8 120; español; export intacto.

## Approaches
- a) `os.environ` al arrancar — ELEGIDA: es como numba la lee
  (variable de entorno en el primer `njit`), una línea efectiva,
  sin tocar llamadas a `njit`.
- b) Pasar `cache_dir=` a cada `njit`: reparte el path por tres
  llamadas y diverge del default si el usuario ya lo configuró.
  Rechazada.
- c) Fijar la caché junto al exe (`sys.executable` padre): no
  escribible instalado; es el bug, no el fix. Rechazada.

## Design (a)
- `app/accelerate.py`: `def ensure_numba_cache_dir(data_dir=None) -> Path`.
  Con env definido → devuelve `Path(env)` sin tocar nada. Sin env →
  `target = (data_dir or get_data_dir())/"numba_cache"`,
  `mkdir(parents=True, exist_ok=True)`, `os.environ[...] = str(target)`.
  `OSError` → no toca el env, devuelve el path pretendido, no eleva.
- Entry points: `try: ensure_numba_cache_dir() except Exception: pass`
  como primera línea útil de `main()`, `run_cli()` y `run_mcp()`.
- Tests en `tests/test_accelerate.py`: respeta env predefinido;
  crea el dir bajo `TRAKKART_DATA_DIR` temporal; idempotente;
  no importa numba (subproceso: `sys.executable -c` + `sys.modules`).
- Builder decide: nombre exacto de la carpeta (`numba_cache`).

## Open
- Ninguna bloqueante.
