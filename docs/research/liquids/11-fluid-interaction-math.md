<!--
================================================================
SÍNTESIS PROPIA (no material de terceros): física de la
interacción entre líquidos y cómo trasladarla a visuales
procedurales offline (Pillow+numpy) para TRAKKART LIQUID v2.17.
Inspiración documentada, no código. Las fuentes consultadas
(ninguna copiada) están en Referencias, formato APA 6.ª ed.
Fecha: 2026-11-30. Rama: feat/liquids (v2.16 en curso).
================================================================
-->

# Interacción entre líquidos: física, matemática y traslado a visuales

**Pregunta que responde:** ¿qué "métodos" (Agua, Agua+Aceite vegetal,
Agua+Aceite de motor, Agua+Pintura, Mercurio, Galio, Cesio, Rubidio,
Hierro fundido) puede ofrecer LIQUID, y con qué matemática barata se
fingen sin simular fluidos de verdad?

**Respuesta corta:** se puede todo como *parecido procedural*, no como
simulación. La viscosidad manda la velocidad y el tamaño de gota; la
tensión interfacial manda la nitidez del borde; la óptica de cada
material (interferencia de película fina, Fresnel metálico, cuerpo
negro) se reduce a una LUT o a una fórmula por píxel. Nada de esto
pide dependencias nuevas ni rompe el determinismo con seed.

---

## 1. Viscosidad: el número que distingue un líquido de otro

Ley de Newton para un fluido simple: el esfuerzo cortante es
proporcional al gradiente de velocidad,

    τ = η · γ̇

donde `η` es la viscosidad dinámica (mPa·s) y `γ̇` la tasa de cizalla.
La pintura es la excepción famosa: es *shear-thinning* (pierde
viscosidad al removerla y la recupera en reposo, por eso no gotea del
pincel pero sí fluye al aplicar la brocha).

Valores medidos a ~20 °C salvo nota (orden de magnitud, no constantes
exactas — la viscosidad depende fuerte de T):

| Líquido | η (mPa·s) | Fuente |
|---|---|---|
| Agua | 1.0 | Elert (s. f.-a); Assael et al. dan 1.0016 a 20 °C |
| Aceite vegetal (canola/maíz/soja/oliva) | ~50–85 | Elert (s. f.-a): canola 57, maíz 65, soja 69, oliva 84 |
| Aceite de motor SAE 20 / SAE 50 | ~125 / ~540 | Hydramotion (s. f.); aceite de máquina ligero 102, pesado 233 |
| Pintura (látex/casa) | ~10² + shear-thinning | Interfilter (s. f.); Elert (s. f.-a) |
| Mercurio | 1.55 | Elert (s. f.-a); Interfilter (s. f.) |
| Galio líquido | 1–2 (>30 °C) | Elert (s. f.-a); Assael et al. (2012), datos de referencia |
| Cesio líquido | 0.69 (en fusión) | U.S. NLM (s. f.): 0.686 cP vía HSDB/Kirk-Othmer |
| Rubidio líquido | ~0.67 (a 38 °C) | Calculado: ν = 0.4573 mm²/s × ρ = 1.475 g/cm³ (ESPI Metals, s. f.) |
| Hierro fundido | ~5.2 (a 1600 °C) | List of viscosities (s. f.): 5.22 a 1600 °C |
| Glicerina (referencia "muy viscoso") | ~1420 | Elert (s. f.-a) |

Lectura para visuales: el rango útil va de ~0.7 (Cs/Rb, casi agua) a
~10²–10³ (aceite pesado, pintura). Son **3 órdenes de magnitud**: no se
fingen con un slider lineal, sino logarítmico. Regla de traslado:

- Alta η → evolución lenta (pocos ciclos por clip), gotas grandes y
  pocas, bordes suaves, warp amortiguado.
- Baja η → evolución rápida, gotas pequeñas y muchas, filamentos,
  warp vivo.

## 2. Tensión superficial e interfacial: por qué no se mezclan

Una molécula en el seno tiene vecinas en todas direcciones; en la
interfaz, no. Crear interfaz cuesta energía `σ` (fuerza/longitud =
energía/área). El sistema minimiza área → las gotas tienden a esferas.
Valores (N/m):

- Agua–aire 0.073; aceites–aire ~0.020–0.030; mercurio ~0.455–0.50
  (el más alto de los líquidos comunes); galio ~0.707; cesio y
  rubidio ~0.04–0.09 cerca de fusión (el rango refleja lo rápido que
  se oxidan y lo sensible que es la medida).
