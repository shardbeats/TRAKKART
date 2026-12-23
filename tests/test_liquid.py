from __future__ import annotations


import numpy as np


from app.liquid_caustic import liquid_caustic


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


from app.liquid_goo import liquid_goo


from app.liquid_mix import WATER_OIL, liquid_mix


from app.liquid_motor import MOTOR_OIL, liquid_motor_oil


from app import liquid_warp as _lw


from app.liquid_warp import liquid_warp


"""LIQUID engines (caustic, fields, goo, mix, warp). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_liquid_caustic.py: LIQUID caustic: traveling-sine filaments (E3). Pure numpy, no app.* imports...


def _img_caustic(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_caustic_zero_is_identity():
    arr = _img_caustic()
    assert liquid_caustic(arr, 0.0, 2.0, 77, None).tobytes() == arr.tobytes()


def test_caustic_deterministic():
    arr = _img_caustic()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 77, None)
    assert a.tobytes() == b.tobytes()


def test_caustic_seed_varies():
    arr = _img_caustic()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 78, None)
    assert a.tobytes() != b.tobytes()


def test_caustic_loop():
    arr = _img_caustic()
    a = liquid_caustic(arr, 0.6, 2.0, 77, 0.0)
    b = liquid_caustic(arr, 0.6, 2.0, 77, 1.0)
    assert a.tobytes() == b.tobytes()


def test_caustic_none_is_peak():
    arr = _img_caustic()
    a = liquid_caustic(arr, 0.6, 2.0, 77, None)
    b = liquid_caustic(arr, 0.6, 2.0, 77, 0.25)
    assert a.tobytes() == b.tobytes()


def test_caustic_flat_no_blowout():
    arr = np.full((32, 32, 3), 128, dtype=np.uint8)
    out = liquid_caustic(arr, 1.0, 2.0, 77, None)
    assert out.shape == arr.shape and out.dtype == np.uint8
    assert abs(float(out.mean()) - 128.0) < 2.0
    assert int(out.min()) >= 0 and int(out.max()) <= 255


def test_caustic_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", pre_caustic=0.6, pre_caustic_scale=3.0, caustic_seed=55)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_caustic, q.pre_caustic_scale, q.caustic_seed) == (0.6, 3.0, 55)


def test_caustic_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.pre_caustic, p.pre_caustic_scale) == (0.0, 2.0)
    assert isinstance(p.caustic_seed, int)


def test_caustic_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_caustic=0.6, pre_caustic_scale=3.0, caustic_seed=55)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.pre_caustic, q.pre_caustic_scale, q.caustic_seed) == (0.6, 3.0, 55)


def test_caustic_changes_render_when_on():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_caustic())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    p = Preset(name="b", pre_caustic=0.6)
    assert p.validate() is None
    assert render_spec(img, RenderSpec.from_preset(p)).tobytes() != base.tobytes()


def test_caustic_widgets_drive_params(window):
    window.sld_caustic.setValue(60)
    window.sld_caustic_scale.setValue(30)
    window.spn_caustic_seed.setValue(55)
    window.chk_caustic_random.setChecked(True)
    p = window.current_params()
    assert (p.pre_caustic, p.pre_caustic_scale, p.caustic_seed) == (0.6, 3.0, 55)
    assert p.caustic_random is True


# ---- from tests/test_liquid_fields.py: LIQUID shared toolkit: blob fields + phase compositing (v2.17). ----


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


def _grad_img_fields(h=32, w=32):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    v = ((xx + yy * 3) % 256).astype(np.uint8)
    return np.stack([v, v, v], axis=-1)


def test_remap_identity():
    img = _grad_img_fields()
    z = np.zeros((32, 32), np.float32)
    out = remap_bilinear(img, z, z)
    assert out[:-1, :-1].tobytes() == img[:-1, :-1].tobytes()  # clamp toca el borde
    assert np.abs(out.astype(np.int32) - img.astype(np.int32)).max() <= 1


def test_remap_shift():
    img = _grad_img_fields()
    one = np.ones((32, 32), np.float32)
    out = remap_bilinear(img, one, one)
    assert out.shape == (32, 32, 3) and out.dtype == np.uint8
    assert (out[4, 4] == img[5, 5]).all()  # sample from below-right
    assert (out[0, 0] == img[1, 1]).all()


def test_remap_clamps_edges():
    img = _grad_img_fields()
    big = np.full((32, 32), 1000.0, np.float32)
    out = remap_bilinear(img, big, big)
    assert out.shape == (32, 32, 3) and out.dtype == np.uint8
    # far corner clamps to last pixel (±1 by the 1.001 margin blend)
    assert np.abs(out.astype(np.int32) - img[-1, -1].astype(np.int32)).max() <= 1
    neg = np.full((32, 32), -1000.0, np.float32)
    assert (remap_bilinear(img, neg, neg) == img[0, 0]).all()


def test_remap_subpixel_smooth():
    img = _grad_img_fields()
    half = np.full((32, 32), 0.5, np.float32)
    out = remap_bilinear(img, half, half)
    a = img.astype(np.int32)
    lo = np.minimum(a[4, 4], a[5, 5]).max()
    hi = np.maximum(a[4, 4], a[5, 5]).max()
    assert lo <= int(out[4, 4].max()) <= hi  # between neighbours, not nearest
    assert not (out[4, 4] == img[4, 4]).all() or not (out[5, 5] == img[5, 5]).all()


# ---- from tests/test_liquid_goo.py: LIQUID goo: metaball luminance field (E2). Pure numpy, no app.* imports. ----


def _img_goo(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_goo_zero_is_identity():
    arr = _img_goo()
    assert liquid_goo(arr, 0.0, 6, 0.5, 99, None).tobytes() == arr.tobytes()


def test_goo_deterministic():
    arr = _img_goo()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    assert a.tobytes() == b.tobytes()


def test_goo_seed_varies():
    arr = _img_goo()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 100, None)
    assert a.tobytes() != b.tobytes()


def test_goo_loop():
    arr = _img_goo()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, 0.0)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, 1.0)
    assert a.tobytes() == b.tobytes()


def test_goo_none_is_peak():
    arr = _img_goo()
    a = liquid_goo(arr, 0.6, 6, 0.5, 99, None)
    b = liquid_goo(arr, 0.6, 6, 0.5, 99, 0.25)
    assert a.tobytes() == b.tobytes()


def test_goo_extremes_no_crash():
    arr = _img_goo()
    for blobs, thresh in ((1, 0.0), (1, 1.0), (24, 0.0), (24, 1.0)):
        out = liquid_goo(arr, 1.0, blobs, thresh, 99, 0.3)
        assert out.shape == arr.shape and out.dtype == np.uint8
        assert not bool(np.isnan(out.astype(float)).any())


def test_goo_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", pre_goo=0.6, pre_goo_blobs=8, pre_goo_thresh=0.4, goo_seed=41)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_goo, q.pre_goo_blobs, q.pre_goo_thresh, q.goo_seed) == (0.6, 8, 0.4, 41)


def test_goo_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.pre_goo, p.pre_goo_blobs, p.pre_goo_thresh) == (0.0, 6, 0.5)
    assert isinstance(p.goo_seed, int)


def test_goo_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_goo=0.6, pre_goo_blobs=8, pre_goo_thresh=0.4, goo_seed=41)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.pre_goo, q.pre_goo_blobs, q.pre_goo_thresh, q.goo_seed) == (0.6, 8, 0.4, 41)


def test_goo_changes_render_when_on():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_goo())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    p = Preset(name="b", pre_goo=0.6)
    assert p.validate() is None
    assert render_spec(img, RenderSpec.from_preset(p)).tobytes() != base.tobytes()


def test_goo_widgets_drive_params(window):
    window.sld_goo.setValue(60)
    window.spn_goo_blobs.setValue(8)
    window.spn_goo_seed.setValue(41)
    window.chk_goo_random.setChecked(True)
    p = window.current_params()
    assert (p.pre_goo, p.pre_goo_blobs, p.goo_seed) == (0.6, 8, 41)
    assert p.goo_random is True


# ---- from tests/test_liquid_mix.py: LIQUID mix: frozen Water+Oil two-phase relief (v2.17). ----


def _img_mix(h=48, w=48, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def _recipe(**over):
    d = dict(WATER_OIL)
    d.update(over)
    amount = d.pop("amount")
    kw = {k: d[k] for k in ("blobs", "thresh", "edge")}  # optics stay frozen in the module recipe
    return amount, kw


def test_mix_zero_is_identity():
    arr = _img_mix()
    amount, kw = _recipe(amount=0.0)
    assert liquid_mix(arr, amount, progress=None, seed=21, **kw).tobytes() == arr.tobytes()


def test_mix_deterministic():
    arr = _img_mix()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_mix_seed_varies():
    arr = _img_mix()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=None, seed=22, **kw)
    assert a.tobytes() != b.tobytes()


def test_mix_loop():
    arr = _img_mix()
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=0.0, seed=21, **kw)
    b = liquid_mix(arr, amount, progress=1.0, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_mix_none_is_peak():
    arr = _img_mix()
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
    arr = _img_mix()
    for blobs, thresh, edge in ((1, 0.0, 0.0), (1, 1.0, 1.0), (24, 0.0, 1.0), (24, 1.0, 0.0)):
        out = liquid_mix(arr, 0.7, blobs, thresh, edge, 21, 0.3)
        assert out.shape == arr.shape and out.dtype == np.uint8
        assert not bool(np.isnan(out.astype(float)).any())


def test_mix_changes_image_when_on():
    arr = _img_mix()
    amount, kw = _recipe()
    out = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert out.tobytes() != arr.tobytes()


def test_mix_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", liquid_method="water_oil", pre_liquid_flow="pingpong",
               liquid_speed=3, liquid_hold=1.5, mix_seed=41)
    q = Preset.from_dict(p.to_dict())
    assert (q.liquid_method, q.pre_liquid_flow, q.liquid_speed,
            q.liquid_hold, q.mix_seed) == ("water_oil", "pingpong", 3, 1.5, 41)


def test_mix_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.liquid_method, p.pre_liquid_flow, p.liquid_speed,
            p.liquid_hold) == ("water", "sine", 1, 0.0)
    assert isinstance(p.mix_seed, int)


def test_mix_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", liquid_method="water_oil", pre_liquid_flow="linear",
               liquid_speed=2, liquid_hold=0.5, mix_seed=42)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.liquid_method, q.pre_liquid_flow, q.liquid_speed,
            q.liquid_hold, q.mix_seed) == ("water_oil", "linear", 2, 0.5, 42)


def test_mix_invalid_flow_speed_sanitized():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    p = Preset(name="x")
    p.pre_liquid_flow, p.liquid_speed = "swirl", 7
    s = RenderSpec.from_preset(p)
    assert (s.liquid_flow, s.liquid_speed) == ("sine", 1)


def test_mix_off_is_legacy_render():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_mix())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    assert base.tobytes() == render_spec(img, RenderSpec.from_preset(
        Preset(name="b", liquid_method="water"))).tobytes()


def test_mix_hook_oil_changes_render():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_mix())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    oiled = render_spec(img, RenderSpec.from_preset(
        Preset(name="b", liquid_method="water_oil")))
    assert oiled.tobytes() != base.tobytes()


def test_mix_still_is_peak():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_mix())
    p = Preset(name="b", liquid_method="water_oil")
    still = render_spec(img, RenderSpec.from_preset(p))
    frac = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25))
    assert still.tobytes() == frac.tobytes()


def test_mix_anim_frames_oil_and_deterministic():
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    pw = Preset(name="w", liquid_method="water")
    po = Preset(name="o", liquid_method="water_oil")
    a = gif_frames(img, po, frames=2, mode="both")
    b = gif_frames(img, po, frames=2, mode="both")
    c = gif_frames(img, pw, frames=2, mode="both")
    flat = lambda frames: [f.tobytes() for f in frames]  # noqa: E731
    assert flat(a) == flat(b)
    assert flat(a) != flat(c)


def test_mix_clip_spec_uses_envelope():
    from app.clip import _spec_for
    from app.liquid_fields import liquid_frac
    from app.presets import Preset
    p = Preset(name="c", pre_liquid_flow="linear", liquid_speed=2)
    spec = _spec_for(p, 0, 4)
    assert spec.drift_progress == 0.0
    assert spec.liquid_progress == liquid_frac(0.0, flow="linear", speed=2)
    assert spec.liquid_progress != 0.0


def test_mix_hold_zero_is_legacy():
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    a = gif_frames(img, Preset(name="h", liquid_method="water_oil"),
                   frames=4, mode="both")
    assert len(a) == 4


def test_mix_hold_prepends_joint_stills():
    # Hold = clean joint stills (the original image) so it can be
    # appreciated up front (MORPH hold_start); playback ends on motion,
    # not on a frozen tail. The wrap still closes clean -> clean.
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    p = Preset(name="h", liquid_method="water_oil", liquid_hold=1.0)
    a = gif_frames(img, p, frames=4, mode="both", fps=2)
    assert len(a) == 6  # round(1.0s * 2fps) joint stills + 4 transitions
    assert a[0].tobytes() == a[1].tobytes() == a[2].tobytes()


def test_mix_widgets_drive_params(window):
    # Methods parked 2026-11-30: only the Motion timeline is wired to UI.
    window.cmb_liquid_flow.setCurrentText("pingpong")
    window.spn_liquid_speed.setValue(3)
    window.sld_liquid_hold.setValue(15)
    p = window.current_params()
    assert (p.pre_liquid_flow, p.liquid_speed, p.liquid_hold) == ("pingpong", 3, 1.5)
    assert p.liquid_method == "water"


def test_lens_keys_frozen():
    import app.liquid_mix as mx

    assert (mx.WATER_OIL["k"], mx.WATER_OIL["slope"], mx.WATER_OIL["f0"],
            mx.WATER_OIL["glint_pow"], mx.WATER_OIL["glint_gain"]) == \
        (18.0, 3.0, 0.05, 180.0, 1.2)


def test_lens_refracts(monkeypatch):
    import app.liquid_mix as mx

    arr = _img_mix(64, 64)
    amount, kw = _recipe()
    bent = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    monkeypatch.setitem(mx.WATER_OIL, "k", 0.0)
    flat = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert bent.tobytes() != flat.tobytes()
    diff = np.abs(bent.astype(np.int32) - flat.astype(np.int32)).mean()
    assert diff > 1.0


def test_lens_glint_present():
    arr = _img_mix(64, 64)
    amount, kw = _recipe()
    out = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert int((out == 255).sum()) > 0


def test_lens_no_tint():
    gray = np.full((48, 48, 3), 128, dtype=np.uint8)
    amount, kw = _recipe()
    out = liquid_mix(gray, amount, progress=None, seed=21, **kw)
    assert (out[..., 0] == out[..., 1]).all()
    assert (out[..., 1] == out[..., 2]).all()


def test_lens_budget():
    import time

    arr = _img_mix(64, 64)
    amount, kw = _recipe()
    ts = []
    for _ in range(3):
        t0 = time.perf_counter()
        liquid_mix(arr, amount, progress=0.125, seed=21, **kw)
        ts.append(time.perf_counter() - t0)
    med = sorted(ts)[1]
    print(f"\nlens 64x64 median: {med * 1000:.1f} ms")
    assert med < 2.0


def _motor_kw():
    d = dict(MOTOR_OIL)
    amount = d.pop("amount")
    return amount, {k: d[k] for k in ("blobs", "thresh", "edge")}


def test_motor_keys_frozen():
    assert (MOTOR_OIL["blobs"], MOTOR_OIL["thresh"], MOTOR_OIL["shade"],
            MOTOR_OIL["sheen"], MOTOR_OIL["cycles"],
            MOTOR_OIL["sheen_flow"]) == (5, 0.45, 0.40, 1.0, 1.0, 1.0)


def test_motor_zero_is_identity():
    arr = _img_mix()
    amount, kw = _motor_kw()
    assert liquid_motor_oil(arr, 0.0, progress=None, seed=21, **kw).tobytes() == arr.tobytes()


def test_motor_deterministic():
    arr = _img_mix()
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=None, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=None, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_motor_loop():
    arr = _img_mix()
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=0.0, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=1.0, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_motor_none_is_peak():
    arr = _img_mix()
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=None, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=0.25, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_motor_no_tint():
    # structural color only: gray stays gray outside the sheen ring
    from app.liquid_fields import (blob_field, orbit_centers, phase_mask,
                                   sample_blobs)

    gray = np.full((48, 48, 3), 128, dtype=np.uint8)
    amount, kw = _motor_kw()
    out = liquid_motor_oil(gray, amount, progress=None, seed=21, **kw)
    centers, radii, phi = sample_blobs(48, 48, MOTOR_OIL["blobs"], 21)
    centers = orbit_centers(centers, phi, 48.0, 0.25)
    m = phase_mask(blob_field(48, 48, centers, radii), MOTOR_OIL["thresh"])
    outside = m < 0.01
    assert outside.any()
    assert np.abs(out[..., 0].astype(int) - out[..., 1].astype(int))[outside].max() <= 2
    assert np.abs(out[..., 1].astype(int) - out[..., 2].astype(int))[outside].max() <= 2
    band = m * m  # film weight proxy: color lives only on the pools
    assert (band > 0.1).any()


def test_motor_sheen_bounded():
    from app.liquid_fields import (blob_field, meniscus_edge, orbit_centers,
                                   phase_mask, sample_blobs)

    arr = _img_mix(64, 64)
    amount, kw = _motor_kw()
    out = liquid_motor_oil(arr, amount, progress=None, seed=21, **kw).astype(np.int32)
    centers, radii, phi = sample_blobs(64, 64, MOTOR_OIL["blobs"], 21)
    centers = orbit_centers(centers, phi, 64.0, 0.25)
    m = phase_mask(blob_field(64, 64, centers, radii), MOTOR_OIL["thresh"])
    outside = m < 0.01
    assert outside.any()
    dark = (meniscus_edge(blob_field(64, 64, centers, radii))
            * MOTOR_OIL["edge"])[..., None]
    ref = arr.astype(np.int32) * (1.0 - np.clip(dark, 0.0, 1.0))
    # ring weight carries ×t: outside, motor == darkened base ± blend residue
    assert np.abs(out - ref)[outside].max() <= 4


def test_motor_differs_water_oil():
    arr = _img_mix(64, 64)
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    m_amount, m_kw = _motor_kw()
    b = liquid_motor_oil(arr, m_amount, progress=None, seed=21, **m_kw)
    assert a.tobytes() != b.tobytes()


def test_motor_sheen_flows():
    # the rainbow travels: mid-loop differs from the joint inside the ring
    arr = _img_mix(64, 64)
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=0.0, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=0.5, seed=21, **kw)
    assert a.tobytes() != b.tobytes()
    diff = np.abs(a.astype(np.int32) - b.astype(np.int32)).max(axis=-1)
    assert diff.max() >= 8


def test_liquid_joint_is_clean():
    # MORPH rule: the joint frame is the clean image (env 0 kills all
    # liquid amounts); mid-loop is deformed. Stills (env None) keep peak.
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_mix())
    wet = dict(name="w", pre_warp=30.0, pre_goo=0.8, pre_caustic=0.5)
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    joint = render_spec(img, RenderSpec.from_preset(
        Preset(**wet), liquid_progress=0.0, liquid_env=0.0))
    assert joint.tobytes() == clean.tobytes()
    mid = render_spec(img, RenderSpec.from_preset(
        Preset(**wet), liquid_progress=0.25, liquid_env=1.0))
    assert mid.tobytes() != clean.tobytes()


def test_hold_shows_clean_image():
    # The hold freezes the clean original to appreciate it, not the liquid.
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    wet = Preset(name="w", pre_warp=30.0, pre_goo=0.8, pre_caustic=0.5,
                 liquid_hold=1.0)
    dry = Preset(name="d")
    a = gif_frames(img, wet, frames=4, mode="both", fps=2)
    b = gif_frames(img, dry, frames=4, mode="both", fps=2)
    assert len(a) == 6
    assert a[0].tobytes() == a[1].tobytes() == b[0].tobytes()


def test_hold_zero_is_off():
    # Strict 0=off: Hold 0 adds no frames and enables no clean joints —
    # the engines run their native loop (frame 0 shows liquid, not clean).
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    wet = Preset(name="w", pre_warp=30.0, pre_goo=0.8, pre_caustic=0.5,
                 liquid_hold=0.0)
    dry = Preset(name="d")
    a = gif_frames(img, wet, frames=4, mode="both", fps=2)
    b = gif_frames(img, dry, frames=4, mode="both", fps=2)
    assert len(a) == 4
    assert a[0].tobytes() != b[0].tobytes()


def test_hold_bursts_split_pauses():
    # Speed = burst count: clean pauses at each motion joint (0 and mid).
    # 5 frames so the mid joint lands exactly on a sample (env 0); on a
    # coarse grid the share folds to the closing pause instead (no pops).
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    wet = Preset(name="w", pre_warp=30.0, pre_goo=0.8, pre_caustic=0.5,
                 liquid_speed=2, liquid_hold=1.5)
    dry = Preset(name="d")
    a = gif_frames(img, wet, frames=5, mode="both", fps=2)
    b = gif_frames(img, dry, frames=5, mode="both", fps=2)
    assert len(a) == 8  # 5 transitions + 1 clean pause per joint
    assert a[0].tobytes() == b[0].tobytes()  # head pause (hold_start)
    assert a[4].tobytes() == a[0].tobytes()


def test_liquid_random_flags_unified():
    # One table for warp/goo/caustic (no copy-paste per engine): defaults
    # OFF + key-less, metadata roundtrip, stills stay seeded, animated
    # frames roll fresh seeds (same random seed = same sequence).
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset, preset_from_metadata
    img = Img.fromarray(_img_mix(64, 64))
    cases = (
        ("warp_random", {"pre_warp": 30.0}),
        ("goo_random", {"pre_goo": 0.8}),
        ("caustic_random", {"pre_caustic": 0.6}),
        ("morpho_random", {"pre_morpho": 0.8}),
        ("ink_random", {"pre_ink": 0.8}),
    )
    assert all(getattr(Preset(name="x"), flag) is False for flag, _ in cases)
    assert all(getattr(Preset.from_dict({"name": "o", "method": "bayer4"}), flag) is False
               for flag, _ in cases)
    for flag, kw in cases:
        p = Preset(name="w", **kw, **{flag: True})
        assert getattr(Preset.from_dict(p.to_dict()), flag) is True
        assert getattr(preset_from_metadata({"params": p.meta()}), flag) is True
        still = render_spec(img, RenderSpec.from_preset(p))
        assert render_spec(img, RenderSpec.from_preset(p)).tobytes() == still.tobytes()
        _pyrandom.seed(99)
        b = gif_frames(img, p, frames=4, mode="both", fps=2)
        _pyrandom.seed(99)
        c = gif_frames(img, p, frames=4, mode="both", fps=2)
        assert b[1].tobytes() == c[1].tobytes()  # flows through the random module
        d = gif_frames(img, p, frames=4, mode="both", fps=2)
        assert d[1].tobytes() != b[1].tobytes()


def test_warp_random_calm_twist_zero_matches_seeded():
    # Full random + Rise re-rolls only the detail: with Twist 0 there is
    # no detail, so random frames == seeded frames.
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    rnd = dict(pre_warp=16.0, pre_warp_rise=1.0, pre_warp_drift=0.5,
               pre_warp_twist=0.0, warp_random=True)
    _pyrandom.seed(7)
    a = gif_frames(img, Preset(name="w", **rnd), frames=4, mode="both", fps=2)
    b = gif_frames(img, Preset(name="w", **{k: v for k, v in rnd.items()
                                            if k != "warp_random"}),
                   frames=4, mode="both", fps=2)
    assert [f.tobytes() for f in a] == [f.tobytes() for f in b]


def test_warp_random_calm_reproducible_and_fresh():
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_mix(64, 64))
    p = Preset(name="w", pre_warp=16.0, pre_warp_rise=1.0, warp_random=True)
    still = render_spec(img, RenderSpec.from_preset(p))
    assert render_spec(img, RenderSpec.from_preset(p)).tobytes() == still.tobytes()
    _pyrandom.seed(99)
    b = gif_frames(img, p, frames=4, mode="both", fps=2)
    _pyrandom.seed(99)
    c = gif_frames(img, p, frames=4, mode="both", fps=2)
    assert [f.tobytes() for f in b] == [f.tobytes() for f in c]
    d = gif_frames(img, p, frames=4, mode="both", fps=2)
    assert [f.tobytes() for f in d] != [f.tobytes() for f in b]
    assert "twist_seed" not in RenderSpec.from_preset(p).meta()["liquids"]


# ---- from tests/test_liquid_warp.py: LIQUID warp: domain-warp pre-effect (E1). Pure numpy, no app.* imports. ----


def _img_warp(h=32, w=32, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_warp_zero_is_identity():
    arr = _img_warp()
    assert liquid_warp(arr, 0.0, 2.0, 0x51A7, None).tobytes() == arr.tobytes()


def test_warp_deterministic():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    assert a.tobytes() == b.tobytes()


def test_warp_seed_varies():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A8, None)
    assert a.tobytes() != b.tobytes()


def test_warp_loop():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_frac_zero_is_identity():
    arr = _img_warp()
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0)
    assert out.tobytes() == arr.tobytes()


def test_warp_none_is_peak():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.25)
    assert a.tobytes() == b.tobytes()


def test_warp_edge_clamp_nonsquare():
    h, w = 48, 32
    arr = np.tile(np.arange(w, dtype=np.uint8), (h, 1))
    arr = np.repeat(arr[:, :, None], 3, axis=2)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    assert out.shape == arr.shape and out.dtype == np.uint8
    # Edge clamp, never wrap: left column only sees near-left source values.
    assert int(out[:, 0].max()) <= 12
    assert int(out[:, -1].min()) >= w - 1 - 12


def test_warp_fracs_share_one_bake():
    _lw._warp_field.cache_clear()
    arr = _img_warp()
    liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.1)
    liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.4)
    info = _lw._warp_field.cache_info()
    assert info.misses == 2


def test_warp_field_evolves_beyond_amplitude():
    # Same |amplitude| (|sin| = 1 at 0.125 and 0.625) but different blend
    # weights: the shape itself must drift, not just pulse.
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.125)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.625)
    assert a.tobytes() != b.tobytes()


def test_warp_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="x", pre_warp=12.0, pre_warp_scale=3.0, warp_seed=99)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_warp, q.pre_warp_scale, q.warp_seed) == (12.0, 3.0, 99)


def test_warp_keyless_dict_loads_defaults():
    from app.presets import Preset
    p = Preset.from_dict({"name": "old", "method": "bayer4"})
    assert (p.pre_warp, p.pre_warp_scale) == (0.0, 2.0)
    assert isinstance(p.warp_seed, int)


def test_warp_golden_legacy_byte_identical():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import ensure_bundled, load_preset
    ensure_bundled()
    img = Img.new("RGB", (64, 64), (200, 50, 90))
    for name in ("SLIME_FS", "VAPOR_BAYER8"):
        spec = RenderSpec.from_preset(load_preset(name))
        a = render_spec(img, spec).tobytes()
        assert a == render_spec(img, spec).tobytes()


def test_warp_changes_render_when_on():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img_warp())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    p = Preset(name="b", pre_warp=12.0)
    assert p.validate() is None
    warped = render_spec(img, RenderSpec.from_preset(p))
    assert warped.tobytes() != base.tobytes()


def test_warp_metadata_roundtrip():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_scale=3.0, warp_seed=99)
    q = preset_from_metadata({"params": p.meta()})
    assert (q.pre_warp, q.pre_warp_scale, q.warp_seed) == (12.0, 3.0, 99)


def test_warp_widgets_drive_params(window):
    window.sld_warp.setValue(12)
    window.sld_warp_scale.setValue(30)
    window.spn_warp_seed.setValue(99)
    window.chk_warp_random.setChecked(True)
    p = window.current_params()
    assert (p.pre_warp, p.pre_warp_scale, p.warp_seed) == (12, 3.0, 99)
    assert p.warp_random is True
    window.chk_warp_random.setChecked(False)
    assert window.current_params().warp_random is False


def test_warp_rise_zero_is_legacy():
    arr = _img_warp()
    for f in (None, 0.1, 0.25, 0.4):
        a = liquid_warp(arr, 12.0, 2.0, 0x51A7, f)
        b = liquid_warp(arr, 12.0, 2.0, 0x51A7, f, rise=0.0)
        assert a.tobytes() == b.tobytes()


def test_warp_rise_changes_output():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, None, rise=1.0)
    assert a.tobytes() != b.tobytes()


def test_warp_rise_loop():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.0, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 1.0, rise=1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_rise_none_is_peak():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, None, rise=0.7)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.25, rise=0.7)
    assert a.tobytes() == b.tobytes()


def test_smooth_field_tiles_vertically():
    from app.liquid_warp import _noise_smooth
    f = _noise_smooth(64, 64, 4, 0x51A7, tileable_y=True)
    assert f[0].tobytes() == f[-1].tobytes()


def test_warp_rise_deterministic():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_rise_clamps():
    arr = _img_warp()
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=2.0).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0).tobytes())
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=-0.5).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0).tobytes())
    assert (liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=float("nan")).tobytes()
            == liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0).tobytes())


def test_warp_rise_nonsquare():
    import numpy as np
    arr = np.random.default_rng(3).integers(0, 256, (48, 32, 3)).astype(np.uint8)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    assert out.shape == arr.shape and out.dtype == np.uint8


def test_warp_rise_edge_fade():
    import numpy as np
    yy = np.tile(np.linspace(0, 255, 128, dtype=np.uint8)[:, None], (1, 128))
    arr = np.repeat(yy[:, :, None], 3, axis=2)
    out = liquid_warp(arr, 48.0, 2.0, 0x51A7, 0.75, rise=1.0).astype(np.int16)
    diff = np.abs(out - arr.astype(np.int16)).mean(axis=(1, 2))
    center = diff[56:72].mean()
    # El clamp ya atenua algo el borde (~24-54% del centro): el fade debe
    # dejar las 2 filas extremas casi quietas (<15% del centro).
    assert diff[:2].mean() < center * 0.15
    assert diff[-2:].mean() < center * 0.15


def test_warp_gains_default_is_current():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=1.0, twist=1.0)
    assert a.tobytes() == b.tobytes()


def test_warp_gains_zero_is_identity():
    arr = _img_warp()
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=0.0, twist=0.0)
    assert out.tobytes() == arr.tobytes()


def test_warp_drift_scales_output():
    arr = _img_warp()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0, twist=1.0)
    full = liquid_warp(arr, drift=1.0, **kw)
    half = liquid_warp(arr, drift=0.5, **kw)
    none = liquid_warp(arr, drift=0.0, **kw)
    assert half.tobytes() not in (full.tobytes(), none.tobytes())


def test_warp_twist_scales_output():
    arr = _img_warp()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0, drift=1.0)
    full = liquid_warp(arr, twist=1.0, **kw)
    half = liquid_warp(arr, twist=0.5, **kw)
    none = liquid_warp(arr, twist=0.0, **kw)
    assert half.tobytes() not in (full.tobytes(), none.tobytes())


def test_warp_gains_clamps():
    arr = _img_warp()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    assert (liquid_warp(arr, drift=2.0, twist=1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=1.0, **kw).tobytes())
    assert (liquid_warp(arr, drift=1.0, twist=-1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=0.0, **kw).tobytes())
    assert (liquid_warp(arr, drift=float("nan"), twist=1.0, **kw).tobytes()
            == liquid_warp(arr, drift=1.0, twist=1.0, **kw).tobytes())


def test_warp_rise_zero_ignores_gains():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0, drift=0.2, twist=0.3)
    assert a.tobytes() == b.tobytes()


def test_warp_gains_nonsquare():
    import numpy as np
    arr = np.random.default_rng(3).integers(0, 256, (48, 32, 3)).astype(np.uint8)
    out = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, drift=0.5, twist=0.5)
    assert out.shape == arr.shape and out.dtype == np.uint8


def test_warp_twist_seed_none_is_current():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=1.0, twist_seed=None)
    assert a.tobytes() == b.tobytes()


def test_warp_twist_seed_deterministic_and_varies():
    arr = _img_warp()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    a = liquid_warp(arr, twist_seed=11, **kw)
    b = liquid_warp(arr, twist_seed=11, **kw)
    c = liquid_warp(arr, twist_seed=22, **kw)
    d = liquid_warp(arr, **kw)
    assert a.tobytes() == b.tobytes()
    assert c.tobytes() not in (a.tobytes(), d.tobytes())


def test_warp_twist_seed_coerces():
    arr = _img_warp()
    kw = dict(amount_px=12.0, scale=2.0, seed=0x51A7, progress=0.3, rise=1.0)
    assert (liquid_warp(arr, twist_seed="11", **kw).tobytes()
            == liquid_warp(arr, twist_seed=11, **kw).tobytes())


def test_warp_twist_seed_ignored_when_rise_zero():
    arr = _img_warp()
    a = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0)
    b = liquid_warp(arr, 12.0, 2.0, 0x51A7, 0.3, rise=0.0, twist_seed=99)
    assert a.tobytes() == b.tobytes()


def test_warp_slow_stable_jumps_less_than_fresh():
    import numpy as np
    from PIL import Image as Img, ImageDraw as Draw
    img = Img.new("RGB", (128, 128), (18, 20, 34))
    d = Draw.Draw(img)
    d.ellipse([30, 30, 80, 80], fill=(200, 90, 60))
    d.ellipse([70, 65, 110, 105], fill=(70, 160, 140))
    arr = np.asarray(img)
    kw = dict(amount_px=16.0, scale=2.0, seed=0x51A7, rise=1.0, drift=0.5, twist=0.3)
    stable = [liquid_warp(arr, progress=f, twist_seed=s, **kw) for f, s in ((0.3, 11), (0.35, 22))]
    kwf = dict(kw)
    del kwf["seed"]
    fresh = [liquid_warp(arr, progress=f, seed=s, **kwf) for f, s in ((0.3, 11), (0.35, 22))]
    dj = lambda pair: np.abs(pair[1].astype(np.int16) - pair[0].astype(np.int16)).mean()  # noqa: E731
    assert dj(stable) < dj(fresh)


def test_warp_gains_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_drift=0.4, pre_warp_twist=0.6)
    q = Preset.from_dict(p.to_dict())
    assert (q.pre_warp_drift, q.pre_warp_twist) == (0.4, 0.6)
    assert preset_from_metadata({"params": p.meta()}).pre_warp_drift == 0.4
    old = Preset.from_dict({"name": "o", "method": "bayer4"})
    assert (old.pre_warp_drift, old.pre_warp_twist) == (1.0, 1.0)
    old2 = preset_from_metadata({"params": {"liquids": {"warp": 5.0, "warp_rise": 0.7}}})
    assert (old2.pre_warp_drift, old2.pre_warp_twist) == (1.0, 1.0)


def test_warp_gains_widgets_drive_params(window):
    window.sld_warp_drift.setValue(40)
    window.sld_warp_twist.setValue(60)
    p = window.current_params()
    assert (p.pre_warp_drift, p.pre_warp_twist) == (0.4, 0.6)


def test_warp_gains_spec_meta_keeps_recipe():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    m = RenderSpec.from_preset(Preset(name="x", pre_warp=12.0, pre_warp_drift=0.4,
                                      pre_warp_twist=0.6)).meta()
    assert m["liquids"]["warp_drift"] == 0.4 and m["liquids"]["warp_twist"] == 0.6


def test_warp_gains_zero_hook_is_identity():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img_warp())
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    still = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0,
               pre_warp_drift=0.0, pre_warp_twist=0.0),
        liquid_progress=0.25, liquid_env=1.0))
    assert still.tobytes() == clean.tobytes()


def test_liquid_stack_order_warp_last(monkeypatch):
    # El warp deforma al final (goo -> caustic -> warp): la geometria
    # queda arriba y el goo no puede enterrarla. Pinea el orden de
    # llamada en el pipeline, no bytes (el dither los moveria).
    import app.liquid_caustic as lc
    import app.liquid_goo as lg
    import app.liquid_warp as lw
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    calls = []
    _w, _g, _c = lw.liquid_warp, lg.liquid_goo, lc.liquid_caustic

    def rec(name, fn):
        def wrap(arr, *a, **k):
            calls.append(name)
            return fn(arr, *a, **k)
        return wrap

    monkeypatch.setattr(lw, "liquid_warp", rec("warp", _w))
    monkeypatch.setattr(lg, "liquid_goo", rec("goo", _g))
    monkeypatch.setattr(lc, "liquid_caustic", rec("caustic", _c))
    img = Img.fromarray(_grad_img_warp())
    p = Preset(name="s", pre_warp=16.0, pre_goo=0.8, pre_caustic=0.6)
    a = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25, liquid_env=1.0))
    assert calls == ["goo", "caustic", "warp"]
    calls.clear()
    b = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25, liquid_env=1.0))
    assert calls == ["goo", "caustic", "warp"]
    assert a.tobytes() == b.tobytes()


def test_warp_rise_preset_roundtrip_and_keyless():
    from app.presets import Preset, preset_from_metadata
    p = Preset(name="x", pre_warp=12.0, pre_warp_rise=0.7)
    assert Preset.from_dict(p.to_dict()).pre_warp_rise == 0.7
    assert preset_from_metadata({"params": p.meta()}).pre_warp_rise == 0.7
    old = Preset.from_dict({"name": "o", "method": "bayer4",
                            "pre_lava": 0.8, "lava_seed": 41})
    assert (old.pre_warp, old.pre_warp_rise) == (0.0, 0.0)
    old2 = preset_from_metadata({"params": {"liquids": {"warp": 5.0, "lava": 0.8}}})
    assert (old2.pre_warp, old2.pre_warp_rise) == (5.0, 0.0)


def test_warp_rise_widgets_drive_params(window):
    window.sld_warp_rise.setValue(70)
    assert window.current_params().pre_warp_rise == 0.7


def _grad_img_warp(h=64, w=64, seed=7):
    import numpy as np
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def test_warp_rise_zero_hook_is_legacy():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img_warp())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b", pre_warp=12.0)))
    same = render_spec(img, RenderSpec.from_preset(Preset(name="b", pre_warp=12.0, pre_warp_rise=0.0)))
    assert same.tobytes() == base.tobytes()


def test_warp_rise_joint_is_clean():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_grad_img_warp())
    clean = render_spec(img, RenderSpec.from_preset(Preset(name="c")))
    joint = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0), liquid_progress=0.0, liquid_env=0.0))
    assert joint.tobytes() == clean.tobytes()
    mid = render_spec(img, RenderSpec.from_preset(
        Preset(name="c", pre_warp=12.0, pre_warp_rise=1.0), liquid_progress=0.25, liquid_env=1.0))
    assert mid.tobytes() != clean.tobytes()


def test_warp_rise_spec_meta_keeps_recipe():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    m = RenderSpec.from_preset(Preset(name="x", pre_warp=12.0, pre_warp_rise=0.7)).meta()
    assert m["liquids"]["warp_rise"] == 0.7
    assert "lava" not in m["liquids"] and "lava_seed" not in m["liquids"]


# ---- morpho core (Task 1): Gray-Scott reaction-diffusion, still. ----


def _timg(w=48, h=40):
    from PIL import Image
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = int(x / max(w - 1, 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def _tsolid(rgb, w=32, h=32):
    from PIL import Image
    return Image.new("RGB", (w, h), rgb)


def test_morpho_amount_zero_is_identity():
    from app.liquid_morpho import liquid_morpho

    im = _timg()
    assert liquid_morpho(im, 0.0).tobytes() == im.tobytes()


def test_morpho_deterministic_and_seed_varies():
    from app.liquid_morpho import liquid_morpho

    a = liquid_morpho(_timg(), 1.0, preset="coral", seed=7, progress=None)
    b = liquid_morpho(_timg(), 1.0, preset="coral", seed=7, progress=None)
    c = liquid_morpho(_timg(), 1.0, preset="coral", seed=8, progress=None)
    assert a.tobytes() == b.tobytes() and a.tobytes() != c.tobytes()


def test_morpho_presets_distinct():
    from app.liquid_morpho import liquid_morpho

    outs = {p: liquid_morpho(_timg(), 1.0, preset=p, progress=None).tobytes()
            for p in ("coral", "mitosis", "labyrinth")}
    assert len(set(outs.values())) == 3


def test_morpho_gray_stays_gray():
    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((128, 128, 128)), 1.0, progress=None)
    assert all(r == gg == b for r, gg, b in out.get_flattened_data())


def test_morpho_tiny_canvas_finite():
    import numpy as _np

    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((200, 50, 90), 4, 4), 1.0, progress=None)
    assert out.size == (4, 4) and _np.isfinite(
        _np.asarray(out, dtype=_np.float32)).all()


def test_morpho_bad_seed_coerced():
    from app.liquid_morpho import liquid_morpho

    a = liquid_morpho(_timg(), 1.0, seed=-5, progress=None)
    b = liquid_morpho(_timg(), 1.0, seed=-5, progress=None)
    assert a.tobytes() == b.tobytes()


def test_morpho_odd_canvas_shape():
    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((90, 60, 120), 97, 61), 1.0, progress=None)
    assert out.size == (97, 61)


def test_morpho_flat_input_finite():
    import numpy as _np

    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((0, 0, 0)), 1.0, progress=None)
    assert _np.isfinite(_np.asarray(out, dtype=_np.float32)).all()


def test_morpho_seeds_cover_canvas_at_step_zero():
    from app.liquid_morpho import morpho_field

    field = morpho_field(256, 256, preset="coral", seed=0xBEEF, steps=0)
    coverage = float((field > 0.5).mean())
    assert 0.02 < coverage < 0.08


def test_morpho_field_covers_canvas():
    from app.liquid_morpho import morpho_field

    field = morpho_field(256, 256, preset="coral", seed=0xBEEF, steps=200)
    assert float((field > 0.2).mean()) > 0.15


def test_morpho_visible_on_flat_gray():
    import numpy as _np

    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((128, 128, 128), 160, 160), 1.0, progress=None)
    diff = _np.abs(_np.asarray(out, dtype=_np.int16) - 128)
    assert float((diff > 8).mean()) > 0.20


def test_morpho_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="m", pre_morpho=0.7, pre_morpho_preset="mitosis", morpho_seed=11)
    back = Preset.from_dict(p.to_dict())
    assert (back.pre_morpho, back.pre_morpho_preset, back.morpho_seed) == (0.7, "mitosis", 11)


def test_morpho_off_is_legacy_render():
    from app.pipeline import RenderSpec, render_spec
    spec_off = RenderSpec(method="bayer4", palette_name="SLIME", pre_morpho=0.0)
    spec_plain = RenderSpec(method="bayer4", palette_name="SLIME")
    assert render_spec(_timg(), spec_off).tobytes() == render_spec(_timg(), spec_plain).tobytes()


def test_morpho_golden_small():
    import hashlib

    from app.liquid_morpho import liquid_morpho

    out = liquid_morpho(_tsolid((90, 60, 120), 24, 24), 1.0,
                        preset="coral", seed=0xBEEF, progress=None)
    assert hashlib.sha256(out.tobytes()).hexdigest() == "a4ccf419937e2a985508829500d4c7c800298a0ac73097b67dad480b7db9d134"


def test_morpho_widgets_drive_params(window):
    import pytest
    window.sld_morpho.setValue(70)
    assert window.current_params().pre_morpho == pytest.approx(0.7)


def test_morpho_progress_moves_and_returns():
    from app.liquid_morpho import liquid_morpho

    a = liquid_morpho(_timg(), 1.0, preset="coral", progress=0.0)
    b = liquid_morpho(_timg(), 1.0, preset="coral", progress=0.5)
    assert a.tobytes() != b.tobytes()


def test_morpho_anim_deterministic():
    from app.liquid_morpho import liquid_morpho

    kw = dict(amount=1.0, preset="labyrinth", seed=3)
    assert liquid_morpho(_timg(), progress=0.25, **kw).tobytes() == liquid_morpho(_timg(), progress=0.25, **kw).tobytes()


def test_morpho_gif_frames_move_and_mirror():
    from app.anim.frames import gif_frames
    from app.presets import Preset
    base = dict(name="m", method="bayer4", palette="SLIME", morpho_seed=5, gif_pingpong=True)
    on = gif_frames(_timg(64, 48), Preset(**base, pre_morpho=0.8), 4)
    off = gif_frames(_timg(64, 48), Preset(**base, pre_morpho=0.0), 4)
    assert len(on) == 4 * 2 - 2 == len(off)
    assert [f.tobytes() for f in on] != [f.tobytes() for f in off]
    assert on[-1].tobytes() == on[1].tobytes()  # ping-pong mirror closes the loop


# ---- ink core (Task 4): Stable-Fluids Navier-Stokes ink, still. ----


def test_ink_amount_zero_is_identity():
    from app.liquid_ink import liquid_ink

    im = _timg()
    assert liquid_ink(im, 0.0).tobytes() == im.tobytes()


def test_ink_deterministic_and_seed_varies():
    from app.liquid_ink import liquid_ink

    kw = dict(amount=1.0, progress=None)
    a, b = liquid_ink(_timg(), seed=1, **kw), liquid_ink(_timg(), seed=1, **kw)
    c = liquid_ink(_timg(), seed=2, **kw)
    assert a.tobytes() == b.tobytes() and a.tobytes() != c.tobytes()


def test_ink_gray_stays_gray():
    from app.liquid_ink import liquid_ink

    out = liquid_ink(_tsolid((128, 128, 128)), 1.0, progress=None)
    assert all(r == gg == b for r, gg, b in out.get_flattened_data())


def test_bake_photo_returns_premultiplied_color():
    import numpy as np
    from app.liquid_ink import _bake
    red = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
    dye, pig, _, _ = _bake(64, 64, 7, 20, splats=1,
                           splat_colors=red, ink_color="photo")
    assert dye.shape == (64, 64)
    assert pig is not None and pig.shape == (64, 64, 3)
    on = dye > 1e-6
    assert on.any()
    assert float(pig[..., 0][on].min()) > 0.0
    assert float(np.abs(pig[..., 1:][on]).max()) == 0.0


def test_bake_scalar_path_stays_scalar():
    from app.liquid_ink import _bake
    dye, pig, oy, ox = _bake(48, 48, 3, 20)
    assert dye.shape == (48, 48)
    assert pig is None and oy is None and ox is None


def test_bake_photo_continuation_bitwise():
    import numpy as np
    from app.liquid_ink import _bake, _reset_state_cache
    colors = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
    _reset_state_cache()
    _bake(64, 64, 7, 20, splats=1, splat_colors=colors, ink_color="photo")
    got, _, _, _ = _bake(64, 64, 7, 50, splats=1, splat_colors=colors,
                         ink_color="photo")
    _reset_state_cache()
    want, _, _, _ = _bake(64, 64, 7, 50, splats=1, splat_colors=colors,
                          ink_color="photo")
    assert got.tobytes() == want.tobytes()


def test_bake_photo_cache_is_isolated_by_color():
    import numpy as np
    from app.liquid_ink import _bake, _reset_state_cache
    red = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
    blue = np.array([[0.0, 0.0, 1.0]], dtype=np.float32)
    _reset_state_cache()
    _bake(64, 64, 7, 20, splats=1, splat_colors=red, ink_color="photo")
    got, _, _, _ = _bake(64, 64, 7, 50, splats=1, splat_colors=blue,
                         ink_color="photo")
    _reset_state_cache()
    want, _, _, _ = _bake(64, 64, 7, 50, splats=1, splat_colors=blue,
                          ink_color="photo")
    assert got.tobytes() == want.tobytes()


def _bicolor(w=64, h=64):
    from PIL import Image
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = (200, 30, 30) if x < w // 2 else (30, 30, 200)
    return im


def test_ink_color_photo_is_lighter_than_black_on_flat():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _tsolid((220, 140, 70), 64, 64)
    photo = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="photo"), dtype=np.float32)
    black = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="black"), dtype=np.float32)
    assert float(photo.mean()) > float(black.mean()) + 5.0
    assert float(photo[..., 0].mean()) > float(photo[..., 2].mean())


def test_ink_color_photo_matches_shadow_on_flat():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _tsolid((220, 140, 70), 64, 64)
    photo = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="photo"), dtype=np.float32)
    shadow = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="shadow"), dtype=np.float32)
    assert float(np.abs(photo - shadow).max()) <= 1.0


def test_ink_color_photo_differs_from_shadow_on_split():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _bicolor()
    photo = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="photo"), dtype=np.float32)
    shadow = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="shadow"), dtype=np.float32)
    assert float(np.abs(photo - shadow).mean()) > 0.5


def test_ink_color_photo_cache_isolated_by_image():
    from app.liquid_ink import _reset_state_cache, liquid_ink
    red = _tsolid((200, 30, 30), 64, 64)
    blue = _tsolid((30, 30, 200), 64, 64)
    _reset_state_cache()
    liquid_ink(red, 1.0, progress=0.2, ink_color="photo")
    got = liquid_ink(blue, 1.0, progress=0.5, ink_color="photo")
    _reset_state_cache()
    want = liquid_ink(blue, 1.0, progress=0.5, ink_color="photo")
    assert got.tobytes() == want.tobytes()


def test_ink_color_neutral_flat_stays_gray():
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_tsolid((128, 128, 128), 64, 64), 1.0,
                     progress=None, ink_color="photo")
    assert all(r == g == b for r, g, b in out.get_flattened_data())


def test_ink_color_amount_zero_identity():
    from app.liquid_ink import liquid_ink
    im = _timg()
    assert liquid_ink(im, 0.0, ink_color="photo") is im


def test_ink_color_photo_respects_walls():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg(96, 96)
    wall = np.zeros((96, 96), dtype=bool)
    wall[:, :48] = True
    out = np.asarray(liquid_ink(src, 1.0, progress=None, ink_color="photo",
                                walls=wall))
    assert np.array_equal(out[:, :48], np.asarray(src)[:, :48])


def test_ink_color_photo_deform_composes():
    from app.liquid_ink import liquid_ink
    src = _timg()
    still = liquid_ink(src, 1.0, progress=None, ink_color="photo", deform=0.0)
    moved = liquid_ink(src, 1.0, progress=None, ink_color="photo", deform=0.8)
    assert still.tobytes() != moved.tobytes()


def test_ink_color_unknown_mode_uses_default():
    from app.liquid_ink import _INK_COLOR_MODE, liquid_ink
    a = liquid_ink(_timg(), 1.0, progress=None, ink_color="nope")
    b = liquid_ink(_timg(), 1.0, progress=None, ink_color=_INK_COLOR_MODE)
    assert a.tobytes() == b.tobytes()


def test_ink_color_black_keeps_current_golden():
    import hashlib
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_tsolid((90, 60, 120), 24, 24), 1.0, seed=0x1CE,
                     progress=None, ink_color="black")
    assert hashlib.sha256(out.tobytes()).hexdigest() == (
        "feec9a4d1395889e6535d080e90d6ce306d1b1f357fd0146cf20bec805399f5e")


def test_ink_walls_from_edges():
    import numpy as _np

    from app.liquid_ink import ink_walls

    flat = _np.full((16, 16), 128.0, dtype=_np.float32)
    assert ink_walls(flat).dtype == bool and not ink_walls(flat).any()
    step = _np.zeros((16, 16), dtype=_np.float32)
    step[:, 8:] = 255.0
    assert ink_walls(step).any()


def test_ink_walls_block_flow():
    import numpy as _np

    from app.liquid_ink import ink_dye

    h, w = 24, 48
    walls = _np.zeros((h, w), dtype=bool)
    walls[:, 24] = True
    dye = ink_dye(h, w, seed=1350, steps=60, splats=6, walls=walls)  # seed pinned: splats fall left of the wall
    assert _np.isfinite(dye).all()
    left = float((dye[:, :24] ** 2).sum())
    right = float((dye[:, 25:] ** 2).sum())
    assert left > 0.0 and right < 0.01 * left


def test_ink_walls_block_flow_negative_control():
    import numpy as _np

    from app.liquid_ink import ink_dye

    h, w = 24, 48
    walls = _np.zeros((h, w), dtype=bool)
    walls[:, 24] = True
    dye_walled = ink_dye(h, w, seed=1350, steps=60, splats=6, walls=walls)
    dye_open = ink_dye(h, w, seed=1350, steps=60, splats=6, walls=None)
    right_walled = float((dye_walled[:, 25:] ** 2).sum())
    right_open = float((dye_open[:, 25:] ** 2).sum())
    assert right_open > 0.0
    assert right_walled < 0.01 * right_open


def test_ink_tiny_canvas_finite():
    import numpy as _np

    from app.liquid_ink import liquid_ink

    out = liquid_ink(_tsolid((200, 50, 90), 4, 4), 1.0, progress=None)
    assert out.size == (4, 4) and _np.isfinite(
        _np.asarray(out, dtype=_np.float32)).all()


def test_ink_bad_seed_coerced():
    from app.liquid_ink import liquid_ink

    a = liquid_ink(_timg(), 1.0, seed=2**40, progress=None)
    assert a.tobytes() == liquid_ink(_timg(), 1.0, seed=2**40, progress=None).tobytes()


def test_ink_odd_canvas_shape():
    from app.liquid_ink import liquid_ink

    out = liquid_ink(_tsolid((90, 60, 120), 97, 61), 1.0, progress=None)
    assert out.size == (97, 61)


def _ink_alpha(dye):
    """Robust dye -> pigment alpha, matching the engine's percentile intent."""
    import numpy as _np

    lo = float(_np.percentile(dye, 2.0))
    hi = float(_np.percentile(dye, 99.5))
    return _np.clip((dye - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def _component_areas(mask):
    """4-connected component areas (test-only, no scipy)."""
    import numpy as _np

    seen = _np.zeros(mask.shape, dtype=bool)
    areas = []
    h, w = mask.shape
    ys, xs = _np.nonzero(mask)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if seen[y0, x0]:
            continue
        stack = [(y0, x0)]
        seen[y0, x0] = True
        area = 0
        while stack:
            y, x = stack.pop()
            area += 1
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        areas.append(area)
    return sorted(areas, reverse=True)


def test_ink_darkens_light_background():
    import numpy as _np

    from app.liquid_ink import liquid_ink

    base = _tsolid((225, 225, 225), 96, 96)
    out = _np.asarray(liquid_ink(base, 1.0, progress=None), dtype=_np.float32)
    assert float(out.mean()) < 225.0 - 5.0
    assert float(out.min()) < 150.0


def test_ink_has_filament_structure():
    import numpy as _np

    from app.liquid_ink import ink_dye

    alpha = _ink_alpha(ink_dye(160, 160, 0x1CE, 60))
    gy, gx = _np.gradient(alpha)
    grad = _np.hypot(gx, gy)
    assert float(grad.mean()) > 0.02
    assert float((grad > 0.05).mean()) > 0.08


def test_ink_is_not_a_single_blob():
    from app.liquid_ink import ink_dye

    alpha = _ink_alpha(ink_dye(160, 160, 0x1CE, 60))
    mask = alpha > 0.5
    assert 0.08 < float(mask.mean()) < 0.60
    areas = [a for a in _component_areas(mask) if a >= 8]
    assert len(areas) >= 4
    # The filament default keeps one dominant mass below 80% of the mask,
    # so the test still rejects a single-blob look without pinning the
    # exact mass split of an approved candidate.
    assert float(areas[0]) / float(mask.sum()) < 0.80


def test_ink_does_not_derive_walls_from_photo(monkeypatch):
    import numpy as _np

    import app.liquid_ink as ink

    calls = []

    def spy(luma):
        calls.append(1)
        return _np.zeros(_np.asarray(luma).shape, dtype=bool)

    monkeypatch.setattr(ink, "ink_walls", spy)
    ink.liquid_ink(_timg(48, 40), 1.0, progress=None)
    assert calls == []


def test_ink_field_covers_canvas():
    from app.liquid_ink import ink_dye

    dye = ink_dye(224, 224, 0x1CE, 60)
    field = _ink_alpha(dye)
    assert 0.08 < float((field > 0.2).mean()) < 0.60


def test_ink_preset_roundtrip():
    from app.presets import Preset
    p = Preset(name="i", pre_ink=0.6, ink_seed=9)
    back = Preset.from_dict(p.to_dict())
    assert (back.pre_ink, back.ink_seed) == (0.6, 9)


def test_ink_off_is_legacy_render():
    from app.pipeline import RenderSpec, render_spec
    spec_off = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0)
    assert render_spec(_timg(), spec_off).tobytes() == render_spec(_timg(), RenderSpec(method="bayer4", palette_name="SLIME")).tobytes()


def test_ink_golden_small():
    import hashlib
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_tsolid((90, 60, 120), 24, 24), 1.0, seed=0x1CE, progress=None)
    assert hashlib.sha256(out.tobytes()).hexdigest() == "2a82dc461447a671780e5420832fb98f76d31fa31738dc0745db80910daec1a3"


