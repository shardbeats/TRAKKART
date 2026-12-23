"""Render service: full-res + lightweight preview orchestration.

The UI only passes (image, preset); the service decides preview
downscale and delegates to pipeline.render / vector / gif.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from PIL import Image

from app.pipeline import RenderSpec, apply_stack, base_key_fields, render, render_base
from app.render_params import preset_to_render_kwargs

if TYPE_CHECKING:
    from app.presets import Preset

PREVIEW_LONG_SIDE = 640


class PreviewCache:
    """Coherent facade for the preview caches.

    Downscale, stage, QImage and LUT share the same policy (fixed cap
    with oldest-eviction + lock) and keys built from the same material:
    (size, mode, recipe, 256 sampled px). Same behavior as the
    previous dicts: no rounding or pixel changes.
    """

    def __init__(self, max_entries: int) -> None:
        self._max = max(1, int(max_entries))
        self._data: dict = {}
        self._lock = threading.Lock()

    def get(self, key, default=None):
        with self._lock:
            return self._data.get(key, default)

    def put(self, key, value):
        with self._lock:
            self._data[key] = value
            while len(self._data) > self._max:
                self._data.pop(next(iter(self._data)))
        return value

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def __contains__(self, key) -> bool:
        with self._lock:
            return key in self._data


def content_key(img: Image.Image, *extra) -> tuple:
    """Content key shared by the 4 caches.

    (size, mode, extra, 256 sampled px): copies of the same content give
    the same key; different recipe or dims give different keys.
    """
    w, h = img.size
    px = img.load()
    samples = []
    for i in range(16):
        x = int(i * (w - 1) / 15) if w > 1 else 0
        for j in range(16):
            y = int(j * (h - 1) / 15) if h > 1 else 0
            v = px[x, y]
            samples.append(tuple(v) if isinstance(v, list) else v)
    return (img.size, img.mode, tuple(extra), tuple(samples))


_DOWNSCALE_CACHE_MAX = 4
_DOWNSCALE_CACHE = PreviewCache(_DOWNSCALE_CACHE_MAX)

# Stage cache (preview only): pre-stack base by content + base params.
# The base is shared and read-only: `apply_stack` returns new
# images and never mutates the cached base.
_STAGE_CACHE_MAX = 2
_STAGE_CACHE = PreviewCache(_STAGE_CACHE_MAX)

# Preview-only FX prefix cache (still + Motion previews; exports never opt in).
_FX_CACHE = PreviewCache(8)


def preview_fx_cache() -> PreviewCache:
    """Shared preview-only FX stack prefix cache."""
    return _FX_CACHE


def _fx_has_work(spec: RenderSpec, fid: str) -> bool:
    """Same neutral guards as fx_dispatch's per-effect wrappers."""
    g = lambda name, default=0: getattr(spec, name, default)  # noqa: E731
    if fid == "split_tone":
        return bool(g("split_tone"))
    if fid == "fade":
        return bool(g("fade"))
    if fid == "gradient_map":
        return len(g("gradient_stops", None) or []) >= 2
    if fid == "glow":
        return bool(g("glow_radius") and g("glow_intensity"))
    if fid == "grain":
        from app.dither import predither_grain_active

        return (bool(g("grain")) and not predither_grain_active(
            g("grain", 0.0), g("grain_shadows", 0.0)))
    if fid == "halftone":
        return bool(g("halftone"))
    if fid == "dust":
        return bool(g("dust"))
    if fid == "vignette":
        return bool(g("vignette"))
    if fid == "scanlines":
        return int(g("scanlines", 0) or 0) >= 2
    if fid == "grille":
        return bool(g("grille"))
    if fid == "border":
        return bool(g("border"))
    if fid == "letterbox":
        return bool(g("letterbox"))
    if fid == "chroma":
        return bool(g("glitch_chroma"))
    if fid == "slice":
        return bool(g("glitch_slice_bands"))
    if fid == "pixelsort":
        return bool(g("pixelsort"))
    if fid == "wave":
        return bool(g("wave"))
    if fid == "mosh":
        return float(g("mosh", 0.0) or 0.0) > 0
    if fid == "jpeg":
        return float(g("jpeg", 0.0) or 0.0) > 0
    if fid == "post_blur":
        return float(g("post_blur", 0.0) or 0.0) > 0
    if fid == "post_sharpen":
        return int(g("post_sharpen", 0) or 0) > 0
    if fid == "pasteup":
        return (str(g("paste_mode", "off") or "off") not in ("off", "")
                and float(g("paste_opacity", 0.0) or 0.0) > 0)
    return True


