# Decisión: LIQUID aparcado en `water` (2026-11-30, dueño)

Estado: los métodos (`water_oil`, `motor_oil`, resto de la carta) salen
de la app; solo queda `water` (cadena warp/goo/caustic + timeline
Motion). Sin selector de modos. El código queda dormido, no borrado.

## Qué se probó (en orden)

1. **Water+Oil v1** (relieve por brillo): aprobado por el dueño ("ok").
2. **Motor** (aceite oscuro + sheen): stalls ok; GIFs sine/linear/
   pingpong sin veredicto — el dueño pidió ver todos los líquidos.
3. **Carta** (Pintura/Mercurio/Hierro, stills + 21 GIFs): Pintura
   rechazada ("espero acuarela en agua vista de lado, como humo").
4. **Pintura v2** (Stam sin presión + Curtis reducido + penacho
   analítico, nota 12): "no aún parece acuarela".
   **Pintura v3** (pigmento que tiñe el hue): "más interesante".
5. **Tier 1** (solver Stam porteado a numpy, Unlicense): 11 ms/paso
   en 144×256, determinista. Sin veredicto de look.
6. **Review del motor** (7.9/10): bien construido; la física corta
   (5/10): respiración en vez de advección, lift en vez de lente.
7. **Lente P1** (refracción + Schlick + glint, nota 14): "me parece
   mejor" → implementada como receta v2 (`6304e85`, `ec58b84`).
8. **Motor sobre lente** (anillo iri viajero → película completa):
   "pequeñas manchas, parece CRT magnetizado, no aceite".
   Referencia del dueño: derrame con **marmolado fluyendo** (bandas
   finas advectadas, pastel sobre agua oscura, cobertura total).
9. **Motor v3/v4** (bandas + flow-map Valve 2010, doble fase en loop):
   "sí, casi" + "debe imitar también el movimiento".
10. **Decisión del dueño**: descartar todos los modos, solo `water`,
    sin selector. Documentarlo todo.

## Por qué se aparca (lectura técnica)

El diagnóstico del dueño fue exacto en cada ronda: franjas en el
borde = aberración cromática (CRT), no aceite; el aceite real son
manchas grandes con bandas anchas barriendo toda la superficie. La
v4 (flow-map) se acercó en look, pero el movimiento de un derrame
real (deriva lenta + cizalla + spreading) no se juzgó convincente
en el tiempo disponible. Seguir habría sido quemar semanas en
solvers por un efecto decorativo de pines.

## Qué queda y dónde

- Motores dormidos (sin UI, sin hook activo salvo preset cargado):
  `app/liquid_mix.py` (`WATER_OIL` lente v2, `MOTOR_OIL` película),
  `app/liquid_fields.py` (`remap_bilinear`, `liquid_frac`, toolkit).
- Timeline Motion vivo en UI (Flow/Speed/Hold sobre la cadena agua;
  en vídeo; Hold estilo MORPH).
- Preset conserva los 5 campos (dormidos, default `water`); JSON
  viejo carga igual; batch/GPU intactos.
- Spikes desechables fuera del repo (`F:\TEMP\temp\opencode\`):
  `spike_motor*.py`, `spike_carta.py`, `spike_paint*.py`,
  `spike_tier1.py`, `spike_p1lens.py`, `demo_motor.py`.
  Demos juzgadas en `D:\Proyectos programacion\TRAKKART\.superpowers\motor_spike\`.
- Research: notas 11 (física→visuales), 12 (acuarela), 13
  (mercurio/hierro), 14 (lente+especular). Diseños:
  water-oil, lens, motor (+delta). Planes: water-oil, lens, motor.
- Tests: el suite cubre los motores dormidos (no se pudren en
  silencio); la UI solo pinea Motion.

## Cómo reactivar (un commit)

1. Re-añadir combo Method + seed en `app/ui/panels/liquid.py`.
2. Re-añadir las 2 filas BINDINGS (`liquid_method`, `mix_seed`).
3. El hook `pipeline` ya despacha `water_oil`/`motor_oil`.
4. Re-añadir el test de widgets de Method (en git: `3f3e792^`).
5. MANUAL/QA/CHANGELOG/ROADMAP: describir el método.

## Lecciones

- El look estático convenció antes que el movimiento, en todas.
- La ley sin-tinte aguantó toda la carta (nota 11).
- Flow-map (Valve 2010) es la técnica correcta si el movimiento
  vuelve: deriva real con loop por doble fase, sin solver.
- `sheen_flow` entero = arcoíris viajero con loop gratis.
- El hold debe mostrar la IMAGEN original limpia, no el pico del líquido
  (regla MORPH), en cada junta y antes de completar cada ciclo, y 0 = OFF
  estricto: con Hold 0 no hay envolvente (motores en loop nativo continuo,
  sin descansos) ni frames extra. Refactor 2026-11-30: la envolvente y las
  pausas viven y mueren con Hold; las pausas solo se colocan donde la junta
  cae (casi-)exacta en un frame (env <= 0.25), si no su parte se pliega a
  la pausa de cierre — que va AL INICIO estilo MORPH hold_start (el
  analisis frame por frame mostro que al final se sentia como cola
  congelada; la reproduccion ahora termina en movimiento). Congelar
  el pico se probó y descartó a petición
  del dueño (rondas: limpia → en cada junta → pico → limpia → refactor
  OFF → hold_start). Pineado en `test_liquid_joint_is_clean` +
  `test_mix_hold_prepends_joint_stills` + `test_hold_zero_is_off` +
  `test_hold_shows_clean_image` + `test_hold_bursts_split_pauses`.
