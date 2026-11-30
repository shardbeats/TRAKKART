"""LIQUID mix: frozen Water+Oil two-phase relief (v2.17).

Pure numpy, no app.* imports. No color ops: the oil reads as relief
and meniscus over the caller's own pixels (palette owns the color).
"""

from __future__ import annotations

import numpy as np

from app.liquid_mix import WATER_OIL, liquid_mix


def _img(h=48, w=48, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def _recipe(**over):
    d = dict(WATER_OIL)
    d.update(over)
    amount = d.pop("amount")
    return amount, d


def test_mix_zero_is_identity():
    arr = _img()
    amount, kw = _recipe(amount=0.0)
    assert liquid_mix(arr, amount, progress=None, seed=21, **kw).tobytes() == arr.tobytes()


def test_mix_deterministic():
    arr = _img()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_mix_seed_varies():
    arr = _img()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=None, seed=22, **kw)
    assert a.tobytes() != b.tobytes()


def test_mix_loop():
    arr = _img()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=0.0, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=1.0, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_mix_none_is_peak():
    arr = _img()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=0.25, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_mix_no_tint():
    gray = np.full((48, 48, 3), 128, dtype=np.uint8)
    amount, kw = _recipe()
    out = liquid_mix(gray, amount, progress=None, seed=21, **kw)
    assert (out[..., 0] == out[..., 1]).all() and (out[..., 1] == out[..., 2]).all()


def test_mix_extremes_no_crash():
    arr = _img()
    for blobs, thresh, edge in ((1, 0.0, 0.0), (1, 1.0, 1.0), (24, 0.0, 1.0), (24, 1.0, 0.0)):
        out = liquid_mix(arr, 0.7, blobs, thresh, edge, 21, 0.3)
        assert out.shape == arr.shape and out.dtype == np.uint8
        assert not bool(np.isnan(out.astype(float)).any())


def test_mix_changes_image_when_on():
    arr = _img()
    amount, kw = _recipe()
    out = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert out.tobytes() != arr.tobytes()
