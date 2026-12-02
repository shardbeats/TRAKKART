# Exportación atómica por fichero — diseño corto

## Intent
Un corte a mitad de escritura (apagón, disco lleno, cancelación) nunca
deja un fichero con nombre válido y contenido corrupto: o está el
fichero anterior o el nuevo completo.

## Why
El exporter ya ordena (thumb primero, guard de canvas vacío) para no
dejar bundles a medias, pero `_save_raster` escribe directo sobre el
destino: un corte ahí deja un PNG/JPG con nombre final y bytes
truncados, indistinguible del bueno. `tempfile` + `os.replace` en un
solo punto lo cierra para todos los formatos raster.

## Goals
- `_save_raster` (`app/exporter.py:266`) escribe a tmp en el mismo
  directorio (`tempfile.mkstemp`, prefijo `.tmp_`) y `os.replace`
  al destino. En excepción: borra el tmp (`missing_ok`) y re-eleva
  (el llamador ya convierte a report amable).
- `save_tiff_still` delega en `_save_raster` (nueva rama `fmt=="tiff"`
  con `compression="tiff_lzw"` + dpi) en vez de su `save` directo:
  mismo bytes, mismo punto atómico.
- Bytes idénticos: los tests de bundle existentes deben seguir
  pasando sin re-bendecir.

## Non-goals / anti-goals
- Writers con streaming (GIF animado, MP4/WebP animado): escriben
  secuencial y grande; su atomicidad es otra pieza, no esta.
- Lógica `overwrite="rename"/"skip"`: intacta, por encima.
- Anti-goal: fsync por fichero (coste en cada export por un corte
  que `replace` ya acota a "viejo o nuevo").

## Constraints
- Offline, stdlib (`tempfile`, `os`); mismo dir para que `replace`
  sea atómico en el mismo filesystem.
- flake8 120; español; bundle byte-identical.

## Approaches
- a) Tmp + `os.replace` dentro de `_save_raster` — ELEGIDA: un punto,
  todos los formatos y todos los llamadores (`_write_raster`,
  `save_tiff_still`, thumbs) quedan cubiertos.
- b) Tmp + replace en cada llamador: N copias del patrón.
  Rechazada.
- c) Escribir y validar releyendo: duplica I/O por export para
  detectar lo que (a) evita por construcción. Rechazada.

## Design (a)
- `app/exporter.py`: `_save_raster` envuelve su cuerpo actual;
  rama `tiff`; `save_tiff_still` delega. El `thumb` y el resto del
  bundle no cambian (ya pasan por `_save_raster` vía `_write_raster`).
- Tests nuevos `tests/test_export_atomic.py`: fallo simulado
  (`Image.save` mockeada que eleva) → destino ausente + sin restos
  `.tmp_*`; éxito → bytes iguales a los históricos (reusar fixtures
  de `tests/test_export.py`); `save_tiff_still` con dpi escribe tags.
- Builder decide: prefijo exacto del tmp.

## Open
- Ninguna bloqueante.
