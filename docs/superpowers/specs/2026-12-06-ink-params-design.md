# Ink personalizable: parámetros curados + avanzados

Fecha: 2026-12-06. Estado: diseño para aprobación (sin implementar).

## Contexto

`liquid_ink` ya es un fluido estable de dos mallas (velocidad 128, tinte 512)
con inyección continua, vorticidad, proyección Jacobi y composición
`multiply`. Hoy la UI solo expone `Ink`, `Seed` y `Full random`: el usuario no
puede cambiar el tamaño de los brotes, el estirado, las volutas, la densidad
ni el reparto temporal. Warp sí tiene seis controles visibles y se usa como
referencia de UX.

Objetivo: que ink se pueda personalizar como warp, con un grupo curado de
controles visuales y un grupo **Advanced** plegable para las constantes del
solver. Se re-tunea el look base y se actualiza el golden de ink.

## No objetivos

- Cambiar el solver (sigue siendo Stam estable; no se copia código GLSL).
- Tocar `tests/reference_hashes.json`, morpho, warp, goo, caustic ni el orden
  LIQUID del pipeline.
- Exponer los muros derivados de la foto: siguen opt-in (`walls=`).
- Nuevas dependencias, GPU ni tiempo real.

## Parámetros (superficie nueva)

Todos los campos nuevos viven en `Preset`, `preset_schema`, `RenderSpec`,
`preset_store`, `meta()` y el payload de `liquids`. Nombres de código en
inglés; etiquetas de UI en inglés como el resto del panel.

### Curados (visibles)

| Campo | UI | Rango | Default | Efecto |
|---|---|---:|---:|---|
| `pre_ink` | Ink | 0–1 | 0.0 | Cantidad de pigmento (existente). |
| `ink_scale` | Scale | 0.25–2.5 | 1.0 | Multiplica el radio de los splats (brotes pequeños vs masas). |
| `ink_flow` | Flow | 0.1–2.5 | 1.15 | Multiplica el impulso: estirado y barrido de la tinta. |
| `ink_swirl` | Swirl | 0.0–2.5 | 1.0 | Multiplica el giro tangencial de cada splat (volutas). |
| `ink_density` | Density | 0–1 | 0.5 | Mueve la curva alfa: veladuras con blanco vs masas negras. |
| `ink_splats` | Splats | 3–24 | 12 | Nº de inyecciones (pasado a `ink_dye(splats=)`). |
| `ink_spread` | Spread | 4–60 | 30 | Pasos que dura la inyección (golpe corto vs flujo continuo). |
| `ink_detail` | Detail | 0–1 | 0.35 | Nitidez del tinte: `sharpen = 0.1 * detail / 0.35` (0.35 = ganancia 0.1 clásica). |
| `ink_seed` | Seed | 0–999999 | 0x1CE | Existente. |
| `ink_random` | Full random | bool | false | Existente. |

`ink_density`, `ink_detail` son **solo de salida**: no invalidan la caché de
simulación y se previsualizan al instante.

### Advanced (plegable, cerrado por defecto)

| Campo | UI | Rango | Default | Efecto |
|---|---|---:|---:|---|
| `ink_vorticity` | Vorticity | 0–60 | 20.0 | Confinamiento de vorticidad (rizos que sobreviven). |
| `ink_vel_diss` | Vel. fade | 0–1 | 0.18 | Disipación de velocidad por paso. |
| `ink_dye_diss` | Dye fade | 0–1 | 0.24 | Disipación de tinte (hebras finas vs niebla). |
| `ink_dye_gain` | Dye gain | 0.5–5.0 | 2.5 | Masa de tinte por splat. |
| `ink_splat_sigma` | Splat size | 0.3–1.5 | 0.8 | Radio base del splat relativo al blob. |
| `ink_pressure` | Pressure | 8–48 | 24 | Iteraciones Jacobi. |
| `ink_cfl` | CFL | 0.5–3.0 | 1.2 | Desplazamiento máximo por paso (celdas de velocidad). |
| `ink_vel_side` | Velocity grid | 96/128/160 | 128 | Resolución de velocidad/presión. |
| `ink_dye_side` | Dye grid | 256/384/512/640 | 512 | Resolución del tinte (cap en `liquid_ink`). |

Coste: defaults actuales = coste actual. `160/640` ≈ 2.4× el coste de
simulación; se documenta en el tooltip, no se usa como default.

## Motor

`app/liquid_ink.py` gana un `InkParams` inmutable (dataclass frozen) con los
valores normalizados del solver. Los globals actuales pasan a ser defaults;
las firmas públicas siguen siendo compatibles y ganan **keyword-only**:

```python
def ink_dye(h, w, seed, steps, walls=None, splats=None, *,
            scale=1.0, flow=1.15, swirl=1.0, spread=None,
            vorticity=None, vel_diss=None, dye_diss=None, dye_gain=None,
            splat_sigma=None, pressure=None, cfl=None,
            vel_side=None) -> np.ndarray

def liquid_ink(arr, amount, seed=0x1CE, progress=None, walls=None, *,
               scale=1.0, flow=1.15, swirl=1.0, density=0.5,
               splats=None, spread=None, detail=0.35,
               vorticity=None, vel_diss=None, dye_diss=None, dye_gain=None,
               splat_sigma=None, pressure=None, cfl=None,
               vel_side=None, dye_side=None):
```

Reglas:

- `_vel_size` acepta `vel_side`; `liquid_ink` capa el tinte con `dye_side`.
- `_splat_specs` recibe `InkParams`: `spread` reparte los pasos, `scale` y
  `splat_sigma` fijan sigma, `flow`/`swirl` escalan fuerza y giro.
- `_step` recibe `InkParams`: `vorticity`, `vel_diss`, `dye_diss`, `cfl`,
  `pressure`.
