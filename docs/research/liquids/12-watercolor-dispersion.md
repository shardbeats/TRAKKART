<!--
================================================================
SÍNTESIS PROPIA (no material de terceros): cómo fingir acuarela
dispersándose en agua, vista de lado, sin simular fluidos de verdad.
Inspiración documentada, no código. Las fuentes consultadas
(ninguna copiada) están en Referencias, formato APA 6.ª ed.
Fecha: 2026-11-30. Rama: feat/liquids (v2.17.x en curso).
Motivo: el spike de Pintura (marmolado por warp) no convence; el
dueño espera humo de acuarela en agua, no vetas.
================================================================
-->

# Acuarela en agua (vista lateral): dispersión sin simulación

**Pregunta que responde:** ¿cómo se finge pintura que cae en agua y se
abre como humo — columna que baja, cabeza de hongo, zarcillos, velo —
con Pillow+numpy, determinista y en loop, sin resolver Navier-Stokes?

**Respuesta corta:** se puede, y hay tres métodos en línea para
reusar (la idea, no el código): advección semi-lagrangiana de Stam
sin el solver de presión, acuarela de Curtis reducida a sus dos
efectos baratos, y penacho analítico estilo Inkflow. Los tres
combinan en una receta de ~60 líneas.

---

## 1. Lo que hay que fingir (física de juguete)

Una gota de tinta en agua quieta, vista de lado: cae una columna,
la cabeza enrolla en anillo de vórtice (hongo), los flancos
ondulan y sueltan zarcillos finos, todo se disipa a velo. Parámetros
que mandan: velocidad de caída, difusión (cuánto se abre la columna,
como raíz del tiempo), disipación (cuánto se borra el rastro) y
granulación (el pigmento se asienta en el grano).

## 2. Método A — Stam sin presión (advección + disipación)

El truco de Stam (1999) que lo hizo estable: no empujar el
pigmento hacia adelante, sino preguntar por cada píxel "¿de dónde
vino lo que ahora está aquí?" y copiar de un paso atrás
(semi-lagrangiano, incondicionalmente estable). La receta completa
son 4 pases (inyectar, advectar, difundir, proyectar), pero para
tinta decorativa la proyección (Jacobi de presión, lo caro) sobra:
basta advectar el campo de pigmento con un campo de velocidad
barato y disipar (`valor × (1 − disipación)`). La velocidad ni
siquiera se simula: ruido de dominio con deriva lenta descendente
vale — es lo mismo que ya hace `liquid_warp` (remap por campo
horneado), solo que aplicado al pigmento en vez de a la imagen,
acumulado en el tiempo y con blur creciente. Coste por frame:
un remap + un blur ≈ lo que ya cuesta warp.

## 3. Método B — Curtis reducido (borde + grano)

Curtis et al. (1997) es la referencia canónica de acuarela: tres
capas (agua superficial, deposición, capilar) con adsorción y
desorción de pigmento. El solve completo queda fuera (como todo
Navier-Stokes en este proyecto), pero sus dos efectos visuales
baratos entran tal cual:

- **Borde oscuro:** el pigmento migra al borde de la mancha
  (tensión superficial + evaporación). Es nuestro `meniscus_edge`
  con el signo ya correcto: oscurecer el borde de la máscara.
- **Granulación:** el pigmento se asienta en el grano del papel.
  Traducción: modular la deposición con ruido de valor de alta
  frecuencia (el grano ya existe como concepto en `grain`; aquí
  vive dentro del pigmento, no encima del dither).

Hay demo didáctica en línea (washes-js) que hace exactamente este
recorte — Curtis sin el solve de aguas someras — y confirma que el
recorte conserva el look. La patente US6198489B1 describe la misma
operación de borde (blur gaussiano de la máscara + resta
proporcional) por si hace falta la formulación cerrada.

## 4. Método C — Penacho analítico (Inkflow)

Un shader en línea (Inkflow, 2026) construye el penacho sin
feedback ni sim: columna que baja rápido y frena, ancho que crece
con la raíz de lo recorrido (difusión) más bulto en la cabeza
(anillo de vórtice), warp de dominio cuya amplitud crece lejos del
punto de caída (el cuello fresco queda limpio, el cuerpo viejo
pliega), ruido *ridged* estirado en vertical para los zarcillos, y
ciclo de vida por gota (aparece, se disuelve, vuelve). Cada gota
lleva fase propia; el tiempo global solo modula. Para loop
perfecto: la edad de cada gota se deriva de `frac` (como la
órbita de nuestros blobs), no de un reloj — nace y muere dentro
del ciclo.

## 5. Receta propuesta para Pintura v2 (SIN implementar)

Campo de pigmento (blobs, seed propia) que cada frame:

1. cae (`frac` → desplazamiento vertical cíclico, frenando abajo),
2. se advecta con el warp de dominio existente (una línea: reusar
   el remap, sin código nuevo de velocidad),
3. se disipa (blur gaussiano σ ∝ edad + `×(1 − k)`),
4. se deposita con borde oscuro (`meniscus_edge`) y grano
   (ruido de valor fino),
5. se disuelve al final del ciclo y renace (vida por gota, como C).

El agua = fondo (warp lento + caustic atenuado, como hoy). La
pintura se mezcla encima como fase (composite/máscara ya existen
en `liquid_fields`). Todo con seed; 0 = off; still = pico;
loop por construcción. Coste estimado: un remap + un blur por
frame sobre el coste actual — dentro del presupuesto medido
(0.65 s/fase a documento).

## Referencias

Curtis, C. J., Anderson, S. E., Seims, J. E., Fleischer, K. W., y
  Salesin, D. H. (1997). Computer-generated watercolor. En
  *Proceedings of SIGGRAPH ’97* (pp. 421–430). ACM.
  https://doi.org/10.1145/258734.258896

Curtis, C. J., et al. (1998). *Computer generated watercolor*
  (Patente EE. UU. n.º 6,198,489). U.S. Patent and Trademark Office.
  Recuperado de https://patents.google.com/patent/US6198489B1/en

Castavridis, C. (s. f.). *Washes reference gallery* (demo didáctica
  de Curtis simplificado). Recuperado el 30 de noviembre de 2026 de
  https://castavridis.github.io/washes-js/reference/papers/curtis-watercolor-demo.html

Carter, E. T. (2026). *Inkflow* (shader: penacho analítico de tinta
  en agua, MIT). Recuperado el 30 de noviembre de 2026 de
  https://shader.gallery/inkflow/

Stam, J. (1999). Stable fluids. En *Proceedings of SIGGRAPH ’99*
  (pp. 121–128). ACM. (Divulgación del método: Easymaking Shader Lab
  L28; glslop Stable Fluids — advección semi-lagrangiana y
  disipación, consultados el 30-11-2026.)
