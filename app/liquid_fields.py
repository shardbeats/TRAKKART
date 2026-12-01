"""LIQUID shared toolkit: blob fields + phase compositing + timeline.

Pure numpy, no app.* imports (portable + shared infra, like app/dither).
Spatial half extracted verbatim from liquid_goo (E2); goo now imports it
and stays byte-identical. Temporal half (liquid_frac) maps a clip progress
to the loop-perfect phase every liquid engine consumes.
"""

from __future__ import annotations

import math

import numpy as np

LIQUID_FLOWS = ("sine", "linear", "pingpong")

#: Full-random seed pairs (flag attr, seed attr), one per liquid engine.
#: Animation producers roll a fresh seed per frame when the flag is on;
#: stills always keep the seeded peak. Single table so warp/goo/caustic
#: never drift apart (opt-in: NOT loop-perfect, NOT reproducible).
LIQUID_RANDOM_SEEDS = (
    ("warp_random", "warp_seed"),
    ("goo_random", "goo_seed"),
    ("caustic_random", "caustic_seed"),
    ("lava_random", "lava_seed"),
)


def sample_blobs(h: int, w: int, n: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Blob centers (yx), radii, orbit phases. Deterministic per seed."""
    rng = np.random.default_rng(int(seed))
    cy = rng.uniform(0.0, float(h), size=n)
    cx = rng.uniform(0.0, float(w), size=n)
    base = float(min(h, w))
    r = rng.uniform(0.05, 0.16, size=n) * base
    phi = rng.uniform(0.0, 2.0 * math.pi, size=n)
    return np.stack([cy, cx], axis=1), r, phi


def blob_field(h: int, w: int, centers: np.ndarray, radii: np.ndarray) -> np.ndarray:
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


def orbit_centers(centers: np.ndarray, phi: np.ndarray,
                  hw_min: float, frac: float) -> np.ndarray:
    """Closed-loop orbit: radius 3% of frame, angle 2π·frac + phase."""
    orb = 0.03 * float(hw_min) * math.sin(2.0 * math.pi * float(frac))
    ang = 2.0 * math.pi * float(frac) + phi
    return centers + np.stack([np.sin(ang), np.cos(ang)], axis=1) * orb


def sample_lava(h: int, w: int, n: int, seed: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Lava blob layout: centers (yx), mixed radii, orbit phases.

    Deterministic per seed. 70% mid blobs (0.06-0.14 of the short side)
    + 30% small satellites (0.02-0.05) that split off and re-merge.
    """
    rng = np.random.default_rng(int(seed))
    cy = rng.uniform(0.0, float(h), size=n)
    cx = rng.uniform(0.0, float(w), size=n)
    base = float(min(h, w))
    small = rng.random(size=n) < 0.3
    r = np.where(small, rng.uniform(0.02, 0.05, size=n),
                 rng.uniform(0.06, 0.14, size=n)) * base
    phi = rng.uniform(0.0, 2.0 * math.pi, size=n)
    return np.stack([cy, cx], axis=1), r, phi


def rise_centers(centers: np.ndarray, phi: np.ndarray,
                 hw_min: float, frac: float) -> np.ndarray:
    """Buoyancy loop: near-vertical ellipses, 1 cycle per loop.

    y travels 18% of the frame (rise/fall), x only 4%: blobs going up
    meet blobs coming down and merge/split via the shared blob field.
    Loop-perfect by construction (integer cycles in frac; frac wraps so
    1.0 is bit-identical to 0.0).
    """
    t = 2.0 * math.pi * (float(frac) % 1.0) + phi
    dy = 0.18 * float(hw_min) * np.sin(t)
    dx = 0.04 * float(hw_min) * np.sin(t + math.pi / 2.0)
    return centers + np.stack([dy, dx], axis=1)


def phase_mask(phase: np.ndarray, thresh: float) -> np.ndarray:
    """Oil coverage mask in [0, 1]: full above thresh, feather 0.15 below."""
    return np.clip((phase.astype(np.float32) - (float(thresh) - 0.1)) / 0.15, 0.0, 1.0)


def meniscus_edge(phase: np.ndarray) -> np.ndarray:
    """Normalized edge weight in [0, 1]: clipped gradient magnitude."""
    f = phase.astype(np.float32)
    gy, gx = np.gradient(f)
    return np.clip(np.sqrt(gx * gx + gy * gy) * 6.0, 0.0, 1.0).astype(np.float32)


def composite(base: np.ndarray, top: np.ndarray,
              mask: np.ndarray, darken: np.ndarray) -> np.ndarray:
    """Masked blend with edge darkening. uint8 H×W×3 in/out."""
    out = (base.astype(np.float32) * (1.0 - mask[..., None])
           + top.astype(np.float32) * mask[..., None])
    out = out * (1.0 - np.clip(darken, 0.0, 1.0)[..., None])
    return np.ascontiguousarray(np.clip(out, 0, 255).astype(np.uint8))


def remap_bilinear(arr: np.ndarray, oy: np.ndarray, ox: np.ndarray) -> np.ndarray:
    """Bilinear resample of H×W×3 uint8 at (yy+oy, xx+ox), edge-clamped.

    oy/ox are float H×W offsets in px. Pure numpy, no app.* imports.
    """
    h, w = int(arr.shape[0]), int(arr.shape[1])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sy = np.clip(yy + oy.astype(np.float32), 0.0, float(h) - 1.001)
    sx = np.clip(xx + ox.astype(np.float32), 0.0, float(w) - 1.001)
    y0 = sy.astype(np.int32)
    x0 = sx.astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (sy - y0)[..., None]
    fx = (sx - x0)[..., None]
    f = arr.astype(np.float32)
    out = (f[y0, x0] * (1.0 - fy) * (1.0 - fx) + f[y0, x1] * (1.0 - fy) * fx
           + f[y1, x0] * fy * (1.0 - fx) + f[y1, x1] * fy * fx)
    return np.ascontiguousarray(np.clip(out, 0, 255).astype(np.uint8))


def liquid_frac(progress: float | None, flow: str = "sine",
                speed: int = 1) -> float | None:
    """Envelope-mapped liquid phase. None -> None (engines render peak).

    speed s: fs = (f*s) % 1 (integer 1-4 enforced, else 1: fractional
    speeds break the joint). flow: sine -> fs (legacy); linear ->
    constant-speed traverse via asin de-sine; pingpong -> tri(fs)/4
    (there-and-back per clip). Loop-perfect; (sine, 1) is the identity.
    Hold is NOT here: still-frame copies at the loop joint (MORPH-style,
    see gif_frames), because dwell can slow but never fully pause.
    """
    if progress is None:
        return None
    f = float(progress) % 1.0
    try:
        s = int(speed)
    except (TypeError, ValueError):
        s = 1
    if s not in (1, 2, 3, 4):
        s = 1
    fs = (f * s) % 1.0
    fl = str(flow or "sine")
    if fl not in LIQUID_FLOWS:
        fl = "sine"
    if fl == "linear":
        tri = 1.0 - abs(1.0 - 2.0 * fs)
        fe = (math.asin(max(-1.0, min(1.0, 2.0 * tri - 1.0))) / (2.0 * math.pi)) % 1.0
    elif fl == "pingpong":
        fe = (1.0 - abs(1.0 - 2.0 * fs)) / 4.0
    else:
        fe = fs
    return fe
