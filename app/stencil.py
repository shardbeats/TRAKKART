"""TRAKKART stencil engine: Sauvola local threshold (numpy only).

Grainy print look: each pixel is tested against a local threshold
``T = m * (1 + k * (s / 0.5 - 1))`` where ``m``/``s`` are the mean/std of
the luma in a box of radius ``r = max(4, round(min(H, W) / 80)) *
pixel_size`` (normalized 0..1, so ``R = 0.5`` as in Sauvola's paper).
Box stats come from float64 integral images: two (H+1)x(W+1) planes
(~72 MB each at 3000 px, freed per call).

``k`` defaults from the global ``threshold`` slider
(``k = 0.2 + (threshold / 255) * 0.15``, i.e. 0.2-0.35); an explicit
``config={"k": ...}`` overrides it. ``grain`` (default on, so animation
``phase`` re-rolls the pattern) adds uniform noise from
``default_rng(0x5E1C ^ phase)``. Palette inks sort by luma; 2 inks use
the single threshold ``T``, more inks split ``T * linspace(0.75, 1.25,
P - 1)``.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

STENCIL_DEFAULTS: dict = {"k": None, "grain": 6.0}


def normalize_config(cfg: dict | None) -> dict:
    """Stencil cfg: {"k" (None = from threshold), "grain" (>= 0)}."""
    if cfg is None:
        return dict(STENCIL_DEFAULTS)
    out = dict(STENCIL_DEFAULTS)
    try:
        out["k"] = None if cfg.get("k") is None else float(cfg.get("k"))
    except (TypeError, ValueError):
        out["k"] = None
    try:
        out["grain"] = max(0.0, float(cfg.get("grain", STENCIL_DEFAULTS["grain"])))
    except (TypeError, ValueError):
        out["grain"] = float(STENCIL_DEFAULTS["grain"])
    return out


def _box_mean(sum_img: np.ndarray, h: int, w: int, r: int) -> np.ndarray:
    """Mean over a (2r+1) box from a padded float64 integral image."""
    h_idx = np.arange(h)[:, None]
    w_idx = np.arange(w)[None, :]
    y0 = np.clip(h_idx - r, 0, h)
    y1 = np.clip(h_idx + r + 1, 0, h)
    x0 = np.clip(w_idx - r, 0, w)
    x1 = np.clip(w_idx + r + 1, 0, w)
    area = ((y1 - y0) * (x1 - x0)).astype(np.float64)
    total = sum_img[y1, x1] - sum_img[y0, x1] - sum_img[y1, x0] + sum_img[y0, x0]
    return total / np.maximum(area, 1.0)


def stencil_render(
    img: Image.Image,
    palette: list[tuple] | None = None,
    threshold: float = 128.0,
    pixel_size: int = 1,
    phase: int = 0,
    config: dict | None = None,
) -> Image.Image:
    """Render with a Sauvola local threshold. Deterministic per phase."""
    cfg = normalize_config(config)
    k = cfg["k"]
    if k is None:
        k = 0.2 + (max(0.0, min(255.0, float(threshold))) / 255.0) * 0.15
    grain = float(cfg["grain"])

    base = img.convert("RGB")
    if pixel_size > 1:
        sw = max(1, base.width // int(pixel_size))
        sh = max(1, base.height // int(pixel_size))
        base = base.resize((sw, sh), Image.NEAREST)

    arr = np.asarray(base, dtype=np.float32)
    h, w = arr.shape[:2]
    lum = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]) / 255.0
    lum = lum.astype(np.float32)

    r = max(4, round(min(h, w) / 80.0)) * max(1, int(pixel_size))

    lum64 = lum.astype(np.float64)
    sq64 = lum64 * lum64
    int_sum = np.zeros((h + 1, w + 1), dtype=np.float64)
    int_sq = np.zeros((h + 1, w + 1), dtype=np.float64)
    np.cumsum(np.cumsum(lum64, axis=0), axis=1, out=int_sum[1:, 1:])
    np.cumsum(np.cumsum(sq64, axis=0), axis=1, out=int_sq[1:, 1:])
    del lum64, sq64
    mean = _box_mean(int_sum, h, w, r)
    mean_sq = _box_mean(int_sq, h, w, r)
    del int_sum, int_sq
    std = np.sqrt(np.maximum(mean_sq - mean * mean, 0.0))
    del mean_sq

    t = mean * (1.0 + float(k) * (std / 0.5 - 1.0))
    del mean, std

    if grain > 0:
        rng = np.random.default_rng(0x5E1C ^ int(phase))
        t = t + rng.uniform(-grain / 255.0, grain / 255.0, (h, w))
    lum_n = lum
    del lum

    if palette is None:
        out_lum = np.where(lum_n > t, 255, 0).astype(np.uint8)
        res = Image.fromarray(out_lum, mode="L").convert("RGB")
    else:
        pal = np.asarray(sorted(palette,
                                key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]),
                         dtype=np.float32)
        n = len(pal)
        factors = [1.0] if n <= 2 else list(np.linspace(0.75, 1.25, n - 1))
        idx = np.zeros((h, w), dtype=np.int64)
        for f in factors:
            idx += (lum_n > t * float(f)).astype(np.int64)
        del lum_n, t
        res = Image.fromarray(pal[np.clip(idx, 0, n - 1)].astype(np.uint8), mode="RGB")

    if pixel_size > 1:
        res = res.resize((res.width * int(pixel_size), res.height * int(pixel_size)),
                         Image.NEAREST)
    return res
