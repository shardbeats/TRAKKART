"""LIQUID caustic (E3): traveling-sine water filaments.

Pure numpy, no app.* imports (portable + revertible by design).
Three seeded directional waves travel with integer cycles per loop
(loop-perfect); sharpened with pow() so thin bright filaments appear
where the sum crosses zero. progress=None renders the peak statically
(frac 0.25); amount 0 = identity.
"""

from __future__ import annotations

import math

import numpy as np

from app.liquid_fields import peak_frac


def _waves(h: int, w: int, scale: float, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Seeded directions, integer cycle counts, phases (3 waves)."""
    rng = np.random.default_rng(int(seed))
    ang = rng.uniform(0.0, 2.0 * math.pi, size=3)
    cyc = rng.integers(1, 4, size=3).astype(float)
    phi = rng.uniform(0.0, 2.0 * math.pi, size=3)
    ux, uy = np.cos(ang), np.sin(ang)
    k = 2.0 * math.pi * float(scale) * 2.0 / max(float(min(h, w)), 1.0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    pos = np.stack([(ux[i] * xx + uy[i] * yy) * k for i in range(3)])
    return pos, cyc.astype(np.float32), phi.astype(np.float32)


def _caustic_field(h: int, w: int, scale: float, seed: int, frac: float) -> np.ndarray:
    """Filament field in [0, 1]. Pure function of (size, scale, seed, frac)."""
    pos, cyc, phi = _waves(h, w, scale, seed)
    t = 2.0 * math.pi * float(frac)
    s = np.zeros((h, w), dtype=np.float32)
    for i in range(3):
        s += np.sin(pos[i] + float(cyc[i]) * t + float(phi[i]))
    s /= 3.0
    return np.power(1.0 - np.abs(s), 8.0).astype(np.float32)


def liquid_caustic(arr: np.ndarray, amount: float, scale: float, seed: int,
                   progress: float | None) -> np.ndarray:
    """Caustic shimmer over arr (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = peak_frac(progress)
    field = _caustic_field(int(h), int(w), float(scale), int(seed), frac)
    lift = (field - float(field.mean())) * float(amount)
    return np.ascontiguousarray(np.clip(arr.astype(np.float32) * (1.0 + lift[..., None]), 0, 255)
                                .astype(np.uint8))
