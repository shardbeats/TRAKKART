"""LIQUID morpho: Gray-Scott reaction-diffusion tone field.

Pure numpy, no app.* imports (portable + revertible by design).
Simulates U/V reaction-diffusion on a capped grid, normalizes the V
field to [0, 1] and applies it as a per-pixel luminance lift (like
caustic), so gray stays gray. progress=None renders the static peak
(MORPHO_STILL_STEPS); numeric progress maps to
int(progress * MORPHO_ANIM_STEPS) so frames advance the sim. amount 0 = identity.
Intermediate (u, v) states are cached per sim key (stride snapshots), so a
frame continues from the nearest cached step; bytes stay identical to a
from-zero run.

Accepts a PIL Image (returns a PIL Image) or a uint8 HxWx3 ndarray
(returns an ndarray) so unit tests and the pipeline share one entry.
"""

from __future__ import annotations

import numpy as np

from app.coerce import coerce_int, coerce_seed
from app.liquid_fields import ContinuationCache

MORPHO_PRESETS: dict[str, tuple[float, float]] = {
    "coral": (0.0545, 0.0620),
    "mitosis": (0.0140, 0.0540),
    "labyrinth": (0.0290, 0.0570),
}
MORPHO_SIM_SIDE = 384
MORPHO_STILL_STEPS = 200
MORPHO_ANIM_STEPS = 120
MORPHO_SEED_DENSITY = 0.05

_ORTHO = 0.2
_DIAG = 0.05

# Continuation cache: snapshots of (u, v) at stride multiples, per sim key.
# Advancing from a snapshot is bitwise identical to recomputing from step 0
# (the update is deterministic float32), so animation only pays the delta.
_STRIDE = 10
_MAX_SNAPSHOTS = 16
_MAX_KEYS = 4
_CACHE = ContinuationCache(stride=_STRIDE, max_snapshots=_MAX_SNAPSHOTS,
                           max_keys=_MAX_KEYS)
_STATE = _CACHE._state  # live alias: tests read ``morpho._STATE`` directly.


def _reset_state_cache() -> None:
    """Drop every continuation snapshot (tests / after monkeypatched constants)."""
    _CACHE.reset()


def _cache_lookup(key, n: int):
    """Largest cached snapshot ``k <= n`` for key; LRU-touch the key."""
    return _CACHE.lookup(key, n)


def _cache_store(key, snapshots) -> None:
    """Merge snapshots under the lock, capping snapshots and live keys."""
    _CACHE.store(key, snapshots)


def _initial_state(sh: int, sw: int, s: int) -> tuple[np.ndarray, np.ndarray]:
    """Step-0 state (u, v) with a sparse random seeding.

    MORPHO_SEED_DENSITY of the cells start with v in [0.8, 1.0] (at
    least one cell is always seeded). One center square only covered
    ~1.5% of the frame; a sparse scatter grows into an organic,
    full-canvas reaction-diffusion texture instead of a regular grid
    of motifs.
    """
    rng = np.random.default_rng(s)
    u = np.ones((sh, sw), dtype=np.float32)
    v = np.zeros((sh, sw), dtype=np.float32)
    mask = rng.random((sh, sw)) < MORPHO_SEED_DENSITY
    if not mask.any():
        mask[sh // 2, sw // 2] = True
    v[mask] = 0.8 + 0.2 * rng.random(int(mask.sum())).astype(np.float32)
    return u, v


def _laplacian(f: np.ndarray) -> np.ndarray:
    """9-point Laplacian, edge-clamped (ortho 0.2, diag 0.05, center -1.0)."""
    p = np.pad(f, 1, mode="edge")
    return (float(_ORTHO) * (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:])
            + float(_DIAG) * (p[:-2, :-2] + p[:-2, 2:] + p[2:, :-2] + p[2:, 2:])
            - f)