def apply_stack_cached(base: Image.Image, spec: RenderSpec, base_key,
                       cache: PreviewCache | None = None) -> Image.Image:
    """Apply spec.fx_stack with preview-only prefix caching.

    Byte-identical to pipeline.apply_stack: entries are applied in the same
    order with the same spec; cached intermediate images are copied in/out
    so callers can never mutate a cached entry. cache=None falls back to the
    plain pipeline path (exports/batch/CLI).
    """
    if cache is None:
        return apply_stack(base, spec)
    from app import fx_dispatch
    from app.fx_stack import normalize_stack

    active = [e for e in normalize_stack(spec.fx_stack)
              if e.get("enabled", True)]
    if not active:
        return base
    out = base
    prefix: list = []
    for entry in active:
        fid = str(entry.get("id", ""))
        if not _fx_has_work(spec, fid):
            continue
        fields = fx_dispatch.FX_PARAM_FIELDS.get(fid, ())
        vals = []
        for name in fields:
            try:
                vals.append(repr(getattr(spec, name, None)))
            except Exception:  # noqa: BLE001
                vals.append("<?>")
        prefix.append((fid, tuple(vals)))
        key = (base_key, tuple(prefix))
        hit = cache.get(key)
        if hit is not None:
            out = hit.copy()
            continue
        out = fx_dispatch.apply_fx(spec, out, fid)
        cache.put(key, out.copy())
    return out


def _stage_key(img: Image.Image, max_side: int, spec: RenderSpec) -> tuple:
    """Base key: image content + base fields of the spec."""
    content = _downscale_cache_key(img, max_side)
    vals = []
    for f in base_key_fields(spec):
        try:
            v = getattr(spec, f, None)
        except Exception:  # noqa: BLE001
            v = None
        try:
            vals.append(repr(v))
        except Exception:  # noqa: BLE001
            vals.append("<?>")
    return (content, tuple(vals))


def clear_stage_cache() -> None:
    """Empty the stage cache (tests / document changes)."""
    _STAGE_CACHE.clear()


def clear_preview_caches() -> None:
    """Coherent invalidation of the 4 caches (new recipe/document).

    Downscale + stage live here; QImage and LUT are emptied via their own
    `clear_*` (lazy import: this module never imports Qt nor GL).
    """
    _DOWNSCALE_CACHE.clear()
    _STAGE_CACHE.clear()
    _FX_CACHE.clear()
    try:
        from app.ui.qt_image import clear_qimage_cache
    except Exception:  # noqa: BLE001
        pass
    else:
        try:
            clear_qimage_cache()
        except Exception:  # noqa: BLE001
            pass
    try:
        from app import gpu as _gpu
    except Exception:  # noqa: BLE001
        pass
    else:
        try:
            _gpu.clear_gpu_caches()
        except Exception:  # noqa: BLE001
            try:
                _gpu.clear_lut_cache()
            except Exception:  # noqa: BLE001
                pass


def _downscale_cache_key(img: Image.Image, max_side: int) -> tuple:
    """Clave por contenido: (size, mode, max_side, 256 px muestreados)."""
    return content_key(img, int(max_side))


