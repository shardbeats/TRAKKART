"""LIQUID ink: two-resolution Eulerian ink bloom (Stam 1999 stable fluids).

The look follows the technique of Volcomix/ink-drop (MIT) and the
PavelDoGreat/WebGL-Fluid-Simulation ink preset: continuous injection of dye
and momentum, vorticity confinement, a Jacobi pressure projection and dye
advected at a higher resolution than the velocity grid. Only the equations
are reimplemented here (numpy); no shader code is copied.

Velocity/pressure live on a coarse grid (INK_VEL_SIDE, capped by the dye
grid) while dye lives on a finer grid (INK_DYE_SIDE), so filaments survive
the advection. Splats are injected at frame start over the first
INK_SPLAT_SPAN steps; each adds a gaussian dye blob plus a directed momentum
kick with a tangential swirl. Curl confinement keeps tendrils alive. The
baked dye is normalized by robust percentiles and applied as a multiply
pigment (``base * (1 - amount * alpha)``), so gray stays gray and the photo
keeps its color.

Walls are opt-in (``walls=``) and stay solid; ``liquid_ink`` no longer
derives them from photo edges. ``amount=0`` is an identity (aliased input).
``progress=None`` renders the still peak (INK_STILL_STEPS); numeric progress
maps to ``int(progress * INK_ANIM_STEPS)``. Intermediate (u, v, dye) states
are cached per sim key (stride snapshots), so a frame continues from the
nearest cached step; bytes stay identical to a from-zero run.

Accepts a PIL Image (returns a PIL Image) or a uint8 HxWx3 ndarray (returns
an ndarray) so unit tests and the pipeline share one entry.
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass

import numpy as np

from app.liquid_fields import remap_bilinear, sample_blobs

INK_DYE_SIDE = 512
INK_VEL_SIDE = 128
INK_SIM_SIDE = INK_DYE_SIDE  # legacy alias (older docs/tests)
INK_STILL_STEPS = 60
INK_ANIM_STEPS = 120
PRESSURE_ITERS = 24
INK_DT = 1.0 / 60.0

_INK_SPLATS = 12
_INK_SPLAT_SPAN = 30
_INK_SPLAT_FORCE = 3.0  # domain widths per second (scaled by grid size)
_INK_SPLAT_SWIRL = 2.5  # tangential momentum, same units
_INK_SPLAT_DYE = 2.5    # dye mass added per splat (gaussian peak)
_INK_SPLAT_SIGMA = 0.8  # splat radius as a fraction of the blob radius
_INK_VEL_DISSIPATE = 0.18
_INK_DYE_DISSIPATE = 0.24
_INK_VORTICITY = 20.0
_INK_CFL = 1.2  # max velocity displacement per step, velocity cells
_INK_SHARPEN = 0.1
_INK_DETAIL = 0.35  # neutral Detail value (maps to _INK_SHARPEN)
_INK_FLOW = 1.15  # neutral Flow value (momentum multiplier)
_INK_DENSITY = 0.5  # neutral Density value (maps to _INK_ALPHA_E0/E1)
_INK_ALPHA_PCT = 99.0
_INK_ALPHA_E0 = 0.30
_INK_ALPHA_E1 = 0.62
_INK_DEFORM = 0.5        # approved look: clear drag, photo stays legible
_INK_DEFORM_CAP = 0.15   # max drag as a fraction of the shorter side
_INK_DEFORM_FADE = 0.08  # border fade so the edge clamp leaves no streaks
_INK_COLOR_MODE = "photo"  # approved look: splats carry the photo's color
_INK_COLOR_GAIN = 0.55     # sampled splat color darkened to stay readable
_INK_COLOR_SAT = 1.15      # mild saturation lift so ink reads as pigment
_INK_COLOR_WINDOW = 0.04   # color sample radius as a fraction of the short side


@dataclass(frozen=True)
class InkParams:
    """Normalized solver knobs for one ink bake (defaults = tuned look)."""

    splats: int = _INK_SPLATS
    spread: int = _INK_SPLAT_SPAN
    scale: float = 1.0
    flow: float = _INK_FLOW
    swirl: float = 1.0
    dye_gain: float = _INK_SPLAT_DYE
    splat_sigma: float = _INK_SPLAT_SIGMA
    vorticity: float = _INK_VORTICITY
    vel_diss: float = _INK_VEL_DISSIPATE
    dye_diss: float = _INK_DYE_DISSIPATE
    cfl: float = _INK_CFL
    pressure: int = PRESSURE_ITERS
    vel_side: int = INK_VEL_SIDE


def _as_float(value, default: float) -> float:
    if value is None:
        return float(default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _as_int(value, default: int) -> int:
    if value is None:
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _ink_params(*, splats=None, spread=None, scale=1.0, flow=_INK_FLOW, swirl=1.0,
                dye_gain=None, splat_sigma=None, vorticity=None,
                vel_diss=None, dye_diss=None, cfl=None, pressure=None,
                vel_side=None) -> InkParams:
    """Clamp UI/direct-API values into a hashable InkParams (never raises)."""
    return InkParams(
        splats=max(1, _as_int(splats, _INK_SPLATS)),
        spread=max(1, _as_int(spread, _INK_SPLAT_SPAN)),
        scale=max(1e-3, _as_float(scale, 1.0)),
        flow=max(0.0, _as_float(flow, _INK_FLOW)),
        swirl=max(0.0, _as_float(swirl, 1.0)),
        dye_gain=max(0.0, _as_float(dye_gain, _INK_SPLAT_DYE)),
        splat_sigma=max(1e-3, _as_float(splat_sigma, _INK_SPLAT_SIGMA)),
        vorticity=max(0.0, _as_float(vorticity, _INK_VORTICITY)),
        vel_diss=max(0.0, _as_float(vel_diss, _INK_VEL_DISSIPATE)),
        dye_diss=max(0.0, _as_float(dye_diss, _INK_DYE_DISSIPATE)),
        cfl=max(1e-3, _as_float(cfl, _INK_CFL)),
        pressure=max(0, _as_int(pressure, PRESSURE_ITERS)),
        vel_side=max(4, _as_int(vel_side, INK_VEL_SIDE)),
    )


def _detail_sharpen(detail) -> float:
    """Detail 0..1 -> unsharp gain (0.35 = 0.1; 0 = soft, 1 = crisp)."""
    d = _INK_DETAIL if detail is None else min(1.0, max(0.0, _as_float(detail, _INK_DETAIL)))
    return _INK_SHARPEN * (d / _INK_DETAIL)


def _alpha_edges(density) -> tuple[float, float]:
    """Density 0..1 -> alpha smoothstep edges (0.5 = current 0.30/0.62)."""
    d = _INK_DENSITY if density is None else min(1.0, max(0.0, _as_float(density, _INK_DENSITY)))
    k = 0.5 - d
    return _INK_ALPHA_E0 + k * 0.60, _INK_ALPHA_E1 + k * 0.66


def _ink_shade(rgb) -> np.ndarray:
    """Darken and slightly saturate a sampled color so ink stays readable."""
    c = np.clip(np.asarray(rgb, dtype=np.float32), 0.0, 1.0) * _INK_COLOR_GAIN
    gray = c.mean(axis=-1, keepdims=True)
    return np.clip(gray + (c - gray) * _INK_COLOR_SAT, 0.0, 1.0).astype(np.float32)


def _color_key(colors) -> bytes:
    """Stable 8-byte digest of the per-splat colors (cache isolation)."""
    if colors is None:
        return b""
    c = np.clip(np.asarray(colors, dtype=np.float32) * 255.0, 0.0, 255.0)
    return hashlib.blake2b(c.astype(np.uint8).tobytes(), digest_size=8).digest()


def _resize_rgb(rgb, w: int, h: int) -> np.ndarray:
    """Resample an RGB float field to (h, w) channel by channel."""
    f = np.asarray(rgb, dtype=np.float32)
    if f.shape == (h, w, 3):
        return f
    from PIL import Image
    chans = [_resize_float(f[..., c], w, h, Image.LANCZOS) for c in range(3)]
    return np.stack(chans, axis=-1).astype(np.float32)


def _splat_colors(base, dh: int, dw: int, seed, splats) -> np.ndarray:
    """Sample one shaded RGB per splat from the photo at its origin.

    Relies on the same ``sample_blobs`` centers used by ``_splat_specs`` so
    colors line up with the injection plan. Each color is the mean of a
    small window (~4% of the short side) around the center, then passed
    through ``_ink_shade`` so ink stays readable.
    """
    from PIL import Image
    b = np.asarray(base)
    if b.dtype != np.uint8:
        b = np.clip(b, 0, 255).astype(np.uint8)
    n = max(1, _as_int(splats, _INK_SPLATS))
    s = _coerce_seed(seed)
    rgb = np.asarray(Image.fromarray(b).resize((dw, dh), Image.LANCZOS),
                     dtype=np.float32) / 255.0
    centers, _, _ = sample_blobs(dh, dw, n, s)
    rad = max(3, int(round(_INK_COLOR_WINDOW * float(min(dh, dw)))))
    out = np.empty((n, 3), dtype=np.float32)
    for i, (cy, cx) in enumerate(centers):
        y0, y1 = max(0, int(cy) - rad), min(dh, int(cy) + rad + 1)
        x0, x1 = max(0, int(cx) - rad), min(dw, int(cx) + rad + 1)
        out[i] = rgb[y0:y1, x0:x1].reshape(-1, 3).mean(axis=0)
    return _ink_shade(out)


# Continuation cache: snapshots of (u, v, field) at stride multiples, per sim
# key (grid, seed, splat count, wall fingerprint, full solver params, color).
# Advancing from a snapshot is bitwise identical to recomputing from step 0;
# injection is a pure function of the step index and seed.
_STRIDE = 10
_MAX_SNAPSHOTS = 16
_MAX_KEYS = 4
_STATE: dict[tuple, list[tuple[int, tuple[np.ndarray, ...]]]] = {}
_STATE_LOCK = threading.Lock()


def _reset_state_cache() -> None:
    """Drop every continuation snapshot (tests / after monkeypatched constants)."""
    with _STATE_LOCK:
        _STATE.clear()


def _cache_lookup(key, n: int):
    """Largest cached snapshot ``k <= n`` for key; LRU-touch the key."""
    with _STATE_LOCK:
        snaps = _STATE.get(key)
        if not snaps:
            return None, 0
        best = None
        for steps, state in snaps:
            if steps <= n and (best is None or steps > best[0]):
                best = (steps, state)
        if best is None:
            return None, 0
        _STATE[key] = _STATE.pop(key)  # most recently used last
        return best[1], best[0]


def _cache_store(key, snapshots) -> None:
    """Merge snapshots under the lock, capping snapshots and live keys."""
    if not snapshots:
        return
    with _STATE_LOCK:
        snaps = _STATE.setdefault(key, [])
        if len(_STATE) > _MAX_KEYS:
            for old in list(_STATE):
                if old != key:
                    del _STATE[old]
                    break
        merged = {steps: state for steps, state in snaps}
        for steps, state in snapshots:
            merged[steps] = state
        ordered = sorted(merged.items())
        _STATE[key] = ordered[-_MAX_SNAPSHOTS:]  # drop oldest steps


def _coerce_walls(walls, h: int, w: int) -> np.ndarray:
    """Solid mask at (h, w); non-matching masks resample nearest."""
    if walls is None:
        return np.zeros((h, w), dtype=bool)
    wall = np.asarray(walls, dtype=bool)
    if wall.shape != (h, w):
        from PIL import Image
        wall = np.asarray(Image.fromarray((wall * 255).astype(np.uint8)).resize((w, h), Image.NEAREST), dtype=bool)
    return wall


def _wall_fingerprint(wall: np.ndarray) -> bytes:
    """Stable 8-byte digest of the (possibly large) wall mask."""
    return hashlib.blake2b(wall.tobytes(), digest_size=8).digest()


def _coerce_seed(seed) -> int:
    """Coerce any seed to a uint32 int (bad types -> 0, never raises)."""
    try:
        return int(seed) % (2 ** 32)
    except (TypeError, ValueError):
        return 0


def ink_walls(luma_small) -> np.ndarray:
    """Solid mask from luminance edges: Sobel magnitude > 80th percentile.

    Flat input yields no walls (strict > against a zero threshold).
    """
    f = np.asarray(luma_small, dtype=np.float32)
    gy, gx = np.gradient(f)
    mag = np.sqrt(gx * gx + gy * gy).astype(np.float32)
    return mag > float(np.percentile(mag, 80))


def _vel_size(h: int, w: int, vel_side: int = INK_VEL_SIDE) -> tuple[int, int]:
    """Velocity/pressure grid: coarse target, never finer than the dye grid."""
    scale = min(1.0, float(vel_side) / float(max(h, w)))
    vh = min(int(h), max(4, int(round(h * scale))))
    vw = min(int(w), max(4, int(round(w * scale))))
    return max(1, vh), max(1, vw)


def _resize_float(field, w: int, h: int, resample=None) -> np.ndarray:
    """Resample a float field to (h, w) (Pillow, bilinear by default)."""
    f = np.asarray(field, dtype=np.float32)
    if f.shape == (h, w):
        return f
    from PIL import Image
    if resample is None:
        resample = Image.BILINEAR
    img = Image.fromarray(f, mode="F")
    return np.asarray(img.resize((int(w), int(h)), resample), dtype=np.float32)


def _sample(field, sy, sx) -> np.ndarray:
    """Bilinear sample of ``field`` at float coords (sy, sx), edge-clamped."""
    f = np.asarray(field, dtype=np.float32)
    h, w = int(f.shape[0]), int(f.shape[1])
    sy = np.clip(sy, 0.0, max(float(h) - 1.001, 0.0))
    sx = np.clip(sx, 0.0, max(float(w) - 1.001, 0.0))
    y0 = sy.astype(np.int32)
    x0 = sx.astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (sy - y0).astype(np.float32)
    fx = (sx - x0).astype(np.float32)
    if f.ndim == 3:
        fy = fy[..., None]
        fx = fx[..., None]
    return (f[y0, x0] * (1.0 - fy) * (1.0 - fx) + f[y0, x1] * (1.0 - fy) * fx
            + f[y1, x0] * fy * (1.0 - fx) + f[y1, x1] * fy * fx).astype(np.float32)


def advect(field, u, v) -> np.ndarray:
    """Same-grid semi-Lagrangian advection: sample at pos - dt*(u, v)."""
    f = np.asarray(field, dtype=np.float32)
    h, w = int(f.shape[0]), int(f.shape[1])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return _sample(f, yy - np.asarray(v, dtype=np.float32) * INK_DT,
                   xx - np.asarray(u, dtype=np.float32) * INK_DT)


def project(u, v, iters=PRESSURE_ITERS, walls=None) -> tuple[np.ndarray, np.ndarray]:
    """Jacobi pressure projection: divergence-free velocity, Neumann walls.

    Wall cells (and the outer border) use p_neighbor = p_center, and
    velocity is zeroed inside walls before and after the solve.
    """
    uu = np.asarray(u, dtype=np.float32).copy()
    vv = np.asarray(v, dtype=np.float32).copy()
    h, w = int(uu.shape[0]), int(uu.shape[1])
    if walls is None:
        wall = np.zeros((h, w), dtype=bool)
    else:
        wall = np.asarray(walls, dtype=bool)
    try:
        n = max(0, int(iters))
    except (TypeError, ValueError):
        n = PRESSURE_ITERS
    uu[wall] = 0.0
    vv[wall] = 0.0
    up = np.pad(uu, 1, mode="edge")
    vp = np.pad(vv, 1, mode="edge")
    div = ((up[1:-1, 2:] - up[1:-1, :-2]) + (vp[2:, 1:-1] - vp[:-2, 1:-1])) * 0.5
    div = div.astype(np.float32)
    div[wall] = 0.0
    p = np.zeros((h, w), dtype=np.float32)
    wm = np.pad(wall, 1, mode="constant", constant_values=True)
    wL = wm[1:-1, :-2]
    wR = wm[1:-1, 2:]
    wU = wm[:-2, 1:-1]
    wD = wm[2:, 1:-1]
    for _ in range(n):
        pp = np.pad(p, 1, mode="edge")
        pL = np.where(wL, p, pp[1:-1, :-2])
        pR = np.where(wR, p, pp[1:-1, 2:])
        pU = np.where(wU, p, pp[:-2, 1:-1])
        pD = np.where(wD, p, pp[2:, 1:-1])
        p = ((pL + pR + pU + pD - div) * 0.25).astype(np.float32)
    pp = np.pad(p, 1, mode="edge")
    pL = np.where(wL, p, pp[1:-1, :-2])
    pR = np.where(wR, p, pp[1:-1, 2:])
    pU = np.where(wU, p, pp[:-2, 1:-1])
    pD = np.where(wD, p, pp[2:, 1:-1])
    uu = (uu - (pR - pL) * 0.5).astype(np.float32)
    vv = (vv - (pD - pU) * 0.5).astype(np.float32)
    uu[wall] = 0.0
    vv[wall] = 0.0
    return uu, vv


def _splat_specs(dh: int, dw: int, vh: int, vw: int, s: int,
                 params: InkParams) -> list[tuple]:
    """Deterministic injection plan: (step, cy, cx, sigma, fx, fy, swing, dye)."""
    n = params.splats
    centers, radii, _phi = sample_blobs(dh, dw, n, s)
    rng = np.random.default_rng((s ^ 0x9E3779B9) % (2 ** 32))
    angles = rng.uniform(0.0, 2.0 * np.pi, size=n)
    gains = rng.uniform(0.55, 1.0, size=n)
    swirls = rng.uniform(-1.0, 1.0, size=n)
    base = float(min(dh, dw))
    unit = float(max(vh, vw))
    sig_lo = max(1.5, 0.03 * base)
    sig_hi = max(2.5, 0.09 * base)
    specs = []
    for i, ((cy, cx), r) in enumerate(zip(centers.tolist(), radii.tolist())):
        step = int(round(float(i) * float(params.spread) / float(n)))
        base_sigma = float(np.clip(float(r) * params.splat_sigma, sig_lo, sig_hi))
        sigma = float(np.clip(base_sigma * params.scale,
                              sig_lo * min(params.scale, 1.0), 0.30 * base))
        amp = params.flow * float(_INK_SPLAT_FORCE) * unit * float(gains[i])
        swing = params.swirl * float(_INK_SPLAT_SWIRL) * unit * float(swirls[i]) * float(gains[i])
        fx = amp * float(np.cos(angles[i]))
        fy = amp * float(np.sin(angles[i]))
        specs.append((step, float(cy), float(cx), sigma, fx, fy, swing, params.dye_gain))
    return specs


def _inject(u, v, field, spec, wall_v, wall_d, color=None) -> None:
    """Add one gaussian dye blob plus directed momentum + tangential swirl.

    ``field`` is ``(dh, dw, C)``: channel 0 is dye mass, channels 1..3 are
    premultiplied RGB when ``color`` is given (photo mode).
    """
    _step_i, cy, cx, sigma, fx, fy, swing, dye_gain = spec
    dh, dw = int(field.shape[0]), int(field.shape[1])
    vh, vw = int(u.shape[0]), int(u.shape[1])

    # Dye window (dye grid).
    cut = 3.0 * sigma
    y0, y1 = max(0, int(cy - cut)), min(dh, int(cy + cut) + 1)
    x0, x1 = max(0, int(cx - cut)), min(dw, int(cx + cut) + 1)
    if y1 > y0 and x1 > x0:
        yy = np.arange(y0, y1, dtype=np.float32)[:, None] - cy
        xx = np.arange(x0, x1, dtype=np.float32)[None, :] - cx
        r2 = yy * yy + xx * xx
        delta = (float(dye_gain)
                 * np.exp(-r2 / (2.0 * sigma * sigma))).astype(np.float32)
        field[y0:y1, x0:x1, 0] += delta
        if color is not None and field.shape[-1] == 4:
            field[y0:y1, x0:x1, 1:] += (delta[..., None]
                                        * np.asarray(color, dtype=np.float32))

    # Velocity window (velocity grid).
    sy = float(vh) / float(dh)
    sx = float(vw) / float(dw)
    scy, scx = cy * sy, cx * sx
    sig_v = max(2.5, sigma * 0.5 * (sy + sx))
    cut_v = 3.0 * sig_v
    vy0, vy1 = max(0, int(scy - cut_v)), min(vh, int(scy + cut_v) + 1)
    vx0, vx1 = max(0, int(scx - cut_v)), min(vw, int(scx + cut_v) + 1)
    if vy1 > vy0 and vx1 > vx0:
        gyy = np.arange(vy0, vy1, dtype=np.float32)[:, None] - scy
        gxx = np.arange(vx0, vx1, dtype=np.float32)[None, :] - scx
        rr = np.sqrt(gyy * gyy + gxx * gxx) + 1e-6
        prof = np.exp(-(gyy * gyy + gxx * gxx) / (2.0 * sig_v * sig_v)).astype(np.float32)
        uc = fx * prof + swing * prof * (-gyy / rr)
        vc = fy * prof + swing * prof * (gxx / rr)
        u[vy0:vy1, vx0:vx1] += uc.astype(np.float32)
        v[vy0:vy1, vx0:vx1] += vc.astype(np.float32)

    u[wall_v] = 0.0
    v[wall_v] = 0.0
    field[wall_d] = 0.0


def _vorticity(u, v, params: InkParams) -> tuple[np.ndarray, np.ndarray]:
    """Vorticity-confinement force from the curl magnitude gradient."""
    up = np.pad(u, 1, mode="edge")
    vp = np.pad(v, 1, mode="edge")
    curl = ((vp[1:-1, 2:] - vp[1:-1, :-2]) - (up[2:, 1:-1] - up[:-2, 1:-1])) * 0.5
    curl = curl.astype(np.float32)
    mag = np.abs(curl)
    mp = np.pad(mag, 1, mode="edge")
    fx = (mp[1:-1, 2:] - mp[1:-1, :-2]) * 0.5
    fy = (mp[2:, 1:-1] - mp[:-2, 1:-1]) * 0.5
    norm = np.sqrt(fx * fx + fy * fy) + 1e-4
    fx = fx / norm
    fy = fy / norm
    scale = float(params.vorticity) * INK_DT
    return (fx * curl * scale).astype(np.float32), (-fy * curl * scale).astype(np.float32)


def _step(u, v, field, wall_v, wall_d,
          yy_v, xx_v, yy_d, xx_d,
          params: InkParams, Sy=None, Sx=None,
          carry_map: bool = False):
    """One step: vorticity, projection, velocity + dye/color advection, walls.

    ``field`` is ``(dh, dw, C)``; the same semi-Lagrangian sample advects
    mass and premultiplied color together. With ``carry_map`` it also drags
    a map of source coordinates (Sy, Sx), so the photo can later be warped
    by the accumulated flow.
    """
    cap = float(params.cfl) / INK_DT
    fu, fv = _vorticity(u, v, params)
    u = np.clip(u + fu, -cap, cap).astype(np.float32)
    v = np.clip(v + fv, -cap, cap).astype(np.float32)
    u, v = project(u, v, params.pressure, walls=wall_v)
    u = np.clip(u, -cap, cap).astype(np.float32)
    v = np.clip(v, -cap, cap).astype(np.float32)

    sy = yy_v - v * INK_DT
    sx = xx_v - u * INK_DT
    keep_v = 1.0 / (1.0 + float(params.vel_diss) * INK_DT)
    u = (_sample(u, sy, sx) * keep_v).astype(np.float32)
    v = (_sample(v, sy, sx) * keep_v).astype(np.float32)

    dh, dw = int(field.shape[0]), int(field.shape[1])
    vh, vw = int(u.shape[0]), int(u.shape[1])
    ud = _resize_float(u, dw, dh) * (float(dw) / float(vw))
    vd = _resize_float(v, dw, dh) * (float(dh) / float(vh))
    keep_d = 1.0 / (1.0 + float(params.dye_diss) * INK_DT)
    sy_d = yy_d - vd * INK_DT
    sx_d = xx_d - ud * INK_DT
    field = (_sample(field, sy_d, sx_d) * keep_d).astype(np.float32)
    if carry_map:
        Sy = _sample(Sy, sy_d, sx_d).astype(np.float32)
        Sx = _sample(Sx, sy_d, sx_d).astype(np.float32)

    u[wall_v] = 0.0
    v[wall_v] = 0.0
    field[wall_d] = 0.0
    if carry_map:
        return u, v, field, Sy, Sx
    return u, v, field


def _sharpen(dye, gain: float = _INK_SHARPEN) -> np.ndarray:
    """Unsharp the dye once at output: keeps filament edges crisp."""
    f = np.asarray(dye, dtype=np.float32)
    p = np.pad(f, 1, mode="edge")
    blur = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
            + p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:]) * 0.125
    return np.maximum(f + float(gain) * (f - blur), 0.0).astype(np.float32)


def _empty_state(dh, dw, vh, vw, channels=1) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Zero velocity plus a zero field with ``channels`` trailing channels."""
    field = np.zeros((dh, dw, max(1, int(channels))), dtype=np.float32)
    return (np.zeros((vh, vw), dtype=np.float32),
            np.zeros((vh, vw), dtype=np.float32),
            field)


