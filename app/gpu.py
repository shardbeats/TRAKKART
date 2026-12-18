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

from app.gpu_shaders import DITHER_330, POSTFX_330, VERT_330, WARP_330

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


# H1 preview caches (proxy only): stage cache holds the pre-tail dithered
# image keyed like the CPU `_stage_key` (separate cache: GPU bases differ
# from CPU bases by <=1 LSB and must never poison CPU goldens); the final
# memo holds whole proxy results so exact A/B revisits are instant.
_GPU_CACHES: dict = {}
_GPU_CACHES_LOCK = threading.Lock()
_GPU_STAGE_CACHE_MAX = 2
_GPU_FINAL_CACHE_MAX = 4


def _gpu_cache(key: str, max_entries: int):
    with _GPU_CACHES_LOCK:
        cache = _GPU_CACHES.get(key)
        if cache is None:
            from app.services.render_service import PreviewCache

            cache = _GPU_CACHES[key] = PreviewCache(max_entries)
        return cache


def clear_gpu_caches() -> None:
    """Empty LUT + stage + final caches (used by `clear_preview_caches`)."""
    clear_lut_cache()
    with _GPU_CACHES_LOCK:
        caches = list(_GPU_CACHES.values())
    for cache in caches:
        cache.clear()


def _final_key(img: Image.Image, kwargs: dict, max_side: int | None) -> tuple:
    """Final-result memo key: hash of the proxy pixels + every kwarg.

    Hashes the downscaled proxy (cached) instead of sampling: the memo
    returns a whole image, so a sampled-key collision between two
    documents would show the wrong picture, not just a stale stage.
    """
    import hashlib

    from app.services.render_service import PREVIEW_LONG_SIDE, downscale_for_preview

    side = int(max_side or PREVIEW_LONG_SIDE)
    small, _f = downscale_for_preview(img, max_side=side)
    digest = hashlib.sha256(small.tobytes()).digest()
    items = tuple(sorted((str(k), repr(v)) for k, v in dict(kwargs).items()))
    return ((small.size, small.mode, side, digest), items)


def _gpu_stage_key(img: Image.Image, max_side: int, k: dict) -> tuple:
    """GPU stage key: like CPU `_stage_key` but over compensated kwargs.

    Separate cache from the CPU one on purpose: GPU bases differ from
    CPU bases by <=1 LSB and must never poison CPU goldens.
    """
    from dataclasses import fields as _dc_fields

    from app.pipeline import RenderSpec, base_key_fields
    from app.services.render_service import content_key

    names = {f.name for f in _dc_fields(RenderSpec)}
    spec = RenderSpec(**{name: k[name] for name in names if name in k})
    vals = []
    for f in base_key_fields(spec):
        try:
            vals.append(repr(getattr(spec, f, None)))
        except Exception:  # noqa: BLE001
            vals.append("<?>")
    return (content_key(img, int(max_side)), tuple(vals))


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


def supports_warp(p) -> bool:
    """G4 gate: GPU dither method + warp as the SOLE active liquid.

    Any other active liquid (goo/caustic/morpho/ink/water_oil) keeps
    the whole chain on CPU — the all-or-nothing rule of the F4 tail,
    applied to the pre-dither liquid slot.
    """
    if float(_get(p, "pre_warp", 0.0) or 0.0) <= 0:
        return False
    if any(float(_get(p, k, 0.0) or 0.0) > 0 for k in
           ("pre_goo", "pre_caustic", "pre_morpho", "pre_ink")):
        return False
    if str(_get(p, "liquid_method", "water") or "water") != "water":
        return False
    if float(_get(p, "color_blend", 0.0) or 0.0) > 0:
        return False
    return str(_get(p, "method", "") or "").lower() in _GPU_MAPS


def supports(p) -> bool:
    """GPU dither covers ordered/cmyk/edges; ED/hilbert/ascii stay on CPU."""
    if any(float(_get(p, k, 0.0) or 0.0) > 0 for k in
           ("pre_goo", "pre_caustic", "pre_morpho", "pre_ink")):
        return False  # liquids (warp excepted, G4) run pre-dither on CPU
    if str(_get(p, "liquid_method", "water") or "water") != "water":
        return False  # Water+Oil relief is CPU-only too
    if float(_get(p, "color_blend", 0.0) or 0.0) > 0:
        return False  # Color blend is CPU-only (preview parity)
    return str(_get(p, "method", "") or "").lower() in _GPU_MAPS


