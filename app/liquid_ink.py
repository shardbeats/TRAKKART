"""LIQUID ink: Stable-Fluids (Stam 1999) ink tone field.

Pure numpy (+ PIL for resampling); the only app.* import is
``sample_blobs`` from app.liquid_fields (splat layout). Seeded splats add
radial velocity + a dye blob each; procedural walls (luminance edges)
block the flow; an inviscid step is a Jacobi pressure projection followed
by dye and velocity advected with the velocity (semi-Lagrangian
backtrace). The baked dye field is normalized and applied as a per-pixel
luminance lift (like caustic/morpho), so gray stays gray. progress=None
renders the static peak (INK_STILL_STEPS); numeric progress maps to
int(progress * INK_ANIM_STEPS) so frames advance the sim. amount 0 = identity.
Intermediate (u, v, dye) states are cached per sim key (stride snapshots),
so a frame continues from the nearest cached step; bytes stay identical to a
from-zero run.

Accepts a PIL Image (returns a PIL Image) or a uint8 HxWx3 ndarray
(returns an ndarray) so unit tests and the pipeline share one entry.
"""

from __future__ import annotations

import hashlib
import threading

import numpy as np

from app.liquid_fields import sample_blobs

INK_SIM_SIDE = 224
INK_STILL_STEPS = 60
INK_ANIM_STEPS = 120
PRESSURE_ITERS = 24

_INK_SPLATS = 20
_INK_DISSIPATE = 0.999
_INK_VMAX = 1.0

# Continuation cache: snapshots of (u, v, dye) at stride multiples, per sim
# key (grid, seed, wall fingerprint). Advancing from a snapshot is bitwise
# identical to recomputing from step 0; splats live in the step-0 state.
_STRIDE = 10
_MAX_SNAPSHOTS = 16
_MAX_KEYS = 4
_STATE: dict[tuple, list[tuple[int, tuple[np.ndarray, np.ndarray, np.ndarray]]]] = {}
_STATE_LOCK = threading.Lock()


def _reset_state_cache() -> None:
    """Drop every continuation snapshot (tests / after monkeypatched constants)."""
    with _STATE_LOCK:
        _STATE.clear()


def _cache_lookup(key, n: int):
    """Largest cached snapshot ``k <= n`` for key; LRU-touch the key."""
    with _STATE_LOCK:
        snaps = _STATE.get(key)
        if not snaps:
            return None, 0
        best = None
        for steps, state in snaps:
            if steps <= n and (best is None or steps > best[0]):
                best = (steps, state)
        if best is None:
            return None, 0
        _STATE[key] = _STATE.pop(key)  # most recently used last
        return best[1], best[0]


def _cache_store(key, snapshots) -> None:
    """Merge snapshots under the lock, capping snapshots and live keys."""
    if not snapshots:
        return
    with _STATE_LOCK:
        snaps = _STATE.setdefault(key, [])
        if len(_STATE) > _MAX_KEYS:
            for old in list(_STATE):
                if old != key:
                    del _STATE[old]
                    break
        merged = {steps: state for steps, state in snaps}
        for steps, state in snapshots:
            merged[steps] = state
        ordered = sorted(merged.items())
        _STATE[key] = ordered[-_MAX_SNAPSHOTS:]  # drop oldest steps


def _coerce_walls(walls, h: int, w: int) -> np.ndarray:
    """Solid mask at (h, w); non-matching masks resample nearest."""
    if walls is None:
        return np.zeros((h, w), dtype=bool)
    wall = np.asarray(walls, dtype=bool)
    if wall.shape != (h, w):
        from PIL import Image
        wall = np.asarray(Image.fromarray((wall * 255).astype(np.uint8)).resize((w, h), Image.NEAREST), dtype=bool)
    return wall


def _wall_fingerprint(wall: np.ndarray) -> bytes:
    """Stable 8-byte digest of the (possibly large) wall mask."""
    return hashlib.blake2b(wall.tobytes(), digest_size=8).digest()


def _coerce_seed(seed) -> int:
    """Coerce any seed to a uint32 int (bad types -> 0, never raises)."""
    try:
        return int(seed) % (2 ** 32)
    except (TypeError, ValueError):
        return 0


def ink_walls(luma_small) -> np.ndarray:
    """Solid mask from luminance edges: Sobel magnitude > 80th percentile.

    Flat input yields no walls (strict > against a zero threshold).
    """
    f = np.asarray(luma_small, dtype=np.float32)
    gy, gx = np.gradient(f)
    mag = np.sqrt(gx * gx + gy * gy).astype(np.float32)
    return mag > float(np.percentile(mag, 80))