# Preview/export scale policy: every size-sensitive RenderSpec field is
# classified once. "scaled" = a pixel distance/offset/period in document
# pixels, multiplied by the preview factor f so the export keeps the same
# proportions. "fixed" = intentionally resolution-independent (amounts,
# percentages, seeds, angles, discrete levels, capped sim/print grids).
# Every RenderSpec field must be in exactly one of SCALE_POLICY (size-
# sensitive) or NON_SIZE_FIELDS (not size-sensitive). The pin test asserts
# that equality against the real dataclass, so a new field fails until it
# is classified here.
SCALE_POLICY: dict[str, str] = {
    # Pixel units: shrink with f (preview is smaller than the document).
    "pixel_size": "scaled",        # dither block side in source px (inverse f)
    "pre_blur": "scaled",          # gaussian radius px
    "pre_smooth": "scaled",        # extra gaussian radius px
    "pre_warp": "scaled",          # liquid warping displacement px
    "glow_radius": "scaled",       # glow gaussian radius px
    "scanlines": "scaled",         # dark-row period px (<2 = off at small f)
    "halftone": "scaled",          # print-screen cell px (<3 = off at small f)
    "border": "scaled",            # frame thickness px
    "glitch_chroma": "scaled",     # R/B channel shift px
    "glitch_slice_max": "scaled",  # max horizontal band offset px
    "wave": "scaled",              # CRT row displacement amplitude px
    "post_blur": "scaled",         # post-dither gaussian radius px
    # Resolution-independent by design (documented in the task report).
    "pre_sharpen": "fixed",        # count of SHARPEN passes, not a distance
    "pre_denoise": "fixed",        # discrete 1-5 strength (kernel 3-11 px)
    "grain": "fixed",              # noise amplitude in levels
    "detail": "fixed",             # unsharp amount (sigma follows pixel_size)
    "letterbox": "fixed",          # % of height, not a pixel distance
    "grille": "fixed",             # CRT mask, only 2/3 px are valid values
    "dust": "fixed",               # density % of pixels
    "pixelsort": "fixed",          # luminance threshold 0-255
    "mosh_size": "fixed",          # feature-size % (100 = classic)
    "jpeg": "fixed",               # JPEG quality amount 0-100
    "post_sharpen": "fixed",       # count of SHARPEN passes, not a distance
    "motif": "fixed",              # 32x32 threshold matrix (sizes in cells)
    "stencil": "fixed",            # k/grain amounts; local radius follows dims
    "riso": "fixed",               # clamped print screen (residual coarsening)
    "warp": "fixed",               # warp_lines: pitch multiplier + relative amp
    "screen_angle": "fixed",       # degrees
    "phase": "fixed",              # animation frame index
    "pre_morpho": "fixed",         # reaction-diffusion sim on a capped grid
    "pre_ink": "fixed",            # fluid sim on a capped grid
    "cmyk_lpi": "fixed",           # print/document line screen, not preview px
    "dpi": "fixed",                # document print resolution property
}

