# Diseño — Sesión de clip con proxy en disco (más allá de 120 frames)

Fecha: 2026-12-20. Estado: aprobado (enfoque C, proxy síncrono lossy CRF 28;
ejecución nativa en sesión, como F/G/H/N).

## Problema

La sesión de clip guarda ≤120 frames proxy 720p en RAM
(`CLIP_MAX_FRAMES = 120`, `app/clip_read.py:21`; `_clip_frames` en UI).
A 24 fps son 5 s: el trim (spins 0–119 relativos a la ventana importada),
el scrub, el play y la tira solo se mueven dentro de esa ventana. Elegir
un trozo más allá obliga a reimportar con otro `start_s` (un segundo
concepto de inicio desacoplado, sin out-point ni timecode).

El export ya sigue el modelo profesional: el MP4 modo *Source*
re-decodifica el original streameando por ventanas
(`iter_dither_trim_source`, `app/clip_mux.py:196`) y el full-length
streamea hasta 3600f. Lo que falta es ese modelo en la sesión.

## Enfoques

- **A. Subir el cap 120→900 en RAM.** Una constante, pero la RAM escala
  lineal (~1 GB a 900f), el import se congela y el trim sigue siendo
  relativo a la ventana. Descartado.
- **B. Sesión virtual por ventanas sin proxy.** Metadatos de fuente +
  caché de 1–2 ventanas desde el reader actual. Válido, pero buscar
  frames arbitrarios en un MP4 4K por `-ss` en cada scrub es lento.
- **C. Proxy en disco estilo CapCut (elegido).** Al abrir, ffmpeg genera
  un MP4 proxy 720p denso en disco; la sesión lee de ahí (seek barato) y
  el export Source sigue re-decodificando el original. RAM acotada a una
  ventana pase lo que dure el clip; el total real se conoce tras generar
  el proxy (probe del propio proxy).

Decisiones del dueño (2026-12-20): generación **síncrona al abrir**
(cursor busy, como el import actual) y proxy **lossy rápido CRF 28 /
preset veryfast** (píxeles de preview con pérdida ligera; el tier Source
de export nunca usa el proxy).

## Diseño

### Nueva API aditiva (`app/clip_session.py`)

`import_clip()` legacy queda intacto (byte-idéntico; `CLIP_MAX_FRAMES`
sigue en 120 para la ruta legacy y para el tamaño de ventana). Nuevo:

- `ClipSession` (dataclass congelada): `source_path`, `fps`,
  `total_frames`, `duration_s`, `proxy_path|None`, `proxy_side`,
  `source_duration_s`, `is_proxy`; propiedad `read_path` (proxy si
  existe, si no la fuente).
- `open_clip_session(path, proxy_side=720, cache_dir=None) -> ClipSession`.
  Para GIF/WebP no transcodifica: sesión virtual sobre Pillow
  (`proxy_path=None`, total de `_anim_info`) porque Pillow ya seekea por
  frame y transcodificar rompería píxeles/export GIF. Para contenedores
  de vídeo genera (o reutiliza) el proxy y prueba el total desde el
  propio proxy (duración × fps). Fallo de proxy ⇒ `ClipProxyError`;
  la UI cae al import legacy de 120f. `VideoBackendMissing` y errores
  de ruta/extensión se propagan igual que hoy.
- `proxy_cache_path(source, proxy_side, fps, cache_dir=None) -> Path`:
  sha256[:16] de `ruta resuelta|tamaño|mtime_ns|lado|fps` + `.mp4` en
  `get_data_dir()/clip_proxies/` (nuevo `get_clip_proxies_dir()` en
  `app/paths.py`). Si la fuente cambia, cambia el hash: proxy nuevo.
- `build_proxy(source, dest, proxy_side, fps) -> Path`: binario
  `imageio-ffmpeg` vía subprocess oculto (patrón `_popen_kwargs_hidden`),
  filtro `fps=<norm>` + `scale` con expresión `min(lado,iw)`/`-2` para
  respetar orientación y dimensiones pares, `-c:v libx264 -preset
  veryfast -crf 28 -pix_fmt yuv420p`. Escribe a `.part.mp4`, valida
  tamaño > 0 y renombra atómico. Nunca acepta un `.part` parcial.
- `prune_clip_proxies(cache_dir, max_bytes=2 GiB) -> int`: borra los
  `.mp4` más antiguos por mtime hasta quedar bajo el cap (cerrar un clip
  no borra su proxy; la caché persiste entre aperturas como CapCut).
