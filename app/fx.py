"""TRAKKART effects (GPL-3.0-only). Pillow + numpy pre/post processing.

Hue rotation uses an optional numba kernel (same bytes as numpy).
"""

from __future__ import annotations

import math
import threading

import numpy as np
from PIL import Image, ImageFilter

from app import accelerate as _acc
from app.color import ensure_rgb, luma_rec601, parse_hex, smoothstep01


def apply_pre(
    img: Image.Image,
    blur: float = 0.0,
    sharpen: int = 0,
    hue: float = 0.0,
    denoise: int = 0,
    smooth: float = 0.0,
) -> Image.Image:
    out = ensure_rgb(img)
    if float(blur) > 0:
        out = out.filter(ImageFilter.GaussianBlur(radius=float(blur)))
    for _ in range(max(0, int(sharpen))):
        out = out.filter(ImageFilter.SHARPEN)
    out = apply_denoise(out, denoise)
    out = apply_smooth(out, smooth)
    out = apply_hue(out, hue)
    return out


def _apply_hue_numpy(img: Image.Image, degrees: float = 0.0) -> Image.Image:
    """Rotate hue in HSV (vectorized numpy, original implementation)."""
    if float(degrees) == 0:
        return img
    arr = np.array(ensure_rgb(img), dtype=np.float32) / 255.0
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    h = np.zeros_like(r)
    m = delta != 0
    mr = m & (cmax == r)
    mg = m & (cmax == g)
    mb = m & (cmax == b)
    h[mr] = (((g[mr] - b[mr]) / delta[mr]) % 6.0) / 6.0
    h[mg] = ((b[mg] - r[mg]) / delta[mg] + 2.0) / 6.0
    h[mb] = ((r[mb] - g[mb]) / delta[mb] + 4.0) / 6.0
    h = (h + float(degrees) / 360.0) % 1.0
    s = np.where(cmax == 0, 0.0, delta / np.maximum(cmax, 1e-9))
    v = cmax
    i = (h * 6.0).astype(np.int32) % 6
    f = h * 6.0 - np.floor(h * 6.0)
    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)
    out = np.empty_like(arr)
    for sector, (cr, cg, cb) in enumerate([(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]):
        msk = i == sector
        out[..., 0][msk] = cr[msk]
        out[..., 1][msk] = cg[msk]
        out[..., 2][msk] = cb[msk]
    return Image.fromarray((out * 255.0).clip(0, 255).astype(np.uint8))


def apply_hue(img: Image.Image, degrees: float = 0.0) -> Image.Image:
    """Rotate hue in HSV (njit kernel when numba is present, else numpy).

    Byte-identical to `_apply_hue_numpy` in both backends; the `degrees == 0`
    fast path returns the image intact without compiling anything.
    """
    if float(degrees) == 0:
        return img
    if _acc.has_numba():
        src = np.array(ensure_rgb(img))  # uint8 HxWx3
        return Image.fromarray(_acc.hue(src, float(degrees) / 360.0))
    return _apply_hue_numpy(img, degrees)


def apply_denoise(img: Image.Image, strength: int = 0) -> Image.Image:
    """Median filter (Pillow). strength 1-5 -> 3x3 to 11x11 window."""
    s = int(strength)
    if s <= 0:
        return img
    size = max(3, min(11, 2 * s + 1))
    if size % 2 == 0:
        size += 1
    return ensure_rgb(img).filter(ImageFilter.MedianFilter(size=size))


def apply_smooth(img: Image.Image, strength: float = 0.0) -> Image.Image:
    """Extra light blur (Pillow). strength 1-5 -> radius 0.5-2.5."""
    s = float(strength)
    if s <= 0:
        return img
    return ensure_rgb(img).filter(ImageFilter.GaussianBlur(radius=s * 0.5))


def apply_glow(img: Image.Image, radius: float = 0.0, intensity: float = 0.0,
               threshold: int = 0) -> Image.Image:
    """Screen blend with a blurred copy. Threshold: only values above it bloom.

    threshold 0 = everything glows (classic behavior).
    High threshold = only brights bloom (halo look for dither).
    """
    if float(radius) <= 0 or float(intensity) <= 0:
        return img
    base = ensure_rgb(img)
    blurred = base.filter(ImageFilter.GaussianBlur(radius=float(radius)))
    a = np.asarray(base, dtype=np.float32)
    b = np.asarray(blurred, dtype=np.float32) * (float(intensity) / 100.0)
    out = a + b - a * b / 255.0
    t = int(threshold)
    if t > 0:
        lum = luma_rec601(a)[..., None]
        k = np.clip((lum - t) / max(255 - t, 1), 0.0, 1.0)
        k = smoothstep01(k)  # glow fades in
        out = a + (out - a) * k
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def apply_grain(img: Image.Image, amount: float = 0.0, seed: int = 0x7A4B) -> Image.Image:
    """Uniform +-amount noise with fixed seed (deterministic)."""
    if float(amount) <= 0:
        return img
    rng = np.random.default_rng(int(seed))
    arr = np.asarray(ensure_rgb(img), dtype=np.float32)
    noise = rng.uniform(-float(amount), float(amount), arr.shape).astype(np.float32)
    arr += noise
    np.clip(arr, 0, 255, out=arr)
    return Image.fromarray(arr.astype(np.uint8))


def sheen_sweep(img: Image.Image, progress: float = 0.0,
                amount: float = 0.0, loops: float = 1.0) -> Image.Image:
    """Traveling soft light band (diagonal sheen), loop-perfect.

    A gaussian brightness lift sweeps corner to corner, completing
    `loops` traversals per clip; progress 0 == 1 by construction
    (position wraps mod 1, band parked off-frame at the joints, so
    there is no pop). amount = peak lift in percent; 0 = off.
    Deterministic, no RNG; works on any method, BW or palette.
    """
    amp = float(amount)
    if amp <= 0:
        return img
    try:
        p = float(progress) % 1.0
        n_loops = max(1, int(round(float(loops))))
    except (TypeError, ValueError):
        return img
    arr = np.asarray(ensure_rgb(img), dtype=np.float32)
    h, w = arr.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    d = (xs + ys) / float(w + h)  # 0..~1 along the diagonal
    pos = (p * n_loops % 1.0) * 1.5 - 0.25  # travels past both edges
    band = np.exp(-((d - pos) / 0.18) ** 2)
    lift = 1.0 + (amp / 100.0) * band
    arr *= lift[..., None]
    np.clip(arr, 0, 255, out=arr)
    return Image.fromarray(arr.astype(np.uint8))


_VIGNETTE_MASKS: dict[tuple[int, int, float], np.ndarray] = {}
_VIGNETTE_LOCK = threading.Lock()
_VIGNETTE_MASK_MAX = 4


def _vignette_mask(h: int, w: int, strength: float) -> np.ndarray:
    """Cached read-only float32 radial vignette mask (same bytes as old)."""
    key = (int(h), int(w), float(strength))
    with _VIGNETTE_LOCK:
        hit = _VIGNETTE_MASKS.get(key)
        if hit is not None:
            return hit
        ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
        dx = (xs - w / 2.0) / (w / 2.0)
        dy = (ys - h / 2.0) / (h / 2.0)
        d = np.sqrt(dx * dx + dy * dy) / np.sqrt(2.0)
        mask = 1.0 - np.clip(d, 0.0, 1.0) ** 2 * (float(strength) / 100.0)
        mask = np.asarray(mask, dtype=np.float32)
        mask.setflags(write=False)
        if len(_VIGNETTE_MASKS) >= _VIGNETTE_MASK_MAX:
            _VIGNETTE_MASKS.pop(next(iter(_VIGNETTE_MASKS)))
        _VIGNETTE_MASKS[key] = mask
        return mask


def apply_vignette(img: Image.Image, strength: float = 0.0) -> Image.Image:
    """Radial darkening. strength 0-100."""
    if float(strength) <= 0:
        return img
    arr = np.asarray(ensure_rgb(img), dtype=np.float32)
    h, w = arr.shape[:2]
    mask = _vignette_mask(h, w, float(strength))
    arr *= mask[..., None]
    np.clip(arr, 0, 255, out=arr)
    return Image.fromarray(arr.astype(np.uint8))


def apply_scanlines(img: Image.Image, every: int = 0, darken: float = 0.4) -> Image.Image:
    """Darken 1 of every `every` rows (CRT look). every<2 = off."""
    if int(every) < 2:
        return img
    arr = np.array(ensure_rgb(img), dtype=np.float32)
    arr[int(every) - 1 :: int(every)] *= 1.0 - float(darken)
    np.clip(arr, 0, 255, out=arr)
    return Image.fromarray(arr.astype(np.uint8))


def scanlines_roll(img: Image.Image, every: int = 0, progress: float = 0.0,
                   darken: float = 0.4) -> Image.Image:
    """Loop-perfect rolling scanlines (VHS head roll): the dark rows crawl.

    `progress` 0->1 shifts the mask exactly `every` rows, so progress 1
    lands back on progress 0 (0 also equals `apply_scanlines`). every<2
    = off. Deterministic, no seeds.
    """
    e = int(every)
    if e < 2:
        return img
    try:
        p = float(progress or 0.0) % 1.0
    except (TypeError, ValueError):
        p = 0.0
    off = int(round(p * e)) % e
    arr = np.array(ensure_rgb(img), dtype=np.float32)
    rows = (np.arange(arr.shape[0]) + off) % e == e - 1
    arr[rows] *= 1.0 - float(darken)
    np.clip(arr, 0, 255, out=arr)
    return Image.fromarray(arr.astype(np.uint8))


def replace_white(img: Image.Image, color: str = "") -> Image.Image:
    """Map near-white pixels (>=250 on all 3 channels) to the brand color."""
    rgb = parse_hex(color)
    if rgb is None:
        return img
    arr = np.array(ensure_rgb(img))
    mask = arr.min(axis=2) >= 250
    if not mask.any():
        return img
    out = arr.copy()
    out[mask] = rgb
    return Image.fromarray(out)


def apply_color_blend(base: Image.Image, source: Image.Image,
                      opacity: float) -> Image.Image:
    """Photoshop Color blend: source chroma + base (dither) luma.

    Rec.601 luma, float32 numpy. opacity is 0-100; 0 returns `base`
    untouched (fast path, no numpy). `source` is converted to RGB and
    resized only when its size differs. Luma is preserved except where
    clipping to 0-255 truncates the source chroma (same as Photoshop).
    """
    try:
        raw = float(opacity)
    except (TypeError, ValueError):
        return base
    if not math.isfinite(raw):
        return base
    op = max(0.0, min(100.0, raw)) / 100.0
    if op <= 0.0:
        return base
    b = np.asarray(base.convert("RGB"), dtype=np.float32)
    s = source.convert("RGB")
    if s.size != base.size:
        s = s.resize(base.size, Image.BILINEAR)
    s = np.asarray(s, dtype=np.float32)
    yb = b[..., 0] * 0.299 + b[..., 1] * 0.587 + b[..., 2] * 0.114
    ys = s[..., 0] * 0.299 + s[..., 1] * 0.587 + s[..., 2] * 0.114
    tinted = np.clip(yb[..., None] + (s - ys[..., None]), 0.0, 255.0)
    out = b * (1.0 - op) + tinted * op
    return Image.fromarray(np.rint(np.clip(out, 0.0, 255.0)).astype(np.uint8))


def normalize_custom_palette(raw: list | None) -> list[tuple[int, int, int]] | None:
    """Validate custom palette [[r,g,b],...] (2-16 colors) or return None."""
    if not raw:
        return None
    pal: list[tuple[int, int, int]] = []
    for c in raw:
        try:
            r, g, b = int(c[0]), int(c[1]), int(c[2])
        except (TypeError, IndexError, ValueError):
            raise ValueError(f"invalid custom color: {c!r}")
        if not all(0 <= v <= 255 for v in (r, g, b)):
            raise ValueError(f"custom color out of 0-255: {c!r}")
        pal.append((r, g, b))
    if not 2 <= len(pal) <= 16:
        raise ValueError(f"custom palette needs 2-16 colors, got {len(pal)}")
    return pal
