"""LIQUID lava (E4): convection blobs, lamp-style rise/fall/merge.

Pure numpy, no app.* imports (portable + revertible by design).
N seeded blobs (mid + small satellites) ride near-vertical buoyancy
loops (rise_centers, 1 cycle per loop: loop-perfect); overlaps fuse via
1 - exp(-sum) like mercury. Lift plus bottom-weighted warmth around a
fixed threshold; luminance only, never tinted. progress=None renders the
peak statically (frac 0.25); amount 0 = identity.
"""

from __future__ import annotations

import numpy as np

from app.liquid_fields import blob_field, rise_centers, sample_lava

#: Blob count (fixed: fewer knobs, cleaner page).
LAVA_BLOBS = 12

#: Merge threshold (fixed, like the lamp's wax consistency).
LAVA_THRESH = 0.5


def liquid_lava(arr: np.ndarray, amount: float, seed: int,
                progress: float | None) -> np.ndarray:
    """Convection lift over arr (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = 0.25 if progress is None else float(progress)
    centers, radii, phi = sample_lava(h, w, LAVA_BLOBS, int(seed))
    centers = rise_centers(centers, phi, float(min(h, w)), frac)
    field = blob_field(h, w, centers, radii)
    lift = (field - float(LAVA_THRESH)) * float(amount) * 255.0
    yy = np.mgrid[0:h, 0:w][0].astype(np.float32)
    warm = field * (1.0 - yy / max(float(h), 1.0)) * 0.5 * float(amount) * 255.0
    return np.ascontiguousarray(np.clip(arr.astype(np.float32) + (lift + warm)[..., None],
                                        0, 255).astype(np.uint8))
