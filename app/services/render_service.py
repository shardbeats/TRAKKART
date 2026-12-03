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


class PreviewCache:
    """Fachada coherente para las cachés de preview.

    Downscale, etapas, QImage y LUT comparten la misma política (tope fijo
    con evicta de la más antigua + lock) y claves del mismo material:
    (tamaño, modo, receta, 256 px muestreados). Mismo comportamiento que
    los dicts anteriores: sin cambios de redondeo ni de píxeles.
    """

    def __init__(self, max_entries: int) -> None:
        self._max = max(1, int(max_entries))
        self._data: dict = {}
        self._lock = threading.Lock()

    def get(self, key, default=None):
        with self._lock:
            return self._data.get(key, default)

    def put(self, key, value):
        with self._lock:
            self._data[key] = value
            while len(self._data) > self._max:
                self._data.pop(next(iter(self._data)))
        return value

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)

    def __contains__(self, key) -> bool:
        with self._lock:
            return key in self._data


def content_key(img: Image.Image, *extra) -> tuple:
    """Clave por contenido compartida por las 4 cachés.

    (size, mode, extra, 256 px muestreados): copias del mismo contenido dan
    la misma clave; receta o dims distintas dan claves distintas.
    """
    w, h = img.size
    px = img.load()
    samples = []
    for i in range(16):
        x = int(i * (w - 1) / 15) if w > 1 else 0
        for j in range(16):
            y = int(j * (h - 1) / 15) if h > 1 else 0
            v = px[x, y]
            samples.append(tuple(v) if isinstance(v, list) else v)
    return (img.size, img.mode, tuple(extra), tuple(samples))


_DOWNSCALE_CACHE_MAX = 4
_DOWNSCALE_CACHE = PreviewCache(_DOWNSCALE_CACHE_MAX)
_DOWNSCALE_CACHE_LOCK = threading.Lock()

# Caché de etapas (solo preview): base pre-stack por contenido + params
# base. La base es compartida y read-only: `apply_stack` devuelve
# imágenes nuevas y nunca muta la base cacheada.
_STAGE_CACHE_MAX = 2
_STAGE_CACHE = PreviewCache(_STAGE_CACHE_MAX)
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
    _STAGE_CACHE.clear()


def clear_preview_caches() -> None:
    """Invalidación coherente de las 4 cachés (receta/documento nuevo).

    Downscale + etapas viven aquí; QImage y LUT se vacían por su propio
    `clear_*` (import perezoso: este módulo nunca importa Qt ni GL).
    """
    _DOWNSCALE_CACHE.clear()
    _STAGE_CACHE.clear()
    try:
        from app.ui.qt_image import clear_qimage_cache
    except Exception:  # noqa: BLE001
        pass
    else:
        try:
            clear_qimage_cache()
        except Exception:  # noqa: BLE001
            pass
    try:
        from app import gpu as _gpu
    except Exception:  # noqa: BLE001
        pass
    else:
        try:
            _gpu.clear_lut_cache()
        except Exception:  # noqa: BLE001
            pass


def _downscale_cache_key(img: Image.Image, max_side: int) -> tuple:
    """Clave por contenido: (size, mode, max_side, 256 px muestreados)."""
    return content_key(img, int(max_side))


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
    hit = _DOWNSCALE_CACHE.get(key)
    if hit is not None:
        return hit
    f = max_side / long_side
    small = img.resize(
        (max(1, round(img.width * f)), max(1, round(img.height * f))),
        Image.BICUBIC,
    )
    return _DOWNSCALE_CACHE.put(key, (small, f))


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
    base = _STAGE_CACHE.get(key)
    if base is None:
        base = render_base(small, spec)
        _STAGE_CACHE.put(key, base)
    return apply_stack(base, spec)


def render_full(img: Image.Image, preset: Preset, dpi: int = 300) -> Image.Image:
    """Full-res render for export (no downscale). dpi threads into print engines."""
    return render(img, **preset_to_render_kwargs(preset, dpi=int(dpi or 300)))


