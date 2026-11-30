"""LIQUID caustic: traveling-sine filaments (E3). Pure numpy, no app.* imports."""

from __future__ import annotations

import numpy as np

from app import liquid_caustic as _lc
from app.liquid_caustic import liquid_caustic


def _img(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_caustic_zero_is_identity():
    arr = _img()
    assert liquid_caustic(arr, 0.0, 2.0, 77, None).tobytes() == arr.tobytes()


def test_caustic_deterministic():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 77, None)
    assert a.tobytes() == b.tobytes()


def test_caustic_seed_varies():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 78, None)
    assert a.tobytes() != b.tobytes()


def test_caustic_loop():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, 0.0)
    b = liquid_caustic(arr, 0.6, 2.0, 77, 1.0)
    assert a.tobytes() == b.tobytes()


def test_caustic_none_is_peak():
    arr = _img()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 77, 0.25)
    assert a.tobytes() == b.tobytes()


def test_caustic_flat_no_blowout():
    arr = np.full((32, 32, 3), 128, dtype=np.uint8)
    out = liquid_caustic(arr, 1.0, 2.0, 77, None)
    assert out.shape == arr.shape and out.dtype == np.uint8
    assert abs(float(out.mean()) - 128.0) < 2.0
    assert int(out.min()) >= 0 and int(out.max()) <= 255