- Agua–aceite (interfacial): orden de decenas de mN/m, intermedio
  entre ambas superficies libres; basta el orden, no el dígito.

La presión salta al cruzar una gota esférica (Young-Laplace):

    Δp = 2σ / R

y si el aceite moja o no al agua lo decide el balance de cohesión vs
adhesión (mojado total = película; mojado parcial = lentes y gotas,
que es lo que queremos ver). Traducción a visuales:

- `σ` alta → borde DURO y gotas redondas (mercurio: umbral alto +
  transición abrupta).
- `σ` baja → borde BLANDO, emulsión, mezcla (pintura en agua:
  filamentos que se disuelven).
- Cobertura (película vs lentes aisladas) = umbral global de la fase.

## 3. La matemática que NO vamos a resolver (y por qué)

El flujo incompresible real obedece a Navier-Stokes + continuidad:

    ρ(∂v/∂t + v·∇v) = −∇p + η∇²v + f  ;  ∇·v = 0

Tres familias la resuelven en gráficos, y las tres quedan fuera:

- **Grid euleriano (Stam, 1999):** advecta hacia atrás
  (semi-lagrangiano, incondicionalmente estable), difunde implícito y
  proyecta Poisson para ∇·v = 0. Barato por paso, pero cada frame a
  1688×3000 pide difuso + Poisson iterativos sobre 5 Mpx, ×154
  frames por clip. Minutos por efecto y disipación numérica que mata
  el determinismo fino.
- **SPH lagrangiano (Müller et al., 2003):** partículas con núcleos
  de suavizado, presión/viscosidad/tensión del propio N-S. En 2003,
  1300–5000 partículas iban a 5–25 fps a baja resolución; a
  resolución documento harían falta ~10⁵ y reconstruir superficie
  (marching cubes) por frame. Fuera de presupuesto CPU y de
  `C:\venvs\dev`-exe-ligero.
- **Level set (Osher y Sethian, 1988; revisión Sethian y Smereka,
  2003):** interfaz implícita φ(x,t) = 0 que se mueve por EDP. La
  herramienta exacta para dos fases… y un resolvedor EDP completo.
  No.

Conclusión de diseño: N-S nos dice *qué magnitudes importan*
(η, σ, ρ) pero los visuales salen de **campos procedurales
baratos** (ruido con seed + umbral + envolvente senoidal), que ya
son la casa: warp, goo y caustic.

## 4. Traducción a visuales, pareja por pareja

### 4.1 Agua sola
Base actual: caustic suave + warp leve. Sin motor nuevo.

### 4.2 Agua + Aceite vegetal (el spike)
Dos campos de fase: agua = fondo que se desplaza (warp lento),
aceite = blobs grandes y pocos (goo: 3–5 blobs, radio grande,
umbral medio-alto) con tinte dorado multiplicativo y caustic
atenuado encima (el aceite rompe el brillo del agua). Borde
medio-duro (menisco: oscurecer ~35 % el borde de la máscara).
Evolución lenta (η ~60× la del agua → 1 ciclo por clip como mucho).

### 4.3 Agua + Aceite de motor (iridiscencia)
Igual que 4.2 pero blobs oscuros + **sheen arcoíris en el borde**.
La física es interferencia de película fina: la luz reflejada
arriba y abajo de la película recorre `2·n·t` extra; con un cambio
de fase de π en la primera reflexión, el color reforzado depende
del espesor `t`:

    2·n·t = (m + ½)·λ   (n_aceite ≈ 1.44–1.52 > n_agua ≈ 1.33)

Implementación barata: el espesor `t(x,y)` SE FINGE con el propio
campo de fase reescalado (o un fbm con otro seed); por píxel se
evalúa qué λ cumple la condición para m = 0,1,2 y se pinta ese
tono. Sin trazado, sin espectro real: una LUT espesor→tono. Solo
vive en el borde/lente del aceite (sheen 0 = off, regla intacta).

### 4.4 Agua + Pintura (marmolado)
La pintura es muy viscosa y no newtoniana: no hace gotas, hace
**vetas**. Warp fuerte y direccional + blobs opacos de umbral bajo
que el warp estira (fingido de digitación Saffman-Taylor: un
fluido poco viscoso empujando a otro muy viscoso forma dedos).
Borde blando, mezcla parcial. Evolución muy lenta.

### 4.5 Mercurio (metal espejo, frío)
Física: metal = índice de refracción **complejo** (n + ik); no hay
transmisión, todo el color viene del Fresnel. Aproximación de
Schlick (un escalar F0 por canal basta):

    F ≈ F0 + (1 − F0)·(1 − cosθ)⁵,   F0(metales) ≳ 0.5 (casi espejo)

