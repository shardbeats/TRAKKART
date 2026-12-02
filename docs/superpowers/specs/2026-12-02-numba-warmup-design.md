# Numba warmup al arrancar — diseño corto

## Intent
La primera preview con difusión de error o hue tras abrir la app no se
congela (~395ms de compilación njit medidos en frío).

## Why
`njit(cache=True)` solo ayuda a la *segunda* apertura (caché en disco);
el primer render ED/hue de cada versión de numba compila en el momento,
sumando ~0.4s a esa primera preview. El resto de renders ya van
compilados.

## Goals
- Pre-compilar al arrancar, en hilo de fondo: kernels ED
  (`ed_bw`/`ed_color` en `app/accelerate.py`) + kernel hue (fase C2),
  con arrays dummy de 32px (la compilación manda, el dato no).
- Silencioso total: si algo falla, el fallback numpy/puro sigue igual.

## Non-goals / anti-goals
- Compilación eager al importar: retrasaría el arranque, rechazada.
- Nuevas deps, cambios en el fallback, telemetría. Anti-goal: un
  warmup que alargue el arranque o rompa el modo sin numba.

## Constraints
- Offline, sin deps; hilo `daemon`, baja prioridad, una sola vez.
- Nunca eleva: todo envuelto en try/except; sin mensajes de estado.

## Approaches
- a) Hilo de fondo al arrancar — ELEGIDA: costo cero en arranque, la
  compilación se solapa con el usuario abriendo su imagen.
- b) Eager en import/startup: +0.4s (y creciendo con kernels) al
  arranque. Rechazada por el dueño implícitamente (el arranque rápido
  es requisito del proyecto).
- c) Status quo (perezoso al primer render): el freeze se queda.
  Rechazada — es lo que motiva la pieza.

## Design (a)
- Nueva `warmup()` (en `app/accelerate.py` o junto al kernel hue, a
  decidir por el builder): corre `ed_bw`/`ed_color`/`hue` sobre arrays
  dummy 32px una vez; traga toda excepción.
- Llamada única desde el arranque (`MainWindow.__init__` o init de app,
  a decidir por el builder) vía `threading.Thread(target=warmup,
  daemon=True)`.
- Builder decide: sitio exacto de la llamada, un hilo para todo o uno
  por kernel, y los inputs dummy por kernel.

## Open (para el dueño)
- Ninguna bloqueante: el arranque sigue igual de rápido y el fallback
  intacto es la garantía.
