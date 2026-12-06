# LIQUID ink: deformación de la imagen por el flujo (A)

**Estado:** diseño propuesto, pendiente de aprobación.
**Fecha:** 2026-12-06.
**Base:** `a8f9c02` (`main`): ink parametrizado, look de filamentos aprobado.
**Decisión de la conversación:** opción **A** — la foto se deforma con el
flujo real del solver **y** conserva el pigmento oscuro encima.

---

## Intención

Hoy `liquid_ink` simula tinta en agua, pero al final solo usa el campo de
tinte para multiplicar oscuridad: el flujo no mueve ni un píxel de la foto.
El resultado se lee como una capa encima de la imagen. Queremos que la
imagen misma se estire, gire y se disuelva con el flujo, como el método
water, sin perder la identidad de tinta.

## Goals

- La foto se deforma con el **campo de flujo acumulado** del solver, no con
  un warp de ruido independiente.
- La deformación sigue exactamente al dye: el pigmento y la imagen viajan
  juntos.
- Nuevo control curado **Deform 0–1**. `Deform = 0` es byte-idéntico al
  look actual; `Ink = 0` sigue siendo identidad.
- `Deform` es solo de salida: cambiarlo no invalida la caché de simulación.
- El set de parámetros existente no cambia de rango ni de semántica.
- Default de Deform elegido con candidatos visuales (0.25 / 0.5 / 0.75).

## Non-goals

- No se toca `liquid_warp`, `liquid_mix` ni el método water.
- No se sustituye el pigmento por deformación pura (eso era B).
- No se busca loop-perfect nuevo: ink sigue siendo un still/anim de pico.
- No se toca morpho ni `tests/reference_hashes.json`.
- No se añaden dependencias ni se usa GPU.

## Anti-goals

- Que Deform sea un segundo warp decorativo sin relación con el dye.
- Que el frame entero se arrastre hasta perder la foto legible.
- Que `Deform = 0` cambie un solo byte del look aprobado.
- Que la continuación de animación deje de ser bit a bit idéntica.

## Constraints

- Offline, CPU, NumPy + Pillow; numba solo si ya está y con fallback numpy.
- `liquid_ink`, `ink_dye`, `ink_walls` siguen importables; firmas actuales
  ganan parámetros keyword-only opcionales.
- `amount=0` identidad; `pre_ink=0` byte-idéntico; `progress=None` still.
- Caché de continuación bit a bit idéntica, también con mapa.
- Docstrings/código en inglés; docs/changelog/commits en español.
- Gate antes de commit: pytest `not slow` paralelo EXIT 0, fuzz 120,
  flake8 120 en los archivos tocados.

## Approaches considerados

- **A — deformar la foto + pigmento (elegido):** el flujo arrastra los
  píxeles y el dye oscurece encima. Control `Deform`. Es la lectura de
  “tinta disolviendo la imagen” y conserva el look aprobado en 0.
- **B — solo deformación:** el flujo mueve la foto sin capa oscura. Cambia
  la identidad del motor y descarta trabajo aprobado.
- **C — deformación solo en bordes del dye:** refracción local barata, pero
  no es “la imagen misma se deforma como water”; se queda corta.

Se elige A porque cumple la petición sin tirar el pigmento y porque el
solver ya produce el campo de flujo que hace falta: no hay que inventar un
warp paralelo.

## Diseño

### 1. Mapa de coordenadas en la simulación

En la malla de dye se arrastra un mapa `S = (Sy, Sx)` inicializado a las
coordenadas de la rejilla (`yy`, `xx`). Cada paso usa **el mismo muestreo
semi-Lagrangiano que el dye**:

```python
Sy = _sample(Sy, sy_d, sx_d)
Sx = _sample(Sx, sy_d, sx_d)
```

donde `sy_d = yy_d - vd*INK_DT` y `sx_d = xx_d - ud*INK_DT` son los mismos
que ya advectan el tinte. Entonces `S_t(p)` es la coordenada de origen del
píxel `p` tras `t` pasos: la imagen y el dye siguen la misma trayectoria.

El mapa se calcula **solo si `deform > 0`** (flag `carry_map`). Así el look
actual y su coste no cambian cuando Deform = 0. `_step` devuelve también
`(Sy, Sx)` cuando `carry_map`; el mapa no realimenta `u`, `v` ni `dye`, así
que la física y la continuación existentes no cambian.

### 2. Caché de continuación

`_empty_state` y `_snapshot` ganan los dos canales del mapa cuando
`carry_map` es verdadero; las instantáneas siguen siendo inmutables. La
clave de la simulación gana un booleano `carry_map` (no entra `deform`:
es solo de salida). Consecuencias:

- `deform=0` reutiliza/crea instantáneas sin mapa, byte-idénticas a hoy.
- `deform>0` usa una clave distinta, con mapa, y continúa bit a bit igual.
- Cambiar Deform entre frames reutiliza la misma caché con mapa.

### 3. Aplicación en `liquid_ink`

1. Se hornea dye (+ mapa si `deform > 0`) a la malla de dye.
2. Offsets primero en la malla de dye (`Sy - yy`, `Sx - xx`), luego se
   reescalan a resolución completa con `_resize_float` y el factor
   `h/dh` / `w/dw`. Reescalar el offset (no la coordenada absoluta) evita
   un sesgo de medio píxel.