# ---- ink deform (dic-2026): the flow drags the photo itself. ----

def test_ink_deform_zero_matches_current_golden():
    import hashlib
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_tsolid((90, 60, 120), 24, 24), 1.0, seed=0x1CE,
                     progress=None, deform=0.0)
    assert hashlib.sha256(out.tobytes()).hexdigest() == (
        "2a82dc461447a671780e5420832fb98f76d31fa31738dc0745db80910daec1a3")


def test_ink_deform_moves_image():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg()
    still = liquid_ink(src, 1.0, progress=None, deform=0.0)
    moved = liquid_ink(src, 1.0, progress=None, deform=1.0)
    assert moved.tobytes() != still.tobytes()
    diff = np.abs(np.asarray(moved, dtype=np.int16)
                  - np.asarray(still, dtype=np.int16))
    assert float(diff.mean()) > 2.0


def test_ink_deform_identity_and_clamp():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg()
    assert liquid_ink(src, 0.0, deform=1.0) is src
    for d in (-1.0, 2.0):
        out = np.asarray(liquid_ink(src, 1.0, deform=d))
        assert out.shape == (40, 48, 3)
        assert np.isfinite(out).all()


def test_ink_deform_continuation_bitwise():
    from app.liquid_ink import _reset_state_cache, liquid_ink
    img = _timg(64, 64)
    _reset_state_cache()
    liquid_ink(img, 1.0, progress=0.2, deform=0.6)
    long = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    _reset_state_cache()
    want = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    assert long.tobytes() == want.tobytes()


