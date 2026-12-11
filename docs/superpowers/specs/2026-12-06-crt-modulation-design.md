# Modulación CRT sin Photoshop — entrega 1: modo `mod` + blend Color

Fecha: 2026-12-06
Estado: diseño para aprobación

## Intención y por qué

El hilo de @FIEND___ (11/05/2025) explica un GIF glitch/CRT hecho con
Photoshop + Dither Boy: 3 frames del mismo dither variando un solo knob,
blur en cada capa con blend Screen, la foto original encima en blend Color,
fondo radial y loop a velocidad máxima.

TRAKKART ya tiene el dithering, el glow (blur + Screen + umbral), el modo
`crt`, la rotación de tono y el export GIF/MP4. Esta entrega agrega las dos
piezas que faltan para el núcleo del efecto:

1. un modo de animación que varíe **un solo** parámetro de dither por frame;
2. un blend **Color** real que tome tono/saturación de la fuente y conserve
   la luminancia del dither.

El fondo (imagen o generado) y la importación de PNG con transparencia son
la **entrega 2**; este documento no los incluye. Se separaron porque el fondo
toca importación, proyecto y composición, y no debe bloquear la animación.

## Objetivos

- Nuevo modo de animación `mod` (CRT modulation): N frames con el mismo
  render, variando solo el `threshold` del dither en una rampa lineal.
- Blend Color opcional: croma de la fuente, luma del dither, con opacidad.
- Todo apagado por defecto; con los valores por defecto los bytes no cambian.
- El preset guarda y restaura los campos nuevos; los presets viejos cargan
  con defaults.
- UI: modo en MOTION, blend en COLOR.
- Export GIF/WebP/APNG/MP4 y batch funcionan sin ramas nuevas por modo.

## No objetivos

- No hay alfa, cutout, fondos ni capas: entrega 2.
- No se toca el modo `crt` ni `glitch`, ni el orden LIQUID, goo, warp, morpho,
  caustic o ink.
- No se tocan `tests/reference_hashes.json` ni los goldens de tinta.
- No se persigue el delay de 0.001 s de Photoshop: el mínimo de TRAKKART es
  2 fps (0.5 s) y el máximo 60 fps.
- No se agregan dependencias (numpy/Pillow/numba ya están).

## Anti-objetivos

- Que activar `mod` con `motion_amount=0` cambie píxeles (debe congelar).
- Que el blend Color altere la luminancia del dither.
- Que el camino por defecto pague coste: sin `mod` y con `color_blend=0`, el
  pipeline no ejecuta trabajo nuevo.

## Restricciones

- Offline, CPU, sin dependencias nuevas.
- Código y docstrings en inglés; documentación, CHANGELOG y commits en
  español.
- Gate antes de commit: `pytest tests -m "not slow" -n auto` en verde,
  `python tools/fuzz_presets.py --cases 120 --seed 7`, flake8 a 120.
- `app/preset_model.py` afirma que `FIELDS == Preset.__dataclass_fields__`:
  cada campo nuevo va en la dataclass, en la tabla del schema y en la UI.
- `app/services/render_service.py` exige que cada campo de `RenderSpec` esté
  en `SCALE_POLICY` o en `NON_SIZE_FIELDS` (test pin).
- `app/pipeline.py` exige que todo campo que lea `render_base` esté en
  `BASE_FIELDS` para no servir bases cacheadas obsoletas.
- No se sube `SCHEMA_VERSION`: los campos nuevos son opcionales y
  `from_dict` ya rellena las claves faltantes con el default.

## Enfoques considerados

### A. Solo receta, cero código

Preset actual + modo `crt` o `hue` + glow + `pre_hue` + viñeta, exportado a
GIF. Se puede hacer hoy. No reproduce la modulación (los frames no varían un
knob de dither) y el tinte por rotación de tono no es el blend Color.
Descartado para el objetivo "método exacto".

### B. Solo el modo `mod`

Un modo nuevo que varía `threshold` por frame, reutilizando el glow que ya
existe. Es el núcleo del tutorial, de bajo riesgo y fácil de testear. No
resuelve el tinte de color. Descartado como solución completa.

### C. `mod` + blend Color (elegido)

Agrega las dos piezas con campos propios, ambos default-off. Es la opción que
reproduce el núcleo del tutorial sin Photoshop. El fondo radial se evaluó en
la conversación y se movió a la entrega 2, donde pasa a ser un fondo real
detrás de un PNG recortado (hoy TRAKKART no conserva alfa, así que un radial
acá sería solo una caída sobre la imagen).