En dither no hay θ ni rayos: se traduce a **contraste extremo**
(monocromo casi B/N), umbral de goo alto con borde durísimo, y
"chispa" especular (píxeles sobre el percentil 98 → blanco) con
caustic como centelleo. Tinte frío leve. Gotas perfectamente
redondas y enormes (σ altísima): 1–3 blobs gigantes que se
persiguen (evolución media: η baja pero σ domina la forma).

### 4.6 Galio / Cesio / Rubidio (primos del mercurio)
Misma receta que el mercurio, parametrizada: F0 algo menor (menos
espejo), gotas más pequeñas y nerviosas (σ 5–10× menor que Hg),
tinte apenas cálido en Cs. Salen gratis una vez que existe el
método Mercurio: son filas de una tabla, no motores nuevos.
(Ojo de laboratorio, no de motor: Cs y Rb funden a 28–39 °C y se
oxidan al instante; el dato visual es "metal blando que se
comporta casi como agua pero pesa y brilla").

### 4.7 Hierro fundido (metal caliente: emisivo, no reflectivo)
A ~1800 K el color NO lo manda el Fresnel sino el cuerpo negro
(ley de Planck; pico de Wien en infrarrojo, vemos la cola visible):
1000 K rojo → 1500 K naranja → ~1800 K (fusión del hierro, 1811 K)
naranja-amarillo; nunca blanco-azulado. Receta: goo de borde
medio (costras oscuras flotando) + mapa emisivo negro→rojo→
naranja→amarillo por LUT de temperatura + `glow` existente para el
halo. El color sale de la temperatura, no de la luz: funciona
incluso sobre dither 1-bit (puntos calientes = puntos densos).

## 5. Parámetros tentativos del futuro motor (v2.17, SIN implementar)

Un solo campo de receta por método, nombres tentativos:

- `phase` A (base) y B (segunda): campos [0,1] con seed propio.
- `separation` 0–1: cuánto se repelen (máscara B donde A es alta).
- `droplets` (conteo, tamaño) por fase; `edge` (ancho, oscurecido)
  para el menisco; `coverage` (umbral global: película vs lentes).
- `tint` por fase, `contrast`, `sheen` 0–1 (iridiscencia, 0 = off),
  `evolution` (ciclos por clip, entero, comparte Flow/Speed).
- Todo con seed; todo con regla 0 = off donde aplique; still = pico.

Cada método congelado (A) = una fila de esta tabla. `Custom` (B,
v2.18) = exponerla en UI. El coste por frame medido del prototipo
de dos fases (0.65 s a documento, ~0.11 s a 720p) ya acota el
presupuesto: el motor nuevo cuesta lo mismo que la cadena actual.

## Referencias

Assael, M. J., Armyra, I. J., Brillo, J., Stankus, S. V., Wu, J., y
  Wakeham, W. A. (2012). Reference data for the density and
  viscosity of liquid cadmium, cobalt, gallium, indium, mercury,
  silicon, thallium, and zinc. *Journal of Physical and Chemical
  Reference Data, 41*(3), 033101. https://doi.org/10.1063/1.4729873

Bird, R. B., Stewart, W. E., y Lightfoot, E. N. (2007). *Transport
  phenomena* (2.ª ed.). New York, NY: Wiley.

Blinn, J. F. (1982). A generalization of algebraic surface drawing.
  *ACM Transactions on Graphics, 1*(3), 235–256.
  https://doi.org/10.1145/357306.357310

Brennen, C. E. (s. f.). *Surface tension*. En *Internet book on
  fluid dynamics*. California Institute of Technology. Recuperado
  el 30 de noviembre de 2026 de
  http://brennen.caltech.edu/fluidbook/fluidstatics/surfacetension.pdf

de Gennes, P.-G., Brochard-Wyart, F., y Quéré, D. (2004).
  *Capillarity and wetting phenomena: Drops, bubbles, pearls,
  waves*. New York, NY: Springer.

Elert, G. (s. f.-a). Viscosity. En *The Physics Hypertextbook*.
  Recuperado el 30 de noviembre de 2026 de
  https://physics.info/viscosity/

Elert, G. (s. f.-b). Color. En *The Physics Hypertextbook*.
  Recuperado el 30 de noviembre de 2026 de
  https://physics.info/color/

Engineering ToolBox. (s. f.). Liquids — Dynamic viscosities.
  Recuperado el 30 de noviembre de 2026 de
  https://www.engineeringtoolbox.com/absolute-viscosity-liquids-d_1259.html

ESPI Metals. (s. f.). *Rubidium* (datos técnicos: viscosidad
  cinemática y tensión superficial del líquido). Recuperado el 30
  de noviembre de 2026 de
  https://www.espimetals.com/index.php/technical-data/193-Rubidium

Giangrandi, C. (s. f.). Black body radiation and color
  temperature. Recuperado el 30 de noviembre de 2026 de
  https://www.giangrandi.org/optics/blackbody/blackbody.shtml

Gulbrandsen, O. (2014). Artist friendly metallic Fresnel.
  *Journal of Computer Graphics Techniques, 3*(4). Recuperado de
  http://jcgt.org/published/0003/04/03/paper.pdf

Hydramotion. (s. f.). *Units of viscosity* (tabla: aceites motor
  SAE y líquidos comunes, cP a 20 °C). Recuperado el 30 de
  noviembre de 2026 de
  https://www.hydramotion.com/uploads/view/20160224144736_Hydramotion_Viscosity_Units.pdf

Interfilter. (s. f.). Viscosity (tabla: agua, aceites, pintura,
  mercurio, ~mPa·s). Recuperado el 30 de noviembre de 2026 de
  https://www.interfilter.com/knowledge-base/viscosity

Korkmaz, S. D., y Korkmaz, Ş. (2009). Determination of surface
  properties of liquid simple metals. *Optoelectronics and
  Advanced Materials – Rapid Communications, 3*(2), 116–119.

List of viscosities. (s. f.). En *Wikipedia*. Recuperado el 30 de
  noviembre de 2026 de https://en.wikipedia.org/wiki/List_of_viscosities

Massachusetts Institute of Technology. (2010). *18.357 Interfacial
  phenomena* (notas del curso, PDF). En *MIT OpenCourseWare*.
  Recuperado el 30 de noviembre de 2026 de
  https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/

Müller, M., Charypar, D., y Gross, M. (2003). Particle-based fluid
  simulation for interactive applications. En D. Breen y M. Lin
  (Eds.), *Proceedings of the Eurographics/SIGGRAPH Symposium on
  Computer Animation* (pp. 154–159). Eurographics Association.
  Recuperado de https://cgl.ethz.ch/Downloads/Publications/Papers/2003/Mue03b/Mue03b.pdf

OpenStax. (s. f.). 27.7 Thin-film interference. En *College
  Physics 2e*. Rice University. Recuperado el 30 de noviembre de
  2026 de https://openstax.org/books/college-physics-2e/pages/27-7-thin-film-interference

Osher, S., y Sethian, J. A. (1988). Fronts propagating with
  curvature-dependent speed: Algorithms based on Hamilton–Jacobi
  formulations. *Journal of Computational Physics, 79*(1), 12–49.

Perlin, K. (1985). An image synthesizer. *ACM SIGGRAPH Computer
  Graphics, 19*(3), 287–296.

Perlin, K. (2002). Improving noise. *ACM Transactions on
  Graphics, 21*(3), 681–682.

Saffman, P. G., y Taylor, G. I. (1958). The penetration of a fluid
  into a porous medium or Hele-Shaw cell containing a more
  viscous fluid. *Proceedings of the Royal Society of London.
  Series A, 245*(1242), 312–329.
  https://doi.org/10.1098/rspa.1958.0085

Schlick, C. (1994). An inexpensive BRDF model for physically-based
  rendering. *Computer Graphics Forum, 13*(3), 233–246.

Sethian, J. A., y Smereka, P. (2003). Level set methods for fluid
  interfaces. *Annual Review of Fluid Mechanics, 35*, 341–372.

Stam, J. (1999). Stable fluids. En *Proceedings of SIGGRAPH ’99*
  (pp. 121–128). ACM. Recuperado de
  https://www.josstam.com/_files/ugd/cf1fd6_898fe9b63df94668907b8efba.pdf

U.S. National Library of Medicine. (s. f.). Cesium (CID 5354618):
  viscosidad 0.686 cP y tensión superficial 39.4 mN/m en fusión
  (vía HSDB/Kirk-Othmer). En *PubChem*. Recuperado el 30 de
  noviembre de 2026 de
  https://pubchem.ncbi.nlm.nih.gov/compound/Cesium

Wolfe, J. (s. f.). Thin film interference and reflections. En
  *Physclips*. University of New South Wales. Recuperado el 30 de
  noviembre de 2026 de
  https://www.animations.physics.unsw.edu.au/jw/light/thin-film-interference-and-reflections.htm
