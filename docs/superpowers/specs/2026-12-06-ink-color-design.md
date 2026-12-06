# Ink con color de la imagen (B) — diseño

Fecha: 2026-12-06
Estado: aprobada e implementada
Relacionado: `docs/superpowers/specs/2026-12-06-ink-deform-design.md`

## Intención

El ink actual es un pigmento multiplicativo hacia negro (`base * (1 - alpha)`).
En fotos con color, las zonas densas se leen como tinta negra y rompen la
integración con la imagen. Queremos que cada splat herede el color de la
foto: tinta coloreada, no sombra neutra.

El usuario eligió la opción **B** (tinta multicolor real por splat) y pidió
**no descartar A** (sombra coloreada local): A queda como modo alternativo
interno para comparar y como plan B si B no convence.

## Objetivo

- Los splats toman color de la imagen en su punto de inyección.
- El color viaja con el flujo (se advecta), así un splat nacido en una zona
  roja sigue rojo aunque cruce una zona azul.
- El resultado sigue siendo tinta: oscurece y conserva la textura de la foto;
  no es pintura opaca que tapa la imagen.
- `amount=0` identidad; `pre_ink=0` byte-idéntico; continuación bit a bit.
- Sin knobs nuevos en preset/UI por ahora (el color es automático).

## No objetivos

- No se añade selector de color ni control “Color ink” en la UI en esta fase.
- No se toca morpho, warp, goo, caustic, ni el orden LIQUID.
- No se cambia la cobertura/alpha: la forma, densidad y animación del dye
  siguen siendo las actuales.
- No se expone A en preset/UI todavía; solo API interna.

## Anti-objetivos

- Que la tinta desaparezca sobre fondos planos (camuflaje): el color se
  oscurece y satura para que siempre se lea como pigmento.
- Que B tape la foto con parches planos: el compuesto es multiplicativo,
  conserva el detalle local.
- Que dos imágenes distintas compartan caché de continuación por error.

## Enfoques considerados

- **A. Sombra coloreada local.** El pigmento se mezcla hacia una versión
  oscura/saturada del color local de la foto. Barato, integrado, pero no
  tiene “gotas” con identidad propia.
- **B. Tinta multicolor real (elegida).** Cada splat muestrea un color de la
  imagen y el dye se vuelve color (3 canales advectados). Es la opción que
  el usuario quiere ver.
- **C. Tinte global.** Un color dominante para todos los splats; descartado
  por monótono.

B se implementa; A se conserva como `ink_color="shadow"`.

## Diseño

### 1. Campo empacado

El estado de simulación pasa de `dye (dh, dw)` a un campo
`F (dh, dw, C)`:

- `C=1`: canal de cobertura (modo `shadow`/`black`, y `ink_dye`).
- `C=4`: `[masa, r, g, b]` premultiplicado (modo `photo`, B).

`F[..., 0]` es la masa de dye actual (misma ecuación y disipación).
`F[..., 1:]` es `color_rgb * delta_masa`, es decir, color premultiplicado.
La invariancia `color = rgb / masa` se mantiene porque ambos canales se
advectan y disipan con el mismo operador.

`_sample` ya soporta un eje de canal al final (`f[y0, x0]` devuelve
`(..., C)`), así que la advección del dye y del color es una sola llamada
por paso, no cuatro.

### 2. Inyección de color

`_inject` recibe el color del splat (float RGB 0..1) y suma:

```
delta = dye_gain * exp(-r² / 2σ²)
F[..., 0] += delta
F[..., 1:] += color * delta[..., None]
```

Los splats que se solapan mezclan color ponderado por masa.

### 3. Color por splat

En `liquid_ink`, antes de hornear:

- Reescalar la imagen de entrada a la malla de dye `(dh, dw)` (LANCZOS).
- Para cada centro determinista de `sample_blobs`, tomar la media de una
  ventana de radio `max(3, 0.04 * min(dh, dw))`.
- Oscurecer y saturar para que se lea como tinta (provisional):
  `shade = 0.55 * rgb`, luego `shade = gray + (shade - gray) * 1.15`,
  clip 0..1. `gray` es la media de los tres canales.
- Un splat sobre una zona neutra conserva un gris oscuro (no hay color que
  heredar); es el mismo comportamiento que A en esa zona.

El vector de colores por splat es determinista para una imagen y un seed.
Entra en la clave de caché como fingerprint (uint8) para que dos fotos
distintas no compartan continuación.

### 4. Composición