def test_ink_deform_cache_switch_is_clean():
    from app.liquid_ink import _reset_state_cache, liquid_ink
    img = _timg(64, 64)
    _reset_state_cache()
    liquid_ink(img, 1.0, progress=0.2, deform=0.0)
    got = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    _reset_state_cache()
    want = liquid_ink(img, 1.0, progress=0.5, deform=0.6)
    assert got.tobytes() == want.tobytes()


def test_ink_deform_respects_walls():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg(96, 96)
    wall = np.zeros((96, 96), dtype=bool)
    wall[:, :48] = True
    out = np.asarray(liquid_ink(src, 1.0, progress=None, deform=1.0,
                                walls=wall))
    base = np.asarray(src)
    assert np.array_equal(out[:, :48], base[:, :48])


def test_ink_deform_non_square():
    import numpy as np
    from app.liquid_ink import liquid_ink
    src = _timg(80, 48)
    out = np.asarray(liquid_ink(src, 1.0, progress=None, deform=1.0,
                                dye_side=32))
    assert out.shape == (48, 80, 3)
    assert np.isfinite(out).all()


def test_ink_deform_extreme_flow_is_finite():
    import numpy as np
    from app.liquid_ink import liquid_ink
    out = liquid_ink(_timg(64, 64), 1.0, progress=None, deform=1.0,
                     flow=2.5, cfl=3.0, vorticity=0.0)
    assert np.isfinite(np.asarray(out)).all()


