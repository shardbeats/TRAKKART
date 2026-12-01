"""LIQUID shared toolkit: blob fields + phase compositing (v2.17).

Pure numpy, no app.* imports. Extracted from liquid_goo (mechanical move);
goo keeps byte-identical output via its own pins.
"""

from __future__ import annotations

import numpy as np

from app.liquid_fields import (
    blob_field,
    composite,
    liquid_frac,
    meniscus_edge,
    orbit_centers,
    phase_mask,
    remap_bilinear,
    sample_blobs,
)


def test_blobs_deterministic():
    a = sample_blobs(32, 32, 4, 99)
    b = sample_blobs(32, 32, 4, 99)
    for x, y in zip(a, b):
        assert np.array_equal(np.asarray(x), np.asarray(y))


def test_blobs_seed_varies():
    a = sample_blobs(32, 32, 4, 99)[0]
    b = sample_blobs(32, 32, 4, 100)[0]
    assert not np.array_equal(np.asarray(a), np.asarray(b))


def test_blob_field_range():
    centers, radii, _ = sample_blobs(32, 32, 4, 99)
    f = blob_field(32, 32, centers, radii)
    assert f.shape == (32, 32) and f.dtype == np.float32
    assert float(f.min()) >= 0.0 and float(f.max()) <= 1.0


def test_orbit_closed_loop():
    centers, _, phi = sample_blobs(32, 32, 4, 99)
    a = orbit_centers(centers, phi, 32.0, 0.0)
    b = orbit_centers(centers, phi, 32.0, 1.0)
    assert np.array_equal(np.asarray(a), np.asarray(b))


def test_phase_mask_range():
    centers, radii, _ = sample_blobs(32, 32, 4, 99)
    phase = blob_field(32, 32, centers, radii)
    m = phase_mask(phase, 0.55)
    assert m.shape == (32, 32) and m.dtype == np.float32
    assert float(m.min()) >= 0.0 and float(m.max()) <= 1.0
    assert float(phase_mask(np.zeros((8, 8), np.float32), 0.55).max()) == 0.0
    assert float(phase_mask(np.ones((8, 8), np.float32), 0.55).min()) == 1.0


def test_meniscus_flat_is_zero():
    e = meniscus_edge(np.full((16, 16), 0.5, dtype=np.float32))
    assert e.shape == (16, 16) and float(np.abs(e).max()) == 0.0


def test_meniscus_range():
    centers, radii, _ = sample_blobs(32, 32, 4, 99)
    phase = blob_field(32, 32, centers, radii)
    e = meniscus_edge(phase)
    assert float(e.min()) >= 0.0 and float(e.max()) <= 1.0


def test_composite_identity():
    rng = np.random.default_rng(7)
    base = rng.integers(0, 256, (16, 16, 3)).astype(np.uint8)
    top = rng.integers(0, 256, (16, 16, 3)).astype(np.uint8)
    zero = np.zeros((16, 16), dtype=np.float32)
    one = np.ones((16, 16), dtype=np.float32)
    assert composite(base, top, zero, zero).tobytes() == base.tobytes()
    assert composite(base, top, one, zero).tobytes() == top.tobytes()


def test_frac_none_is_none():
    assert liquid_frac(None) is None


def test_frac_defaults_identity():
    for p in [0.0, 0.125, 0.25, 0.5, 0.75, 0.9]:
        assert liquid_frac(p) == p


def test_frac_speed_loops():
    for s in (1, 2, 3, 4):
        assert liquid_frac(0.0, speed=s) == liquid_frac(1.0, speed=s)
        assert liquid_frac(0.25, speed=2) == liquid_frac(0.75, speed=2)
    assert liquid_frac(0.125, speed=2) != liquid_frac(0.125, speed=1)


def test_frac_flows_loop_and_differ():
    for fl in ("linear", "pingpong"):
        assert liquid_frac(0.0, flow=fl) == liquid_frac(1.0, flow=fl)
    assert liquid_frac(0.125, flow="linear") != liquid_frac(0.125)
    assert liquid_frac(0.125, flow="pingpong") != liquid_frac(0.125)


def test_frac_sanitizes():
    assert liquid_frac(0.3, flow="swirl") == liquid_frac(0.3)
    assert liquid_frac(0.3, speed=7) == liquid_frac(0.3)
    assert liquid_frac(0.3, speed=0) == liquid_frac(0.3)


def _grad_img(h=32, w=32):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = ((xx + yy * 3) % 256).astype(np.uint8)
    return np.stack([v, v, v], axis=-1)


def test_remap_identity():
    img = _grad_img()
    z = np.zeros((32, 32), np.float32)
    out = remap_bilinear(img, z, z)
    assert out[:-1, :-1].tobytes() == img[:-1, :-1].tobytes()  # clamp toca el borde
    assert np.abs(out.astype(np.int32) - img.astype(np.int32)).max() <= 1


def test_remap_shift():
    img = _grad_img()
    one = np.ones((32, 32), np.float32)
    out = remap_bilinear(img, one, one)
    assert out.shape == (32, 32, 3) and out.dtype == np.uint8
    assert (out[4, 4] == img[5, 5]).all()  # sample from below-right
    assert (out[0, 0] == img[1, 1]).all()  # edge clamps, never wraps


def test_remap_clamps_edges():
    img = _grad_img()
    big = np.full((32, 32), 1000.0, np.float32)
    out = remap_bilinear(img, big, big)
    assert out.shape == (32, 32, 3) and out.dtype == np.uint8
    # far corner clamps to last pixel (±1 by the 1.001 margin blend)
    assert np.abs(out.astype(np.int32) - img[-1, -1].astype(np.int32)).max() <= 1
    neg = np.full((32, 32), -1000.0, np.float32)
    assert (remap_bilinear(img, neg, neg) == img[0, 0]).all()


def test_remap_subpixel_smooth():
    img = _grad_img()
    half = np.full((32, 32), 0.5, np.float32)
    out = remap_bilinear(img, half, half)
    a = img.astype(np.int32)
    lo = np.minimum(a[4, 4], a[5, 5]).max()
    hi = np.maximum(a[4, 4], a[5, 5]).max()
    assert lo <= int(out[4, 4].max()) <= hi  # between neighbours, not nearest
    assert not (out[4, 4] == img[4, 4]).all() or not (out[5, 5] == img[5, 5]).all()


def test_rise_centers_vertical_first_and_loop():
    import numpy as np
    from app.liquid_fields import rise_centers
    c = np.array([[32.0, 32.0]])
    a = rise_centers(c, np.array([0.0]), 64.0, 0.0)
    b = rise_centers(c, np.array([0.0]), 64.0, 1.0)
    assert a.tobytes() == b.tobytes()
    ys = [rise_centers(c, np.array([0.0]), 64.0, f)[0, 0] for f in (0.0, 0.25, 0.5, 0.75)]
    xs = [rise_centers(c, np.array([0.0]), 64.0, f)[0, 1] for f in (0.0, 0.25, 0.5, 0.75)]
    assert (max(ys) - min(ys)) > 3 * (max(xs) - min(xs))


def test_sample_lava_has_satellites():
    from app.liquid_fields import sample_lava
    _, r, _ = sample_lava(64, 64, 12, 21)
    assert (r < 0.05 * 64).sum() >= 2  # small satellite blobs exist