## Diseño

### 1. Modo `mod` (CRT modulation)

- Se agrega `"mod"` al final de `GIF_MODES` en `app/anim/limits.py`.
- `GIF_MODE_INFO["mod"] = ("CRT modulation", "One dither knob steps across
  the clip; everything else holds still. Pair it with glow and a Color
  tint.")`.
- El combo de MOTION ya lista `GIF_MODES`; el modo aparece como `mod` y la
  descripción debajo explica qué hace. No se reordenan los modos existentes.
- `app/anim/frames.py` (`iter_plain_frames`) lo trata como modo no-particle:
  no phase, no hue, no glitch, no sheen, no grain extra. Solo cambia el
  threshold.

Cálculo por frame (`i` de `0..n-1`, `n >= 2`):

```python
amt = motion_amount          # 0..3
step = mod_step              # 0..64, default 6
base = float(preset.threshold)
delta = step * amt * (i / (n - 1))
kwargs["threshold"] = min(255.0, max(0.0, base + delta))
```

- La rampa es monótona (como el tutorial: 19 → 20 → 21) y el loop vuelve al
  inicio de golpe. Es intencional: ese salto es parte del glitch.
- `motion_amount=0` deja `delta=0` en todos los frames: N copias del still
  (contrato de congelado que ya cumplen los otros modos).
- Con `n=2` el delta es 0 y `step`: dos frames, un paso.
- El clamp a `[0, 255]` puede repetir frames en los extremos; es honesto y
  determinista.
- `mod_step` es **recorrido total** del knob en el clip, no paso por frame.
  Así el look no depende de cuántos frames elija la persona.
- Determinismo: mismo preset + mismo `i` → mismo threshold → mismos bytes.
  No interviene `random`.
- `pingpong` invierte la rampa al volver; el resultado sigue siendo
  determinista y el loop queda más suave.
- Presupuesto: `_list_budget_over` ya trata los modos no-particle como
  `n` frames; `mod` cae en esa rama sin cambios. `plan_dissolve` no se usa.
- `mod` ignora `liquid_hold`: es una rampa pura de `n` frames y los holds
  insertarían copias del frame 0 (rompen la monotonía). El slider se
  deshabilita en ese modo; `_list_budget_over` tampoco suma holds en `mod`.
- El aviso "frozen on error-diffusion" de `morph_chain.py` no aplica: `mod`
  mueve el threshold también en métodos ED (cambia densidad). No se toca esa
  rama.

### 2. Blend Color (`color_blend`)

Campo:

| Campo | Tipo | Rango | Default |
|---|---|---|---|
| `color_blend` | float | 0–100 | 0.0 |

Matemática (float32, numpy):

```python
Yb = 0.299*base.r + 0.587*base.g + 0.114*base.b
Ys = 0.299*src.r  + 0.587*src.g  + 0.114*src.b
chroma = src - Ys                       # croma de la fuente
tinted = clip(Yb + chroma, 0, 255)      # luma del dither + croma fuente
op = color_blend / 100.0
out = base * (1.0 - op) + tinted * op
```

- Con `op=1` la luminancia del dither se conserva exactamente (el croma suma
  cero con los coeficientes Rec.601). Es el contrato del blend Color. Si un
  canal se sale de 0–255, el recorte de gamut cambia la luma resultante (igual
  que Photoshop); el contrato exacto aplica solo sin clipping.
- `color_blend=0` devuelve el frame intacto (fast path, sin numpy).
- Se aplica al final de `render_base`, después de `replace_color`: es la capa
  de color "encima de todo" del tutorial. El FX stack (glow, grain, scanlines,
  viñeta) corre después; el glow queda tintado, que es lo deseable.
- La fuente es el canvas pre-dither, ya con el encuadre y los efectos
  previos.
- Se usa YCbCr (luma + croma) y no HSL: preserva la luma igual que Photoshop
  y evita la conversión HSV completa por frame. La diferencia con el HSL de
  Photoshop es de matiz, no de estructura.
- Coste: tres operaciones por canal sobre el frame; se mide antes de
  optimizar. Si a 3000² se vuelve cuello, se agrega un kernel numba con
  paridad bit a bit (mismo patrón que `apply_hue`), sin cambiar el default.

### 3. Cableado

Campos nuevos del preset (al final de la lista, para no mover posiciones):

