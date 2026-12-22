---
name: TRAKKART
description: Dither / halftone studio — offline cover-art lab in one dark console.
colors:
  amber: "#F5A623"
  amber-hot: "#FFB52E"
  amber-deep: "#D8901D"
  ink-on-amber: "#161617"
  bg: "#151617"
  panel-deep: "#1A1B1D"
  panel: "#1C1D1F"
  panel-raised: "#202124"
  panel-selected: "#232528"
  panel-active: "#2A2C30"
  track-warm: "#5A451F"
  border: "#45474A"
  border-quiet: "#2C2E31"
  border-checked: "#3A3C40"
  text: "#E5E5E5"
  text-soft: "#C9CBCE"
  text-mute: "#B8BBC0"
  text-dim: "#92959A"
  text-disabled: "#6B6E73"
  canvas-black: "#000000"
typography:
  display:
    fontFamily: "Inter, Segoe UI, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    letterSpacing: "2px"
  title:
    fontFamily: "Inter, Segoe UI, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    letterSpacing: "1px"
  body:
    fontFamily: "Inter, Segoe UI, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
  label:
    fontFamily: "Inter, Segoe UI, system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 700
rounded:
  tick: "3px"
  track: "4px"
  control: "6px"
  hero: "8px"
  thumb: "9px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "24px"
components:
  button:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  button-hover:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.amber}"
  button-pressed:
    backgroundColor: "{colors.amber}"
    textColor: "{colors.ink-on-amber}"
  button-checked:
    backgroundColor: "{colors.panel-active}"
    textColor: "{colors.amber}"
  button-disabled:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.text-disabled}"
  button-hero:
    backgroundColor: "{colors.amber}"
    textColor: "{colors.ink-on-amber}"
    rounded: "{rounded.hero}"
    padding: "12px 24px"
  button-hero-hover:
    backgroundColor: "{colors.amber-hot}"
    textColor: "{colors.ink-on-amber}"
  button-accordion:
    backgroundColor: "{colors.panel-deep}"
    textColor: "{colors.text-soft}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  button-accordion-checked:
    backgroundColor: "{colors.panel-selected}"
    textColor: "{colors.amber}"
  input:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "6px 10px"
  input-focus:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.text}"
  nav-section:
    backgroundColor: "{colors.panel-deep}"
    textColor: "{colors.text-soft}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
  nav-section-selected:
    backgroundColor: "{colors.panel-selected}"
    textColor: "{colors.amber}"
---

# Design System: TRAKKART

## Overview

**Creative North Star: "The Amber Console"**

TRAKKART looks like a studio console left on overnight: near-black
panels, one amber lamp, every control within reach. It is a precise
night workshop — dense but scannable, labels that announce their
values, zero chrome. The canvas always leads; the interface steps
aside and holds the tools.

There is a single static dark world (no theme switching). Depth never
comes from shadows; it comes from tonal steps up the panel ramp.
Amber is rare on purpose: it marks what is live, what changed, and
what warns — never decoration.

**Key Characteristics:**
- One dark console, one amber accent, flat tonal surfaces.
- Tactile and instant: hover borders, pressed fills, no transitions.
- Letterspaced labels over quiet panels; values glow amber.
- Honest chrome: warnings inform in amber, errors never shout red.

## Colors

A single amber lamp over a warm-black darkroom; neutrals climb a
quiet tonal ramp from background to active surface.

