# Alfa y fondos — entrega 2: PNG recortado + fondo generado o imagen

Fecha: 2026-12-06
Estado: diseño para aprobación
Depende de: entrega 1 (`2026-12-06-crt-modulation-design.md`)

## Intención y por qué

El tutorial de @FIEND___ pone la foto recortada sobre un fondo negro con
degradado radial y recién ahí la dithera. TRAKKART hoy no puede: la carga
aplana el alfa (`Image.open(path).convert("RGB")` en
`app/services/image_io.py`), el proyecto guarda solo `source.png` y el
pipeline no tiene etapa de composición.

Esta entrega habilita el flujo completo:

1. recortar el sujeto afuera (remove.bg, GIMP, Photoshop) e importar el PNG
   con transparencia;
2. elegir un fondo detrás del sujeto: apagado, degradado lineal, degradado
   radial o una imagen importada;
3. aplanar sujeto + fondo y dithear todo junto, como el tutorial.

El recorte se hace fuera de la app: TRAKKART no agrega segmentación, varita
mágica ni modelo. Eso mantiene el offline y las cero dependencias nuevas.

## Objetivos

- Conservar el alfa al importar PNG/WebP con transparencia (archivo, URL,
  data URL, drag & drop y proyecto).
- Componer el sujeto sobre un fondo antes del dither.
- Cuatro fondos: `off` (relleno plano), `linear`, `radial`, `image`.
- Fondo imagen: cualquier PNG/JPG del disco, ajustado al canvas con cover.
- Guardar y restaurar el fondo en `.trakk`; presets viejos y proyectos
  viejos cargan con defaults.
- Defaults apagados: una imagen RGB opaca con `bg_mode=off` produce los
  mismos bytes que hoy.

## No objetivos

- No hay varias capas apiladas: un sujeto y un fondo. El orden es fijo.
- No hay recorte dentro de la app (varita, chroma key, IA).
- No hay máscara editable ni feather por dentro: el alfa viene del PNG.
- No se agrega alfa a los exports: el resultado sale aplanado (RGB), porque
  el dither necesita un fondo sólido. Un PNG transparente de salida es otro
  feature (existe `vector_black` para SVG).
- No se componen los frames de clip: siguen RGB (el vídeo llega sin alfa).
- Follow-up (dic-2026): los destinos de morph (B/C…) sí conservan el alfa y
  se componen sobre el fondo; el clip sigue fuera.
- No se toca el camino RGB por defecto ni los goldens.

## Decisiones tomadas en la conversación

- El recorte se resuelve afuera (opción A).
- Fondos: imagen + generados (lineal y radial); sin editor de formas
  vectoriales.
- Un solo fondo, no capas.
- Sujeto + fondo se aplanan y se dithean juntos.
- La imagen de fondo vive en la sesión/proyecto; el preset guarda solo el
  modo y los parámetros.
- Orden de entregas: 1 (modulación) y después 2 (esta).

## Restricciones

- Offline, CPU, sin dependencias nuevas.
- Código y docstrings en inglés; documentación, CHANGELOG y commits en
  español.
- Gate antes de commit: `pytest tests -m "not slow" -n auto`, fuzz 120 seed
  7, flake8 a 120.
- `FIELDS == Preset.__dataclass_fields__` y la clasificación de cada campo
  de `RenderSpec` en `SCALE_POLICY`/`NON_SIZE_FIELDS` son gates con test.
- Todo campo que lea `render_base` va en `BASE_FIELDS`, o la caché de base
  sirve píxeles viejos.
- No se sube `SCHEMA_VERSION` ni `FORMAT_VERSION`: las claves nuevas son
  opcionales y los archivos viejos cargan con defaults.
- Límites existentes: `MAX_SIDE=8000`, `MAX_MP=50` (`app/safety.py`).

## Diseño

### 1. Alfa de entrada

- Nuevo helper en `app/services/image_io.py`:
  `decode_keep_alpha(fp_or_bytes) -> Image.Image` que devuelve `RGBA` si la
  imagen tiene un canal alfa con algún píxel no opaco, y `RGB` en caso
  contrario (JPEG, PNG opaco, WebP sin alfa).
- `load_path`, `download_image` y `decode_data_url` usan el helper. El
  chequeo de tamaño (`check_image`) no cambia: mira dimensiones.
- `app/ui/image_flow.py:load_pil` acepta RGBA sin conversión. El historial,
  el preview y el drag & drop ya transportan `Image` genérico.
- El editor de crop opera sobre RGBA (PIL y QImage lo soportan); el visor
  pinta el alfa sobre un damero para que se vea el recorte. Si el damero
  complica, se pinta sobre negro y se avisa en la UI.
- `palette_extract` ya descarta píxeles totalmente transparentes; al
  componer antes del dither esa rama deja de importar para el render.

### 2. Fondo

Campos nuevos del preset (al final, default off):

