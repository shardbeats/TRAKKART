# Alfa y fondos (entrega 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Importar PNG/WebP con transparencia, componer el sujeto sobre un fondo (color, degradado lineal/radial o imagen) y dithear todo junto, con defaults que no cambian ningún byte existente.

**Architecture:** El alfa se conserva en la carga; un módulo nuevo `app/compose.py` construye el fondo y compone el sujeto ya encuadrado con alfa premultiplicado. `render_base` cambia una línea (`to_canvas` → `compose_canvas`) y el resto del pipeline sigue igual. La imagen de fondo es estado de sesión (`Preset.bg_image`/`bg_image_id`, fuera de `FIELDS`), viaja por `.trakk` y nunca por presets.

**Tech Stack:** Python 3.14, Pillow, numpy, PySide6, pytest.

**Spec:** `docs/superpowers/specs/2026-12-06-alpha-backgrounds-design.md`

## Global Constraints

- Offline, CPU, sin dependencias nuevas.
- Código y docstrings en inglés; CHANGELOG, docs y commits en español.
- Gate antes de cada commit: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov`, `& 'C:\venvs\dev\Scripts\python.exe' tools/fuzz_presets.py --cases 120 --seed 7`, `& 'C:\venvs\dev\Scripts\python.exe' -m flake8 app tests --max-line-length=120`.
- Tests Qt con `$env:QT_QPA_PLATFORM="offscreen"`.
- `FIELDS == fields(Preset)` y todo campo de `RenderSpec` clasificado en `SCALE_POLICY`/`NON_SIZE_FIELDS` son gates con test.
- Todo campo que lea `render_base` va en `BASE_FIELDS`.
- Sin bump de `SCHEMA_VERSION` ni `FORMAT_VERSION`.
- Defaults apagados (`bg_mode="off"`): fuente RGB opaca ⇒ bytes idénticos a hoy.
- No tocar morpho, warp, goo, caustic, orden LIQUID, goldens de tinta ni `tests/reference_hashes.json`.
- La salida siempre es RGB opaca (el dither necesita fondo sólido).
- Límites existentes: `MAX_SIDE=8000`, `MAX_MP=50` (`app/safety.py`).

## Review Focus

- Bordes semitransparentes tras el downscale del preview: un borde blanco sobre negro no debe mostrar halo oscuro (resize premultiplicado).
- `contain`/`blur`/`mirror` con alfa: las barras deben mostrar el fondo elegido, no negro.
- Imagen de fondo más chica/grande o con alfa: cover exacto, sin barras ni transparencia en el fondo.
- Presets y `.trakk` viejos sin las claves nuevas: cargan con defaults y sin warnings nuevos.
- Reemplazar la imagen de fondo sin cambiar el preset: el preview no puede servir la base cacheada vieja (`bg_image_id`).

---

### Task 1: Conservar alfa en la carga

**Files:**
- Modify: `app/services/image_io.py`
- Test: `tests/test_alpha_bg.py` (create)

**Interfaces:**
- Produces: `decode_keep_alpha(fp_or_bytes) -> Image.Image` — `RGBA` si hay algún píxel no opaco; `RGB` en caso contrario (JPEG, PNG opaco, WebP sin alfa).
- `load_path`, `download_image` y `decode_data_url` devuelven lo mismo que hoy para fuentes opacas.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_alpha_bg.py
import base64
import io

from PIL import Image

from app.services.image_io import decode_keep_alpha


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_png_with_transparency_keeps_rgba():
    img = Image.new("RGBA", (4, 4), (255, 0, 0, 255))
    img.putpixel((0, 0), (0, 0, 0, 0))
    out = decode_keep_alpha(io.BytesIO(_png_bytes(img)))
    assert out.mode == "RGBA"
    assert out.getpixel((0, 0))[3] == 0


def test_opaque_png_is_rgb():
    img = Image.new("RGBA", (4, 4), (10, 20, 30, 255))
    out = decode_keep_alpha(io.BytesIO(_png_bytes(img)))
    assert out.mode == "RGB"
    assert out.getpixel((0, 0)) == (10, 20, 30)


def test_jpeg_is_rgb(tmp_path):
    p = tmp_path / "x.jpg"
    Image.new("RGB", (8, 8), (1, 2, 3)).save(p, format="JPEG")
    assert decode_keep_alpha(p).mode == "RGB"


def test_data_url_keeps_alpha():
    from app.services.image_io import decode_data_url

    img = Image.new("RGBA", (4, 4), (0, 255, 0, 255))
    img.putpixel((1, 1), (0, 0, 0, 0))
    url = "data:image/png;base64," + base64.b64encode(_png_bytes(img)).decode()
    out, n = decode_data_url(url)
    assert n > 0 and out.mode == "RGBA"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with `ImportError: cannot import name 'decode_keep_alpha'`.

- [ ] **Step 3: Implement `decode_keep_alpha` in `app/services/image_io.py`**

```python
def decode_keep_alpha(fp_or_bytes) -> Image.Image:
    """Decode keeping alpha only when some pixel is actually transparent.

    Opaque inputs (JPEG, opaque PNG, WebP without alpha) stay RGB so the
    default path is byte-identical; transparent ones become RGBA.
    """
    img = Image.open(fp_or_bytes)
    img.load()
    if "A" in img.getbands() and img.getchannel("A").getextrema()[0] < 255:
        return img.convert("RGBA")
    return img.convert("RGB")
