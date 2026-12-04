"""TRAKKART riso engine: multi-ink overprint with misregistration (numpy only).

Paper is the lightest palette ink; the next up to 3 inks (light -> dark)
overprint it. Per-ink coverage is a smoothstep of the luma around
staggered cuts (lightest ink covers almost everything but the paper
highlights, darkest ink only the shadows). Each ink prints through a
halftone screen ``cos(2*pi*x'/p) + cos(2*pi*y'/p)`` on axes rotated per
ink (15/75/45 degrees, cycling by ink index); a 512-entry CDF LUT built
from the screen's own distribution linearizes the tone response, so a
coverage ``c`` turns on a fraction ``c`` of the dots. Each ink layer is
rolled +/-0-2 px (seeded by ``phase``) to fake press misregistration.
Overprint is multiplicative in sRGB float::

    out = where(mask, out * ink / paper, out)

(per channel; paper channels clip to >= 1 so a zero channel never NaNs).

Fewer than 2 inks (or ``palette=None``) is a documented BW fallback
(paper 255, ink 0) through the same screen machinery -- it never raises.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

RISO_DEFAULTS: dict = {"period": 4.0, "shift": 2.0}

# Screen angles in degrees, cycled by ink index (light -> dark).
RISO_ANGLES = (15.0, 75.0, 45.0)

_LUT_BINS = 512


def normalize_config(cfg: dict | None) -> dict:
    """Riso cfg: {"period" (screen cell px, 2-8), "shift" (max misregistration px, 0-3)}."""
    if cfg is None:
        return dict(RISO_DEFAULTS)
    out = dict(RISO_DEFAULTS)
    try:
        out["period"] = float(cfg.get("period", RISO_DEFAULTS["period"]))
    except (TypeError, ValueError):
        out["period"] = float(RISO_DEFAULTS["period"])
    out["period"] = max(2.0, min(8.0, out["period"]))
    try:
        out["shift"] = float(cfg.get("shift", RISO_DEFAULTS["shift"]))
    except (TypeError, ValueError):
        out["shift"] = float(RISO_DEFAULTS["shift"])
    out["shift"] = max(0.0, min(3.0, out["shift"]))
    return out


def _smoothstep(lo: float, hi: float, x: np.ndarray) -> np.ndarray:
    """Hermite smoothstep on [lo, hi] (float32, clipped)."""
    t = np.clip((x - lo) / max(1e-6, hi - lo), 0.0, 1.0).astype(np.float32)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _screen(shape: tuple[int, int], period: float, angle_deg: float) -> np.ndarray:
    """Halftone screen cos(2*pi*x'/p)+cos(2*pi*y'/p), normalized to [0, 1]."""
    h, w = shape
    th = float(angle_deg) * np.pi / 180.0
    c, s = np.cos(th), np.sin(th)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xr = xx * c + yy * s
    yr = -xx * s + yy * c
    wave = np.cos(2.0 * np.pi * xr / period) + np.cos(2.0 * np.pi * yr / period)
    return ((wave + 2.0) / 4.0).astype(np.float32)


def _screen_lut(period: float, angle_deg: float) -> np.ndarray:
    """512-entry CDF LUT linearizing the screen tone response.

    LUT[j] is the screen quantile with P(screen >= LUT[j]) ~= j/511, so
    thresholding the screen at LUT[coverage*511] turns on a fraction
    `coverage` of the dots. Built from a 256x256 screen tile (same
    period/angle as the render); deterministic.
    """
    tile = _screen((256, 256), period, angle_deg).ravel()
    hist, edges = np.histogram(tile, bins=_LUT_BINS, range=(0.0, 1.0))
    cdf = np.cumsum(hist).astype(np.float64)
    total = cdf[-1]
    centers = ((edges[:-1] + edges[1:]) / 2.0).astype(np.float32)
    if total <= 0:
        return centers
    # LUT[j] = smallest screen value with P(s <= v) >= 1 - j/511.
    target = 1.0 - np.arange(_LUT_BINS, dtype=np.float64) / float(_LUT_BINS - 1)
    quant = np.clip(np.searchsorted(cdf / total, np.clip(target, 0.0, 1.0)), 0, _LUT_BINS - 1)
    return centers[quant]


def _luma(arr: np.ndarray) -> np.ndarray:
    """Rec.601 luma 0..1 (float32)."""
    return ((0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) / 255.0).astype(np.float32)


def riso_render(
    img: Image.Image,
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    phase: int = 0,
    config: dict | None = None,
) -> Image.Image:
    """Render with stacked translucent inks. Deterministic per phase."""
    cfg = normalize_config(config)
    period = float(cfg["period"])
    max_shift = int(round(float(cfg["shift"])))

    base = img.convert("RGB")
    if pixel_size > 1:
        sw = max(1, base.width // int(pixel_size))
        sh = max(1, base.height // int(pixel_size))
        base = base.resize((sw, sh), Image.NEAREST)

    arr = np.asarray(base, dtype=np.float32)
    h, w = arr.shape[:2]
    lum = _luma(arr)

    if palette is not None and len(palette) >= 2:
        pal = sorted(palette, key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
        paper = np.asarray(pal[-1], dtype=np.float32)
        inks = [np.asarray(c, dtype=np.float32) for c in pal[-2::-1][:3]]
    else:
        # Documented BW fallback: paper 255, ink 0. Never raises.
        paper = np.asarray((255, 255, 255), dtype=np.float32)
        inks = [np.asarray((0, 0, 0), dtype=np.float32)]

    n = len(inks)
    shift = (128.0 - max(0.0, min(255.0, float(threshold)))) / 255.0 * 0.5
    cuts = [(n - i) / float(n + 1) + shift for i in range(n)]

    rng = np.random.default_rng(0x2150 ^ (int(phase) & 0xFFFFFFFF))
    out = np.broadcast_to(paper, (h, w, 3)).copy().astype(np.float32)
    denom = np.maximum(paper, 1.0)
    for i, ink in enumerate(inks):
        angle = RISO_ANGLES[i % len(RISO_ANGLES)]
        scr = _screen((h, w), period, angle)
        lut = _screen_lut(period, angle)
        cov = 1.0 - _smoothstep(cuts[i] - 0.12, cuts[i] + 0.12, lum)
        mask = scr >= lut[np.clip((cov * (_LUT_BINS - 1)).astype(np.int32), 0, _LUT_BINS - 1)]
        if max_shift > 0:
            dy = int(rng.integers(-max_shift, max_shift + 1))
            dx = int(rng.integers(-max_shift, max_shift + 1))
            if dy or dx:
                mask = np.roll(mask, (dy, dx), axis=(0, 1))
        out = np.where(mask[..., None], out * (ink / denom)[None, None, :], out)
        del scr, lut, cov, mask

    res = Image.fromarray(np.clip(np.rint(out), 0, 255).astype(np.uint8), mode="RGB")
    if pixel_size > 1:
        res = res.resize((res.width * int(pixel_size), res.height * int(pixel_size)), Image.NEAREST)
    return res
