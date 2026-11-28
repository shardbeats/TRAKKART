# Research líquidos — índice de fuentes (2026-11-28)

Material de terceros guardado ÍNTEGRO para consulta offline.
Inspiración, no código: nada de aquí se copia a TRAKKART.
Cada `.html` es la página original tal cual se descargó (abrir
en el navegador sin internet); cada `.md` lleva su cabecera de
fuente. Licencias y autoría, en cada archivo y abajo.

## 1. LIQUID warp (domain warping)

- `quilez-warp.html` — https://iquilezles.org/articles/warp
  Inigo Quilez, "Domain warping". La referencia canónica de la
  técnica: desplazar el dominio con ruido y remuestrear.
  Nota del propio índice del autor: los snippets técnicos de
  código están bajo MIT; el arte matemático/shader requiere
  licencia (no aplica: no usamos su código ni su arte).
- `quilez-fbm.html` — https://iquilezles.org/articles/fbm
  Mismo autor, "FBM" (ruido browniano fraccional). Base para el
  campo de desplazamiento horneado.
- `quilez-valuenoise.html` — https://iquilezles.org/articles/morenoise
  Mismo autor, "Value noise derivatives". Ruido de valor con
  derivadas, alternativa al gradiente para el campo.
- `st4yho-warp.html` — https://st4yho.me/domain-warping-an-interactive-introduction
  Mathias Isaksen, introducción interactiva al domain warping.
  Buena para visualizar qué hace cada nivel de warp antes de
  programarlo en numpy.

## 2. GOO (metaballs)

- `wiki-metaballs.md` — https://en.wikipedia.org/wiki/Metaballs
  (revisión permanente oldid=1384672876). Definición
  (suma de campos ≥ umbral), implementación (falloff 1/r,
  soporte finito, suavidad, gaussiana, modelo Soft Object de
  los hermanos Wyvill), referencias al paper original.
  Licencia del texto: CC BY-SA 4.0.
- `wpi-metaballs.html` — https://web.cs.wpi.edu/~matt/courses/cs563/talks/metaballs.html
  Matthew Ward (WPI), "An Overview of Metaballs/Blobby Objects".
  Transparencias del curso: el decaimiento exponencial de Blinn.
- `hollasch-metaballs.html` — http://steve.hollasch.net/cgindex/misc/metaballs.html
  Steve Hollasch, "CG Notes: Metaballs Intro". Citado en la
  Wikipedia como referencia 4.
- `genart-metaballs.html` — https://generative-art-index.vercel.app/algorithm/metaballs/
  Generative Art Index: "blobs que se fusionan sumando campos
  implícitos; la superficie es el contorno donde el campo suma
  iguala el umbral, normalmente extraído con marching squares".
  Para raster solo necesitamos campo + umbral (sin marching).
- Paper original (solo citado, tras paywall ACM, NO descargado):
  Blinn, J. F. (Jul 1982). "A Generalization of Algebraic
  Surface Drawing". ACM Trans. on Graphics 1(3), 235–256.
  doi:10.1145/357306.357310. Más Wyvill et al. 1986 (soft objects).

## 3. Cáusticas (interferencia de senos)

- `drifffyns-water.html` — https://drifffyns.com/research/abyssea-water.html
  DRIFFFYNS R&D "Abyssea". Incluye la receta exacta de su
  `waterCaustics()`: doblar coordenadas con senos, sumar tres
  productos de senos, `1 − pow(|x|, 0.3)` y `pow(., 8)`.
  Líneas finas y brillantes donde la suma cruza cero.
- `gpugems-caustics.html` — https://developer.nvidia.com/gpugems/gpugems/part-i-natural-effects/chapter-2-rendering-water-caustics
  NVIDIA GPU Gems, cap. 2 "Rendering Water Caustics". Técnica
  de cáusticas en tiempo real (referencia de la industria).
- Fuentes intentadas y descartadas (consta para no rebuscar):
  `shader-learn.com/examples/water-caustics` (host caído,
  "DEPLOYMENT_DISABLED"); paper LTH EDAN35 (PDF de 16MB,
  pesado para el repo); Wikipedia bloquea curl desde esta red
  (se trajo por el canal webfetch en su lugar).

## Notas

- Todo en `docs/` viaja con el repo pero NO se empaqueta
  (`build_portable.py` solo mete MANUAL/LICENSE/NOTICE/etc.).
- Si una página no abre offline (CSS/imágenes remotas), el texto
  y las fórmulas sí están en el HTML guardado.
