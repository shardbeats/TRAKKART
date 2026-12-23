"""Animation frame builders: still-based + particle dispatch (R2-anim).

Moved verbatim from app.gif (no logic change). app.gif re-exports
them so existing imports keep working.
"""

from __future__ import annotations

import math
import random as _random

from PIL import Image

from app.anim.io import _pingpong
from app.anim.limits import (GIF_LIST_MAX, GIF_MAX_SIDE, GIF_MIN_FRAMES, GIF_MODES,
                             MAX_MP4_FRAMES, MAX_TOTAL_FRAMES, MP4_STREAM_MAX)
from app.anim.plan import _check_gif_budget, _clamp_frames, plan_dissolve

# Human-facing labels + one-line explanations (ids stay stable for presets).
GIF_MODE_INFO: dict[str, tuple[str, str]] = {
    "phase": ("March",
              "Matrix march: the dither pattern crawls. Ordered methods only — "
              "frozen on error-diffusion (floyd, atkinson, …)."),
    "hue": ("Hue cycle",
            "Color wash: hue swings plus a soft light sweep. Every method."),
    "both": ("March + Hue",
             "Matrix march plus hue cycle and light sweep. "
             "March part needs an ordered method."),
    "glitch": ("CRT wobble",
               "Chroma shift + slice offset + wave. Moves on every method."),
    "crt": ("CRT drift",
            "Scanline roll + tracking wobble + chroma bleed over time. "
            "March part needs an ordered method (frozen on error-diffusion); "
            "roll/tracking/bleed move on every method."),
    "mix": ("Full mix",
            "March + hue + wobble + light sweep + grain shimmer. Maximum motion."),
    "dissolve": ("Disperse",
                 "Dither dots burst into particles and reassemble. Loop-perfect."),
    "morph": ("Morph A->B",
              "Disperse A, reassemble B through one particle cloud. Needs a second image."),
    "mod": ("CRT modulation",
            "One dither knob steps across the clip; everything else holds still. "
            "Pair it with glow and a Color tint."),
}


def mode_label(mode: str) -> str:
    return GIF_MODE_INFO.get(str(mode), ("?", ""))[0]


def mode_desc(mode: str) -> str:
    return GIF_MODE_INFO.get(str(mode), ("?", ""))[1]


def _resolve_anim_spec(preset, max_side=None, seed=None, wind=None, mode=None):
    """Shared preset -> engine spec for the 4 particle builders.

    Returns (side, method, threshold, pixel, seed_v, wind_v, mode_v).
    Defaults mirror the legacy engine (bayer8 / 128.0 / 1px / 0xD15C /
    (120, -40) / wind); unknown modes fall back to "wind" (legacy compat).
    """
    from app.particles.modes import DISINTEGRATE_MODES

    if preset is None:
        side = int(max_side or GIF_MAX_SIDE)
        method, threshold, pixel = "bayer8", 128.0, 1
    else:
        side = int(getattr(preset, "gif_size", GIF_MAX_SIDE) if max_side is None else max_side)
        method = str(getattr(preset, "method", "bayer8") or "bayer8")
        threshold = float(getattr(preset, "threshold", 128.0) or 128.0)
        pixel = max(1, int(getattr(preset, "pixel_size", 1) or 1))
    seed_v = 0xD15C if seed is None else int(seed)
    if preset is not None and seed is None:
        seed_v = int(getattr(preset, "dissolve_seed", seed_v) or seed_v)
    wind_v = (120.0, -40.0)
    if preset is not None and wind is None:
        wx = getattr(preset, "dissolve_wind_x", None)
        wy = getattr(preset, "dissolve_wind_y", None)
        if wx is not None and wy is not None:
            wind_v = (float(wx), float(wy))
    else:
        try:
            wind_v = (float(wind[0]), float(wind[1]))
        except (TypeError, ValueError, IndexError):
            wind_v = (120.0, -40.0)
    mode_v = "wind" if mode is None else str(mode)
    if preset is not None and mode is None:
        mode_v = str(getattr(preset, "dissolve_mode", mode_v) or mode_v)
    if mode_v not in DISINTEGRATE_MODES:
        mode_v = "wind"
    return side, method, threshold, pixel, seed_v, wind_v, mode_v


def _dissolve_style(preset) -> tuple[str, str]:
    """(stagger, ease) from a preset (F1 defaults = legacy: off/sine)."""
    from app.disintegrate import EASE_MODES, STAGGER_MODES

    st = str(getattr(preset, "dissolve_stagger", "off") or "off") if preset is not None else "off"
    ez = str(getattr(preset, "dissolve_ease", "sine") or "sine") if preset is not None else "sine"
    return (st if st in STAGGER_MODES else "off", ez if ez in EASE_MODES else "sine")


def _dissolve_tint(preset) -> float:
    """Source-color dot tint 0..1 (F4, default 0 = legacy BW)."""
    if preset is None:
        return 0.0
    return min(1.0, max(0.0, float(getattr(preset, "dissolve_tint", 0.0) or 0.0)))


def _dissolve_path(preset) -> str:
    """Travel flourish (F3 path, default pour = straight lerp)."""
    if preset is None:
        return "pour"
    from app.disintegrate import MORPH_PATHS

    p = str(getattr(preset, "dissolve_path", "pour") or "pour")
    return p if p in MORPH_PATHS else "pour"


def _dissolve_trail(preset) -> int:
    """Ghost-dot trail frames 0..8 (F5, default 0 = legacy)."""
    if preset is None:
        return 0
    from app.disintegrate import MAX_TRAIL

    return max(0, min(MAX_TRAIL, int(getattr(preset, "dissolve_trail", 0) or 0)))


def _dissolve_match(preset) -> str:
    """Travel pairing (F3 match, default smooth = organic pour)."""
    if preset is None:
        return "morton"
    from app.disintegrate import MATCH_MODES

    m = str(getattr(preset, "dissolve_match", "smooth") or "smooth")
    return m if m in MATCH_MODES else "smooth"


def _dissolve_dot_shape(preset) -> str:
    """Dot raster shape (F2, default square = legacy kxk blocks)."""
    if preset is None:
        return "square"
    from app.disintegrate import DOT_SHAPES

    s = str(getattr(preset, "dissolve_dot_shape", "square") or "square")
    return s if s in DOT_SHAPES else "square"


def _dissolve_shade(preset) -> bool:
    """Heckel dot-size by darkness (F6, default off = uniform swell)."""
    if preset is None:
        return False
    return bool(getattr(preset, "dissolve_shade", False))


