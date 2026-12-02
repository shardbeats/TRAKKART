# Matriz de humo motor×paleta — diseño corto

## Intent
Cada cambio en código compartido (pipeline, dither, paletas) se
verifica contra todas las combinaciones motor×paleta a tamaño
pequeño: si algo revienta, la suite lo dice antes que el usuario.

## Why
`test_apply_method_dispatch` ya corre los 38 métodos pero solo con
`palette=None` (vía B&W). Los caminos con paleta (difusión a color,
`cmyk`, `ascii`, `edges`) y `serpentine=True` en ED quedan fuera, y
son justo los que tocan los cambios de pipeline compartido.

## Goals
- Nuevo `tests/test_smoke_matrix.py`: `METHODS` (38, sin hardcodear
  la lista) × paletas `[None, SLIME, VAPOR, EMBER]` a 32px, solo
  asserts de humo: devuelve `Image`, tamaño preservado, `convert("RGB")`
  no revienta, dtype/modo sanos. Más fila ED × `serpentine=True`.
- Rápido para correr en la puerta (`not slow`): 38×4 + 13 ED ≈ 165
  renders de 32px, segundos.
- Los métodos nuevos entran solos (itera `METHODS`); el pin de conteo
  (38) sigue viviendo en `test_dither.py`.

## Non-goals / anti-goals
- Asserts de píxeles o hashes (eso es la pieza de referencias,
  posterior y con workflow `--bless`; aquí solo "no revienta").
- Paletas de usuario/Lospec ni `SOURCE` (vía de extracción aparte).
- Anti-goal: marcarlo `slow` (entonces la puerta no lo correría).

## Constraints
- Sin cambios en `app/` (solo tests + línea de gate en `QA.md`).
- Offscreen; flake8 120.

## Approaches
- a) Un fichero parametrizado 32px — ELEGIDA: barato, auto-inclusivo,
  corre en la puerta.
- b) Extender `test_dither.py`: ese fichero pinea dispatch y roster;
  mezclar humo×paleta lo embarra. Rechazada.
- c) Tamaño 64px como dispatch: 4× píxeles por render sin más señal
  para un test de humo. Rechazada.

## Design (a)
- `tests/test_smoke_matrix.py`: fixture imagen 32px (reusar patrón
  `_img()` de `test_dither.py`); `PALETTES` reales de `app.palettes`;
  `ED_METHODS` de `app.kernels` para la fila serpentine.
- `QA.md`: línea de gate humo (qué corre y dónde).
- Builder decide: 32px exactos y si `edges`/`ascii` necesitan largeur
  especial (si alguno exige tamaño mínimo, el test lo documenta).

## Open
- Ninguna bloqueante.
