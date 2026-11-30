"""LIQUID goo (E2): metaball luminance field.

Pure numpy, no app.* imports (portable + revertible by design).
N seeded blobs, Gaussian falloff with finite cutoff, merged with
1 - exp(-sum) so overlaps fuse like mercury. Applied as a luminance
lift around `thresh`. progress=None renders the peak statically
(positions at frac 0.25); a float frac orbits centers on closed loops
(loop-perfect). Blob math lives in app.liquid_fields (shared with mix).
"""

from __future__ import annotations

import numpy as np

from app.liquid_fields import blob_field, orbit_centers, sample_blobs


def liquid_goo(arr: np.ndarray, amount: float, blobs: int, thresh: float,
               seed: int, progress: float | None) -> np.ndarray:
    """Metaball lift over arr (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = 0.25 if progress is None else float(progress)
    n = max(1, int(blobs))
    centers, radii, phi = sample_blobs(h, w, n, int(seed))
    centers = orbit_centers(centers, phi, float(min(h, w)), frac)
    field = blob_field(h, w, centers, radii)
    lift = (field - float(thresh)) * float(amount) * 255.0
    return np.ascontiguousarray(np.clip(arr.astype(np.float32) + lift[..., None], 0, 255)
                                .astype(np.uint8))
