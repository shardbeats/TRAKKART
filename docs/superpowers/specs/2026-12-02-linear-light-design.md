# Dither en luz lineal (opt-in) — diseño corto

## Intent
Los motores de tramado pueden trabajar en luz lineal: degradados
más correctos en error-diffusion, sin cambiar el look por defecto.

## Why
Tramar en valores gamma oscurece/aclara los medios tonos frente a
lo "correcto": el ED reparte error en una escala no perceptual.
Linealizar (sRGB→linear) antes de difundir y volver a sRGB después
es el fix estándar y es barato (dos LUTs numpy por render).

## Goals
- `linear_light: bool = False` en `Preset` (FIELDS + dataclass),
  `RenderSpec`, `BASE_FIELDS` (cambia la base: entra en la clave de
  stage-cache), `preset_to_render_kwargs` vía `from_preset`,
  `apply_method(..., linear_light=False)`.
- `SCHEMA_VERSION` 1→2 (regla de la cadena: campo nuevo; migración
  trivial = default `False` = comportamiento actual).
- En `apply_method`: si `linear_light` y método en
  ED + ORDERED + hilbert → linearizar imagen + paleta + threshold,
  motor existente sin tocar, delinearizar salida. cmyk/ascii/edges
  excluidos (tinta de imprenta / glifos / bordes: lineal no aplica).
- Conversión sRGB EOTF exacta (piecewise, numpy) en `dither.py`:
  `_srgb_to_linear/_linear_to_srgb` (+ roundtrip test).
- UI: `chk_linear` en Document junto a Serpentine, con tooltip;
  gateado como serpentine (solo ED/ordered/hilbert; off = cmyk/
  ascii/edges) vía el mismo patrón `_serp_get/_serp_set` +
  `_sync_method_gated`.
- OFF por defecto: hashes canónicos, export y previews existentes
  byte-idénticos (los pines P9 no se re-bendicen).

## Non-goals / anti-goals
- Cambiar el default (el look actual es el producto; lineal es opción).
- Tocar kernels njit (el wrapper vive fuera, en Python/Pillow).
- Anti-goal: linealizar cmyk/ascii/edges (sin sentido físico/visual).

## Constraints
- Offline, sin deps; flake8 120; español; export intacto con OFF.
- `to_dict/from_dict` legacy sin la clave → `False` (FIELDS default).
- Fuzz: si itera FIELDS, el bool entra solo; si no, añadirlo.

## Approaches
- a) Wrapper en `apply_method` (lineariza entradas, motor intacto,
  delineariza salida) — ELEGIDA: cero riesgo en kernels, un punto.
- b) Linealizar dentro de cada kernel/ordered: N toques + njit.
  Rechazada.
- c) Linealizar en `render_base` antes del dither: rompería paletas
  y threshold (que viajan en sRGB hasta `apply_method`). Rechazada.

## Design (a)
- `dither.py`: EOTF sRGB exacta (0.04045 / 12.92, 2.4, 1.055/0.055),
  vectorizada; `apply_method(..., linear_light=False)`; threshold:
  `thr_lin = srgb_to_linear(t/255)*255`.
- `presets.py`: `_Field("linear_light", "bool")` + `linear_light:
  bool = False` + `SCHEMA_VERSION = 2` + docstring cadena `1 → 2`.
- `pipeline.py`: `RenderSpec.linear_light`, `from_preset`,
  `as_kwargs`, `BASE_FIELDS += ("linear_light",)`; call-site 535
  pasa `linear_light=`.
- UI `document.py` + `params_controller.py` (get/set + gate).
- Tests: roundtrip conversión; ED gradient lineal≠gamma (hashes
  difieren, ambos válidos); OFF byte-identical (pines P9 verdes sin
  re-bless); schema 2 roundtrip + legacy sin clave; UI toggle + gate.
- Builder decide: tooltip exacto.

## Open
- Ninguna bloqueante.