- `_sharpen` recibe la ganancia derivada de `detail`.
- Alfa: `e0 = 0.60 - 0.60*density`, `e1 = 0.95 - 0.66*density`
  (density 0.5 = 0.30/0.62 actuales; `e1 > e0` en todo el rango).
- Caché: la clave incluye seed, malla, muros y **todos** los parámetros de
  simulación (`splats`, `spread`, `scale`, `flow`, `swirl`, `dye_gain`,
  `splat_sigma`, `vorticity`, `vel_diss`, `dye_diss`, `cfl`, `pressure`,
  `vel_side`). Reanudar desde un snapshot sigue siendo bit a bit idéntico.
- `amount=0` identidad; `pre_ink=0` no toca el pipeline; `progress=None`
  pico still; progreso numérico anima.

## Plumbing (archivos)

- `app/preset_model.py`: 16 campos nuevos + claves en `to_dict()`/`meta()`.
- `app/preset_schema.py`: `_Field` con rangos/oneof; dicts legacy toman el
  default (no rompen presets viejos).
- `app/preset_store.py`: flat mapping desde `liquids`.
- `app/pipeline.py`: `RenderSpec` (16 campos), `from_preset`, `meta()`,
  `BASE_FIELDS` y la llamada a `liquid_ink` con todos los kwargs.
- `app/services/render_service.py`: los 16 campos entran en
  `NON_SIZE_FIELDS` (son relativos; el test de exhaustividad los pinnea).
- `app/ui/params_build.py`: 16 filas nuevas en `BINDINGS`.
- `app/ui/panels/liquid.py`: filas curadas + grupo Advanced plegable.
- `app/ui/panels/widgets.py`: helper `collapsible_group`.
- `MANUAL.md`: línea LIQUID actualizada.
- `CHANGELOG.md`: entrada en español.

No se toca `app/gpu.py` (`pre_ink` ya desactiva GPU), `anim/frames.py`
(`ink_random` ya existe) ni `tests/reference_hashes.json`.

## UI

Bajo "Ink (Stable-Fluids):":

1. Ink, Scale, Flow, Swirl, Density.
2. Fila con Splats y Spread (dos spins en una fila para no alargar).
3. Detail, Seed + Roll, Full random.
4. Botón "▸ Advanced" que muestra/oculta el grupo avanzado (no cierra las
   páginas del acordeón principal). Dentro: Vorticity, Vel. fade, Dye fade,
   Dye gain, Splat size, Pressure, CFL, Velocity grid, Dye grid.

Todos los sliders usan `labeled_slider` (doble clic resetea, accesible) y
`_schedule_refresh`; los combos usan `tight()` y tooltip.

## Compatibilidad

- Presets existentes sin las claves cargan los defaults; `to_dict` las
  escribe. Sin migración de schema (sigue 3).
- El golden de ink cambia a propósito por el re-tuneo; morpho y el golden
  de dither no se tocan.
- Tests actuales de muros (`splats=6`), canvas raro, gris, progreso y
  continuación deben seguir verdes.

## Re-tuneo y aprobación visual

Defaults de partida = look actual. Antes de fijar el default final se
renderizan tres candidatos sobre blanco, gris 96 y una fuente sintética:

- A: actual (referencia de no regresión).
- B: más denso y con más brotes (p. ej. density 0.60, splats 14,
  spread 32, vorticity 22).
- C: más filamentos (p. ej. dye fade 0.24, detail 0.35, flow 1.15).

El usuario elige; ese candidato pasa a ser el default y se actualiza el
golden de ink. Sin aprobación visual no se considera terminado.

**Decisión (2026-12-06):** aprobado el candidato **C (filamentos)**. Defaults
finales: `ink_flow=1.15`, `ink_dye_diss=0.24`, `ink_detail=0.35`; el resto de
la tabla queda como estaba. Golden de ink actualizado a propósito.

## Tests (RED primero)

- Defaults legacy: `Preset()` carga los 16 valores esperados y roundtrip.
- Cada parámetro cambia el render de forma medible:
  - `scale` cambia cobertura; `flow`/`swirl` cambian estructura;
  - `splats`/`spread` cambian el plan; `density` cambia alfa;
  - `detail` cambia nitidez; advanced cambia bytes.
- `ink_dye`/`liquid_ink` aceptan los kwargs y siguen devolviendo la misma
  forma/tipo; `amount=0` identidad.
- Caché: reanudar con parámetros nuevos es bit a bit idéntico; cambiar un
  parámetro no reutiliza snapshots de otra clave.
- Preview: `NON_SIZE_FIELDS` cubre los 16 campos (test existente).
- UI: mover `sld_ink_scale`/`ink_density` actualiza `current_params()`.
- Golden de ink actualizado tras el re-tuneo aprobado.

## Gate

```
pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov   # EXIT 0
python tools/fuzz_presets.py --cases 120 --seed 7                   # 120 ok
flake8 --max-line-length=120 app/liquid_ink.py tests/test_liquid.py \
       app/ui/panels/liquid.py app/ui/params_build.py
```

Más flake8 sobre los archivos de plumbing tocados. Sin push hasta revisión.

## Criterios de éxito

1. Ink conserva su gramática (masas densas, tentáculos, volutas, negativo
   blanco) en los tres candidatos y sobrevive a SLIME + bayer4.
2. Cada control tiene un efecto visible y explicable; los defaults no
   rompen presets viejos.
3. Determinismo, `amount=0`, `pre_ink=0`, continuación bit a bit y muros
   intactos.
4. Coste por defecto ≤ ~1.2 s a 900² en frío; Advanced documenta su coste.
5. Gate completo verde y revisión visual aprobada.