#: GPU post-FX candidates: stack id -> shader slot id. The tail runs one
#: pass per active entry (ping-pong FBOs), so rolls sample the previous
#: pass output and border can grow the canvas mid-stack (G3). Seeded
#: geometry (slice/wave offsets, paste textures) is baked on CPU into
#: LUT textures — no RNG in shader. RNG/codec/blur effects stay
#: CPU-locked per SRS §3. `supports_post` is all-or-nothing over ACTIVE.
GPU_POST_IDS: dict[str, int] = {
    "vignette": 0, "scanlines": 1, "grille": 2, "letterbox": 3,
    "fade": 4, "split_tone": 5, "gradient_map": 6,
    "slice": 7, "wave": 8, "chroma": 9, "halftone": 10, "pasteup": 11,
    "border": 12,
}
_PASTE_BLENDS = {"overlay": 0, "multiply": 1, "screen": 2}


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
    if fid == "halftone":
        return _i(p, "halftone") >= 3  # texture.halftone no-ops below 3
    if fid == "slice":
        # glitch.slice_shift no-ops with <2 bands or max_offset <= 0
        return _i(p, "glitch_slice_bands") >= 2 \
            and int(_get(p, "glitch_slice_max", 24) or 0) > 0
    if fid == "border":
        return _i(p, "border") > 0  # texture.border no-ops <= 0
    if fid in ("scanlines", "letterbox", "pixelsort",
               "wave", "post_sharpen"):
        return _i(p, fid) != 0
    if fid == "grille":
        return _i(p, "grille") in (2, 3)
    if fid == "chroma":
        return _i(p, "glitch_chroma") != 0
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


def _warp_field_offsets(k: dict, w: int, h: int):
    """Exact CPU warp offsets for the (preview-compensated) kwargs.

    Mirrors the warp call in app.liquids.apply_liquids param by param;
    the field itself comes from app.liquid_warp.warp_offsets, the same
    code the CPU remap uses — seeded noise stays on CPU, no RNG in GLSL.
    """
    from app.liquid_warp import warp_offsets

    env_raw = k.get("liquid_env")
    env = 1.0 if env_raw is None else max(0.0, min(1.0, float(env_raw)))
    progress = k.get("liquid_progress")
    progress = None if progress is None else float(progress)
    return warp_offsets(
        int(h), int(w),
        amount_px=float(k.get("pre_warp", 0.0) or 0.0) * env,
        scale=float(k.get("pre_warp_scale", 2.0) or 2.0),
        seed=int(k.get("warp_seed", 0x51A7) or 0),
        progress=progress,
        rise=float(k.get("pre_warp_rise", 0.0) or 0.0),
        drift=(1.0 if k.get("pre_warp_drift") is None
               else float(k.get("pre_warp_drift"))),
        twist=(1.0 if k.get("pre_warp_twist") is None
               else float(k.get("pre_warp_twist"))),
        twist_seed=k.get("twist_seed"))


def _gpu_warp_pass(img: Image.Image, k: dict) -> Image.Image:
    """GPU domain-warp over the canvas; identity cases return img as-is.

    The displacement field is baked on CPU and uploaded as an RG float
    texture (ox, oy in px); the shader resamples exactly like the CPU
    path (nearest half-even legacy, bilinear calm/rise). Raises on GL
    errors so the caller falls back to the CPU proxy.
    """
    import moderngl

    w, h = img.size
    got = _warp_field_offsets(k, w, h)
    if got is None:
        return img
    if not available():
        raise RuntimeError("GPU unavailable")
    oy, ox, bilinear = got
    prog, vao, _vbo = _prog("warp", WARP_330)
    src = _upload_tex(w, h, img.convert("RGB").tobytes())
    arr = np.stack([ox, oy], axis=-1).astype("f4")
    tex = _LOCAL.ctx.texture((w, h), 2, arr.tobytes(), dtype="f4")
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    fbo, out_tex = _new_fbo(w, h)
    try:
        fbo.use()
        src.use(0)
        prog["u_image"].value = 0
        tex.use(1)
        prog["u_offsets"].value = 1
        prog["u_w"].value = float(w)
        prog["u_h"].value = float(h)
        prog["u_bilinear"].value = 1 if bilinear else 0
        vao.render(mode=moderngl.TRIANGLES)
        back = fbo.read(components=3)
    finally:
        _release(fbo)
        _release(out_tex)
        _release(tex)
        _release(src)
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