#: RenderSpec fields deliberately outside SCALE_POLICY. Each is geometry,
#: a seed, a threshold/amount/percentage, a color/palette/list, a timeline
#: value, an engine/stack/mode dict or a name: none is a preview-relative
#: pixel distance. Exhaustive by pin: a new field must be added here or to
#: SCALE_POLICY.
NON_SIZE_FIELDS: frozenset[str] = frozenset({
    # Geometry / canvas / crop: handled by the preview downscale itself.
    "ratio",            # aspect ratio label, not a px value
    "canvas_w",         # document width, geometry
    "canvas_h",         # document height, geometry
    "crop_mode",        # cover/contain/... mode name
    "focus_x",          # crop focus X in percent
    "focus_y",          # crop focus Y in percent
    "crop_zoom",        # crop zoom multiplier, not a px distance
    # Dither engine / recipe / colors / thresholds.
    "method",           # dither engine name
    "palette_name",     # palette name
    "custom_palette",   # explicit RGB color list
    "palette_depth",    # palette color count
    "threshold",        # dither threshold 0-255
    "serpentine",       # scan-order flag
    "linear_light",     # color-space flag
    "rosette",          # CMYK rosette preset name
    "adjust",           # color adjustments bundle (amounts)
    "pre_hue",          # hue rotation in degrees
    "posterize",        # quantization level count
    "replace_color",    # brand hex color
    "border_color",     # frame hex color
    "vignette",         # vignette strength percent
    "glow_intensity",   # glow blend amount percent
    "glow_threshold",   # glow luma threshold 0-255
    "duotone_dark",     # duotone hex color
    "duotone_light",    # duotone hex color
    "duotone_mid",      # duotone midpoint percent
    "color_blend",      # source-chroma tint percent (0-100)
    "bg_mode",          # background mode name
    "bg_color",         # background hex color
    "bg_color_b",       # gradient end hex color
    "bg_angle",         # linear gradient angle in degrees
    "bg_scale",         # radial radius percent
    "bg_image",         # session background image (runtime only)
    "bg_image_id",      # background image revision counter
    "split_tone",       # split-tone amount percent
    "fade",             # fade amount percent
    "gradient_stops",   # gradient color-stop list
    "halftone_shape",   # dot/line screen shape name
    # Seeds (pattern identity, never distances).
    "warp_seed",        # liquid warp seed
    "twist_seed",       # per-frame warp twist seed
    "goo_seed",         # goo sim seed
    "caustic_seed",     # caustic sim seed
    "morpho_seed",      # morpho sim seed
    "ink_seed",         # ink sim seed
    "mix_seed",         # water/oil sim seed
    "grain_seed",       # grain seed
    "dust_seed",        # dust seed
    "glitch_slice_seed",  # slice-shift seed
    "pixelsort_seed",   # pixel-sort seed
    "wave_seed",        # CRT wave seed
    "mosh_seed",        # datamosh seed
    "drift_seed",       # drift seed
    "paste_seed",       # paste seed
    # Relative liquid / texture / glitch parameters (no px units).
    "pre_warp_scale",   # warp noise cell multiplier
    "pre_warp_rise",    # warp rise weight
    "pre_warp_drift",   # warp drift weight
    "pre_warp_twist",   # warp twist weight
    "pre_goo",          # goo amount (normalized sim)
    "pre_goo_blobs",    # goo blob count
    "pre_goo_thresh",   # goo threshold 0-1
    "pre_caustic",      # caustic amount (normalized sim)
    "pre_caustic_scale",  # caustic field scale multiplier
    "pre_morpho_preset",  # morpho preset name
    # Ink solver knobs: all relative to the capped dye grid (no px units).
    "ink_scale",       # splat radius multiplier
    "ink_flow",        # momentum multiplier
    "ink_swirl",       # tangential swirl multiplier
    "ink_density",     # alpha curve amount
    "ink_splats",      # injection count
    "ink_spread",      # injection window (steps)
    "ink_detail",      # output unsharp amount
    "ink_vorticity",   # curl confinement amount
    "ink_vel_diss",    # velocity dissipation per step
    "ink_dye_diss",    # dye dissipation per step
    "ink_dye_gain",    # dye mass per splat
    "ink_splat_sigma",  # splat radius fraction
    "ink_pressure",    # Jacobi iteration count
    "ink_cfl",         # max displacement in velocity cells
    "ink_vel_side",    # velocity/pressure grid side (capped)
    "ink_dye_side",    # dye grid side (capped)
    "ink_deform",      # photo drag fraction (dimensionless)
    "liquid_progress",  # liquid animation progress
    "liquid_env",       # liquid envelope 0-1
    "liquid_method",    # liquid method name
    "liquid_flow",      # liquid flow pattern name
    "liquid_speed",     # liquid speed multiplier
    "liquid_hold",      # liquid hold seconds
    "grain_shadows",    # grain tone weight [-1, 1]
    "glitch_slice_bands",  # band count, not a distance
    "mosh",             # datamosh amount percent
    "mosh_mode",        # datamosh mode name
    # Timeline / drift / paste values (percent, loops, names).
    "drift_pattern",    # drift pattern name
    "drift_amount",     # drift amount percent
    "drift_progress",   # animation timeline progress
    "drift_loops",      # drift loop count
    "drift_position",   # drift timeline position percent
    "paste_mode",       # paste mode name
    "paste_opacity",    # paste opacity percent
    "paste_blend",      # paste blend mode name
    # Effect stacks / config dicts (all relative or name-based).
    "fx_stack",         # post-dither effect ids and order
    "ascii",            # ASCII config (density in columns)
})

# Scaled pixel distances applied as radius-like values (* f). pixel_size is
# scaled separately (inverse f) and must never appear here (no double scale).
RADIUS_KEYS = tuple(k for k, v in SCALE_POLICY.items()
                    if v == "scaled" and k != "pixel_size")

