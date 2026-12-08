"""LIQUID shared toolkit: blob fields + phase compositing + timeline.

Pure numpy (portable + shared infra, like app/dither): the only optional
dependency is numba through app.accelerate, which is numpy-only at import.
Spatial half extracted verbatim from liquid_goo (E2); goo now imports it
and stays byte-identical. Temporal half (liquid_frac) maps a clip progress
to the loop-perfect phase every liquid engine consumes.
"""

from __future__ import annotations

import math
import threading

import numpy as np

LIQUID_FLOWS = ("sine", "linear", "pingpong")

#: Full-random seed pairs (flag attr, seed attr), one per liquid engine.
#: Animation producers roll a fresh seed per frame when the flag is on;
#: stills always keep the seeded peak. Single table so warp/goo/caustic/
#: morpho/ink never drift apart (opt-in: NOT loop-perfect, NOT reproducible).
LIQUID_RANDOM_SEEDS = (
    ("warp_random", "warp_seed"),
    ("goo_random", "goo_seed"),
    ("caustic_random", "caustic_seed"),
    ("morpho_random", "morpho_seed"),
    ("ink_random", "ink_seed"),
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

    oy/ox are float H×W offsets in px. The numba kernel (app.accelerate)
    reproduces the numpy reference bit-for-bit; without numba the numpy
    path runs unchanged.
    """
    from app.accelerate import remap_rgb

    return remap_rgb(arr, oy, ox)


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


def peak_frac(progress: float | None) -> float:
    """Loop peak phase: None -> 0.25 (static still), else float(progress)."""
    return 0.25 if progress is None else float(progress)


def blob_phase(h: int, w: int, n: int, seed: int, frac: float) -> np.ndarray:
    """Merged orbiting-blob field in [0, 1] (sample -> orbit -> merge)."""
    centers, radii, phi = sample_blobs(h, w, n, int(seed))
    centers = orbit_centers(centers, phi, float(min(h, w)), frac)
    return blob_field(h, w, centers, radii)


class ContinuationCache:
    """Thread-safe sim-continuation snapshots (shared morpho/ink logic).

    Snapshots are (steps, state) pairs per key; advancing from a snapshot
    is bitwise identical to recomputing from step 0 (deterministic
    float32 updates), so callers only pay the delta. Never rebinds
    ``_state``: holders of the dict alias keep seeing live content.
    """

    def __init__(self, stride: int = 10, max_snapshots: int = 16,
                 max_keys: int = 4) -> None:
        self.stride = stride
        self.max_snapshots = max_snapshots
        self.max_keys = max_keys
        self._state: dict = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        """Drop every snapshot."""
        with self._lock:
            self._state.clear()

    def lookup(self, key, n: int):
        """Largest cached snapshot ``k <= n`` for key; LRU-touch the key."""
        with self._lock:
            snaps = self._state.get(key)
            if not snaps:
                return None, 0
            best = None
            for steps, state in snaps:
                if steps <= n and (best is None or steps > best[0]):
                    best = (steps, state)
            if best is None:
                return None, 0
            self._state[key] = self._state.pop(key)  # most recently used last
            return best[1], best[0]

    def store(self, key, snapshots) -> None:
        """Merge snapshots under the lock, capping snapshots and live keys."""
        if not snapshots:
            return
        with self._lock:
            snaps = self._state.setdefault(key, [])
            if len(self._state) > self.max_keys:
                for old in list(self._state):
                    if old != key:
                        del self._state[old]
                        break
            merged = {steps: state for steps, state in snaps}
            for steps, state in snapshots:
                merged[steps] = state
            ordered = sorted(merged.items())
            self._state[key] = ordered[-self.max_snapshots:]  # drop oldest steps
