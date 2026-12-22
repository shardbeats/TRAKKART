# TRAKKART — User manual

Offline cover-art generator with dithering. 100% local: nothing is uploaded,
nothing is tracked. Your data lives on your machine (the app's data folder).

Words used in this manual: a **still** is one static dithered image (the main
product); an **animation** (GIF/MP4) is a loop built from stills. The
**Viewport** `Still` mode is the manual-refresh still-image preview.

## Installation

- **Installer:** run `TRAKKART-Setup-<version>.exe` (Start menu shortcut +
  bundled manual).
- **Portable:** copy `TRAKKART.exe` anywhere and run it (no console window stays open).
- **First launch:** Windows SmartScreen may warn if the build is unsigned:
  *More info → Run anyway*.
- **Requirements:** 64-bit Windows 10/11. No internet, no Python install.
  Video (MP4) and acceleration ship inside — no extra download.

## Quick start (5 steps)

1. **Open an image:** File → Open (Ctrl+O), drag it onto the window, or
   paste it (Ctrl+V). Folders work too (see Batch).
2. **Pick a method:** the ◀ ▶ buttons cycle through 38 dithering methods (View → Motors grid… shows your image in all 38; a click applies one without closing).
3. **Adjust color:** SOURCE extracts the palette from your image, Depth limits
   tones, the dice (🎲) reshuffle without losing the good stuff (locks 🔒).
4. **Animate (optional):** MOTION previews (one source at a time); GIF exports at
   document size, MP4 defaults to 1080p (MP4 size: Canvas/1080p/720p in the Export dialog).
5. **Export:** Export… (Ctrl+Shift+S) or Quick export (Ctrl+S), which repeats
   your last setup. SVG for logos, JSON for metadata.

## Panels

| Panel | What it does |
|---|---|
| IMAGE | open, rotate, flip, invert, visual crop, CANVAS size ("SP-404 128×64" button for the Roland OLED canvas), framing: cover / contain / stretch / blur / mirror (mirror wraps edges outward for print bleed) |
| DITHER | preset, method (incl. `ostromoukhov` variable-coefficient ED for clean midtones + `dizzy` IGN blue-noise-like threshold; `ign` is raw IGN (diagonal structure, not true blue-noise — that is `bluenoise`)), serpentine (ED scan alternates per row, less streaks), linear light (ED/ordered/hilbert dither in linear light via exact sRGB EOTF, truer midtones; OFF = classic look, byte-identical), rosette + LPI (CMYK print: screen assignment + ruling at export DPI), pixel, motif, ascii (charset, columns 20-300, gamma, color mono/source/palette, ink/bg, invert, dither; pixel_size ignored), riso (multi-ink overprint with misregistered screens; needs ≥2 inks, else BW fallback), warp_lines (líneas horizontales dobladas por el tono local; amp 0-2, pitch ligado al píxel), `none` (sin dithering: passthrough solo-FX —los líquidos, pre, grade y la pila FX siguen aplicados; paleta, profundidad, pixel y threshold quedan inertes) |
| COLOR | adjustments, duotone/brand, custom strip, palette library, daltonism preview (View menu), WCAG contrast hints, Lospec offline import |
| FX | pre/grade/texture/glitch + reorderable effect stack (incl. multi-stop gradient map) |
| DATAMOSH | 13 mosh flavors (incl. codec-style bleed/hold/tear + vsort/drip/prism) + amount + size + seed |
| MORPH | particle chain (Add/Remove/Up/Down) + per-leg Repeat ×1-8 + "Loop (last → first)" for a seamless loop. Dissolve controls: Field, Stagger, Ease, Dots, Travel, Path, Match (smooth/hilbert/radial/morton), Dots shape (square/round), Tint (fades as dots disperse), Trail, Amount, Speed, Wind, Seed, Hold, Shade |
| LIQUID | pre-dither liquid deformation (0 = off each, goo -> caustic -> warp -> water_oil -> morpho -> ink (append-only; morpho/ink are photometric lifts applied after warp, warp geometry is preserved since they move no pixels)): Warp (domain-warp px + Scale 0.5-8× + Seed + Rise 0-1 lava calma de dos velocidades (lento que sube + detalle que tuerce, tileable anti-tearing, fade de bordes 8%; Rise=0 intacto) + Drift/Twist 0-1 (fuerza de subida / enredo, doma por imagen) + Full-random opt-in (detalle fresco por frame, flujo lento estable; still = pico, loop joints rest at 0) + Goo (metaball lift 0-1 + Blobs 1-24 + Merge threshold + Seed + Full-random opt-in) + Caustic (water filaments 0-1 + Scale + Seed + Full-random opt-in; multiplicative so blacks stay black) + Morpho (reaction-diffusion lift 0-1 + Preset coral/mitosis/labyrinth + Seed + Full-random opt-in; still peak, env-gated like goo) + Ink (tinta Stable-Fluids 0-1 + Deform 0-1 (la foto se arrastra con el flujo real; 0 = solo pigmento) + color de foto automático (cada splat hereda el tono de su origen y lo arrastra con el flujo; tinta coloreada, no negra) + Scale 0.25-2.5× + Flow 0.1-2.5× + Swirl 0-2.5× + Density 0-1 + Splats 3-24 + Spread 4-60 + Detail 0-1 + Seed + Full-random opt-in; plegable Advanced: Vorticity 0-60, Vel. fade 0-1, Dye fade 0-1, Dye gain 0.5-5, Splat size 0.3-1.5×, Pressure 8-48, CFL 0.5-3, Velocity grid 96/128/160, Dye grid 256/384/512/640; still peak, env-gated like goo) + Method Water (cadena legacy; recetas Water+Oil/Motor aparcadas 2026-11-30, sin selector — ver nota parked) + Motion timeline (Flow Sine/Linear/Ping-pong, Speed 1-4× integer = nº de ráfagas, Hold 0-3s MORPH-style: 0 = OFF (líquido continuo sin juntas); >0 pausas de imagen limpia en cada junta para apreciar la original; still = pico, loop-perfect) |
| MOTION | one line, one source: Animate still (procedural) XOR Clip footage (imported, dithered) + Details (FPS/Length/proxy/modulation matrix) + ⚠ Rebuild when the preview is stale + photosensitivity note under Mode when phase/hue/both/mix run at ≥30fps (informs only, never limits) + Length 0.5–60s (GIF list ≤900f, MP4 streams; FPS never lowered) |

**Viewport** (View): Full = instant render; Live = debounced (fast
120ms / heavy 350ms); Still = manual only (F5). For slow machines or
huge canvases use Still. "SP-404 OLED preview" shows the still as the
128×64 1-bit device image (display-only; DITHER threshold tunes it).

### Recetas de tinta líquida (sin tocar código)

Cada splat hereda el color de la foto en su punto de origen — la tinta
nunca introduce colores externos, solo oscurece y mezcla los tuyos.
`Ink` = opacidad global (0 apaga todo, incluido el arrastre), `Density`
= curva alfa (velos ↔ masas), `Deform` = cuánto arrastra el flujo a la
foto (0 = solo pigmento). Todo con los sliders del panel LIQUID:

- **Fluido transparente (solo mezcla):** `Ink` 0.05–0.15 + `Density`
  baja + `Deform` 0.7–1.0. El pigmento casi no se ve, pero el remolino
  mezcla los píxeles de la imagen entre sí. Ideal sobre retratos.
- **Tinta fotográfica legible (el look por defecto):** `Ink` 0.3–0.6 +
  `Density` 0.5 + `Deform` 0.5. Manchas de tu propia paleta que se
  dejan leer.
- **Tinta pesada / masas densas:** `Ink` 0.7–1.0 + `Density` 0.7–1.0 +
  `Splats` 12–24. Para fondos oscuros y portadas agresivas.
- **Velo de cristal:** `Ink` 0.1–0.25 + `Density` 0–0.2 + `Detail`
  alto + `Scale` grande. Neblina fina que unifica la imagen.
- **Filamentos / remolino fino:** `Swirl` 1.5–2.5 + `Vorticity` alto +
  `Flow` moderado + `Spread` amplio. Zarcillos largos que sobreviven
  al flujo.
- **Varía con `Seed`:** mismo setup, otro Seed = otra composición.
  Si algo se embarra, baja `Density` antes que `Ink` — mantiene el
  movimiento con menos mancha.

## Datamosh, segments and export hygiene (v1.7)

- **Datamosh:** 13 flavors share one control row. Seven are classic pixel
  damage (`blocks`, `smear`, `ghost`, `rows`, `chroma`, `crush`,
  `speckle`); three are codec-flavored: `bleed` (directional echo),
  `hold` (frozen P-frame bands) and `tear` (macroblock band rolls).
  Amount 0 = off; Seed re-rolls the damage deterministically (same seed =
  same result, so exports replay); Size scales the feature. They animate
  in video modes and stack in FX STACK like the classic ones, and old presets
  keep rendering identically.
  Tres modos nuevos (Pixel Sort vive ahora en la página DATAMOSH, mismos
  controles y presets, render idéntico):
  `vsort` (pixel-sort vertical: ordena columnas en vez de filas, estrías
  verticales largas), `drip` (arrastre vertical coherente, las columnas
  gotean) y `prism` (bloques grandes desplazados con R/B separados en
  direcciones opuestas + saturación reforzada).
  **Look referencia:** DOS renders seguidos — pasada 1 con `vsort`,
  pasada 2 con `prism` sobre el resultado (nunca `vsort` → `prism` en una
  sola pasada: un solo modo mosh por render). Alternativa en una pasada:
  `pixelsort` (slot del FX stack) + un modo mosh como `prism`.
- **Repeat per leg (MORPH):** each playlist row has a Repeat ×1-8 spin.
  Replaying a leg does not re-pick images; Length and the loop readout
  count repeats. Repeat is session-only (like Crop X/Y/Zoom): saving a
  preset keeps the recipe, not the temporary playlist.
- **⚠ Rebuild (MOTION):** if you change the image, preset or chain after
  the preview was generated, the MOTION bar shows a ⚠ badge. Click
  Rebuild to refresh it. Exports always re-render fresh, so a stale
  preview can never produce a stale MP4.
- **Encoder:** MP4 usa por defecto software H.264 (`libx264`, bundled,
  bytes deterministas). Opt-in: casilla "Hardware MP4 encode" en el
  diálogo de export (MOTION): si el ffmpeg bundled trae un encoder HW
  usable (NVENC/QSV/AMF, probado con un frame real al exportar), se usa;
  si no, cae a `libx264` y la nota del resultado lo dice. Sin la casilla,
  salida idéntica a siempre.
- **GPU export (opt-in, G8):** casilla "GPU export (still/animation)" en
  el diálogo de export, junto a la de HW encode. Activa, el still y los
  frames planos de animación se rinden con la cadena GPU a tamaño
  documento cuando la receta es soportada; ante cualquier fallo cae a
  CPU por still/frame y la nota del resultado lo dice (los píxeles
  pueden diferir ligeramente del render CPU; dissolve/morph quedan en
  CPU). Sin la casilla, bytes idénticos a siempre.
- **Matriz de modulación (preset, v2.21.0):** MOTION → Details →
  Modulation matrix: 6 fuentes (2 LFO sine/triangle/saw/square con
  loops 1-8, fase y bipolar; 2 envelopes de puntos loop/one-shot;
  1 macro; 1 S&H con semilla) → 28 destinos continuos. Por ruta:
  profundidad % del rango + curva linear/exp/log; las rutas al mismo
  destino se suman y se clampean. Vacía = byte-idéntica. Autoría:
  lista de rutas + editor de fuente (curve editor para envelopes) +
  Scrub t de sesión (solo preview); cada destino modulado lleva
  badge `M` y el hint dice qué está vivo por modo. Stills a t=0;
  clip y animación plana resuelven por frame; dissolve/morph hornean
  a t=0 (el dither se hace una vez, la matriz no está viva ahí).
  Viaja en el preset, `.trakk`, batch y exports (meta + fingerprints
  llevan su firma). El motor legacy de `envelopes`
  (`dither_clip(..., envelopes=...)`) se conserva por compatibilidad,
  pero el panel ya no lo edita; las envelopes de sesión siguen fuera
  de la meta del preset.
- **Recetas de modulación (qué conectar a LFOs y envelopes):** regla
  de oro: profundidad pequeña (5–20 %) en destinos de grado
  (`brightness`, `contrast`, `saturation`) y grande (40–100 %) en
  destinos de efecto (`threshold`, `glow`, `pre_hue`). Una fuente
  protagonista + una de acento (≤20 %): dos fuentes fuertes al mismo
  destino se suman y saturan al clamp. Fases "musicales" 0 / 0.25 /
  0.5 / 0.75 (`lfo2` arranca en 0.25, en cuadratura con `lfo1`).
  Para empezar: `lfo1` sine 1 ciclo → `pre_hue` 15 % (deriva de
  color); `env1` → `glow_intensity` 50 % exp (reveal que crece a
  mitad del clip); `lfo1` → `drift_amount` 30 % + `lfo2` →
  `drift_position` 30 % (deriva orbital en vez de vaivén);
  `env2` → `fade` 50 % (fundido en U; con profundidad negativa se
  invierte); `lfo1` triangle 2 ciclos → `grain` 20 % (grano que
  late). Siguiente nivel: `square` → `threshold` 30–60 %
  (posterizado estroboscópico); `saw` → `bg_angle` 100 % (rotación
  continua, el salto 360°→0° no se nota al cerrar el loop);
  `sine` → `bg_scale` 25 % log (zoom que respira); `triangle` →
  `split_tone` 40 % (las tintas oscilan); `lfo1` → `glow_intensity`
  en positivo + `lfo2` → `vignette` en negativo (el clip
  inhala/exhala luz). Dramaturgia: `env1` → `motion_amount` marca
  *cuándo* hay movimiento y `lfo1` → `drift_amount` marca *cómo*
  tiembla. Caos controlado (una sola por preset): `sh` rate 8–12 →
  `grain` 30 % (parpadeo fílmico, mismo seed = mismo parpadeo);
  `sh` rate 4–8 → `threshold` 60 % (glitch repetible); `square` →
  `jpeg` (la compresión entra a cortes). No modular `pre_blur` y
  `post_blur` a la vez con profundidad alta (papilla); rate de `sh`
  por encima de ~16 es ruido indistinguible.
- **Gradient map (v2.x #4):** GRADE → Gradient map recolors by
  luminance through an N-stop ink ramp (duotone with more stops:
  Ember/Abyss/Acid/Bone, Off = bypass). It runs as a post-dither FX
  STACK item (reorderable, like split-tone/fade); fewer than 2 valid
  stops is identity. Stored as plain stops in the preset, so it
  shares/saves like any recipe field; legacy presets render
  byte-identical.
- **CRT drift (v2.x #5):** MOTION video mode `crt` — scanline roll +
  tracking wobble + chroma bleed over time, on top of the matrix march
  (frozen on error-diffusion, like phase; roll/tracking/bleed move on
  every method). Each channel follows its FX knob (Scanlines/Slices/
  Chroma/Wave, 0 = off, motion 0 = freeze); clean presets on ordered
  methods still march.
- **Cross-dissolve (v2.x #7, engine opt-in):** `app.xfade` inserts
  linear blends between clip/dissolve frames (numpy-only,
  deterministic; `xfade` 0..1 x `xfade_steps` per gap, capped so
  inputs are never dropped). Default off everywhere — flicker stays
  the aesthetic; the UI exposes no knob yet.

## Clip import (v2.0)

- **Input:** MOTION → Open clip (MP4-family: `.mp4/.mov/.mkv/.avi/.m4v/.webm`
  plus GIF/WebP animation). Video opens as a disk-proxy session
  (720p proxy cached on disk, preview only): RAM holds a 120f window
  around the playhead, so scrub and trim address the whole source
  beyond 120 frames; GIF/WebP keep a virtual in-memory session (no
  transcode). Session-only — never saved into presets, batch stays
  stills-only. Dropping a
  footage file onto the window opens it as a clip (still WebP still
  opens as an image). Without the video backend the dialog explains
  the install instead of failing. **Start at (s)** is legacy-only
  (disabled while a disk session is active — a session always starts
  at 0 and you trim in place): MP4-family seeks with a fast input
  `-ss`, GIF/WebP skip frames; past the end fails with a clean
  message. If proxy generation fails, import falls back to the legacy
  in-RAM path (≤120f, 720p proxy) with the usual `capped at 120f` note.
- **Watch:** Trim spins pick the inclusive `[start, end]` range in
  absolute source frames (timecode labels show `frame · seconds` at
  the clip fps, and **In ← / Out ←** set a point at the playhead);
  ▶ Play
  loops it dithered through the live preset (seed = base + frame index,
  so grain/dust flicker per frame — that is the look), or drag the
  slider to scrub frame by frame. Preview renders in a worker thread:
  the slider follows instantly and dithered pixels land on arrival
  (latest wins, so scrubbing an ED recipe degrades to slow-motion
  instead of freezing). Cache hits paint instantly. A filmstrip under
  the slider shows up to 10 evenly spaced thumbs (raw proxy pixels,
  click to jump); the thumb nearest the canvas carries an amber frame.
  The matrix hint says what is live: stills render at t=0 (Scrub is
  authoring-only preview); with footage selected the matrix stays
  live per frame, except `motion_amount`, which is still-motion only.
  No audio in-app, ever. The canvas
  always shows the clip dithered: what you see is what the export
  renders. Phone (VFR) footage is normalized to a constant fps on
  import (rounded source rate), so the frame count always matches real
  time.
- **Export (File → Export → Clip section):** GIF (`{base}_clip.gif`),
  MP4 (`{base}_clip.mp4`, software H.264), frame ZIP
  (`{base}_frames.zip`, PNG sequence) — all dithered over the trimmed
  range at the Clip FPS shown. Pick a Track for music
  (`-c:v copy -c:a aac`, cut at the *clip* end; video never
  re-encoded); empty track = silent MP4. A shorter track leaves
  silence at the end — it never shortens the video. If the track
  fails, the silent MP4 is kept. Works with no still open (clip-only
  export); still outputs stay off in that case. The plan shows the
  track against the clip (`silence after the track ends`, `cut at the
  clip end`, `silent MP4` when the file is missing). No audio trimming/
  fades in-app. Trim ceilings: GIF/ZIP trims over 900f are refused
  before rendering; MP4 trims cap at 3600f with a note. Session export
  streams from the disk proxy (Source tier re-decodes the original
  file, byte-identical to the previous trim-source path).
- **Full length MP4 (streaming):** the 120f RAM window is only the
  preview slice of the session — tick **Full length MP4** and the export renders the whole
  clip from Start at (s) to the source end (capped at 3600f / 60s),
  decoded in 120f windows so RAM stays flat. Same pixels as a full-RAM
  render (global seeds + matrix; legacy session envelopes still apply
  underneath). Trim spins do not apply to the
  full export; GIF/ZIP always stay on the trim range.
- **MP4 size & quality:** Clip size defaults to **Proxy 720p** (fast,
  reuses the session frames); **Source ≤1920** re-decodes the trim/full
  range at native size instead of upscaling proxy pixels (same canvas
  crop, sharper input — heavy). Quality is **Balanced q8** by default,
  **Compact q5** (~0.5x bytes) or **High q10** (~1.5x, sharper grain).
  The plan rows tag each MP4 (`720p`/`source`, `q5`/`q8`/`q10`).
  GIF/ZIP stay proxy by design.
- **MP4 weight estimate:** the plan rows show `~XB` on clip MP4s (trim
  and full): animated grain/dust multiplies weight ~9x (measured 720p
  bayer4: 0.87MB quiet vs 7.6MB at grain 30 over 120f), so the estimate
  uses peak noise (preset flats + legacy session-envelope peak, kept for
  compatibility; matrix depth is not folded in) and warns past 100MB / 400MB like
  the still MP4. Rough ±2x, warnings only, never blocks.
- **Framing (no per-clip crop):** the clip cover-fits the still canvas —
  it follows IMAGE → Crop (mode/focus/zoom, `Adjust crop...`). Move the
  still crop and the clip re-frames, preview and export alike (same
  pixels, same ratio; the cache keys the recipe so no stale frame
  survives). A vertical phone clip into a 1:1 canvas crops sides, like
  any still would.
- **Hygiene:** with a disk session the info line shows the full
  source length and trim (no 120f cap); only the legacy fallback
  shows "capped at 120f". Proxy files stay cached between sessions
  (oldest pruned over the size cap); File → New
  project (or Close) drops the session clip and its preview cache.
  Exports never overwrite: a second export lands as `base_2`.
  Quick export repeats still bundles only (clip is dialog-only,
  on purpose).

## Exporting
- **File name:** base for all files (weird characters → `_`).
- **Folder:** destination; Settings default.
- **Format/Quality/DPI:** the document CANVAS dictates size; DPI only tags
  print metadata (pixels never change). The size always comes from the
  live canvas — the dialog never restores a stale size.
- **Outputs:** grouped as **Stills** (main image, 1080p thumb, vector SVG,
  black vector, social pack, print TIFF, metadata JSON, lossless),
  **Motion** (GIF/WebP/APNG/MP4) and **Print & device** (separations, RISO trap,
  SP-404 BMP). Nothing is pre-ticked — pick what you need.
  The dialog remembers your picks for next time (Quick export repeats them).
  MP4 has its own size (Canvas/1080p/720p, default 1080p) and, when it is
  the only motion output, its frames render directly at that size (a 3000px
  doc at 1080p pays 1080p pixels, and the dither stays crisp instead of
  being averaged by a downscale); the dialog
  shows a weight estimate and warns on heavy files. APNG (`{base}_anim.png`,
  v2.x #8) carries the same frames as the GIF in full color — heavier
  than WebP on dither noise, but the first frame doubles as the still
  for viewers without APNG support. If the GIF/WebP/APNG frame list can't
  fit (count or RAM budget), the dialog says so up front; the MP4 still
  exports because it streams independently. The animation
  always follows the live MOTION section. The MOTION proxy (Draft 360p /
  Draft 720p / HD 1080p / Full doc, default Draft 360p: pinta el draft
  primero y refina detrás con badge honesto) never changes the export; particle density scales
  with the canvas, so Full/doc looks as dense as the smaller previews.
  The startup pre-compiles the numba kernels in the background (silent
  warmup): the first ED/hue preview does not freeze.
- **Compresión GIF:** la sección Motion trae "GIF compression" (`off` /
  `balanced` / `social`) más "Target MB" (1–100, default 10):

  | Preset | Qué hace |
  |---|---|
  | `off` | deja los bytes legacy de Pillow intactos (ignora el objetivo) |
  | `balanced` | una pasada best-effort de gifsicle (`-O3 --lossy=80`), sin reescalar |
  | `social` | escalera hacia el objetivo: squeeze a resolución completa, pasada a 64 colores y pasada final con tope 480px de lado largo; gana la primera bajo objetivo, si no la más pequeña con aviso honesto |

  "Redes ≤10 MB" es el preset `social` con el objetivo por defecto de
  10 MB: las redes (WhatsApp, Instagram, X…) rechazan o recomprimen los
  GIF pesados, así que la escalera aprieta hasta entrar bajo 10 MB (o
  entrega el intento más pequeño y lo dice). El plan estima con una cota
  superior por preset (nunca una promesa). Sin el binario gifsicle, el
  export usa el fallback Pillow y lo anota en el diálogo y en la barra
  de estado. CLI, lote y MCP comparten los mismos presets y objetivo.
- **Stage cache (preview):** the pre-stack base is cached per content:
  touching only the end of the pile (grain, vignette, stack order)
  re-applies without re-dithering. Export always renders full.
- **Collision:** nothing is ever lost — if the name exists it suggests
  `name_2`, `name_3`… (or Overwrite if you choose).
- **Atomic writes:** a cut mid-write never leaves a corrupt file — the
  previous file stays or the new one lands complete.
- **SP-404MKII BMP:** tick "SP-404MKII BMP (128×64 1-bit)" to also write
  `{base}_sp404.bmp`: the current still as a 1-bit OLED file. Rename it
  to `startup_N` / `screen_saver_N` yourself and copy to
  `EXPORT/PROJECT/PROJECT_XX/PICTURE`
  (UTILITY > SYSTEM > Scrn Saver Type = Custom), reimport, power cycle.
- **SP-404 live framing:** "SP-404 128×64" button in IMAGE sets a Custom
  128×64 canvas (document only); the "OLED preview: ON/OFF" toggle in
  IMAGE (same as View menu) shows the 1-bit result the device will show
  (DITHER threshold tunes the cut live).
- **Spotify Canvas one-click:** "Spotify 9:16" button in IMAGE sets the
  doc to 9:16, 576×1024 + a 5s loop (Length sacred per mode) in one
  click: ratio, canvas and Length only — recipe, presets and the dialog
  untouched. Export the still/MP4 from the bundle as usual.
- **Social + Bandcamp one-clicks:** "Social 1:1" and "Bandcamp 1:1"
  buttons in IMAGE (own row just below "Spotify 9:16") set the doc to 1:1,
  1080×1080 (social square) and 1:1, 1400×1400 (Bandcamp cover
  minimum) in one click: ratio + canvas only (document-only) — recipe,
  Length, presets and the dialog untouched. Export the still from the
  bundle as usual.
- **Link W×H (chain icon, Photoshop-style):** with the link on, editing one side
  scales the other keeping the aspect — link a square canvas, type 3000
  in W and H follows (3000×3000). Ratio presets re-derive the link;
  SP-404 (128×64, non-square) unlinks it.
- **Quick export** repeats the last setup without asking. If you switch
  images, it asks again (never reuses the previous name).
- **Distro 3000 (delivering to stores):** distributors (DistroKid,
  TuneCore, Spotify) want a **3000×3000 square JPG in RGB**. The
  `DISTRO_3000` preset sets exactly that (1:1, 3000px, JPG q90); the
  export dialog shows a "Distro 3000" readiness line with honest hints
  (not square / under 3000px / upscaled from a small source / low
  quality) — hints only, nothing is blocked.
- **Print TIFF:** tick "Print TIFF (LZW)" to also write `{base}.tif`:
  full-document lossless RGB with resolution tags, for stores that take
  TIFF and for the print shop.
- **Social pack:** tick "Social pack (YT + 9:16 + 1:1)" to also write
  `{base}_social_yt` (1280×720), `{base}_social_916` (1080×1920) and
  `{base}_social_11` (1080×1080) from the same render, same format.
  All center-anchored: profile grids crop 9:16 to the centered 1:1,
  so keep the subject in the middle band.
- **Apple Motion (animated wallpaper):** presets `APPLE_MOTION` (1:1,
  4000px) and `APPLE_MOTION_TALL` (3:4, 2250×3000) render a dissolve
  loop (64 frames @24fps) whose first frame is the still — the loop
  is seamless by construction. New `3:4` canvas ratio for the tall one.
- **DPI:** resolution tags (72–600, default 300) written on JPG/PNG/TIFF,
  separations and the metadata JSON. Tags only — pixels never change.
  Distributors ignore DPI; RISO/screen print does not. The CMYK dot
  size (LPI) is computed from this DPI at export.
- **sRGB ICC:** tick "Embed sRGB ICC" to embed the sRGB profile in
  JPG/PNG/WebP/TIFF (off = byte-identical files, same bytes as without
  the flag). Off by default; the choice persists like DPI.
- **RISO trap:** tick "RISO trap (1px ink expand)" with separations to
  grow every ink area by 1px — small misregistrations overprint
  instead of showing white hairlines.
- **SVG layers (v2.x #6):** the vector SVG groups rect runs one layer
  per ink (`<g id="ink-RRGGBB">`, rects inherit the group fill) —
  toggle/extract a spot ink straight from the file, same count as the
  separation plates. Black-vector stays a single `ink-000000` layer.
- **CMYK print method:** `rosette` picks the screen assignment
  (standard / alt / single) and `LPI` the ruling in lines/inch at the
  export DPI (0 = off, legacy 8px cell). Both are recipe fields: they
  travel with the preset and the metadata.

## Batch (folders)

File → Batch folder (Ctrl+B): pick input/output, Jobs 1-8
(1 = safe sequential, more = multiprocessing), format and outputs per
operation. With `Drop=Batch` on, dropping a folder asks directly
whether to process it.
Tick "Bundle as ZIP" to also write `<output>_bundle.zip` with every
file of the run next to the folder (stdlib zip, offline).

**Watch folder:** File → Watch folder… picks a folder to watch, an
output and a fixed preset. New/changed files process automatically
(only those; 3s settle delay). Uncheck the menu entry to stop.

## Command line (no UI)

Same engine, no window — for labels batching many singles:

```
TRAKKART.exe --cli --list-presets
TRAKKART.exe --cli --preset SLIME_FS --in cover.png --out out\
TRAKKART.exe --cli --preset SLIME_FS --in covers\ --out out\
```

`--out` is always a folder. Same bundle as Batch (image + thumb +
metadata, SVG/GIF per preset). MP4/WebP/separations stay dialog-only.
Exit 0 = done, 1 = some file failed, 2 = usage error.

**MCP stdio server** (v2.x #9, automation/agents): newline-delimited
JSON-RPC 2.0 over stdin/stdout — same headless surface, no new logic:

```
echo {"jsonrpc":"2.0","id":1,"method":"tools/list"} | TRAKKART.exe --mcp
```

Tools: `list_presets`, `render` (one image + preset → CLI bundle),
`estimate` (bundle filenames + byte plan). No sockets, no network,
never Qt (full spec: `docs/MCP_SPEC.md`).

## Presets & Settings

- **Presets:** the combo saves the current recipe (Save…), Export/Import
  shares `.json` offline. **Packs:** File → Export/Import pack shares
  the whole library (all presets + the palette library) as one `.zip`
  — sell or share a look pack. Import never overwrites: existing names
  are skipped and reported.
- **File → Settings (Ctrl+,):** default output folder, format/
  quality/size and default outputs, jobs, Drop=Batch, startup
  viewport, recent recipes and data folder.
- **Backup:** in Settings, Export…/Import… save or restore the whole
  config `.json`.
- **Session:** by default it reopens your last image and preset on launch
  (disable in Settings). Every 60s the open document autosaves to
  `recovery.trakk` (silent, atomic); a clean close deletes it, so if it
  exists at startup the last session crashed and TRAKKART offers to
  recover it.
- **Project (.trakk):** File → Save/Open project stores the image +
  full recipe (matrix travels in the preset) + legacy session envelopes
  (compatibility) + morph-chain + clip reference in one offline
  `.trakk` bundle. A missing clip/morph file loads the rest with an
  honest note instead of an error.

## Color confidence (daltonism + contrast + Lospec)

- **Daltonism preview:** View → Daltonism preview → Off/Protan/Deutan/
  Tritan. Display-only simulation (like the safe-area guides and the
  SP-404 OLED preview): document pixels are never touched. Check your
  cover the way red-, green- and blue-blind listeners see it before
  you ship.
- **Contrast hints:** the COLOR swatch strip reports WCAG contrast
  between neighboring inks (✓ ok, ⚠ low <3:1, BW-collapse when two
  inks print as one gray). Low-contrast ramps (SLIME included) are an
  aesthetic — the hint is honest information, not a block.
- **Lospec offline import:** COLOR → Import reads local palette files
  only (no network): `.json` / `.gpl` (GIMP) / `.hex` / `.txt` (one
  `#RRGGBB` per line) / `.pal` (JASC-PAL). Over 16 colors truncate to
  the first 16 (engine cap, deterministic). 21 dither-friendly ramps
  ship in `palettes/` (dark → light), ready to load.

## Acceleration & video (included)

The `.exe` ships everything: numba acceleration (10-50x on large Floyd)
and MP4. Nothing to install, nothing to pick.

- Running from source: `pip install -r requirements.txt` already
  includes acceleration + video.
- In the `.exe`, the Extras group is informational only: everything ships
  inside.

## Editing the image

- **Undo/Redo:** Edit → Undo (Ctrl+Z) / Redo (Ctrl+Y), 20 levels.
  Recipe (slider) changes have their own light stack: Edit → Undo/Redo
  recipe change (Ctrl+Shift+Z / Ctrl+Shift+Y). A slider drag is one step.
- **Compare:** hold Space or *Hold to compare* to see the ORIGINAL.
- **Zoom:** Ctrl+= / Ctrl+- / Ctrl+0 (fit) / Ctrl+1 (100%). The canvas
  fits to the available area by default; wheel zooms at the cursor and
  dragging pans when the image is larger than the view. The zoom badge in
  the preview title row is clickable: Fit <-> 100%. 100% renders the
  full preview on demand (document size when the source has enough detail;
  async when the preset is heavy), so you see real pixels instead of an
  upscaled proxy.
- **Canvas size:** the Document panel shows W×H and the megapixels. Above
  36 MP the label turns amber (`⚠ 64 MP`): a soft warning about render time
  and RAM, never a block. Tiny sources (64px or less) keep hard edges in
  stretch/blur instead of blending into mush.

## Main shortcuts

| Action | Shortcut |
|---|---|
| Open / Export / Quick export | Ctrl+O / Ctrl+Shift+S / Ctrl+S |
| Batch | Ctrl+B |
| Undo / Redo | Ctrl+Z / Ctrl+Y |
| Undo / Redo recipe | Ctrl+Shift+Z / Ctrl+Shift+Y |
| Surprise me | Ctrl+R |
| Copy result / Paste | Ctrl+C / Ctrl+V |
| Refresh / Previous-next method | F5 / Alt+Left / Alt+Right |
| Play / pause motion | P (editable) |
| Manual | F1 |

Full list: Help → Keyboard shortcuts.

**Teclado en el canvas:** la insignia de zoom (Fit/%) se opera con
Enter/Espacio; el canvas tiene foco y responde a `+`/`-` (zoom),
`0` (fit) y flechas (pan); cada slider responde a flechas y vuelve
a su valor con Inicio (Home); doble-click también restaura. Todas
las etiquetas están vinculadas a su control (lector de pantalla
anuncia nombre + ayuda); el estado y los errores exponen descripción
accesible. Todos los botones solo-símbolo (◀ ▶ ▲ ▼ 🎲 🔀 🔓/🔒 X)
anuncian su acción y el orden de tabulación de la fila de método está
pineado (anterior → método → siguiente → Motores…); zoom HiDPI
verificado sin código (respaldo DPR en `pil_to_pixmap` + auto-escala
de widgets de Qt6).

**Movimiento reducido:** con `TRAKKART_REDUCED_MOTION=1` el debounce
del preview pasa a 700ms y los timers de video/resize a 500ms;
además Animate arranca en pausa (primer frame) hasta que pulses
play — WCAG 2.2.2 (pausar/detener).

**Fotosensible:** los modos phase/hue/both/mix a ≥30fps pueden pasar
de 3 flashes/s (WCAG 2.3.1): el panel MOTION muestra una línea de
aviso honesta. Solo informa, nunca limita la exportación.

**Vacio y errores:** sin imagen hay un boton `Open image… (Ctrl+O)`;
ante un fallo del preview aparece `Retry preview (F5)` junto al
canvas (foco automatico).

**Custom shortcuts:** open Help → Keyboard shortcuts, click any
shortcut cell and press the new keys (Esc cancels, Del clears).
Conflicts are refused with a message naming the other action;
*Reset defaults* restores everything. Bindings live in
`shortcuts.json` next to the other portable data, so they travel
with your `data` folder.

## Privacy & data

- Zero network: TRAKKART makes no connections (unless you drop an
  image URL, at your own request).
- Zero tracking: no telemetry, no accounts.
- Where everything is: Help → Show logs folder (prefs, database,
  `trakkart.log`). Your presets and palettes live in `data/presets` and
  `data/palettes`: copy the data folder and they travel with you to another
  machine. Deleting that folder factory-resets the app.

## Common issues

- **App won't open an image:** unsupported format (use PNG/JPG/WebP/
  BMP) or giant image (8000px limit / see the exact message).
- **It's slow:** switch to the Still viewport or lower the CANVAS size.
- **MP4 disabled (source runs only):** `pip install -r requirements.txt` then restart.
- **Something broke:** every failure writes a numbered report
  (`[E0007]`: what you did + full technical detail) to `trakkart.log`,
  and the app shows a plain-language hint plus that code instead of
  the raw error. Each report carries an environment block (`platform`,
  `python`, `frozen`, `numba` present/missing, `cpus`), so a bug can
  be diagnosed without follow-up questions; a native crash also leaves
  a `faulthandler` traceback (enabled at every startup: GUI, `--cli`,
  `--mcp`). Help → *Copy last error report* copies the whole
  report — paste it when reporting the bug (Help → *Show logs folder*
  reveals the file; Help → *About* shows the exact version).
