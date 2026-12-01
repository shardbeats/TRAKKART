<!--
================================================================
SÍNTESIS PROPIA (no material de terceros): cómo vender "líquido
realista" barato — refracción screen-space + especular desde un
heightfield. La fase de nuestros blobs YA ES un heightfield: solo
faltaba leerla como lente en vez de como brillo.
Inspiración documentada, no código. Fuentes consultadas (ninguna
copiada) en Referencias, formato APA 6.ª ed.
Fecha: 2026-11-30. Rama: feat/liquids. Motiva el spike P1.
================================================================
-->

# Líquido realista barato: la fase como lente (receta P1)

**Pregunta que responde:** ¿qué convierte un "relieve que brilla" en
una "gota que se lee como líquida", sin solver y en numpy?

**Respuesta corta (consenso de la literatura):** un heightfield +
cuatro operaciones por píxel: 1) normal por diferencias finitas,
2) refracción = re-muestrear el fondo desplazado por el gradiente
(una lookup, no Snell), 3) especular contra un entorno analítico
mezclado por Fresnel/Schlick, 4) absorción de Beer-Lambert por
espesor. Todo existe ya en nuestros campos; solo hay que
reconectarlos.

---

## 1. La gota es una lente, no una bombilla (Heartfelt/BigWings)

El referente es la ventana lluviosa de Steinrucken ("Heartfelt",
Shadertoy): cada gota desplaza la lectura del fondo en proporción a
su pendiente (`uv + k·∇c`, diferencias finitas con ε≈0.001) y suma
rim en el borde + especular puntual. Implementaciones abiertas que
lo confirman: `jeantimex/raindrop` (WebGPU, documenta rim +
spec + blur por mipmaps), `SardineFish/raindrop-fx` (refractBase /
refractScale, difuso Lambert + Blinn-Phong con exponente hasta
1024), el skill `build-lens-raindrops` (campo en media resolución:
R/G pendientes, B altura; `uBend ≈ 0.005` en unidades de alto).
Traducción CPU: el remap ya lo tenemos (`liquid_warp`); hay que
manejarlo con el gradiente de la fase y remuestreo bilineal (el
nearest actual rasteriza: fix Tier 0 nº 1).

## 2. Heightfield + normales + Fresnel (vía estándar)

Stuppacher y Supan (2007, CESCG) fijan el pipeline CPU/GPU
clásico: mapa de alturas → blur que suaviza → normales por mapa de
normales → reflexión/refracción combinadas por Fresnel. Tatarchuk
(2006, GDC: lluvia en vidrio) añade masa→bump→perturbación de
vectores + sombra con caústica en el centro si la masa supera el
umbral. NVIDIA (compute water surface) y van der Laan et al.
(I3D 2009, screen-space fluid rendering) confirman: normales por
vecinos + Schlick + entorno; el espesor atenúa el color
transmitido. Nuestra fase 1−exp(−Σ) es el mismo heightfield con
compresión no lineal que Kaneda/Ural usan para 2D-metaballs.

## 3. Fondo borroso donde hay espesor + absorción

Los motores reales mezclan dos lecturas: fondo nítido desplazado
para la película fina, fondo borroso (mipmaps en GPU) donde el agua
engorda (Euclid Dreams 2026: pirámide de color + glints; devfault
2018: `refract_uv = uv + N.xy·espesor·k`, absorción
`exp(−color·espesor)`). Traducción CPU: una sola foto pre-borrada
(PIL) mezclada por espesor — cero mipmaps, mismo efecto. La
absorción debe ser neutra (igual por canal) para no violar la ley
"la paleta manda; el método no tiñe" — da cuerpo sin tono.

## 4. Receta P1 (spike, SIN implementar en repo)

Por píxel, con `h = fase`, `t = máscara`, `g = ∇h`:

1. `refr = foto_bilineal(uv + k·g)` mezclada con `foto_borrosa`
   por `t` (película fina nítida, gota gorda turbia).