def test_ink_deform_from_preset_and_meta():
    from app.pipeline import RenderSpec
    from app.presets import Preset
    p = Preset(name="ink", pre_ink=0.6, ink_deform=0.7)
    s = RenderSpec.from_preset(p)
    assert s.ink_deform == 0.7
    assert s.meta()["liquids"]["ink_deform"] == 0.7


def test_ink_off_ignores_deform():
    from app.pipeline import RenderSpec, render_spec
    base = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0)
    tuned = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0,
                       ink_deform=1.0)
    assert render_spec(_timg(), tuned).tobytes() == render_spec(_timg(), base).tobytes()


def test_ink_progress_moves():
    from app.liquid_ink import liquid_ink
    a = liquid_ink(_timg(), 1.0, progress=0.0)
    assert a.tobytes() != liquid_ink(_timg(), 1.0, progress=0.5).tobytes()


def test_ink_widgets_drive_params(window):
    import pytest
    window.sld_ink.setValue(60)  # follows sld_morpho convention
    assert window.current_params().pre_ink == pytest.approx(0.6)


def test_ink_widgets_drive_new_params(window):
    import pytest
    window.sld_ink_scale.setValue(180)
    window.sld_ink_density.setValue(80)
    window.sld_ink_flow.setValue(40)
    window.spn_ink_splats.setValue(20)
    window.spn_ink_pressure.setValue(36)
    window.cmb_ink_vel_side.setCurrentText("160")
    p = window.current_params()
    assert p.ink_scale == pytest.approx(1.8)
    assert p.ink_density == pytest.approx(0.8)
    assert p.ink_flow == pytest.approx(0.4)
    assert p.ink_splats == 20 and p.ink_pressure == 36
    assert p.ink_vel_side == 160


