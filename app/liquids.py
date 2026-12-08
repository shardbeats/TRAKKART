"""LIQUID stack for the CPU pipeline (extracted from pipeline.render_base).

Pure move: `apply_liquids` is the goo -> caustic -> warp -> water_oil ->
morpho -> ink chain with the per-effect `_liquid_env` clamp; call order,
constants and defaults are untouched. Drift stays in `render_base`
(different system: retro-screen patterns, not liquids).
"""

from __future__ import annotations

import numpy as np
from PIL import Image


def _liquid_env(s) -> float:
    """Session envelope for the liquid stack (None = full strength)."""
    env = getattr(s, "liquid_env", None)
    return 1.0 if env is None else max(0.0, min(1.0, float(env)))


def _progress(s):
    lp = getattr(s, "liquid_progress", None)
    return None if lp is None else float(lp)


def apply_liquids(canvas: Image.Image, s) -> Image.Image:
    """Goo -> caustic -> warp -> water_oil -> morpho -> ink over canvas."""
    # LIQUID order: goo -> caustic -> warp -> water_oil -> morpho -> ink.
    # Photometric lifts stack in recipe order; single-effect recipes
    # are byte-identical regardless of position.
    if float(getattr(s, "pre_goo", 0.0) or 0.0) > 0:
        from app.liquid_goo import liquid_goo

        _th = getattr(s, "pre_goo_thresh", 0.5)
        _env = _liquid_env(s)
        canvas = Image.fromarray(liquid_goo(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_goo", 0.0) or 0.0) * _env,
            blobs=int(getattr(s, "pre_goo_blobs", 6) or 6),
            thresh=float(0.5 if _th is None else _th),
            seed=int(getattr(s, "goo_seed", 0x607) or 0),
            progress=_progress(s)))
    if float(getattr(s, "pre_caustic", 0.0) or 0.0) > 0:
        from app.liquid_caustic import liquid_caustic

        _env = _liquid_env(s)
        canvas = Image.fromarray(liquid_caustic(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_caustic", 0.0) or 0.0) * _env,
            scale=float(2.0 if getattr(s, "pre_caustic_scale", 2.0) is None
                        else getattr(s, "pre_caustic_scale", 2.0)),
            seed=int(getattr(s, "caustic_seed", 0xCA57) or 0),
            progress=_progress(s)))
    if float(getattr(s, "pre_warp", 0.0) or 0.0) > 0:
        from app.liquid_warp import liquid_warp

        _env = _liquid_env(s)
        canvas = Image.fromarray(liquid_warp(
            np.asarray(canvas),
            amount_px=float(getattr(s, "pre_warp", 0.0) or 0.0) * _env,
            scale=float(getattr(s, "pre_warp_scale", 2.0) or 2.0),
            seed=int(getattr(s, "warp_seed", 0x51A7) or 0),
            rise=float(getattr(s, "pre_warp_rise", 0.0) or 0.0),
            drift=float(1.0 if getattr(s, "pre_warp_drift", 1.0) is None
                        else getattr(s, "pre_warp_drift", 1.0)),
            twist=float(1.0 if getattr(s, "pre_warp_twist", 1.0) is None
                        else getattr(s, "pre_warp_twist", 1.0)),
            twist_seed=(None if getattr(s, "twist_seed", None) is None
                        else int(getattr(s, "twist_seed"))),
            progress=_progress(s)))
    if str(getattr(s, "liquid_method", "water") or "water") == "water_oil":
        from app.liquid_mix import WATER_OIL, liquid_mix

        _env = _liquid_env(s)
        canvas = Image.fromarray(liquid_mix(
            np.asarray(canvas),
            amount=float(WATER_OIL["amount"]) * _env,
            blobs=int(WATER_OIL["blobs"]),
            thresh=float(WATER_OIL["thresh"]),
            edge=float(WATER_OIL["edge"]),
            seed=int(getattr(s, "mix_seed", 0x6D17) or 0),
            progress=_progress(s)))
    if float(getattr(s, "pre_morpho", 0.0) or 0.0) > 0:
        from app.liquid_morpho import liquid_morpho

        _env = _liquid_env(s)
        canvas = Image.fromarray(liquid_morpho(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_morpho", 0.0) or 0.0) * _env,
            preset=str(getattr(s, "pre_morpho_preset", "coral") or "coral"),
            seed=int(getattr(s, "morpho_seed", 0xBEEF) or 0),
            progress=_progress(s)))
    if float(getattr(s, "pre_ink", 0.0) or 0.0) > 0:
        from app.liquid_ink import liquid_ink

        _env = _liquid_env(s)
        canvas = Image.fromarray(liquid_ink(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_ink", 0.0) or 0.0) * _env,
            seed=int(getattr(s, "ink_seed", 0x1CE) or 0),
            progress=_progress(s),
            scale=float(getattr(s, "ink_scale", 1.0)),
            flow=float(getattr(s, "ink_flow", 1.15)),
            swirl=float(getattr(s, "ink_swirl", 1.0)),
            density=float(getattr(s, "ink_density", 0.5)),
            splats=int(getattr(s, "ink_splats", 12)),
            spread=int(getattr(s, "ink_spread", 30)),
            detail=float(getattr(s, "ink_detail", 0.35)),
            vorticity=float(getattr(s, "ink_vorticity", 20.0)),
            vel_diss=float(getattr(s, "ink_vel_diss", 0.18)),
            dye_diss=float(getattr(s, "ink_dye_diss", 0.24)),
            dye_gain=float(getattr(s, "ink_dye_gain", 2.5)),
            splat_sigma=float(getattr(s, "ink_splat_sigma", 0.8)),
            pressure=int(getattr(s, "ink_pressure", 24)),
            cfl=float(getattr(s, "ink_cfl", 1.2)),
            vel_side=int(getattr(s, "ink_vel_side", 128)),
            dye_side=int(getattr(s, "ink_dye_side", 512)),
            deform=float(getattr(s, "ink_deform", 0.5))))
    return canvas


__all__ = ["apply_liquids"]
