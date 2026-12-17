"""GPU preview backend (moderngl, offscreen). CPU fallback everywhere.

Split of duties (deliberate, see docs/srs-gpu-preview.md):
- CPU (exact suite code, cheap point ops): canvas -> drift -> pre ->
  grade (adjust/duotone/posterize) -> palette resolve -> brand -> FX stack.
- GPU (the slow stage): ordered/cmyk/edges dither with nearest-palette
  search, bit-exact vs the CPU engine (see tests/test_gpu_parity.py).
- GPU post-FX tail (F4, docs/srs-gpu-postfx.md): brand + candidate
  point/region effects in one pass, all-or-nothing per SRS §4 — any
  active non-candidate effect keeps the whole tail on CPU. Preview
  only; export/batch/CLI/video stay CPU byte-identical.

supports() gates on the dither method only; everything else runs on CPU
either way, so presets with FX still get GPU dither. Any GL failure
raises inside render_proxy_kwargs and the caller falls back to the CPU
proxy — the preview never crashes.

GL contexts are thread-local (the preview worker renders off-thread).
"""

from __future__ import annotations

import threading

import numpy as np
from PIL import Image

from app.gpu_shaders import DITHER_330, POSTFX_330, VERT_330

# method -> (map id, bayer cells or None).
# baked = float/RNG threshold masks uploaded exactly (no float32-vs-64 risk).
_BAKED = {"ign", "cross", "bluenoise", "motif", "scan_bayer", "wave_map",
          "white_noise", "blocks"}
_GPU_MAPS: dict[str, tuple[int, float | None]] = {
    "bayer2": (0, 4.0), "bayer4": (0, 16.0), "bayer8": (0, 64.0),
    "bayer16": (0, 256.0), "bayer32": (0, 1024.0),
    "lines": (1, None), "columns": (3, None), "diag": (4, None),
    "pattern": (4, None), "checker": (5, None),
    "ign": (2, None), "cross": (6, None), "bluenoise": (7, None),
    "motif": (8, None), "scan_bayer": (9, None), "wave_map": (10, None),
    "cmyk": (11, None), "edges": (12, None),
    "halftone": (13, None), "cluster": (14, None), "grid": (15, None),
    "white_noise": (16, None), "blocks": (17, None),
}

_LOCAL = threading.local()
_LUT_CACHE = None
_LUT_CACHE_MAX = 8
_LUT_CACHE_LOCK = threading.Lock()


def _lut_cache():
    """La LUT tras la fachada coherente (tope 8, claves mapa+dims+motif)."""
    global _LUT_CACHE
    with _LUT_CACHE_LOCK:
        if _LUT_CACHE is None:
            from app.services.render_service import PreviewCache

            _LUT_CACHE = PreviewCache(_LUT_CACHE_MAX)
        return _LUT_CACHE


def clear_lut_cache() -> None:
    """Empty the LUT cache (used by `clear_preview_caches`)."""
    with _LUT_CACHE_LOCK:
        cache = _LUT_CACHE
    if cache is not None:
        cache.clear()


def _dummy_tex(unit_size: tuple[int, int], components: int):
    """Cached placeholder so no sampler is ever unbound (per GL context)."""
    import moderngl

    dummies = getattr(_LOCAL, "dummies", None)
    if dummies is None:
        _LOCAL.dummies = dummies = {}
    key = (unit_size, components)
    hit = dummies.get(key)
    if hit is None:
        w, h = unit_size
        hit = _LOCAL.ctx.texture((w, h), components,
                                 b"\x00" * w * h * components * 4, dtype="f4")
        hit.filter = (moderngl.NEAREST, moderngl.NEAREST)
        dummies[key] = hit
    return hit


def _dummy_lut():
    return _dummy_tex((1, 1), 1)


def _dummy_palette():
    return _dummy_tex((16, 1), 3)


def _get(p, key: str, default=None):
    if isinstance(p, dict):
        return p.get(key, default)
    return getattr(p, key, default)