def _dissolve_paint(preset):
    """Palette inks for morph following (F7) or None (legacy BW).

    Mirrors separations.effective_palette resolution (custom > SOURCE
    extract > named + depth) but returns None for the BW fast path so
    the legacy engine stays byte-identical. "SOURCE" defers extraction
    to the engine (per fitted image).
    """
    if preset is None:
        return None
    from app.pipeline import resolve_palette
    from app.render_params import apply_palette_depth, normalize_palette_depth

    try:
        pal, _ = resolve_palette(str(getattr(preset, "palette", "SLIME") or "SLIME"),
                                 getattr(preset, "custom_palette", None))
    except ValueError:
        return None  # degenerate custom strip (e.g. 1 color): BW fallback
    if pal is None:
        return None
    if pal == "SOURCE":
        return "SOURCE"
    depth = normalize_palette_depth(int(getattr(preset, "palette_depth", 0) or 0))
    inks = [tuple(max(0, min(255, int(c))) for c in col)
            for col in apply_palette_depth([tuple(c) for c in pal], depth)]
    return inks or None


def _dissolve_adjust(preset):
    """IMAGE adjust for the morph engine (None = legacy identical)."""
    if preset is None:
        return None
    try:
        return preset.adjust()
    except Exception:  # noqa: BLE001
        return None


def gif_frames(
    img: Image.Image,
    preset,
    frames: int = 6,
    mode: str = "both",
    max_side: int | None = None,
    pingpong: bool | None = None,
    img_b: Image.Image | list | None = None,
    fps: int | None = None,
    envelopes=None,
    gpu_export: bool = False,
    cancel=None,
    fx_cache=None,
) -> list[Image.Image]:
    """Build frames from the still image using pipeline render() + post anim.

    `max_side`/`pingpong` default to the preset values (gif_size/gif_pingpong)
    so batch + UI + service share the same look without extra plumbing.
    Unknown modes fall back to "both" (legacy compat).
    Animation comes from phase march + hue cycle + light sweep +
    glitch wobble + drift;
    every frame is deterministic (seed + frame index, no random).
    dissolve/morph dispatch to the particle engine (morph without img_b
    falls back to a dissolve of img so strict 0=off still holds).
    `fps` only sets hold durations (dissolve/morph end-holds, LIQUID
    joint-hold; uniform fps playback); transition frames ignore it.
    `envelopes` (session-only, never in presets) modulates motion_amount,
    drift_amount and grain over t=i/n; empty/None renders byte-identical.
    `gpu_export` (G8 opt-in, default off) renders plain-mode frames via
    the GPU full chain where supported, CPU per frame otherwise;
    dissolve/morph stay on CPU either way.
    `cancel` is an optional callable checked between frames; a truthy
    result aborts the render and returns the partial list (preview only).
    `fx_cache` is an optional preview-only FX prefix cache (None = plain
    apply_stack, the byte-identical export/batch/CLI default).
    """
    if cancel is not None and cancel():
        return []
    if mode not in GIF_MODES:
        mode = "both"
    if mode == "dissolve":
        return gif_dissolve_frames(img, preset, frames=frames,
                                   max_side=max_side, pingpong=pingpong, fps=fps)
    if mode == "morph":
        if img_b is None:
            return gif_dissolve_frames(img, preset, frames=frames,
                                       max_side=max_side, pingpong=pingpong, fps=fps)
        return gif_morph_frames(img, img_b, preset, frames=frames,
                                max_side=max_side, pingpong=pingpong, fps=fps)
    # Non-particle modes render the still pipeline per frame (no holds):
    # total = n frames, so Length = n / fps. n caps at the GIF list cap
    # (preview + GIF + MP4 share the list path here; particle MP4 streams
    # long clips instead). Sacred Length sets n = L x fps upstream.
    try:
        n_req = int(frames)
    except (TypeError, ValueError):
        n_req = GIF_MIN_FRAMES
    if n_req > GIF_LIST_MAX:
        raise ValueError(
            f"GIF needs {n_req}f (list max {GIF_LIST_MAX}): shorten Length "
            f"or shrink canvas — FPS stays")
    n = max(GIF_MIN_FRAMES, min(GIF_LIST_MAX, n_req))
    side = int(getattr(preset, "gif_size", GIF_MAX_SIDE) if max_side is None else max_side)
    pp = bool(getattr(preset, "gif_pingpong", False)) if pingpong is None else bool(pingpong)
    # Canvas cover first at full magnitude, then fit: cropping the fitted
    # image shrank wide sources to the short side (square doc from a wide
    # still came out short-side sized instead of canvas sized). Same
    # framing the dissolve/morph path already uses (_canvas_a).
    small = _canvas_a(img, preset, side)
    # RAM guard (honest, never silent): pre-check at fitted dims, exact
    # post-hold check below counts ping-pong doubling (the transient peak).
    _check_gif_budget(n, small.width, small.height)
    out = list(iter_plain_frames(
        img, preset, n, mode, max_side, fps, envelopes, hold_cap=GIF_LIST_MAX,
        _small=small, gpu_export=bool(gpu_export), cancel=cancel,
        fx_cache=fx_cache))
    total = len(out)
    if pp and total > 2:
        total = total * 2 - 2
    if out:
        _check_gif_budget(total, out[0].width, out[0].height)
    if pp:
        out = _pingpong(out)
    return out


def iter_gif_frames(
    img: Image.Image,
    preset,
    frames: int = 6,
    mode: str = "both",
    max_side: int | None = None,
    pingpong: bool | None = None,
    img_b: Image.Image | list | None = None,
    fps: int | None = None,
    envelopes=None,
):
    """Stream `gif_frames` pixels without materializing the list (F2b).

    Same pixels as `gif_frames(..., pingpong=False)` for the same inputs.
    The GIF budget (frame cap + RAM pre-check at fitted dims) is enforced
    before the first frame is yielded, so an over-budget request fails
    before allocating anything. Ping-pong needs the reversed list, so it
    raises ValueError here: callers that accept a stream must opt out
    (the MP4 long-clip precedent); list callers keep `gif_frames`.
    """
    if mode not in GIF_MODES:
        mode = "both"
    pp = bool(getattr(preset, "gif_pingpong", False)) if pingpong is None else bool(pingpong)
    if mode == "dissolve":
        if pp:
            raise ValueError(
                "pingpong streaming needs the whole frame list in RAM: "
                "use gif_frames for the list path or pingpong=False")
        yield from iter_dissolve_frames(img, preset, frames=frames,
                                        max_side=max_side, fps=fps,
                                        cap=MAX_TOTAL_FRAMES)
        return
    if mode == "morph":
        if pp:
            raise ValueError(
                "pingpong streaming needs the whole frame list in RAM: "
                "use gif_frames for the list path or pingpong=False")
        if img_b is None:
            yield from iter_dissolve_frames(img, preset, frames=frames,
                                            max_side=max_side, fps=fps,
                                            cap=MAX_TOTAL_FRAMES)
        else:
            yield from iter_morph_frames(img, img_b, preset, frames=frames,
                                         max_side=max_side, fps=fps,
                                         cap=MAX_TOTAL_FRAMES)
        return
    if pp:
        raise ValueError(
            "pingpong streaming needs the whole frame list in RAM: "
            "use gif_frames for the list path or pingpong=False")
    try:
        n_req = int(frames)
    except (TypeError, ValueError):
        n_req = GIF_MIN_FRAMES
    if n_req > GIF_LIST_MAX:
        raise ValueError(
            f"GIF needs {n_req}f (list max {GIF_LIST_MAX}): shorten Length "
            f"or shrink canvas — FPS stays")
    n = max(GIF_MIN_FRAMES, min(GIF_LIST_MAX, n_req))
    side = int(getattr(preset, "gif_size", GIF_MAX_SIDE) if max_side is None else max_side)
    small = _canvas_a(img, preset, side)
    _check_gif_budget(n, small.width, small.height)
    yield from iter_plain_frames(
        img, preset, n, mode, max_side, fps, envelopes, hold_cap=GIF_LIST_MAX,
        _small=small)


