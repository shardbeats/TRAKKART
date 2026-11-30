# Diseño corto: primer método LIQUID + timeline (v2.17)

Fecha: 2026-11-30. Rama: `feat/liquids`. Estado: pendiente de aprobación
del dueño — nada programado hasta entonces.

## Intención y porqué

Convertir el spike Agua+Aceite (aprobado en fotos reales) en un método
LIQUID congelado y seleccionable, con controles de tiempo propios en
la página LIQUID. Para pines promo animados. Lección del spike que es
ley: el método mueve píxeles y pone relieve/luz; el color lo ponen la
imagen y la paleta — ningún tono hardcodeado.

## Metas

- Selector `Método`: `Water` (warp + caustic atenuado) y `Water+Oil`
  (receta del spike: dos fases + menisco, sin tinte).
- Bloque Motion en LIQUID: `Flow` (Sine/Linear/Ping-pong), `Speed`
  entero 1–4×, `Hold` dwell en juntas (sin tocar `Length`).
- Motor nuevo `app/liquid_mix.py` (opción 2) sobre toolkit compartido
  `app/liquid_fields.py` (opción B acotada): cero duplicación.
- Still = pico, loop perfecto, 0 = off, todo con seed, sin
  dependencias nuevas.

## No-metas

- `Custom`/mezclador (v2.18), resto de la carta (Motor, Pintura,
  Mercurio, Hierro: recetas futuras sobre los mismos raíles).
- Sheen iridiscente (llega con Motor, no ahora).

## Anti-metas

- Color hardcodeado en el método; romper la junta del loop con Speed
  fraccional; tocar la matemática de `Length` sagrada; duplicar la
  matemática de blobs.

## Restricciones

- Offline, Pillow+numpy; determinista con seed; `RenderSpec` ya tiene
  `liquid_progress` (reutilizar).
- Mantenibilidad primero (decisión ROADMAP §4): equipos pequeños o una
  sola persona deben poder mantener la app — modular, sin duplicación
  innecesaria, un footprint aislado por efecto.
- Reversibilidad: cada efecto se revierte borrando su fichero + hook;
  `fields` es infra compartida (como `app/dither`), no se revierte.
- Preset como receta (`liquid_method` + 3 campos, roundtrip/meta/
  BINDINGS/pins); batch hereda el pico; fallback GPU intacto.
- Gates 5/5 + fuzzer + flake8 antes de cada commit.

## Enfoques (elegidos en conversación 2026-11-30)

- Carta cerrada A en v2.17; mezclador B aparcado v2.18; solo-color C
  descartado (se quiere interacción).
- Motor nuevo (opción 2) frente a composición inline (opción 1):
  gana el motor — sigue el patrón E1–E3 y acoge la carta futura.
- Estructura B acotada frente a copia A: gana B — el solape real son
  ~30 líneas blob goo∩mix; warp/caustic no se tocan. La copia
  deliberada queda descartada por el principio de mantenibilidad.

## Partes decididas (llamadas mías, corregibles)

1. `liquid_fields.py`: muestreo de blobs, campo fusionado gaussiano,
   órbita cerrada, mezcla enmascarada, menisco. Numpy puro, sin
   imports `app.*`. Refactor mecánico de `goo` para usarlo (pins
   existentes deben seguir verdes; si caen, se aborta la extracción).
2. `liquid_mix.py`: dos fases + `separation` + `edge` + `coverage`,
   contrato idéntico a E1–E3 (`arr, params, seed, progress`).
3. Hook en `pipeline` tras caustic: despacha la receta del método.
4. Campos preset: `liquid_method` (str), `pre_liquid_flow`,
   `liquid_speed` (int 1–4), `liquid_hold` (dwell 0–3 s).
5. UI: bloque "Motion (liquid timeline)" en LIQUID + BINDINGS.
6. Pines: unit mix (determinismo, 0=off, loop, pico), refactor goo
   verde, roundtrip + key-less, escenario Gherkin, filas MANUAL/QA.

## Pendiente para el constructor

Rangos exactos de sliders, matemática fina de la envolvente con
dwell, valores congelados de la receta Water+Oil (del spike:
4 blobs, thresh 0.55, lift 0.7, menisco 0.35).
