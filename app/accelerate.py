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
_compiled: dict[str, object] = {}
_lock = threading.Lock()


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


_IMPLS = {"ed": _ed_core_impl, "hue": _hue_impl}

# Empty-palette sentinel selecting the B&W threshold path in _ed_core_impl.
# Single njit signature needs a 2D float32 pal on every call (numba cannot
# type an Optional/None branch), so ed_bw passes this instead of None.
_EMPTY_PAL = np.empty((0, 3), dtype=np.float32)


def _dispatch(name: str, args: tuple):
    """njit-compiled impl (cached, first ED render) or pure python fallback."""
    if not has_numba():
        return _IMPLS[name](*args)
    fn = _compiled.get(name)
    if fn is None:
        with _lock:
            fn = _compiled.get(name)
            if fn is None:
                from numba import njit

                fn = njit(_IMPLS[name], cache=True, nogil=True)
                _compiled[name] = fn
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


__all__ = ["coeffs_to_arrays", "ed_bw", "ed_color", "ensure_numba_cache_dir", "has_numba", "hue",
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