def mod_threshold(base: float, step: float, amount: float, i: int, n: int) -> float:
    """Frame `i` of a `mod` clip: total `step` travel across n frames, clamped."""
    span = max(1, int(n) - 1)
    delta = float(step) * float(amount) * (float(i) / float(span))
    return min(255.0, max(0.0, float(base) + delta))


#: Fields masked out of the per-export base key when the drift block can
#: never run (`render_base` guards on pattern != "off" and amount > 0).
_DRIFT_FIELDS = frozenset(
    ("drift_pattern", "drift_amount", "drift_progress", "drift_seed",
     "drift_loops", "drift_position"))
#: Fields masked when no liquid block can run (each `apply_liquids` block
#: guards on its amount > 0, water_oil on the method). Their amounts stay
#: in the key, so toggling a liquid still busts the cache.
_LIQUID_INERT_FIELDS = frozenset(
    ("liquid_progress", "liquid_env", "goo_seed", "caustic_seed",
     "morpho_seed", "ink_seed", "warp_seed", "twist_seed", "mix_seed"))


def _anim_base_key(spec) -> tuple:
    """Single-export stage-cache key (F2c), mirroring render_service.

    `base_key_fields` values via repr, with inert drift/liquid fields
    masked constant: when those blocks cannot run, per-frame progress or
    random seeds must not bust (or falsely share) the base.
    """
    from app.pipeline import base_key_fields

    def _pos(name: str) -> bool:
        try:
            return float(getattr(spec, name, 0.0) or 0.0) > 0
        except (TypeError, ValueError):
            return False

    drift_off = (str(getattr(spec, "drift_pattern", "off") or "off") == "off"
                 or not _pos("drift_amount"))
    liquids_off = (not _pos("pre_goo") and not _pos("pre_caustic")
                   and not _pos("pre_warp") and not _pos("pre_morpho")
                   and not _pos("pre_ink")
                   and str(getattr(spec, "liquid_method", "water") or "water") != "water_oil")
    vals = []
    for f in base_key_fields(spec):
        if drift_off and f in _DRIFT_FIELDS:
            vals.append("<drift-off>")
            continue
        if liquids_off and f in _LIQUID_INERT_FIELDS:
            vals.append("<liquid-off>")
            continue
        try:
            vals.append(repr(getattr(spec, f, None)))
        except Exception:  # noqa: BLE001
            vals.append("<?>")
    return tuple(vals)