Alpha `a` se calcula exactamente como hoy (percentiles, smoothstep,
`density`, `detail`, `amount`); no cambia.

Pigmento por píxel `ink_rgb` (0..1) y compuesto multiplicativo:

```
ink_rgb = resize(pig / max(dye, eps))
out = base * (1 - a * (1 - ink_rgb))
```

Esto oscurece hacia el color del splat, no hacia negro, y conserva la
textura de la foto. Con `ink_rgb = 0` se recupera el look negro actual.

Modos (`ink_color`, keyword-only, interno):

- `"photo"` (B, default): color advectado por splat.
- `"shadow"` (A): `ink_rgb = shade(base)` por píxel; no necesita 3 canales
  (C=1) y es el fallback barato.
- `"black"`: `ink_rgb = 0` (look anterior exacto, solo para regresión).

`ink_color` entra en la clave de caché. No entra en `InkParams` ni en
preset/schema/UI en esta fase.

### 5. Deform, muros y orden

- `deform` sigue siendo solo de salida: remapea `base` antes de componer.
  El color se muestrea de la imagen original (origen del splat).
- Celdas muro: masa y color a cero; la imagen sólida se conserva como hoy.
- `ink_dye` sigue devolviendo solo el canal de masa (C=1), sin color.
- `amount=0` retorna el input sin calcular nada.

### 6. Caché de continuación

- Clave: `(dh, dw, vh, vw, seed, wall_fp, params, carry_map, ink_color,
  color_fp)`.
- Snapshots incluyen `F` (y `Sy, Sx` si `carry_map`), con `C` según el modo.
- Avanzar desde snapshot debe seguir siendo bit a bit idéntico a empezar
  de cero.

## Coste

Solo con `Ink > 0`. El color añade 3 canales float32 en la malla de dye
(512² por defecto ≈ 3 MB extra) y más ancho de banda en una única
advección. Se mide a 900²; si el coste supera ~2× el actual se optimiza
antes de fijar el look (p. ej. color a media resolución). El resto del
solver (velocidad, presión) no cambia.

## Aprobación visual

Antes de fijar constantes y golden se renderizan candidatos sobre la fuente
sintética, blanco y gris 96:

- B con `shade` 0.45 / 0.55 / 0.65.
- A (`shadow`) como referencia de fallback.
- Una foto con zonas de color distintas para ver si los splats conservan
  su color al viajar.

El usuario elige; ese valor pasa a constante y golden. Sin aprobación visual
no se cierra.

## Tests / aceptación

- Los splats de una imagen bicolor producen tintas distintas (rojo vs azul).
- El color viaja: un splat inyectado en una zona coloreada mantiene su tono
  al cruzar otra zona.
- `amount=0` identidad (mismo objeto/bytes).
- `pre_ink=0` byte-idéntico.
- Continuación bit a bit con color y cambio de caché al cambiar la imagen
  (mismo seed, colores distintos → clave distinta).
- Muros conservan la imagen; `deform` + color componen en el orden correcto.
- `ink_dye` intacto; `shadow` y `black` reproducen su look esperado.
- Golden de ink actualizado a propósito (el look negro deja de ser default).

## Decisiones mías (para revisar)

- Compuesto multiplicativo hacia el color, no alpha-over: conserva textura y
  evita parches planos.
- Oscurecer el color muestreado (`0.55`) para que la tinta se lea incluso
  sobre fondos del mismo tono.
- Media de ventana (no píxel único): menos ruido, mejor color representativo.
- A como modo interno, sin UI, para no ampliar el preset antes de validar B.
- `"black"` se conserva solo como referencia de regresión.

## Aprobación (2026-12-06)

- Look elegido: **B (`photo`)** con `_INK_COLOR_GAIN = 0.55` (opciones 0.45 /
  0.55 / 0.65 presentadas sobre `source.png` 900² y cuadrantes de color;
  A `shadow` y `black` como referencias).
- Evidencia visual: `F:\TEMP\temp\opencode\ink-color\contact_sheet.png` y
  `contact_sheet_quadrants.png` (fuera del repo).
- Coste medido a 900² con 120 pasos: `photo` ≈10.8 s / 241 MB pico / 84 MB
  retenidos vs `black` ≈5.8 s / 199 MB / 45 MB (≈1.8× tiempo, +~40 MB).
- Golden nuevo de 24² (`photo`): `2a82dc461447a671780e5420832fb98f76d31fa31738dc0745db80910daec1a3`.
  El look negro queda pineado con `ink_color="black"` y el hash anterior.
