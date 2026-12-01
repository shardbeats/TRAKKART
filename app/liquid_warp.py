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


def liquid_warp(arr: np.ndarray, amount_px: float, scale: float, seed: int,
                progress: float | None, rise: float = 0.0) -> np.ndarray:
    """Domain-warp arr (H×W×3 uint8). 0 px = identity.

    rise 0-1 adds upward lava drift: dx attenuates, dy amplifies, and the
    baked field scrolls up one frame per loop (np.roll with wrap:
    loop-perfect). rise=0 runs the legacy path exactly.
    """
    if not amount_px:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    rise = max(0.0, min(1.0, float(rise or 0.0)))
    frac = 0.25 if progress is None else float(progress)
    amp = math.sin(2.0 * math.pi * frac)
    if amp == 0.0 or abs(amp) < 1e-9:
        return arr
    dxa, dya = _warp_field(int(h), int(w), float(scale), int(seed))
    dxb, dyb = _warp_field(int(h), int(w), float(scale), int(seed) ^ FIELD_B_XOR)
    blend = 0.5 - 0.5 * math.cos(2.0 * math.pi * frac)
    dx = dxa + (dxb - dxa) * blend
    dy = dya + (dyb - dya) * blend
    if rise > 0.0:
        dx = dx * (1.0 - 0.7 * rise)
        dy = dy * (1.0 + 1.5 * rise)
        shift = -int(round((frac % 1.0) * h))
        if shift:
            dx = np.roll(dx, shift, axis=0)
            dy = np.roll(dy, shift, axis=0)
    yy, xx = np.mgrid[0:h, 0:w]
    sy = np.clip(np.round(yy + dy * amount_px * amp), 0, h - 1).astype(int)
    sx = np.clip(np.round(xx + dx * amount_px * amp), 0, w - 1).astype(int)
    return np.ascontiguousarray(arr[sy, sx])