def iter_plain_frames(img: Image.Image, preset, n: int, mode: str = "both",
                      max_side: int | None = None, fps: int | None = None,
                      envelopes=None, hold_cap: int | None = None,
                      _small: Image.Image | None = None,
                      gpu_export: bool = False, cancel=None, fx_cache=None):
    """Stream plain-mode frames without the list (MP4-long path).

    Same pixels as `gif_frames` for the same inputs (no full-random flags):
    `gif_frames` is `list()` over this plus budget guard plus ping-pong.
    Forward-only plus liquid-hold pauses (long-clip precedent: no
    ping-pong expansion on streams); MP4 reuses the GIF list only when
    one is built, never the other way around.
    `_small` reuses an already-fitted canvas (gif_frames shares its own
    so `_canvas_a` runs once per export, not twice).
    `gpu_export` (G8 opt-in, default off = CPU bytes) tries the GPU
    full chain per frame (`render_full_kwargs` on the fitted canvas)
    and falls back to the CPU base+stack path on any miss/failure;
    the per-frame glitch/crt/grain/dust post steps stay CPU either way.
    """
    from app.ordered_maps import march_offset
    from app.render_params import normalize_scanlines, normalize_slice_bands

    if mode not in GIF_MODES:
        mode = "both"
    try:
        total_n = max(GIF_MIN_FRAMES, int(n))
    except (TypeError, ValueError):
        total_n = GIF_MIN_FRAMES
    n = total_n
    side = int(getattr(preset, "gif_size", GIF_MAX_SIDE) if max_side is None else max_side)
    if _small is not None:
        small = _small
    else:
        small = _canvas_a(img, preset, side)
    try:
        from app.envelopes import frame_values as _env_vals
        from app.envelopes import normalize_envelopes as _norm_env

        _env = _norm_env(envelopes)
        _env_on = bool(_env)
    except Exception:  # noqa: BLE001
        _env, _env_on = {}, False
    from app.modulation import apply_values_to_kwargs, base_from_kwargs, normalize_mod, resolve_modulation
    from app.pipeline import RenderSpec, apply_stack, render_base
    from app.render_params import preset_to_render_kwargs

    base_kwargs = preset_to_render_kwargs(preset, mod_t=None)
    # Matrix base: kwargs values before neutralization (grain/dust/glitch
    # are zeroed below for the anim envelopes, not for the matrix).
    mod_base = base_from_kwargs(base_kwargs)
    # `small` already carries the document framing (canvas + cover + focus/
    # zoom via `_canvas_a`). The pipeline frames again in `to_canvas`, so the
    # framing fields are neutralized here: applying them twice zoomed the
    # subject by zoom^2 and shifted it off-center (Adjust crop mismatch).
    base_kwargs["crop_mode"] = "cover"
    base_kwargs["focus_x"] = 50.0
    base_kwargs["focus_y"] = 50.0
    base_kwargs["crop_zoom"] = 1.0
    base_hue = float(preset.pre_hue)
    base_chroma = int(getattr(preset, "glitch_chroma", 0) or 0)
    base_bands = normalize_slice_bands(int(getattr(preset, "glitch_slice_bands", 0) or 0))
    base_max = int(getattr(preset, "glitch_slice_max", 24) or 0)
    base_wave = int(getattr(preset, "wave", 0) or 0)
    base_mosh = float(getattr(preset, "mosh", 0.0) or 0.0)
    base_grain = float(getattr(preset, "grain", 0.0) or 0.0)
    base_dust = float(getattr(preset, "dust", 0.0) or 0.0)
    base_amt = min(3.0, max(0.0, float(getattr(preset, "motion_amount", 1.0) or 0.0)))
    # `motion_amount` is Preset-only (absent from RenderSpec/kwargs).
    mod_base["motion_amount"] = base_amt
    _mod = normalize_mod(getattr(preset, "mod", None))
    base_drift_amt = float(getattr(preset, "drift_amount", 0.0) or 0.0)
    base_mod_step = float(getattr(preset, "mod_step", 6.0) or 0.0)
    want_phase = mode in ("phase", "both", "glitch", "mix", "crt")
    want_hue = mode in ("hue", "both", "mix")
    want_glitch = mode in ("glitch", "mix")
    want_crt = mode == "crt"
    want_mod = mode == "mod"
    base_scan = 0
    if want_crt:
        base_scan = normalize_scanlines(int(getattr(preset, "scanlines", 0) or 0))
    want_sheen = mode in ("hue", "both", "mix")
    base_kwargs["glitch_chroma"] = 0
    base_kwargs["glitch_slice_bands"] = 0
    base_kwargs["wave"] = 0
    base_kwargs["mosh"] = 0.0
    base_kwargs["grain"] = 0.0
    base_kwargs["dust"] = 0.0
    if want_crt:
        base_kwargs["scanlines"] = 0
    march_method = str(getattr(preset, "method", "bayer4"))
    try:
        _spd = int(getattr(preset, "liquid_speed", 1) or 1)
    except (TypeError, ValueError):
        _spd = 1
    if _spd not in (1, 2, 3, 4):
        _spd = 1
    _hold_s = max(0.0, min(3.0, float(getattr(preset, "liquid_hold", 0.0) or 0.0)))
    if want_mod:
        _hold_s = 0.0  # `mod` is a pure n-frame ramp: no liquid hold copies

    # Call-invariant prefix: everything not depending on `i` is
    # resolved once here; `_one` only applies what varies per frame
    # (drift/liquid/hue/phase/dither/sheen-lift). Byte-identical by
    # construction: same op order, same values.
    import numpy as _np

    from app.liquid_fields import LIQUID_RANDOM_SEEDS as _RAND_SEEDS
    from app.liquid_fields import liquid_frac as _liquid_frac

    liquid_flow_v = str(getattr(preset, "pre_liquid_flow", "sine") or "sine")
    liquid_speed_v = getattr(preset, "liquid_speed", 1)
    glitch_slice_seed_v = int(getattr(preset, "glitch_slice_seed", 0x6A17) or 0)
    wave_seed_v = int(getattr(preset, "wave_seed", 0x9A9E) or 0)
    grain_seed_v = int(getattr(preset, "grain_seed", 0x7A4B) or 0)
    dust_seed_v = int(getattr(preset, "dust_seed", 0xD57) or 0)
    _warp_calm = float(getattr(preset, "pre_warp_rise", 0.0) or 0.0) > 0.0
    _rand_flags = tuple((_flag, _attr) for _flag, _attr in _RAND_SEEDS
                        if getattr(preset, _flag, False))
    if want_glitch or want_crt:
        from app.glitch import chromatic_aberration as _chroma_fn
        from app.glitch import wave_loop as _wave_fn
    if want_glitch:
        from app.glitch import slice_shift_loop as _slice_fn
        from app.mosh import MOSH_MODES as _MOSH_MODES
        from app.mosh import apply_mosh as _mosh_fn

        mosh_mode_v = str(getattr(preset, "mosh_mode", "blocks") or "blocks")
        if mosh_mode_v not in _MOSH_MODES:
            mosh_mode_v = "blocks"
        mosh_seed_v = int(getattr(preset, "mosh_seed", 0) or 0)
        mosh_size_v = int(getattr(preset, "mosh_size", 100) or 100)
    if want_crt:
        from app.fx import scanlines_roll as _scanlines_fn
        from app.glitch import tracking_wobble as _tracking_fn
    from app.fx import apply_grain as _grain_fn
    from app.texture import dust as _dust_fn
    _sheen_grids = {}
    # F2c single-entry stage cache: frames whose base-key matches reuse
    # the rendered base (apply_stack never mutates it, same contract as
    # the preview stage cache in services/render_service.py).
    _base_cache: dict = {"key": None, "base": None}
    # G8 opt-in GPU frame render (resolved once; per-frame gate below).
    _gpu_supports = _gpu_render_full = None
    _gpu_ok = False
    if gpu_export:
        try:
            from app import gpu as _gpu_mod

            _gpu_ok = bool(_gpu_mod.available())
            _gpu_supports = _gpu_mod.supports
            _gpu_render_full = _gpu_mod.render_full_kwargs
        except Exception:  # noqa: BLE001
            _gpu_ok = False

    def _sheen(frame: Image.Image, progress: float, amount: float, loops: float) -> Image.Image:
        """sheen_sweep con la grilla `d` precomputada una vez por dims."""
        try:
            p = float(progress) % 1.0
            n_loops = max(1, int(round(float(loops))))
        except (TypeError, ValueError):
            return frame
        arr = _np.asarray(frame.convert("RGB"), dtype=_np.float32)
        h, w = arr.shape[:2]
        key = (int(h), int(w))
        d = _sheen_grids.get(key)
        if d is None:
            ys, xs = _np.mgrid[0:h, 0:w].astype(_np.float32)
            d = (xs + ys) / float(w + h)
            _sheen_grids[key] = d
        pos = (p * n_loops % 1.0) * 1.5 - 0.25
        band = _np.exp(-((d - pos) / 0.18) ** 2)
        lift = 1.0 + (float(amount) / 100.0) * band
        arr *= lift[..., None]
        _np.clip(arr, 0, 255, out=arr)
        return Image.fromarray(arr.astype(_np.uint8))

    def _one(i: int):
        if want_mod:
            amt = base_amt
            drift_amt = base_drift_amt
            grain_base = float(base_grain or 0.0)
        elif _env_on:
            _fb = {"motion_amount": base_amt, "drift_amount": base_drift_amt,
                   "grain": float(base_grain or 0.0)}
            _v = _env_vals(_env, float(i) / float(n), _fb)
            amt = float(_v["motion_amount"])
            drift_amt = float(_v["drift_amount"])
            grain_base = float(_v["grain"])
        else:
            amt = base_amt
            drift_amt = base_drift_amt
            grain_base = float(base_grain or 0.0)
        # Loop-perfect loop time (t never reaches 1 in plain frames) and
        # one-shot progress; empty matrix -> {} -> locals untouched.
        t = float(i) / float(n)
        u = float(i) / float(n - 1) if n > 1 else 0.0
        mv = resolve_modulation(_mod, mod_base, t, u) if _mod else {}
        amt = mv.get("motion_amount", amt)
        drift_amt = mv.get("drift_amount", drift_amt)
        grain_base = mv.get("grain", grain_base)
        dust_base = mv.get("dust", base_dust)
        hue_base = mv.get("pre_hue", base_hue)
        kwargs = dict(base_kwargs)
        kwargs["drift_amount"] = drift_amt
        kwargs["phase"] = march_offset(march_method, i, n, amt) if want_phase else 0
        if want_mod:
            kwargs["threshold"] = mod_threshold(
                float(preset.threshold), base_mod_step, amt, i, n)
            kwargs["drift_progress"] = None
            kwargs["liquid_progress"] = None
            kwargs["liquid_env"] = None
        else:
            kwargs["drift_progress"] = float(i) / float(n)
            kwargs["liquid_progress"] = _liquid_frac(
                float(i) / float(n), flow=liquid_flow_v, speed=liquid_speed_v)
            for _flag, _seed_attr in _rand_flags:
                if _seed_attr == "warp_seed" and _warp_calm:
                    kwargs["twist_seed"] = _random.randint(0, 999999)
                else:
                    kwargs[_seed_attr] = _random.randint(0, 999999)
            if _hold_s <= 0.0:
                kwargs["liquid_env"] = 1.0
            else:
                _env_raw = float(i) / float(n - 1) if n > 1 else 0.0
                kwargs["liquid_env"] = abs(math.sin(math.pi * _spd * _env_raw))
        if want_hue:
            kwargs["pre_hue"] = hue_base + round(14.0 * amt * math.sin(2.0 * math.pi * i / n), 2)
        vals = {k: v for k, v in mv.items() if k not in
                ("motion_amount", "drift_amount", "grain", "dust") and not
                (want_hue and k == "pre_hue")}
        if vals:
            kwargs = apply_values_to_kwargs(kwargs, vals)
        spec = RenderSpec(**kwargs)
        frame = None
        if _gpu_ok:
            try:
                if _gpu_supports(kwargs):
                    frame = _gpu_render_full(small, kwargs)
            except Exception:  # noqa: BLE001
                frame = None
        if frame is None:
            _key = _anim_base_key(spec)
            if _key != _base_cache["key"]:
                _base_cache["base"] = render_base(small, spec)
                _base_cache["key"] = _key
            if fx_cache is not None:
                from app.services.render_service import apply_stack_cached

                frame = apply_stack_cached(_base_cache["base"], spec, _key,
                                           fx_cache)
            else:
                frame = apply_stack(_base_cache["base"], spec)
        ang = 2.0 * math.pi * i / n
        progress = float(i) / float(n)
        if want_sheen and amt > 0:
            frame = _sheen(frame, progress=progress,
                           amount=8.0 * amt, loops=max(1, int(round(amt))))
        if want_glitch:
            if base_chroma > 0:
                amp_c = int(base_chroma)
                dx = int(round(amp_c * amt * math.sin(ang)))
                if dx:
                    frame = _chroma_fn(frame, dx=dx)
            if base_bands >= 2 and base_max > 0:
                maxoff = int(round(float(base_max) * amt))
                if maxoff > 0:
                    frame = _slice_fn(frame, bands=int(base_bands), max_offset=maxoff,
                                      seed=glitch_slice_seed_v,
                                      progress=progress)
            if base_wave > 0:
                amp_w = int(round(float(base_wave) * amt))
                if amp_w > 0:
                    frame = _wave_fn(frame, amplitude=amp_w,
                                     seed=wave_seed_v,
                                     progress=progress)
            if base_mosh > 0:
                mosh_amt = base_mosh * amt * (0.6 + 0.4 * math.sin(ang + 1.0))
                frame = _mosh_fn(frame, mode=mosh_mode_v,
                                 amount=max(0.0, mosh_amt),
                                 seed=mosh_seed_v, size=mosh_size_v)
        if want_crt:
            if base_scan >= 2 and amt > 0:
                frame = _scanlines_fn(frame, every=int(base_scan),
                                      progress=progress)
            if base_bands >= 2 and base_max > 0:
                maxoff = int(round(float(base_max) * amt))
                if maxoff > 0:
                    frame = _tracking_fn(frame, max_offset=maxoff,
                                         progress=progress)
            if base_chroma > 0:
                dx = int(round(float(base_chroma) * amt * math.sin(ang)))
                if dx:
                    frame = _chroma_fn(frame, dx=dx)
            if base_wave > 0:
                amp_w = int(round(float(base_wave) * amt))
                if amp_w > 0:
                    frame = _wave_fn(frame, amplitude=amp_w,
                                     seed=wave_seed_v,
                                     progress=progress)
        if want_mod:
            if base_grain > 0 and amt > 0:
                frame = _grain_fn(frame, amount=float(base_grain) * amt,
                                  seed=grain_seed_v)
            if base_dust > 0 and amt > 0:
                frame = _dust_fn(frame, amount=float(base_dust) * amt,
                                 seed=dust_seed_v)
            return frame
        if mode == "mix":
            if grain_base > 0:
                g_eff = float(grain_base) * amt * (0.7 + 0.3 * math.sin(ang))
                frame = _grain_fn(frame, amount=max(0.0, g_eff), seed=grain_seed_v)
            if dust_base > 0:
                d_eff = float(dust_base) * amt * (0.7 + 0.3 * math.sin(ang))
                frame = _dust_fn(frame, amount=max(0.0, d_eff), seed=dust_seed_v)
        elif grain_base > 0 or dust_base > 0:
            if grain_base > 0:
                g_eff = float(grain_base) * amt * (0.7 + 0.3 * math.sin(ang))
                frame = _grain_fn(frame, amount=max(0.0, g_eff), seed=grain_seed_v)
            if dust_base > 0:
                d_eff = float(dust_base) * amt * (0.7 + 0.3 * math.sin(ang))
                frame = _dust_fn(frame, amount=max(0.0, d_eff), seed=dust_seed_v)
        return frame

    # Liquid hold pauses (same joints as the list path, one frame buffered).
    if fps is None:
        fps_v = int(getattr(preset, "gif_fps", 8) or 8) if preset is not None else 8
    else:
        fps_v = int(fps)
    fps_v = max(1, fps_v)
    _bursts = _spd
    hold_total = 0
    per: dict[int, int] = {}
    if _hold_s > 0.0:
        hold_room = int(MP4_STREAM_MAX if hold_cap is None else hold_cap)
        hold_total = min(int(round(_hold_s * fps_v)), max(0, hold_room - n))
        raw_joints = sorted({min(n - 1, int(round(j * (n - 1) / _bursts)))
                             for j in range(_bursts)})
        for ij in raw_joints:
            if ij == 0:
                continue
            _jr = float(ij) / float(n - 1) if n > 1 else 0.0
            if abs(math.sin(math.pi * _bursts * _jr)) <= 0.25:
                per[ij] = 0
        if hold_total > 0:
            base, rem = divmod(hold_total, len(per) + 1)
            for ij in per:
                per[ij] = base
    else:
        base, rem = 0, 0
    if cancel is not None and cancel():
        return
    first = _one(0)
    if hold_total > 0:
        for _ in range(base + rem):
            yield first
    if 0 in per:
        for _ in range(per[0]):
            yield first
    yield first
    for i in range(1, n):
        if cancel is not None and cancel():
            return
        frame = _one(i)
        if i in per:
            for _ in range(per[i]):
                yield first
        yield frame


