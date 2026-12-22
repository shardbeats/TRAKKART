"""LIQUID warp (E1): domain-warp pre-effect.

Pure numpy, no app.* imports (portable + revertible by design).
Displaces pixels with seeded value-noise fields, remapped
nearest with edge clamp. progress=None renders the peak statically;
a float frac scales displacement by sin(2*pi*frac) (loop-perfect)
while the field itself morphs between two seeded bakes
(weight (1-cos(2*pi*frac))/2, loop-perfect): the shape drifts
like real liquid instead of pulsing a frozen field. Deterministic
per (size, scale, seed, frac); amount 0 / joint fracs = identity.
"""

from __future__ import annotations

import functools
import math

import numpy as np

from app.coerce import clamp, num
from app.liquid_fields import peak_frac, remap_bilinear


def _value_noise(h: int, w: int, scale: float, seed: int) -> np.ndarray:
    """Seeded value noise in [-1, 1], bilinear upsampled to HxW."""
    rng = np.random.default_rng(int(seed))
    cells = max(2, int(round(float(scale) * 4.0)))
    gh = max(2, int(round(cells * h / max(w, 1))))
    gw = max(2, cells)
    coarse = rng.random((gh + 1, gw + 1)) * 2.0 - 1.0
    ys = np.linspace(0.0, float(gh), h)
    xs = np.linspace(0.0, float(gw), w)
    y0 = np.clip(ys.astype(int), 0, gh - 1)
    x0 = np.clip(xs.astype(int), 0, gw - 1)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    return ((coarse[y0][:, x0] * (1.0 - fy) * (1.0 - fx)
             + coarse[y0][:, x0 + 1] * (1.0 - fy) * fx
             + coarse[y0 + 1][:, x0] * fy * (1.0 - fx)
             + coarse[y0 + 1][:, x0 + 1] * fy * fx)).astype(np.float32)


