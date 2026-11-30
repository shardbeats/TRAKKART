"""LIQUID warp (E1): domain-warp pre-effect.

Pure numpy, no app.* imports (portable + revertible by design).
Displaces pixels with a baked seeded value-noise field, remapped
nearest with edge clamp. progress=None renders the peak statically;
a float frac scales displacement by sin(2*pi*frac) (loop-perfect).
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


def liquid_warp(arr: np.ndarray, amount_px: float, scale: float, seed: int,
                progress: float | None) -> np.ndarray:
    """Domain-warp arr (H×W×3 uint8). 0 px = identity."""
    if not amount_px:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    amp = 1.0 if progress is None else math.sin(2.0 * math.pi * float(progress))
    if amp == 0.0 or abs(amp) < 1e-9:
        return arr
    dx, dy = _warp_field(int(h), int(w), float(scale), int(seed))
    yy, xx = np.mgrid[0:h, 0:w]
    sy = np.clip(np.round(yy + dy * amount_px * amp), 0, h - 1).astype(int)
    sx = np.clip(np.round(xx + dx * amount_px * amp), 0, w - 1).astype(int)
    return np.ascontiguousarray(arr[sy, sx])