def _slice_row_offsets(spec, h: int) -> np.ndarray:
    """Per-row slice offsets, exact mirror of glitch.slice_shift edges."""
    bands = _i(spec, "glitch_slice_bands")
    max_off = int(_get(spec, "glitch_slice_max", 24) or 0)
    seed = int(_get(spec, "glitch_slice_seed", 0x6A17) or 0)
    rng = np.random.default_rng(seed)
    picked = rng.integers(-max_off, max_off + 1, size=bands)
    edges = np.linspace(0, h, bands + 1).astype(int)
    rows = np.zeros(h, dtype=np.float32)
    for i in range(bands):
        rows[int(edges[i]):int(edges[i + 1])] = float(picked[i])
    return rows


def _wave_row_offsets(spec, w: int, h: int) -> np.ndarray:
    """Per-row wave offsets, exact mirror of glitch.wave (float32 sin)."""
    amp = min(30, _i(spec, "wave"))
    seed = int(_get(spec, "wave_seed", 0x9A9E) or 0)
    rng = np.random.default_rng(seed)
    phase = float(rng.uniform(0.0, 6.2831853))
    wave_len = max(32.0, w / 6.0)
    offs = (np.sin(np.arange(h, dtype=np.float32) / wave_len
                   * 6.2831853 + phase) * amp).astype(int)
    return offs.astype(np.float32)


def _offsets_texture(values: np.ndarray):
    import moderngl

    tex = _LOCAL.ctx.texture((len(values), 1), 1,
                             values.astype("f4").tobytes(), dtype="f4")
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    return tex


def _paste_texture(spec, w: int, h: int):
    """Baked pasteup texture (CPU seeded RNG) sampled per-pixel in shader."""
    import moderngl

    from app.pasteup import make_texture

    tex_arr = make_texture(h, w, mode=str(_get(spec, "paste_mode", "off") or "off"),
                           seed=int(_get(spec, "paste_seed", 0x9A57) or 0))
    gray = (tex_arr[..., 0] / 255.0).astype("f4")
    tex = _LOCAL.ctx.texture((w, h), 1, gray.tobytes(), dtype="f4")
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    return tex


def _gradient_texture(spec):
    import moderngl
    import struct

    from app.grade import normalize_stops

    stops = normalize_stops(getattr(spec, "gradient_stops", None) or [])
    rows = [(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0, p / 100.0)
            for p, c in stops]
    while len(rows) < 8:
        rows.append(rows[-1] if rows else (0.0, 0.0, 0.0, 1.0))
    raw = b"".join(struct.pack("ffff", *r) for r in rows[:8])
    tex = _LOCAL.ctx.texture((8, 1), 4, raw, dtype="f4")
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    return tex, len(stops)


def _new_fbo(w: int, h: int):
    import moderngl

    tex = _LOCAL.ctx.texture((w, h), 4)
    tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    return _LOCAL.ctx.framebuffer(color_attachments=[tex]), tex


def _letterbox_bar(spec, h: int) -> int:
    pct = int(getattr(spec, "letterbox", 0) or 0)
    return max(1, round(h * min(25, pct) / 100.0)) if pct > 0 else 0


def _border_px(spec) -> int:
    """Border width with the texture.border clamp (0 = off)."""
    return min(64, max(0, _i(spec, "border")))


