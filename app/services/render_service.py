"""Render service: full-res + lightweight preview orchestration.

The UI only passes (image, preset); the service decides preview
downscale and delegates to pipeline.render / vector / gif.
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from PIL import Image

from app.pipeline import BASE_FIELDS, RenderSpec, apply_stack, render, render_base
from app.render_params import preset_to_render_kwargs

if TYPE_CHECKING:
    from app.presets import Preset

PREVIEW_LONG_SIDE = 640

_DOWNSCALE_CACHE: dict = {}
_DOWNSCALE_CACHE_MAX = 4
_DOWNSCALE_CACHE_LOCK = threading.Lock()

# Caché de etapas (solo preview): base pre-stack por contenido + params
# base. La base es compartida y read-only: `apply_stack` devuelve
# imágenes nuevas y nunca muta la base cacheada.
_STAGE_CACHE: dict = {}
_STAGE_CACHE_MAX = 2
_STAGE_CACHE_LOCK = threading.Lock()


def _stage_key(img: Image.Image, max_side: int, spec: RenderSpec) -> tuple:
    """Clave de la base: contenido de la imagen + campos base del spec."""
    content = _downscale_cache_key(img, max_side)
    vals = []
    for f in BASE_FIELDS:
        try:
            v = getattr(spec, f, None)
        except Exception:  # noqa: BLE001
            v = None
        try:
            vals.append(repr(v))
        except Exception:  # noqa: BLE001
            vals.append("<?>")
    return (content, tuple(vals))


def clear_stage_cache() -> None:
    """Vacía la caché de etapas (tests / cambios de documento)."""
    with _STAGE_CACHE_LOCK:
        _STAGE_CACHE.clear()


def _downscale_cache_key(img: Image.Image, max_side: int) -> tuple:
    """Clave por contenido: (size, mode, max_side, 256 px muestreados)."""
    w, h = img.size
    px = img.load()
    samples = []
    for i in range(16):
        x = int(i * (w - 1) / 15) if w > 1 else 0
        for j in range(16):
            y = int(j * (h - 1) / 15) if h > 1 else 0
            v = px[x, y]
            samples.append(tuple(v) if isinstance(v, list) else v)
    return (img.size, img.mode, int(max_side), tuple(samples))


# Radius-like FX are pixel distances, so they shrink with f to keep
# proportions. Amount-like FX (grain, vignette, wave) are untouched.
RADIUS_KEYS = ("glow_radius", "border", "scanlines", "grille", "halftone", "letterbox")


def compensate_preview_params(kwargs: dict, f: float) -> dict:
    """Scale block/radius params for a preview rendered at factor f (in place)."""
    if f < 1.0:
        kwargs["pixel_size"] = max(1, round(int(kwargs.get("pixel_size", 1)) / f))
        for key in RADIUS_KEYS:
            try:
                kwargs[key] = max(0, round(float(kwargs.get(key, 0)) * f))
            except (TypeError, ValueError):
                continue
    return kwargs


def downscale_for_preview(img: Image.Image, max_side: int = PREVIEW_LONG_SIDE) -> tuple[Image.Image, float]:
    """Return (downscaled image, factor) keeping aspect ratio.

    Cachea por contenido (max 4 entradas, evicta la mas antigua):
    mismo contenido -> mismo objeto en hit. El `small` devuelto es
    compartido y read-only: los callers no deben mutarlo.
    """
    long_side = max(img.width, img.height)
    if long_side <= max_side:
        return img, 1.0
    key = _downscale_cache_key(img, max_side)
    with _DOWNSCALE_CACHE_LOCK:
        hit = _DOWNSCALE_CACHE.get(key)
        if hit is not None:
            return hit
        f = max_side / long_side
        small = img.resize(
            (max(1, round(img.width * f)), max(1, round(img.height * f))),
            Image.BICUBIC,
        )
        entry = (small, f)
        _DOWNSCALE_CACHE[key] = entry
        while len(_DOWNSCALE_CACHE) > _DOWNSCALE_CACHE_MAX:
            _DOWNSCALE_CACHE.pop(next(iter(_DOWNSCALE_CACHE)))
        return entry


def render_preview_small(img: Image.Image, preset: Preset,
                         max_side: int = PREVIEW_LONG_SIDE) -> Image.Image:
    """Fast render for preview: downscale + compensated pixel units.

    pixel_size is a block size in source pixels, so it grows as 1/f to
    keep the dither readable. Radius-like FX (glow, border, scanlines,
    grille, halftone, letterbox) are pixel distances, so they shrink
    with f to keep proportions. Amount-like FX (grain, vignette, wave)
    are left untouched.
    """
    small, f = downscale_for_preview(img, max_side=max_side)
    kwargs = preset_to_render_kwargs(preset)
    compensate_preview_params(kwargs, f)
    spec = RenderSpec(**kwargs)
    key = _stage_key(img, max_side, spec)
    with _STAGE_CACHE_LOCK:
        hit = _STAGE_CACHE.get(key)
    if hit is None:
        base = render_base(small, spec)
        with _STAGE_CACHE_LOCK:
            _STAGE_CACHE[key] = base
            while len(_STAGE_CACHE) > _STAGE_CACHE_MAX:
                _STAGE_CACHE.pop(next(iter(_STAGE_CACHE)))
    else:
        base = hit
    return apply_stack(base, spec)


def render_full(img: Image.Image, preset: Preset, dpi: int = 300) -> Image.Image:
    """Full-res render for export (no downscale). dpi threads into print engines."""
    return render(img, **preset_to_render_kwargs(preset, dpi=int(dpi or 300)))


def should_render_async(img: Image.Image) -> bool:
    """True when a background thread pays off (no numba and large image)."""
    from app.accelerate import has_numba

    return (not has_numba()) and (img.width * img.height > 480 * 480)


__all__ = [
    "PREVIEW_LONG_SIDE",
    "RADIUS_KEYS",
    "_DOWNSCALE_CACHE",
    "_downscale_cache_key",
    "clear_stage_cache",
    "compensate_preview_params",
    "downscale_for_preview",
    "render_preview_small",
    "render_full",
    "should_render_async",
]
