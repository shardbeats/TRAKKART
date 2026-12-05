"""Animation writers: GIF/WebP file output.

Split out of app.gif; app.gif re-exports them. The exact-palette GIF path
(explicit 24-bit index map, no Pillow quantize cache) lives here.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from app.anim.limits import (GIF_LIMIT_SIDE, GIF_MAX_FPS, GIF_MAX_SIDE,
                             GIF_MIN_FPS)
from app.anim.plan import _check_gif_budget


def _fit_small(img: Image.Image, max_side: int = GIF_MAX_SIDE) -> Image.Image:
    side = max(64, min(GIF_LIMIT_SIDE, int(max_side or GIF_MAX_SIDE)))
    r = side / max(img.width, img.height)
    if r >= 1.0:
        return img.copy()
    return img.resize((max(1, round(img.width * r)), max(1, round(img.height * r))), Image.BICUBIC)


def _pingpong(seq: list) -> list:
    """Forward-backward loop so the GIF has no jump cut. 6 -> 10 frames."""
    if len(seq) <= 2:
        return list(seq)
    return list(seq) + list(reversed(seq[1:-1]))


#: Exact palette path: max colors a GIF palette can hold here (kept at 128
#: so the fallback and the exact path share the same headroom).
_GIF_EXACT_COLORS = 128
#: Pixel budget for the union scan. Beyond it we keep the old MEDIANCUT
#: path: an exact scan would be wasted work on big clips and we refuse to
#: guess (a sampled palette could silently lose colors).
_GIF_EXACT_PIXELS = 4_000_000


def _exact_gif_palette(
    frames: list[Image.Image], w: int, h: int
) -> tuple[Image.Image, np.ndarray] | None:
    """Exact shared palette + sorted 24-bit keys when the union fits 128.

    The pixel budget is checked up front against the full frame list size;
    within it, every frame is counted in C via ``getcolors`` (hard cap 129,
    so a busy frame bails immediately) and the cross-frame union also bails
    as soon as it exceeds 128 colors. Colors are sorted, so the returned
    palette and ``keys`` (``r << 16 | g << 8 | b``) are deterministic and
    fit ``np.searchsorted``. ``None`` means "use the MEDIANCUT fallback".
    """
    if not frames or len(frames) * w * h > _GIF_EXACT_PIXELS:
        return None
    colors: set[tuple[int, int, int]] = set()
    for f in frames:
        rgb = f if f.mode == "RGB" else f.convert("RGB")
        got = rgb.getcolors(maxcolors=_GIF_EXACT_COLORS + 1)
        if got is None:
            return None  # more than 128 colors in a single frame
        colors.update(color for _, color in got)
        if len(colors) > _GIF_EXACT_COLORS:
            return None
    if not colors:
        return None
    ordered = sorted(colors)
    keys = np.array([(r << 16) | (g << 8) | b for r, g, b in ordered],
                    dtype=np.uint32)
    pal = Image.new("P", (1, 1))
    pal.putpalette([v for color in ordered for v in color]
                   + [0, 0, 0] * (256 - len(ordered)))
    return pal, keys


def _exact_paletted_frame(
    rgb: Image.Image, pal: Image.Image, keys: np.ndarray
) -> Image.Image | None:
    """Map one RGB frame onto the exact palette with a 24-bit key lookup.

    ``Image.quantize(palette=...)`` is only approximate in Pillow 13 (it
    caches at ~6 bits/channel, so near colors collapse). Here every pixel
    key is searched against the sorted union keys, which is exact. Returns
    ``None`` if a pixel color is missing from ``keys``; the caller then
    falls back to MEDIANCUT for the whole save (never a silent remap).
    """
    arr = np.asarray(rgb, dtype=np.uint32)
    k = arr[..., 0] << 16
    k |= arr[..., 1] << 8
    k |= arr[..., 2]
    pos = np.searchsorted(keys, k)
    np.minimum(pos, len(keys) - 1, out=pos)  # allow the equality check past the end
    if not np.array_equal(keys[pos], k):
        return None
    out = Image.frombytes("P", rgb.size, pos.astype(np.uint8).tobytes())
    out.putpalette(pal.getpalette())
    return out


def save_gif(
    frames: list[Image.Image],
    path: str | Path,
    fps: int = 8,
    loop: int = 0,
) -> Path:
    """Save an animated GIF with a shared palette (no per-frame flicker).

    When the union of the frames' colors fits 128 (the usual case for
    dithered output) an exact palette is built and every frame is remapped
    by an explicit 24-bit key lookup (no quantize cache, so near colors are
    preserved). If the union exceeds 128 colors, the clip is over the scan
    pixel budget, or a pixel is unexpectedly outside the union, the first
    frame donates a 128-color MEDIANCUT palette and the rest quantize
    against it with dither=NONE so the dither look stays intact. Quantizes
    incrementally (no RGB double-list: peak ~1/3 + 1 frame).
    """
    if not frames:
        raise ValueError("no frames")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = max(GIF_MIN_FPS, min(GIF_MAX_FPS, int(fps)))
    w0, h0 = frames[0].size
    _check_gif_budget(len(frames), w0, h0)
    exact = _exact_gif_palette(frames, w0, h0)
    paletted = None
    if exact is not None:
        exact_pal, keys = exact
        mapped: list[Image.Image] | None = []
        for f in frames:
            rgb = f if f.mode == "RGB" else f.convert("RGB")
            frame_p = _exact_paletted_frame(rgb, exact_pal, keys)
            if frame_p is None:
                mapped = None
                break
            mapped.append(frame_p)
            del rgb
        paletted = mapped
        del exact, exact_pal, keys
    if paletted is None:
        first = frames[0] if frames[0].mode == "RGB" else frames[0].convert("RGB")
        base_pal = first.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
        paletted = [base_pal]
        for f in frames[1:]:
            rgb = f if f.mode == "RGB" else f.convert("RGB")
            paletted.append(rgb.quantize(palette=base_pal, dither=Image.NONE))
            del rgb
        del first
    paletted[0].save(
        str(out), save_all=True, append_images=paletted[1:],
        duration=max(1, int(1000 / fps)), loop=int(loop), optimize=True,
    )
    return out


def save_webp(
    frames: list[Image.Image],
    path: str | Path,
    fps: int = 8,
    loop: int = 0,
    quality: int = 80,
) -> Path:
    """Save an animated WebP (R7): same frames as the GIF, ~1/3 the weight.

    Pillow only, no new deps. Full color (no 128-color quantize), plays
    in every current browser. `minimize_size` reuses encoding tables
    across the duplicated hold frames particle clips are full of.
    """
    if not frames:
        raise ValueError("no frames")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = max(GIF_MIN_FPS, min(GIF_MAX_FPS, int(fps)))
    rgb = [f if f.mode == "RGB" else f.convert("RGB") for f in frames]
    rgb[0].save(
        str(out), save_all=True, append_images=rgb[1:],
        duration=max(1, int(1000 / fps)), loop=int(loop),
        minimize_size=True, quality=max(1, min(100, int(quality))),
    )
    return out


def save_apng(
    frames: list[Image.Image],
    path: str | Path,
    fps: int = 8,
    loop: int = 0,
) -> Path:
    """Save an animated PNG/APNG (v2.x #8): same frames as the GIF.

    Pillow only, no new deps. Full color like WebP (no 128-color
    quantize); heavier than WebP on dither noise (deflate vs VP8), so
    the plan line shows an honest estimate. The first frame doubles
    as the default image (viewers without APNG show the still).
    """
    if not frames:
        raise ValueError("no frames")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fps = max(GIF_MIN_FPS, min(GIF_MAX_FPS, int(fps)))
    rgb = [f if f.mode == "RGB" else f.convert("RGB") for f in frames]
    rgb[0].save(
        str(out), save_all=True, append_images=rgb[1:],
        duration=max(1, int(1000 / fps)), loop=int(loop),
    )
    return out


__all__ = ["_fit_small", "_pingpong", "save_gif", "save_webp", "save_apng"]
