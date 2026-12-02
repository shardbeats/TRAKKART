"""Tests hue njit kernel: byte-identical to numpy, fallback without numba."""


def test_hue_njit_byte_identical():
    import numpy as _np
    from PIL import Image
    from app.fx import apply_hue, _apply_hue_numpy
    rnd = _np.random.RandomState(0)
    img = Image.fromarray((rnd.rand(128, 128, 3) * 255).astype("uint8"))
    for deg in (0.0, 14.0, 90.0, 180.0, 359.9, -45.0):
        assert apply_hue(img, deg).tobytes() == _apply_hue_numpy(img, deg).tobytes()


def test_hue_fallback_without_numba(monkeypatch):
    import numpy as _np
    from PIL import Image
    import app.accelerate as _a
    from app.fx import apply_hue, _apply_hue_numpy
    img = Image.fromarray((_np.random.RandomState(1).rand(32, 32, 3) * 255).astype("uint8"))
    monkeypatch.setattr(_a, "_NUMBA", False)
    assert apply_hue(img, 37.0).tobytes() == _apply_hue_numpy(img, 37.0).tobytes()