def _canvas_a(img: Image.Image, preset, side: int) -> Image.Image:
    """A image for animation: composed canvas (background included) when preset.

    Uses the same `compose_canvas` as the still preview: the subject is
    composited over the configured background *before* dithering, so a
    transparent cutout animates with its layers instead of falling back to
    the RGB stored under alpha. Honors the IMAGE section framing
    (ratio/crop/focus/zoom) so A matches the still preview.
    """
    if preset is None:
        small = img.convert("RGB")
        r = side / max(small.width, small.height)
        if r < 1.0:
            small = small.resize((max(1, round(small.width * r)),
                                  max(1, round(small.height * r))), Image.BICUBIC)
        return small
    from app.compose import compose_canvas

    a = compose_canvas(img, preset, getattr(preset, "bg_image", None))
    r = side / max(a.width, a.height)
    if r < 1.0:
        a = a.resize((max(1, round(a.width * r)),
                      max(1, round(a.height * r))), Image.BICUBIC)
    return a


def _split_chain_entries(img_b) -> tuple[list, list]:
    """Normalize chain input to (images, per-image crop dicts).

    Accepts PIL images or {"img": PIL, "fx":.., "fy":.., "zoom":..} dicts
    (MORPH playlist entries). Crops default to center/no-zoom.
    """
    imgs, crops, _reps = _split_chain(img_b)
    return imgs, crops


