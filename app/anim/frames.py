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
                             MAX_MP4_FRAMES, MAX_TOTAL_FRAMES)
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
    """
    from app.ordered_maps import march_offset
    from app.render_params import normalize_scanlines, normalize_slice_bands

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
    small = _canvas_a(img.convert("RGB"), preset, side)
    # Motion amount: 1.0 = legacy amplitudes (byte-identical), 0 = freeze, up to 3.
    # (NaN clamps to 0.0 via max below.)
    base_amt = min(3.0, max(0.0, float(getattr(preset, "motion_amount", 1.0) or 0.0)))
    base_drift_amt = float(getattr(preset, "drift_amount", 0.0) or 0.0)
    try:
        from app.envelopes import frame_values as _env_vals
        from app.envelopes import normalize_envelopes as _norm_env

        _env = _norm_env(envelopes)
        _env_on = bool(_env)
    except Exception:  # noqa: BLE001
        _env, _env_on = {}, False

    from app.pipeline import render
    from app.render_params import preset_to_render_kwargs

    base_kwargs = preset_to_render_kwargs(preset)
    base_hue = float(preset.pre_hue)

    # Animated post-fx baselines: strict 0=off (MOTION never forces
    # slices/chroma/wave/grain; FX and DATAMOSH panels rule).
    base_chroma = int(getattr(preset, "glitch_chroma", 0) or 0)
    base_bands = normalize_slice_bands(int(getattr(preset, "glitch_slice_bands", 0) or 0))
    base_max = int(getattr(preset, "glitch_slice_max", 24) or 0)
    base_wave = int(getattr(preset, "wave", 0) or 0)
    base_mosh = float(getattr(preset, "mosh", 0.0) or 0.0)
    base_grain = float(getattr(preset, "grain", 0.0) or 0.0)
    base_dust = float(getattr(preset, "dust", 0.0) or 0.0)

    want_phase = mode in ("phase", "both", "glitch", "mix", "crt")
    want_hue = mode in ("hue", "both", "mix")
    want_glitch = mode in ("glitch", "mix")
    want_crt = mode == "crt"
    base_scan = 0
    if want_crt:
        base_scan = normalize_scanlines(int(getattr(preset, "scanlines", 0) or 0))
    # Light sweep: soft traveling sheen (hue/both/mix). Continuous and
    # subtle, unlike discrete ink jumps; 0 amount freezes with the rest.
    want_sheen = mode in ("hue", "both", "mix")

    # The base render stays static; animation happens per-frame below.
    # Zero the animated channels so the effect does not stack twice.
    base_kwargs["glitch_chroma"] = 0
    base_kwargs["glitch_slice_bands"] = 0
    base_kwargs["wave"] = 0
    base_kwargs["mosh"] = 0.0
    base_kwargs["grain"] = 0.0
    base_kwargs["dust"] = 0.0
    if want_crt:
        # Scanlines roll per frame (temporal); the static rows must not
        # bake in or the roll would double-darken.
        base_kwargs["scanlines"] = 0

    out: list[Image.Image] = []
    march_method = str(getattr(preset, "method", "bayer4"))
    # LIQUID timeline (once per clip): strict 0=off — Hold 0 means OFF:
    # no joint envelope, no extra frames, the engines run their native
    # loop. Hold > 0 enables MORPH-style clean joints + dwell pauses.
    try:
        _spd = int(getattr(preset, "liquid_speed", 1) or 1)
    except (TypeError, ValueError):
        _spd = 1
    if _spd not in (1, 2, 3, 4):
        _spd = 1
    _hold_s = max(0.0, min(3.0, float(getattr(preset, "liquid_hold", 0.0) or 0.0)))
    for i in range(n):
        progress = float(i) / float(n)
        if _env_on:
            _fb = {"motion_amount": base_amt, "drift_amount": base_drift_amt,
                   "grain": float(base_grain or 0.0)}
            _v = _env_vals(_env, progress, _fb)
            amt = float(_v["motion_amount"])
            drift_amt = float(_v["drift_amount"])
            grain_base = float(_v["grain"])
        else:
            amt = base_amt
            drift_amt = base_drift_amt
            grain_base = float(base_grain or 0.0)
        kwargs = dict(base_kwargs)
        kwargs["drift_amount"] = drift_amt
        kwargs["phase"] = march_offset(march_method, i, n, amt) if want_phase else 0
        # Drift owns its timeline: full traverse per clip, not dither march.
        kwargs["drift_progress"] = progress
        # LIQUID: same timeline as drift (loop-perfect via envelope).
        from app.liquid_fields import liquid_frac

        kwargs["liquid_progress"] = liquid_frac(
            progress, flow=getattr(preset, "pre_liquid_flow", "sine"),
            speed=getattr(preset, "liquid_speed", 1))
        # Full-random seeds (opt-in, one flag per engine): a fresh field
        # every animated frame. Stills keep the seeded peak. NOT
        # loop-perfect, NOT reproducible: the tradeoff, documented.
        # Warp + Rise re-rolls only the fast detail (twist_seed): the slow
        # flow stays on the preset seed, stable and rising.
        from app.liquid_fields import LIQUID_RANDOM_SEEDS as _RAND_SEEDS

        _warp_calm = float(getattr(preset, "pre_warp_rise", 0.0) or 0.0) > 0.0
        for _flag, _seed_attr in _RAND_SEEDS:
            if getattr(preset, _flag, False):
                if _seed_attr == "warp_seed" and _warp_calm:
                    kwargs["twist_seed"] = _random.randint(0, 999999)
                else:
                    kwargs[_seed_attr] = _random.randint(0, 999999)
        # Joint-clean envelope (MORPH-style, only when Hold is ON): 0 at
        # each motion joint (clean image, like assembled dissolve), 1
        # mid-interval. Hold 0 = OFF (env 1: engines run their native
        # loop, no resting). Raw uses i/(n-1) so the last sampled frame
        # lands exactly on the closing joint. Stills untouched.
        if _hold_s <= 0.0:
            kwargs["liquid_env"] = 1.0
        else:
            _env_raw = float(i) / float(n - 1) if n > 1 else 0.0
            kwargs["liquid_env"] = abs(math.sin(math.pi * _spd * _env_raw))
        if want_hue:
            kwargs["pre_hue"] = base_hue + round(14.0 * amt * math.sin(2.0 * math.pi * i / n), 2)
        frame = render(small, **kwargs)

        t = 2.0 * math.pi * i / n
        progress = float(i) / float(n)
        if want_sheen and amt > 0:
            from app.fx import sheen_sweep

            frame = sheen_sweep(frame, progress=progress,
                                amount=8.0 * amt, loops=max(1, int(round(amt))))
        if want_glitch:
            from app.glitch import chromatic_aberration
            from app.glitch import slice_shift_loop, wave_loop
            from app.mosh import MOSH_MODES, apply_mosh

            # Strict 0=off: every channel below only runs when its
            # FX/DATAMOSH value is >0. No forced wobble on clean presets.
            if base_chroma > 0:
                amp_c = int(base_chroma)
                dx = int(round(amp_c * amt * math.sin(t)))
                if dx:
                    frame = chromatic_aberration(frame, dx=dx)
            # Slices: needs bands (>=2) and max offset (>0) from FX.
            # Loop-perfect: preset seed + sin envelope (progress 0 == 1).
            if base_bands >= 2 and base_max > 0:
                maxoff = int(round(float(base_max) * amt))
                if maxoff > 0:
                    frame = slice_shift_loop(frame, bands=int(base_bands), max_offset=maxoff,
                                             seed=int(getattr(preset, "glitch_slice_seed",
                                                              0x6A17) or 0),
                                             progress=progress)
            # Wave: only when FX wave >0.
            if base_wave > 0:
                amp_w = int(round(float(base_wave) * amt))
                if amp_w > 0:
                    frame = wave_loop(frame, amplitude=amp_w,
                                      seed=int(getattr(preset, "wave_seed", 0x9A9E) or 0),
                                      progress=progress)
            # Mosh: only if the preset asks for it (too chaotic as default).
            # Loop-perfect: fixed seed, periodic amount envelope.
            if base_mosh > 0:
                mosh_amt = base_mosh * amt * (0.6 + 0.4 * math.sin(t + 1.0))
                mosh_mode = str(getattr(preset, "mosh_mode", "blocks") or "blocks")
                if mosh_mode not in MOSH_MODES:
                    mosh_mode = "blocks"
                mosh_seed = int(getattr(preset, "mosh_seed", 0) or 0)
                mosh_size = int(getattr(preset, "mosh_size", 100) or 100)
                frame = apply_mosh(frame, mode=mosh_mode,
                                   amount=max(0.0, mosh_amt),
                                   seed=mosh_seed, size=mosh_size)

        if want_crt:
            # Temporal CRT: scanline roll + tracking wobble + chroma bleed.
            # Strict 0=off: each channel only runs on its FX value (no
            # forced wobble on clean presets); the march above still moves
            # on ordered methods (frozen on error-diffusion, like phase).
            from app.fx import scanlines_roll
            from app.glitch import chromatic_aberration, tracking_wobble
            from app.glitch import wave_loop

            if base_scan >= 2 and amt > 0:
                frame = scanlines_roll(frame, every=int(base_scan),
                                       progress=progress)
            if base_bands >= 2 and base_max > 0:
                maxoff = int(round(float(base_max) * amt))
                if maxoff > 0:
                    frame = tracking_wobble(frame, max_offset=maxoff,
                                            progress=progress)
            if base_chroma > 0:
                dx = int(round(float(base_chroma) * amt * math.sin(t)))
                if dx:
                    frame = chromatic_aberration(frame, dx=dx)
            if base_wave > 0:
                amp_w = int(round(float(base_wave) * amt))
                if amp_w > 0:
                    frame = wave_loop(frame, amplitude=amp_w,
                                      seed=int(getattr(preset, "wave_seed", 0x9A9E) or 0),
                                      progress=progress)

        # Grain shimmer in mix: strict 0=off (no forced grain on clean
        # presets). Loop-perfect breathing so the loop point has no jump.
        # `grain_base` is the envelope-modulated grain (flat preset when off).
        g_seed = int(getattr(preset, "grain_seed", 0x7A4B) or 0)
        d_seed = int(getattr(preset, "dust_seed", 0xD57) or 0)
        if mode == "mix":
            from app.fx import apply_grain

            if grain_base > 0:
                g_eff = float(grain_base) * amt * (0.7 + 0.3 * math.sin(t))
                frame = apply_grain(frame, amount=max(0.0, g_eff), seed=g_seed)
            if base_dust > 0:
                from app.texture import dust as grain_dust

                d_eff = float(base_dust) * amt * (0.7 + 0.3 * math.sin(t))
                frame = grain_dust(frame, amount=max(0.0, d_eff), seed=d_seed)
        elif grain_base > 0 or base_dust > 0:
            # Non-mix modes keep the preset grain but breathing (no freeze,
            # no jump cut).
            from app.fx import apply_grain

            t_grain = 2.0 * math.pi * i / n
            if grain_base > 0:
                g_eff = float(grain_base) * amt * (0.7 + 0.3 * math.sin(t_grain))
                frame = apply_grain(frame, amount=max(0.0, g_eff), seed=g_seed)
            if base_dust > 0:
                from app.texture import dust as grain_dust

                d_eff = float(base_dust) * amt * (0.7 + 0.3 * math.sin(t_grain))
                frame = grain_dust(frame, amount=max(0.0, d_eff), seed=d_seed)

        out.append(frame)

    # LIQUID hold (MORPH-style, only when Hold is ON): clean-image pauses
    # at each motion joint so the original can be appreciated before the
    # cycle completes. Copies are the clean joint frame (out[0], env
    # exactly 0): interior pauses go BEFORE their joint frame, the closing
    # joint's pause is PREPENDED at the START (MORPH hold_start) so a single
    # playthrough ends on motion instead of a dead frozen tail; the wrap
    # still lands clean -> clean.
    # A pause is only placed where a sampled frame lands (near-)exactly on
    # the joint (env <= 0.25: neighbors are near-clean, no pops); on a
    # coarse grid the share folds to the closing pause instead of popping
    # mid-motion. With Speed 1 the pause sits on the loop joint = between
    # rounds when looped; raise Speed to 2-4 for pauses between intervals.
    # `fps` only sets hold durations here (dissolve/morph keep their own);
    # stills, batch and the clip path are untouched. Hold 0 = OFF above.
    hold_s = _hold_s
    if hold_s > 0.0 and out:
        if fps is None:
            fps_v = int(getattr(preset, "gif_fps", 8) or 8) if preset is not None else 8
        else:
            fps_v = int(fps)
        fps_v = max(1, fps_v)
        _bursts = _spd
        total = min(int(round(hold_s * fps_v)), max(0, MAX_TOTAL_FRAMES - len(out)))
        raw_joints = sorted({min(n - 1, int(round(j * (n - 1) / _bursts)))
                             for j in range(_bursts)})
        per: dict[int, int] = {}
        for ij in raw_joints:
            if ij == 0:
                continue
            _jr = float(ij) / float(n - 1) if n > 1 else 0.0
            if abs(math.sin(math.pi * _bursts * _jr)) <= 0.25:
                per[ij] = 0
        if total > 0:
            base, rem = divmod(total, len(per) + 1)
            for ij in per:
                per[ij] = base
            # The closing joint's pause goes FIRST (MORPH hold_start):
            # appreciate the original up front, end on motion.
            held = [out[0]] * (base + rem)
            for i, frame in enumerate(out):
                if i in per:
                    # Pause BEFORE the joint with the clean frame (out[0]
                    # has env exactly 0): the image rests, then motion resumes.
                    held.extend([out[0]] * per[i])
                held.append(frame)
            out = held

    if pp:
        out = _pingpong(out)
    return out


def _canvas_a(img: Image.Image, preset, side: int) -> Image.Image:
    """A image for dissolve/morph: pipeline canvas when preset, else raw fit.

    Honors the IMAGE section framing (ratio/crop/focus/zoom) so A matches
    the still preview instead of the raw source.
    """
    small = img.convert("RGB")
    if preset is None:
        r = side / max(small.width, small.height)
        if r < 1.0:
            small = small.resize((max(1, round(small.width * r)),
                                  max(1, round(small.height * r))), Image.BICUBIC)
        return small
    from app.canvas import to_canvas

    a = to_canvas(small, ratio=str(getattr(preset, "ratio", "1:1") or "1:1"),
                  mode=str(getattr(preset, "crop_mode", "cover") or "cover"),
                  fx=float(getattr(preset, "focus_x", 50.0) or 50.0),
                  fy=float(getattr(preset, "focus_y", 50.0) or 50.0),
                  zoom=float(getattr(preset, "crop_zoom", 1.0) or 1.0),
                  canvas_w=int(getattr(preset, "canvas_w", 0) or 0),
                  canvas_h=int(getattr(preset, "canvas_h", 0) or 0))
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
            imgs.append(img.convert("RGB"))
        except Exception:  # noqa: BLE001
            if crops:
                crops.pop()
                reps.pop()
    return imgs, crops, reps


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
                             travel=travel_v, tint=_dissolve_tint(preset),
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