def available() -> bool:
    """True when moderngl imports and a standalone context works."""
    if getattr(_LOCAL, "dead", False):
        return False
    if getattr(_LOCAL, "ctx", None) is not None:
        return True
    try:
        import moderngl

        _LOCAL.ctx = moderngl.create_standalone_context()
        _LOCAL.progs = {}
        return True
    except Exception:  # noqa: BLE001
        _LOCAL.dead = True
        return False


def supports(p) -> bool:
    """GPU dither covers ordered/cmyk/edges; ED/hilbert/ascii stay on CPU."""
    if any(float(_get(p, k, 0.0) or 0.0) > 0 for k in
           ("pre_warp", "pre_goo", "pre_caustic", "pre_morpho", "pre_ink")):
        return False  # liquids run pre-dither on CPU; preview falls back
    if str(_get(p, "liquid_method", "water") or "water") != "water":
        return False  # Water+Oil relief is CPU-only too
    if float(_get(p, "color_blend", 0.0) or 0.0) > 0:
        return False  # Color blend is CPU-only (preview parity)
    return str(_get(p, "method", "") or "").lower() in _GPU_MAPS


#: GPU post-FX candidates (F4 subset): stack id -> shader order slot id.
#: border/haltone/slice/wave/chroma/pasteup stay CPU (resize, pattern or
#: roll geometry baked per-frame); RNG/codec/blur effects are CPU-locked
#: per SRS §3. `supports_post` is all-or-nothing over ACTIVE entries.
GPU_POST_IDS: dict[str, int] = {
    "vignette": 0, "scanlines": 1, "grille": 2, "letterbox": 3,
    "fade": 4, "split_tone": 5, "gradient_map": 6,
}


