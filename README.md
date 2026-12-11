# TRAKKART

Part of the ShardBeats **TRAKK SUITE** — see the full suite at
[shardbeats/shardbeats](https://github.com/shardbeats/shardbeats):
`Idea → Production → Artwork → Video → Promo`.
TRAKKART covers **Artwork** (pairs with
[TRAKKOUT](https://github.com/shardbeats/TRAKKOUT) for Video).

Offline cover-art studio: turn any image
into dithered artwork for singles, posters, merch and socials. 100% local —
nothing is uploaded, nothing is tracked.

![Main window](docs/screenshots/main-window.png)

## What it does

- **38 dither methods** — ordered (Bayer, blue-noise, halftone, …), error
  diffusion, Hilbert, CMYK, ASCII, edges, motif builder.
- **Canvas-first** — ratio presets or free Custom W×H with
  cover / contain / stretch / blur framing.
- **Color** — TRAKK palettes (BW / SLIME / VAPOR / EMBER), palette library,
  auto-extract from source, duotone / posterize / split-tone.
- **FX + datamosh + particles** — reorderable effect stack, 10 mosh flavors
  (incl. codec-style bleed/hold/tear), particle morph chain with per-leg
  repeat and seamless loop.
- **MOTION panel** — still-image preview with fit / zoom / pan + hold-to-compare,
  video preview (Draft 360p / Draft 720p / HD 1080p / Full doc, default Draft 360p con draft-first).
- **Export bundle** — main image at canvas size + optional 1080p thumb,
  vector SVG, animated GIF (off / balanced / social ≤10 MB presets) / WebP, MP4,
  `metadata.json`, ink separations,
  SP-404MKII BMP (128×64 1-bit still for the Roland OLED).

![Dither controls](docs/screenshots/dither-panel.png)
![Export dialog](docs/screenshots/export-dialog.png)
![Animated preview](docs/screenshots/anim-preview.gif)

Captured from the real app (SLIME_FS preset on a generated synthwave cover).
Regenerate with `python tools/capture_readme_shots.py` (isolated data dir,
neutral `out/` folder, no personal paths).

## Requirements

- 64-bit Windows 10/11. No internet, no Python install.
- The `.exe` ships everything: acceleration (numba) + MP4 (FFmpeg)
  + GIF compression (gifsicle).

## Download

Grab the latest release from
[Releases](https://github.com/shardbeats/TRAKKART/releases):

- **Installer** — `TRAKKART-Setup-<version>.exe` (Start menu shortcut).
- **Portable** — `TRAKKART-portable-<version>.zip` (unzip anywhere, run
  `TRAKKART.exe`).

Verify integrity with the published SHA-256 checksums before running.

## Installation

1. **Installer:** run `TRAKKART-Setup-<version>.exe` and follow the wizard.
2. **Portable:** unzip `TRAKKART-portable-<version>.zip` and run
   `TRAKKART.exe`. Your presets/palettes travel with the `data/` folder.
3. **First launch:** Windows SmartScreen may warn on an unsigned build —
   *More info → Run anyway*. See `installer/SIGNING.md` for the unsigned-release notes.

## Quick start

1. **Open an image** — File → Open (Ctrl+O), drag it onto the window,
   or paste (Ctrl+V).
2. **Pick a method** — the ◀ ▶ buttons cycle through the 38 methods.
3. **Adjust color** — SOURCE extracts the palette, Depth limits tones,
   🎲 reshuffles (🔒 locks keep the good inks).
4. **Animate (optional)** — MOTION previews (one source at a time); GIF exports at
   document size, MP4 defaults to 1080p.
5. **Export** — Export… (Ctrl+Shift+S) or Quick export (Ctrl+S).

Full guide: [`MANUAL.md`](MANUAL.md) (also bundled — Help → User manual, F1).

## Privacy

Zero network (unless you drop an image URL yourself), zero telemetry,
zero accounts. Everything lives in the app's data folder
(Help → Show logs folder). Deleting it factory-resets the app.

## Suite

Part of [TRAKK SUITE](https://github.com/shardbeats/shardbeats) — simple, lightweight,
offline-first tools for beatmakers. No accounts, no mandatory cloud.

## License

- **TRAKKART source code:** GPL-3.0-only — see [`LICENSE`](LICENSE) and
  [`LICENSING.md`](LICENSING.md). Versions up to and including v1.7.0
  remain under their original MIT terms (not retroactive).
- **Bundled FFmpeg binary:** GPLv3 — ships with `licenses/GPL-3.0.txt`,
  `licenses/LGPL-3.0.txt` (Qt) and a generated `FFMPEG-BUILD-INFO.txt`.
  Source offer in every release notes. Details in
  [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).
- **Bundled gifsicle binary:** GPL-2.0-only — ships with
  `licenses/GPL-2.0.txt` and a generated `GIFSICLE-BUILD-INFO.txt`.
  Runs as a separate process only; source offer in every release notes.
  Details in [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).
- **Brand:** `ShardBeats™`, `TRAKK™`, `TRAKKART™`, the icon and bundled
  preset/palette names are trademarks, not covered by the code license —
  see [`NOTICE.md`](NOTICE.md) and [`TRADEMARK.md`](TRADEMARK.md).

## For developers

```bat
start.bat
run.bat
.venv\Scripts\python -m pytest tests -q -n auto -m "not slow"
```

Architecture, layout and quality gates: [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).
