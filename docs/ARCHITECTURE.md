# ARCHITECTURE — TRAKKART

Monolito modular de escritorio (PySide6). No hay microservicios, ni
backend web, ni contenedor de inyección de dependencias: las capas se
respetan por convención y la composición es explícita en dos puntos.

## Layers (as they exist today)

| Layer | Where | Owns |
|---|---|---|
| Presentation | `app/ui/` (+ `app/ui/theme.qss`) | Ventanas, diálogos, panels, controllers/flows de UI, workers de preview/export, conversión Qt (`qt_image.py`). |
| Application services | `app/services/` | Orquestación testeable sin Qt: `render_service.py` (preview/full + cachés), `export_service.py` (render + escritores + historial), `image_io.py` (carga fs/clipboard/web/dnd). |
| Core / domain engines | `app/*.py` (plano, por sistema) | Pipeline y motores puros (Pillow/numpy/numba, sin Qt): `pipeline.py`, `render_params.py`, presets (`presets.py`, `preset_schema.py`, `preset_store.py`, `preset_model.py`), dither/color (`dither.py`, `color.py`, `cmyk.py`, `riso.py`, …), FX (`fx*.py`, `glitch.py`, `mosh.py`, `grade.py`, `adjust.py`), líquidos (`liquid_*.py`, `liquids.py`), animación/vídeo (`gif.py`, `gif_compress.py`, `clip*.py`, `video_io.py`, `anim/`), export (`exporter.py`, `export_writers.py`, `export_prefs.py`). |
| Platform / infrastructure | `app/*.py` transversales | `paths.py` (data dir), `log.py` (logging rotativo), `safety.py` (guardas anti-bomb), `accelerate.py` (numba), `gpu.py`/`gpu_shaders.py` (aceleración opcional), `headless.py`, `cli.py`, `mcp.py` (entry adapters sin Qt/red). |

Dependency direction: `ui → services → core`. Core never imports
`app.ui` (single known exception: lazy cache-clear imports inside
`render_service.clear_preview_caches` — keep them lazy and rare).
Services never import Qt. Pure engines stay pure: that is what makes
them unit-testable and byte-pinnable by reference hashes.

## Composition root & DI-lite

- `main.py` is the composition root: it picks exactly one entry —
  `--mcp` (stdio JSON-RPC, no Qt, no network), `--cli` (headless,
  never imports Qt), or GUI (`QApplication` + `MainWindow`).
- `app/ui/window_assembly.py` composes the main window's parts;
  `app/ui/main_window.py` receives its collaborators (paths to
  out/db/prefs) by constructor injection
  (`MainWindow(out_dir=…, db_path=…, prefs_path=…)`), which is how
  tests build isolated windows (`tests/conftest.py`).
- **DI is constructor injection only. No DI framework/container** —
  adding one would be a new dependency and buys nothing at this size.
- Stateless pure functions are the norm for engines; module-level
  state is allowed only for caches with an explicit `clear_*` hook
  for tests (see `PreviewCache` in `render_service.py`).
- New services that need collaborators (paths, writers, subprocess
  runners) take them as constructor arguments with production
  defaults wired at the composition root. Tests inject tmp paths or
  fakes through the same constructor.

## Where new features go

1. Engine: one new module (or function) in the core group it belongs
   to, pure and deterministic where the feature is visual (seeded).
2. Wiring: additive preset field(s) only — never rename existing
   keys; register in `preset_schema.py` and the render kwargs path.
3. FX integration: slot in `pipeline`/`fx_dispatch`/`fx_stack` as
   applicable; identity at amount/flag off (`amount <= 0` → unchanged
   bytes) unless the feature is explicitly not amount-gated.
4. UI: panel controls in `app/ui/panels/`, bound via
   `app/ui/params_bindings.py`; widget choice (slider vs spin) follows
   `docs/QA.md`/design rules — discrete/exact values stay spins.
5. Service: anything IO/subprocess/timing-heavy goes to
   `app/services/`, never into a panel or engine.
6. Tests + manuals: engine pins (`tests/reference_hashes.json` only
   when bytes intentionally change, with human-reviewed BLESS), UI
   tests offscreen, recipes in `MANUAL.md`/`MANUAL_EN.md`.

## Explicit non-goals

- No folder migration of the flat core into `domain/`-style packages:
  imports, tests and the hash gate assume the current layout, and the
  layering above already gives the same separation.
- No web frontend, no Playwright target (desktop Qt app; the
  automated-UI equivalent is pytest-qt offscreen + pytest-bdd —
  see `docs/QA.md`). If a public website is ever added, it is a separate
  feature with its own audit (see `docs/SECURITY.md`).
- No GPU requirement: numba/GPU paths always keep a numpy/Pillow
  fallback with parity tests.