- Lecturas: `session_window(session, start, n=120) -> list[Image]`,
  `session_frame(session, idx) -> Image`,
  `session_frames_at(session, indices) -> list[Image]` (la UI calcula
  los índices con su `strip_indices` actual),
  `iter_session_frames(session, start, end_inclusive)` (streaming por
  ventanas reutilizando `_read_mp4`/`_read_anim_frames`). Todo clamp
  determinista igual que `trim_clip`.

### UI (sesión sobre la ventana, sin romper firmas legacy)

- Estado: `win._clip_session` nuevo + `_clip_frames` pasa a ser la
  **caché de ventana** actual con su origen en `_clip_window_start`.
  `has_clip` acepta sesión o frames legacy. Los consumidores que leen
  `_clip_frames[i]` en absoluto (scrub/show, strip, dither cache) se
  traducen a través de la ventana (`_ensure_window(win, idx)` rellena
  la ventana alineada que contiene el índice).
- Trim en espacio **absoluto de la fuente** (0…total−1): `sync_ui`
  pone rangos desde `session_total`; `sync_info` muestra total real,
  rango y segundos, y avisa si el trim supera los techos de export
  (GIF ≤900f · MP4 ≤3600f). Desaparece el texto "capped at 120f" en
  sesiones. El spin `spn_clip_start_s` queda solo para la ruta legacy
  (deshabilitado con sesión activa): ya no hay que reimportar para
  cambiar de zona.
- Selector de trim mejorado: etiquetas temporales junto a cada spin
  (`f298 · 12.4s`), botones «In ← playhead» / «Out ← playhead»
  (`set_in_at_playhead`/`set_out_at_playhead` en `clip_io`), rango
  visible sobre la tira. Spins, slider y playhead comparten el espacio
  absoluto; `set_range` clampa contra el total, no contra 120.
- Apertura: `open_path` intenta `open_clip_session`; si falla el proxy
  (`ClipProxyError`/`OSError`) cae a `import_clip` legacy (120f) sin
  cambiar el comportamiento visible actual. `close_clip` limpia
  sesión/ventana y no toca los ficheros proxy.

### Export (streaming, sin tocar el tier Source)

- Nuevo helper `render_clip_export_session(...)` en `clip_export` para
  sesiones; `render_clip_export(span list)` legacy intacto.
- MP4 *Source*: `iter_dither_trim_source` sobre el **original** con
  `skip=in_absoluto`, `start_s=0` (byte-idéntico al camino actual para
  trims dentro de una ventana legacy).
- MP4 *proxy*: stream desde `iter_session_frames(proxy)` →
  `iter_dither_clip` → `write_clip_mp4` (O(ventana), sin lista en RAM).
- GIF/ZIP: la lista dithered se materializa (el writer GIF ya es
  list-based) pero se acota al techo vigente de 900f comprobado antes
  de renderizar; el progreso/seeds usan `t=i/(n−1)` sobre el trim,
  igual que hoy.
- Techos intactos: GIF ≤900f, MP4 ≤3600f (`LONG_MP4_MAX_FRAMES`). Un
  trim mayor se avisa en `sync_info`; en MP4 se escriben los primeros
  3600f del trim (patrón actual del writer) y en GIF se bloquea antes
  de renderizar con mensaje claro.

## Riesgos

- Vídeo VFR (móviles): el proxy aplica `-vf fps=<norm>` igual que
  `_read_mp4`, así que el total del proxy es CFR honesto. Fijarlo con
  el fixture VFR existente en `tests/test_clip.py` si lo hay.
- Duración desconocida en cabecera (`nframes=inf`): el total se deriva
  del proxy generado; si ni así hay duración/fps finitos, se descarta
  el proxy (`ClipProxyError`) y ruta legacy.
- Disco lleno / data-dir solo-lectura: `build_proxy` captura `OSError`
  → `ClipProxyError` → fallback legacy; nunca rompe la apertura.
- Generación larga en 4K: síncrona con cursor busy (decisión del
  dueño). Se genera una vez; reaperturas van a caché por hash.
- `tests/reference_hashes.json`: intacto (no se toca ningún motor).
  `tests/test_clip.py::test_import_gif_proxy_and_caps` fija
  `CLIP_MAX_FRAMES == 120`: se mantiene (es la ruta legacy/ventana).