def test_ink_deform_widget_drives_param(window):
    import pytest
    assert window.sld_ink_deform.value() == 50
    window.sld_ink_deform.setValue(70)
    assert window.current_params().ink_deform == pytest.approx(0.7)


# ---- ink parameters (dic-2026): curated look + advanced solver knobs. ----


def test_ink_params_clamp_bad_values():
    from app.liquid_ink import ink_dye

    d = ink_dye(16, 16, 3, 10, splats=0, spread=0, scale=0.0, flow=-1.0,
                swirl=-1.0, cfl=0.0, pressure=0, vel_side=0, detail=None)
    assert d.shape == (16, 16)
    assert np.isfinite(d).all()


def test_ink_scale_changes_field():
    from app.liquid_ink import ink_dye

    a = ink_dye(96, 96, 11, 60, scale=0.4)
    b = ink_dye(96, 96, 11, 60, scale=2.0)
    assert a.tobytes() != b.tobytes()


def test_ink_flow_swirl_change_field():
    from app.liquid_ink import ink_dye

    base = ink_dye(96, 96, 11, 60)
    assert base.tobytes() != ink_dye(96, 96, 11, 60, flow=2.2).tobytes()
    assert base.tobytes() != ink_dye(96, 96, 11, 60, swirl=0.0).tobytes()