3. Se limitan con un cap suave para evitar pliegues y desgarros:
   `disp = cap * tanh(disp / cap)` con `cap = 0.15 * min(h, w)`.
4. Fade de borde del 8 % (smoothstep por eje, como warp) para que el clamp
   no deje estrías en el marco.
5. `base_def = remap_bilinear(base, oy * deform, ox * deform)`.
6. Con `walls=` (opt-in), las celdas sólidas conservan la imagen original:
   `base_def = np.where(wall, base, base_def)`. Así la deformación no
   “mueve” contenido dentro de un obstáculo que el pigmento respeta.
7. Pigmento como hoy sobre `base_def`: `base_def * (1 - alpha)`.

`amount=0` devuelve `arr` aliasado antes de todo. `deform=0` salta los pasos
2–6 y ejecuta exactamente la ruta actual.

### 4. Parámetro y UI

- `ink_deform: float = 0.5` (aprobado con candidatos visuales).
- Rango 0–1; etiqueta **Deform**, primera fila curada después de Ink.
- Viaja por `Preset`, `preset_schema`, `preset_store`, `RenderSpec`,
  `meta()`, `from_preset`, `BASE_FIELDS`, `BINDINGS` y `_ParamsWin`.
- **No** entra en `InkParams` ni en la clave de params: es de salida.
- `NON_SIZE_FIELDS` lo clasifica como fijo (es una fracción, no píxeles).

### 5. Coste

- `deform=0`: idéntico a hoy (mapa no calculado, sin remap).
- `deform>0`: dos advecciones extra por paso en la malla de dye + un remap
  bilineal a resolución completa. Se mide a 900²; si supera ~2× el coste
  actual en frío, se reduce el cap o se documenta como coste del efecto.

## Tests (RED primero)

- `deform=0` reproduce el golden actual de ink (`feec9a4d…399f5e`),
  pasado explícitamente.
- El golden por defecto se actualiza una sola vez tras aprobar el default
  visual; no se re-bendice antes.
- `deform=1` cambia los píxeles y mueve estructura (borde sintético
  desplazado; correlación con el original baja de forma medible).
- `amount=0` sigue siendo identidad aun con `deform=1`.
- `pre_ink=0` byte-idéntico con cualquier Deform.
- Continuación con `deform>0`: `60` pasos vs `25`+continuación, bit a bit.
- Cache no se envenena al alternar `deform=0` / `deform=1`.
- Preset/schema/store: default, roundtrip, dict legacy sin la clave.
- `RenderSpec.from_preset` + `meta()["liquids"]` publican `ink_deform`.
- `BASE_FIELDS`/`NON_SIZE_FIELDS` cubren el campo (pin de escala).
- UI: `sld_ink_deform` mueve `current_params().ink_deform`.
- Fuzz 120 incluye el campo y no genera valores inválidos.

## Archivos

- `app/liquid_ink.py`: mapa, cap, fade, remap, firma `deform=`.
- `app/pipeline.py`: campo, defaults, meta, `BASE_FIELDS`, llamada.
- `app/preset_model.py`, `preset_schema.py`, `preset_store.py`.
- `app/services/render_service.py`: `NON_SIZE_FIELDS`.
- `app/ui/panels/liquid.py`, `app/ui/params_build.py`, `widgets.py` si hace
  falta reutilizar helpers.
- `tests/test_liquid.py`, `tests/test_preview.py`.
- `MANUAL.md`, `CHANGELOG.md`, este spec.
- Temporal fuera del repo: `F:\TEMP\temp\opencode\ink-deform\*.png`.

## Aprobación visual

Antes de fijar el default se renderizan tres candidatos (`deform` 0.25 / 0.5
/ 0.75) sobre blanco, gris 96 y la fuente sintética, con el look de
filamentos actual. El usuario elige; ese valor pasa a defaults, preset,
schema, UI y golden. Sin aprobación visual no se cierra.

**Decisión (2026-12-06):** candidato **0.50** aprobado (deformación clara sin
perder legibilidad). Aplicado en motor, `Preset`, schema, store,
`RenderSpec`/`meta`, UI y tests. El golden de 24² no cambia porque su fuente
es un color plano y remapear un plano devuelve el mismo plano; la deformación
queda cubierta por `test_ink_deform_moves_image` sobre un degradado.

## Decisiones mías (para revisar)

- El mapa se arrastra en la malla de dye, no en resolución completa: es
  fiel al dye, barato y suficiente porque el desplazamiento es suave.
- Cap suave `0.15 * min(h,w)` con `tanh`, no clip duro: proporcional en
  flujos pequeños y satura sin pliegues.
- `Deform` es solo de salida y no entra en la clave de params; solo el flag
  `carry_map` entra en la clave.
- El pigmento se aplica **después** del remap, sobre la imagen deformada.

## Pendiente para el builder

- Confirmar el cap exacto si los candidatos muestran desgarro.
- Ajustar el tooltip final de Deform y el valor default aprobado.
- Medir el coste real y decidir si se menciona en el changelog.