#: Engine floors (document px): below these scanlines (< 2) and halftone
#: (< 3) are silent no-ops, and border rounds to 0 (a frame that vanishes
#: in the proxy but exists in the document), so a small preview factor
#: would make effects visible in the document vanish. Clamped only when
#: the ORIGINAL value was > 0 (off stays off); params whose engine accepts
#: sub-1 values (pre_blur, pre_warp, ...) are deliberately not in this table.
PREVIEW_FLOORS: dict[str, int] = {"scanlines": 2, "halftone": 3, "border": 1}


def compensate_preview_params(kwargs: dict, f: float) -> dict:
    """Scale block/radius params for a preview rendered at factor f (in place)."""
    if f < 1.0:
        kwargs["pixel_size"] = max(1, round(int(kwargs.get("pixel_size", 1)) / f))
        for key in RADIUS_KEYS:
            try:
                original = float(kwargs.get(key, 0))
                scaled = max(0, round(original * f))
                floor = PREVIEW_FLOORS.get(key)
                if floor is not None and original > 0:
                    scaled = max(floor, scaled)
                kwargs[key] = scaled
            except (TypeError, ValueError):
                continue
    return kwargs


def downscale_for_preview(img: Image.Image, max_side: int = PREVIEW_LONG_SIDE) -> tuple[Image.Image, float]:
    """Return (downscaled image, factor) keeping aspect ratio.

    Cachea por contenido (max 4 entradas, evicta la mas antigua):
    mismo contenido -> mismo objeto en hit. El `small` devuelto es
    compartido y read-only: los callers no deben mutarlo.
    """
    long_side = max(img.width, img.height)
    if long_side <= max_side:
        return img, 1.0
    key = _downscale_cache_key(img, max_side)
    hit = _DOWNSCALE_CACHE.get(key)
    if hit is not None:
        return hit
    f = max_side / long_side
    size = (max(1, round(img.width * f)), max(1, round(img.height * f)))
    if img.mode in ("RGBA", "LA"):
        from app.compose import resize_premultiplied

        small = resize_premultiplied(img, size)
    else:
        small = img.resize(size, Image.BICUBIC)
    return _DOWNSCALE_CACHE.put(key, (small, f))


DRAFT_LONG_SIDE = 480
_DRAFT_INK_CAPS = {"ink_dye_side": 256, "ink_vel_side": 96, "ink_pressure": 12}
_DRAFT_INK_DEFAULTS = {"ink_dye_side": 512, "ink_vel_side": 128, "ink_pressure": 24}


def apply_draft_ink_caps(preset):
    """Copy preset with Ink solver grids capped for the Motion draft tier.

    Only copies when pre_ink > 0; user values below a cap are kept (never
    raised). The input preset is never mutated.
    """
    try:
        ink_on = float(getattr(preset, "pre_ink", 0.0) or 0.0) > 0
    except (TypeError, ValueError):
        ink_on = False
    if not ink_on:
        return preset
    import copy

    out = copy.copy(preset)
    for key, cap in _DRAFT_INK_CAPS.items():
        try:
            out.__dict__[key] = min(int(getattr(out, key, cap)), int(cap))
        except (TypeError, ValueError):
            out.__dict__[key] = int(cap)
    return out


def draft_preview_params(kwargs: dict, max_side: int) -> tuple[dict, int]:
    """Interaction-draft tier (H2): pure copy capped for a mid-gesture proxy.

    Side capped at 480px; with Ink active (`pre_ink > 0`) the solver grids
    are capped too (dye<=256, vel<=96, pressure<=12). User values below a
    cap are kept (never raised); non-Ink params pass through untouched.
    Preview-only: exports never call this.
    """
    out = dict(kwargs)
    try:
        side = min(int(max_side or PREVIEW_LONG_SIDE), DRAFT_LONG_SIDE)
    except (TypeError, ValueError):
        side = DRAFT_LONG_SIDE
    try:
        ink_on = float(out.get("pre_ink", 0.0) or 0.0) > 0
    except (TypeError, ValueError):
        ink_on = False
    if ink_on:
        for key, cap in _DRAFT_INK_CAPS.items():
            try:
                out[key] = min(int(out.get(key, _DRAFT_INK_DEFAULTS[key])), cap)
            except (TypeError, ValueError):
                out[key] = cap
    return out, max(1, side)