def test_ink_splats_and_spread_change_plan():
    from app.liquid_ink import ink_dye

    base = ink_dye(96, 96, 11, 60)
    assert base.tobytes() != ink_dye(96, 96, 11, 60, splats=4).tobytes()
    assert base.tobytes() != ink_dye(96, 96, 11, 60, spread=6).tobytes()


def test_ink_advanced_params_change_field():
    from app.liquid_ink import ink_dye

    # 192 lets vel_side 96 / 128 / 160 resolve to different velocity grids.
    base = ink_dye(192, 192, 11, 60)
    for kw in ({"vorticity": 0.0}, {"vorticity": 40.0},
               {"vel_diss": 0.0}, {"vel_diss": 0.9},
               {"dye_diss": 0.0}, {"dye_diss": 0.9},
               {"dye_gain": 1.0}, {"dye_gain": 5.0},
               {"splat_sigma": 0.3}, {"splat_sigma": 1.5},
               {"pressure": 8}, {"pressure": 48},
               {"cfl": 0.5}, {"cfl": 2.5},
               {"vel_side": 96}, {"vel_side": 160}):
        assert base.tobytes() != ink_dye(192, 192, 11, 60, **kw).tobytes(), kw


def test_ink_density_changes_alpha():
    from app.liquid_ink import liquid_ink

    base = _tsolid((200, 200, 200), 96, 96)
    light = liquid_ink(base, 1.0, progress=None, density=0.1)
    heavy = liquid_ink(base, 1.0, progress=None, density=0.9)
    assert np.asarray(heavy).mean() < np.asarray(light).mean()