def _f(p, key: str) -> float:
    try:
        return float(_get(p, key, 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _i(p, key: str) -> int:
    try:
        return int(_get(p, key, 0) or 0)
    except (TypeError, ValueError):
        return 0


def _fx_active(fid: str, p) -> bool:
    """Mirror of fx_dispatch neutral guards: entry would change pixels."""
    if fid == "gradient_map":
        from app.grade import normalize_stops

        return len(normalize_stops(_get(p, "gradient_stops", None) or [])) >= 2
    if fid == "glow":
        return _f(p, "glow_radius") > 0 and _f(p, "glow_intensity") > 0
    if fid == "pasteup":
        mode = str(_get(p, "paste_mode", "off") or "off")
        return mode not in ("off", "") and _f(p, "paste_opacity") > 0
    if fid in ("split_tone", "fade", "vignette", "grain", "dust", "mosh",
               "jpeg", "post_blur"):
        return _f(p, fid) > 0
    if fid in ("scanlines", "halftone", "border", "letterbox", "pixelsort",
               "wave", "post_sharpen"):
        return _i(p, fid) != 0
    if fid == "grille":
        return _i(p, "grille") in (2, 3)
    if fid == "chroma":
        return _i(p, "glitch_chroma") != 0
    if fid == "slice":
        return _i(p, "glitch_slice_bands") != 0
    return True  # unknown effect: assume active (safe CPU fallback)


def _post_entries(p) -> list[dict]:
    from app.fx_stack import normalize_stack

    return [e for e in normalize_stack(_get(p, "fx_stack", None))
            if e.get("enabled", True)]


def supports_post(p) -> bool:
    """True when every ACTIVE stack entry is a GPU post candidate (F4).

    Neutral entries (param off, legacy full-enabled stacks) do not
    block; gradient ramps over 8 stops stay CPU (shader LUT cap).
    """
    for entry in _post_entries(p):
        fid = entry["id"]
        if fid in GPU_POST_IDS:
            if fid == "gradient_map" and _fx_active(fid, p):
                from app.grade import normalize_stops

                stops = normalize_stops(_get(p, "gradient_stops", None) or [])
                if len(stops) > 8:
                    return False
            continue
        if _fx_active(fid, p):
            return False
    return True


def _post_has_work(p) -> bool:
    """Brand or any active candidate would change pixels."""
    from app.color import parse_hex

    if parse_hex(str(_get(p, "replace_color", "") or "")) is not None:
        return True
    return any(e["id"] in GPU_POST_IDS and _fx_active(e["id"], p)
               for e in _post_entries(p))


def _prog(name: str, frag: str):
    progs = getattr(_LOCAL, "progs", None)
    if progs is None:
        _LOCAL.progs = progs = {}
    if name not in progs:
        ctx = _LOCAL.ctx
        verts = np.array([-1.0, -1.0, 3.0, -1.0, -1.0, 3.0], dtype="f4")
        vbo = ctx.buffer(verts.tobytes())
        prog = ctx.program(vertex_shader=VERT_330, fragment_shader=frag)
        vao = ctx.vertex_array(prog, [(vbo, "2f", "in_vert")])
        progs[name] = (prog, vao, vbo)
    return progs[name]


def _upload_tex(w: int, h: int, data: bytes, components: int = 3, dtype: str = "f1"):
    """PIL bytes upload. dtype stays normalized (f1/f4): integer formats (u1)
    sampled with a float sampler read black, so never use them here."""
    tex = _LOCAL.ctx.texture((w, h), components, dtype=dtype)
    tex.filter = _upload_filter()
    tex.write(data)
    return tex


def _upload_filter():
    import moderngl

    return (moderngl.NEAREST, moderngl.NEAREST)


def _lut_mask(map_name: str, w: int, h: int, motif) -> np.ndarray:
    """Exact baked 0..255 float mask for float/RNG threshold maps."""
    import json

    from app.motif import normalize_config
    from app.ordered_maps import threshold_bias

    mkey = json.dumps(normalize_config(motif), sort_keys=True) if motif else ""
    key = (map_name, w, h, mkey)
    cache = _lut_cache()
    hit = cache.get(key)
    if hit is not None:
        return hit
    spread = float(np.clip(255.0 - abs(128.0 - 127.5) * 2.0, 32.0, 255.0))
    bias = threshold_bias(map_name, h, w, 128.0, 0, motif=motif)
    mask = ((bias / spread + 0.5) * 255.0).astype("f4")
    return cache.put(key, mask)


def _dither_pass(graded: Image.Image, k: dict, palette) -> Image.Image:
    """One GPU dither pass over an already graded canvas. Raises on GL errors."""
    import moderngl

    method = str(k.get("method", "bayer4") or "bayer4").lower()
    if method not in _GPU_MAPS:
        raise RuntimeError(f"unsupported dither method for GPU: {method!r}")
    map_id, cells = _GPU_MAPS[method]
    w, h = graded.size
    prog, vao, _vbo = _prog("dither", DITHER_330)
    # Uploaded PIL bytes are top-first: sample them unflipped.
    src = _upload_tex(w, h, graded.convert("RGB").tobytes())
    fbo = _LOCAL.ctx.simple_framebuffer((w, h))
    fbo.use()
    src.use(0)
    prog["u_image"].value = 0
    prog["u_h"].value = float(h)
    prog["u_w"].value = float(w)
    prog["u_flip"].value = 0.0
    prog["u_map"].value = map_id
    prog["u_cells"].value = float(cells or 0.0)
    prog["u_threshold"].value = float(k.get("threshold", 128.0))
    prog["u_phase"].value = float(int(k.get("phase", 0) or 0))
    # Every sampler stays explicitly bound: unbound samplers sharing unit 0
    # made the driver read black for u_image on some paths.
    if method in _BAKED:
        mask = _lut_mask(method, w, h, k.get("motif"))
        lut = _LOCAL.ctx.texture((w, h), 1, mask.tobytes(), dtype="f4")
        lut.filter = (moderngl.NEAREST, moderngl.NEAREST)
        lut.use(1)
        prog["u_baked"].value = 1.0
        prog["u_lutW"].value = float(w)
        prog["u_lutH"].value = float(h)
    else:
        _dummy_lut().use(1)
        prog["u_baked"].value = 0.0
        prog["u_lutW"].value = 1.0
        prog["u_lutH"].value = 1.0
    prog["u_lut"].value = 1
    if palette is None:
        prog["u_bw"].value = 1.0
        prog["u_paletteSize"].value = 2.0
        _dummy_palette().use(2)
    else:
        import struct

        cols = [(r / 255.0, g / 255.0, b / 255.0) for r, g, b in list(palette)[:16]]
        prog["u_bw"].value = 0.0
        prog["u_paletteSize"].value = float(len(cols))
        raw = b"".join(struct.pack("fff", r, g, b) for r, g, b in cols)
        raw += b"\x00" * (16 - len(cols)) * 12
        pal = _LOCAL.ctx.texture((16, 1), 3, raw, dtype="f4")
        pal.filter = (moderngl.NEAREST, moderngl.NEAREST)
        pal.use(2)
    prog["u_palette"].value = 2
    vao.render(mode=moderngl.TRIANGLES)
    back = fbo.read(components=3)
    return Image.frombytes("RGB", (w, h), back).transpose(Image.FLIP_TOP_BOTTOM)


def _render_spec_tail(spec, img: Image.Image) -> Image.Image:
    """Brand + ordered FX stack over a dithered image (CPU, suite code)."""
    from app.fx import replace_white
    from app.fx_dispatch import apply_fx as _apply_fx
    from app.fx_stack import normalize_stack

    out = img
    if getattr(spec, "replace_color", ""):
        out = replace_white(out, color=spec.replace_color)
    for entry in normalize_stack(getattr(spec, "fx_stack", None)):
        if entry.get("enabled", True):
            out = _apply_fx(spec, out, entry["id"])
    return out


def _gpu_post_pass(img: Image.Image, spec) -> Image.Image:
    """One-pass GPU brand+post tail. Raises on GL errors (CPU fallback)."""
    import moderngl
    import struct

    from app.color import parse_hex
    from app.grade import normalize_stops

    if not available():
        raise RuntimeError("GPU unavailable")
    w, h = img.size
    prog, vao, _vbo = _prog("postfx", POSTFX_330)
    src = _upload_tex(w, h, img.convert("RGB").tobytes())
    # Gradient LUT texture: (r, g, b, pos/100) rows, padded with repeats.
    stops = normalize_stops(getattr(spec, "gradient_stops", None) or [])
    rows = [(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0, p / 100.0)
            for p, c in stops]
    while len(rows) < 8:
        rows.append(rows[-1] if rows else (0.0, 0.0, 0.0, 1.0))
    raw = b"".join(struct.pack("ffff", *r) for r in rows[:8])
    gmap = _LOCAL.ctx.texture((8, 1), 4, raw, dtype="f4")
    gmap.filter = (moderngl.NEAREST, moderngl.NEAREST)
    fbo = _LOCAL.ctx.simple_framebuffer((w, h))
    fbo.use()
    src.use(0)
    prog["u_image"].value = 0
    gmap.use(1)
    prog["u_gmap"].value = 1
    prog["u_w"].value = float(w)
    prog["u_h"].value = float(h)
    brand = parse_hex(str(getattr(spec, "replace_color", "") or ""))
    prog["u_brandOn"].value = 1.0 if brand else 0.0
    if brand:
        prog["u_brand"].value = (brand[0] / 255.0, brand[1] / 255.0,
                                 brand[2] / 255.0)
    prog["u_vig"].value = float(getattr(spec, "vignette", 0.0) or 0.0) / 100.0
    prog["u_fade"].value = min(1.0, float(getattr(spec, "fade", 0.0) or 0.0) / 100.0)
    prog["u_split"].value = min(
        1.0, float(getattr(spec, "split_tone", 0.0) or 0.0) / 100.0)
    prog["u_scanEvery"].value = int(getattr(spec, "scanlines", 0) or 0)
    prog["u_grille"].value = int(getattr(spec, "grille", 0) or 0)
    bar = 0
    pct = int(getattr(spec, "letterbox", 0) or 0)
    if pct > 0:
        bar = max(1, round(h * min(25, pct) / 100.0))
    prog["u_bar"].value = int(bar)
    prog["u_ng"].value = int(len(stops))
    order = [GPU_POST_IDS[e["id"]] for e in _post_entries(spec)
             if e["id"] in GPU_POST_IDS and _fx_active(e["id"], spec)]
    for slot in range(7):
        prog[f"u_o{slot}"].value = int(order[slot]) if slot < len(order) else -1
    prog["u_on"].value = int(len(order))
    vao.render(mode=moderngl.TRIANGLES)
    back = fbo.read(components=3)
    return Image.frombytes("RGB", (w, h), back).transpose(Image.FLIP_TOP_BOTTOM)


def _spec_tail(spec, img: Image.Image) -> Image.Image:
    """Brand+stack: GPU post pass when all-or-nothing gate passes."""
    if supports_post(spec) and _post_has_work(spec):
        return _gpu_post_pass(img, spec)
    return _render_spec_tail(spec, img)


def render_proxy_kwargs(img: Image.Image, kwargs: dict,
                        max_side: int | None = None) -> Image.Image:
    """Full proxy chain: CPU grade, GPU dither, CPU brand/stack.

    Mirrors pipeline.render_spec stage order exactly (canvas -> drift ->
    pre -> grade -> dither(pixel-aware) -> brand -> stack); only the
    dither engine runs on the GPU. Raises on any GL failure.
    """
    return _run_chain(img, kwargs, full=False, max_side=max_side)


def render_full_kwargs(img: Image.Image, kwargs: dict) -> Image.Image:
    """Doc-size chain for Full stills: same stages, no 640px downscale
    and no pixel compensation (pixel units are source pixels at f=1.0).
    Display-only; export/batch/CLI/video stay on CPU. Raises on any
    GL failure so the caller falls back to the CPU full render.
    """
    return _run_chain(img, kwargs, full=True)


def _run_chain(img: Image.Image, kwargs: dict, full: bool,
               max_side: int | None = None) -> Image.Image:
    if not available():
        raise RuntimeError("GPU unavailable")
    if not supports(kwargs):
        raise RuntimeError("GPU dither does not cover this preset")
    from dataclasses import fields as _dc_fields

    from app.compose import compose_canvas
    from app.dither import _prepared
    from app.drift import apply_drift_loop
    from app.grade import gradient_map
    from app.grade import posterize as _grade_posterize
    from app.pipeline import RenderSpec, resolve_palette
    from app.render_params import apply_palette_depth
    from app.services.render_service import (
        PREVIEW_LONG_SIDE,
        compensate_preview_params,
        downscale_for_preview,
    )

    fields = [f.name for f in _dc_fields(RenderSpec) if f.name in kwargs]
    spec = RenderSpec(**{name: kwargs[name] for name in fields})
    if full:
        small, f = img, 1.0
        k = dict(kwargs)
    else:
        small, f = downscale_for_preview(img, max_side=max_side or PREVIEW_LONG_SIDE)
        k = compensate_preview_params(dict(kwargs), f)
    canvas = compose_canvas(small, spec, getattr(spec, "bg_image", None))
    if str(k.get("drift_pattern", "off") or "off") != "off" \
            and float(k.get("drift_amount", 0.0) or 0.0) > 0:
        if k.get("drift_progress") is not None:
            canvas = apply_drift_loop(canvas, pattern=str(k["drift_pattern"]),
                                      amount=float(k.get("drift_amount", 0.0)),
                                      progress=float(k["drift_progress"]),
                                      loops=float(k.get("drift_loops", 1.0) or 1.0))
        else:
            try:
                pos = max(0.0, min(100.0, float(k.get("drift_position", 50.0)))) / 100.0
            except (TypeError, ValueError):
                pos = 0.5
            canvas = apply_drift_loop(canvas, pattern=str(k["drift_pattern"]),
                                      amount=float(k.get("drift_amount", 0.0)),
                                      progress=pos, loops=1.0)
    if any(float(k.get(key, 0.0) or 0.0) for key in
           ("pre_blur", "pre_sharpen", "pre_hue", "pre_denoise", "pre_smooth")):
        from app.fx import apply_pre as _apply_pre

        canvas = _apply_pre(canvas, blur=float(k.get("pre_blur", 0.0) or 0.0),
                            sharpen=int(k.get("pre_sharpen", 0) or 0),
                            hue=float(k.get("pre_hue", 0.0) or 0.0),
                            denoise=int(k.get("pre_denoise", 0) or 0),
                            smooth=float(k.get("pre_smooth", 0.0) or 0.0))
    if k.get("duotone_dark") or k.get("duotone_light"):
        canvas = gradient_map(canvas, color_dark=str(k.get("duotone_dark", "")),
                              color_light=str(k.get("duotone_light", "")),
                              mid=float(k.get("duotone_mid", 50.0)))
    if int(k.get("posterize", 0) or 0) >= 2:
        canvas = _grade_posterize(canvas, levels=int(k.get("posterize")))
    pal, _label = resolve_palette(str(k.get("palette_name", "BW")),
                                  k.get("custom_palette"))
    if pal == "SOURCE":
        from app.palette_extract import extract_palette

        pal = extract_palette(canvas, n=int(k.get("palette_depth", 6) or 6))
    else:
        pal = apply_palette_depth(pal, int(k.get("palette_depth", 0) or 0))
    pixel = max(1, int(k.get("pixel_size", 1) or 1))
    adjusted = _prepared(canvas, pixel, k.get("adjust"))
    dithered = _dither_pass(adjusted, k, pal)
    if pixel > 1:
        dithered = dithered.resize((dithered.width * pixel, dithered.height * pixel),
                                   Image.NEAREST)
    return _spec_tail(spec, dithered)


def render_proxy_or_cpu(img: Image.Image, preset,
                        max_side: int | None = None) -> tuple[Image.Image, str]:
    """Proxy preview: GPU when supported and working, else CPU. Never raises."""
    from app.render_params import preset_to_render_kwargs
    from app.services.render_service import PREVIEW_LONG_SIDE, render_preview_small

    try:
        kwargs = preset_to_render_kwargs(preset)
    except Exception:  # noqa: BLE001
        kwargs = dict(preset) if isinstance(preset, dict) else {}
    if available() and supports(kwargs):
        try:
            return render_proxy_kwargs(img, kwargs, max_side=max_side), "GPU"
        except Exception:  # noqa: BLE001
            pass
    return render_preview_small(img, preset,
                                max_side=max_side or PREVIEW_LONG_SIDE), "CPU"


def render_full_or_cpu(img: Image.Image, preset) -> tuple[Image.Image, str]:
    """Full-res still preview: GPU when supported and working, else CPU.

    Display-only (export/batch/CLI/video never call this). Never raises.
    """
    from app.render_params import preset_to_render_kwargs
    from app.services.render_service import render_full

    try:
        kwargs = preset_to_render_kwargs(preset)
    except Exception:  # noqa: BLE001
        kwargs = dict(preset) if isinstance(preset, dict) else {}
    if available() and supports(kwargs):
        try:
            return render_full_kwargs(img, kwargs), "GPU"
        except Exception:  # noqa: BLE001
            pass
    return render_full(img, preset), "CPU"


def render_kwargs_or_cpu(img: Image.Image, kwargs: dict,
                         max_side: int | None = None) -> tuple[Image.Image, str]:
    """Dict-kwargs variant for the background worker. Never raises."""
    from app.pipeline import render
    from app.services.render_service import (
        PREVIEW_LONG_SIDE,
        compensate_preview_params,
        downscale_for_preview,
    )

    if available() and supports(kwargs):
        try:
            return render_proxy_kwargs(img, kwargs, max_side=max_side), "GPU"
        except Exception:  # noqa: BLE001
            pass
    small, f = downscale_for_preview(img, max_side=max_side or PREVIEW_LONG_SIDE)
    k = compensate_preview_params(dict(kwargs), f)
    return render(small, **k), "CPU"


__all__ = ["GPU_POST_IDS", "available", "render_kwargs_or_cpu",
           "render_proxy_or_cpu", "render_full_or_cpu",
           "render_proxy_kwargs", "render_full_kwargs", "supports",
           "supports_post", "clear_lut_cache"]
