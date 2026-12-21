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

<!-- impeccable:design-map -->
Name: TRAKKART
Colors: primary: amber #F5A623; neutral: bg #151617; primary: amber-deep #D8901D; primary: amber-hot #FFB52E; primary: ink-on-amber #161617; neutral: border #45474A; neutral: canvas-black #000000 (+9 more in the sidecar)
Fonts: Inter (display, title, body, label)
Spacing: xs 4px, sm 8px, md 12px, lg 24px
Radius: tick 3px, track 4px, control 6px, hero 8px, thumb 9px
North Star: "The Amber Console"
Rules:
- The Single Source Rule. Every color token lives in
- The One Amber Rule. Amber marks live, changed, or warning —
- The Tracked-Out Labels Rule. Labels and titles always carry
- The Flat-By-Default Rule. Surfaces are flat at rest and stay
Don't:
- Don't add a light theme or a second accent — the world is
- Don't use shadows, gradients, or glows for depth; climb
- Don't use red (or any new hue) for errors — report in
- Don't invent a logo, typeface, or mascot — none is a brand
- Don't restyle native-feeling density away: 12px controls,
Do:
- Do put every new color token in `app/ui/theme.qss` — the
- Do keep amber for live, changed, or warning states only.
- Do give every control a visible 2px amber focus ring.
- Do letterspace labels and titles (1–2px); keep body tight.
- Do make state changes instant; Qt QSS has no transitions
Map: app/ui/theme.qss
Map: tools/audit/audit_contrast.py
Full: .impeccable/design-full.md (read a section when you need its detail)