def test_ink_detail_changes_sharpness():
    from app.liquid_ink import ink_dye

    soft = ink_dye(96, 96, 11, 60, detail=0.0)
    crisp = ink_dye(96, 96, 11, 60, detail=1.0)
    gs = np.hypot(*np.gradient(_ink_alpha(soft))).mean()
    gc = np.hypot(*np.gradient(_ink_alpha(crisp))).mean()
    assert gc > gs


def test_ink_continuation_with_params_is_bitwise_identical():
    from app.liquid_ink import _reset_state_cache, ink_dye

    kw = dict(splats=20, spread=25, scale=1.3, flow=1.4, swirl=0.7,
              vorticity=30.0, vel_diss=0.1, dye_diss=0.2, dye_gain=3.0,
              splat_sigma=1.0, pressure=32, cfl=1.5, vel_side=160)
    _reset_state_cache()
    ink_dye(64, 64, 5, 60, **kw)
    mid = ink_dye(64, 64, 5, 25, **kw)
    _reset_state_cache()
    want = ink_dye(64, 64, 5, 25, **kw)
    assert mid.tobytes() == want.tobytes()


def test_ink_cache_not_poisoned_by_other_params():
    from app.liquid_ink import _reset_state_cache, ink_dye

    _reset_state_cache()
    ink_dye(64, 64, 5, 60, scale=1.4)
    got = ink_dye(64, 64, 5, 25, scale=0.7)
    _reset_state_cache()
    want = ink_dye(64, 64, 5, 25, scale=0.7)
    assert got.tobytes() == want.tobytes()


INK_NEW_DEFAULTS = {
    "ink_scale": 1.0, "ink_flow": 1.15, "ink_swirl": 1.0,
    "ink_density": 0.5, "ink_splats": 12, "ink_spread": 30,
    "ink_detail": 0.35, "ink_vorticity": 20.0, "ink_vel_diss": 0.18,
    "ink_dye_diss": 0.24, "ink_dye_gain": 2.5, "ink_splat_sigma": 0.8,
    "ink_pressure": 24, "ink_cfl": 1.2, "ink_vel_side": 128,
    "ink_dye_side": 512, "ink_deform": 0.5,
}


def test_ink_params_preset_defaults():
    from app.presets import Preset

    p = Preset(name="ink-defaults")
    for k, v in INK_NEW_DEFAULTS.items():
        assert getattr(p, k) == v


def test_ink_params_preset_roundtrip():
    from app.presets import Preset

    p = Preset(name="ink", **{k: v for k, v in INK_NEW_DEFAULTS.items()
                              if k not in ("ink_scale", "ink_splats", "ink_vel_side")},
               ink_scale=1.7, ink_splats=20, ink_vel_side=160)
    back = Preset.from_dict(p.to_dict())
    for k in INK_NEW_DEFAULTS:
        assert getattr(back, k) == getattr(p, k)