def _split_chain(img_b) -> tuple[list, list, list]:
    """Normalize chain input to (images, per-image crop dicts, repeats).

    `repeat` per entry (>= 1, default 1) replays that leg; plain images
    repeat once.
    """
    if img_b is None:
        return [], [], []
    from app.compose import has_alpha

    items = list(img_b) if isinstance(img_b, list) else [img_b]
    imgs, crops, reps = [], [], []
    for it in items:
        if isinstance(it, dict):
            img = it.get("img")
            if img is None:
                continue
            crops.append({"fx": it.get("fx", 50.0), "fy": it.get("fy", 50.0),
                          "zoom": it.get("zoom", 1.0)})
            try:
                reps.append(max(1, min(8, int(it.get("repeat", 1) or 1))))
            except (TypeError, ValueError):
                reps.append(1)
        else:
            img = it
            crops.append({})
            reps.append(1)
        try:
            # Keep real alpha here: `_chain_bg` decides whether it is
            # composited over the configured background or flattened to
            # the legacy RGB path (no preset / opaque source).
            imgs.append(img if has_alpha(img) else img.convert("RGB"))
        except Exception:  # noqa: BLE001
            if crops:
                crops.pop()
                reps.pop()
    return imgs, crops, reps


def _chain_bg(others, preset, canvas: Image.Image):
    """Background for transparent chain slots (None = legacy RGB path).

    The base A is already composited; B/C slots keep their own crop, so
    they are fitted to A's canvas and then flattened over the same
    background the still would show.
    """
    if preset is None:
        return None
    from app.compose import build_background, has_alpha

    if not any(has_alpha(im) for im in others):
        return None
    return build_background(canvas.size, preset, getattr(preset, "bg_image", None))


def iter_dissolve_frames(img: Image.Image, preset=None, frames: int = 8,
                         max_side: int | None = None,
                         seed: int | None = None,
                         wind: tuple[float, float] | None = None,
                         mode: str | None = None, loops: float | None = None,
                         amount: float | None = None,
                         fps: int | None = None,
                         cap: int | None = None):
    """Yield dissolve frames one by one (streaming: O(1) RAM for long MP4).

    Same pixels as gif_dissolve_frames(pingpong=False). No ping-pong here:
    reversing a 3600-frame stream would need the whole list in RAM; short
    clips (<=256f) keep ping-pong via the list path.
    """
    from app.disintegrate import iter_dissolve

    if preset is not None:
        from app.modulation import resolve_preset

        preset = resolve_preset(preset, 0.0, 0.0)
    n = _clamp_frames(frames)
    side, method, threshold, pixel, seed_v, wind_v, mode_v = _resolve_anim_spec(
        preset, max_side, seed, wind, mode)
    stagger_v, ease_v = _dissolve_style(preset)
    dotsize_v = max(1, int(getattr(preset, "dissolve_dotsize", 1) or 1)) if preset is not None else 1
    loops_v = 1.0 if loops is None else float(loops)
    if preset is not None and loops is None:
        loops_v = float(getattr(preset, "dissolve_speed", getattr(preset, "drift_speed", loops_v)) or loops_v)
    amount_v = 1.0 if amount is None else float(amount)
    if preset is not None and amount is None:
        amount_v = float(getattr(preset, "dissolve_amount", amount_v))
    fps_v = max(1, int(fps if fps is not None else getattr(preset, "gif_fps", 8) if preset is not None else 8))
    # Hold-manda: dissolve_length ignored (Length is derived), no target pad
    plan = plan_dissolve(n, 1, fps_v,
                         float(getattr(preset, "dissolve_hold", 0.0) or 0.0) if preset is not None else 0.0,
                         None,  # Hold-manda: no Length pad
                         cap=cap if cap else MAX_MP4_FRAMES)
    a = _canvas_a(img, preset, side)
    yield from iter_dissolve(a, method=method, threshold=threshold,
                             pixel_size=pixel, frames=plan["n_trans"], seed=seed_v, wind=wind_v,
                             mode=mode_v, loops=loops_v, amount=amount_v,
                             max_side=side, hold_start=plan["hs"],
                             hold_end=plan["he"], stagger=stagger_v, ease=ease_v,
                             dotsize=dotsize_v, tint=_dissolve_tint(preset),
                             trail=_dissolve_trail(preset),
                             shade=_dissolve_shade(preset),
                             adjust=_dissolve_adjust(preset),
                             palette=_dissolve_paint(preset),
                             palette_depth=int(getattr(preset, "palette_depth", 0) or 0),
                             dot_shape=_dissolve_dot_shape(preset))