def _border_color(spec) -> tuple[float, float, float]:
    """Border fill color 0..1; bad hex raises like texture.border."""
    from app.color import parse_hex

    rgb = parse_hex(str(_get(spec, "border_color", "#000000") or "#000000"))
    if rgb is None:
        raise ValueError(f"not #RRGGBB: {_get(spec, 'border_color', '')!r}")
    return rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0


def _set_post_uniforms(prog, spec, fid, out_w, out_h, src_w, src_h,
                       src_is_fbo, brand) -> None:
    """Uniforms for one post pass at the current canvas size."""
    prog["u_w"].value = float(out_w)
    prog["u_h"].value = float(out_h)
    prog["u_sw"].value = float(src_w)
    prog["u_sh"].value = float(src_h)
    prog["u_srcFlip"].value = 1.0 if src_is_fbo else 0.0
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
    prog["u_bar"].value = int(_letterbox_bar(spec, out_h))
    prog["u_chromaDx"].value = int(getattr(spec, "glitch_chroma", 0) or 0)
    prog["u_halftoneCell"].value = min(12, int(getattr(spec, "halftone", 0) or 0))
    prog["u_halftoneLines"].value = 1 if str(
        getattr(spec, "halftone_shape", "dots") or "dots") == "lines" else 0
    blend = str(getattr(spec, "paste_blend", "overlay") or "overlay")
    prog["u_blend"].value = _PASTE_BLENDS.get(blend, 0)
    prog["u_pasteOpacity"].value = min(
        100.0, max(0.0, float(getattr(spec, "paste_opacity", 0.0) or 0.0))) / 100.0
    if fid == "border":
        b = _border_px(spec)
        prog["u_off"].value = (float(b), float(b))
        prog["u_borderColor"].value = _border_color(spec)
    else:
        prog["u_off"].value = (0.0, 0.0)
        prog["u_borderColor"].value = (0.0, 0.0, 0.0)
    slot = GPU_POST_IDS[fid] if fid else -1
    for i in range(7):
        prog[f"u_o{i}"].value = int(slot) if i == 0 else -1
    prog["u_on"].value = 1 if fid else 0


def _entry_aux_textures(spec, fid, w: int, h: int):
    """(offsets_tex, paste_tex) bound for a roll/paste pass, else dummies."""
    if fid == "slice":
        return _offsets_texture(_slice_row_offsets(spec, h)), _dummy_tex((1, 1), 1)
    if fid == "wave":
        return _offsets_texture(_wave_row_offsets(spec, w, h)), _dummy_tex((1, 1), 1)
    if fid == "pasteup":
        return _dummy_tex((1, 1), 1), _paste_texture(spec, w, h)
    return _dummy_tex((1, 1), 1), _dummy_tex((1, 1), 1)


def _release(tex) -> None:
    try:
        tex.release()
    except Exception:  # noqa: BLE001
        pass