def _snapshot(state) -> tuple[np.ndarray, ...]:
    """Immutable copy of (u, v, field) for the continuation cache."""
    return tuple(np.array(a, copy=True) for a in state)


def _fade_smoothstep(t) -> np.ndarray:
    """Smoothstep on [0, 1] (used by the border fade)."""
    t = np.clip(t, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _deform_edge(h: int, w: int) -> np.ndarray:
    """Border mask that fades the drag to zero over the outer 8%."""
    yn = np.arange(h, dtype=np.float32)[:, None] / max(h - 1, 1)
    xn = np.arange(w, dtype=np.float32)[None, :] / max(w - 1, 1)
    fy = (_fade_smoothstep(yn / _INK_DEFORM_FADE)
          * _fade_smoothstep((1.0 - yn) / _INK_DEFORM_FADE))
    fx = (_fade_smoothstep(xn / _INK_DEFORM_FADE)
          * _fade_smoothstep((1.0 - xn) / _INK_DEFORM_FADE))
    return (fy * fx).astype(np.float32)


def _bake(h, w, seed, steps, walls=None, splats: int | None = None, *,
          carry_map: bool = False, spread=None, scale=1.0, flow=_INK_FLOW,
          swirl=1.0, dye_gain=None, splat_sigma=None, vorticity=None,
          vel_diss=None, dye_diss=None, cfl=None, pressure=None,
          vel_side=None, splat_colors=None,
          ink_color: str = "black") -> tuple[np.ndarray, np.ndarray | None,
                                             np.ndarray | None, np.ndarray | None]:
    """Raw dye field, premultiplied color and flow map for one bake.

    Returns ``(dye, pig, off_y, off_x)``. ``dye`` is the mass channel
    ``(dh, dw)``; ``pig`` is ``(dh, dw, 3)`` premultiplied RGB when the bake
    is colored (``ink_color="photo"``), otherwise None. Offsets are
    ``Sy - yy`` / ``Sx - xx`` in dye-grid pixels when ``carry_map``;
    otherwise both are None. The map uses the same semi-Lagrangian sample
    as the dye, so pigment and photo follow one trajectory. Sharpening and
    detail stay out of here: they are output-only and never enter the
    continuation cache.
    """
    dh, dw = max(1, int(h)), max(1, int(w))
    try:
        n = max(0, int(steps))
    except (TypeError, ValueError):
        n = INK_STILL_STEPS
    s = _coerce_seed(seed)
    mode = ink_color if ink_color in ("photo", "shadow", "black") else "black"
    colors = splat_colors
    if mode == "photo" and colors is None:
        mode = "black"
    channels = 4 if mode == "photo" else 1
    params = _ink_params(splats=splats, spread=spread, scale=scale, flow=flow,
                         swirl=swirl, dye_gain=dye_gain, splat_sigma=splat_sigma,
                         vorticity=vorticity, vel_diss=vel_diss, dye_diss=dye_diss,
                         cfl=cfl, pressure=pressure, vel_side=vel_side)
    vh, vw = _vel_size(dh, dw, params.vel_side)
    wall = _coerce_walls(walls, dh, dw)
    wall_v = _coerce_walls(walls, vh, vw)
    key = (dh, dw, vh, vw, s, _wall_fingerprint(wall), params, bool(carry_map),
           mode, _color_key(colors) if mode == "photo" else b"")
    yy_d, xx_d = np.mgrid[0:dh, 0:dw].astype(np.float32)
    yy_v, xx_v = np.mgrid[0:vh, 0:vw].astype(np.float32)
    state, start = _cache_lookup(key, n)
    specs = _splat_specs(dh, dw, vh, vw, s, params)
    Sy = Sx = None
    if state is None:
        u, v, field = _empty_state(dh, dw, vh, vw, channels)
        if carry_map:
            Sy = yy_d.copy()
            Sx = xx_d.copy()
        for i, spec in enumerate(specs):
            if spec[0] == 0:
                color = colors[i] if mode == "photo" and colors is not None else None
                _inject(u, v, field, spec, wall_v, wall, color=color)
        start = 0
        first = (u, v, field) if not carry_map else (u, v, field, Sy, Sx)
        pending = [(0, _snapshot(first))]
    else:
        u, v, field = (np.array(a, copy=True) for a in state[:3])
        if carry_map:
            Sy, Sx = (np.array(a, copy=True) for a in state[3:5])
        pending = []
    for step in range(start + 1, n + 1):
        for i, spec in enumerate(specs):
            if spec[0] == step:
                color = colors[i] if mode == "photo" and colors is not None else None
                _inject(u, v, field, spec, wall_v, wall, color=color)
        stepped = _step(u, v, field, wall_v, wall, yy_v, xx_v, yy_d, xx_d,
                        params, Sy=Sy, Sx=Sx, carry_map=carry_map)
        if carry_map:
            u, v, field, Sy, Sx = stepped
        else:
            u, v, field = stepped
        if step % _STRIDE == 0 or step == n:
            snap = (u, v, field) if not carry_map else (u, v, field, Sy, Sx)
            pending.append((step, _snapshot(snap)))
    _cache_store(key, pending)
    # Copy: callers may mutate the result without poisoning the snapshots.
    dye_out = np.array(field[..., 0], dtype=np.float32, copy=True)
    pig_out = (np.array(field[..., 1:], dtype=np.float32, copy=True)
               if channels == 4 else None)
    if carry_map:
        off_y = np.array(Sy - yy_d, dtype=np.float32, copy=True)
        off_x = np.array(Sx - xx_d, dtype=np.float32, copy=True)
        return dye_out, pig_out, off_y, off_x
    return dye_out, pig_out, None, None


def ink_dye(h, w, seed, steps, walls=None, splats: int | None = None, *,
            spread=None, scale=1.0, flow=_INK_FLOW, swirl=1.0, dye_gain=None,
            splat_sigma=None, vorticity=None, vel_diss=None, dye_diss=None,
            cfl=None, pressure=None, vel_side=None, detail=None) -> np.ndarray:
    """Baked dye field (float32 HxW): continuous injection + N stable steps.

    Dye lives at (h, w); velocity/pressure live on a coarser grid derived
    from it and its side is ``vel_side``. ``splats=None`` uses
    ``_INK_SPLATS``. Each splat is a gaussian dye blob plus a directed
    momentum kick with a tangential swirl, injected at its scheduled step
    (step 0 included). Every step computes curl confinement, projects with
    ``pressure`` Jacobi iterations and advects velocity and dye
    semi-Lagrangian. Dye and velocity are zeroed inside wall cells each
    step. ``detail`` only sharpens the final field (it never enters the
    continuation cache).
    """
    dye, _, _, _ = _bake(h, w, seed, steps, walls=walls, splats=splats,
                         spread=spread, scale=scale, flow=flow, swirl=swirl,
                         dye_gain=dye_gain, splat_sigma=splat_sigma,
                         vorticity=vorticity, vel_diss=vel_diss,
                         dye_diss=dye_diss, cfl=cfl, pressure=pressure,
                         vel_side=vel_side)
    dh, dw = max(1, int(h)), max(1, int(w))
    out = _sharpen(dye, _detail_sharpen(detail))
    out[_coerce_walls(walls, dh, dw)] = 0.0
    return np.array(out, dtype=np.float32, copy=True)


def liquid_ink(arr, amount, seed: int = 0x1CE, progress: float | None = None,
               walls=None, *, scale=1.0, flow=_INK_FLOW, swirl=1.0, density=0.5,
               splats=None, spread=None, detail=_INK_DETAIL, vorticity=None,
               vel_diss=None, dye_diss=None, dye_gain=None, splat_sigma=None,
               pressure=None, cfl=None, vel_side=None, dye_side=None,
               deform=_INK_DEFORM, ink_color=_INK_COLOR_MODE):
    """Ink pigment over arr: ``base * (1 - amount * alpha * (1 - ink_rgb))``.

    amount 0 = identity (aliased). progress=None renders the still peak
    (INK_STILL_STEPS); numeric progress maps to int(progress * INK_ANIM_STEPS).
    walls is an optional solid mask (no photo edges are used by default).
    ``density`` moves the alpha curve and ``detail`` the final unsharp; both
    are output-only (they do not invalidate continuations). ``dye_side`` caps
    the dye grid resolution. ``deform`` drags the photo with the accumulated
    flow before pigmenting (0 = pigment only). ``ink_color`` picks the
    pigment model: ``"photo"`` samples each splat from the image and drags
    that color with the flow, ``"shadow"`` darkens toward the local photo
    color instead (colored shadow), and ``"black"`` is the legacy pigment.
    Returns the same kind as the input (PIL Image in -> PIL Image out, else
    uint8 HxWx3 ndarray).
    """
    if not amount:
        return arr
    from PIL import Image
    pil_in = isinstance(arr, Image.Image)
    base = np.asarray(arr)
    h, w = int(base.shape[0]), int(base.shape[1])
    amt = float(amount)
    mode = ink_color if ink_color in ("photo", "shadow", "black") else _INK_COLOR_MODE
    if progress is None:
        steps = INK_STILL_STEPS
    else:
        steps = int(float(progress) * INK_ANIM_STEPS)
    side = INK_DYE_SIDE if dye_side is None else max(1, _as_int(dye_side, INK_DYE_SIDE))
    fit = min(1.0, float(side) / float(max(h, w)))
    dh = max(1, int(round(h * fit)))
    dw = max(1, int(round(w * fit)))
    d = 0.0 if deform is None else max(0.0, min(1.0, _as_float(deform, _INK_DEFORM)))
    carry = d > 0.0
    colors = _splat_colors(base, dh, dw, seed, splats) if mode == "photo" else None
    raw, pig, off_y, off_x = _bake(dh, dw, seed, steps, walls=walls, splats=splats,
                                   carry_map=carry, spread=spread, scale=scale,
                                   flow=flow, swirl=swirl, dye_gain=dye_gain,
                                   splat_sigma=splat_sigma, vorticity=vorticity,
                                   vel_diss=vel_diss, dye_diss=dye_diss, cfl=cfl,
                                   pressure=pressure, vel_side=vel_side,
                                   splat_colors=colors, ink_color=mode)
    dye = _sharpen(raw, _detail_sharpen(detail))
    dye[_coerce_walls(walls, dh, dw)] = 0.0
    lo = float(np.percentile(dye, 2.0))
    hi = float(np.percentile(dye, float(_INK_ALPHA_PCT)))
    if hi - lo < 1e-6:
        field = np.zeros((dh, dw), dtype=np.float32)
    else:
        field = np.clip((dye - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)
        e0, e1 = _alpha_edges(density)
        t = np.clip((field - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
        field = (t * t * (3.0 - 2.0 * t)).astype(np.float32)
    if (dh, dw) != (h, w):
        from PIL import Image as _Image
        field = _resize_float(field, w, h, _Image.LANCZOS)
    alpha = np.clip(field * amt, 0.0, 1.0)
    # Pigment color, sampled from the original photo before any deform remap.
    if mode == "photo":
        mass = np.maximum(raw, 1e-6)[..., None]
        ink_rgb = np.clip(pig / mass, 0.0, 1.0).astype(np.float32)
        if (dh, dw) != (h, w):
            ink_rgb = _resize_rgb(ink_rgb, w, h)
    elif mode == "shadow":
        ink_rgb = _ink_shade(base.astype(np.float32) / 255.0)
    else:
        ink_rgb = np.zeros((h, w, 3), dtype=np.float32)
    if carry:
        orig = base
        oy = _resize_float(off_y, w, h) * (float(h) / float(dh))
        ox = _resize_float(off_x, w, h) * (float(w) / float(dw))
        cap = _INK_DEFORM_CAP * float(min(h, w))
        oy = cap * np.tanh(oy / cap)
        ox = cap * np.tanh(ox / cap)
        edge = _deform_edge(h, w)
        base = remap_bilinear(orig, oy * d * edge, ox * d * edge)
        if walls is not None:
            base = np.where(_coerce_walls(walls, h, w)[..., None], orig, base)
    out = np.ascontiguousarray(np.clip(base.astype(np.float32)
                                       * (1.0 - alpha[..., None] * (1.0 - ink_rgb)),
                                       0.0, 255.0).astype(np.uint8))
    return Image.fromarray(out) if pil_in else out
