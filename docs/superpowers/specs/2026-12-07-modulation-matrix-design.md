# Matriz de modulación por preset — diseño

**Estado:** implementado (dic-2026).

**Objetivo:** generalizar el motor de envelopes existente a una matriz de
modulación guardada en el preset: fuentes LFO/envelope/macro/S&H modulan
parámetros continuos del pipeline con profundidad y curva por conexión.

**No objetivos (v1):** capas, mod-de-mod, audio-rate real, destinos
enum/bool/seed/geometría, lifts LIQUID caros (`pre_morpho`, `pre_ink`,
`pre_caustic`), drag-and-drop en la UI, edición de la curva dentro del canvas.

## Modelo de datos

`Preset.mod: dict | None`. `None` y `{}` son equivalentes: sin modulación,
bytes idénticos. La forma canónica es:

```json
{
  "sources": {
    "lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
             "phase": 0.0, "bipolar": true},
    "env1": {"kind": "env", "points": [[0.0, 0.0], [0.5, 1.0],
                                        [1.0, 0.0]],
             "loop": true, "bipolar": false},
    "macro": {"kind": "macro", "value": 0.5},
    "sh": {"kind": "sh", "seed": 1234, "rate": 8, "bipolar": true}
  },
  "routes": [
    {"source": "lfo1", "target": "grain", "depth": 50.0,
     "curve": "linear"}
  ]
}
```

- Fuentes fijas: `lfo1`, `lfo2`, `env1`, `env2`, `macro`, `sh`.
- `sources` solo guarda las fuentes referenciadas por alguna ruta; las
  demás usan defaults implícitos.
- `routes` se canonicaliza ordenado por `(source, target, curve, depth)`;
  rutas duplicadas exactas se colapsan.
- `depth` es porcentaje del rango del destino, `-100..100` (negativo
  invierte). `curve` es `linear | exp | log`.
- Varias rutas al mismo destino se suman y el resultado se clampea al
  rango del destino. El valor base del preset nunca se muta.

Rangos y defaults:

- LFO: `shape` en `sine|triangle|saw|square`; `loops` 1..8; `phase`
  0..1; `bipolar` bool. Valores fraccionarios de `loops` están
  permitidos, pero solo los enteros cierran el loop perfectamente.
- Envelope: 2..32 puntos `[[t, v], ...]` con `t` 0..1 y `v` 0..1,
  ordenados por `t`; `loop` bool. Con `loop=true` el último valor se
  iguala al primero (cierre exacto).
- Macro: `value` 0..1.
- S&H: `seed` 0..999999; `rate` 1..32 pasos por loop; `bipolar` bool.

`normalize_mod(raw) -> dict` nunca eleva: descarta rutas/fuentes
desconocidas, coacciona números finitos, clampea y devuelve `{}` si no
queda ninguna ruta. `mod_signature(mod) -> str` es un md5 corto estable
(`"off"` si está vacío) para fingerprints y cachés.

## Evaluación

Cada fuente devuelve un valor en `[-1, 1]` si es bipolar o `[0, 1]` si es
unipolar. La curva de la conexión se aplica sobre la magnitud y conserva
el signo:

```
curve(x) = sign(x) * f(|x|)
f = x (linear) | x*x (exp) | sqrt(x) (log)
```

Delta de una ruta: `curve(source) * depth/100 * (hi - lo)`. La suma de
deltas se aplica al valor base y se clampea a `[lo, hi]`.

Tiempo:

- `t` es el tiempo de loop en `[0, 1)`: LFO, S&H y envelopes con
  `loop=true` lo usan. En una animación de `n` frames `t = i/n` (nunca
  1), así el frame siguiente al último cae en el mismo punto que el
  primero.
- `u` es el tiempo one-shot en `[0, 1]`: envelopes con `loop=false` lo
  usan. En una animación `u = i/(n-1)` (0 si `n == 1`).
- Macro ignora el tiempo.
- En stills `t = u = 0` salvo el scrub de autoría, que pasa su valor en
  ambos.

S&H usa `hashlib.md5(f"{seed}:{step}")` para que el valor sea estable
entre versiones de Python; `step = floor(t * rate)`.

## Destinos v1

Whitelist de campos numéricos continuos del still (`MOD_TARGETS`), con
su rango de preset:

