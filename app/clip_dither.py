"""Clip dither group (SPLIT Task J): per-frame recipe + dither + ZIP.

Verbatim slice of `app/clip.py` (Fase B): the frame seed table, the
per-frame `RenderSpec` builder (`_spec_for`, index-shifted seeds +
drift/envelopes), the streaming/one-shot dither iterators and the
deterministic PNG-sequence ZIP. No logic changed.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

_SEED_ATTRS = ("grain_seed", "dust_seed", "glitch_slice_seed", "wave_seed",
               "mosh_seed", "drift_seed", "paste_seed", "pixelsort_seed")


def _spec_for(preset, index: int, n: int, dpi: int = 300, envelopes=None):
    """RenderSpec for frame `index`: base recipe + index-shifted seeds.

    Per-frame flicker is the aesthetic (documented): seeded post-fx
    (grain/dust/slice/wave/mosh/drift/paste) re-roll per frame while
    the recipe (method/palette/pixel/threshold/stack) stays put.
    Drift traverses 0->1 across the clip when enabled.
    `envelopes` (session-only) modulates drift_amount + grain over
    t=index/(n-1); motion_amount is still-motion only and ignored here.
    Empty/None renders byte-identical.
    """
    from app.liquid_fields import liquid_frac
    from app.pipeline import RenderSpec

    import math as _math
    import random as _random

    progress = float(index) / max(1, int(n) - 1) if int(n) > 1 else 0.0
    eprog = liquid_frac(progress, flow=getattr(preset, "pre_liquid_flow", "sine"),
                        speed=getattr(preset, "liquid_speed", 1))
    try:
        _spd = int(getattr(preset, "liquid_speed", 1) or 1)
    except (TypeError, ValueError):
        _spd = 1
    if _spd not in (1, 2, 3, 4):
        _spd = 1
    # Strict 0=off: Hold 0 = OFF (env 1, engines run their native loop);
    # Hold > 0 enables MORPH-style clean joints (the GIF path adds dwells).
    try:
        _hs = float(getattr(preset, "liquid_hold", 0.0) or 0.0)
    except (TypeError, ValueError):
        _hs = 0.0
    _env = 1.0 if _hs <= 0.0 else abs(_math.sin(_math.pi * _spd * progress))
    spec = RenderSpec.from_preset(preset, phase=0,
                                  drift_progress=progress,
                                  liquid_progress=eprog,
                                  liquid_env=_env,
                                  dpi=dpi, mod_t=None)
    # Full-random seeds (opt-in, one flag per engine): fresh field per
    # clip frame (video path). Stills keep the seeded peak.
    # Warp + Rise re-rolls only the fast detail (twist_seed): the slow
    # flow stays on the preset seed, stable and rising.
    from app.liquid_fields import LIQUID_RANDOM_SEEDS as _RAND_SEEDS

    _warp_calm = float(getattr(preset, "pre_warp_rise", 0.0) or 0.0) > 0.0
    for _flag, _seed_attr in _RAND_SEEDS:
        if getattr(preset, _flag, False):
            if _seed_attr == "warp_seed" and _warp_calm:
                setattr(spec, "twist_seed", _random.randint(0, 999999))
            else:
                setattr(spec, _seed_attr, _random.randint(0, 999999))
    try:
        from app.envelopes import frame_values as _env_vals
        from app.envelopes import normalize_envelopes as _norm_env

        _env = _norm_env(envelopes)
        if _env:
            _v = _env_vals(_env, progress,
                           {"motion_amount": 1.0,
                            "drift_amount": float(getattr(spec, "drift_amount", 0.0) or 0.0),
                            "grain": float(getattr(spec, "grain", 0.0) or 0.0)})
            spec.drift_amount = float(_v["drift_amount"])
            spec.grain = float(_v["grain"])
    except Exception:  # noqa: BLE001
        pass
    for attr in _SEED_ATTRS:
        try:
            setattr(spec, attr, int(getattr(spec, attr, 0) or 0) + int(index))
        except (TypeError, ValueError):
            pass
    from app.modulation import apply_modulation_to_spec

    apply_modulation_to_spec(spec, getattr(preset, "mod", None),
                             t=float(index) / max(1, int(n)), u=progress)
    return spec


def iter_dither_clip(frames, preset, dpi: int = 300, envelopes=None):
    """Yield dithered frames one by one (streaming: O(1) RAM for MP4).

    Same pixels as dither_clip. Reuses render_spec, so combo/stack/
    GIF/MP4 writers inherit the recipe with zero extra plumbing.
    `envelopes` modulates drift+grain per frame (session-only).
    """
    from app.pipeline import render_spec

    seq = list(frames or [])
    if not seq:
        raise ValueError("no frames")
    n = len(seq)
    for i, frame in enumerate(seq):
        yield render_spec(frame.convert("RGB"), _spec_for(preset, i, n, dpi, envelopes))


def dither_clip(frames, preset, dpi: int = 300, envelopes=None) -> list[Image.Image]:
    """Dither every frame with the preset recipe (deterministic).

    seed = base + index: same inputs -> same bytes; consecutive
    identical frames differ only through seeded post-fx (grain/dust/...
    >0), which is the documented flicker aesthetic.
    `envelopes` is session-only (never in presets).
    """
    return list(iter_dither_clip(frames, preset, dpi, envelopes))


def save_clip_zip(frames, out_path: str | Path) -> Path:
    """Frame ZIP: PNG sequence `frame_0001.png...` (stdlib only, offline).

    Same helper spirit as the batch bundle-ZIP (v1.8C), but the
    members are a deterministic PNG sequence instead of a folder.
    """
    import io
    import zipfile

    seq = list(frames or [])
    if not seq:
        raise ValueError("no frames")
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, frame in enumerate(seq, 1):
            buf = io.BytesIO()
            frame.convert("RGB").save(buf, "PNG")
            zf.writestr(f"frame_{i:04d}.png", buf.getvalue())
    return out


__all__ = ["_spec_for", "_SEED_ATTRS",
           "iter_dither_clip", "dither_clip", "save_clip_zip"]
