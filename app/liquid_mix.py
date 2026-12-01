"""LIQUID mix (v2.17): frozen Water+Oil two-phase lens.

Pure numpy, imports app.liquid_fields only (portable + revertible by
design: delete this file + the pipeline hook to revert). The oil phase
is a lens over the caller's own pixels: refraction by phase gradient
+ blurred background by thickness + neutral absorption + Schlick
specular over a gray analytic environment + sun glint + meniscus.
NO color ops, NO tint — the image and the palette own the color.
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
    remap_bilinear,
    sample_blobs,
)

#: Frozen v2.17 lens recipe (spike P1 approved). Custom (v2.18)
#: will expose these knobs; methods after Motor/Paintura/Mercury add rows.
WATER_OIL: dict = {"amount": 0.7, "blobs": 4, "thresh": 0.55, "edge": 0.30,
                   "k": 18.0, "slope": 3.0, "f0": 0.05, "blur": 6,
                   "blur_mix": 0.55, "absorb": 0.08,
                   "glint_pow": 180.0, "glint_gain": 1.2}


def _box_blur(f: np.ndarray, radius: int = 6, iters: int = 3) -> np.ndarray:
    """Edge-clamped box blur, float32 H×W×3. 3 iters ~= gaussian."""
    r = max(1, int(radius))
    w = 2 * r + 1
    out = f.astype(np.float32)
    for _ in range(max(1, int(iters))):
        for axis in (0, 1):
            pad = [(0, 0)] * out.ndim
            pad[axis] = (r, r)
            p = np.pad(out, pad, mode="edge")
            c = np.cumsum(p, axis=axis, dtype=np.float64)
            zp = [(0, 0)] * c.ndim
            zp[axis] = (1, 0)
            c = np.pad(c, zp, mode="constant")  # leading zero: sum[i] = c[i+w]-c[i]
            hi = [slice(None)] * out.ndim
            hi[axis] = slice(w, w + out.shape[axis])
            lo = [slice(None)] * out.ndim
            lo[axis] = slice(0, out.shape[axis])
            out = ((c[tuple(hi)] - c[tuple(lo)]) / float(w)).astype(np.float32)
    return out


def liquid_mix(arr: np.ndarray, amount: float, blobs: int, thresh: float,
               edge: float, seed: int, progress: float | None) -> np.ndarray:
    """Two-phase oil lens over arr (H×W×3 uint8). amount 0 = identity."""
    if not amount:
        return arr
    h, w = arr.shape[0], arr.shape[1]
    frac = 0.25 if progress is None else float(progress)
    n = max(1, int(blobs))
    centers, radii, phi = sample_blobs(h, w, n, int(seed))
    centers = orbit_centers(centers, phi, float(min(h, w)), frac)
    phase = blob_field(h, w, centers, radii)
    t = phase_mask(phase, float(thresh))
    r = WATER_OIL
    gy, gx = np.gradient(phase.astype(np.float32))
    top = _lens_top(arr, phase, t, gy, gx, r)
    out = arr.astype(np.float32) * (1.0 - t[..., None]) + top * t[..., None]
    darken = np.clip(meniscus_edge(phase) * float(edge), 0.0, 1.0)
    one = np.ones_like(t)
    return composite(arr, out.astype(np.float32).astype(np.uint8), one, darken)


def _lens_top(arr: np.ndarray, phase: np.ndarray, t: np.ndarray,
              gy: np.ndarray, gx: np.ndarray, r: dict,
              shade: float = 1.0) -> np.ndarray:
    """Shared lens optics: refraction + blur + absorption + Schlick + glint.

    Returns the float32 H×W×3 oil layer (before base compositing).
    shade < 1 darkens the transmitted background (dark oil, Motor).
    """
    # 1) refraction: background resampled along the phase slope
    refr_sharp = remap_bilinear(arr, gy * float(r["k"]), gx * float(r["k"]))
    soft = _box_blur(arr.astype(np.float32), int(r["blur"]), 3)
    mix_w = (t * float(r["blur_mix"]))[..., None]
    refr = refr_sharp * (1.0 - mix_w) + soft * mix_w
    refr = refr * np.exp(-float(r["absorb"]) * t)[..., None]  # neutral body
    refr = refr * (1.0 - t[..., None] * (1.0 - float(shade)))  # dark oil
    # 2) normals + Schlick (view straight down, view = +z)
    s = float(r["slope"])
    nx, ny = -gx * s, -gy * s
    nz = np.ones_like(phase)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx * inv, ny * inv, nz * inv
    cos_t = np.clip(nz, 0.0, 1.0)
    f0 = float(r["f0"])
    fres = f0 + (1.0 - f0) * (1.0 - cos_t) ** 5
    # 3) gray analytic environment sampled by the reflection
    rx, ry = 2.0 * cos_t * nx, 2.0 * cos_t * ny
    rz = 2.0 * cos_t * nz - 1.0
    sky = np.clip(ry * 0.5 + 0.5, 0.0, 1.0)
    env = 0.12 + 0.88 * sky ** 1.5 + np.exp(-ry * ry * 8.0) * 0.30
    # 4) sun glint
    light = np.array([-0.4, -0.5, 0.75], np.float32)
    light = light / float(np.linalg.norm(light))
    align = np.clip(rx * light[0] + ry * light[1] + rz * light[2], 0.0, 1.0)
    glint = align ** float(r["glint_pow"]) * float(r["glint_gain"])
    return (refr * (1.0 - fres[..., None])
            + (env * 255.0)[..., None] * fres[..., None]
            + (glint * 255.0 * t)[..., None])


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
    frac = 0.25 if progress is None else float(progress)
    n = max(1, int(blobs))
    centers, radii, phi = sample_blobs(h, w, n, int(seed))
    centers = orbit_centers(centers, phi, float(min(h, w)), frac)
    phase = blob_field(h, w, centers, radii)
    t = phase_mask(phase, float(thresh))
    r = MOTOR_OIL
    gy, gx = np.gradient(phase.astype(np.float32))
    top = _lens_top(arr, phase, t, gy, gx, r, shade=float(r["shade"]))
    top = _oil_film(top, phase, t, frac, r)
    out = arr.astype(np.float32) * (1.0 - t[..., None]) + top * t[..., None]
    darken = np.clip(meniscus_edge(phase) * float(edge), 0.0, 1.0)
    one = np.ones_like(t)
    return composite(arr, out.astype(np.float32).astype(np.uint8), one, darken)