| Campo | Tipo | Rango | Default |
|---|---|---|---|
| `bg_mode` | str | `off` / `linear` / `radial` / `image` | `"off"` |
| `bg_color` | str hex | `#RRGGBB` | `"#000000"` |
| `bg_color_b` | str hex | `#RRGGBB` | `"#FFFFFF"` |
| `bg_angle` | float | 0–360 | `0.0` |
| `bg_scale` | float | 25–200 | `100.0` |

- `bg_mode=off`: el alfa se aplana sobre `bg_color` (negro por defecto).
  Con una fuente RGB opaca no hay composición y el render es idéntico.
- `linear`: degradado de `bg_color` a `bg_color_b` en el ángulo dado
  (0° = izquierda→derecha).
- `radial`: degradado de `bg_color` en el centro a `bg_color_b` en el
  borde; `bg_scale` es el radio relativo (100 = la esquina).
- `image`: la imagen de fondo de la sesión, ajustada con cover al canvas.
  Si no hay imagen cargada, cae a `bg_color` y la UI lo avisa.
- Sin `bg_center_x/y` en esta entrega: centro fijo 50/50. La forma libre se
  consigue con `image`.
- La imagen de fondo se decodifica a RGB (si trae alfa, se aplana sobre
  negro): un fondo es opaco por definición.

### 3. Composición

Nuevo módulo `app/compose.py`:

```python
def has_alpha(img) -> bool
def build_background(size, spec, bg_image) -> Image.Image   # RGB
def compose_canvas(img, spec, bg_image) -> Image.Image      # RGB
```

`compose_canvas` reemplaza la llamada a `to_canvas` al inicio de
`render_base`:

- Sin alfa: `return to_canvas(...)` exactamente como hoy. El fondo no se
  genera; con una fuente opaca no se vería de todos modos.
- Con alfa:
  1. geometría del sujeto con `to_canvas` (cover/contain/blur/mirror),
  2. la misma geometría sobre el canal alfa para obtener su máscara,
  3. composición `alpha_composite(build_background(size), sujeto)`,
  4. `convert("RGB")`.
- El fondo se construye al tamaño del canvas ya encuadrado, así cubre
  también las barras de `contain`/`blur`/`mirror`.
- Resize con alfa: el redimensionado de un RGBA sin premultiplicar deja
  halos oscuros en los bordes (los píxeles transparentes conservan su RGB).
  La composición/resize del sujeto usa alfa premultiplicado (float32) y
  des-premultiplica antes de componer. Aplica al downscale de preview y al
  encuadre del canvas.
- El canal alfa se trata como una imagen L y se le aplica la misma
  geometría: con `cover` es crop+resize; con `blur` la silueta se difumina,
  que es coherente con el modo.
- Centro y escala del radial se calculan sobre `(w, h)` del canvas final.

Caché:

- El mapa de degradado se cachea por `(w, h, mode, color, color_b, angle,
  scale)` con una sola entrada (mismo patrón que `_sheen_grids`); un canvas
  3000² float32 son ~36 MB.
- La imagen de fondo ajustada se cachea por `(canvas_size, bg_image_id)`.
- `bg_image_id` es un contador de sesión que sube al cargar/limpiar el
  fondo. Entra en `RenderSpec` y en `BASE_FIELDS` para invalidar la base
  cacheada cuando cambian los píxeles del fondo sin cambiar el preset.

### 4. Cableado

- `app/preset_model.py`: los 5 campos y sus defaults. `to_dict`/`from_dict`
  siguen siendo automáticos vía `FIELDS`.
- `app/preset_schema.py`: 5 `_Field` con rangos y listas de valores para
  `bg_mode`. Sin bump de `SCHEMA_VERSION`.
- `app/pipeline.py` (`RenderSpec`): `bg_mode`, `bg_color`, `bg_color_b`,
  `bg_angle`, `bg_scale`, `bg_image` (runtime, `Image | None`),
  `bg_image_id`. Se leen en `from_preset` salvo la imagen/ID, que inyecta
  el caller. `BASE_FIELDS` suma los 5 campos de preset + `bg_image_id`
  (no la imagen: `_stage_key` hace `repr()`, y la identidad del objeto no
  debe entrar en la clave). `NON_SIZE_FIELDS` suma los 7: todos son
  porcentajes/hex/estado o se ajustan al canvas por sí mismos.
- `app/render_params.py`: `preset_to_render_kwargs` agrega `bg_image` y
  `bg_image_id` desde atributos runtime del preset.
- La imagen de fondo viaja como atributo runtime del `Preset` (declarado
  `ClassVar`, fuera de `FIELDS`) para que preview, export y frames la vean
  sin hilos extra: `win.current_params()` asigna `preset.bg_image =
  win.bg_img` y `preset.bg_image_id = win.bg_seq`. Batch reconstruye el
  preset desde dict, así que recibe la imagen por argumento del worker.
- `app/gpu.py`: `_run_chain` compone antes de su cadena (una línea). Si el
  preset usa `bg_image`, el `RenderSpec` la lleva igual; si el backend no
  la soporta, el fallback a CPU ya existe.
- `app/services/render_service.py:downscale_for_preview`: resize con alfa
  premultiplicado cuando el modo es RGBA/LA.