```
threshold 1..254, brightness 0..3, contrast 0..3, saturation 0..3,
midtones 0..2, highlights -100..100, pre_blur 0..5, pre_hue -180..180,
pre_smooth 0..5, glow_radius 0..50, glow_intensity 0..100, grain 0..100,
grain_shadows -1..1, detail 0..2, vignette 0..100, color_blend 0..100,
duotone_mid 0..100, split_tone 0..100, fade 0..100, dust 0..100,
jpeg 0..100, post_blur 0..5, drift_amount 0..100, drift_position 0..100,
motion_amount 0..3, paste_opacity 0..100, bg_angle 0..360,
bg_scale 25..200
```

`brightness/contrast/saturation/midtones/highlights` viven dentro de
`RenderSpec.adjust`; el aplicador los resuelve ahí. El resto son campos
directos de `RenderSpec`. Quedan fuera en v1: enums, bools, seeds,
geometría (`ratio`, `canvas_w/h`, `crop_*`), `pixel_size`, `threshold`
de UI entero (el `RenderSpec.threshold` sí es float y se modula), y los
lifts LIQUID caros.

## Integración

- **Still:** `RenderSpec.from_preset(..., mod_t=0.0)` aplica la matriz
  al final (t=u=`mod_t`). `render_preset`, `render_preview_small`,
  `Preset.to_render_kwargs` y `preset_to_render_kwargs` heredan t=0.
- **Scrub:** `MainWindow._render_kwargs` pasa `mod_t=win._mod_scrub`
  (0..1). El scrub es estado de sesión: no se guarda en el preset.
- **Clip:** `clip_dither._spec_for` construye el spec sin modulación
  (`mod_t=None`), aplica envelopes legacy y luego la matriz con
  `t=i/n`, `u=i/(n-1)`. El preview de clip y el export comparten
  `_spec_for`, así que los píxeles coinciden.
- **Animación plana:** `iter_plain_frames` construye kwargs sin
  modulación, resuelve por frame y aplica antes del render. Los efectos
  manuales (grain/dust/hue) leen el valor modulado, no el base.
- **Dissolve/Morph:** el dither se hornea una vez. La matriz se resuelve
  a t=u=0 sobre una copia del preset antes de entrar al motor de
  partículas (`resolve_preset`). La UI avisa de que en estos modos la
  matriz es estática.
- **Batch/export/presets/.trakk:** `mod` vive en el preset, así que
  viaja sin plomería nueva; los stills de lote quedan en t=0.
- **Envelopes legacy:** se mantienen por compatibilidad (tests, clips y
  `.trakk` viejos). La matriz se aplica después; si ambas tocan el mismo
  destino, gana la matriz. La UI deja de editar envelopes.

## Compatibilidad y fingerprints

- `SCHEMA_VERSION` sube de 3 a 4. Presets v3 sin `mod` cargan
  `mod=None`.
- Matriz vacía (`None`/`{}`) ⇒ `{}` canónico y bytes idénticos; no se
  toca `tests/reference_hashes.json`.
- `Preset.meta()` incluye `"mod": mod_signature(self.mod)`.
- `video_controller.spec()` y `clip_recipe._recipe_key()` incluyen la
  misma firma; un cambio de matriz invalida preview/caché de clip.
- `.trakk` no cambia de `FORMAT_VERSION`: `preset_dict` ya transporta
  `mod`.

## UI v1

Dentro de MOTION → Details, en lugar de las tres filas de envelopes:

- Lista de rutas: origen, destino, profundidad %, curva y quitar; botón
  «Add route».
- Editor de fuente: selector de fuente; para LFO forma/ciclos/fase/
  bipolar; para envelope un `CurveEditor` de puntos arrastrables +
  loop; para macro un slider 0..1; para S&H seed/rate/bipolar.
- Scrub 0..1 que solo afecta al preview del still.
- Badge `M` en el widget de cada destino modulado (QLabel hijo +
  propiedad dinámica/QSS), con tooltip que lista las rutas.
- Aviso honesto por modo: stills t=0 + scrub; clip usa `t=i/n`;
  Dissolve/Morph hornean a t=0 y `motion_amount` es inerte en clip.

## Tests y puertas

- Nuevo `tests/test_modulation.py`: normalización, fuentes, loop,
  one-shot, S&H, curvas, suma/clamp, firma, preset roundtrip, still,
  clip, animación plana, partículas y bytes idénticos.
- Nuevo `tests/test_mod_ui.py`: rutas, editor de curva, badge, scrub,
  apply/clear, `_recipe_key`, `spec`, reset de proyecto.
- Actualizar pines que cambian a propósito: `SCHEMA_VERSION` 3→4,
  claves de `video_controller.spec`, widget test de envelopes y el hint
  de Motion en clip.
- Gate completo: `pytest tests -m "not slow" -n auto`, fuzz 120 seed 7,
  `flake8 app tests --max-line-length=120`.