### Primary
- **Safety Amber** (#F5A623): the only accent. Interactive states,
  live values (`valueLabel`), slider handles, checked toggles,
  warnings, progress chunks, the hero export button. Its rarity is
  the point.
- **Amber Hot** (#FFB52E): hover lifts and the 2px focus ring —
  brighter than the base so arrival reads instantly.
- **Amber Deep** (#D8901D): pressed hero button; the lamp dimmed
  under the finger.
- **Ink on Amber** (#161617): text and icons sitting on amber
  fills; near-black so amber text pairs stay legible.

### Neutral
- **Darkroom** (#151617): application background; the room itself.
- **Panel Deep** (#1A1B1D): accordions, settings nav; one step up.
- **Panel** (#1C1D1F): group boxes, status bar, scrollbars.
- **Panel Raised** (#202124): buttons, inputs, menus, slider
  grooves, tooltips at rest.
- **Panel Selected** (#232528): checked accordion, list hover,
  selected nav row, checked accordion body.
- **Panel Active** (#2A2C30): checked toggles, selected menu
  items, disabled hero button.
- **Track Warm** (#5A451F): played portion of a slider; amber
  drowned to a brown so the handle keeps the spotlight.
- **Canvas Black** (#000000): the preview well behind the image.
- **Text** (#E5E5E5): primary text on all dark surfaces.
- **Text Soft** (#C9CBCE): accordion and nav rows at rest.
- **Text Mute** (#B8BBC0): section headers above slider groups.
- **Text Dim** (#92959A): subtitles, hints, status bar — speaks
  only when asked.
- **Text Disabled** (#6B6E73): off controls; present but asleep.
- **Border** (#45474A): default control outlines, separators.
- **Border Quiet** (#2C2E31): accordion edges, section rules,
  disabled borders — structure without noise.
- **Border Checked** (#3A3C40): checked accordion frame.

### Named Rules
**The Single Source Rule.** Every color token lives in
`app/ui/theme.qss`; tests fail otherwise (`test_theme.py`,
`tools/audit_contrast.py`, QA checklist). No hex anywhere else.
**The One Amber Rule.** Amber marks live, changed, or warning —
≤10% of any screen. There is no destructive red in the system;
errors report in plain words, never in a louder color.

## Typography

**Display Font:** Inter (with Segoe UI, system-ui fallback — Segoe
UI is the Windows reality)
**Body Font:** Inter (same stack)
**Label/Mono Font:** none distinct; labels are the same stack, bold
and letterspaced.

**Character:** One workhorse stack in three postures: the wordmark
shouts once at the top, labels whisper in tracked-out caps, and the
body stays quiet at 13px so the canvas keeps the eye.

### Hierarchy
- **Display** (700, 20px, 2px tracking): the TRAKKART wordmark and
  its `DITHER / HALFTONE STUDIO` tagline sit in the header.
- **Title** (700, 12px, 1px tracking): section headers and page
  buttons; uppercase posture, muted or soft color.
- **Body** (400, 13px): running text, status bar, tooltips, menus.
- **Label** (700, 12px, 1px tracking): slider/control labels and
  glowing amber `valueLabel` readouts next to them.
- **Hero Label** (700, 15px, 2px tracking): the EXPORT button text
  on amber — the loudest voice, used once per dialog.

### Named Rules
**The Tracked-Out Labels Rule.** Labels and titles always carry
1–2px letter-spacing; body text never does. Tracking is hierarchy,
not decoration.

## Layout

A fixed console grid: header wordmark row on top, accordion pages
left (IMAGE / DITHER / COLOR / FX / …), canvas center, results and
bars right or below. Root margins are 12px with 8px gaps; sections
breathe through 8px paddings and hairline rules, not boxes in
boxes. The canvas fits available space and zooms at the cursor;
pan takes over when the image overflows. Dialogs (Export,
Settings, Motors grid) reuse the same spacing and control scale so
a dialog feels like the console folded up, not a new app.

## Elevation & Depth

Flat by construction. There are no shadows anywhere; depth is the
tonal ramp from `#151617` up to `#2A2C30`, plus 1px borders that
step from `#2C2E31` to `#45474A` where an edge must read. State
— not height — carries meaning: hover warms a border amber,
checked fills a toggle, selected rows take the left amber bar.
Keyboard focus is a 2px `#FFB52E` ring on every control, never a
glow or lift.

### Named Rules
**The Flat-By-Default Rule.** Surfaces are flat at rest and stay
flat. Nothing floats, nothing casts; arrival is a border or a
fill, never a shadow.

## Shapes

Quiet rectangles with small, confident corners: 6px on buttons,
inputs, group boxes and lists; 8px on the hero export button and
the preview frame; full circles only where a thumb must read as a
grip (18px slider handles, radio dots). Checkbox ticks and
progress chunks take 3px; slider grooves and scrollbar thumbs 4px.
Borders are 1px hairlines, except the 3px left amber bar that
marks a checked accordion or a selected nav row, and the 2px focus
ring.

## Components

### Buttons
Tactile and direct: 6px radius, 8×12px padding, bold 12px labels.
- **Shape:** softly squared (6px); hero goes 8px.
- **Primary:** raised panel fill, light text, hairline border.
- **Hover / Focus:** border and text turn amber; focus adds the
  2px hot ring. Instant — Qt QSS has no transitions by design, so
  the dither canvas never smears.
- **Pressed:** full amber fill with near-black text.
- **Checked toggles:** active-panel fill, amber border and text —
  state you can read across the room.
- **Disabled:** panel fill, dim text; no amber anywhere near it.

### Hero Export Button
The one loud control: amber fill, near-black 15px tracked-out
label, 8px corners, 12×24px padding. Hover brightens to hot
amber; pressed deepens. Disabled it goes fully quiet.

### Accordion Pages
Left-aligned section buttons (`#accordion`): deep-panel fill,
quiet border, soft text. Hover warms to amber; checked takes a
selected fill with the 3px left amber bar. The page body below is
unboxed — sections divided by hairline rules, not cards.

### Inputs / Fields
Raised fill, 6px corners, 6×10px padding, light text; hover and
focus warm the border amber (focus: 2px hot ring). Dropdown lists
and spin-button hovers follow the same amber arrival. Disabled
inputs sink to panel fill with dim text.

### Sliders
The signature control: dark groove with a warm brown played
portion, one amber disc thumb. Hover brightens the disc; focus
rings it. Disabled thumbs go dim gray. Next to every slider, its
value glows amber in bold 12px.

### Checks & Radios
18px boxes (3px corners) and dots (full circle); unchecked is a
hairline outline on raised fill, checked is solid amber. Hover
warms the label text amber. Disabled states go dim and stay
unreadable-proof.

### Menus
Raised panels, generous 30px right padding for shortcuts,
separators as 1px hairlines. Selected rows go active-panel with
amber text; the menu bar itself stays background-flat.

### Settings Nav
Quiet list, navigation posture: rows padded 8×12px with a
transparent 3px left edge; selected takes the amber bar and amber
text on a selected fill. The accordion's sibling, not its twin.

### Preview Canvas (signature)
A black well (`#000000`) with a quiet 1px frame and 8px corners
that says "image lives here". Drag-hover swaps the frame to 2px
amber and lifts the well to panel fill — the whole app's promise
in one border change: drop it, we dither it.

## Do's and Don'ts

### Do:
- **Do** put every new color token in `app/ui/theme.qss` — the
  contrast audit and theme tests enforce it.
- **Do** keep amber for live, changed, or warning states only.
- **Do** give every control a visible 2px amber focus ring.
- **Do** letterspace labels and titles (1–2px); keep body tight.
- **Do** make state changes instant; Qt QSS has no transitions
  and the canvas must stay crisp.

### Don't:
- **Don't** add a light theme or a second accent — the world is
  one dark console, one amber lamp.
- **Don't** use shadows, gradients, or glows for depth; climb
  the tonal ramp instead.
- **Don't** use red (or any new hue) for errors — report in
  words, in existing text colors.
- **Don't** invent a logo, typeface, or mascot — none is a brand
  commitment (PRODUCT.md).
- **Don't** restyle native-feeling density away: 12px controls,
  8px gaps, 12px margins are the console's rhythm.
