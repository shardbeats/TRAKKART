"""LIQUID mix (v2.17): frozen Water+Oil two-phase relief.

Pure numpy, imports app.liquid_fields only (portable + revertible by
design: delete this file + the pipeline hook to revert). The oil phase
is relief + meniscus over the caller's own pixels: NO color ops, NO
tint — the image and the palette own the color (spike lesson).
progress=None renders the peak statically (frac 0.25, like goo);
a float frac orbits the oil blobs on closed loops (loop-perfect).
"""

from __future__ import annotations

import numpy as np

from app.liquid_fields import (
    blob_field,
    composite,
    meniscus_edge,
    orbit_centers,
    phase_mask,
    sample_blobs,
)

#: Frozen v2.17 recipe (spike-approved, tint removed). Custom (v2.18)
#: will expose these knobs; methods after Motor/Paintura/Mercury add rows.
WATER_OIL: dict = {"amount": 0.7, "blobs": 4, "thresh": 0.55, "edge": 0.35}


def liquid_mix(arr: np.ndarray, amount: float, blobs: int, thresh: float,
               edge: float, seed: int, progress: float | None) -> np.ndarray:
    """Two-phase oil relief over arr (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = 0.25 if progress is None else float(progress)
    n = max(1, int(blobs))
    centers, radii, phi = sample_blobs(h, w, n, int(seed))
    centers = orbit_centers(centers, phi, float(min(h, w)), frac)
    phase = blob_field(h, w, centers, radii)
    oil = np.clip(arr.astype(np.float32)
                  + (phase - float(thresh))[..., None] * float(amount) * 255.0, 0, 255)
    mask = phase_mask(phase, float(thresh))
    darken = np.clip(meniscus_edge(phase) * float(edge), 0.0, 1.0)
    return composite(arr, oil.astype(np.float32).astype(np.uint8), mask, darken)