```

Replace the three `Image.open(...).convert("RGB")` decodes in `load_path`, `download_image` and `decode_data_url` with `decode_keep_alpha(...)`. Add `decode_keep_alpha` to `__all__`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add app/services/image_io.py tests/test_alpha_bg.py
git commit -m "feat(io): conservar alfa al importar PNG/WebP transparentes"
```

---

### Task 2: Campos de fondo en el preset

**Files:**
- Modify: `app/preset_model.py` (campos y `from_dict`)
- Modify: `app/preset_schema.py` (`FIELDS`)
- Test: `tests/test_alpha_bg.py`

**Interfaces:**
- Consumes: nada de tareas anteriores.
- Produces: campos `bg_mode: str = "off"`, `bg_color: str = "#000000"`, `bg_color_b: str = "#FFFFFF"`, `bg_angle: float = 0.0`, `bg_scale: float = 100.0` en `Preset`, serializados por `to_dict`/`from_dict` vía `FIELDS`.
- `Preset.from_dict` normaliza `bg_mode` desconocido a `"off"` antes de `validate()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_bg_fields_roundtrip():
    from app.presets import Preset

    p = Preset(name="bg", bg_mode="radial", bg_color="#112233",
               bg_color_b="#445566", bg_angle=90.0, bg_scale=50.0)
    q = Preset.from_dict(p.to_dict())
    assert (q.bg_mode, q.bg_color, q.bg_color_b, q.bg_angle, q.bg_scale) == (
        "radial", "#112233", "#445566", 90.0, 50.0)


def test_old_dict_gets_bg_defaults():
    from app.presets import Preset

    q = Preset.from_dict({"method": "bayer4", "palette": "SLIME"})
    assert q.bg_mode == "off" and q.bg_color == "#000000"
    assert q.bg_color_b == "#FFFFFF" and q.bg_angle == 0.0 and q.bg_scale == 100.0


def test_invalid_bg_mode_falls_back_off():
    from app.presets import Preset

    q = Preset.from_dict({"method": "bayer4", "palette": "SLIME", "bg_mode": "bogus"})
    assert q.bg_mode == "off"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with `TypeError: Preset.__init__() got an unexpected keyword argument 'bg_mode'`.

- [ ] **Step 3: Add the fields, schema entries and migration**

In `app/preset_model.py` after `color_blend`:

```python
    # -- v2.21 backgrounds (alpha delivery) --
    bg_mode: str = "off"        # off | linear | radial | image
    bg_color: str = "#000000"   # background (and linear/radial start)
    bg_color_b: str = "#FFFFFF"  # linear/radial end
    bg_angle: float = 0.0       # linear direction, 0 = left -> right
    bg_scale: float = 100.0     # radial radius 25-200 (100 = corner)
```

In `app/preset_schema.py` after `color_blend`:

```python
    _Field("bg_mode", "str", ("oneof", ("off", "linear", "radial", "image"))),
    _Field("bg_color", "str", ("hex",)),
    _Field("bg_color_b", "str", ("hex",)),
    _Field("bg_angle", "float", ("range", 0.0, 360.0)),
    _Field("bg_scale", "float", ("range", 25.0, 200.0)),
```

In `Preset.from_dict`, after building `kwargs` and before `Preset(**kwargs)`:

```python
        if kwargs.get("bg_mode") not in ("off", "linear", "radial", "image"):
            kwargs["bg_mode"] = "off"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py tests/test_presets.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/preset_model.py app/preset_schema.py tests/test_alpha_bg.py
git commit -m "feat(preset): campos de fondo (modo, colores, angulo, escala)"
```

---

### Task 3: `app/compose.py` — fondos y composición

**Files:**
- Create: `app/compose.py`
- Test: `tests/test_alpha_bg.py`

**Interfaces:**
- Consumes: `app.canvas.to_canvas` y `app.fx.parse_hex`.
- Produces:
  - `BG_MODES: tuple[str, ...] = ("off", "linear", "radial", "image")`
  - `has_alpha(img: Image.Image) -> bool`
  - `resize_premultiplied(img: Image.Image, size: tuple[int, int], resample=Image.BICUBIC) -> Image.Image` (RGBA in/out)
  - `build_background(size, spec, bg_image=None) -> Image.Image` (RGB; lee `bg_mode`, `bg_color`, `bg_color_b`, `bg_angle`, `bg_scale`, `bg_image_id` con `getattr`)
  - `compose_canvas(img, spec, bg_image=None) -> Image.Image` (RGB; sin alfa delega en `to_canvas`)

- [ ] **Step 1: Write the failing tests**

```python
def _spec(**kw):
    from types import SimpleNamespace

    base = dict(bg_mode="off", bg_color="#000000", bg_color_b="#FFFFFF",
                bg_angle=0.0, bg_scale=100.0, bg_image_id=0,
                ratio="1:1", crop_mode="cover", focus_x=50.0, focus_y=50.0,
                crop_zoom=1.0, canvas_w=0, canvas_h=0)
    base.update(kw)
    return SimpleNamespace(**base)


