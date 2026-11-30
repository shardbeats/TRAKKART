"""LIQUID goo: metaball luminance field (E2). Pure numpy, no app.* imports."""

from __future__ import annotations

import numpy as np

from app import liquid_goo as _lg
from app.liquid_goo import liquid_goo


def _img(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_goo_zero_is_identity():
    arr = _img()
    assert liquid_goo(arr, 0.0, 6, 0.5, 99, None).tobytes() == arr.tobytes()


def test_goo_deterministic():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    assert a.tobytes() == b.tobytes()


def test_goo_seed_varies():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 100, None)
    assert a.tobytes() != b.tobytes()


def test_goo_loop():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, 0.0)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, 1.0)
    assert a.tobytes() == b.tobytes()


def test_goo_none_is_peak():
    arr = _img()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, 0.25)
    assert a.tobytes() == b.tobytes()


def test_goo_extremes_no_crash():
    arr = _img()
    for blobs, thresh in ((1, 0.0), (1, 1.0), (24, 0.0), (24, 1.0)):
        out = liquid_goo(arr, 1.0, blobs, thresh, 99, 0.3)
        assert out.shape == arr.shape and out.dtype == np.uint8
        assert not bool(np.isnan(out.astype(float)).any())
