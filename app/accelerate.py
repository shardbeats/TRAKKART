"""Optional TRAKKART accelerator (GPL-3.0-only).

If numba is installed, ED kernels use @njit (10-50x). Otherwise,
automatic fallback to pure numpy. numba imports LAZILY (P1): the
0.4s import cost moves from startup to the first ED render (which
compiles anyway), so the app opens fast everywhere.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

import numpy as np

_NUMBA = None  # None = undecided (probe on first use); tests may force True/False
_compiled: dict[object, object] = {}
_lock = threading.Lock()

# Numba's parallel range is installed lazily in `_dispatch` (numba must not
# be imported at module load). The pure-python kernels are never called
# without numba, so `range` is only a placeholder.
prange = range


def has_numba() -> bool:
    """Cached import probe (one import ever; monkeypatchable via _NUMBA)."""
    global _NUMBA
    if _NUMBA is None:
        try:
            import numba  # noqa: F401

            _NUMBA = True
        except ImportError:
            _NUMBA = False
    return bool(_NUMBA)


def _ign01(x: int, y: int) -> float:
    """Interleaved-gradient-noise hash -> [0,1). Deterministic, procedural.

    Cheap blue-noise substitute (Jimenez 2014): decorrelates the
    threshold per pixel without tables or extra memory, so the dizzy
    engine gets its even, worm-free texture in both backends.
    Same arithmetic in numpy and njit -> bit-identical.
    """
    d = float(x) * 0.06711056 + float(y) * 0.00583715
    f = d - np.floor(d)
    v = 52.9829189 * f
    return v - np.floor(v)


def _varc_scale(old: float) -> float:
    """Ostromoukhov-style variable coefficient: scale the error by the
    pixel's gray level. Midtones diffuse less (clean, no worms),
    extremes diffuse fully (sharp). g=old/255 clamped to [0,1]."""
    g = old / 255.0
    if g < 0.0:
        g = 0.0
    elif g > 1.0:
        g = 1.0
    mid = 1.0 - abs(2.0 * g - 1.0)
    return 1.0 - 0.35 * mid


def _ed_core_impl(img, pal, dys, dxs, wts, threshold, serp, varc, ign_amp):
    """Unified data-driven error-diffusion core (one njit unit).

    Single signature by construction: img is always 3D float32
    ((h, w, 1) gray for B&W, (h, w, 3) for palette) and pal is always
    2D float32 (empty sentinel for B&W). An empty pal selects the
    threshold path; otherwise the nearest-palette path. Per-pixel
    arithmetic matches the former twin impls exactly (IGN hash and
    variable-coefficient scaling inlined: njit cannot call
    module-level helpers) -> bit-identical output. Wrappers convert
    coeffs via coeffs_to_arrays and enforce float32 contiguous
    boundaries. NO fastmath/parallel/prange (order-of-summation changes).
    """
    h = img.shape[0]
    w = img.shape[1]
    n = dys.shape[0]
    if pal.shape[0] == 0:
        for y in range(h):
            odd = serp and (y & 1)
            for xi in range(w):
                x = (w - 1 - xi) if odd else xi
                old = np.float64(img[y, x, 0])
                t = threshold
                if ign_amp:
                    # IGN hash inlined (njit cannot call module-level helpers).
                    _d = float(x) * 0.06711056 + float(y) * 0.00583715
                    _f = _d - np.floor(_d)
                    _v = 52.9829189 * _f
                    t = threshold + ign_amp * ((_v - np.floor(_v)) - 0.5)
                new = 255.0 if old > t else 0.0
                img[y, x, 0] = new
                err = old - new
                if varc and err:
                    # Variable-coefficient scaling inlined (same reason).
                    _g = old / 255.0
                    if _g < 0.0:
                        _g = 0.0
                    elif _g > 1.0:
                        _g = 1.0
                    err = err * (1.0 - 0.35 * (1.0 - abs(2.0 * _g - 1.0)))
                for k in range(n):
                    dx = dxs[k]
                    if odd:
                        dx = -dx
                    nx = x + dx
                    ny = y + dys[k]
                    if 0 <= nx < w and ny < h:
                        # Emulate numpy: float32 += python-float (f64 product, f32 add)
                        img[ny, nx, 0] = np.float32(img[ny, nx, 0] + np.float32(err * wts[k]))
        out = np.empty((h, w, 1), dtype=np.uint8)
        for y in range(h):
            for x in range(w):
                v = img[y, x, 0]
                out[y, x, 0] = 255 if v > 254.5 else (0 if v < 0.5 else np.uint8(v + 0.5))
        return out
    p = pal.shape[0]
    for y in range(h):
        odd = serp and (y & 1)
        for xi in range(w):
            x = (w - 1 - xi) if odd else xi
            r0 = np.float64(img[y, x, 0])
            g0 = np.float64(img[y, x, 1])
            b0 = np.float64(img[y, x, 2])
            if ign_amp:
                # IGN hash inlined (njit cannot call module-level helpers).
                _d = float(x) * 0.06711056 + float(y) * 0.00583715
                _f = _d - np.floor(_d)
                _v = 52.9829189 * _f
                _nz = ign_amp * ((_v - np.floor(_v)) - 0.5)
                r0 = r0 + _nz
                g0 = g0 + _nz
                b0 = b0 + _nz
            best = 0
            bd = 1e30
            for i in range(p):
                dr = r0 - pal[i, 0]
                dg = g0 - pal[i, 1]
                db = b0 - pal[i, 2]
                d = dr * dr + dg * dg + db * db
                if d < bd:
                    bd = d
                    best = i
            nr = np.float64(pal[best, 0])
            ng = np.float64(pal[best, 1])
            nb = np.float64(pal[best, 2])
            img[y, x, 0] = nr
            img[y, x, 1] = ng
            img[y, x, 2] = nb
            er = r0 - nr
            eg = g0 - ng
            eb = b0 - nb
            if varc and (er or eg or eb):
                # Variable-coefficient scaling inlined (same reason).
                _g = (r0 + g0 + b0) / 3.0 / 255.0
                if _g < 0.0:
                    _g = 0.0
                elif _g > 1.0:
                    _g = 1.0
                _sc = 1.0 - 0.35 * (1.0 - abs(2.0 * _g - 1.0))
                er = er * _sc
                eg = eg * _sc
                eb = eb * _sc
            for k in range(n):
                dx = dxs[k]
                if odd:
                    dx = -dx
                nx = x + dx
                ny = y + dys[k]
                if 0 <= nx < w and ny < h:
                    img[ny, nx, 0] = np.float32(img[ny, nx, 0] + np.float32(er * wts[k]))
                    img[ny, nx, 1] = np.float32(img[ny, nx, 1] + np.float32(eg * wts[k]))
                    img[ny, nx, 2] = np.float32(img[ny, nx, 2] + np.float32(eb * wts[k]))
    out = np.empty((h, w, 3), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            for c in range(3):
                v = img[y, x, c]
                out[y, x, c] = 255 if v > 254.5 else (0 if v < 0.5 else np.uint8(v + 0.5))
    return out


def _hue_impl(src, shift):
    """Hue rotation single-pass per pixel (float32, same order as fx numpy).

    Mirrors `_apply_hue_numpy` bit-for-bit: float32 divide/mod/add order,
    mr->mg->mb overwrite priority on cmax ties, int32 truncation of h*6,
    and uint8 truncation of out*255. Pure python here doubles as the
    no-numba fallback via `_dispatch`; njit compiles this same source.
    """
    f0 = np.float32(0.0)
    f1 = np.float32(1.0)
    f2 = np.float32(2.0)
    f4 = np.float32(4.0)
    f6 = np.float32(6.0)
    f255 = np.float32(255.0)
    tiny = np.float32(1e-9)
    h, w, _ = src.shape
    out = np.empty((h, w, 3), dtype=np.uint8)
    sh = np.float32(shift)
    for y in range(h):
        for x in range(w):
            r = np.float32(src[y, x, 0]) / f255
            g = np.float32(src[y, x, 1]) / f255
            b = np.float32(src[y, x, 2]) / f255
            cmax = r
            if g > cmax:
                cmax = g
            if b > cmax:
                cmax = b
            cmin = r
            if g < cmin:
                cmin = g
            if b < cmin:
                cmin = b
            delta = cmax - cmin
            hh = f0
            if delta != f0:
                if cmax == r:
                    hh = (((g - b) / delta) % f6) / f6
                if cmax == g:
                    hh = (((b - r) / delta) + f2) / f6
                if cmax == b:
                    hh = (((r - g) / delta) + f4) / f6
            hh = (hh + sh) % f1
            if cmax == f0:
                s = f0
            else:
                m = cmax
                if m < tiny:
                    m = tiny
                s = delta / m
            v = cmax
            h6 = hh * f6
            sec = np.int32(h6) % 6
            f = h6 - np.float32(np.floor(h6))
            p = v * (f1 - s)
            q = v * (f1 - f * s)
            t = v * (f1 - (f1 - f) * s)
            if sec == 0:
                cr, cg, cb = v, t, p
            elif sec == 1:
                cr, cg, cb = q, v, p
            elif sec == 2:
                cr, cg, cb = p, v, t
            elif sec == 3:
                cr, cg, cb = p, q, v
            elif sec == 4:
                cr, cg, cb = t, p, v
            else:
                cr, cg, cb = v, p, q
            vr = cr * f255
            if vr < f0:
                vr = f0
            elif vr > f255:
                vr = f255
            out[y, x, 0] = np.uint8(vr)
            vg = cg * f255
            if vg < f0:
                vg = f0
            elif vg > f255:
                vg = f255
            out[y, x, 1] = np.uint8(vg)
            vb = cb * f255
            if vb < f0:
                vb = f0
            elif vb > f255:
                vb = f255
            out[y, x, 2] = np.uint8(vb)
    return out


def _sample_numpy(field, sy, sx):
    """Bilinear sample of ``field`` at float coords (edge-clamped), numpy.

    Reference implementation: the accelerated kernel below reproduces this
    exact arithmetic in float32 (verified bit-identical), so ink goldens do
    not move.
    """
    f = np.asarray(field, dtype=np.float32)
    h, w = int(f.shape[0]), int(f.shape[1])
    sy = np.clip(sy, 0.0, max(float(h) - 1.001, 0.0))
    sx = np.clip(sx, 0.0, max(float(w) - 1.001, 0.0))
    y0 = sy.astype(np.int32)
    x0 = sx.astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (sy - y0).astype(np.float32)
    fx = (sx - x0).astype(np.float32)
    if f.ndim == 3:
        fy = fy[..., None]
        fx = fx[..., None]
    return (f[y0, x0] * (1.0 - fy) * (1.0 - fx) + f[y0, x1] * (1.0 - fy) * fx
            + f[y1, x0] * fy * (1.0 - fx) + f[y1, x1] * fy * fx).astype(np.float32)


def _sample_kernel(f, sy, sx):
    """njit body of ``_sample_numpy``: one pass, no temporary arrays.

    Explicit float32 locals keep the arithmetic identical to numpy
    (float32 x python-scalar stays float32). No reductions, so ``parallel``
    rows write disjoint output and the result is deterministic.
    """
    h = f.shape[0]
    w = f.shape[1]
    channels = f.shape[2]
    out = np.empty((h, w, channels), dtype=np.float32)
    hi_y = np.float32(h - 1.001)
    hi_x = np.float32(w - 1.001)
    lo = np.float32(0.0)
    one = np.float32(1.0)
    for y in prange(h):
        for x in range(w):
            yy = sy[y, x]
            xx = sx[y, x]
            if yy < lo:
                yy = lo
            elif yy > hi_y:
                yy = hi_y
            if xx < lo:
                xx = lo
            elif xx > hi_x:
                xx = hi_x
            y0 = int(yy)
            x0 = int(xx)
            y1 = y0 + 1 if y0 + 1 < h else h - 1
            x1 = x0 + 1 if x0 + 1 < w else w - 1
            fy = np.float32(yy - y0)
            fx = np.float32(xx - x0)
            for c in range(channels):
                out[y, x, c] = np.float32(
                    f[y0, x0, c] * (one - fy) * (one - fx)
                    + f[y0, x1, c] * (one - fy) * fx
                    + f[y1, x0, c] * fy * (one - fx)
                    + f[y1, x1, c] * fy * fx)
    return out


def _remap_numpy(arr, oy, ox):
    """Bilinear RGB remap at (y+oy, x+ox), edge-clamped, numpy reference.

    Accumulates in float64 like the original implementation; the kernel
    reproduces it bit-for-bit (see tests/test_accelerate.py).
    """
    h, w = int(arr.shape[0]), int(arr.shape[1])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    sy = np.clip(yy + oy.astype(np.float32), 0.0, float(h) - 1.001)
    sx = np.clip(xx + ox.astype(np.float32), 0.0, float(w) - 1.001)
    y0 = sy.astype(np.int32)
    x0 = sx.astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    fy = (sy - y0)[..., None]
    fx = (sx - x0)[..., None]
    f = arr.astype(np.float32)
    out = (f[y0, x0] * (1.0 - fy) * (1.0 - fx) + f[y0, x1] * (1.0 - fy) * fx
           + f[y1, x0] * fy * (1.0 - fx) + f[y1, x1] * fy * fx)
    return np.ascontiguousarray(np.clip(out, 0, 255).astype(np.uint8))


def _remap_kernel(arr, oy, ox):
    """njit body of ``_remap_numpy``: fused gather + blend, float64 accum."""
    h = arr.shape[0]
    w = arr.shape[1]
    out = np.empty((h, w, 3), dtype=np.uint8)
    hi_y = np.float32(h - 1.001)
    hi_x = np.float32(w - 1.001)
    lo = np.float32(0.0)
    for y in prange(h):
        for x in range(w):
            yy = np.float32(y + oy[y, x])
            xx = np.float32(x + ox[y, x])
            if yy < lo:
                yy = lo
            elif yy > hi_y:
                yy = hi_y
            if xx < lo:
                xx = lo
            elif xx > hi_x:
                xx = hi_x
            y0 = int(yy)
            x0 = int(xx)
            y1 = y0 + 1 if y0 + 1 < h else h - 1
            x1 = x0 + 1 if x0 + 1 < w else w - 1
            fy = np.float64(yy - y0)
            fx = np.float64(xx - x0)
            for c in range(3):
                v = np.float64(
                    np.float64(arr[y0, x0, c]) * (1.0 - fy) * (1.0 - fx)
                    + np.float64(arr[y0, x1, c]) * (1.0 - fy) * fx
                    + np.float64(arr[y1, x0, c]) * fy * (1.0 - fx)
                    + np.float64(arr[y1, x1, c]) * fy * fx)
                if v < 0.0:
                    v = 0.0
                elif v > 255.0:
                    v = 255.0
                out[y, x, c] = v
    return out


def _bilinear_window(i_in: int, i_out: int):
    """Pillow mode-F bilinear windows: (first tap, normalized weights) per dst.

    Triangle kernel with support widened by the downscale factor, weights
    from `(x + 0.5 - center) * (1/fs)` (reciprocal multiply, not division —
    that is what Pillow's float path does, and it matters at 1 ulp).
    """
    scale = i_in / i_out
    fs = scale if scale > 1.0 else 1.0
    recip = 1.0 / fs
    rows = []
    for dst in range(i_out):
        center = (dst + 0.5) * scale
        xmin = int(center - fs + 0.5)
        if xmin < 0:
            xmin = 0
        xmax = int(center + fs + 0.5)
        if xmax > i_in:
            xmax = i_in
        ws = []
        ww = 0.0
        for x in range(xmin, xmax):
            t = (x + 0.5 - center) * recip
            if t < 0:
                t = -t
            w = 1.0 - t
            if w < 0.0:
                w = 0.0
            ws.append(w)
            ww += w
        if ww != 0.0:
            ws = [w / ww for w in ws]
        rows.append((xmin, ws))
    return rows


def _resize_h_numpy(f, ow: int):
    """Horizontal bilinear pass (numpy reference of ``_resize_h_kernel``)."""
    ih, iw = f.shape
    out = np.empty((ih, ow), dtype=np.float32)
    for j, (xmin, ws) in enumerate(_bilinear_window(iw, ow)):
        acc = np.zeros(ih, dtype=np.float64)
        for k, w in enumerate(ws):
            acc += f[:, xmin + k].astype(np.float64) * np.float64(w)
        out[:, j] = acc.astype(np.float32)
    return out


def _resize_v_numpy(f, oh: int):
    """Vertical bilinear pass (numpy reference of ``_resize_v_kernel``)."""
    ih, iw = f.shape
    out = np.empty((oh, iw), dtype=np.float32)
    for i, (ymin, ws) in enumerate(_bilinear_window(ih, oh)):
        acc = np.zeros(iw, dtype=np.float64)
        for k, w in enumerate(ws):
            acc += f[ymin + k, :].astype(np.float64) * np.float64(w)
        out[i, :] = acc.astype(np.float32)
    return out


def _resize_h_kernel(f, ow: int):
    """njit body of ``_resize_h_numpy`` (float64 accumulation, no fastmath)."""
    ih = f.shape[0]
    iw = f.shape[1]
    out = np.empty((ih, ow), dtype=np.float32)
    scale = iw / ow
    fs = scale if scale > 1.0 else 1.0
    recip = 1.0 / fs
    for j in prange(ow):
        center = (j + 0.5) * scale
        xmin = int(center - fs + 0.5)
        if xmin < 0:
            xmin = 0
        xmax = int(center + fs + 0.5)
        if xmax > iw:
            xmax = iw
        ww = 0.0
        for x in range(xmin, xmax):
            t = (x + 0.5 - center) * recip
            if t < 0:
                t = -t
            w = 1.0 - t
            if w < 0.0:
                w = 0.0
            ww += w
        for i in range(ih):
            acc = 0.0
            for x in range(xmin, xmax):
                t = (x + 0.5 - center) * recip
                if t < 0:
                    t = -t
                w = 1.0 - t
                if w < 0.0:
                    w = 0.0
                if ww != 0.0:
                    w = w / ww
                acc += np.float64(f[i, x]) * w
            out[i, j] = np.float32(acc)
    return out


def _resize_v_kernel(f, oh: int):
    """njit body of ``_resize_v_numpy`` (float64 accumulation, no fastmath)."""
    ih = f.shape[0]
    iw = f.shape[1]
    out = np.empty((oh, iw), dtype=np.float32)
    scale = ih / oh
    fs = scale if scale > 1.0 else 1.0
    recip = 1.0 / fs
    for i in prange(oh):
        center = (i + 0.5) * scale
        ymin = int(center - fs + 0.5)
        if ymin < 0:
            ymin = 0
        ymax = int(center + fs + 0.5)
        if ymax > ih:
            ymax = ih
        ww = 0.0
        for y in range(ymin, ymax):
            t = (y + 0.5 - center) * recip
            if t < 0:
                t = -t
            w = 1.0 - t
            if w < 0.0:
                w = 0.0
            ww += w
        for j in range(iw):
            acc = 0.0
            for y in range(ymin, ymax):
                t = (y + 0.5 - center) * recip
                if t < 0:
                    t = -t
                w = 1.0 - t
                if w < 0.0:
                    w = 0.0
                if ww != 0.0:
                    w = w / ww
                acc += np.float64(f[y, j]) * w
            out[i, j] = np.float32(acc)
    return out


def _blend_ink_numpy(base, alpha, ink_rgb):
    """Ink pigment over the photo, numpy reference (uint8 out).

    ``base * (1 - alpha * (1 - ink_rgb))``, clipped to 0..255 and truncated.
    The kernel below reproduces this float32 arithmetic bit-for-bit.
    """
    blended = base.astype(np.float32) * (1.0 - alpha[..., None] * (1.0 - ink_rgb))
    return np.ascontiguousarray(np.clip(blended, 0.0, 255.0).astype(np.uint8))


def _blend_ink_kernel(base, alpha, ink_rgb):
    """njit body of ``_blend_ink_numpy``: one pass, no full-frame temps."""
    h = base.shape[0]
    w = base.shape[1]
    out = np.empty((h, w, 3), dtype=np.uint8)
    one = np.float32(1.0)
    for y in prange(h):
        for x in range(w):
            a = alpha[y, x]
            for c in range(3):
                t = one - np.float32(a * (one - ink_rgb[y, x, c]))
                v = np.float32(np.float32(base[y, x, c]) * t)
                if v < 0.0:
                    v = 0.0
                elif v > 255.0:
                    v = 255.0
                out[y, x, c] = v
    return out


def _nearest_palette_numpy(lum_or_rgb, palette):
    """Map each pixel to the closest color (euclidean RGB), numpy reference.

    In 50k px chunks: the previous version materialized an (N,P,3) float32
    at once -> 3000x3000 with 4 colors = ~1GB and OOM. The kernel below
    keeps that memory bound while matching the arithmetic bit-for-bit.
    """
    pal = np.asarray(palette, dtype=np.float32)  # (P, 3)
    flat = lum_or_rgb.reshape(-1, 3).astype(np.float32)
    out = np.empty_like(flat, dtype=np.uint8)
    chunk = 50_000
    for i in range(0, flat.shape[0], chunk):
        block = flat[i:i + chunk]
        diff = block[:, None, :] - pal[None, :, :]
        idx = np.argmin(np.einsum("cpd,cpd->cp", diff, diff), axis=1)
        out[i:i + chunk] = pal[idx]
    return out.reshape(lum_or_rgb.shape).astype(np.uint8)


def _nearest_palette_kernel(flat, pal):
    """njit body of ``_nearest_palette_numpy``: per-pixel nearest color.

    float32 squared distance accumulated in channel order (same as the
    einsum), first index wins ties (same as argmin).
    """
    n = flat.shape[0]
    npal = pal.shape[0]
    out = np.empty((n, 3), dtype=np.uint8)
    for i in prange(n):
        best = np.float64(1e300)
        best_i = 0
        for p in range(npal):
            s = np.float32(0.0)
            for c in range(3):
                d = np.float32(flat[i, c] - pal[p, c])
                s = np.float32(s + np.float32(d * d))
            if s < best:
                best = np.float64(s)
                best_i = p
        for c in range(3):
            out[i, c] = pal[best_i, c]
    return out


def _project_numpy(u, v, wall, n):
    """Jacobi pressure projection, numpy reference (liquid_ink.project).

    Divergence-free velocity with Neumann walls: wall cells and the
    outer border read p_neighbor = p_center, and velocity is zeroed
    inside walls before and after the solve. The kernel below
    reproduces this arithmetic bit-for-bit (left-to-right float32 sum).
    """
    uu = np.asarray(u, dtype=np.float32).copy()
    vv = np.asarray(v, dtype=np.float32).copy()
    wall = np.asarray(wall, dtype=bool)
    uu[wall] = 0.0
    vv[wall] = 0.0
    up = np.pad(uu, 1, mode="edge")
    vp = np.pad(vv, 1, mode="edge")
    div = ((up[1:-1, 2:] - up[1:-1, :-2]) + (vp[2:, 1:-1] - vp[:-2, 1:-1])) * 0.5
    div = div.astype(np.float32)
    div[wall] = 0.0
    p = np.zeros(uu.shape, dtype=np.float32)
    wm = np.pad(wall, 1, mode="constant", constant_values=True)
    wL = wm[1:-1, :-2]
    wR = wm[1:-1, 2:]
    wU = wm[:-2, 1:-1]
    wD = wm[2:, 1:-1]
    for _ in range(n):
        pp = np.pad(p, 1, mode="edge")
        pL = np.where(wL, p, pp[1:-1, :-2])
        pR = np.where(wR, p, pp[1:-1, 2:])
        pU = np.where(wU, p, pp[:-2, 1:-1])
        pD = np.where(wD, p, pp[2:, 1:-1])
        p = ((pL + pR + pU + pD - div) * 0.25).astype(np.float32)
    pp = np.pad(p, 1, mode="edge")
    pL = np.where(wL, p, pp[1:-1, :-2])
    pR = np.where(wR, p, pp[1:-1, 2:])
    pU = np.where(wU, p, pp[:-2, 1:-1])
    pD = np.where(wD, p, pp[2:, 1:-1])
    uu = (uu - (pR - pL) * 0.5).astype(np.float32)
    vv = (vv - (pD - pU) * 0.5).astype(np.float32)
    uu[wall] = 0.0
    vv[wall] = 0.0
    return uu, vv


def _project_kernel(uu, vv, wall, n):
    """njit body of ``_project_numpy``: Jacobi sweeps, double-buffered.

    Each sweep reads only the previous pressure field and writes
    disjoint rows (``parallel`` over rows); iterations stay sequential,
    so the result is deterministic. Every operation is rounded to
    float32 in the same left-to-right order as the numpy reference:
    ``(((pL+pR)+pU)+pD-div)*0.25``. NO fastmath (reassociation would
    change bits). ``uu``/``vv`` are wrapper-owned copies and are
    zeroed in walls in place before the solve, as the reference does.
    """
    h = uu.shape[0]
    w = uu.shape[1]
    half = np.float32(0.5)
    quarter = np.float32(0.25)
    for y in range(h):
        for x in range(w):
            if wall[y, x]:
                uu[y, x] = np.float32(0.0)
                vv[y, x] = np.float32(0.0)
    div = np.empty((h, w), dtype=np.float32)
    for y in prange(h):
        for x in range(w):
            uL = uu[y, x - 1] if x > 0 else uu[y, x]
            uR = uu[y, x + 1] if x < w - 1 else uu[y, x]
            vU = vv[y - 1, x] if y > 0 else vv[y, x]
            vD = vv[y + 1, x] if y < h - 1 else vv[y, x]
            du = np.float32(uR - uL)
            dv = np.float32(vD - vU)
            d = np.float32(np.float32(du + dv) * half) if not wall[y, x] \
                else np.float32(0.0)
            div[y, x] = d
    p = np.zeros((h, w), dtype=np.float32)
    p_next = np.empty((h, w), dtype=np.float32)
    for _ in range(n):
        for y in prange(h):
            for x in range(w):
                pc = p[y, x]
                pL = pc if (x == 0 or wall[y, x - 1]) else p[y, x - 1]
                pR = pc if (x == w - 1 or wall[y, x + 1]) else p[y, x + 1]
                pU = pc if (y == 0 or wall[y - 1, x]) else p[y - 1, x]
                pD = pc if (y == h - 1 or wall[y + 1, x]) else p[y + 1, x]
                s = np.float32(pL + pR)
                s = np.float32(s + pU)
                s = np.float32(s + pD)
                s = np.float32(s - div[y, x])
                p_next[y, x] = np.float32(s * quarter)
        tmp = p
        p = p_next
        p_next = tmp
    out_u = np.empty((h, w), dtype=np.float32)
    out_v = np.empty((h, w), dtype=np.float32)
    for y in prange(h):
        for x in range(w):
            pc = p[y, x]
            pL = pc if (x == 0 or wall[y, x - 1]) else p[y, x - 1]
            pR = pc if (x == w - 1 or wall[y, x + 1]) else p[y, x + 1]
            pU = pc if (y == 0 or wall[y - 1, x]) else p[y - 1, x]
            pD = pc if (y == h - 1 or wall[y + 1, x]) else p[y + 1, x]
            if wall[y, x]:
                out_u[y, x] = np.float32(0.0)
                out_v[y, x] = np.float32(0.0)
            else:
                out_u[y, x] = np.float32(
                    uu[y, x] - np.float32(np.float32(pR - pL) * half))
                out_v[y, x] = np.float32(
                    vv[y, x] - np.float32(np.float32(pD - pU) * half))
    return out_u, out_v


_IMPLS = {"ed": _ed_core_impl, "hue": _hue_impl, "blend": _blend_ink_kernel,
          "palette": _nearest_palette_kernel,
          "sample": _sample_kernel, "remap": _remap_kernel,
          "project": _project_kernel,
          "resize_h": _resize_h_kernel, "resize_v": _resize_v_kernel}
_NUMPY_IMPLS = {"blend": _blend_ink_numpy, "palette": _nearest_palette_numpy,
                "sample": _sample_numpy, "remap": _remap_numpy,
                "project": _project_numpy,
                "resize_h": _resize_h_numpy, "resize_v": _resize_v_numpy}

# Empty-palette sentinel selecting the B&W threshold path in _ed_core_impl.
# Single njit signature needs a 2D float32 pal on every call (numba cannot
# type an Optional/None branch), so ed_bw passes this instead of None.
_EMPTY_PAL = np.empty((0, 3), dtype=np.float32)


def _dispatch(name: str, args: tuple, *, parallel: bool = False):
    """njit-compiled impl (cached, first render) or numpy/pure fallback."""
    if not has_numba():
        return _NUMPY_IMPLS.get(name, _IMPLS[name])(*args)
    node = (name, True) if parallel else name
    fn = _compiled.get(node)
    if fn is None:
        with _lock:
            fn = _compiled.get(node)
            if fn is None:
                global prange

                from numba import njit, prange as _prange

                prange = _prange
                fn = njit(_IMPLS[name], cache=True, nogil=True,
                          parallel=bool(parallel))
                _compiled[node] = fn
    return fn(*args)


def ed_bw(lum, dys, dxs, wts, threshold, serp=0, varc=0, ign_amp=0.0):
    """B&W diffusion entry point (numba when present, else pure python)."""
    lum = np.ascontiguousarray(lum, dtype=np.float32)
    h, w = lum.shape
    out = _dispatch("ed", (lum.reshape((h, w, 1)), _EMPTY_PAL, dys, dxs, wts,
                           float(threshold), int(serp), int(varc), float(ign_amp)))
    return out.reshape((h, w))


def ed_color(arr, pal, dys, dxs, wts, serp=0, varc=0, ign_amp=0.0):
    """Palette diffusion entry point (numba when present, else pure python)."""
    arr = np.ascontiguousarray(arr, dtype=np.float32)
    pal = np.ascontiguousarray(pal, dtype=np.float32)
    return _dispatch("ed", (arr, pal, dys, dxs, wts, 0.0,
                            int(serp), int(varc), float(ign_amp)))


def coeffs_to_arrays(coeffs: list[tuple[int, int, float]]):
    """Convert [(dy,dx,w),...] tables to numpy arrays for njit."""
    dys = np.array([c[0] for c in coeffs], dtype=np.int64)
    dxs = np.array([c[1] for c in coeffs], dtype=np.int64)
    wts = np.array([c[2] for c in coeffs], dtype=np.float64)
    return dys, dxs, wts


def hue(src, shift):
    """Hue kernel entry point (numba when present, else pure python)."""
    return _dispatch("hue", (src, float(shift)))


def bilinear_sample(field, sy, sx):
    """Bilinear sample of ``field`` at float32 coords (edge-clamped).

    Same pixels as the numpy reference (bit-identical, goldens pinned):
    the njit kernel only removes the temporary gathers. Non-float32
    inputs (or broadcast/odd shapes) take the numpy path unchanged.
    """
    f = np.asarray(field)
    sy = np.asarray(sy)
    sx = np.asarray(sx)
    grid = f.ndim in (2, 3) and sy.ndim == 2 and sx.ndim == 2
    if (not grid or sy.shape != sx.shape or sy.shape != f.shape[:2]
            or f.dtype != np.float32 or sy.dtype != np.float32
            or sx.dtype != np.float32
            or f.shape[0] < 2 or f.shape[1] < 2):
        return _sample_numpy(f, sy, sx)
    squeeze = f.ndim == 2
    if squeeze:
        f = f[..., None]
    out = _dispatch("sample", (np.ascontiguousarray(f),
                               np.ascontiguousarray(sy),
                               np.ascontiguousarray(sx)), parallel=True)
    return np.ascontiguousarray(out[..., 0]) if squeeze else out


def remap_rgb(arr, oy, ox):
    """Bilinear RGB remap at (y+oy, x+ox), edge-clamped, uint8 out.

    Same pixels as ``liquid_fields.remap_bilinear`` (bit-identical,
    float64 accumulation); deforms a full frame in one pass instead of
    allocating four gathered float arrays plus the coordinate grids.
    """
    a = np.ascontiguousarray(arr, dtype=np.float32)
    oy = np.ascontiguousarray(oy, dtype=np.float32)
    ox = np.ascontiguousarray(ox, dtype=np.float32)
    if (a.ndim != 3 or a.shape[2] != 3 or oy.shape != a.shape[:2]
            or ox.shape != oy.shape or a.shape[0] < 2 or a.shape[1] < 2):
        return _remap_numpy(arr, oy, ox)
    return _dispatch("remap", (a, oy, ox), parallel=True)


def nearest_palette(lum_or_rgb, palette):
    """Nearest palette color per pixel, uint8 (bit-identical to numpy).

    One pass over the pixels: no (N, P, 3) temporary and no 50k chunk
    loop, so canvas-size frames stop paying the per-chunk numpy overhead.
    """
    arr = np.asarray(lum_or_rgb)
    pal = np.asarray(palette, dtype=np.float32)
    if (arr.ndim != 3 or arr.shape[2] != 3 or pal.ndim != 2
            or pal.shape[1] != 3 or pal.shape[0] == 0):
        return _nearest_palette_numpy(arr, palette)
    flat = np.ascontiguousarray(arr.reshape(-1, 3), dtype=np.float32)
    out = _dispatch("palette", (flat, np.ascontiguousarray(pal)), parallel=True)
    return out.reshape(arr.shape)


def blend_ink(base, alpha, ink_rgb):
    """Ink pigment over the photo, uint8 out (bit-identical to numpy).

    Fuses the four full-frame temporaries of ``base*(1-alpha*(1-ink))``
    into one pass; used by ``liquid_ink`` at canvas size.
    """
    b = np.ascontiguousarray(base, dtype=np.uint8)
    a = np.ascontiguousarray(alpha, dtype=np.float32)
    ink = np.ascontiguousarray(ink_rgb, dtype=np.float32)
    if (b.ndim != 3 or b.shape[2] != 3 or a.shape != b.shape[:2]
            or ink.shape != b.shape):
        return _blend_ink_numpy(base, alpha, ink_rgb)
    return _dispatch("blend", (b, a, ink), parallel=True)


def jacobi_project(u, v, wall, n):
    """Jacobi pressure projection (numba when present, else numpy).

    Bit-identical to the numpy reference either way (liquid ink
    goldens are pinned): the kernel only removes the per-iteration
    padded temporaries. Degenerate shapes (<2 in a dimension, shape
    mismatch) stay on the numpy path. Inputs are never mutated.
    """
    uu = np.ascontiguousarray(u, dtype=np.float32).copy()
    vv = np.ascontiguousarray(v, dtype=np.float32).copy()
    wll = np.ascontiguousarray(wall, dtype=bool)
    iters = int(n)
    if (uu.ndim != 2 or vv.shape != uu.shape or wll.shape != uu.shape
            or uu.shape[0] < 2 or uu.shape[1] < 2):
        return _project_numpy(uu, vv, wll, iters)
    return _dispatch("project", (uu, vv, wll, iters), parallel=True)


def resize_float_bilinear(field, w: int, h: int):
    """Bilinear-resize a 2D float field to ``(h, w)``, bit-identical to PIL.

    Replicates Pillow's mode-F separable resize (float64 accumulation,
    float32 between passes; vertical-first only when the width strictly
    upscales while the height strictly downscales), so Ink goldens are
    untouched. 2-4x faster than the PIL call on the velocity->dye resize.
    """
    f = np.ascontiguousarray(field, dtype=np.float32)
    ih, iw = f.shape
    ow, oh = int(w), int(h)
    if has_numba():
        if ow > iw and oh < ih:
            tmp = _dispatch("resize_v", (f, oh), parallel=True)
            return _dispatch("resize_h", (tmp, ow), parallel=True)
        tmp = _dispatch("resize_h", (f, ow), parallel=True)
        return _dispatch("resize_v", (tmp, oh), parallel=True)
    if ow > iw and oh < ih:
        return _resize_h_numpy(_resize_v_numpy(f, oh), ow)
    return _resize_v_numpy(_resize_h_numpy(f, ow), oh)


_warmup_started: bool = False


def warmup() -> None:
    """Pre-compile the njit kernels on dummy 32px data. Silent, never raises."""
    try:
        if not has_numba():
            return None
        dys, dxs, wts = coeffs_to_arrays([(1, 0, 0.5)])
        lum = np.full((32, 32), 128.0, dtype=np.float32)
        ed_bw(lum.copy(), dys, dxs, wts, 128.0)
        arr = np.full((32, 32, 3), 128.0, dtype=np.float32)
        pal = np.array([[0.0, 0.0, 0.0], [255.0, 255.0, 255.0]], dtype=np.float32)
        ed_color(arr.copy(), pal, dys, dxs, wts)
        src = np.full((32, 32, 3), 128, dtype=np.uint8)
        hue(src, 0.1)
        # LIQUID ink: same specializations the render path uses (float32
        # field+coords, uint8 RGB), so the first animation frame doesn't
        # pay the compile cost.
        fld = np.full((32, 32, 4), 0.5, dtype=np.float32)
        gy, gx = np.mgrid[0:32, 0:32].astype(np.float32)
        bilinear_sample(fld, gy, gx)
        remap_rgb(src, gy * 0.5, gx * 0.5)
        blend_ink(src, gy, np.full((32, 32, 3), 0.25, dtype=np.float32))
        nearest_palette(src, pal)
        jacobi_project(gy * 0.25, gx * 0.25,
                       np.zeros((32, 32), dtype=bool), 2)
        resize_float_bilinear(np.full((16, 16), 0.5, dtype=np.float32), 32, 32)
    except Exception:  # noqa: BLE001
        pass
    return None


def start_warmup_thread():
    """Launch `warmup()` once in a daemon thread. Returns the thread or None."""
    global _warmup_started
    try:
        with _lock:
            if _warmup_started:
                return None
            _warmup_started = True
        t = threading.Thread(target=warmup, daemon=True)
        t.start()
        return t
    except Exception:  # noqa: BLE001
        return None


__all__ = ["bilinear_sample", "blend_ink", "coeffs_to_arrays", "ed_bw", "ed_color",
           "ensure_numba_cache_dir", "has_numba", "hue", "jacobi_project",
           "nearest_palette", "remap_rgb", "resize_float_bilinear",
           "start_warmup_thread", "warmup"]


def ensure_numba_cache_dir(data_dir: Path | str | None = None) -> Path:
    """Point numba's disk cache at the writable app data dir. Never raises, never imports numba.

    When NUMBA_CACHE_DIR is already set (non-empty) it wins untouched. Otherwise the
    ``numba_cache`` folder is created under ``data_dir`` (or ``get_data_dir()``) and
    exported via the env var so the first ``njit`` compilation reuses it. On mkdir
    failure the intended path is returned and the env is left intact.
    """
    existing = os.environ.get("NUMBA_CACHE_DIR", "").strip()
    if existing:
        return Path(existing)
    if data_dir is None:
        from app.paths import get_data_dir

        base = get_data_dir()
    else:
        base = Path(data_dir)
    target = base / "numba_cache"
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        return target
    os.environ["NUMBA_CACHE_DIR"] = str(target)
    return target
