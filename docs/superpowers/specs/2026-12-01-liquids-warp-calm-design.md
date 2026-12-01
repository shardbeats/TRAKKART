# Warp calmado (lava creíble) — diseño corto

## Intento y porqué
El warp con Rise deforma pero "hierve": picos por nearest, rejilla del
ruido bilineal, doble movimiento desacoplado (morph A↔B + pulso sin) y
costura de tearing del roll. La literatura (Quilez/WoGL/Casabianca) y dos
spikes propios (`F:\TEMP\temp\opencode\spike_warp_calm\`) fijan el remedio:
suavizado + dos velocidades + lattice tileable. Veredicto del dueño:
variante AB (A suave + B dos velocidades) + arreglar el tearing.

## Metas / no-metas / anti-metas
- Metas: con `Rise>0`, masas grandes que suben, bordes redondeados, sin
  costura de roll, flujo gelatinoso; `Rise=0` byte-idéntico al legacy.
- No-metas: ningún campo nuevo en preset/receta; ningún cambio en la
  envolvente Hold/juntas ni en el pipeline; el warp legacy (`Rise=0`)
  no cambia ni un byte (pines dorados intactos).
- Anti-metas (fracaso aunque funcione): que `Rise=0` cambie; que el loop
  no cierre; que aparezca luz/tinte (solo deforma, como hasta ahora).

## Restricciones
Offline, determinista, Pillow+numpy; motores sin imports `app.*`;
loop-perfect; still = pico; `0 = off`; rama `feat/liquids`;
venv `C:\venvs\dev`; pytest `-p no:cacheprovider --no-cov`; UI offscreen;
flake8 `--max-line-length=120`; docs en español; `git add` explícito
(worktree con cambios ajenos: `M app/liquid_mix.py`, no tocar).

## Enfoques considerados
- **A — Suavizar (elegido, dentro de AB):** ruido quíntico + remuestreo
  bilineal (`remap_bilinear`, ya existe en fields). Spike: derrite
  redondeado en vez de jirones.
- **B — Dos velocidades (elegido, dentro de AB):** campo lento de baja
  frecuencia manda la subida (scroll 1 vuelta/loop) + campo rápido de
  poca amplitud tuerce (WoGL "liquid metal"). Spike: masas que suben,
  retícula legible, métrica temporal más baja.
- **C — Solo receta (descartado):** capar Scale/amount con Rise. No toca
  la causa.

## Lo decidido (por el dueño + spikes)
- Camino **AB**: A+B combinadas, aplicadas **solo cuando `Rise>0`**.
  `Rise=0` ejecuta el camino legacy tal cual (mismo orden de ops).
- **Tearing**: lattice periódico en Y en el campo lento
  (`coarse[gh] = coarse[0]`); spike v2: salto en la junta 32×→2× la
  mediana (invisible). Solo el campo lento rola; el rápido no necesita
  tiling.
- **Extra**: fade de magnitud cerca de bordes (estrías del clamp) en el
  camino Rise. Atenuación suave ~8% del marco.
- Sin campos nuevos de preset: `pre_warp_rise` manda; la UI no cambia.

## Queda al constructor (plan)
- Firma intacta: `liquid_warp(..., rise=0.0)`; rama `rise==0` legacy.
- Nuevo `_noise_smooth(h, w, cells, seed, tileable_y=False)` en
  `liquid_warp.py` (quintic fade; `_value_noise` legacy intacto).
- Camino `rise>0`: lento = `_noise_smooth(cells//2, tileable_y=True)`
  rolado `-round(frac·h)`, gains `dx×0.35 / dy×1.6`; rápido =
  `_noise_smooth(cells×2)` con morph A↔B existente, gains `×0.25`;
  remuestreo `remap_bilinear`; fade de bordes 8%; envolvente `sin` y
  resto intactos.
- Tests en `tests/test_liquid_warp.py`: rise>0 difiere del legacy rise=0
  equivalente; loop `0.0≡1.0`; still≡0.25; determinismo; junta limpia
  (pipeline, ya existe); periodicidad del campo lento
  (`coarse`-level: fila 0 ≡ fila h-1 del campo sin rolar); goldens
  legacy intactos (rise=0 no cambia).
- Docs: fila MANUAL (Rise = lava calma de dos velocidades) + CHANGELOG.