def test_has_alpha_detects_transparency():
    from app.compose import has_alpha

    opaque = Image.new("RGBA", (4, 4), (1, 2, 3, 255))
    clear = Image.new("RGBA", (4, 4), (1, 2, 3, 0))
    assert not has_alpha(opaque)
    assert has_alpha(clear)
    assert not has_alpha(Image.new("RGB", (4, 4)))


def test_linear_gradient_left_to_right():
    from app.compose import build_background

    bg = build_background((64, 8), _spec(bg_mode="linear",
                                        bg_color="#000000", bg_color_b="#FFFFFF"))
    assert bg.getpixel((0, 4))[0] <= 4
    assert bg.getpixel((63, 4))[0] >= 251


def test_linear_90_is_top_to_bottom():
    from app.compose import build_background

    bg = build_background((8, 64), _spec(bg_mode="linear", bg_angle=90.0,
                                        bg_color="#000000", bg_color_b="#FFFFFF"))
    assert bg.getpixel((4, 0))[0] <= 4
    assert bg.getpixel((4, 63))[0] >= 251


def test_radial_center_and_corner_scale():
    from app.compose import build_background

    bg = build_background((65, 65), _spec(bg_mode="radial",
                                         bg_color="#000000", bg_color_b="#FFFFFF"))
    assert bg.getpixel((32, 32))[0] <= 4
    assert bg.getpixel((0, 0))[0] >= 251
    tight = build_background((65, 65), _spec(bg_mode="radial", bg_scale=25.0))
    assert tight.getpixel((32, 32))[0] <= 4
    assert tight.getpixel((0, 0))[0] > bg.getpixel((0, 0))[0] - 1


def test_image_background_covers_and_falls_back():
    from app.compose import build_background

    wide = Image.new("RGB", (80, 20), (255, 0, 0))
    bg = build_background((40, 40), _spec(bg_mode="image", bg_color="#00FF00"), wide)
    assert bg.size == (40, 40) and bg.getpixel((20, 20)) == (255, 0, 0)
    fallback = build_background((4, 4), _spec(bg_mode="image", bg_color="#00FF00"), None)
    assert fallback.getpixel((0, 0)) == (0, 255, 0)


def test_compose_opaque_is_identity():
    from app.canvas import to_canvas
    from app.compose import compose_canvas

    img = Image.new("RGB", (37, 23), (12, 34, 56))
    a = compose_canvas(img, _spec())
    b = to_canvas(img, ratio="1:1")
    assert a.tobytes() == b.tobytes()


def test_compose_off_fills_transparency_with_bg_color():
    from app.compose import compose_canvas

    img = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    out = compose_canvas(img, _spec(bg_color="#FF0000"))
    assert out.mode == "RGB" and out.getpixel((4, 4)) == (255, 0, 0)


