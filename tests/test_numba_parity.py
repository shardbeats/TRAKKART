"""Numba parity oracle: in-process backend check (Task 15).

Every error-diffusion kernel must render byte-identical pixels whether it
runs through the numba path (``backend="auto"``) or the pure-numpy
fallback (``backend="numpy"``). Ordered screens and hilbert have no numba
path, so they pin determinism instead (same bytes twice).

A divergence here is a BLOCKED finding: record the engine, do not bless
around it.
"""

from PIL import Image

from app.dither import apply_method, error_diffusion
from app.kernels import ED_METHODS, run_kernel
from app.palettes import PALETTES

INK3 = [(0, 0, 0), (128, 128, 128), (255, 255, 255)]
ORDERED_SAMPLE = ("bayer8", "hilbert")


def _img(size=64, canvas=None):
    w, h = canvas if canvas else (size, size)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = int(x / (w - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def _render(method, backend):
    out = []
    if method in ED_METHODS:
        std, big = _img(), _img(canvas=(97, 61))
        for palette in (None, PALETTES["SLIME"]):
            for serpentine in (False, True):
                out.append(run_kernel(
                    std, method, palette, 128.0,
                    backend=backend, serpentine=serpentine,
                ).tobytes())
        out.append(run_kernel(std, method, INK3, 128.0, backend=backend).tobytes())
        out.append(error_diffusion(
            std, kernel=method, palette=PALETTES["SLIME"],
            pixel_size=2, backend=backend).tobytes())
        out.append(error_diffusion(
            big, kernel=method, palette=PALETTES["SLIME"],
            backend=backend).tobytes())
        return out
    for palette in (None, PALETTES["SLIME"]):
        out.append(apply_method(
            _img(), method=method, palette=palette,
        ).tobytes())
    return out


def test_backends_agree_on_matrix():
    for method in ED_METHODS + ORDERED_SAMPLE:
        assert _render(method, backend="auto") == _render(method, backend="numpy"), method