def _gpu_post_pass(img: Image.Image, spec, only_ids=None,
                   include_brand: bool = True) -> Image.Image:
    """Multi-pass GPU brand+post tail. Raises on GL errors (CPU fallback).

    One pass per active entry, ping-ponging FBO textures: rolls sample
    the previous pass output, and each pass runs at the canvas size
    current at that stack position (border growth, G3). Per-pass uint8
    quantization mirrors the CPU astype after every effect. `only_ids`
    restricts the run to one stack segment (H3); `include_brand=False`
    skips the pinned brand pass when the caller already applied it.
    """
    import moderngl

    from app.color import parse_hex

    if not available():
        raise RuntimeError("GPU unavailable")
    w, h = img.size
    prog, vao, _vbo = _prog("postfx", POSTFX_330)
    src = _upload_tex(w, h, img.convert("RGB").tobytes())
    gmap, n_stops = _gradient_texture(spec)
    prog["u_ng"].value = int(n_stops)
    brand = parse_hex(str(getattr(spec, "replace_color", "") or ""))
    entries = [e["id"] for e in _post_entries(spec)
               if e["id"] in GPU_POST_IDS and _fx_active(e["id"], spec)
               and (only_ids is None or e["id"] in only_ids)]
    passes = ([None] if brand and include_brand else []) + entries
    if not passes:
        return img
    src_w, src_h, src_is_fbo = w, h, False
    cur_w, cur_h = w, h
    last_fbo = None
    owned, owned_aux = [], []
    try:
        for fid in passes:
            if fid == "border":
                # Canvas grows at this stack position; later passes see
                # the expanded dims (letterbox %, centers, aux bakes).
                b = _border_px(spec)
                cur_w, cur_h = src_w + 2 * b, src_h + 2 * b
            fbo, out_tex = _new_fbo(cur_w, cur_h)
            owned.append((fbo, out_tex))
            fbo.use()
            src.use(0)
            prog["u_image"].value = 0
            gmap.use(1)
            prog["u_gmap"].value = 1
            offsets, paste = _entry_aux_textures(spec, fid, src_w, src_h)
            # Cache dummies are shared and must never be released.
            if offsets is not _dummy_tex((1, 1), 1):
                owned_aux.append(offsets)
            if paste is not _dummy_tex((1, 1), 1):
                owned_aux.append(paste)
            offsets.use(2)
            prog["u_offsets"].value = 2
            paste.use(3)
            prog["u_paste"].value = 3
            _set_post_uniforms(prog, spec, fid, cur_w, cur_h, src_w, src_h,
                               src_is_fbo, brand if fid is None else None)
            vao.render(mode=moderngl.TRIANGLES)
            src, last_fbo = out_tex, fbo
            src_w, src_h, src_is_fbo = cur_w, cur_h, True
    finally:
        back = last_fbo.read(components=3) if last_fbo is not None else None
        for fbo, tex in owned:
            _release(fbo)
            _release(tex)
        for tex in owned_aux:
            _release(tex)
        _release(gmap)
        if not src_is_fbo:
            _release(src)
    return Image.frombytes("RGB", (cur_w, cur_h), back).transpose(Image.FLIP_TOP_BOTTOM)


def _gpu_segment_ok(fid: str, spec) -> bool:
    """True when one active entry can run as a GPU post segment (H3)."""
    if fid not in GPU_POST_IDS or not _fx_active(fid, spec):
        return False
    if fid == "gradient_map":
        from app.grade import normalize_stops

        stops = normalize_stops(_get(spec, "gradient_stops", None) or [])
        if len(stops) > 8:
            return False
    return True


def _spec_tail(spec, img: Image.Image) -> Image.Image:
    """Brand+stack tail, segmented (H3).

    All-GPU stacks keep the single multi-pass fast path. Mixed stacks
    run maximal GPU-eligible stretches on the GPU and CPU-locked
    entries on the CPU, in stack order (readback/re-upload at segment
    boundaries, per-segment <=1 LSB like every GPU pass). Brand stays
    pinned before the stack: GPU when its hex parses, CPU otherwise.
    A GL failure inside a segment replays just that segment on CPU.
    """
    if supports_post(spec) and _post_has_work(spec):
        return _gpu_post_pass(img, spec)
    if not available():
        return _render_spec_tail(spec, img)
    from app.color import parse_hex
    from app.fx import replace_white
    from app.fx_dispatch import apply_fx as _apply_fx

    entries = _post_entries(spec)
    brand_hex = str(getattr(spec, "replace_color", "") or "")
    brand_rgb = parse_hex(brand_hex) if brand_hex else None
    if brand_rgb is None and not any(_gpu_segment_ok(e["id"], spec)
                                     for e in entries):
        return _render_spec_tail(spec, img)
    out = img
    if brand_hex:
        if brand_rgb is not None:
            try:
                out = _gpu_post_pass(out, spec, only_ids=(),
                                     include_brand=True)
            except Exception:  # noqa: BLE001
                out = replace_white(out, color=brand_hex)
        else:
            out = replace_white(out, color=brand_hex)

    def flush(segment, cur):
        if not segment:
            return cur
        try:
            return _gpu_post_pass(cur, spec, only_ids=tuple(segment),
                                  include_brand=False)
        except Exception:  # noqa: BLE001
            for fid in segment:
                cur = _apply_fx(spec, cur, fid)
            return cur

    segment: list[str] = []
    for entry in entries:
        fid = entry["id"]
        if _gpu_segment_ok(fid, spec):
            segment.append(fid)
        elif not _fx_active(fid, spec):
            continue  # neutral entry: no-op on either backend
        else:
            out = flush(segment, out)
            segment = []
            out = _apply_fx(spec, out, fid)
    return flush(segment, out)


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