def gs_step(u: np.ndarray, v: np.ndarray, F: float, k: float,
            Du: float = 1.0, Dv: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """Single Gray-Scott update (Ready/pmneila form, dt=1). Returns (u, v)."""
    lu = _laplacian(u)
    lv = _laplacian(v)
    uvv = u * v * v
    u = u + (float(Du) * lu - uvv + float(F) * (1.0 - u))
    v = v + (float(Dv) * lv + uvv - (float(F) + float(k)) * v)
    return (np.clip(u, 0.0, 1.0).astype(np.float32),
            np.clip(v, 0.0, 1.0).astype(np.float32))


def coerce_morpho_preset(preset) -> str:
    """Coerce a morpho preset name to a known key.

    Unknown values (including None / non-str) fall back to "coral",
    matching the historical ``MORPHO_PRESETS.get(preset, coral)``
    behavior. Strict validation lives in ``preset_schema.py``
    (oneof) and is intentionally untouched.
    """
    if not isinstance(preset, str):
        return "coral"
    return preset if preset in MORPHO_PRESETS else "coral"


def morpho_field(h: int, w: int, preset: str = "coral", seed: int = 0xBEEF,
                 steps: int = MORPHO_STILL_STEPS) -> np.ndarray:
    """Baked Gray-Scott V field, normalized float32 HxW in [0, 1].

    Sim grid keeps the canvas aspect with its long side capped at
    MORPHO_SIM_SIDE, then the field is upscaled bilinear to (h, w).
    Init is u=1 + v=0 with 5% of the cells seeded (v in [0.8, 1.0]),
    so the pattern spans the whole canvas instead of a single center
    seed.
    """
    F, k = MORPHO_PRESETS[coerce_morpho_preset(preset)]
    s = coerce_seed(seed)
    n = max(0, coerce_int(steps, MORPHO_STILL_STEPS))
    h, w = max(1, int(h)), max(1, int(w))
    scale = min(1.0, float(MORPHO_SIM_SIDE) / float(max(h, w)))
    sh = max(1, int(round(h * scale)))
    sw = max(1, int(round(w * scale)))
    key = (F, k, sh, sw, s)
    state, start = _cache_lookup(key, n)
    if state is None:
        u, v = _initial_state(sh, sw, s)
        start = 0
        pending = [(0, (u, v))]
    else:
        u, v = state
        pending = []
    for step in range(start + 1, n + 1):
        u, v = gs_step(u, v, F, k)
        if step % _STRIDE == 0 or step == n:
            pending.append((step, (u, v)))
    _cache_store(key, pending)
    vmin = float(v.min())
    span = float(v.max()) - vmin
    if span < 1e-6:
        field = np.zeros((sh, sw), dtype=np.float32)
    else:
        field = ((v - vmin) / span).astype(np.float32)
    if (sh, sw) == (h, w):
        return field
    from PIL import Image
    return np.asarray(Image.fromarray(field).resize((w, h), Image.BILINEAR),
                      dtype=np.float32)


def liquid_morpho(arr, amount: float, preset: str = "coral", seed: int = 0xBEEF,
                  progress: float | None = None):
    """Gray-Scott tone relief over arr. amount 0 = identity (aliased).

    The amount-0 path returns the input object unchanged (no copy):
    callers must not mutate the result in place. progress=None renders the static peak (MORPHO_STILL_STEPS); numeric
    progress maps to sim steps as int(progress * MORPHO_ANIM_STEPS) so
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
    if progress is None:
        steps = MORPHO_STILL_STEPS
    else:
        steps = int(float(progress) * MORPHO_ANIM_STEPS)
    field = morpho_field(h, w, preset=preset, seed=seed, steps=steps)
    lift = (field - float(field.mean())) * float(amount)
    out = np.ascontiguousarray(np.clip(base.astype(np.float32) * (1.0 + lift[..., None]), 0.0, 255.0)
                               .astype(np.uint8))
    return Image.fromarray(out) if pil_in else out