def advect(field, u, v) -> np.ndarray:
    """Semi-Lagrangian advection: sample field at pos - (u, v), edge-clamped."""
    f = np.asarray(field, dtype=np.float32)
    h, w = int(f.shape[0]), int(f.shape[1])
    uu = np.asarray(u, dtype=np.float32)
    vv = np.asarray(v, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sy = np.clip(yy - vv, 0.0, max(float(h) - 1.001, 0.0))
    sx = np.clip(xx - uu, 0.0, max(float(w) - 1.001, 0.0))
    y0 = sy.astype(np.int32)
    x0 = sx.astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (sy - y0).astype(np.float32)
    fx = (sx - x0).astype(np.float32)
    return (f[y0, x0] * (1.0 - fy) * (1.0 - fx) + f[y0, x1] * (1.0 - fy) * fx
            + f[y1, x0] * fy * (1.0 - fx) + f[y1, x1] * fy * fx).astype(np.float32)


def project(u, v, iters=PRESSURE_ITERS, walls=None) -> tuple[np.ndarray, np.ndarray]:
    """Jacobi pressure projection: divergence-free velocity, Neumann walls.

    Wall cells (and the outer border) use p_neighbor = p_center, and
    velocity is zeroed inside walls before and after the solve.
    """
    uu = np.asarray(u, dtype=np.float32).copy()
    vv = np.asarray(v, dtype=np.float32).copy()
    h, w = int(uu.shape[0]), int(uu.shape[1])
    if walls is None:
        wall = np.zeros((h, w), dtype=bool)
    else:
        wall = np.asarray(walls, dtype=bool)
    try:
        n = max(0, int(iters))
    except (TypeError, ValueError):
        n = PRESSURE_ITERS
    uu[wall] = 0.0
    vv[wall] = 0.0
    up = np.pad(uu, 1, mode="edge")
    vp = np.pad(vv, 1, mode="edge")
    div = ((up[1:-1, 2:] - up[1:-1, :-2]) + (vp[2:, 1:-1] - vp[:-2, 1:-1])) * 0.5
    div = div.astype(np.float32)
    div[wall] = 0.0
    p = np.zeros((h, w), dtype=np.float32)
    wm = np.pad(wall, 1, mode="constant", constant_values=True)
    wL = wm[1:-1, :-2]
    wR = wm[1:-1, 2:]
    wU = wm[:-2, 1:-1]
    wD = wm[2:, 1:-1]
    for _ in range(n):
        pp = np.pad(p, 1, mode="edge")
        pL = np.where(wL, p, pp[1:-1, :-2])
        pR = np.where(wR, p, pp[1:-1, 2:])
        pU = np.where(wU, p, pp[:-2, 1:-1])
        pD = np.where(wD, p, pp[2:, 1:-1])
        p = ((pL + pR + pU + pD - div) * 0.25).astype(np.float32)
    pp = np.pad(p, 1, mode="edge")
    pL = np.where(wL, p, pp[1:-1, :-2])
    pR = np.where(wR, p, pp[1:-1, 2:])
    pU = np.where(wU, p, pp[:-2, 1:-1])
    pD = np.where(wD, p, pp[2:, 1:-1])
    uu = (uu - (pR - pL) * 0.5).astype(np.float32)
    vv = (vv - (pD - pU) * 0.5).astype(np.float32)
    uu[wall] = 0.0
    vv[wall] = 0.0
    return uu, vv


def _initial_state(h: int, w: int, s: int, wall: np.ndarray,
                   splats: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Step-0 state (u, v, dye) with the seeded splats already applied."""
    n = max(1, int(splats))
    u = np.zeros((h, w), dtype=np.float32)
    v = np.zeros((h, w), dtype=np.float32)
    dye = np.zeros((h, w), dtype=np.float32)
    centers, radii, _phi = sample_blobs(h, w, n, s)
    rng = np.random.default_rng(s)
    signs = rng.choice(np.array([-1.0, 1.0], dtype=np.float32), size=n)
    gains = rng.uniform(0.5, 1.0, size=n).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for (cy, cx), r, sign, gain in zip(centers.tolist(), radii.tolist(), signs.tolist(), gains.tolist()):
        sig = max(float(r), 1.0)
        d2 = (yy - float(cy)) ** 2 + (xx - float(cx)) ** 2
        blob = np.exp(-d2 / (2.0 * sig * sig)).astype(np.float32)
        rr = np.sqrt(d2, dtype=np.float32) / np.float32(sig)
        prof = (rr * np.exp(0.5 - 0.5 * rr * rr)).astype(np.float32)
        dist = np.sqrt(d2, dtype=np.float32) + 1e-6
        amp = float(sign) * float(gain) * float(_INK_VMAX)
        u = u + (amp * prof * (yy - float(cy)) / dist).astype(np.float32)
        v = v + (amp * prof * (xx - float(cx)) / dist).astype(np.float32)
        dye = dye + blob
    u[wall] = 0.0
    v[wall] = 0.0
    dye[wall] = 0.0
    return u, v, dye


def _step(u, v, dye, wall):
    """One projection + semi-Lagrangian advection step; walls stay solid."""
    u, v = project(u, v, PRESSURE_ITERS, walls=wall)
    adv_u, adv_v = u, v
    u = (advect(adv_u, adv_u, adv_v) * float(_INK_DISSIPATE)).astype(np.float32)
    v = (advect(adv_v, adv_u, adv_v) * float(_INK_DISSIPATE)).astype(np.float32)
    dye = (advect(dye, adv_u, adv_v) * float(_INK_DISSIPATE)).astype(np.float32)
    u[wall] = 0.0
    v[wall] = 0.0
    dye[wall] = 0.0
    return u, v, dye


def ink_dye(h, w, seed, steps, walls=None, splats: int | None = None) -> np.ndarray:
    """Baked dye field (float32 HxW): seeded splats + N inviscid steps.

    splats=None uses _INK_SPLATS (20); tests that need to isolate a
    region pass a smaller count. Splats come from ``sample_blobs``
    centers (seeded); each splat adds a radial velocity ring (peak
    _INK_VMAX at r = sigma, random sign) and a gaussian dye blob.
    Forces apply on the first step only; every step then projects and
    advects dye and velocity with 0.999 dissipation. Dye and velocity
    are zeroed inside wall cells each step.
    """
    h, w = max(1, int(h)), max(1, int(w))
    try:
        n = max(0, int(steps))
    except (TypeError, ValueError):
        n = INK_STILL_STEPS
    s = _coerce_seed(seed)
    wall = _coerce_walls(walls, h, w)
    n_splats = _INK_SPLATS if splats is None else max(1, int(splats))
    key = (h, w, s, n_splats, _wall_fingerprint(wall))
    state, start = _cache_lookup(key, n)
    if state is None:
        u, v, dye = _initial_state(h, w, s, wall, n_splats)
        start = 0
        pending = [(0, (u, v, dye))]
    else:
        u, v, dye = state
        pending = []
    for step in range(start + 1, n + 1):
        u, v, dye = _step(u, v, dye, wall)
        if step % _STRIDE == 0 or step == n:
            pending.append((step, (u, v, dye)))
    _cache_store(key, pending)
    # Copy: callers may mutate the result without poisoning the snapshots.
    return np.array(dye, dtype=np.float32, copy=True)


def liquid_ink(arr, amount, seed: int = 0x1CE, progress: float | None = None):
    """Stable-Fluids ink tone relief over arr. amount 0 = identity (aliased).

    The amount-0 path returns the input object unchanged (no copy). The static peak (INK_STILL_STEPS); numeric
    progress maps to sim steps as int(progress * INK_ANIM_STEPS) so
    animation frames advance the sim (GIF looping reuses ping-pong).
    Returns the same kind as the input (PIL Image in -> PIL Image out,
    else uint8 HxWx3 ndarray).
    """
    if not amount:
        return arr
    from PIL import Image
    pil_in = isinstance(arr, Image.Image)
    base = np.asarray(arr)
    h, w = int(base.shape[0]), int(base.shape[1])
    amt = float(amount)
    if progress is None:
        steps = INK_STILL_STEPS
    else:
        steps = int(float(progress) * INK_ANIM_STEPS)
    scale = min(1.0, float(INK_SIM_SIDE) / float(max(h, w)))
    sh = max(1, int(round(h * scale)))
    sw = max(1, int(round(w * scale)))
    luma = base.mean(axis=-1)
    small = np.asarray(Image.fromarray(luma.astype(np.uint8)).resize((sw, sh), Image.BILINEAR),
                       dtype=np.float32)
    dye = ink_dye(sh, sw, seed, steps, walls=ink_walls(small))
    dmin = float(dye.min())
    span = float(dye.max()) - dmin
    if span < 1e-6:
        field = np.zeros((sh, sw), dtype=np.float32)
    else:
        field = ((dye - dmin) / span).astype(np.float32)
    if (sh, sw) != (h, w):
        field = np.asarray(Image.fromarray(field).resize((w, h), Image.BILINEAR), dtype=np.float32)
    lift = (field - float(field.mean())) * amt
    out = np.ascontiguousarray(np.clip(base.astype(np.float32) * (1.0 + lift[..., None]), 0.0, 255.0)
                               .astype(np.uint8))
    return Image.fromarray(out) if pil_in else out
