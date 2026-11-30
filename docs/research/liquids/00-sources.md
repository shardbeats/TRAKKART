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

## 4. Síntesis propia: interacción entre líquidos (v2.17, plan A/B)

- `11-fluid-interaction-math.md` — síntesis NUESTRA (no material de
  terceros): viscosidades medidas de cada líquido (agua 1.0 … pintura
  ~10² … Hg 1.55, Ga 1–2, Cs 0.69, Rb ~0.67, Fe fundido ~5.2),
  tensión superficial/interfacial + Young-Laplace, por qué NO se
  resuelve Navier-Stokes (Stam/SPH/level set: coste a 1688×3000 y
  determinismo), y traslado a visuales pareja por pareja (fases,
  menisco, iridiscencia por película fina, Fresnel/Schlick para
  metales, cuerpo negro para hierro fundido, digitación
  Saffman-Taylor para marmolado). Cierra con los parámetros
  tentativos del futuro motor de dos fases. Referencias en APA 6.ª
  ed. dentro del propio documento; las fuentes web se consultaron,
  no se vendieron (lista completa abajo, §5).
- Decisión asociada (2026-11-30): v2.17 = carta cerrada A (4–6
  métodos fijos) con spike previo de Agua+Aceite; v2.18 = `Custom`
  (B). Coste medido del prototipo de dos fases: 0.65 s a documento
  (cadena actual 1.26 s) — ver informe en el propio documento.

## 5. Fuentes web consultadas para §4 (no vendidas, citadas en APA6
dentro de `11-fluid-interaction-math.md`)

- Viscosidad: physics.info/viscosity (Elert), Interfilter,
  Engineering ToolBox, Hydramotion (tabla SAE), PubChem Cesium
  (0.686 cP), ESPI Metals Rubidio (cálculo 0.67 cP), Wikipedia
  List of viscosities (Fe fundido), Assael et al. 2012 (Ga/Hg,
  doi:10.1063/1.4729873).
- Interfases: MIT OCW 18.357 (de Gennes/Brochard-Wyart/Quéré),
  Brennen (Caltech, agua-aire 0.073), Korkmaz 2009 (Cs/Rb),
  de Gennes et al. 2004 (libro).
- Simulación (descartada con motivo): Stam 1999, Müller et al.
  2003 (SPH), Osher-Sethian 1988 + Sethian-Smereka 2003 (level
  set), Bird et al. 2007 (N-S).
- Óptica: OpenStax 27.7 + UNSW Physclips (película fina,
  n_aceite ≈ 1.44–1.52), Schlick 1994 + Gulbrandsen 2014
  (Fresnel metales), physics.info/color + Giangrandi (cuerpo
  negro 1000–2000 K), Saffman-Taylor 1958 (marmolado),
  Perlin 1985/2002 (ruido, ya cubierto en repo por Quilez).

## Notas

- Todo en `docs/` viaja con el repo pero NO se empaqueta
  (`build_portable.py` solo mete MANUAL/LICENSE/NOTICE/etc.).
- Si una página no abre offline (CSS/imágenes remotas), el texto
  y las fórmulas sí están en el HTML guardado.