def _run_base(small: Image.Image, spec, k: dict) -> Image.Image:
    """Pre-tail GPU base: canvas -> drift -> warp -> pre -> grade -> dither."""
    from app.compose import compose_canvas
    from app.dither import _prepared
    from app.drift import apply_drift_loop
    from app.grade import gradient_map
    from app.grade import posterize as _grade_posterize
    from app.pipeline import resolve_palette
    from app.render_params import apply_palette_depth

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
    # G4: warp is the only liquid supports() lets through; mirror the
    # render_base order here (drift -> liquids -> pre), GPU resample.
    if float(k.get("pre_warp", 0.0) or 0.0) > 0:
        canvas = _gpu_warp_pass(canvas, k)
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
    return dithered


def _run_chain(img: Image.Image, kwargs: dict, full: bool,
               max_side: int | None = None) -> Image.Image:
    if not available():
        raise RuntimeError("GPU unavailable")
    if not supports(kwargs):
        raise RuntimeError("GPU dither does not cover this preset")
    from dataclasses import fields as _dc_fields

    from app.pipeline import RenderSpec
    from app.services.render_service import (
        PREVIEW_LONG_SIDE,
        compensate_preview_params,
        downscale_for_preview,
    )

    fields = [f.name for f in _dc_fields(RenderSpec) if f.name in kwargs]
    spec = RenderSpec(**{name: kwargs[name] for name in fields})
    if full:
        return _spec_tail(spec, _run_base(img, spec, dict(kwargs)))
    side = int(max_side or PREVIEW_LONG_SIDE)
    small, f = downscale_for_preview(img, max_side=side)
    k = compensate_preview_params(dict(kwargs), f)
    # The tail must run on the COMPENSATED spec: passing the original spec
    # renders document-px radii (border/scanlines/...) at proxy scale, so
    # the GPU proxy disagreed with the CPU proxy (e.g. border 12px instead
    # of the rounded 3px at f=0.25). Mirror the CPU render_preview_small.
    spec_k = RenderSpec(**{name: k[name] for name in fields if name in k})
    cache = _gpu_cache("stage", _GPU_STAGE_CACHE_MAX)
    key = _gpu_stage_key(img, side, k)
    hit = cache.get(key)
    if hit is None:
        dithered = _run_base(small, spec_k, k)
        cache.put(key, dithered.copy())
    else:
        dithered = hit.copy()
    return _spec_tail(spec_k, dithered)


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
            final_cache = _gpu_cache("final", _GPU_FINAL_CACHE_MAX)
            fkey = _final_key(img, kwargs, max_side)
            memo = final_cache.get(fkey)
            if memo is not None:
                return memo.copy(), "GPU"
            out = render_proxy_kwargs(img, kwargs, max_side=max_side)
            final_cache.put(fkey, out.copy())
            return out, "GPU"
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
            final_cache = _gpu_cache("final", _GPU_FINAL_CACHE_MAX)
            fkey = _final_key(img, kwargs, max_side)
            memo = final_cache.get(fkey)
            if memo is not None:
                return memo.copy(), "GPU"
            out = render_proxy_kwargs(img, kwargs, max_side=max_side)
            final_cache.put(fkey, out.copy())
            return out, "GPU"
        except Exception:  # noqa: BLE001
            pass
    small, f = downscale_for_preview(img, max_side=max_side or PREVIEW_LONG_SIDE)
    k = compensate_preview_params(dict(kwargs), f)
    return render(small, **k), "CPU"


__all__ = ["GPU_POST_IDS", "available", "render_kwargs_or_cpu",
           "render_proxy_or_cpu", "render_full_or_cpu",
           "render_proxy_kwargs", "render_full_kwargs", "supports",
           "supports_post", "supports_warp", "clear_lut_cache",
           "clear_gpu_caches"]