def render_preview_small(img: Image.Image, preset: Preset,
                         max_side: int = PREVIEW_LONG_SIDE) -> Image.Image:
    """Fast render for preview: downscale + compensated pixel units.

    pixel_size is a block size in source pixels, so it grows as 1/f to
    keep the dither readable. Every other scaled field in `SCALE_POLICY`
    (blurs, offsets, periods, borders) is a pixel distance in document
    space, so it shrinks with f to keep proportions. Amounts, percentages,
    angles, seeds and capped sim/print grids are fixed by design.
    """
    small, f = downscale_for_preview(img, max_side=max_side)
    kwargs = preset_to_render_kwargs(preset)
    compensate_preview_params(kwargs, f)
    spec = RenderSpec(**kwargs)
    key = _stage_key(img, max_side, spec)
    base = _STAGE_CACHE.get(key)
    if base is None:
        base = render_base(small, spec)
        _STAGE_CACHE.put(key, base)
    return apply_stack_cached(base, spec, key)


def render_full(img: Image.Image, preset: Preset, dpi: int = 300) -> Image.Image:
    """Full-res render for export (no downscale). dpi threads into print engines."""
    return render(img, **preset_to_render_kwargs(preset, dpi=int(dpi or 300)))


def full_render_dims(src_w: int, src_h: int, *, ratio: str,
                     crop_mode: str = "cover",
                     focus_x: float = 50.0, focus_y: float = 50.0,
                     crop_zoom: float = 1.0,
                     canvas_w: int = 0, canvas_h: int = 0) -> tuple[int, int]:
    """Full render dims without rendering: same math as `to_canvas`.

    Single truth for preview (`document_target`) and anim: cover delegates
    to `crop_box_for`, contain to `contain_dims` and stretch/blur/mirror
    to `scaled_frame` (same roundings as `fit_contain`/`_scaled_frame`,
    including the document cap). No rounding changes: the
    `test_contain_matches_pipeline` pin locks it against `to_canvas`.
    """
    from app.canvas import contain_dims, crop_box_for, scaled_frame

    w, h = max(1, int(src_w)), max(1, int(src_h))
    cw, ch = int(canvas_w or 0), int(canvas_h or 0)
    mode = str(crop_mode or "cover")
    if mode not in ("cover", "contain", "stretch", "blur", "mirror"):
        mode = "cover"  # same fallback as `to_canvas`
    if mode == "cover":
        _x, _y, bw, bh = crop_box_for(w, h, ratio, float(focus_x),
                                      float(focus_y), float(crop_zoom),
                                      cw, ch)
        return int(bw), int(bh)
    if mode == "contain":
        ccw, cch = contain_dims(w, h, ratio, cw, ch)
        return int(ccw), int(cch)
    # stretch / blur / mirror: frame at source magnitude (`scaled_frame`).
    fw, fh = scaled_frame(ratio, cw, ch, max(w, h))
    return int(fw), int(fh)


def fit_preview_target(img: Image.Image,
                       target: tuple[int, int] | None) -> Image.Image:
    """Display fit to doc size: no-op on match, NEAREST otherwise.

    Single place for the resize preview_controller and
    preview_worker duplicated (display upscale stays capped NEAREST, no
    visual changes).
    """
    if target is None:
        return img
    tw, th = int(target[0]), int(target[1])
    if img.size == (tw, th):
        return img
    return img.resize((tw, th), Image.NEAREST)


def should_render_async(img: Image.Image) -> bool:
    """True when a background thread pays off (no numba and large image)."""
    from app.accelerate import has_numba

    return (not has_numba()) and (img.width * img.height > 480 * 480)


__all__ = [
    "PREVIEW_LONG_SIDE",
    "RADIUS_KEYS",
    "SCALE_POLICY",
    "NON_SIZE_FIELDS",
    "PreviewCache",
    "apply_draft_ink_caps",
    "apply_stack_cached",
    "preview_fx_cache",
    "_DOWNSCALE_CACHE",
    "_downscale_cache_key",
    "clear_stage_cache",
    "clear_preview_caches",
    "DRAFT_LONG_SIDE",
    "compensate_preview_params",
    "content_key",
    "draft_preview_params",
    "downscale_for_preview",
    "fit_preview_target",
    "full_render_dims",
    "render_preview_small",
    "render_full",
    "should_render_async",
]
