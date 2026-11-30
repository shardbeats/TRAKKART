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


def test_frac_hold_dwell():
    assert liquid_frac(0.0, hold=3.0) == liquid_frac(0.0)
    assert abs(liquid_frac(0.5, hold=3.0) - liquid_frac(0.5)) < 1e-12
    plain = abs(liquid_frac(0.1) - 0.1)
    dwelled = abs(liquid_frac(0.1, hold=3.0) - 0.1)
    assert dwelled > plain
    prev = 0.0
    for i in range(1, 50):
        cur = liquid_frac(i / 100.0, hold=3.0)
        assert cur > prev  # monotonic on (0, 0.5): no time reversal
        prev = cur


def test_frac_sanitizes():
    assert liquid_frac(0.3, flow="swirl") == liquid_frac(0.3)
    assert liquid_frac(0.3, speed=7) == liquid_frac(0.3)
    assert liquid_frac(0.3, speed=0) == liquid_frac(0.3)
