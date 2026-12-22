# Product

<!-- impeccable:product-schema 1 -->

## Platform

desktop

> Schema note: this record uses `desktop` because TRAKKART is a 64-bit
> Windows desktop app (PySide6). The schema's closed list
> (web/ios/android/adaptive) has no desktop value yet; product truth
> takes precedence over the form.

## Users

1. **Beatmakers (primary).** Independent artists/labels preparing a
   release: cover still + social pack + Spotify Canvas + MP4 loop, in
   one sitting, without hiring a designer.
2. **Cover designers (secondary).** Commissioned work: fine dither
   control, palette craft, CMYK/RISO, TIFF and print-shop outputs.
3. **Glitch/dither hobbyists (tertiary).** Aesthetic exploration and
   animated loops with no release behind them.

## Product Purpose

TRAKKART is an offline cover-art generator built on deterministic
dithering. It exists so a beatmaker can go from a source image to a
release-ready bundle — still, social sizes, distributor square,
Spotify Canvas, motion loop — locally, in one session. Success is a
cover that ships, not just one that looks good.

## Positioning

An all-in-one local studio: image + animation + clip footage + audio
track + batch folders + headless CLI + MCP server, in a single
portable app with nothing to install. A neighboring tool can copy one
dither engine; it cannot truthfully copy the whole release pipeline
running offline on the user's machine.

## Operating Context

- 64-bit Windows 10/11, no internet, no Python install, no accounts.
- Core workflow: open image → pick one of 42 methods (41 engines + `none`) →
  shape palette (SOURCE/depth/dice/locks) → optional MOTION →
  export the bundle from one dialog (or repeat it with Quick export).
- Release rituals are first-class: social pack (YT + 9:16 + 1:1),
  distributor 3000px square, Spotify 9:16 one-click with 5s loop,
  SP-404 128×64 OLED BMP, print TIFF and separations with RISO trap.
- Power workflows: Batch folders, Watch folder, CLI (`--cli`),
  MCP stdio server for agents, `.trakk` project bundles, preset
  packs (`.zip`) to sell or share a look.

## Capabilities and Constraints

- 41 deterministic dithering engines plus the `none` passthrough
  (ED/ordered/Bayer/rosette/
  ascii/motif/CRT/dissolve/morph/liquids…); same seed = same pixels.
- Outputs: stills (JPG/PNG/WebP), 1080p thumb, SVG (+black vector),
  GIF/WebP/APNG/MP4 (software H.264, bundled), print TIFF,
  separations, metadata JSON, project `.trakk`.
- Clip footage: MP4-family/GIF/WebP, ≤120 frames, 720p proxy,
  session-only (never stored in presets); MP4 size/quality tiers.
- Free of charge; offline-only; no telemetry; no user data leaves
  the machine (a dropped image URL is fetched only on request).
- Distributor: installer `.exe` + portable `.exe`; unsigned builds
  trip Windows SmartScreen (`More info → Run anyway`).
- Terminology used across the product: a **still** is one static
  dithered image; **MOTION** is the procedural loop section;
  a **recipe** is the full current settings state; a **bundle** is
  one export run's file set; the **Viewport** preview modes are
  Full / Live / Still.
- Undecided product facts: none material open at record time.

## Brand Commitments

- Name: TRAKKART. Voice: honest, never blocking — badges, hints and
  warnings inform (low-contrast ramps, MP4 weight estimates,
  photosensitivity line) but the app never refuses an export.
- No logo, palette, typeface or mascot is a binding commitment yet;
  do not invent one in future work.

## Evidence on Hand

- `MANUAL.md` (Spanish) + `MANUAL_EN.md` (English): full user manual.
- `QA.md`: acceptance checklist, incl. accessibility section.
- In-app proof of determinism: same seed replays (export dialog),
  `tests/reference_hashes.json` pins byte-identical output.
- No testimonials, customers, press or benchmarks exist — future
  work must not fabricate them.

## Product Principles

1. **Local-first.** Nothing leaves the machine; the app works
   identically offline on first launch.
2. **Deterministic.** Same inputs and seed, same pixels — every
   export replays, every bug report carries its environment block.
3. **Release-ready over pretty.** Each output must ship somewhere:
   a feed, a store, a device screen, a print shop.
4. **Honest, never blocking.** Warn plainly (contrast, weight,
   flashes, stale previews), then let the user decide.
5. **Portable simplicity.** One folder of data travels with the
   user; deleting it factory-resets the app.

## Accessibility & Inclusion

WCAG 2.1 AA as the product requirement: full keyboard operation
(shortcuts dialog included), accessible names on every control,
honest status/error reporting, `TRAKKART_REDUCED_MOTION=1` pause
mode, and photosensitivity warnings on phase/hue/both/mix modes at
≥30 fps.
