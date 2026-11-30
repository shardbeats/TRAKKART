<!--
================================================================
SÍNTESIS PROPIA (no material de terceros): cómo fingir mercurio
espejo y hierro fundido con corteza, sin trazado ni simulación.
Inspiración documentada, no código. Las fuentes consultadas
(ninguna copiada) están en Referencias, formato APA 6.ª ed.
Fecha: 2026-11-30. Rama: feat/liquids (v2.17.x en curso).
================================================================
-->

# Mercurio espejo y hierro con corteza: luz falsa barata

**Pregunta que responde:** ¿con qué método en línea se finge metal
líquido que refleja (sin raytracing) y lava con placas negras sobre
grietas incandescentes (sin simular), en numpy y en loop?

**Respuesta corta:** mercurio = esfera iluminada (matcap): sombrear
por la normal, no por la luz; hierro = campo de temperatura con
corteza donde enfría y rampa de cuerpo negro en las grietas, con el
truco de doble copia desfasada para que el flujo no se rasgue.

---

## 1. Mercurio: pintar por normales (Lit Sphere / MatCap)

El método (Sloan et al., 2001; popularizado por ZBrush/Modo como
MatCap/SEM): una esfera contiene todas las normales; se fotografía
(o se hornea) una esfera del material bajo el estudio y cada píxel
de la superficie busca su color por su normal. Fórmula de mapa
esférico (r = reflejo de ojo sobre normal):

    uv = r.xy / (2·|r.x, r.y, r.z+1|) + 0.5

Traducción a nuestro caso 2D: la "normal" sale del gradiente del
campo de fase de los blobs (ya lo computa `meniscus_edge`): donde
la gota se curva, la normal gira y recorre el entorno. El
"estudio" no es una foto sino una función analítica barata por
píxel: degradado cielo + banda de horizonte brillante + punto
caliente de luz clave + relleno frío (estructura estándar de un
entorno de estudio). Encima, Fresnel/Schlick para el filo
(reflectancia casi total en rasante) y F0 alto de metal (lo ya
documentado en la nota 11). Sin reflexión real, sin HDR, sin
dependencias: un LUT por píxel. El falso entorno queda clavado a
cámara (limitación conocida del método: al orbitar no rota); en
nuestro caso la cámara no orbita — el líquido sí — así que el
defecto no se ve. Cesio/rubidio/galio salen de la misma función
con otra base y menos contraste (filas de tabla, no motores).

## 2. Hierro: temperatura + corteza + grietas

La receta procedural estándar (coinciden 4+ implementaciones en
línea): cada píxel tiene una temperatura; bajo ~0.45 la lava
cuaja en corteza (placas oscuras); en las grietas asoma el
interior a temperatura + extra; el color sale de rampa de cuerpo
negro (rojo sordo → naranja → dorado → blanco-amarillo). Las
placas ideales son Voronoi (F2−F1 para el ancho de grieta), pero
Voronoi por píxel en numpy cada frame se sale del presupuesto:
traducción barata — cada blob del campo existente ES una placa
(corteza = máscara por umbral con bordes rasgados por warp de
dominio, que ya tenemos) y la grieta = banda del borde
(`meniscus`-invertido). La rampa emisiva ya está documentada
(nota 11, cuerpo negro 1000–2000 K); el ajuste fino útil es la
paleta coseno calibrada (azul bajo hasta el final, como el fuego
real).

## 3. El truco que nos faltaba: flujo sin rasgado

Llevar ruido con el flujo a velocidad desigual estira el patrón
hasta rasgarlo. La solución (documentada en un tutorial de lava
en flujo): llevar DOS copias desfasadas medio ciclo y fundir cada
una antes de que se estire demasiado — el fundido esconde el salto
y el loop cierra. Es directamente aplicable a nuestro `frac`:
el flujo de la corteza/brasa con doble copia desfasada π cierra el
loop sin marcas, igual que el ping-pong de fase pero sin invertir
la dirección. Registrarlo como patrón para cualquier deriva con
arrastre (pintura incluida).

## 4. Recetas propuestas (SIN implementar)

- **Mercurio:** fase de 2–3 blobs gigantes → normal por gradiente →
  entorno analítico + Schlick + chispa especular (percentil 98).
  Todo con seed; 0 = off; still = pico; loop por órbita cerrada.
- **Hierro:** fase de 4 blobs como temperatura → corteza por
  umbral (bordes rasgados con warp) → grietas = banda de borde →
  rampa cuerpo negro → `glow` existente para el halo. Flujo con
  doble copia desfasada.

## Referencias

Magma shader: glowing magma under black crust. (s. f.). En
  *Shadcn.io shaders* (placas Voronoi a la deriva + Planck por
  grieta). Recuperado el 30 de noviembre de 2026 de
  https://www.shadcn.io/shaders/magma-shader

Ray Kiln. (2026, 13 de noviembre). *Lava flow* (ruido de flujo con
  doble copia desfasada + temperatura + paleta coseno + corteza).
  Recuperado el 30 de noviembre de 2026 de
  https://www.raykiln.dev/lava-flow/

Sloan, P.-P. J., Martin, W., Gooch, A., y Gooch, B. (2001).
  The lit sphere: A model for capturing NPR shading from art.
  Microsoft Research. Recuperado de
  https://www.ppsloan.org/publications/LitSphere.pdf

Spite. (2026). *How magma flows* (Codevember 2026/23: Voronoi +
  calor horneado + piel de enfriamiento + rampa HDR de 5 paradas).
  Recuperado el 30 de noviembre de 2026 de
  https://spite.github.io/codevember-2026/23/explainer.html

Three.js. (s. f.). *MeshMatcapMaterial* (documentación: mapa de
  esfera horneada como sombreado). Recuperado el 30 de noviembre
  de 2026 de https://threejs.org/docs/pages/MeshMatcapMaterial.html

To-Release. (2013, 1 de septiembre). *Creating a spherical
  environment mapping shader* (fórmula SEM uv desde normal vista).
  Recuperado el 30 de noviembre de 2026 de
  https://www.clicktorelease.com/blog/creating-spherical-environment-mapping-shader/
