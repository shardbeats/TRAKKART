# Diseño — método `none` (sin dithering)

Fecha: 2026-12-18. Estado: aprobado (enfoque A, ejecución nativa).

## Problema

El dithering es obligatorio: todo valor de `method` cuantiza a paleta y
pixela en `apply_method` (`app/dither.py`). No hay forma de usar solo los
otros modos (líquidos, datamosh) y efectos (stack FX, grade) sin pasar por
el dither. El pipeline ya separa esas etapas: `render_base` =
canvas → drift → líquidos → pre → grade → paleta → `apply_method` → marca,
y después `apply_stack`. Un passthrough en el punto del dither basta.

## Enfoques

- **A. Método `"none"` en `METHODS` + passthrough en `apply_method`**
  (elegido). Rama temprana que devuelve la imagen ajustada sin paleta ni
  pixelación. Fluye gratis a presets, CLI, batch, GIF/vídeo y al combo de
  UI (se puebla desde `VISIBLE_METHODS`). GPU: `supports()` lo rechaza y
  cae a CPU — deseado, el passthrough es trivial. Sin claves nuevas.
- **B. Flag `dither_off` en Preset/RenderSpec.** Segunda fuente de verdad
  junto a `method`; hay que hilarlo por spec, conversiones, claves de
  caché y JSON. Descartado.
- **C. Paleta original con pixel_size=1.** Seguiría ejecutando un motor y
  pixel_size seguiría mandando. Descartado.

## Semántica de `none`

canvas → drift → líquidos → pre → grade (duotone/posterize) → **adjust**
(sigue vivo) → sin paleta ni pixelación → replace/blend → stack FX.

Inertes con `none` (solo afectan al dither): paleta y su profundidad,
pixel_size, threshold, motif/ascii/stencil/riso, serpentine, linear_light,
detail y grain pre-dither. El grain del stack FX sigue disponible.

## Riesgos

- `tests/reference_hashes.json`: añadir un motor exige bendecir su hash
  (Fase 2, diff de una sola línea; los 41 existentes quedan intactos).
- Conteos fijados en tests (41→42 métodos, 38→39 visibles).
- `morph_chain` con `none` = passthrough (frames originales); aceptable.
- Pool aleatorio de `image_flow`: excluir `none` para no sorprender.
