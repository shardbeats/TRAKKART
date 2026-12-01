# Diseño corto: LIQUID Motor (aceite de motor iridiscente)

Fecha: 2026-11-30. Rama: `feat/liquids`. Estado: pendiente de aprobación
del dueño — nada programado hasta entonces.

## Intención y porqué

Convertir el spike Motor (stills + 6 GIFs sine/linear/pingpong en fotos
0 y 3, juzgados por el dueño) en el segundo método LIQUID congelado y
seleccionable. Para pines promo animados. Ley heredada del spike
Agua+Aceite: el método mueve píxeles y pone relieve/luz; el color lo
ponen la imagen y la paleta — ningún tono hardcodeado, salvo la
iridiscencia de película fina, que es física (espesor→tono), no tinte.

## Metas

- Método `motor_oil` en el selector: base Water+Oil (3 gotas oscuras,
  luminancia ×0.55, sin tinte) + anillo iridiscente en el borde
  (espesor fingido por la propia fase → LUT arcoíris `0.5+0.5·cos`,
  2 ciclos por lente, peso = anillo del borde × sheen).
- Reutiliza `app/liquid_mix.py` + `app/liquid_fields.py` sin código
  nuevo de blobs: la fase, la órbita y el menisco ya existen.
- Mismo contrato E1–E3 (`arr, params, seed, progress`); still = pico,
  loop perfecto, 0 = off (Method `water` = sin aceite), todo con seed.
- Timeline compartido intacto (Flow/Speed/Hold estilo MORPH).

## No-metas

- Pintura v2 (receta de dispersión en spike, pendiente de veredicto),
  Mercurio, Hierro, Custom/mezclador (v2.18).
- Slider de sheen: la receta queda congelada (sheen = 1.0 del spike);
  si el dueño pide perilla, será en v2.18.

## Anti-metas

- Tinte fijo en las gotas; LUT con colores hardcodeados fuera del
  anillo físico; romper el loop; tocar `Length`; duplicar matemática
  de blobs; imports `app.*` en motores.

## Restricciones

- Offline, Pillow+numpy; determinista con seed; `RenderSpec` y
  `liquid_progress` se reutilizan (sin campos preset nuevos salvo el
  valor `motor_oil` en `liquid_method`).
- Reversibilidad: se revierte borrando la receta + entrada del
  selector; `fields`/`mix` compartidos no se tocan.
- Preset como receta (roundtrip/meta/BINDINGS/pins); batch hereda el
  pico; fallback GPU intacto (motor cae a CPU como water_oil).
- Gates 5/5 + fuzzer + flake8 antes de cada commit; un commit por
  efecto; rama conservada.

## Enfoques (llamadas mías, corregibles)

- Receta congelada (opción A) frente a slider de sheen (opción B):
  gana A — la carta v2.17 son métodos fijos + timeline compartido;
  las perillas por método llegan con Custom v2.18.
- Espesor = fase reescalada (opción A) frente a campo aparte con seed
  propia (opción B): gana A — cero estado nuevo, el anillo ya sale de
  `phase_mask·(1−phase_mask)`; B queda como ajuste si el anillo se ve
  estrecho/ancho en el juicio final.

## Delta lente v2 (2026-11-30, tras spike P1 aprobado)

La base ya NO es relieve+lift: es la lente v2 (`refracción bilineal
+ fondo borroso + absorción neutra + Schlick + glint + menisco`).
Motor = lente v2 + aceite oscurecido (shade 0.55 por luminancia,
sin tinte) + anillo iridiscente en el borde (espesor fingido por la
propia fase → LUT arcoíris `0.5+0.5·cos`, 2 ciclos; peso = anillo
del borde × sheen 1.0). F0 sigue 0.05 (aceite). Receta congelada:
blobs 3, thresh 0.6, shade 0.55, sheen 1.0.

## Partes decididas

1. `app/liquid_mix.py`: receta `MOTOR_OIL` (lente v2 + shade 0.55 +
   sheen 1.0, 2 ciclos) + `liquid_motor_oil` (mismo contrato E1–E3).
2. Selector `Method`: `water`, `water_oil`, `motor_oil` (+ resto de la
   carta en sus diseños). Preset/hook/GPU `oneof` extendidos (mismo
   fallback CPU).
3. Hook `pipeline` existente: despacha por nombre, sin cambios.
4. Pines: determinismo, 0=off, loop en los 3 flows, still = pico,
   escenario Gherkin, filas MANUAL/QA.
5. Valores del spike (semilla 11/31 foto 0): si el juicio final pide
   más/menos anillo, solo cambian 2 constantes (`thresh`, ciclos).

## Pendiente para el constructor

Rangos congelados exactos (del spike: blobs 3, thresh 0.6, shade 0.55,
sheen 1.0); pin de regresión del anillo (peso máximo en el borde,
cero fuera de la máscara).