@functools.lru_cache(maxsize=8)
def _warp_field(h: int, w: int, scale: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Baked static displacement field (unit amplitude). Pure + cached."""
    dx = _value_noise(h, w, scale, int(seed)).astype(np.float32)
    dy = _value_noise(h, w, scale, int(seed) ^ 0x9E37).astype(np.float32)
    return dx, dy


#: Second-bake seed drift (turbulence target). Fixed XOR so the pair stays
#: deterministic per warp_seed, loop-perfect, and reproducible in presets.
FIELD_B_XOR = 0x5BD1


def _fade5(t: np.ndarray) -> np.ndarray:
    """Quintic smootherstep fade (zero 1st/2nd derivatives at lattice bounds)."""
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _noise_smooth(h: int, w: int, cells: int, seed: int,
                  tileable_y: bool = False) -> np.ndarray:
    """Seeded value noise in [-1, 1] with quintic interpolation.

    Calm-warp path only (legacy `_value_noise` stays bilinear and untouched).
    `tileable_y` wraps the lattice vertically (last coarse row = first) so a
    rolled field has no seam: row 0 and row h-1 are bit-identical.
    """
    rng = np.random.default_rng(int(seed))
    gh = max(2, int(round(cells * h / max(w, 1))))
    gw = max(2, cells)
    coarse = rng.random((gh + 1, gw + 1)) * 2.0 - 1.0
    if tileable_y:
        coarse[gh, :] = coarse[0, :]
    ys = np.linspace(0.0, float(gh), h)
    xs = np.linspace(0.0, float(gw), w)
    y0 = np.clip(ys.astype(int), 0, gh - 1)
    x0 = np.clip(xs.astype(int), 0, gw - 1)
    fy = _fade5(ys - y0)[:, None]
    fx = _fade5(xs - x0)[None, :]
    return ((coarse[y0][:, x0] * (1.0 - fy) * (1.0 - fx)
             + coarse[y0][:, x0 + 1] * (1.0 - fy) * fx
             + coarse[y0 + 1][:, x0] * fy * (1.0 - fx)
             + coarse[y0 + 1][:, x0 + 1] * fy * fx)).astype(np.float32)


def warp_offsets(h: int, w: int, amount_px: float, scale: float, seed: int,
                 progress: float | None, rise: float = 0.0,
                 drift: float = 1.0, twist: float = 1.0,
                 twist_seed: int | None = None):
    """(oy, ox, bilinear) displacement in px, or None when identity.

    Single source for the CPU remap below and the GPU warp pass
    (app.gpu): every field expression lives here so both paths sample
    the exact same float32 offsets. bilinear=True selects the calm
    (rise>0) resample; False the legacy nearest remap.
    """
    if not amount_px:
        return None
    rise = clamp(num(rise, 0.0), 0.0, 1.0)
    frac = peak_frac(progress)
    amp = math.sin(2.0 * math.pi * frac)
    if amp == 0.0 or abs(amp) < 1e-9:
        return None
    if rise > 0.0:
        drift = clamp(num(drift, 1.0), 0.0, 1.0)
        twist = clamp(num(twist, 1.0), 0.0, 1.0)
        if drift == 0.0 and twist == 0.0:
            return None  # no shift means no resampling (identity)
        cells = max(2, int(round(float(scale) * 4.0)))
        # Slow: low frequency masses that rise (tileable so the roll is seamless).
        sdx = _noise_smooth(h, w, max(2, cells // 2), int(seed), tileable_y=True)
        sdy = _noise_smooth(h, w, max(2, cells // 2), int(seed) ^ 0x9E37,
                            tileable_y=True)
        shift = -int(round((frac % 1.0) * h))
        if shift:
            sdx = np.roll(sdx, shift, axis=0)
            sdy = np.roll(sdy, shift, axis=0)
        # Fast: fine detail that twists gently (same A<->B morph as legacy).
        # twist_seed (full random) re-rolls only the detail: the slow flow
        # above stays on seed, stable and rising.
        try:
            _ts = int(seed) if twist_seed is None else int(float(twist_seed))
        except (TypeError, ValueError):
            _ts = int(seed)
        blend = 0.5 - 0.5 * math.cos(2.0 * math.pi * frac)
        tdxa = _noise_smooth(h, w, cells * 2, _ts ^ 0x11)
        tdxb = _noise_smooth(h, w, cells * 2, _ts ^ 0x22)
        tdya = _noise_smooth(h, w, cells * 2, _ts ^ 0x33)
        tdyb = _noise_smooth(h, w, cells * 2, _ts ^ 0x44)
        tdx = tdxa + (tdxb - tdxa) * blend
        tdy = tdya + (tdyb - tdya) * blend
        dx = sdx * (0.35 * drift) + tdx * (0.25 * twist)
        dy = sdy * (1.6 * drift) + tdy * (0.25 * twist)
        # 8% edge fade: attenuate magnitude near the frame so
        # the clamp leaves no streaks. smoothstep t*t*(3-2t) per axis.
        yn = (np.arange(h, dtype=np.float32)[:, None]
              / max(h - 1, 1))
        xn = (np.arange(w, dtype=np.float32)[None, :]
              / max(w - 1, 1))

        def _ss(x: np.ndarray) -> np.ndarray:
            t = np.clip(x / 0.08, 0.0, 1.0)
            return t * t * (3.0 - 2.0 * t)

        m = ((_ss(yn) * _ss(1.0 - yn))
             * (_ss(xn) * _ss(1.0 - xn))).astype(np.float32)
        dx = dx * m
        dy = dy * m
        return dy * float(amount_px) * amp, dx * float(amount_px) * amp, True
    dxa, dya = _warp_field(int(h), int(w), float(scale), int(seed))
    dxb, dyb = _warp_field(int(h), int(w), float(scale), int(seed) ^ FIELD_B_XOR)
    blend = 0.5 - 0.5 * math.cos(2.0 * math.pi * frac)
    dx = dxa + (dxb - dxa) * blend
    dy = dya + (dyb - dya) * blend
    return dy * amount_px * amp, dx * amount_px * amp, False


def liquid_warp(arr: np.ndarray, amount_px: float, scale: float, seed: int,
                progress: float | None, rise: float = 0.0,
                drift: float = 1.0, twist: float = 1.0,
                twist_seed: int | None = None) -> np.ndarray:
    """Domain-warp arr (H×W×3 uint8). 0 px = identity.

    rise 0-1 adds upward lava drift: dx attenuates, dy amplifies, and the
    baked field scrolls up one frame per loop (np.roll with wrap:
    loop-perfect). rise=0 runs the legacy path exactly.
    rise>0 runs the calm path instead: quintic smooth noise, two speeds
    (slow low-frequency field rises, fast detail twists gently), tileable
    lattice so the roll has no seam, bilinear resample. Same envelope and
    joints as legacy (amp sin, still = peak at frac 0.25).
    drift 0-1 scales the slow rising flow (1.0 = full); twist 0-1 scales
    the fast twisting detail (1.0 = full). Both default to 1.0 (current
    look); 0,0 is identity. Ignored when rise=0.
    twist_seed is an optional separate seed for the fast detail only (full
    random keeps the slow flow stable and re-rolls the detail per frame).
    None (default) = seed, i.e. current look.
    """
    if not amount_px:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    got = warp_offsets(int(h), int(w), amount_px, scale, seed, progress,
                       rise=rise, drift=drift, twist=twist,
                       twist_seed=twist_seed)
    if got is None:
        return arr
    oy, ox, bilinear = got
    if bilinear:
        return remap_bilinear(arr, oy, ox)
    yy, xx = np.mgrid[0:h, 0:w]
    sy = np.clip(np.round(yy + oy), 0, h - 1).astype(int)
    sx = np.clip(np.round(xx + ox), 0, w - 1).astype(int)
    return np.ascontiguousarray(arr[sy, sx])