- `app/trakk.py`: `save_project` guarda `source.png` tal cual (RGBA si lo
  es) y, si hay fondo, `background.png`; `project.json` suma
  `"background": {"file": "background.png", "name": ...}`. `load_project`
  decodifica manteniendo alfa y devuelve `bg_img`/`bg_name`; si falta el
  archivo, warning y fondo vacío.
- `app/ui/project_flow.py`: `_project_snapshot` incluye `bg_img`/`bg_name`;
  `apply_project_dict` restaura ambos y sube `bg_seq`.
- `app/batch.py`: abre las entradas conservando alfa; soporta los fondos
  generados. Con `bg_mode=image` cae a `bg_color` y lo reporta por archivo
  (el batch no tiene la sesión); si más adelante se quiere, se pasa la
  imagen como PNG temporal.
- Export/stills/GIF/MP4: sin ramas nuevas; todo pasa por `render_base`.
  La salida es opaca.

### 5. UI

- Nueva sección "Background" en IMAGE (`app/ui/panels/document.py`):
  - combo de modo (Off / Linear / Radial / Image);
  - dos pickers de color (mismo helper que tint);
  - ángulo 0–360 (solo `linear`), tamaño 25–200 (solo `radial`);
  - "Choose image…", nombre del archivo y "Clear" (solo `image`);
  - etiqueta "Cutout" cuando la fuente tiene alfa, para explicar por qué se
    ve el fondo.
- Los controles se habilitan/deshabilitan según el modo. Cambiar cualquiera
  programa refresh (mismo patrón que el resto).
- `app/ui/params_build.py`: getters/setters y las 5 entradas en la tabla de
  campos.
- El aviso "el fondo solo se ve con un PNG transparente" aparece cuando la
  fuente es opaca y `bg_mode != off`; no bloquea.

### 6. Tests

- Alfa:
  - PNG con transparencia → `RGBA`; PNG/JPEG opaco → `RGB`.
  - drag & drop, data URL y descarga conservan alfa.
  - preview y canvas no dejan halo: borde del sujeto sin píxeles oscuros
    (fixture con alfa dura sobre blanco).
- Composición:
  - fuente RGB + `bg_mode=off` → bytes idénticos al baseline (hash).
  - fuente RGBA + `off` → transparente = `bg_color`.
  - `linear` 0°/90° → color correcto en las esquinas opuestas.
  - `radial` → centro `bg_color`, esquina `bg_color_b`; `bg_scale` menor
    mueve la transición hacia el centro.
  - `image` → cover exacto (sin barras), y fallback a `bg_color` sin imagen.
  - `contain` con alfa → las barras muestran el fondo, no negro.
- Preset: roundtrip de los 5 campos; dict viejo carga con defaults;
  `bg_mode` inválido se normaliza a `off`.
- Proyecto: roundtrip con fuente RGBA y fondo; proyecto viejo sin
  `background` carga sin warnings nuevos; fondo faltante → warning y
  fallback.
- Batch: entrada RGBA + fondo generado; `bg_image` reporta el fallback.
- Gates: `FIELDS == dataclass`, `RenderSpec` clasificado, fuzz 120 seed 7,
  goldens de tinta intactos.
- Bench (no gate): 1080² y 3000² con alfa + radial e imagen, s/frame.

### 7. Documentación

- `CHANGELOG.md`: entrada en español (PNG transparente, fondos, salida
  opaca, límites).
- `docs/`: nota corta "Cutouts: export the PNG with alpha, import it, pick
  a background" en la doc de uso que corresponda.

## Riesgos y decisiones abiertas

- **Halos de alfa**: el riesgo visual más probable. Mitigado con resize
  premultiplicado y un test de borde. Si el test muestra diferencias por
  redondeo, se hace el resize en float32.
- **Fondo y encuadre**: el fondo se genera al canvas final, así que no se
  mueve con el zoom del sujeto (a diferencia de una capa de Photoshop que
  se transforma aparte). Es la semántica elegida: fondo de documento.
- **Caché de base**: `bg_image_id` cubre el cambio de píxeles; si se olvida
  subirlo al reemplazar la imagen, el preview queda viejo. Test dedicado.
- **Memoria**: RGBA + fondo al canvas máximo pueden duplicar el pico. Los
  límites de `safety.py` no cambian; se mide y, si hace falta, se avisa como
  ya se hace con `OUTPUT_MP_BUDGET`.
- **Morph y clip**: los destinos de morph B/C… ya conservan el alfa y se
  componen sobre el fondo (follow-up dic-2026); el clip sigue RGB porque el
  vídeo llega decodificado sin alfa.
- **Batch con `bg_image`**: fallback explícito a color. Si se necesita la
  imagen, se agrega pasar un PNG temporal en una iteración siguiente.

## Lo que queda al builder

- Nombres de widgets, getters/setters y textos de tooltip.
- Helper de premultiplicado y dónde vive (compose vs render_service).
- Detalle exacto del diccionario `background` en `project.json`.
- Fixtures y hashes pinneados nuevos.
- Formato de la entrada del CHANGELOG y de la nota de docs.