```python
mod_step: float = 6.0        # 0-64, recorrido total del threshold
color_blend: float = 0.0    # 0-100
```

- `app/preset_model.py`: 2 líneas de dataclass. `to_dict`/`from_dict` son
  automáticos vía `FIELDS`.
- `app/preset_schema.py`: 2 `_Field` (`mod_step` range 0–64; `color_blend`
  0–100). Sin bump de `SCHEMA_VERSION`.
- `app/pipeline.py` (`RenderSpec`): `color_blend`, default 0. Se lee en
  `from_preset`. `mod_step` no entra al spec: lo consume `frames.py`.
- `BASE_FIELDS`: agregar `color_blend` (lo lee `render_base`).
- `NON_SIZE_FIELDS`: agregar `color_blend` (porcentaje, no distancia en px).
  `test_preview` pincha si falta.
- `app/fx.py`: `apply_color_blend(base, source, opacity)`. Función pura, sin
  tocar las existentes.
- UI:
  - MOTION (`app/ui/panels/animate.py`): slider "Mod step" 0–64, visible solo
    con modo `mod`; conectar a `_schedule_refresh`.
  - COLOR (`app/ui/panels/grade.py`): slider "Color blend" 0–100 con tooltip
    "Tint the dither with the source hue/sat (Color blend); 0 = off".
  - `app/ui/params_build.py`: getters/setters y las 2 entradas en la tabla de
    campos, para que presets/undo/refresh funcionen.
- Export: `GIF_MODES` alimenta el combo, el diálogo, el batch y la validación
  del schema; no hay listas de modos paralelas que actualizar.
- `docs/animations/README.md`: agregar `mod` a la tabla de modos si existe.

### 4. Tests

- `mod`:
  - `motion_amount=0` o `mod_step=0` → todos los frames iguales al still
    (hash).
  - `n=3, step=2` → los thresholds efectivos son base, base+1, base+2
    (test de la función pura, sin render).
  - dos llamadas con el mismo input → mismos hashes (determinismo).
  - hash pinneado de un fixture chico con `mod_step=6` (nuevo golden local
    del test, no `reference_hashes.json`).
  - `"mod"` está en `GIF_MODES`, `mode_label`/`mode_desc` no vacíos.
- Blend Color:
  - `color_blend=0` → bytes idénticos (identidad).
  - `color_blend=100` → luma de salida == luma de entrada (±1 por redondeo);
    una fuente saturada tinta el frame; una fuente gris no lo cambia.
  - `color_blend=50` → mezcla exacta de base y tintado.
- Preset: roundtrip `to_dict`/`from_dict` de los 2 campos; dict viejo sin las
  claves carga con defaults.
- Gates existentes: `test_preview` (clasificación de campos), assert de
  `preset_model` (FIELDS == dataclass), fuzz 120 seed 7.
- UI smoke: el combo incluye `mod`; mover los sliders nuevos actualiza el
  preset y el render.
- Medición (no gate): bench 1080² y 3000² con `color_blend` encendido; anotar
  s/frame antes de decidir optimizar.

### 5. Documentación

- `CHANGELOG.md`: entrada en español bajo la versión en curso, describiendo
  el modo y el blend, y aclarando que los defaults no cambian ninguna receta.
- `docs/animations/README.md`: fila del modo `mod`.

## Riesgos y decisiones abiertas

- **Threshold vs "midtones"**: el knob de Dither Boy es un ajuste de medios
  tonos; el equivalente más cercano en TRAKKART es `threshold`. Decisión:
  usar `threshold`. Si el resultado no convence, se puede mapear a
  `adjust.brightness` en una segunda iteración sin cambiar el modo.
- **Color blend YCbCr vs HSL**: decisión de usar luma+croma Rec.601 por
  coste y por conservar la luma exacta. No es idéntico al HSL de Photoshop.
- **Coste a 3000²**: el blend agrega operaciones por frame. Se mide primero;
  si hace falta, kernel numba con paridad bit a bit, sin cambiar el default ni
  los goldens.
- **Modo con métodos ED**: el threshold se mueve, pero el efecto puede ser
  sutil. La descripción del modo lo aclara; no se bloquea ningún método.

## Lo que queda al builder

- Nombres exactos de widgets, getters/setters y tests.
- Ubicación fina de los sliders dentro de cada sección y textos de tooltip.
- Formato exacto de la entrada del CHANGELOG y de la tabla de modos.
- Elección del fixture y de los hashes pinneados de los tests nuevos.