def test_contain_bars_use_background():
    from app.compose import compose_canvas

    img = Image.new("RGBA", (40, 20), (255, 0, 0, 255))
    out = compose_canvas(img, _spec(crop_mode="contain", bg_color="#0000FF"))
    assert out.getpixel((0, 0)) == (0, 0, 255)
    assert out.getpixel((out.width // 2, out.height // 2))[0] > 200


def test_resize_premultiplied_has_no_dark_halo():
    from app.compose import resize_premultiplied

    img = Image.new("RGBA", (64, 64), (255, 255, 255, 255))
    for y in range(64):
        for x in range(32):
            img.putpixel((x, y), (255, 255, 255, 0))
    small = resize_premultiplied(img, (16, 16))
    edge = [small.getpixel((x, 8)) for x in range(6, 10)]
    assert all(p[3] < 250 or min(p[:3]) > 200 for p in edge)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.compose'`.

- [ ] **Step 3: Implement `app/compose.py`**

Implementation notes (fixed decisions):
- `has_alpha`: `img.mode in ("RGBA", "LA") and img.getchannel("A").getextrema()[0] < 255`.
- `resize_premultiplied`: convert to float32, `rgb *= a/255`, resize with the given resample, divide by `max(a, 1)` (float) and clip; zero-alpha pixels keep RGB 0. Input/output RGBA.
- `build_background`:
  - `off` → `Image.new("RGB", size, parse_hex(bg_color) or (0, 0, 0))`.
  - `linear` → direction `(cos θ, sin θ)`; `t = (xn*cos + yn*sin)` with `xn = x/(w-1)`, `yn = y/(h-1)`; normalize `t` by the min/max of the four corners to `[0, 1]`; color = `a + (b - a) * t`.
  - `radial` → center `(w/2, h/2)`, `radius = hypot(w/2, h/2) * bg_scale/100`, `t = min(1, dist/radius)`, center `bg_color` → edge `bg_color_b`.
  - `image` → `None` falls back to `bg_color`; else `ImageOps.fit(bg_image.convert("RGB"), size, method=Image.LANCZOS)`.
  - Cache the generated gradient in one module-level entry keyed `(size, mode, color, color_b, angle, scale, bg_image_id)`; same for the fitted image keyed `(size, bg_image_id)`. `bg_image_id` invalidates.
- `compose_canvas`: without alpha return `to_canvas(...)` unchanged. With alpha:
  1. `pre = resize-free premultiplied copy` of the RGBA subject (`rgb *= a/255`) as RGB,
  2. `geo_rgb = to_canvas(pre, ...)`, `geo_a = to_canvas(subject.getchannel("A"), ...).getchannel("R")`,
  3. unpremultiply `geo_rgb` by `geo_a/255` (float32, clip), `putalpha(geo_a)`,
  4. `bg = build_background(fg.size, spec, bg_image)`,
  5. `Image.alpha_composite(bg.convert("RGBA"), fg).convert("RGB")`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/compose.py tests/test_alpha_bg.py
git commit -m "feat(compose): fondos lineal/radial/imagen y composicion con alfa"
```

---

### Task 4: RenderSpec, `render_base`, GPU y metadata

**Files:**
- Modify: `app/pipeline.py` (`RenderSpec`, `from_preset`, `BASE_FIELDS`, `render_base`, `RenderSpec.meta`, `meta_dict`)
- Modify: `app/services/render_service.py` (`NON_SIZE_FIELDS`)
- Modify: `app/gpu.py` (`_run_chain`)
- Modify: `app/preset_model.py` (`Preset.meta`)
- Modify: `app/preset_store.py` (`preset_from_metadata`)
- Test: `tests/test_alpha_bg.py`

**Interfaces:**
- Consumes: `compose_canvas` de Task 3.
- Produces: `RenderSpec.bg_mode="off"`, `bg_color="#000000"`, `bg_color_b="#FFFFFF"`, `bg_angle=0.0`, `bg_scale=100.0`, `bg_image=None`, `bg_image_id=0`; los 5 de preset se leen en `from_preset`; `bg_image`/`bg_image_id` los inyecta el caller (Task 5).
- Metadata: `RenderSpec.meta()` agrega `"background": {"mode", "color", "color_b", "angle", "scale"}`; `meta_dict` acepta y pasa los 5; `Preset.meta()` los pasa; `preset_from_metadata` los lee con defaults.

- [ ] **Step 1: Write the failing tests**

```python
def test_bg_fields_reach_render_spec():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    spec = RenderSpec.from_preset(Preset(name="s", bg_mode="linear", bg_color="#010203",
                                         bg_color_b="#040506", bg_angle=45.0, bg_scale=75.0))
    assert (spec.bg_mode, spec.bg_color, spec.bg_color_b, spec.bg_angle, spec.bg_scale) == (
        "linear", "#010203", "#040506", 45.0, 75.0)
    assert spec.bg_image is None and spec.bg_image_id == 0


def test_bg_fields_are_base_and_non_size():
    from app.pipeline import BASE_FIELDS
    from app.services.render_service import NON_SIZE_FIELDS

    for field in ("bg_mode", "bg_color", "bg_color_b", "bg_angle",
                  "bg_scale", "bg_image", "bg_image_id"):
        assert field in NON_SIZE_FIELDS
    for field in ("bg_mode", "bg_color", "bg_color_b", "bg_angle",
                  "bg_scale", "bg_image_id"):
        assert field in BASE_FIELDS


def test_background_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata

    p = Preset(name="m", bg_mode="radial", bg_color="#101010",
               bg_color_b="#F0F0F0", bg_angle=12.5, bg_scale=80.0)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.bg_mode, q.bg_color, q.bg_color_b, q.bg_angle, q.bg_scale) == (
        "radial", "#101010", "#F0F0F0", 12.5, 80.0)


def test_old_metadata_gets_bg_defaults():
    from app.presets import preset_from_metadata

    q = preset_from_metadata({"params": {"method": "bayer4", "palette": "SLIME"}})
    assert q.bg_mode == "off" and q.bg_scale == 100.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: FAIL with `AttributeError` (no `bg_mode` in `RenderSpec`).

- [ ] **Step 3: Implement the wiring**

- `RenderSpec`: add the 7 fields after `color_blend` (`bg_image: Image.Image | None = None`).
- `from_preset`: pass the 5 preset fields with `getattr(..., default)` (do not read image/id).
- `BASE_FIELDS`: append the 5 preset fields + `"bg_image_id"` (never `bg_image`).
- `NON_SIZE_FIELDS`: append the 7 names with one-line comments.
- `render_base`: replace the `canvas = to_canvas(...)` call with:
  ```python
  canvas = compose_canvas(img, s, getattr(s, "bg_image", None))
  ```
  (lazy import `from app.compose import compose_canvas` at the top of the function or module).
- `gpu._run_chain`: replace its `to_canvas(...)` with `compose_canvas(small, spec, getattr(spec, "bg_image", None))`; `bg_image` already survives the `kwargs` filter because it is a `RenderSpec` field.
- `RenderSpec.meta`: add `"background": {...}` after `"grade"`.
- `meta_dict`: add `bg_mode`, `bg_color`, `bg_color_b`, `bg_angle`, `bg_scale` at the end and pass them to the `RenderSpec(...)` constructor.
- `Preset.meta`: pass the 5 fields to `meta_dict` as keywords.
- `preset_from_metadata`: read
  ```python
  bg = _get(params, "background", {}) or {}
  ...
  "bg_mode": str(bg.get("mode", "off") or "off"),
  "bg_color": str(bg.get("color", "#000000") or "#000000"),
  "bg_color_b": str(bg.get("color_b", "#FFFFFF") or "#FFFFFF"),
  "bg_angle": float(bg.get("angle", 0.0) or 0.0),
  "bg_scale": float(bg.get("scale", 100.0) or 100.0),
  ```

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py tests/test_preview.py tests/test_gpu_parity.py tests/test_presets.py -q -p no:cacheprovider --no-cov`
Expected: PASS (including `test_scale_policy_covers_size_sensitive_params`).

- [ ] **Step 5: Commit**

```bash
git add app/pipeline.py app/services/render_service.py app/gpu.py app/preset_model.py app/preset_store.py tests/test_alpha_bg.py
git commit -m "feat(render): composicion de fondo en render_base y metadata"
```

---

### Task 5: Imagen de fondo de sesión, caché y preview con alfa

**Files:**
- Modify: `app/preset_model.py` (`Preset.bg_image`/`bg_image_id` como `ClassVar`; assertion `FIELDS`)
- Modify: `app/render_params.py` (`preset_to_render_kwargs`)
- Modify: `app/ui/params_build.py` (`build_params`)
- Modify: `app/services/render_service.py` (`downscale_for_preview`)
- Modify: `app/anim/frames.py` (pasar la imagen runtime en `gif_frames`, si usa `render_preset`)
- Test: `tests/test_alpha_bg.py`

**Interfaces:**
- Consumes: `RenderSpec.bg_image`/`bg_image_id` de Task 4; `resize_premultiplied` de Task 3.
- Produces: `Preset.bg_image` (session-only, `ClassVar`), `Preset.bg_image_id` (session counter); `preset_to_render_kwargs` copia ambos al spec; `build_params(win)` copia `win.bg_img`/`win.bg_seq`; `downscale_for_preview` premultiplica RGBA.

- [ ] **Step 1: Write the failing tests**

```python
def test_runtime_bg_image_reaches_render_kwargs():
    from app.presets import Preset
    from app.render_params import preset_to_render_kwargs

    p = Preset(name="rt", bg_mode="image")
    p.bg_image = Image.new("RGB", (4, 4), (9, 9, 9))
    p.bg_image_id = 7
    kwargs = preset_to_render_kwargs(p)
    assert kwargs["bg_image"] is p.bg_image and kwargs["bg_image_id"] == 7


def test_bg_image_not_serialized():
    from app.presets import Preset

    p = Preset(name="rt2", bg_mode="image")
    p.bg_image = Image.new("RGB", (4, 4))
    assert "bg_image" not in p.to_dict()


def test_bg_image_id_changes_stage_key():
    from types import SimpleNamespace

    from app.services.render_service import _stage_key

    img = Image.new("RGB", (16, 16))
    a = _stage_key(img, 16, SimpleNamespace(bg_image_id=1))
    b = _stage_key(img, 16, SimpleNamespace(bg_image_id=2))
    assert a != b


def test_preview_downscale_keeps_alpha():
    from app.services.render_service import downscale_for_preview

    img = Image.new("RGBA", (256, 128), (255, 255, 255, 255))
    for y in range(128):
        for x in range(128):
            img.putpixel((x, y), (255, 255, 255, 0))
    small, f = downscale_for_preview(img, max_side=64)
    assert small.mode == "RGBA" and small.size == (64, 32)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`bg_image` not copied / stage key equal / preview mode wrong).

