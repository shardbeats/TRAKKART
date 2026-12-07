# Recortes y fondos

TRAKKART compone la imagen sobre un fondo **antes** del dither. Así el efecto
se aplica a la escena completa (recorte + fondo), como en el tutorial CRT.

## Recorte con alfa

El recorte se hace fuera de la app (Photoshop, GIMP, remove.bg offline, etc.).
Exporta el sujeto como **PNG con transparencia** y ábrelo en TRAKKART: la carga
conserva el alfa cuando algún píxel es realmente transparente.

- Un PNG/WebP **opaco** se carga como RGB igual que siempre; el render por
  defecto es byte-idéntico al de antes.
- La app no hace segmentación, varita mágica ni IA: solo respeta el alfa que ya
  trae el archivo.
- El alfa se usa para componer; la **salida siempre es RGB opaca** (no se
  exporta transparencia).

## Fondo

En la página **IMAGE**, sección **Background**:

| Modo | Qué hace |
| --- | --- |
| `Off` | Sin composición (por defecto). |
| `Linear` | Degradado entre **Color** y **End** con **Angle** 0-360 (0 = izquierda → derecha). |
| `Radial` | Degradado radial centrado en el canvas; **Scale** 25-200 % (100 = esquina). |
| `Image` | Imagen de sesión ajustada en `cover`; ideal para fondos de foto o textura. |

- El fondo es del tamaño del documento (respeta `ratio`/`contain`: también
  rellena las barras).
- La imagen de fondo se elige con **Choose image…** y vive solo en la sesión: no
  se guarda en el preset. `.trakk` sí la guarda y la restaura.
- Si la fuente no tiene alfa aparece el aviso *“Background only shows through a
  transparent PNG”*: el fondo queda tapado por la imagen opaca.

## Batch

Un lote no puede transportar la imagen de sesión, así que `bg_mode="image"` cae
a `bg_color` y cada archivo procesado devuelve un aviso
`background image not available in batch: using bg_color`. Los modos
`linear`/`radial` funcionan igual en lote.

## Límites conocidos

- Una sola capa de fondo (sin capas múltiples).
- Sin alfa de salida: el resultado se aplana antes de exportar.
- Los modos Morph/Dissolve trabajan en RGB; el fondo se aplica al still base,
  no a las partículas.
