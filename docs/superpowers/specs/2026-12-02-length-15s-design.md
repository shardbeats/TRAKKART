# 15s × 60fps con tracks independientes — diseño

## Intent
GIF y MP4 llegan a 15s a 60fps (900f) sin afectarse: cada formato con
sus topes, su presupuesto y su camino de frames. Nunca se baja FPS en
silencio: si algo no cabe, error honesto que nombra el formato y el
mando (Length/canvas), no recorte.

## Why
900f en lista (GIF) = ~1.6GB transitorios a 576×1024 (~3.2GB con
ping-pong) y archivos de ~200MB que ninguna plataforma acepta (GIPHY:
techo 15s/100MB, recomienda ≤6s/8MB/720p). MP4 streamea (RAM
constante, tope 3600f) y ahí 900f entran hoy. Compartir topes/listas
entre formatos haría que estirar el GIF rompiera el MP4 y viceversa.

## Goals
- GIF: tope de lista propio (p. ej. 900) + guard de RAM/peso por
  formato; 15s×60fps genera donde la física deja, si no error honesto.
- MP4: 15s×60fps garantizado por streaming; deja de depender de la
  lista del GIF (la reutiliza solo si cabe, como optimización).
- WebP/APNG heredan el camino del GIF (misma lista).
- Mensajes "capped" actuales ("shorten Length or lower FPS") cambian a
  por-formato sin pedir bajar FPS.

## Non-goals / anti-goals
- No writer GIF incremental propio (Pillow no streamea; no arregla el
  peso de todos modos).
- No tocar defaults, presets ni recetas. Anti-goal: un GIF de 200MB
  presentado como éxito (el plan muestra ~MB siempre).
- Preview sigue con proxy (sin cambios de RAM en UI).

## Constraints
- Offline, sin deps; streaming MP4 ya existe (O(1) RAM).
- 900f × 576×1024 ≈ 1.6GB lista (×2 ping-pong): el guard de RAM del
  GIF es obligatorio, no opcional.
- Tests: pines por formato (topes independientes, errores honestos,
  MP4 largo sin lista).

## Approaches
- A) Topes compartidos más altos: estira el GIF pero arrastra al MP4
  y al preview. Descartada por el dueño (una cosa no afecta a la otra).
- B) Independencia total incl. specs UI separadas por formato: máxima
  separación, pero duplica la UI de MOTION. Abierta (pregunta abajo).
- C) Spec UI única + topes/caminos independientes por formato —
  PROPUESTA: Length sagrado sigue mandando (n = L×FPS); cada formato
  deriva su n dentro de su tope; el diálogo muestra estado honesto por
  formato. Menos UI, misma garantía.

## Design (C)
- `app/anim/limits.py`: `GIF_LIST_MAX` (p. ej. 900), `MP4_STREAM_MAX`
  (= MAX_MP4_FRAMES), presupuestos RAM/peso por formato; MAX_TOTAL_FRAMES
  queda como legacy/compat.
- `gif_frames()`: tope de lista = GIF_LIST_MAX + `_check_gif_budget`
  por formato; error (no clamp silencioso) si excede.
- MP4 corto: reutiliza la lista GIF solo si cabe en el tope GIF; si no,
  streaming (extender iters a modos planos si falta).
- `video_controller` + diálogo: mensajes por formato, sin "lower FPS".
- Estimates (`estimate_gif/mp4`) ya separados: verificar coherencia.
- Builder decide: valor exacto de GIF_LIST_MAX, punto de corte
  lista-vs-stream en MP4 corto, ubicación de los guards.

## Calls del dueño
- Independencia GIF↔MP4, 60fps intocables, 15s objetivo.
- ABIERTA: ¿spec UI única (C) o specs separadas por formato (B)?