- [ ] **Step 3: Implement**

- `Preset`:
  ```python
  from typing import ClassVar
  ...
  class Preset:
      ...
      bg_image: ClassVar[Image.Image | None] = None  # session-only, never serialized
      bg_image_id: ClassVar[int] = 0                 # bumps when pixels change
  ```
  Update the consistency assertion at the bottom to use `dataclasses.fields(Preset)` instead of `Preset.__dataclass_fields__` (ClassVar must stay outside `FIELDS`).
- `preset_to_render_kwargs`: build the spec, then
  ```python
  spec.bg_image = getattr(preset, "bg_image", None)
  spec.bg_image_id = int(getattr(preset, "bg_image_id", 0) or 0)
  return spec.as_kwargs()
  ```
- `build_params(win)`: after `build_params_from_dict(...)` assign `p.bg_image = getattr(win, "bg_img", None)` and `p.bg_image_id = int(getattr(win, "bg_seq", 0) or 0)`.
- `downscale_for_preview`: when `img.mode in ("RGBA", "LA")`, resize with `resize_premultiplied` (lazy import from `app.compose`) instead of `img.resize`; keep BICUBIC and the same cache key.
- `frames.gif_frames`/`iter_plain_frames` build specs from the preset through `preset_to_render_kwargs` (already the path); verify the image/id arrive and add no new branch.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py tests/test_preview.py tests/test_presets.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/preset_model.py app/render_params.py app/ui/params_build.py app/services/render_service.py tests/test_alpha_bg.py
git commit -m "feat(session): imagen de fondo en el preset runtime y preview con alfa"
```

---

### Task 6: Fondo en `.trakk`

**Files:**
- Modify: `app/trakk.py` (`save_project`, `load_project`)
- Modify: `app/ui/project_flow.py` (`_project_snapshot`, `apply_project_dict`)
- Test: `tests/test_alpha_bg.py`

**Interfaces:**
- Consumes: `decode_keep_alpha` de Task 1.
- Produces: `save_project(..., background: Image.Image | None = None, background_name: str = "")`; `load_project` devuelve `bg_img` (RGB o `None`) y `bg_name`.

- [ ] **Step 1: Write the failing tests**

```python
def _trakk_args(**kw):
    from PIL import Image

    base = dict(src=Image.new("RGB", (8, 8), (1, 2, 3)), preset_dict={},
                preset_name="p", src_name="s")
    base.update(kw)
    return base