def test_ink_params_legacy_dict_uses_defaults():
    from app.presets import Preset

    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    for k, v in INK_NEW_DEFAULTS.items():
        assert getattr(p, k) == v


def test_ink_params_meta_roundtrip():
    from app.preset_store import preset_from_metadata
    from app.presets import Preset

    p = Preset(name="ink", pre_ink=0.6, ink_scale=1.4, ink_density=0.7,
               ink_splats=18, ink_vel_side=160, ink_dye_side=640)
    back = preset_from_metadata({"params": p.meta()})
    for k in ("ink_scale", "ink_density", "ink_splats", "ink_vel_side", "ink_dye_side"):
        assert getattr(back, k) == getattr(p, k)


def test_ink_params_from_preset_and_meta():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    p = Preset(name="ink", pre_ink=0.5, ink_scale=1.6, ink_flow=0.8,
               ink_swirl=1.4, ink_density=0.75, ink_splats=18,
               ink_spread=20, ink_detail=0.6, ink_vorticity=35.0,
               ink_vel_diss=0.1, ink_dye_diss=0.22, ink_dye_gain=3.5,
               ink_splat_sigma=1.1, ink_pressure=36, ink_cfl=2.0,
               ink_vel_side=160, ink_dye_side=640)
    s = RenderSpec.from_preset(p)
    for k in INK_NEW_DEFAULTS:
        assert getattr(s, k) == getattr(p, k)
    liq = s.meta()["liquids"]
    for k in INK_NEW_DEFAULTS:
        assert liq[k] == getattr(p, k)


def test_ink_off_ignores_new_params():
    from app.pipeline import RenderSpec, render_spec

    base = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0)
    tuned = RenderSpec(method="bayer4", palette_name="SLIME", pre_ink=0.0,
                       ink_scale=2.0, ink_density=1.0, ink_splats=24,
                       ink_vel_side=160, ink_dye_side=640)
    assert render_spec(_timg(), tuned).tobytes() == render_spec(_timg(), base).tobytes()


# ---- morpho/ink full-random flags (dic-2026): standard plumbing + anim. ----


def test_random_flags_default_off_and_roundtrip():
    from app.presets import Preset
    p = Preset(name="r")
    assert p.morpho_random is False and p.ink_random is False
    p2 = Preset(name="r", morpho_random=True, ink_random=True)
    back = Preset.from_dict(p2.to_dict())
    assert back.morpho_random is True and back.ink_random is True


def test_random_flags_meta_roundtrip():
    from app.preset_store import preset_from_metadata
    from app.presets import Preset
    p = Preset(name="r", pre_morpho=0.5, pre_ink=0.5,
               morpho_random=True, ink_random=True)
    back = preset_from_metadata({"params": p.meta()})
    assert back.morpho_random is True and back.ink_random is True


def test_random_flags_legacy_dict_defaults_off():
    from app.presets import Preset
    d = {"name": "old", "method": "bayer4", "palette": "SLIME"}
    p = Preset.from_dict(d)
    assert p.morpho_random is False and p.ink_random is False


def test_morpho_random_still_ignores_flag():
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    off = RenderSpec.from_preset(Preset(name="r", pre_morpho=0.8, morpho_seed=7))
    on = RenderSpec.from_preset(Preset(name="r", pre_morpho=0.8, morpho_seed=7,
                                       morpho_random=True))
    assert render_spec(_timg(), off).tobytes() == render_spec(_timg(), on).tobytes()


def test_random_flags_anim_frames_differ():
    from app.anim.frames import gif_frames
    from app.presets import Preset
    for kw, seed_attr in (({"pre_morpho": 0.8}, "morpho_seed"),
                          ({"pre_ink": 0.8}, "ink_seed")):
        flag = "morpho_random" if "pre_morpho" in kw else "ink_random"
        on = gif_frames(_timg(64, 48), Preset(name="r", method="bayer4",
                        palette="SLIME", **{seed_attr: 5, flag: True}, **kw), 4)
        assert len({f.tobytes() for f in on}) == len(on)


# ---- sim continuation cache (Task 3): forward snapshots, bitwise-identical. ----


def test_morpho_continuation_is_bitwise_identical():
    from app.liquid_morpho import _reset_state_cache, morpho_field
    _reset_state_cache()
    a = morpho_field(64, 64, "coral", 7, 120)
    _reset_state_cache()
    morpho_field(64, 64, "coral", 7, 60)
    b = morpho_field(64, 64, "coral", 7, 120)
    assert a.tobytes() == b.tobytes()


def test_morpho_pingpong_backward_is_bitwise_identical():
    from app.liquid_morpho import _reset_state_cache, morpho_field
    frames = (96, 108, 120, 108)
    _reset_state_cache()
    morpho_field(64, 64, "coral", 7, 120)  # leave later snapshots present
    back = [morpho_field(64, 64, "coral", 7, n) for n in frames]
    for got, n in zip(back, frames):
        # Independent oracle: from-zero output, cache reset for every frame.
        _reset_state_cache()
        want = morpho_field(64, 64, "coral", 7, n)
        assert got.tobytes() == want.tobytes()


def test_morpho_cache_hit_advances_without_reinit():
    import app.liquid_morpho as morpho
    from app.liquid_morpho import _reset_state_cache, morpho_field

    _reset_state_cache()
    a = morpho_field(64, 64, "coral", 7, 60)
    key = (*morpho.MORPHO_PRESETS["coral"], 64, 64, 7)
    assert key in morpho._STATE
    assert 60 in [steps for steps, _ in morpho._STATE[key]]
    b = morpho_field(64, 64, "coral", 7, 60)  # same n: cache hit, same bytes
    assert a.tobytes() == b.tobytes()
    primed = morpho_field(64, 64, "coral", 7, 120)  # continues from 60
    _reset_state_cache()
    fresh = morpho_field(64, 64, "coral", 7, 120)
    assert primed.tobytes() == fresh.tobytes()


def test_ink_continuation_is_bitwise_identical():
    from app.liquid_ink import _reset_state_cache, ink_dye
    _reset_state_cache()
    a = ink_dye(64, 64, 5, 60)
    _reset_state_cache()
    ink_dye(64, 64, 5, 30)
    b = ink_dye(64, 64, 5, 60)
    assert a.tobytes() == b.tobytes()
    # A mid-run resume must not read a snapshot mutated by later injections.
    # splats=20 schedules an injection at step 21, right after the step-20 one.
    _reset_state_cache()
    ink_dye(64, 64, 5, 60, splats=20)
    c = ink_dye(64, 64, 5, 25, splats=20)
    _reset_state_cache()
    want = ink_dye(64, 64, 5, 25, splats=20)
    assert c.tobytes() == want.tobytes()


def test_cache_key_isolated_by_params():
    from app.liquid_morpho import _reset_state_cache, morpho_field
    _reset_state_cache()
    a = morpho_field(64, 64, "coral", 7, 80)
    morpho_field(64, 64, "mitosis", 7, 80)  # different preset must not poison
    b = morpho_field(64, 64, "coral", 7, 80)
    assert a.tobytes() == b.tobytes()


# ---- shared liquid helpers (cleanup Task 2): peak/blob/cache. ----


def test_peak_frac_none_is_quarter():
    from app.liquid_fields import peak_frac
    assert peak_frac(None) == 0.25
    assert peak_frac(0.5) == 0.5
    assert peak_frac(0.0) == 0.0


def test_blob_phase_matches_hand_triplet():
    from app.liquid_fields import blob_field, blob_phase, orbit_centers, sample_blobs
    h, w, n, seed, frac = 32, 40, 4, 99, 0.25
    centers, radii, phi = sample_blobs(h, w, n, int(seed))
    centers = orbit_centers(centers, phi, float(min(h, w)), frac)
    want = blob_field(h, w, centers, radii)
    got = blob_phase(h, w, n, seed, frac)
    assert np.array_equal(got, want)


def test_continuation_cache_hit_miss_and_eviction():
    from app.liquid_fields import ContinuationCache
    cache = ContinuationCache(stride=10, max_snapshots=2, max_keys=1)
    assert cache.lookup("k", 20) == (None, 0)
    cache.store("k", [(10, "s10"), (20, "s20")])
    assert cache.lookup("k", 20) == ("s20", 20)
    assert cache.lookup("k", 15) == ("s10", 10)
    cache.store("k", [(30, "s30")])  # cap: keep 2 newest
    assert cache.lookup("k", 30) == ("s30", 30)
    assert cache.lookup("k", 25) == ("s20", 20)
    cache.store("other", [(5, "x")])  # max_keys=1: evicts "k"
    assert cache.lookup("k", 20) == (None, 0)
    assert cache.lookup("other", 5) == ("x", 5)
    cache.reset()
    assert cache.lookup("other", 5) == (None, 0)


def test_liquid_ink_byte_identical_with_grid_cache():
    from PIL import Image as _Img
    from app import liquid_ink as li

    g1 = li._grids(5, 7)
    g2 = li._grids(5, 7)
    assert g1[0] is g2[0] and g1[1] is g2[1]
    assert not g1[0].flags.writeable and not g1[1].flags.writeable
    e1 = li._deform_edge(8, 9)
    e2 = li._deform_edge(8, 9)
    assert e1 is e2 and not e1.flags.writeable
    img = _Img.new("RGB", (32, 24), (90, 60, 120))
    li._reset_state_cache()
    a = li.liquid_ink(img, 0.5, seed=7, progress=None)
    li._reset_state_cache()
    b = li.liquid_ink(img, 0.5, seed=7, progress=None)
    assert a.tobytes() == b.tobytes()
    assert li._grids(5, 7)[0] is not g1[0]
