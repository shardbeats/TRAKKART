# Diseño corto: LIQUID lente (refracción + especular en `mix`)

Fecha: 2026-11-30. Rama: `feat/liquids`. Estado: pendiente de aprobación
del dueño — nada programado hasta entonces.

## Intención y porqué

El spike P1 (comparativas `0/1_lens_compare.png` + GIFs `0/1_lens.gif`,
aprobado por el dueño: "me parece mejor") demuestra que el aceite se
lee como líquido cuando **refracta** en vez de aclarar. Este diseño
convierte el spike en la receta congelada v2 de `water_oil` en
`app/liquid_mix.py`, manteniendo la ley sin-tinte: absorción neutra
(igual por canal = cuerpo, no tono), F0 físico y entorno en grises.

## Metas

- `water_oil` v2 en `liquid_mix`: por píxel con `h` = fase, `t` =
  máscara, `g` = ∇h:
  1. `refr` = foto remuestreada bilineal en `uv + k·g` (k = 18.0),
     mezclada con foto pre-borrada (blur 6.0) por `t·0.55`;
  2. `refr *= exp(−0.08·t)` (absorción neutra);
  3. normal `n = normalize(−g·3, 1)`, Fresnel/Schlick F0 = 0.05;
  4. entorno analítico en grises (cielo + horizonte) por el reflejo
     + glint solar `pow(max(R·L,0), 180)·1.2`;
  5. `top = refr·(1−F) + env·F + glint`; `out = base·(1−t) + top·t`;
     menisco 0.30 (existe).
- `remap_bilinear` como infra compartida en `app/liquid_fields.py`
  (el nearest actual rasteriza; fix Tier 0 nº 1, reusado por warp
  después, no ahora).
- Mismo contrato E1–E3 (`arr, params, seed, progress`); still = pico,
  loop por órbita cerrada, 0 = off, todo con seed; timeline, UI,
  preset y BINDINGS intactos (la receta cambia por dentro, nada más).
- Receta congelada: blobs 4, thresh 0.55, k 18.0, s 3.0, F0 0.05,
  blur 6.0/0.55, σ 0.08, glint 180/1.2 (del spike, fotos 0 y 3).

## No-metas

- Sheen de Motor (extiende esta receta después; el diseño Motor
  aprobado/pdte. recibe delta, no rewrite), solver Tier 1/2,
  cambios UI, bilinear en warp (registrado, no hecho).
- Mercurio/Hierro/Pintura: sus F0 y absorciones llegan con sus
  diseños (F0 es física por material, no tinte).

## Anti-metas

- Tinte por canal en absorción o entorno; especular coloreado;
  romper el loop o el still=pico; tocar `Length`; imports `app.*`
  en motores; perillas nuevas por método (siguen congelados).

## Restricciones

- Offline, Pillow+numpy; determinista con seed; `RenderSpec` y
  `liquid_progress` reutilizados; batch hereda el pico; fallback
  GPU intacto (lente cae a CPU como water_oil).
- Reversibilidad: se revierte borrando la receta + helper si nadie
  más lo usa; `fields` es infra compartida.
- Gates 5/5 + fuzzer + flake8 antes del commit; un commit por
  efecto; rama conservada.

## Enfoques (llamadas mías, corregibles)

- Lente analítica (opción A, gana) frente a solver (opción B): la
  A vende el look por un remap + un pow; la B queda para Pintura
  si P2 se aprueba.
- Absorción neutra (opción A, gana) frente a cálida para aceite
  (opción B, descartada): la B viola la ley sin-tinte; el cuerpo
  sale del espesor, el tono de la imagen/paleta.
- `remap_bilinear` en fields (opción A, gana) frente a local en
  mix (opción B): la A lo deja listo para warp (fix Tier 0 nº 1).

## Partes decididas

1. `app/liquid_fields.py`: `remap_bilinear(arr, oy, ox)` puro numpy.
2. `app/liquid_mix.py`: receta `WATER_OIL` v2 (lente; mismas claves
   + `k`, `f0`, `glint`; valores del spike).
3. Hook `pipeline` intacto (mismo nombre de método).
4. Pines: refracción desplaza (píxel en gota ≠ base más allá de
   umbral), glint presente, determinismo, loop en 3 flows,
   still = pico, amount 0 = identidad, no-tint (gris in = gris out
   en absorción neutra), coste ≤ presupuesto medido + margen.
5. Gherkin: escenario "el aceite refracta" (stills comparados);
   filas MANUAL/QA actualizadas (descripción del método).

## Pendiente para el constructor

Nada: constantes y pines cerrados del spike. Si el juicio final del
GIF a 256f pide más/menos lente, solo cambia `k`.