def _morph_loop(preset, loop: bool | None) -> bool:
    """Loop flag: explicit param wins, else the preset (default off)."""
    if loop is not None:
        return bool(loop)
    if preset is None:
        return False
    return bool(getattr(preset, "dissolve_loop", False))


def iter_morph_frames(img_a: Image.Image, img_b=None, preset=None,
                      frames: int = 8, max_side: int | None = None,
                      seed: int | None = None,
                      wind: tuple[float, float] | None = None,
                      mode: str | None = None,
                      amount: float | None = None,
                      fps: int | None = None,
                      cap: int | None = None,
                      loop: bool | None = None,
                      repeats: list[int] | None = None):
    """Yield morph chain frames one by one (streaming: O(1) RAM for long MP4)."""
    from app.disintegrate import iter_morph_chain

    if preset is not None:
        from app.modulation import resolve_preset

        preset = resolve_preset(preset, 0.0, 0.0)
    n = _clamp_frames(frames)
    side, method, threshold, pixel, seed_v, wind_v, mode_v = _resolve_anim_spec(
        preset, max_side, seed, wind, mode)
    stagger_v, ease_v = _dissolve_style(preset)
    dotsize_v = max(1, int(getattr(preset, "dissolve_dotsize", 1) or 1)) if preset is not None else 1
    travel_v = min(1.0, max(0.0, float(getattr(preset, "dissolve_travel", 1.0) or 0.0))) if preset is not None else 0.0
    amount_v = 1.0 if amount is None else float(amount)
    if preset is not None and amount is None:
        amount_v = float(getattr(preset, "dissolve_amount", amount_v))
    others, other_crops, entry_reps = _split_chain(img_b)
    if not others:
        yield from iter_dissolve_frames(img_a, preset, frames=n, max_side=side,
                                        seed=seed_v, wind=wind_v, mode=mode_v,
                                        amount=amount_v, fps=fps, cap=cap)
        return
    fps_v = max(1, int(fps if fps is not None else getattr(preset, "gif_fps", 8) if preset is not None else 8))
    # Hold-manda: dissolve_length ignored (Length is derived), no target pad
    loop_v = _morph_loop(preset, loop)
    plan = plan_dissolve(n, len(others), fps_v,
                         float(getattr(preset, "dissolve_hold", 0.0) or 0.0) if preset is not None else 0.0,
                         None,  # Hold-manda: no Length pad
                         cap=cap if cap else MAX_MP4_FRAMES, loop=loop_v)
    a = _canvas_a(img_a, preset, side)
    bg = _chain_bg(others, preset, a)
    if bg is None:
        others = [im.convert("RGB") for im in others]
    crops = [{}] + other_crops
    legs_n = len(others) + (1 if loop_v else 0)
    reps = list(repeats) if repeats else list(entry_reps)
    reps += [1] * (legs_n - len(reps))
    yield from iter_morph_chain([a] + others, method=method,
                                threshold=threshold, pixel_size=pixel, frames=plan["n_trans"],
                                seed=seed_v, wind=wind_v, mode=mode_v,
                                amount=amount_v, max_side=side,
                                hold_start=plan["hs"], hold_end=plan["he"],
                                hold_joint=plan["holds"][1:-1], crops=crops,
                                loop=loop_v, repeats=reps, stagger=stagger_v, ease=ease_v,
                                dotsize=dotsize_v, travel=travel_v,
                                bg=bg,
                                tint=_dissolve_tint(preset),
                                trail=_dissolve_trail(preset),
                                shade=_dissolve_shade(preset),
                                adjust=_dissolve_adjust(preset),
                                palette=_dissolve_paint(preset),
                                palette_depth=int(getattr(preset, "palette_depth", 0) or 0),
                                path=_dissolve_path(preset),
                                match=_dissolve_match(preset),
                                dot_shape=_dissolve_dot_shape(preset))


def gif_dissolve_frames(img: Image.Image, preset=None, frames: int = 8,
                        max_side: int | None = None,
                        pingpong: bool | None = None, seed: int | None = None,
                        wind: tuple[float, float] | None = None,
                        mode: str | None = None, loops: float | None = None,
                        amount: float | None = None,
                        fps: int | None = None,
                        cap: int | None = None) -> list[Image.Image]:
    """Particle disperse loop for one image (Fase 2, solo dispersion).

    Dithers once (preset method/threshold/pixel_size) then marches
    progress=i/n with a breathe envelope (assembled -> dispersed ->
    assembled, loop-perfect). Deterministic by seed. amount 0 returns
    n copies of the dithered still (strict 0=off). `fps` only sets end
    hold durations from dissolve_hold seconds. Reuses save_gif()
    and video_io.write_mp4() for export (same stem _gif.gif / _vid.mp4).
    """
    from app.disintegrate import dissolve_frames

    if preset is not None:
        from app.modulation import resolve_preset

        preset = resolve_preset(preset, 0.0, 0.0)
    n = _clamp_frames(frames)
    side, method, threshold, pixel, seed_v, wind_v, mode_v = _resolve_anim_spec(
        preset, max_side, seed, wind, mode)
    if preset is None:
        pp = bool(pingpong or False)
    else:
        pp = bool(getattr(preset, "gif_pingpong", False)) if pingpong is None else bool(pingpong)
    stagger_v, ease_v = _dissolve_style(preset)
    dotsize_v = max(1, int(getattr(preset, "dissolve_dotsize", 1) or 1)) if preset is not None else 1
    loops_v = 1.0 if loops is None else float(loops)
    if preset is not None and loops is None:
        loops_v = float(getattr(preset, "dissolve_speed", getattr(preset, "drift_speed", loops_v)) or loops_v)
    amount_v = 1.0 if amount is None else float(amount)
    if preset is not None and amount is None:
        amount_v = float(getattr(preset, "dissolve_amount", amount_v))
    fps_v = max(1, int(fps if fps is not None else getattr(preset, "gif_fps", 8) if preset is not None else 8))
    # Hold-manda: dissolve_length ignored (Length is derived), no target pad
    plan = plan_dissolve(n, 1, fps_v,
                         float(getattr(preset, "dissolve_hold", 0.0) or 0.0) if preset is not None else 0.0,
                         None,  # Hold-manda: no Length pad
                         cap=cap if cap else MAX_TOTAL_FRAMES)
    _check_gif_budget(plan["total"], side, side)  # approx (long side); exact check in save_gif
    a = _canvas_a(img, preset, side)
    out = dissolve_frames(a, method=method, threshold=threshold,
                          pixel_size=pixel, frames=plan["n_trans"], seed=seed_v, wind=wind_v,
                          mode=mode_v, loops=loops_v, amount=amount_v,
                          max_side=side, hold_start=plan["hs"], hold_end=plan["he"],
                          stagger=stagger_v, ease=ease_v, dotsize=dotsize_v,
                          tint=_dissolve_tint(preset),
                          trail=_dissolve_trail(preset),
                          shade=_dissolve_shade(preset),
                          adjust=_dissolve_adjust(preset),
                          palette=_dissolve_paint(preset),
                          palette_depth=int(getattr(preset, "palette_depth", 0) or 0),
                          dot_shape=_dissolve_dot_shape(preset))
    if pp:
        out = _pingpong(out)
    return out


