# Lava-vía-warp (Rise) — diseño corto

## Intento y porqué
El E4 `liquid_lava` duplicó a Goo (mismo `blob_field` + lift de luminancia, solo cambia órbita por elipse vertical + calor abajo). El dueño quiere lava como **deformación ascendente de la propia imagen con warp**, sin brillo ni cera. Se revierte el motor E4 y se extiende `liquid_warp` con un parámetro `Rise`.

## Metas / no-metas / anti-metas
- Metas: deformación fluida que sube (1 vuelta por loop, loop-perfect); `Rise=0` byte-idéntico al warp legacy; still = pico; `0 = off`; determinista por semilla.
- No-metas: ningún brillo/lift/tinte nuevo; ningún motor nuevo; ningún cambio a la envolvente Hold/juntas.
- Anti-metas (fracaso aunque funcione): que `Rise=0` cambie un solo byte legacy; que el loop no cierre; que añada luz.

## Restricciones
Offline, determinista, Pillow+numpy; motores sin imports `app.*`; loop-perfect; rama `feat/liquids`; gates 5/5 + fuzzer + flake8 antes de commit; docs en español.

## Enfoques considerados
- **A — Warp con Rise (elegido):** slider `Rise 0–100%` en la sección Warp. `Rise=0` → camino legacy exacto. Al subirlo: dy manda sobre dx (anisotropía vertical) y el campo hace scroll ascendente con wrap (`shift = frac·H`, 1 vuelta por loop, loop-perfect), manteniendo la mutación A↔B entre bakes y la envolvente `sin` existente (en juntas la imagen descansa, como todo warp). Un parámetro, cero motores.
- **B — Lava como receta de warp:** solo documentar settings. Descartado: sin scroll vertical no hay subida, solo mármol latiendo.
- **C — `warp_rise` como función separada:** mismo look que A con más código. Descartado: blinda nada que A rompa (A con `rise=0` ya es legacy exacto).

## Lo decidido (por el dueño)
- Opción A. Revert E4 en el mismo cambio: `app/liquid_lava.py`, `sample_lava`/`rise_centers`, preset `pre_lava`/`lava_seed`/`lava_random`, hook en `pipeline.py` + líneas `meta()`, sección Lava UI + BINDINGS, `tests/test_liquid_lava.py`, entrada de tabla random.

## Queda al constructor (plan)
- Firma: `liquid_warp(..., rise: float = 0.0)`; rama `rise==0` ejecuta el código legacy tal cual (ni reordena ops).
- Scroll: `np.roll` vertical de los campos baked por `-round(frac·H)` (signo = subir); still usa `frac=0.25`.
- Anisotropía: p. ej. `dx *= (1-0.7·rise)`, `dy *= (1+1.5·rise)` — el plan fija los gains tras spike visual.
- Preset/pipeline/meta/UI/BINDINGS: añadir `warp_rise` (default 0.0), borrar rastro lava; presets viejos sin claves cargan defaults.
- Tests: pines rise=0 byte-idéntico (motor + golden legacy), rise>0 difiere, loop `0.0==1.0`, dominancia vertical, determinismo, roundtrip preset/meta, junta limpia, widgets.
- Docs: fila MANUAL + CHANGELOG en español.