2. `refr *= exp(−σ·t)`, σ neutro pequeño (cuerpo, no tinte).
3. `n = normalize(−g·s, 1)`; `F = F0 + (1−F0)(1−cosθ)⁵`
   (Schlick; F0 ≈ 0.05 aceite, 0.02 agua, 0.9+ mercurio — F0 es
   física, no tinte).
4. `env` analítico (cielo degradado + banda de horizonte) muestreado
   por el reflejo; `glint = pow(max(R·L,0), shininess)`.
5. `top = refr·(1−F) + env·F + glint`; `out = base·(1−t) + top·t`;
   oscurecer menisco (ya existe).
6. Loop gratis (órbita cerrada), seed propia, still = pico, 0 = off.

Coste estimado: un gradiente + un remap bilineal + un pow por
frame — dentro del presupuesto medido.

## Referencias

Aleksandar Gjoreski. (2025, 10 de octubre). *Be water, my friend!*
  (refracción screen-space + sun glints con normal dedicada).
  Recuperado el 30 de noviembre de 2026 de
  https://aleksandargjoreski.dev/blog/stylized-water-shader/

Euclid Dreams. (2026, 25 de marzo). *Building a windshield rain
  system that moves with the car* (heightfield + pirámide borrosa +
  glints). Recuperado el 30 de noviembre de 2026 de
  https://www.euclideandreams.com/writing/building-a-windshield-rain-system-that-moves-with-the-car

FromScratchLab. (2026, 19 de octubre). *Rain on glass | GLSL
  tutorial* (lente por prisma fino: `uv + k·∇c`, ε = 0.001).
  Recuperado el 30 de noviembre de 2026 de
  https://www.fromscratchlab.com/GLSL/rain-glass

Jeantimex. (s. f.). *Raindrop* (WebGPU tras Heartfelt/BigWings:
  rim + spec + blur por mipmaps). Recuperado el 30 de noviembre
  de 2026 de https://github.com/jeantimex/raindrop

Rousseau, P., Jolivet, V., y Ghazanfarpour, D. (2006). *GPU rainfall*
  (captura wide-angle + máscaras de refracción por diámetro).
  Recuperado el 30 de noviembre de 2026 de
  https://classes.cs.uchicago.edu/archive/2022/fall/23700-1/papers/gpu-rain.pdf

NVIDIA. (s. f.). *Screen space fluid rendering* (van der Laan et
  al., I3D 2009: depth → normales → Schlick + espesor).
  Recuperado el 30 de noviembre de 2026 de
  https://developer.download.nvidia.com/presentations/2010/gdc/Direct3D_Effects.pdf

Radiant Shaders. (s. f.). *How to render rain on glass* (offset
  horneado RGB + depth, seis líneas de shader). Recuperado el 30
  de noviembre de 2026 de https://radiant-shaders.com/learn/rain-on-glass

SardineFish. (s. f.). *Raindrop-fx* (parámetros: refractBase,
  refractScale, Blinn-Phong). Recuperado el 30 de noviembre de
  2026 de https://github.com/SardineFish/raindrop-fx

Stuppacher, I., y Supan, P. (2007). Rendering of water drops in
  real-time. En *Proceedings of CESCG 2007*. Recuperado de
  https://old.cescg.org/CESCG-2007/papers/Hagenberg-Stuppacher-Ines/cescg_StuppacherInes.pdf

Tatarchuk, N. (2006). Artist-directable real-time rain rendering
  in city environments. En *SIGGRAPH 2006 Courses* (tras el sistema
  offline de Kaneda et al., 1999). Recuperado de
  https://www.advances.realtimerendering.com/s2006/Tatarchuk-Rain.pdf

Ural — ver Rousseau et al. (2006).

WordPress DevFault. (2018, 7 de agosto). *Screen-space water
  rendering* (`refract_uv = uv + N.xy·espesor·k`; absorción
  exponencial; Fresnel). Recuperado el 30 de noviembre de 2026
  de https://devfault.wordpress.com/2018/08/07/screen-space-water-rendering/
