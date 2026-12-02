# Spotify Canvas one-click — short design (opción B aprobada)

## Intent
Un clic deja el documento Y el loop listos para Spotify Canvas, igual
que `SP-404 128×64` deja lista la OLED. Sin recordar números.

## Why
Canvas rechaza lo inexacto ("wrong ratio") y lee literal su regla
720–1080px de alto (1080×1920 falla, 576×1024 sube). El fallo típico no
es el tamaño sino el loop fuera de 3–8s. Por eso B (canvas + video),
no solo geometría.

## Goals / non-goals
- Goals: botón en Document junto al de SP-404; fija ratio 9:16 +
  export_size 1024 (doc 576×1024, el tamaño que sube bien); deja el
  MOTION en una spec válida 3–8s; no toca la receta (método/paleta).
- Non-goals: no exporta nada, no pre-marca MP4 (el diálogo manda);
  no cambia defaults ni presets existentes.

## Constraints
- Offline, sin deps nuevas; mismo patrón que `_apply_sp404_canvas`
  (spins → path normal W/H, document-only).
- Pines: test de botón (ratio + size + spec 3–8s) sin Qt pesado donde
  se pueda; nada a `requirements.txt`.

## Approaches
- A (solo geometría): ratio + size. Descartada por el dueño: deja fuera
  el loop, que es el fallo típico.
- B (canvas + video) — ELEGIDA: además resuelve spec 3–8s con la
  maquinaria de Length sagrado (dissolve/morph: Hold; resto:
  n = Length × FPS, clamp a topes).
- C (todo incluido + MP4 pre-marcado): invade el diálogo; no.

## Design (B)
- `app/ui/panels/document.py`: `btn_spotify_canvas` ("Spotify 9:16") +
  `_apply_spotify_canvas(win)`: ratio 9:16 + export_size 1024 vía el
  path normal (spins/refresh), espejo de `_apply_sp404_canvas`.
- Spec 3–8s: reutilizar el solver de Length (mid-window ~5s); si el modo
  actual no llega (p. ej. frames fijos cortos), ajustar Frames/FPS
  mínimos sin cambiar el modo.
- Tooltip honesto con los números (576×1024 · 3–8s · MP4 Canvas hace
  snap exacto). QA: línea en sección Spotify + MANUAL row.
- Builder decide: valor exacto del target de Length dentro de 3–8s y
  si el botón vive arriba o debajo del de SP-404.

## Calls del dueño
- Opción B. Resto, criterio del builder.
