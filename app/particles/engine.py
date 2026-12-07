"""Particle engine: dissolve/morph iterators over the particle field (R2-p4).

Streaming iterators + list builders moved verbatim from app.disintegrate
(no logic change). app.disintegrate re-exports them so existing imports
keep working.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from app.anim.limits import MAX_TOTAL_FRAMES
from app.particles.color import (_darkness_of, morph_ink, sample_colors,
                                 tint_dots, tint_strength)
from app.particles.fields import ease_env, stagger_delays
from app.particles.modes import (DOT_SHAPES, EASE_MODES, MATCH_MODES,
                                 MAX_MORPH_IMAGES, MAX_TRAIL,
                                 STAGGER_MODES, TRAVEL_SPAN)
from app.particles.raster import (frame_dot_sizes, ghost_entries,
                                  render_points)
from app.particles.travel import (_smootherstep, block_visible,
                                  disperse_positions, match_travel,
                                  travel_positions)


def _fit_cover(im: Image.Image, w: int, h: int, fx: float = 50.0,
               fy: float = 50.0, zoom: float = 1.0,
               bg: Image.Image | None = None) -> Image.Image:
    """Cover-fit to exact WxH (IMAGE-section semantics, no distortion).

    Same crop_cover the pipeline uses (focus 0-100 + zoom >= 1).
    With `bg` set, a transparent source keeps its alpha through the fit and
    is composited over that background (so chain slots don't fall back to
    the RGB hidden under alpha). `bg=None` is the legacy RGB path.
    """
    from app.canvas import CUSTOM_RATIO, crop_cover

    keep_alpha = False
    if bg is not None:
        from app.compose import has_alpha

        keep_alpha = has_alpha(im)
    src = im if keep_alpha else im.convert("RGB")
    box = crop_cover(src, CUSTOM_RATIO, float(fx), float(fy),
                     max(1.0, float(zoom)), canvas_w=int(w), canvas_h=int(h))
    if box.size != (int(w), int(h)):
        if box.mode in ("RGBA", "LA"):
            from app.compose import resize_premultiplied

            box = resize_premultiplied(box, (max(1, int(w)), max(1, int(h))))
        else:
            box = box.resize((max(1, int(w)), max(1, int(h))), Image.BICUBIC)
    if keep_alpha and bg is not None:
        from app.compose import flatten_over

        box = flatten_over(box, bg)
    return box


def _refit_coords(coords: np.ndarray, hh: int, ww: int, h: int, w: int) -> np.ndarray:
    """Clip out-of-range points (defensive: same dither op => same shape)."""
    if len(coords) == 0:
        return coords
    out = coords.copy()
    out[:, 0] = np.clip(out[:, 0], 0, h - 1)
    out[:, 1] = np.clip(out[:, 1], 0, w - 1)
    return out


def _tint_gate(pos, home, h: int, w: int) -> np.ndarray | float:
    """Per-dot dispersion gate 0.15..1 for tint strength.

    Dots at home keep full tint; fully displaced dots fade toward
    0.15 so dispersed clouds go abstract instead of repainting the
    source photo. Joints (pos == home) gate exactly 1.
    """
    try:
        p = np.asarray(pos, dtype=np.float64)
        q = np.asarray(home, dtype=np.float64)
        if p.shape != q.shape or len(p) == 0:
            return 1.0
        ref = 0.35 * max(1, int(h), int(w))
        d = np.linalg.norm(p - q, axis=1) / ref
        return (1.0 - 0.85 * np.clip(d, 0.0, 1.0)).astype(np.float64)
    except Exception:  # noqa: BLE001
        return 1.0


def _tint_cols(base, tv: float, env: float, pos=None, home=None,
               h: int = 0, w: int = 0):
    """Tinted dot colors with dispersion gating (None = legacy BW).

    `base` None or zero strength returns None so the BW rasterizer
    runs byte-identical. Palette (chroma) inks are handled by the
    caller at full strength.
    """
    if base is None:
        return None
    if max(0.0, min(1.0, float(tv or 0.0))) <= 0.0 or env <= 0.0:
        return None
    gate = _tint_gate(pos, home, h, w) if pos is not None else 1.0
    if isinstance(gate, float):
        return tint_dots(base, tint_strength(tv, env))
    st = float(tint_strength(tv, env)) * np.asarray(gate, dtype=np.float64)
    if len(st) != len(np.asarray(base)):
        return tint_dots(base, tint_strength(tv, env))
    return tint_dots(base, st)


def _iter_dissolve_core(img: Image.Image, method: str = "bayer8",
                        threshold: float = 128.0, pixel_size: int = 1,
                        frames: int = 8, seed: int = 0xD15C,
                        wind: tuple[float, float] = (120.0, -40.0),
                        mode: str = "wind", loops: float = 1.0,
                        amount: float = 1.0,
                        max_side: int = 480,
                        hold_start: int = 0, hold_end: int = 0,
                        stagger: str = "off", ease: str = "sine",
                        dotsize: int = 1, tint: float = 0.0, trail: int = 0,
                        shade: bool = False, adjust=None, palette=None,
                        palette_depth: int = 0, dot_shape: str = "square"):
    """Yield dissolve frames one by one (streaming: O(1) RAM for long MP4).

    Same pixels as dissolve_frames(), no list kept alive. Lets MP4 stream
    long clips (up to 3600f) without the 256-frame list cap blowing RAM.
    `dotsize` 1..4 swells dots with the envelope (1 = legacy 1px).
    `tint` 0..1 tints dots with their source colors, gated by the loop
    envelope (0 = legacy BW; joints stay black = byte-exact stills).
    `trail` 0..8 pastes fading ghost dots (0 = legacy; joints stay
    ghost-free = byte-exact stills).
    `shade` sizes dots by source darkness — Heckel-style attenuation
    (False = uniform swell; joints stay 1px either way).
    `adjust` (Adjust|dict|None) grades the source first (identity =
    same pixels, legacy byte-identical). `palette` (None|"SOURCE"|inks)
    follows the palette: dots print the inks at full strength mid-flight
    (None = legacy BW; joints land exact either way).
    """
    from app.gif import GIF_MAX_FRAMES, GIF_MIN_FRAMES
    from collections import deque

    n = max(GIF_MIN_FRAMES, min(GIF_MAX_FRAMES, int(frames)))
    side = max(64, min(8000, int(max_side or 480)))
    small = img.convert("RGB")
    r = side / max(small.width, small.height)
    if r < 1.0:
        small = small.resize((max(1, round(small.width * r)),
                              max(1, round(small.height * r))), Image.BICUBIC)
    from app.adjust import apply_adjust

    work = apply_adjust(small, adjust)
    still, coords, ink_col, h, w = morph_ink(
        work, method, threshold, pixel_size, palette, palette_depth)
    tv = max(0.0, min(1.0, float(tint or 0.0)))
    if max(0.0, min(2.0, float(amount or 0.0))) <= 0.0:
        tv = 0.0  # strict 0=off: frozen still, tint has nothing to paint
    chroma = ink_col is not None
    if chroma:
        tv = 1.0  # palette inks print at full strength mid-flight
    trail_n = max(0, min(MAX_TRAIL, int(trail or 0)))
    trail_on = trail_n > 0 and max(0.0, min(2.0, float(amount or 0.0))) > 0.0
    hist: deque = deque(maxlen=trail_n if trail_n > 0 else 1)
    color_mode = tv > 0.0
    shade_on = bool(shade)
    rgb_src = (sample_colors(work, h, w)
               if (tv > 0 or shade_on) and len(coords) else None)
    base_col = rgb_src
    home_col = ink_col
    home_dark = None
    if home_col is None and base_col is not None:
        home_col = base_col[np.clip(coords[:, 0], 0, h - 1),
                            np.clip(coords[:, 1], 0, w - 1)].astype(np.float64)
    if shade_on and rgb_src is not None and len(coords):
        home_dark = _darkness_of(rgb_src.astype(np.float64), coords, h, w)
    shape_v = dot_shape if dot_shape in DOT_SHAPES else "square"
    for _ in range(max(0, int(hold_start))):
        yield still.copy()
    for i in range(n):
        progress = float(i) / float(n)
        env = float(ease_env(np.mod(progress, 1.0), ease if ease in EASE_MODES else "sine"))
        ghosts = ghost_entries(hist, trail_n, env, color_mode) if trail_on else []
        shade_map = home_dark
        if mode == "blocks":
            mask = block_visible(coords, h, w, progress=progress, loops=loops,
                                 stagger=stagger, ease=ease,
                                 pixel_size=pixel_size, seed=seed)
            pos = coords.astype(np.float32)[mask]
            sizes = frame_dot_sizes(coords, h, w, progress=progress, loops=loops,
                                    stagger=stagger, ease=ease, dotsize=dotsize,
                                    shade=shade_map)
            sizes = None if sizes is None else np.asarray(sizes)[mask]
            if home_col is None:
                cols = None
            elif chroma:
                cols = home_col  # palette inks at full strength (joints = holds)
            else:
                cols = tint_dots(home_col, tint_strength(tv, env))
            cols = None if cols is None else np.asarray(cols)[mask]
            ghost_base = None if home_col is None else np.asarray(home_col)[mask]
        else:
            pos = disperse_positions(coords, h, w, progress=progress, seed=seed,
                                     wind=wind, mode=mode, loops=loops, amount=amount,
                                     stagger=stagger, ease=ease, pixel_size=pixel_size)
            sizes = frame_dot_sizes(coords, h, w, progress=progress, loops=loops,
                                    stagger=stagger, ease=ease, dotsize=dotsize,
                                    shade=shade_map)
            if home_col is None:
                cols = None
            elif chroma:
                cols = home_col  # palette inks at full strength (joints = holds)
            else:
                cols = _tint_cols(home_col, tv, env, pos, coords, h, w)
            ghost_base = home_col
        if trail_on:
            hist.append((np.asarray(pos, dtype=np.float32),
                         None if ghost_base is None else np.asarray(ghost_base),
                         None if sizes is None else np.asarray(sizes)))
        yield render_points(pos, h, w, sizes, cols, ghosts, shape_v)
    for _ in range(max(0, int(hold_end))):
        yield still.copy()


def iter_dissolve(img: Image.Image, method: str = "bayer8",
                  threshold: float = 128.0, pixel_size: int = 1,
                  frames: int = 8, seed: int = 0xD15C,
                  wind: tuple[float, float] = (120.0, -40.0),
                  mode: str = "wind", loops: float = 1.0,
                  amount: float = 1.0,
                  max_side: int = 480,
                  hold_start: int = 0, hold_end: int = 0,
                  stagger: str = "off", ease: str = "sine",
                  dotsize: int = 1, tint: float = 0.0, trail: int = 0,
                  shade: bool = False, adjust=None, palette=None,
                  palette_depth: int = 0, dot_shape: str = "square",
                  xfade: float = 0.0, xfade_steps: int = 1,
                  xfade_cap: int = MAX_TOTAL_FRAMES):
    """Streaming dissolve (same pixels as _iter_dissolve_core).

    `xfade` 0..1 + `xfade_steps` insert linear blends per gap
    (numpy-only, loop-closing; 0 = off = legacy bytes). `xfade_cap`
    bounds blends (inputs never dropped). Default off: flicker stays
    the aesthetic.
    """
    from app.xfade import normalize_xfade, normalize_xfade_steps, xfade_stream

    core = _iter_dissolve_core(
        img, method=method, threshold=threshold, pixel_size=pixel_size,
        frames=frames, seed=seed, wind=wind, mode=mode, loops=loops,
        amount=amount, max_side=max_side, hold_start=hold_start,
        hold_end=hold_end, stagger=stagger, ease=ease, dotsize=dotsize,
        tint=tint, trail=trail, shade=shade, adjust=adjust,
        palette=palette, palette_depth=palette_depth, dot_shape=dot_shape)
    if normalize_xfade(xfade) <= 0.0 or normalize_xfade_steps(xfade_steps) <= 0:
        yield from core
        return
    yield from xfade_stream(core, amount=xfade, steps=xfade_steps,
                            cap=xfade_cap, loop=True)


def dissolve_frames(img: Image.Image, method: str = "bayer8",
                    threshold: float = 128.0, pixel_size: int = 1,
                    frames: int = 8, seed: int = 0xD15C,
                    wind: tuple[float, float] = (120.0, -40.0),
                    mode: str = "wind", loops: float = 1.0,
                    amount: float = 1.0,
                    max_side: int = 480,
                    hold_start: int = 0, hold_end: int = 0,
                    stagger: str = "off", ease: str = "sine",
                    dotsize: int = 1, tint: float = 0.0, trail: int = 0,
                    shade: bool = False, adjust=None, palette=None,
                    palette_depth: int = 0, dot_shape: str = "square",
                    xfade: float = 0.0, xfade_steps: int = 1,
                    xfade_cap: int = MAX_TOTAL_FRAMES) -> list[Image.Image]:
    """Full disperse loop for one image (assembled -> dispersed -> assembled).

    Dithers once at max_side, then marches progress=i/n. amount 0 returns
    n copies of the dithered still (identity, strict 0=off). hold_start /
    hold_end prepend / append assembled copies so the form reads before
    it bursts (loop joint stays assembled -> seamless). `dotsize` 1..4
    swells dots with the envelope (1 = legacy 1px). `tint` 0..1 colors
    dots from the source (0 = legacy BW). `trail` 0..8 pastes fading
    ghost dots (0 = legacy). `shade` sizes dots by source darkness
    (False = uniform swell). `adjust` grades first (identity = legacy).
    `palette` (None|"SOURCE"|inks) prints the inks (None = legacy BW).
    `xfade`/`xfade_steps` insert loop-closing blends (0 = off = legacy).
    """
    from app.gif import GIF_MAX_FRAMES, GIF_MIN_FRAMES

    n = max(GIF_MIN_FRAMES, min(GIF_MAX_FRAMES, int(frames)))
    side = max(64, min(8000, int(max_side or 480)))
    small = img.convert("RGB")
    r = side / max(small.width, small.height)
    if r < 1.0:
        small = small.resize((max(1, round(small.width * r)),
                              max(1, round(small.height * r))), Image.BICUBIC)
    return list(iter_dissolve(img, method=method, threshold=threshold,
                pixel_size=pixel_size, frames=n, seed=seed,
                wind=wind, mode=mode, loops=loops, amount=amount,
                max_side=side, hold_start=hold_start,
                hold_end=hold_end, stagger=stagger, ease=ease,
                dotsize=dotsize, tint=tint, trail=trail, shade=shade,
                adjust=adjust, palette=palette,
                palette_depth=palette_depth, dot_shape=dot_shape,
                xfade=xfade, xfade_steps=xfade_steps, xfade_cap=xfade_cap))


def morph_frames(img_a: Image.Image, img_b: Image.Image, method: str = "bayer8",
                 threshold: float = 128.0, pixel_size: int = 1,
                 frames: int = 8, seed: int = 0xD15C,
                 wind: tuple[float, float] = (120.0, -40.0),
                 mode: str = "wind", amount: float = 1.0,
                 max_side: int = 480,
                 hold_start: int = 0, hold_end: int = 0,
                 hold_joint: int = 0,
                 crops: list[dict] | None = None,
                 stagger: str = "off", ease: str = "sine",
                 dotsize: int = 1, travel: float = 0.0, tint: float = 0.0,
                 trail: int = 0, shade: bool = False, adjust=None,
                 palette=None, palette_depth: int = 0,
                 path: str = "pour", match: str = "morton",
                 dot_shape: str = "square",
                 xfade: float = 0.0, xfade_steps: int = 1,
                 xfade_cap: int = MAX_TOTAL_FRAMES) -> list[Image.Image]:
    """One-shot swap A -> B through a shared particle cloud (Fase 5).

    Both images are fitted to the same HxW (B resized to A), dithered
    with the same engine, then: progress<0.5 renders dispersed A,
    progress>=0.5 renders dispersed B, envelope sin(pi*progress) so both
    ends are assembled and the middle is a full cloud. amount 0 returns
    A copies then B copies (hard cut, strict 0=off).
    `xfade`/`xfade_steps` insert smoothing blends (0 = off = legacy).
    """
    chained = morph_chain_frames([img_a, img_b], method=method, threshold=threshold,
                                 pixel_size=pixel_size, frames=frames, seed=seed,
                                 wind=wind, mode=mode, amount=amount, max_side=max_side,
                                 hold_start=hold_start, hold_end=hold_end,
                                 hold_joint=hold_joint, crops=crops,
                                 stagger=stagger, ease=ease, dotsize=dotsize,
                                 travel=travel, tint=tint, trail=trail,
                                 shade=shade, adjust=adjust, palette=palette,
                                 palette_depth=palette_depth, path=path,
                                 match=match, dot_shape=dot_shape,
                                 xfade=xfade, xfade_steps=xfade_steps,
                                 xfade_cap=xfade_cap)
    return chained


def _iter_morph_chain_core(imgs: list[Image.Image], method: str = "bayer8",
                           threshold: float = 128.0, pixel_size: int = 1,
                           frames: int = 8, seed: int = 0xD15C,
                           wind: tuple[float, float] = (120.0, -40.0),
                           mode: str = "wind", amount: float = 1.0,
                           max_side: int = 480,
                           hold_start: int = 0, hold_end: int = 0,
                           hold_joint: int | list | tuple = 0,
                           crops: list[dict] | None = None,
                           loop: bool = False,
                           repeats: list[int] | None = None,
                           stagger: str = "off", ease: str = "sine",
                           dotsize: int = 1, travel: float = 0.0, tint: float = 0.0,
                           trail: int = 0, shade: bool = False, adjust=None,
                           palette=None, palette_depth: int = 0,
                           path: str = "pour", match: str = "morton",
                           dot_shape: str = "square",
                           bg: Image.Image | None = None):
    """Yield chain frames one by one (streaming: O(1) RAM).

    Same pixels as morph_chain_frames(), no list kept alive.
    With loop=True the last form morphs back into the first (closed
    loop, no hard cut): the closing leg reuses the first form's exact
    dithered still/coords, so the loop joint is byte-identical.
    With `repeats` (per leg, closing leg included, >= 1, default all 1)
    a leg plays that many times back to back (recomputed deterministically:
    same bytes, O(1) RAM, no stored frames). All 1 keeps every byte
    identical to the unrepeated clip.
    With travel > 0 (F3, non-blocks legs only) dots pour src -> dst
    through a seeded spatial-sort 1:1 assignment instead of cloud-reform;
    travel = 0 keeps the legacy path byte-identical.
    With tint > 0 (F4) dots carry their source colors, gated by the
    loop envelope (tint = 0 keeps the legacy BW path byte-identical).
    With trail > 0 (F5) past dots linger as fading ghosts, gated by the
    loop envelope (trail = 0 keeps the legacy path byte-identical).
    With shade on (F6) dots swell by source darkness (off = uniform).
    """
    from collections import deque

    from app.gif import GIF_MAX_FRAMES, GIF_MIN_FRAMES

    if len(imgs) < 2:
        raise ValueError("chain needs at least 2 images")
    imgs = list(imgs[:MAX_MORPH_IMAGES])
    n = max(GIF_MIN_FRAMES, min(GIF_MAX_FRAMES, int(frames)))
    side = max(64, min(8000, int(max_side or 480)))
    a = imgs[0].convert("RGB")
    r = side / max(a.width, a.height)
    if r < 1.0:
        a = a.resize((max(1, round(a.width * r)),
                      max(1, round(a.height * r))), Image.BICUBIC)
    fitted = [a]
    for k, im in enumerate(imgs[1:]):
        crop = (crops[k + 1] if crops and k + 1 < len(crops) else None) or {}
        try:
            fx = float(crop.get("fx", 50.0))
            fy = float(crop.get("fy", 50.0))
            zm = max(1.0, float(crop.get("zoom", 1.0)))
        except (TypeError, ValueError):
            fx, fy, zm = 50.0, 50.0, 1.0
        fitted.append(_fit_cover(im, a.width, a.height, fx, fy, zm, bg=bg))
    from app.adjust import apply_adjust

    worked = [apply_adjust(im, adjust) for im in fitted]
    coord_list: list[np.ndarray] = []
    col_list: list = []
    still_list: list[Image.Image] = []
    still_arr_list: list = []
    h = w = 0
    for im in worked:
        still, coords, cols, hh, ww = morph_ink(
            im, method, threshold, pixel_size, palette, palette_depth)
        if not coord_list:
            h, w = hh, ww  # dithered size rules (pixel_size floors odd sides)
        if (hh, ww) == (h, w):
            coord_list.append(coords)
            col_list.append(cols)
            still_list.append(still)
            still_arr_list.append(np.asarray(still.convert("RGB")))
        else:
            coord_list.append(_refit_coords(coords, hh, ww, h, w))
            # Colors ride 1:1 with coords (no drops, no reorder), so the
            # inks pass through untouched: clipping RGB through coord
            # bounds would destroy them (R -> 0..h-1).
            col_list.append(cols)
            still_list.append(still if still.size == (w, h)
                              else still.resize((w, h), Image.BICUBIC))
            still_arr_list.append(np.asarray(still_list[-1].convert("RGB")))
    segs = len(fitted) - 1
    loop_v = bool(loop) and len(fitted) >= 2
    legs = segs + (1 if loop_v else 0)
    base, rem = divmod(n, legs)
    _reps = list(repeats) if repeats else []
    _reps += [1] * (legs - len(_reps))
    rep_list = [max(1, int(r or 1)) for r in _reps]
    dithered_all = [s.copy() for s in still_list]
    for _ in range(max(0, int(hold_start))):
        yield dithered_all[0].copy()
    if isinstance(hold_joint, (list, tuple)):
        hj_list = [max(0, int(v)) for v in list(hold_joint)]
    else:
        hj_list = [max(0, int(hold_joint))] * max(0, legs - 1)
    for k in range(legs):
        nk = base + (1 if k < rem else 0)
        if nk <= 0:
            if k < legs - 1:
                hj_k = hj_list[k] if k < len(hj_list) else (hj_list[-1] if hj_list else 0)
                for _ in range(hj_k):
                    yield dithered_all[(k + 1) % len(dithered_all)].copy()
            continue
        closing = loop_v and k == legs - 1
        ca = coord_list[k] if not closing else coord_list[-1]
        cb = coord_list[k + 1] if not closing else coord_list[0]
        amt_v = max(0.0, min(2.0, float(amount or 0.0)))
        travel_on = (float(travel or 0.0) > 0.0 and amt_v > 0.0
                     and str(mode or "wind") != "blocks"
                     and len(ca) > 0 and len(cb) > 0)
        tv = max(0.0, min(1.0, float(tint or 0.0)))
        if amt_v <= 0.0:
            tv = 0.0  # strict 0=off: frozen stills, tint has nothing to paint
        trail_n = max(0, min(MAX_TRAIL, int(trail or 0)))
        trail_on = trail_n > 0 and amt_v > 0.0
        hist: deque = deque(maxlen=trail_n if trail_n > 0 else 1)
        color_mode = tv > 0.0
        tsrc = tdst = None
        tsrc_col = tdst_col = None
        leg_col_a = leg_col_b = None
        tsrc_dark = tdst_dark = None
        leg_dark_a = leg_dark_b = None
        if travel_on:
            match_v = match if match in MATCH_MODES else "morton"
            tsrc, tdst = match_travel(ca, cb, h, w, seed=int(seed) + k,
                                      match=match_v)
        st_leg = str(stagger or "off")
        st_leg = st_leg if st_leg in STAGGER_MODES else "off"
        leg_delays = (stagger_delays(tsrc, h, w, st_leg)
                      if (travel_on and tsrc is not None) else None)
        shade_on = bool(shade)
        cola_full = col_list[k] if not closing else col_list[-1]
        colb_full = col_list[k + 1] if not closing else col_list[0]
        chroma = cola_full is not None or colb_full is not None
        if chroma:
            tv = 1.0  # palette inks print at full strength (joints = holds)
            color_mode = True
            leg_col_a, leg_col_b = cola_full, colb_full
            arr_ink_a = still_arr_list[k] if not closing else still_arr_list[-1]
            arr_ink_b = still_arr_list[k + 1] if not closing else still_arr_list[0]
            if travel_on:
                assert tsrc is not None and tdst is not None
                tsrc_col = arr_ink_a[np.clip(tsrc[:, 0].astype(np.int64), 0, h - 1),
                                     np.clip(tsrc[:, 1].astype(np.int64), 0, w - 1)].astype(np.float64)
                tdst_col = arr_ink_b[np.clip(tdst[:, 0].astype(np.int64), 0, h - 1),
                                     np.clip(tdst[:, 1].astype(np.int64), 0, w - 1)].astype(np.float64)
        if not chroma and (tv > 0.0 or shade_on):
            fa = worked[k] if not closing else worked[-1]
            fb = worked[k + 1] if not closing else worked[0]
            arr_a = sample_colors(fa, h, w)
            arr_b = sample_colors(fb, h, w)
            if tv > 0.0:
                leg_col_a = arr_a[np.clip(ca[:, 0], 0, h - 1),
                                  np.clip(ca[:, 1], 0, w - 1)].astype(np.float64)
                leg_col_b = arr_b[np.clip(cb[:, 0], 0, h - 1),
                                  np.clip(cb[:, 1], 0, w - 1)].astype(np.float64)
                if travel_on:
                    assert tsrc is not None and tdst is not None
                    tsrc_col = arr_a[np.clip(tsrc[:, 0].astype(np.int64), 0, h - 1),
                                     np.clip(tsrc[:, 1].astype(np.int64), 0, w - 1)].astype(np.float64)
                    tdst_col = arr_b[np.clip(tdst[:, 0].astype(np.int64), 0, h - 1),
                                     np.clip(tdst[:, 1].astype(np.int64), 0, w - 1)].astype(np.float64)
            if shade_on:
                leg_dark_a = _darkness_of(arr_a.astype(np.float64), ca, h, w)
                leg_dark_b = _darkness_of(arr_b.astype(np.float64), cb, h, w)
                if travel_on:
                    assert tsrc is not None and tdst is not None
                    tsrc_dark = _darkness_of(arr_a.astype(np.float64), tsrc, h, w)
                    tdst_dark = _darkness_of(arr_b.astype(np.float64), tdst, h, w)
        ez_leg = ease if ease in EASE_MODES else "sine"
        rep_k = rep_list[k] if k < len(rep_list) else 1
        # Repeat replays the leg (modular index: same bytes, O(1) RAM).
        _nk = max(1, int(nk))
        for j in [_t % _nk for _t in range(_nk * max(1, int(rep_k)))]:
            q = float(j) / float(max(1, nk - 1))
            env = float(ease_env(np.mod(q, 1.0), ez_leg))
            ghosts = ghost_entries(hist, trail_n, env, color_mode) if trail_on else []
            ghost_base = None
            if mode == "blocks":
                pick = ca if q < 0.5 else cb
                mask = block_visible(pick, h, w, progress=q,
                                     loops=1.0, stagger=stagger, ease=ease,
                                     pixel_size=pixel_size, seed=int(seed) + k)
                pos = pick.astype(np.float32)[mask]
                dark_pick = (leg_dark_a if (q < 0.5 and leg_dark_a is not None)
                             else (leg_dark_b if leg_dark_b is not None else None))
                sizes = frame_dot_sizes(pick, h, w, progress=q,
                                        loops=1.0, stagger=stagger, ease=ease,
                                        dotsize=dotsize, shade=dark_pick)
                sizes = None if sizes is None else np.asarray(sizes)[mask]
                # NOTE: never name this `base`: that name holds the
                # per-leg frame budget from divmod above (multi-leg crash).
                pick_col = (leg_col_a if (q < 0.5 and leg_col_a is not None)
                            else (leg_col_b if leg_col_b is not None else None))
                if pick_col is None:
                    cols = None
                elif chroma:
                    cols = np.asarray(pick_col)[mask]  # inks at full strength
                else:
                    cols = tint_dots(pick_col[mask], tint_strength(tv, env))
                if pick_col is not None:
                    ghost_base = np.asarray(pick_col)[mask]
            elif travel_on:
                assert tsrc is not None and tdst is not None
                pos = travel_positions(tsrc, tdst, h, w, progress=q,
                                       seed=int(seed) + k,
                                       wind=wind, mode=mode, loops=1.0,
                                       amount=amount, stagger=stagger,
                                       ease=ease, travel=travel, path=path,
                                       pixel_size=pixel_size)
                if leg_delays is not None and len(leg_delays) == len(tsrc):
                    delays = leg_delays
                else:
                    delays = stagger_delays(tsrc, h, w, st_leg)
                qi = np.clip(q * (1.0 + TRAVEL_SPAN) - delays * TRAVEL_SPAN, 0.0, 1.0)
                sm = _smootherstep(qi).astype(np.float64)[:, None]
                dark_sm = None
                if shade_on and tsrc_dark is not None and tdst_dark is not None:
                    dark_sm = ((1.0 - sm) * tsrc_dark[:, None]
                               + sm * tdst_dark[:, None])[:, 0]
                sizes = frame_dot_sizes(tsrc, h, w, progress=q,
                                        loops=1.0, stagger=stagger, ease=ease,
                                        dotsize=dotsize, shade=dark_sm)
                cols = None
                if tsrc_col is not None and tdst_col is not None:
                    mix = (1.0 - sm) * tsrc_col + sm * tdst_col
                    if chroma:
                        cols = mix
                    else:
                        gate = np.maximum(_tint_gate(pos, tsrc, h, w),
                                          _tint_gate(pos, tdst, h, w))
                        if isinstance(gate, float):
                            cols = tint_dots(mix, tint_strength(tv, env))
                        else:
                            st = (float(tint_strength(tv, env))
                                  * np.asarray(gate, dtype=np.float64))
                            cols = (tint_dots(mix, st) if len(st) == len(mix)
                                    else tint_dots(mix, tint_strength(tv, env)))
                    ghost_base = np.asarray(mix)
            elif q < 0.5:
                pos = disperse_positions(ca, h, w, progress=q, seed=int(seed) + k,
                                         wind=wind, mode=mode, loops=1.0, amount=amount,
                                         stagger=stagger, ease=ease, pixel_size=pixel_size)
                sizes = frame_dot_sizes(ca, h, w, progress=q,
                                        loops=1.0, stagger=stagger, ease=ease,
                                        dotsize=dotsize, shade=leg_dark_a)
                if leg_col_a is None:
                    cols = None
                elif chroma:
                    cols = leg_col_a
                else:
                    cols = _tint_cols(leg_col_a, tv, env, pos, ca, h, w)
                ghost_base = leg_col_a
            else:
                pos = disperse_positions(cb, h, w, progress=q, seed=int(seed) + k + 1,
                                         wind=wind, mode=mode, loops=1.0, amount=amount,
                                         stagger=stagger, ease=ease, pixel_size=pixel_size)
                sizes = frame_dot_sizes(cb, h, w, progress=q,
                                        loops=1.0, stagger=stagger, ease=ease,
                                        dotsize=dotsize, shade=leg_dark_b)
                if leg_col_b is None:
                    cols = None
                elif chroma:
                    cols = leg_col_b
                else:
                    cols = _tint_cols(leg_col_b, tv, env, pos, cb, h, w)
                ghost_base = leg_col_b
            if trail_on:
                hist.append((np.asarray(pos, dtype=np.float32),
                             None if ghost_base is None else np.asarray(ghost_base),
                             None if sizes is None else np.asarray(sizes)))
            shape_v = dot_shape if dot_shape in DOT_SHAPES else "square"
            yield render_points(pos, h, w, sizes, cols, ghosts, shape_v)
        if k < legs - 1:
            hj_k = hj_list[k] if k < len(hj_list) else (hj_list[-1] if hj_list else 0)
            for _ in range(hj_k):
                yield dithered_all[(k + 1) % len(dithered_all)].copy()
    for _ in range(max(0, int(hold_end))):
        yield dithered_all[0 if loop_v else -1].copy()


def iter_morph_chain(imgs: list[Image.Image], method: str = "bayer8",
                     threshold: float = 128.0, pixel_size: int = 1,
                     frames: int = 8, seed: int = 0xD15C,
                     wind: tuple[float, float] = (120.0, -40.0),
                     mode: str = "wind", amount: float = 1.0,
                     max_side: int = 480,
                     hold_start: int = 0, hold_end: int = 0,
                     hold_joint: int | list | tuple = 0,
                     crops: list[dict] | None = None,
                     loop: bool = False,
                     repeats: list[int] | None = None,
                     stagger: str = "off", ease: str = "sine",
                     dotsize: int = 1, travel: float = 0.0, tint: float = 0.0,
                     trail: int = 0, shade: bool = False, adjust=None,
                     palette=None, palette_depth: int = 0,
                     path: str = "pour", match: str = "morton",
                     dot_shape: str = "square",
                     xfade: float = 0.0, xfade_steps: int = 1,
                     xfade_cap: int = MAX_TOTAL_FRAMES,
                     bg: Image.Image | None = None):
    """Streaming chain (same pixels as _iter_morph_chain_core).

    `xfade` 0..1 + `xfade_steps` insert linear blends per gap
    (numpy-only; 0 = off = legacy bytes). The wrap blend follows the
    chain `loop` flag (closed loop closes smoothly). `xfade_cap`
    bounds blends (inputs never dropped). Default off.
    With `bg` (opaque RGB at the canvas size) transparent chain slots
    (B, C, ...) keep their alpha through the fit and flatten over it.
    """
    from app.xfade import normalize_xfade, normalize_xfade_steps, xfade_stream

    core = _iter_morph_chain_core(
        imgs, method=method, threshold=threshold, pixel_size=pixel_size,
        frames=frames, seed=seed, wind=wind, mode=mode, amount=amount,
        max_side=max_side, hold_start=hold_start, hold_end=hold_end,
        hold_joint=hold_joint, crops=crops, loop=loop, repeats=repeats,
        stagger=stagger, ease=ease, dotsize=dotsize, travel=travel,
        tint=tint, trail=trail, shade=shade, adjust=adjust,
        palette=palette, palette_depth=palette_depth, path=path,
        match=match, dot_shape=dot_shape, bg=bg)
    if normalize_xfade(xfade) <= 0.0 or normalize_xfade_steps(xfade_steps) <= 0:
        yield from core
        return
    yield from xfade_stream(core, amount=xfade, steps=xfade_steps,
                            cap=xfade_cap, loop=bool(loop))


def morph_chain_frames(imgs: list[Image.Image], method: str = "bayer8",
                       threshold: float = 128.0, pixel_size: int = 1,
                       frames: int = 8, seed: int = 0xD15C,
                       wind: tuple[float, float] = (120.0, -40.0),
                       mode: str = "wind", amount: float = 1.0,
                       max_side: int = 480,
                       hold_start: int = 0, hold_end: int = 0,
                       hold_joint: int | list | tuple = 0,
                       crops: list[dict] | None = None,
                       loop: bool = False,
                       repeats: list[int] | None = None,
                       stagger: str = "off", ease: str = "sine",
                       dotsize: int = 1, travel: float = 0.0, tint: float = 0.0,
                       trail: int = 0, shade: bool = False, adjust=None,
                       palette=None, palette_depth: int = 0,
                       path: str = "pour", match: str = "morton",
                       dot_shape: str = "square",
                       xfade: float = 0.0, xfade_steps: int = 1,
                       xfade_cap: int = MAX_TOTAL_FRAMES,
                       bg: Image.Image | None = None) -> list[Image.Image]:
    """Chain swap A -> B -> C ... through particle clouds (v1.8 Fase 1).

    All images fitted to the same HxW (rest cover-fit to A), dithered with
    the same engine. Frames split per segment; each segment marches q over
    [0, 1] inclusive (assembled -> cloud -> assembled) so joints meet
    assembled with no pop. hold_start / hold_end freeze the first / last
    form; hold_joint freezes every interior form so each form reads
    (int = same for all joints, list/tuple = per-joint exact share).
    amount 0 gives hard cuts (strict 0=off). Deterministic per segment
    seed (seed + k). With loop=True the last form morphs back into the
    first (closed loop, no hard cut). With travel > 0 (F3) non-blocks
    legs pour src -> dst via spatial-sort matching (0 = legacy cloud).
    With tint > 0 (F4) dots carry source colors (0 = legacy BW).
    With trail > 0 (F5) past dots linger as fading ghosts (0 = legacy).
    With shade on (F6) dots swell by source darkness (off = uniform).
    With adjust set, sources grade first (identity = legacy).
    With palette set (F7: "SOURCE"|inks), dots print the inks at full
    strength (None = legacy BW).
    `xfade`/`xfade_steps` insert smoothing blends (0 = off = legacy).
    """
    return list(iter_morph_chain(imgs, method=method, threshold=threshold,
                pixel_size=pixel_size, frames=frames, seed=seed,
                wind=wind, mode=mode, amount=amount,
                max_side=max_side, hold_start=hold_start,
                hold_end=hold_end, hold_joint=hold_joint,
                crops=crops, loop=loop,
                repeats=repeats,
                stagger=stagger, ease=ease, dotsize=dotsize,
                travel=travel, tint=tint, trail=trail, shade=shade,
                adjust=adjust, palette=palette,
                palette_depth=palette_depth, path=path,
                match=match, dot_shape=dot_shape,
                xfade=xfade, xfade_steps=xfade_steps, xfade_cap=xfade_cap,
                bg=bg))


__all__ = ["_fit_cover", "_refit_coords", "iter_dissolve", "dissolve_frames",
           "morph_frames", "iter_morph_chain", "morph_chain_frames"]
