"""Background generation and alpha composition.

The subject is composited over a generated background (solid color, linear
or radial gradient, or a fitted image) *before* dithering, so the whole
frame is dithered together and the output stays opaque RGB.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageOps

from app.canvas import to_canvas
from app.fx import parse_hex

BG_MODES: tuple[str, ...] = ("off", "linear", "radial", "image")

# Tiny bounded cache: one gradient + one fitted image are enough for the
# preview loop; bg_image_id invalidates the fitted entry when pixels change.
_CACHE: dict[tuple, Image.Image] = {}
_CACHE_LIMIT = 8


def has_alpha(img: Image.Image) -> bool:
    """True when the image carries an actually-transparent pixel."""
    if img.mode not in ("RGBA", "LA"):
        return False
    return img.getchannel("A").getextrema()[0] < 255


def _premultiply(img: Image.Image) -> Image.Image:
    arr = np.asarray(img, dtype=np.float32)
    alpha = arr[..., 3:4] / 255.0
    rgb = np.clip(np.rint(arr[..., :3] * alpha), 0, 255).astype(np.uint8)
    return Image.fromarray(rgb, "RGB")


def _unpremultiply(rgb_img: Image.Image, alpha: Image.Image) -> Image.Image:
    rgb = np.asarray(rgb_img, dtype=np.float32)
    a = np.asarray(alpha, dtype=np.float32)
    out = rgb / np.maximum(a, 1.0)[..., None] * 255.0
    out = np.clip(out, 0, 255)
    out[a <= 0] = 0
    result = Image.fromarray(np.rint(out).astype(np.uint8), "RGB")
    result.putalpha(alpha)
    return result


def resize_premultiplied(
    img: Image.Image,
    size: tuple[int, int],
    resample=Image.BICUBIC,
) -> Image.Image:
    """Resize an RGBA image without dark fringes on semi-transparent edges."""
    source = img if img.mode == "RGBA" else img.convert("RGBA")
    arr = np.asarray(source, dtype=np.float32)
    a = arr[..., 3]
    alpha_small = Image.fromarray(a.astype(np.uint8), "L").resize(size, resample)
    a2 = np.asarray(alpha_small, dtype=np.float32)
    prem = arr[..., :3] * (a[..., None] / 255.0)
    prem_img = Image.fromarray(np.clip(np.rint(prem), 0, 255).astype(np.uint8), "RGB")
    prem_small = np.asarray(prem_img.resize(size, resample), dtype=np.float32)
    out = prem_small / np.maximum(a2, 1.0)[..., None] * 255.0
    out = np.clip(out, 0, 255)
    out[a2 <= 0] = 0
    rgba = np.dstack([np.rint(out).astype(np.uint8), a2.astype(np.uint8)])
    return Image.fromarray(rgba, "RGBA")


def _interpolate(size: tuple[int, int], a: tuple, b: tuple, t: np.ndarray) -> Image.Image:
    h, w = size[1], size[0]
    arr = np.empty((h, w, 3), dtype=np.float32)
    for i in range(3):
        arr[..., i] = a[i] + (b[i] - a[i]) * t
    return Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8), "RGB")


def _linear_background(size: tuple[int, int], a: tuple, b: tuple, angle: float) -> Image.Image:
    w, h = size
    xs = np.arange(w, dtype=np.float32) / max(w - 1, 1)
    ys = np.arange(h, dtype=np.float32) / max(h - 1, 1)
    gx, gy = np.meshgrid(xs, ys)
    theta = math.radians(float(angle) % 360.0)
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    t = gx * cos_t + gy * sin_t
    corners = (0.0, cos_t, sin_t, cos_t + sin_t)
    lo, hi = min(corners), max(corners)
    span = hi - lo
    t = (t - lo) / span if span > 1e-6 else np.zeros_like(t)
    return _interpolate(size, a, b, t)


def _radial_background(size: tuple[int, int], a: tuple, b: tuple, scale: float) -> Image.Image:
    w, h = size
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.hypot(xs - (w - 1) / 2.0, ys - (h - 1) / 2.0)
    radius = max(math.hypot(w / 2.0, h / 2.0) * float(scale) / 100.0, 1e-6)
    t = np.clip(dist / radius, 0.0, 1.0)
    return _interpolate(size, a, b, t)


def _cache_get(key: tuple) -> Image.Image | None:
    return _CACHE.get(key)


def _cache_put(key: tuple, img: Image.Image) -> Image.Image:
    if len(_CACHE) >= _CACHE_LIMIT:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = img
    return img


def build_background(size: tuple[int, int], spec, bg_image=None) -> Image.Image:
    """Build the opaque RGB background for the given canvas size."""
    size = (int(size[0]), int(size[1]))
    mode = str(getattr(spec, "bg_mode", "off") or "off")
    if mode not in BG_MODES:
        mode = "off"
    color = str(getattr(spec, "bg_color", "#000000") or "#000000")
    color_b = str(getattr(spec, "bg_color_b", "#FFFFFF") or "#FFFFFF")
    angle = float(getattr(spec, "bg_angle", 0.0) or 0.0)
    scale = float(getattr(spec, "bg_scale", 100.0) or 100.0)
    image_id = int(getattr(spec, "bg_image_id", 0) or 0)
    img_key = id(bg_image) if bg_image is not None else 0
    key = (size, mode, color, color_b, round(angle, 3), round(scale, 3), image_id, img_key)
    cached = _cache_get(key)
    if cached is not None:
        return cached
    a = parse_hex(color) or (0, 0, 0)
    b = parse_hex(color_b) or (255, 255, 255)
    if mode == "linear":
        bg = _linear_background(size, a, b, angle)
    elif mode == "radial":
        bg = _radial_background(size, a, b, scale)
    elif mode == "image" and bg_image is not None:
        bg = ImageOps.fit(bg_image.convert("RGB"), size, method=Image.LANCZOS)
    else:
        bg = Image.new("RGB", size, a)
    return _cache_put(key, bg)


def _canvas_kwargs(spec) -> dict:
    fx = getattr(spec, "focus_x", 50.0)
    fy = getattr(spec, "focus_y", 50.0)
    zoom = getattr(spec, "crop_zoom", 1.0)
    return dict(
        ratio=str(getattr(spec, "ratio", "1:1") or "1:1"),
        mode=str(getattr(spec, "crop_mode", "cover") or "cover"),
        # None is a legacy "unset" value (old presets); focus 0 is a real edge.
        fx=50.0 if fx is None else float(fx),
        fy=50.0 if fy is None else float(fy),
        zoom=1.0 if zoom is None else float(zoom),
        canvas_w=int(getattr(spec, "canvas_w", 0) or 0),
        canvas_h=int(getattr(spec, "canvas_h", 0) or 0),
    )


def flatten_over(img: Image.Image, bg: Image.Image) -> Image.Image:
    """Composite `img` over an opaque background; opaque inputs pass through."""
    if not has_alpha(img):
        return img
    base = bg if bg.mode == "RGB" else bg.convert("RGB")
    src = img if img.mode == "RGBA" else img.convert("RGBA")
    if base.size != src.size:
        base = base.resize(src.size, Image.BILINEAR)
    return Image.alpha_composite(base.convert("RGBA"), src).convert("RGB")


def compose_canvas(img: Image.Image, spec, bg_image=None) -> Image.Image:
    """Frame the subject and composite it over the configured background."""
    geo = _canvas_kwargs(spec)
    if img.mode not in ("RGBA", "LA"):
        return to_canvas(img, **geo)
    subject = img if img.mode == "RGBA" else img.convert("RGBA")
    pre = _premultiply(subject)
    geo_rgb = to_canvas(pre, **geo)
    geo_a = to_canvas(subject.getchannel("A"), **geo).getchannel("R")
    fg = _unpremultiply(geo_rgb, geo_a)
    bg = build_background(fg.size, spec, bg_image)
    return Image.alpha_composite(bg.convert("RGBA"), fg).convert("RGB")


__all__ = [
    "BG_MODES",
    "has_alpha",
    "resize_premultiplied",
    "build_background",
    "flatten_over",
    "compose_canvas",
]
