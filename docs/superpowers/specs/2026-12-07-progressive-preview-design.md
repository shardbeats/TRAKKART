# Preview progresivo: proxy inmediato → documento

Fecha: 2026-12-07 · Estado: implementado (proxy inmediato + refinado a documento)

## Objetivo

Que la fidelidad del preview deje de depender del tamaño de la ventana. Cada
cambio pinta primero el proxy actual (feedback inmediato, igual que hoy) y,
cuando la UI queda quieta, se refina solo a **tamaño de documento de
exportación** (`export_size` / `canvas_w`-`canvas_h`), limitado por el detalle
real de la fuente. El refinado nunca bloquea sliders ni la ruta del proxy.

## No objetivos

- No cambia el export (ya renderiza a documento).
- No cambia `preview_max_side` ni el camino de 100% / viewport `full`.
- No cancela un render en curso (no hay abort cooperativo en el pipeline): un
  refinado viejo se descarta al terminar y se re-lanza para el estado actual.
- No toca clip ni vídeo: el refinado solo aplica al still.

## Flujo

1. `render_still` pinta el proxy como hoy (sync si es barato, worker si es
   pesado) y marca `_preview_is_proxy = True`.
2. Al terminar de pintar (sync o en `on_done`), si el modo es `live`, se arma
   `_refine_timer` (single-shot, `REFINE_IDLE_MS = 500`).
3. Cada interacción posterior (`schedule_refresh` → `refresh`) para el timer y
   reinicia el token; el proxy nuevo se pinta igual que ahora.
4. Si el timer vence y no hay trabajo en curso, `start_refine` lanza un
   `PreviewWorker(full=True, target=document_target(win, preset))` en el slot
   separado `_refine_worker`.
5. Al terminar con el token vigente: `win.result` pasa a ser la imagen de
   documento, se repinta con el router actual y el status queda
   `Preview ready · doc 3000² · Xms` (sin mover zoom/pan: es estado de vista,
   no se re-deriva del bitmap).
6. Si el token cambió (el usuario siguió tocando), el resultado se descarta y
   al terminar el worker se vuelve a armar el timer si el proxy vigente sigue
   en pantalla.

## Estados y guardas

`_preview_is_proxy` (bool): True tras pintar un proxy, False tras refinar, al
entrar en 100% o al cargar otra fuente.

`start_refine` solo lanza si se cumple todo:

- `src` presente y `viewport_mode == "live"`, no `_full_preview`.
- `_preview_is_proxy` y no hay `_preview_worker` vivo (el proxy no espera al
  refinado: son slots distintos).
- No hay `_refine_worker` vivo (uno a la vez; se re-arma al terminar).
- No hay export/batch/vídeo/clip en curso (mismas guardas que
  `on_preview_resized`).

Errores del refinado son silenciosos: se registra, se deja el proxy en
pantalla y **no** se muestra el botón de reintento (el proxy es válido). Un
error del proxy mantiene el comportamiento actual.

## Cambios por archivo

- `app/ui/preview_controller.py`: token al inicio de `render_still`;
  `_preview_is_proxy`; `schedule_refine`; `start_refine`; `on_refine_done` /
  `on_refine_error` / `on_refine_finished`; `silent=True` en `start_async`
  (sin cursor de espera, status suave).
- `app/ui/window_preview.py`: parar `_refine_timer` en `refresh`,
  `set_viewport_mode` y `schedule_refresh` (modo `still`); sin cambios de
  semántica para clip/vídeo.
- `app/ui/main_window.py`: crear `_refine_timer` (single-shot), `_refine_worker
  = None`; conectar el timeout a `start_refine`; `closeEvent` retira el worker
  con `thread_safe.retire`.
- `app/services/render_service.py`: sin cambios (`document_target` y
  `fit_preview_target` ya existen).
- Docs: nota en la sección de preview y CHANGELOG.

## Tests (TDD, `$env:QT_QPA_PLATFORM="offscreen"`)

1. El timer se arma solo en `live` con proxy pintado; no en `still` ni en 100%.
2. `start_refine` pide `full=True`, `silent=True` y `target == document_target`
   (3000²) cuando la fuente alcanza.
3. Fuente pequeña (2000²): `target is None` (render completo a fuente).
4. Resultado con token viejo no pinta ni cambia `_preview_is_proxy`.
5. El proxy arranca aunque haya un refinado vivo (slots separados, sin
   `_preview_pending`).
6. Se salta con export/batch/clip/vídeo activos.
7. Error de refinado: status con mensaje, proxy intacto, retry oculto.
8. Timer detenido al cambiar de modo (`still`/`full`) y al cargar otra fuente.

Los pines existentes (`preview_max_side`, `document_target`, `_ParamsWin`)
siguen igual.

## Riesgos

- **CPU en reposo**: con FX pesados, refinar a 3000² tarda segundos y consume un
  core tras cada pausa. Mitigación: un solo worker, timer de 500 ms y descarte
  de resultados viejos. Si molesta, se agrega `View → Progressive preview`
  (on por defecto) sin tocar el flujo.
- **Memoria**: mismo pico que el camino de 100% actual (documento + salida);
  `full_render_dims`/límites ya aplican. Si el render falla por tamaño, el
  refinado se descarta en silencio y queda el proxy.
- **Doble render al pausar**: proxy + documento. Aceptado: el proxy es barato y
  el refinado ocurre una vez por pausa, no por frame.

## Decisión

Implementado tal cual: timer de 500 ms, sin toggle en la UI.

## Implementación (2026-12-07)

- `app/ui/preview_controller.py`: `REFINE_IDLE_MS`, `stop_refine` (bump de
  `_refine_gen`), `schedule_refine`, `start_refine`, `on_refine_done`,
  `on_refine_error`, `on_refine_worker_finished`, `_refine_stale`.
  `render_still` y `on_done` marcan `_preview_is_proxy` y arman el timer.
- `app/ui/preview_worker.py`: `silent=True` en el refinado (el error se
  reporta desde el hilo de UI como `preview refine`, sin retry).
- `app/ui/main_window.py`: `_preview_is_proxy`, `_refine_worker`,
  `_refine_gen`, `_refine_t0`, `_refine_timer` (single-shot) y delegados.
- `app/ui/window_preview.py`: `stop_refine` en `schedule_refresh`, `refresh`
  y `set_viewport_mode`.
- `app/ui/window_assembly.py`: `close_event` para el timer e incluye el
  refinado en los workers retirados.
- Tests: `tests/test_preview_refine.py` (16 casos). Gate completo en verde.

