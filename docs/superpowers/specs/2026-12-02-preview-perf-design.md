# Preview rápido (A+B+C por fases) — diseño

## Intent
Arrastrar sliders y el preview de vídeo se sienten instantáneos, sin
cambiar un píxel del export. Nada de bajar calidad a ciegas: cada fase
conserva paridad byte-identical donde toca y avisa donde simplifica.

## Why (medido, no sospechado)
- Still proxy 640px bayer4/SLIME: 13 ms (src 1080p), 49 ms (src 3000px,
  el downscale BICUBIC domina), `pil→QImage` 6.5 ms fijos.
- Pesados en still: `pre_denoise=3` 153 ms, `pixelsort=50` 108 ms,
  hilbert 58 ms. Resto de FX 16–19 ms (ruido).
- Vídeo `both` 6f@720: 722 ms (120 ms/f); @1080: 1600 ms. `phase`
  12f@720: 221 ms (18 ms/f). `floyd` +50% vs bayer. cProfile de `both`:
  `apply_hue` 60%, `sheen_sweep` 19%, dither 13%.
- GPU proxy 640px: 18 ms vs CPU 13 ms (el upload pierde a este tamaño).
  La GPU paga a 1080p+, no en el proxy chico.

## Goals
- A: no repetir downscale ni conversión Qt cuando la fuente no cambió.
- B: el vídeo pinta algo en <100 ms (draft) y refina detrás; el stale se
  descarta por token, el export no se toca.
- C: `both`/`mix` dejan de pagar hue+s penalties por frame (base una
  vez, por-frame solo shift barato), píxeles idénticos.

## Non-goals / anti-goals
- No cambiar defaults, presets, recetas ni el export.
- No PyPy, no hilos en difusión de error (secuencial por definición),
  no forzar ED a GPU.
- No writer GIF incremental propio. Anti-goal: un draft presentado
  como final (el refine siempre llega o avisa).
- Preview de 900f frame-a-frame: fuera (física, no código).

## Constraints
- Offline, sin deps nuevas; Pillow+numpy (+ffmpeg donde vídeo ya usa).
- Export behavior intacto: A y B no tocan píxeles; C optimiza el
  iterador compartido in-place con pines byte-identical (el código se
  toca, el comportamiento del export no cambia).
- Puertas: pytest fast + fuzzer + flake8 antes de cada push; docs en
  español; `git add` explícito.

## Approaches
- 1) A+B+C juntos: un fix-pass, una puerta. Más riesgo junto.
- 2) A → B → C por fases, cada una RED/GREEN + commit — ELEGIDA por el
  dueño. Si C rompe paridad, A+B ya quedaron en verde.
- 3) Solo A+B: deja el 79% del costo de `both` intacto. Descartada.

## Design (fase A — caché still)
- `render_service.downscale_for_preview`: cache key
  (id(src), src.size, max_side) → (small, f). La fuente solo se
  re-escala si cambia de imagen o de lado; los ticks de slider
  reutilizan. LRU chica (2–4 entradas), invalidación por tamaño.
- `preview_controller.render_still` / `preview_worker`: reutilizan el
  QImage cuando el PIL es idéntico (mismo key de receta); `pil_to_qimage`
  deja de pagarse por tick.
- Builder decide: LRU exacta vs dict de 1 entrada, dónde vive la caché
  (módulo vs window). Pines: paridad still + conteo de downscales.
- Éxito de A (explícito): ticks por fuente/tamaño y handoff Qt gratis;
  cambiar de receta con denoise/pixelsort/hilbert sigue costando lo
  mismo (eso es territorio C/D, no de A).

## Design (fase B — draft-first vídeo)
- `PROXY_SIDES` suma `Draft 360p`: `VideoWorker` renderiza draft 360px
  primero (<100 ms objetivo en receta referencia bayer4/SLIME, src
  1080p, máquina medida), pinta, y luego refina a 720/1080 detrás
  con el token vigente; el stale se descarta (tokens ya existen).
- El draft corre la MISMA receta a 360p, con todos los FX (solo cambia
  la resolución, como calcular esa receta a 360p hoy). Con
  denoise/pixelsort/hilbert el badge "draft" queda hasta que llegue el
  refine — nunca se presenta el draft como final.
- Default de proxy en Draft 360p: solo display del preview (como el
  viewport), presets/recetas/export intactos.
- Stale badge ya existe: el draft lleva marca "draft" hasta el refine.
- Política de frames (elegida por el dueño, opción a): el draft pinta
  los primeros 6f a 360px y el refine trae la cuenta spec completa al
  proxy vigente detrás, con el token vigente; el scrub responde cuando
  llega el refine (con badge mientras tanto).
- Builder decide: umbral exacto draft/refine, orden de tokens.
  Pines: draft pinta, refine llega, stale se descarta, export intacto.

## Design (fase C — hue/sheen fuera del loop)
- `anim/frames.iter_plain_frames._one` en `both`/`mix`: render base con
  `pre_hue` base una vez por receta; por frame solo shift HSV barato
  sobre el resultado + `sheen_sweep` con LUT precomputada por (n, amt).
- Sin cambio de API: `gif_frames` sigue siendo `list()` sobre el iter.
  Pines: byte-identical vs pre-C en `both`/`mix` (varios n/amt),
  timing que muestra la caída del 60%+19%.
- Builder decide: LUT en módulo vs por-llamada, redondeo del shift
  (2 decimales como hoy para no romper paridad).

## Open questions (para el dueño, no para el builder)
- Ninguna bloqueante: el orden A→B→C ya está elegido y los defaults
  (Draft 360p solo en preview) no tocan el export.
