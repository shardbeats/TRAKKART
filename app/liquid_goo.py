"""LIQUID goo (E2): metaball luminance field.

Pure numpy, no app.* imports (portable + revertible by design).
N seeded blobs, Gaussian falloff with finite cutoff, merged with
1 - exp(-sum) so overlaps fuse like mercury. Applied as a luminance
lift around `thresh`. progress=None renders the peak statically
(positions at frac 0.25); a float frac orbits centers on closed loops
(loop-perfect).
"""

from __future__ import annotations

import math

import numpy as np


def _blobs(h: int, w: int, n: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Blob centers (yx), radii, orbit phases. Deterministic per seed."""
    rng = np.random.default_rng(int(seed))
    cy = rng.uniform(0.0, float(h), size=n)
    cx = rng.uniform(0.0, float(w), size=n)
    base = float(min(h, w))
    r = rng.uniform(0.05, 0.16, size=n) * base
    phi = rng.uniform(0.0, 2.0 * math.pi, size=n)
    return np.stack([cy, cx], axis=1), r, phi


def _goo_field(h: int, w: int, centers: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """Merged field in [0, 1]. Finite cutoff (3 sigma) per blob."""
    field = np.zeros((h, w), dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for (cy, cx), r in zip(centers.tolist(), radii.tolist()):
        sig = max(float(r), 1.0)
        cut = 3.0 * sig
        y0, y1 = max(0, int(cy - cut)), min(h, int(cy + cut + 1))
        x0, x1 = max(0, int(cx - cut)), min(w, int(cx + cut + 1))
        if y1 <= y0 or x1 <= x0:
            continue
        d2 = (yy[y0:y1, x0:x1] - cy) ** 2 + (xx[y0:y1, x0:x1] - cx) ** 2
        field[y0:y1, x0:x1] += np.exp(-d2 / (2.0 * sig * sig)).astype(np.float32)
    return (1.0 - np.exp(-field)).astype(np.float32)


def liquid_goo(arr: np.ndarray, amount: float, blobs: int, thresh: float,
               seed: int, progress: float | None) -> np.ndarray:
    """Metaball lift over arr (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = 0.25 if progress is None else float(progress)
    n = max(1, int(blobs))
    centers, radii, phi = _blobs(h, w, n, int(seed))
    orb = 0.03 * float(min(h, w)) * math.sin(2.0 * math.pi * frac)
    ang = 2.0 * math.pi * frac + phi
    centers = centers + np.stack([np.sin(ang), np.cos(ang)], axis=1) * orb
    field = _goo_field(h, w, centers, radii)
    lift = (field - float(thresh)) * float(amount) * 255.0
    return np.ascontiguousarray(np.clip(arr.astype(np.float32) + lift[..., None], 0, 255)
                                .astype(np.uint8))
