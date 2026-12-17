"""H5: njit bilinear resize for Ink `_resize_float`, bit-identical to PIL.

Pillow mode-F bilinear: separable triangle kernel, widened support on
downscale, float64 accumulation, float32 between passes, reciprocal
(`* (1/fs)`) weight argument, and a vertical-first order only when the
width strictly upscales while the height strictly downscales. The kernel
replicates that arithmetic exactly; Lanczos paths stay on PIL.
"""

import numpy as np
import pytest
from PIL import Image

from app import accelerate


def _pil(f, w, h):
    img = Image.fromarray(np.asarray(f, dtype=np.float32), mode="F")
    return np.asarray(img.resize((w, h), Image.BILINEAR), dtype=np.float32)


@pytest.mark.parametrize("ih,iw,oh,ow", [
    (128, 128, 512, 512),      # Ink velocity -> dye (hot path)
    (96, 96, 256, 256),        # draft-tier grids
    (512, 512, 427, 640),      # width up / height down: vertical-first
    (512, 512, 640, 427),      # width down / height up
    (100, 100, 50, 50),        # both down (widened support)
    (37, 53, 128, 128),
    (19, 17, 23, 29),
    (1, 1, 5, 5),
    (5, 5, 1, 1),
])
def test_resize_bilinear_bit_exact_vs_pil(ih, iw, oh, ow):
    rng = np.random.default_rng(ih * 1000 + iw)
    f = (rng.standard_normal((ih, iw)) * 10).astype(np.float32)
    got = accelerate.resize_float_bilinear(f, ow, oh)
    want = _pil(f, ow, oh)
    assert got.shape == want.shape and got.dtype == np.float32
    assert np.array_equal(got, want)


def test_resize_bilinear_numpy_fallback_exact(monkeypatch):
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    rng = np.random.default_rng(4)
    f = (rng.standard_normal((128, 128)) * 10).astype(np.float32)
    got = accelerate.resize_float_bilinear(f, 512, 512)
    assert np.array_equal(got, _pil(f, 512, 512))


def test_liquid_ink_bytes_same_kernel_vs_fallback(monkeypatch):
    from app.liquid_ink import _reset_state_cache, liquid_ink

    rng = np.random.default_rng(2)
    arr = rng.integers(0, 256, (96, 96, 3)).astype(np.uint8)
    src = Image.fromarray(arr)
    _reset_state_cache()
    kern = liquid_ink(src.copy(), 1.0, progress=None, seed=7).tobytes()
    monkeypatch.setattr(accelerate, "_NUMBA", False)
    _reset_state_cache()
    fb = liquid_ink(src.copy(), 1.0, progress=None, seed=7).tobytes()
    assert kern == fb
