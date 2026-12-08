"""LIQUID motor (parked): dark-oil lens with an iridescent film.

Quarantine module (cleanup Task 4): this engine is NOT wired into
``pipeline.py`` — no production caller imports it. It lives here,
covered by session-only tests, so ``liquid_mix.py`` stays honest
about what the pipeline actually renders. Shares the lens core
(``_lens_top``) and the blob/phase toolkit with the mix engine.
"""

from __future__ import annotations

import numpy as np

from app.liquid_fields import (
    blob_phase,
    composite,
    meniscus_edge,
    peak_frac,
    phase_mask,
)
from app.liquid_mix import _lens_top


def _rainbow(h: np.ndarray) -> np.ndarray:
    """Physical thickness->tone LUT: 0.5+0.5*cos(2π(h + RGB phase))."""
    off = np.array([0.0, 1.0 / 3.0, 2.0 / 3.0], np.float32)
    return (0.5 + 0.5 * np.cos(2.0 * np.pi
            * (np.asarray(h, dtype=np.float32)[..., None] + off))).astype(np.float32)


#: Frozen Motor recipe: lens v2 + dark oil pools + full-surface film.
MOTOR_OIL: dict = {"amount": 0.7, "blobs": 5, "thresh": 0.45, "edge": 0.30,
                   "shade": 0.40, "sheen": 1.0, "cycles": 1.0, "sheen_flow": 1.0,
                   "k": 18.0, "slope": 3.0, "f0": 0.05, "blur": 6,
                   "blur_mix": 0.55, "absorb": 0.08,
                   "glint_pow": 180.0, "glint_gain": 1.2}


def _oil_film(top: np.ndarray, phase: np.ndarray, t: np.ndarray,
              frac: float, r: dict) -> np.ndarray:
    """Thin-film over the whole oil surface (not an edge ring): broad
    rainbow bands by phase thickness, weighted by coverage squared ×
    sheen (zero outside the mask by construction). The hue argument
    rotates with frac (integer sheen_flow rotations per loop) so the
    bands sweep across the pool and the loop still closes."""
    thick = np.clip((phase.astype(np.float32) - 0.30) / 0.60, 0.0, 1.0)
    lum = top.mean(axis=2, keepdims=True) / 255.0
    hue_arg = thick * float(r["cycles"]) + float(frac) * float(r["sheen_flow"])
    iri = _rainbow(hue_arg) * (0.25 + 0.75 * lum) * 255.0
    w = (t * t * float(r["sheen"]))[..., None]
    return top * (1.0 - w) + iri * w


def liquid_motor_oil(arr: np.ndarray, amount: float, blobs: int, thresh: float,
                     edge: float, seed: int, progress: float | None) -> np.ndarray:
    """Dark-oil lens with an iridescent ring (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = peak_frac(progress)
    n = max(1, int(blobs))
    phase = blob_phase(h, w, n, int(seed), frac)
    t = phase_mask(phase, float(thresh))
    r = MOTOR_OIL
    gy, gx = np.gradient(phase.astype(np.float32))
    top = _lens_top(arr, phase, t, gy, gx, r, shade=float(r["shade"]))
    top = _oil_film(top, phase, t, frac, r)
    out = arr.astype(np.float32) * (1.0 - t[..., None]) + top * t[..., None]
    darken = np.clip(meniscus_edge(phase) * float(edge), 0.0, 1.0)
    one = np.ones_like(t)
    return composite(arr, out.astype(np.float32).astype(np.uint8), one, darken)
