"""TRAKKART warp_lines engine: tone-bent horizontal lines (numpy + Pillow).

Mask-threshold vectorized variant ONLY (no ImageDraw polylines -- YAGNI):
``Lb`` is the gaussian-blurred luma (sigma = 0.6 * pitch, via Pillow's
GaussianBlur: the repo has no shared blur helper -- tools/ and docs note
it explicitly, every engine blurs inline). ``pitch = 4 * pixel_size`` px on
screen (4 working px); the tone bends each line by
``amp * pitch * (Lb - 0.5)`` rows. ``u`` is the bent row coordinate in
line units, ``tri`` a triangular wave, and the ink mask is::

    mask = (1 - Lb) > tri

(dark tones ink the lines). ``amp`` defaults to 0.8 (straight lines at 0)
and is hard-capped at 2.0. ``phase`` shifts the sampled columns (the bend
pattern crawls horizontally; the line rows stay put). Palette inks sort
by luma; 2 inks use the single mask, more inks split ``tri`` with
``linspace(0.75, 1.25, P - 1)`` factors (stencil-style).
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

WARP_LINES_DEFAULTS: dict = {"pitch_scale": 1.0, "amp": 0.8}

#: Hard cap for the bend amplitude (engine + UI cap).
WARP_LINES_AMP_MAX = 2.0


def normalize_config(cfg: dict | None) -> dict:
    """Warp-lines cfg: {"pitch_scale" (line pitch x, 0.25-4), "amp" (bend 0-2)}."""
    if cfg is None:
        return dict(WARP_LINES_DEFAULTS)
    out = dict(WARP_LINES_DEFAULTS)
    try:
        out["pitch_scale"] = float(cfg.get("pitch_scale", WARP_LINES_DEFAULTS["pitch_scale"]))
    except (TypeError, ValueError):
        out["pitch_scale"] = float(WARP_LINES_DEFAULTS["pitch_scale"])
    out["pitch_scale"] = max(0.25, min(4.0, out["pitch_scale"]))
    try:
        out["amp"] = float(cfg.get("amp", WARP_LINES_DEFAULTS["amp"]))
    except (TypeError, ValueError):
        out["amp"] = float(WARP_LINES_DEFAULTS["amp"])
    out["amp"] = max(0.0, min(WARP_LINES_AMP_MAX, out["amp"]))
    return out


def warp_lines_render(
    img: Image.Image,
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    phase: int = 0,
    config: dict | None = None,
    amp: float | None = None,
    pitch_scale: float | None = None,
) -> Image.Image:
    """Render tone-bent lines. Deterministic per phase (no RNG).

    ``threshold`` is accepted for dispatch parity (density comes from the
    tone mask itself). Explicit ``amp``/``pitch_scale`` kwargs override
    ``config`` (and are capped the same way).
    """
    cfg = normalize_config(config)
    if amp is not None:
        try:
            cfg["amp"] = max(0.0, min(WARP_LINES_AMP_MAX, float(amp)))
        except (TypeError, ValueError):
            pass
    if pitch_scale is not None:
        try:
            cfg["pitch_scale"] = max(0.25, min(4.0, float(pitch_scale)))
        except (TypeError, ValueError):
            pass
    bend = float(cfg["amp"])
    # Working px (post-downscale): pitch 4 == 4 * pixel_size on screen.
    pitch = 4.0 * float(cfg["pitch_scale"])
    sigma = 0.6 * pitch

    base = img.convert("RGB")
    if pixel_size > 1:
        sw = max(1, base.width // int(pixel_size))
        sh = max(1, base.height // int(pixel_size))
        base = base.resize((sw, sh), Image.NEAREST)

    arr = np.asarray(base, dtype=np.float32)
    h, w = arr.shape[:2]
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) / 255.0
    lum = lum.astype(np.float32)
    del arr

    blurred = base.convert("L").filter(ImageFilter.GaussianBlur(radius=float(sigma)))
    lb = (np.asarray(blurred, dtype=np.float32) / 255.0).astype(np.float32)
    del blurred
    # Phase shifts the sampled columns: bends crawl, line rows stay put.
    bend_src = np.roll(lb, int(phase), axis=1) if int(phase) != 0 else lb

    yy = np.arange(h, dtype=np.float32)[:, None]
    u = (yy + bend * pitch * (bend_src - 0.5)) / pitch
    del bend_src
    frac = u - np.floor(u)
    del u
    tri = 1.0 - np.abs(2.0 * frac - 1.0)
    del frac
    dark = 1.0 - lb
    del lb

    if palette is None:
        res = Image.fromarray(np.where(dark > tri, 0, 255).astype(np.uint8),
                              mode="L").convert("RGB")
    else:
        pal = np.asarray(sorted(palette,
                                key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]),
                         dtype=np.float32)
        n = len(pal)
        factors = [1.0] if n <= 2 else list(np.linspace(0.75, 1.25, n - 1))
        idx = np.full((h, w), n - 1, dtype=np.int64)
        for f in factors:
            idx -= (dark > tri * float(f)).astype(np.int64)
        del dark, tri
        res = Image.fromarray(pal[np.clip(idx, 0, n - 1)].astype(np.uint8), mode="RGB")

    if pixel_size > 1:
        res = res.resize(
            (res.width * int(pixel_size), res.height * int(pixel_size)), Image.NEAREST)
    return res
