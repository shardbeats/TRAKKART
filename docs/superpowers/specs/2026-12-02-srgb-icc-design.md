# Perfil sRGB embebido (opt-in) — diseño corto

## Intent
Los raster exportados pueden llevar el perfil sRGB embebido para que
imprentas y plataformas no reinterpreten los colores.

## Why
DPI sí se escribe; ICC no: Pillow no trae el blob y nadie lo genera.
El blob sRGB se genera offline (`ImageCms.createProfile("sRGB")` +
`core.profile_tobytes`, 588 bytes, Pillow 13 verificado) sin
distribuir ficheros ni depender de red/littlecms externo.

## Goals
- `_srgb_icc_bytes()` en `app/exporter.py` (cacheado a nivel de
  módulo, perezoso, nunca eleva: sin blob → sin embed).
- `_save_raster(..., icc: bool = False)` (+ `save_tiff_still`):
  con `True` añade `icc_profile=blob` en PNG/JPEG/WebP/TIFF.
- Opción de export `icc: bool = False` (default OFF) cableada al
  diálogo de export como las demás opciones (mirror de DPI) +
  persistencia en prefs si DPI la tiene.
- OFF por defecto: exports y tests byte-identical intactos; hashes
  P9 intactos (son de pipeline, no de export).

## Non-goals / anti-goals
- Cambiar el default (los bytes actuales son el producto).
- Otros perfiles (AdobeRGB/CMYK-ICC): solo sRGB.
- Anti-goal: descargar perfiles (todo offline y generado).

## Constraints
- Offline, sin deps (Pillow ya está); flake8 120; español; export
  intacto con OFF.
- Si el blob no se puede generar (ImageCms roto), OFF silencioso.

## Approaches
- a) Blob generado + flag en `_save_raster` + opción de export —
  ELEGIDA: un punto de escritura, default OFF, sin ficheros nuevos.
- b) Fichero `.icc` distribuido en el repo: binario opaco que
  versionar + empaquetar en exe/portable. Rechazada.
- c) Siempre-ON: rompería byte-identidad de todos los pines de
  export. Rechazada.

## Design (a)
- `app/exporter.py`: helper + kwarg `icc` en `_save_raster`
  (y `save_tiff_still` delega, como en P3).
- Opción: campo en `ExportOptions` + checkbox en `export_dialog.py`
  + persistencia mirror-DPI (el implementador lee cómo persiste
  DPI y lo replica; si DPI no persiste, la opción es por-sesión y
  lo declara).
- Tests: blob válido (588B, parseable); OFF idéntico (suite verde);
  ON embebe (releer `info["icc_profile"]` en PNG/JPG); roundtrip
  opción→`export_with_options`.
- Builder decide: nombre exacto de la opción en UI.

## Open
- Ninguna bloqueante.