def full_render_dims(src_w: int, src_h: int, *, ratio: str,
                     crop_mode: str = "cover",
                     focus_x: float = 50.0, focus_y: float = 50.0,
                     crop_zoom: float = 1.0,
                     canvas_w: int = 0, canvas_h: int = 0) -> tuple[int, int]:
    """Dims del render full sin renderizar: la misma cuenta que `to_canvas`.

    Una sola verdad para preview (`document_target`) y anim: cover delega
    a `crop_box_for`; contain/stretch/blur/mirror aplican las mismas
    fórmulas y redondeos que `fit_contain`/`_scaled_frame`, incluido el
    tope de documento. Sin cambiar ningún redondeo: el pin
    `test_contain_matches_pipeline` lo clava contra `to_canvas`.
    """
    from app.canvas import MIN_DIM, crop_box_for, resolve_frame

    w, h = max(1, int(src_w)), max(1, int(src_h))
    cw, ch = int(canvas_w or 0), int(canvas_h or 0)
    mode = str(crop_mode or "cover")
    if mode not in ("cover", "contain", "stretch", "blur", "mirror"):
        mode = "cover"  # mismo fallback que `to_canvas`
    if mode == "cover":
        _x, _y, bw, bh = crop_box_for(w, h, ratio, float(focus_x),
                                      float(focus_y), float(crop_zoom),
                                      cw, ch)
        return int(bw), int(bh)
    want, _, _ = resolve_frame(ratio, max(w, h), cw, ch)
    if mode == "contain":
        if abs(w / h - want) < 1e-9:
            ccw, cch = w, h
        elif w / h > want:  # barras arriba/abajo
            ccw, cch = w, max(1, round(w / want))
        else:  # barras laterales
            ccw, cch = max(1, round(h * want)), h
        try:
            cap = max(int(cw or 0), int(ch or 0))
        except (TypeError, ValueError):
            cap = 0
        if cap <= 0:
            cap = max(w, h)
        if max(ccw, cch) > cap:
            s = cap / float(max(ccw, cch))
            ccw, cch = max(1, round(ccw * s)), max(1, round(cch * s))
        return int(ccw), int(cch)
    # stretch / blur / mirror: marco a magnitud de fuente (`_scaled_frame`).
    _want, fw, fh = resolve_frame(ratio, max(max(w, h), MIN_DIM), cw, ch)
    if max(fw, fh) == max(max(w, h), 1):
        return int(fw), int(fh)
    f = max(max(w, h), 1) / max(fw, fh)
    return max(1, round(fw * f)), max(1, round(fh * f))


def fit_preview_target(img: Image.Image,
                       target: tuple[int, int] | None) -> Image.Image:
    """Ajuste display al tamaño doc: no-op si coincide, NEAREST si cambia.

    Un solo sitio para el resize que duplicaban preview_controller y
    preview_worker (upscale display sigue NEAREST capped, sin cambios
    visuales).
    """
    if target is None:
        return img
    tw, th = int(target[0]), int(target[1])
    if img.size == (tw, th):
        return img
    return img.resize((tw, th), Image.NEAREST)


def should_render_async(img: Image.Image) -> bool:
    """True when a background thread pays off (no numba and large image)."""
    from app.accelerate import has_numba

    return (not has_numba()) and (img.width * img.height > 480 * 480)


__all__ = [
    "PREVIEW_LONG_SIDE",
    "RADIUS_KEYS",
    "PreviewCache",
    "_DOWNSCALE_CACHE",
    "_downscale_cache_key",
    "clear_stage_cache",
    "clear_preview_caches",
    "compensate_preview_params",
    "content_key",
    "downscale_for_preview",
    "fit_preview_target",
    "full_render_dims",
    "render_preview_small",
    "render_full",
    "should_render_async",
]