def gif_morph_frames(img_a: Image.Image, img_b=None, preset=None,
                     frames: int = 8, max_side: int | None = None,
                     pingpong: bool | None = None, seed: int | None = None,
                     wind: tuple[float, float] | None = None,
                     mode: str | None = None,
                     amount: float | None = None,
                     fps: int | None = None,
                     cap: int | None = None,
                     loop: bool | None = None,
                     repeats: list[int] | None = None) -> list[Image.Image]:
    """Swap A -> B (-> C ...) through particle clouds (Fase 5 + v1.8 chain).

    img_b may be a single image or a list (chain A -> B -> C ..., capped
    at MAX_MORPH_IMAGES). Same dither engine for all images (preset
    method/threshold/pixel). Transition frames get a 2-per-leg floor
    so every form appears at least assembled (strict correctness); `fps`
    only sets end hold durations. Deterministic. With loop=True the last
    form morphs back into the first (closed loop, no hard cut, no
    ping-pong needed); without it use pingpong=True (A->B->A) for a
    seamless GIF loop.
    """
    from app.disintegrate import morph_chain_frames

    if preset is not None:
        from app.modulation import resolve_preset

        preset = resolve_preset(preset, 0.0, 0.0)
    n = _clamp_frames(frames)
    side, method, threshold, pixel, seed_v, wind_v, mode_v = _resolve_anim_spec(
        preset, max_side, seed, wind, mode)
    if preset is None:
        pp = bool(pingpong or False)
    else:
        pp = bool(getattr(preset, "gif_pingpong", False)) if pingpong is None else bool(pingpong)
    stagger_v, ease_v = _dissolve_style(preset)
    dotsize_v = max(1, int(getattr(preset, "dissolve_dotsize", 1) or 1)) if preset is not None else 1
    travel_v = min(1.0, max(0.0, float(getattr(preset, "dissolve_travel", 1.0) or 0.0))) if preset is not None else 0.0
    amount_v = 1.0 if amount is None else float(amount)
    if preset is not None and amount is None:
        amount_v = float(getattr(preset, "dissolve_amount", amount_v))
    others, other_crops, entry_reps = _split_chain(img_b)
    if not others:
        return gif_dissolve_frames(img_a, preset, frames=n, max_side=side,
                                   pingpong=pp, seed=seed_v, wind=wind_v,
                                   mode=mode_v, amount=amount_v, fps=fps,
                                   cap=cap)
    fps_v = max(1, int(fps if fps is not None else getattr(preset, "gif_fps", 8) if preset is not None else 8))
    # Hold-manda: dissolve_length ignored (Length is derived), no target pad
    loop_v = _morph_loop(preset, loop)
    plan = plan_dissolve(n, len(others), fps_v,
                         float(getattr(preset, "dissolve_hold", 0.0) or 0.0) if preset is not None else 0.0,
                         None,  # Hold-manda: no Length pad
                         cap=cap if cap else MAX_TOTAL_FRAMES, loop=loop_v)
    _check_gif_budget(plan["total"], side, side)  # approx (long side); exact check in save_gif
    a = _canvas_a(img_a, preset, side)
    bg = _chain_bg(others, preset, a)
    if bg is None:
        others = [im.convert("RGB") for im in others]
    crops = [{}] + other_crops
    legs_n = len(others) + (1 if loop_v else 0)
    reps = list(repeats) if repeats else list(entry_reps)
    reps += [1] * (legs_n - len(reps))
    out = morph_chain_frames([a] + others, method=method,
                             threshold=threshold, pixel_size=pixel, frames=plan["n_trans"],
                             seed=seed_v, wind=wind_v, mode=mode_v,
                             amount=amount_v, max_side=side,
                             hold_start=plan["hs"], hold_end=plan["he"],
                             hold_joint=plan["holds"][1:-1],
                             crops=crops, loop=loop_v, repeats=reps,
                             stagger=stagger_v, ease=ease_v, dotsize=dotsize_v,
                             travel=travel_v, bg=bg, tint=_dissolve_tint(preset),
                             trail=_dissolve_trail(preset),
                             shade=_dissolve_shade(preset),
                             adjust=_dissolve_adjust(preset),
                             palette=_dissolve_paint(preset),
                             palette_depth=int(getattr(preset, "palette_depth", 0) or 0),
                             path=_dissolve_path(preset),
                             match=_dissolve_match(preset),
                             dot_shape=_dissolve_dot_shape(preset))
    if pp and not loop_v:
        # Closed loop already seamless; mirroring it would just double it.
        out = _pingpong(out)
    return out


__all__ = ["GIF_MODE_INFO", "mode_label", "mode_desc", "gif_frames",
           "_resolve_anim_spec",
           "_dissolve_style", "_dissolve_tint", "_dissolve_path",
           "_dissolve_match", "_dissolve_dot_shape",
           "_dissolve_trail",
           "_dissolve_shade", "_dissolve_paint", "_dissolve_adjust",
           "_canvas_a", "_split_chain_entries",
           "iter_dissolve_frames", "_morph_loop", "iter_morph_frames",
           "gif_dissolve_frames", "gif_morph_frames"]
