"""LIQUID lava: convection blobs (E4, lamp-style rise/fall/merge)."""

from __future__ import annotations

import numpy as np

from app.liquid_lava import liquid_lava


def _img(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_lava_zero_is_identity():
    arr = _img()
    assert liquid_lava(arr, 0.0, 99, None).tobytes() == arr.tobytes()
    assert liquid_lava(arr, 0.0, 99, 0.3).tobytes() == arr.tobytes()


def test_lava_deterministic():
    arr = _img()
    a = liquid_lava(arr, 0.8, 99, None)
    b = liquid_lava(arr, 0.8, 99, None)
    assert a.tobytes() == b.tobytes()


def test_lava_seed_varies():
    arr = _img()
    a = liquid_lava(arr, 0.8, 99, None)
    b = liquid_lava(arr, 0.8, 100, None)
    assert a.tobytes() != b.tobytes()


def test_lava_loop():
    arr = _img()
    a = liquid_lava(arr, 0.8, 99, 0.0)
    b = liquid_lava(arr, 0.8, 99, 1.0)
    assert a.tobytes() == b.tobytes()


def test_lava_none_is_peak():
    arr = _img()
    a = liquid_lava(arr, 0.8, 99, None)
    b = liquid_lava(arr, 0.8, 99, 0.25)
    assert a.tobytes() == b.tobytes()


def test_lava_heat_bottom():
    arr = np.full((48, 48, 3), 128, dtype=np.uint8)
    out = liquid_lava(arr, 0.8, 21, None).astype(np.int32) - 128
    assert out[32:].mean() > out[:16].mean()


def test_lava_offscreen_safe():
    arr = _img()
    for f in (0.0, 0.25, 0.5, 0.75):
        out = liquid_lava(arr, 0.8, 99, f)
        assert out.shape == arr.shape and out.dtype == np.uint8


def test_lava_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_lava=0.8, lava_seed=41, lava_random=True)
    assert Preset.from_dict(p.to_dict()).pre_lava == 0.8
    assert preset_from_metadata({"params": p.meta()}).lava_seed == 41
    assert Preset.from_dict({"name": "o", "method": "bayer4"}).pre_lava == 0.0
