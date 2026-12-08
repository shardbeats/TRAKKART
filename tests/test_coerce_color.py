"""Shared coerce/color helpers (cleanup Task 1)."""

from __future__ import annotations


def test_coerce_seed_garbage_is_zero():
    from app.coerce import coerce_seed

    assert coerce_seed("garbage") == 0
    assert coerce_seed(None) == 0


def test_coerce_seed_wraps_mod_2p32():
    from app.coerce import coerce_seed

    assert coerce_seed(-5) == (2 ** 32 - 5) % 2 ** 32
    assert coerce_seed(2 ** 32 + 7) == 7


def test_coerce_num_clamp_float_int():
    from app.coerce import clamp, coerce_float, coerce_int, num

    assert num("3.5", 0.0) == 3.5
    assert num("xx", 1.5) == 1.5
    assert clamp(99.0, 0.0, 5.0) == 5.0
    assert coerce_float(None, 2.0) == 2.0
    assert coerce_int("7", 0) == 7


def test_parse_hex_ok_and_garbage():
    from app.color import parse_hex

    assert parse_hex("#ff0000") == (255, 0, 0)
    assert parse_hex("nope") is None
    assert parse_hex("") is None


def test_luma_rec601_matches_literal():
    import numpy as np

    from app.color import luma_rec601, luma01, smoothstep01

    rng = np.random.default_rng(7)
    arr = (rng.random((4, 5, 3)) * 255).astype(np.float64)
    expected = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    assert np.allclose(luma_rec601(arr), expected)
    assert np.allclose(luma01(arr), expected / 255.0)
    x = np.array([0.0, 0.25, 0.5, 1.0])
    assert np.allclose(smoothstep01(x), x * x * (3.0 - 2.0 * x))


def test_ensure_rgb_converts_and_passthrough():
    from PIL import Image

    from app.color import ensure_rgb

    gray = Image.new("L", (4, 3))
    assert ensure_rgb(gray).mode == "RGB"
    assert ensure_rgb(gray).size == (4, 3)
    rgb = Image.new("RGB", (4, 3))
    assert ensure_rgb(rgb).mode == "RGB"