def test_project_roundtrip_keeps_background(tmp_path):
    from PIL import Image

    from app import trakk

    p = trakk.save_project(tmp_path / "b.trakk", background=Image.new("RGB", (6, 6), (9, 8, 7)),
                           background_name="room.png", **_trakk_args())
    back = trakk.load_project(p)
    assert back["bg_name"] == "room.png"
    assert back["bg_img"].getpixel((0, 0)) == (9, 8, 7)
    assert not back["warnings"]


def test_old_project_without_background_loads(tmp_path):
    from app import trakk

    p = trakk.save_project(tmp_path / "old.trakk", **_trakk_args())
    back = trakk.load_project(p)
    assert back["bg_img"] is None and back["bg_name"] == ""
    assert not back["warnings"]


def test_project_missing_background_file_warns(tmp_path):
    import json
    import zipfile

    from PIL import Image

    from app import trakk

    p = trakk.save_project(tmp_path / "m.trakk", **_trakk_args())
    with zipfile.ZipFile(p) as z:
        doc = json.loads(z.read(trakk.PROJECT_JSON))
        files = {n: z.read(n) for n in z.namelist()}
    doc["background"] = {"file": "background.png", "name": "gone.png"}
    with zipfile.ZipFile(p, "w") as z:
        for name, data in files.items():
            if name != trakk.PROJECT_JSON:
                z.writestr(name, data)
        z.writestr(trakk.PROJECT_JSON, json.dumps(doc))
    back = trakk.load_project(p)
    assert back["bg_img"] is None
    assert any("background" in w.lower() for w in back["warnings"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py -q -p no:cacheprovider --no-cov`
Expected: FAIL (`save_project() got an unexpected keyword argument 'background'`).

- [ ] **Step 3: Implement**

- `save_project`: add `background`/`background_name`; `doc["background"] = {"file": "background.png", "name": background_name} if background is not None else None`; write `background.png` with `background.convert("RGB").save(buf, format="PNG")`.
- `load_project`: read `doc.get("background")`; if dict with `file`, try `decode_keep_alpha(BytesIO(zf.read(file))).convert("RGB")`; `KeyError`/`OSError` → warning `"background ... missing: skipped"` and `None`. Add `bg_img`/`bg_name` to the return dict. Old projects: `background` missing → `None`, no warning.
- `project_flow._project_snapshot`: pass `background=getattr(win, "bg_img", None)`, `background_name=getattr(win, "bg_name", "")`.
- `project_flow.apply_project_dict`: set `win.bg_img = back.get("bg_img")`, `win.bg_name = back.get("bg_name", "")`, and bump `win.bg_seq = int(getattr(win, "bg_seq", 0)) + 1`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py tests/test_delivery.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/trakk.py app/ui/project_flow.py tests/test_alpha_bg.py
git commit -m "feat(trakk): guardar y restaurar la imagen de fondo"
```

---

### Task 7: UI de Background

**Files:**
- Modify: `app/ui/panels/document.py` (`build_background_section`)
- Modify: `app/ui/panels/__init__.py` (export)
- Modify: `app/ui/window_assembly.py` (llamada)
- Create: `app/ui/background_flow.py` (`sync_bg_ui`, `choose_background`, `clear_background`)
- Modify: `app/ui/color_actions.py` (`pick_bg_color`, `set_bg_color`)
- Modify: `app/ui/main_window.py` (estado `bg_img`/`bg_name`/`bg_seq` y métodos)
- Modify: `app/ui/params_build.py` (BINDINGS y getters)
- Test: `tests/test_ux.py`

**Interfaces:**
- Consumes: campos de Task 2 y estado runtime de Task 5.
- Produces: widgets `cmb_bg_mode` (userData = id), `btn_bg_color`/`lbl_bg_color`, `btn_bg_color_b`/`lbl_bg_color_b`, `sld_bg_angle`, `sld_bg_scale`, `btn_bg_image`, `lbl_bg_image`, `btn_bg_clear`, `lbl_bg_hint`; `sync_bg_ui(win)`; `win.bg_img`/`bg_name`/`bg_seq`.

- [ ] **Step 1: Write the failing tests**

```python
def test_background_section_modes_toggle(window, qt_app):
    ids = [window.cmb_bg_mode.itemData(i) for i in range(window.cmb_bg_mode.count())]
    assert ids == ["off", "linear", "radial", "image"]
    window.cmb_bg_mode.setCurrentIndex(1)  # linear
    assert window.sld_bg_angle.isEnabled()
    assert not window.sld_bg_scale.isEnabled()
    window.cmb_bg_mode.setCurrentIndex(2)  # radial
    assert window.sld_bg_scale.isEnabled()
    assert not window.sld_bg_angle.isEnabled()
    window.cmb_bg_mode.setCurrentIndex(1)
    window._schedule_refresh = lambda *a, **k: None
    window.refresh = lambda *a, **k: None
    assert window.current_params().bg_mode == "linear"


def test_choose_background_sets_session_state(window, tmp_path, monkeypatch):
    from PIL import Image
    from PySide6.QtWidgets import QFileDialog

    p = tmp_path / "bg.png"
    Image.new("RGB", (10, 10), (5, 6, 7)).save(p)
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (str(p), "Images (*.png *.jpg)"))
    window._schedule_refresh = lambda *a, **k: None
    before = window.bg_seq
    window.choose_background()
    assert window.bg_img is not None and window.bg_name == "bg.png"
    assert window.bg_seq > before
    assert window.current_params().bg_image is window.bg_img


def test_clear_background_resets_session_state(window):
    from PIL import Image

    window.bg_img = Image.new("RGB", (4, 4))
    window.bg_name = "x.png"
    window.bg_seq = 3
    window._schedule_refresh = lambda *a, **k: None
    window.clear_background()
    assert window.bg_img is None and window.bg_name == ""
    assert window.bg_seq == 4
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_ux.py -q -p no:cacheprovider --no-cov -k background`
Expected: FAIL (`MainWindow` has no `cmb_bg_mode`).

- [ ] **Step 3: Implement**

- `main_window.MainWindow.__init__`: `self.bg_img = None`, `self.bg_name = ""`, `self.bg_seq = 0` next to `self.src`; wrappers `choose_background`, `clear_background`, `pick_bg_color(which)` delegating to the new modules.
- `document.build_background_section(win, g)`:
  - `hlab(g, "Background:")`; `cmb_bg_mode` with `addItem("Off", "off")`, `("Linear", "linear")`, `("Radial", "radial")`, `("Image", "image")`; `currentIndexChanged → sync_bg_ui + _schedule_refresh`.
  - two color rows with buttons/labels (`win.bg_color`, `win.bg_color_b`).
  - `labeled_slider(win, g, "Angle:", 0, 360, 0, "Linear gradient angle (0 = left -> right)")`.
  - `labeled_slider(win, g, "Scale:", 25, 200, 100, "Radial radius (100 = canvas corner)")`.
  - image row: "Choose image…", `lbl_bg_image`, "Clear"; `lbl_bg_hint` for the no-alpha warning.
  - `win._bg_angle_widgets`, `win._bg_scale_widgets`, `win._bg_image_widgets` for visibility.
- `panels.__init__` export; `window_assembly` calls `P.build_background_section(win, image)` after `build_image_section`.
- `background_flow.sync_bg_ui(win)`: toggle widget groups by mode; hint `"Background only shows through a transparent PNG"` when `win.src` exists without alpha and mode != off; update `lbl_bg_image` text and clear-button visibility.
- `background_flow.choose_background(win)`: `QFileDialog.getOpenFileName` (PNG/JPG/WebP), `decode_keep_alpha` + `check_path/check_image`, store RGB via `convert("RGB")`, set `bg_name`, `bg_seq += 1`, `sync_bg_ui`, `_schedule_refresh`.
- `background_flow.clear_background(win)`: `bg_img=None`, `bg_name=""`, `bg_seq += 1`, sync + refresh.
- `color_actions.pick_bg_color(win, which)` / `set_bg_color(win, which, hex)`: validate with `parse_hex`, update `win.bg_color` or `win.bg_color_b`, label, refresh.
- `params_build`: helpers `_bg_mode_get/_bg_mode_set` (userData), `_bg_color_get/_bg_color_set`, `_bg_color_b_get/_bg_color_b_set`; BINDINGS rows after `color_blend`:
  ```python
  ("bg_mode", _bg_mode_get, _bg_mode_set),
  ("bg_color", _bg_color_get, _bg_color_set),
  ("bg_color_b", _bg_color_b_get, _bg_color_b_set),
  ("bg_angle",) + _slider("sld_bg_angle"),
  ("bg_scale",) + _slider("sld_bg_scale"),
  ```
  `apply_preset_obj` walks BINDINGS, so undo/.trakk restore labels too.

- [ ] **Step 4: Run tests to verify they pass**

Run: `$env:QT_QPA_PLATFORM="offscreen"; & 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_ux.py tests/test_ui_render.py -q -p no:cacheprovider --no-cov`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/ui/panels/document.py app/ui/panels/__init__.py app/ui/window_assembly.py app/ui/background_flow.py app/ui/color_actions.py app/ui/main_window.py app/ui/params_build.py tests/test_ux.py
git commit -m "feat(ui): seccion Background y fondo de sesion"
```

---

### Task 8: Batch, documentación y gate final

**Files:**
- Modify: `app/batch.py` (alfa en batch + fallback `bg_image`)
- Modify: `CHANGELOG.md`
- Create: `docs/CUTOUTS_AND_BACKGROUNDS.md`
- Test: `tests/test_alpha_bg.py`

**Interfaces:**
- Consumes: `decode_keep_alpha`, `compose_canvas` ya integrados.
- Produces: cada resultado de batch con `bg_mode="image"` incluye `"warning": "background image not available in batch: using bg_color"`; las entradas RGBA conservan alfa.

- [ ] **Step 1: Write the failing tests**

```python
def test_batch_reads_alpha_and_falls_back_to_color(tmp_path, monkeypatch):
    from PIL import Image

    from app.batch import batch_process
    from app.presets import Preset

    src = tmp_path / "in"
    out = tmp_path / "out"
    src.mkdir()
    img = Image.new("RGBA", (16, 16), (255, 0, 0, 255))
    img.putpixel((0, 0), (0, 0, 0, 0))
    img.save(src / "cut.png")
    p = Preset(name="bg", bg_mode="image", bg_color="#000000", gif_export=False)
    results = batch_process(src, out, p, jobs=1)
    ok = [r for r in results if r["status"] == "ok"]
    assert ok and ok[0]["warning"].startswith("background image")
    assert any(out.iterdir())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests/test_alpha_bg.py::test_batch_reads_alpha_and_falls_back_to_color -q -p no:cacheprovider --no-cov`
Expected: FAIL with `KeyError: 'warning'`.

- [ ] **Step 3: Implement batch + docs**

- `batch._render_one` and the sequential loop: open with `decode_keep_alpha(path_str)` instead of `Image.open(...).convert("RGB")`; after a successful render, if `p.bg_mode == "image"` add `"warning": "background image not available in batch: using bg_color"` to the result dict.
- `batch_process`: when `preset.bg_mode == "image"`, log the same warning once in the run summary (return key retained per file); no behavior change for other modes.
- `CHANGELOG.md`: entry in Spanish under `[2.20.0] (sin publicar)` covering PNG transparente, fondos off/linear/radial/image, salida opaca, límites (morph/clip siguen RGB, batch cae a color).
- `docs/CUTOUTS_AND_BACKGROUNDS.md`: short Spanish note — export the cutout with alpha, import it, pick a background; the background is document-sized and the output is opaque.

- [ ] **Step 4: Run the full gate**

```powershell
$env:QT_QPA_PLATFORM="offscreen"
& 'C:\venvs\dev\Scripts\python.exe' -m pytest tests -m "not slow" -n auto -q -p no:cacheprovider --no-cov
& 'C:\venvs\dev\Scripts\python.exe' tools/fuzz_presets.py --cases 120 --seed 7
& 'C:\venvs\dev\Scripts\python.exe' -m flake8 app tests --max-line-length=120
```

Expected: pytest EXIT 0 (2 skipped allowed), fuzz `120 ok, 0 invalid-combo skips`, flake8 EXIT 0.

- [ ] **Step 5: Commit**

```bash
git add app/batch.py CHANGELOG.md docs/CUTOUTS_AND_BACKGROUNDS.md tests/test_alpha_bg.py
git commit -m "feat(batch): alfa y fallback de fondo; docs de recortes"
```

---

## Self-Review

**Spec coverage:** alfa de entrada (Task 1), campos y schema (Task 2), fondos y composición (Task 3), pipeline/GPU/metadata (Task 4), imagen de sesión + caché + preview (Task 5), `.trakk` (Task 6), UI (Task 7), batch + docs + gate (Task 8). Los no-objetivos (varias capas, recorte interno, alfa de salida, morph/clip RGB) quedan documentados en CHANGELOG y la nota de docs.

**Step scan:** cada paso tiene un resultado verificable; no hay pasos "TBD"; los cuerpos de algoritmo solo aparecen donde la firma y los tests no los determinan (gradiente/composición).

**Type consistency:** `decode_keep_alpha`, `has_alpha`, `resize_premultiplied`, `build_background`, `compose_canvas`, `bg_mode`/`bg_color`/`bg_color_b`/`bg_angle`/`bg_scale`/`bg_image`/`bg_image_id`, `sync_bg_ui`, `choose_background`, `clear_background` se usan con los mismos nombres y tipos en todas las tareas.

**Review Focus:** halo de alfa → `test_resize_premultiplied_has_no_dark_halo` (Task 3) y `test_preview_downscale_keeps_alpha` (Task 5); barras de contain → `test_contain_bars_use_background` (Task 3); imagen cover/fallback → `test_image_background_covers_and_falls_back` (Task 3); presets/proyectos viejos → Task 2 y Task 6; caché de fondo → `test_bg_image_id_changes_stage_key` (Task 5).

**Proportion:** 8 tareas, cada una con su ciclo TDD y un commit; los fragmentos de código son firmas, asserts y el único algoritmo no obvio (composición con alfa).
