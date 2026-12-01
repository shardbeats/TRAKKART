"""LIQUID mix: frozen Water+Oil two-phase relief (v2.17).

Pure numpy, no app.* imports. No color ops: the oil reads as relief
and meniscus over the caller's own pixels (palette owns the color).
"""

from __future__ import annotations

import numpy as np

from app.liquid_mix import MOTOR_OIL, WATER_OIL, liquid_mix, liquid_motor_oil


def _img(h=48, w=48, seed=7):
    return np.random.default_rng(seed).integers(0, 256, (h, w, 3)).astype(np.uint8)


def _recipe(**over):
    d = dict(WATER_OIL)
    d.update(over)
    amount = d.pop("amount")
    kw = {k: d[k] for k in ("blobs", "thresh", "edge")}  # optics stay frozen in the module recipe
    return amount, kw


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
    img = Img.fromarray(_img())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    assert base.tobytes() == render_spec(img, RenderSpec.from_preset(
        Preset(name="b", liquid_method="water"))).tobytes()


def test_mix_hook_oil_changes_render():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img())
    base = render_spec(img, RenderSpec.from_preset(Preset(name="b")))
    oiled = render_spec(img, RenderSpec.from_preset(
        Preset(name="b", liquid_method="water_oil")))
    assert oiled.tobytes() != base.tobytes()


def test_mix_still_is_peak():
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img())
    p = Preset(name="b", liquid_method="water_oil")
    still = render_spec(img, RenderSpec.from_preset(p))
    frac = render_spec(img, RenderSpec.from_preset(p, liquid_progress=0.25))
    assert still.tobytes() == frac.tobytes()


def test_mix_anim_frames_oil_and_deterministic():
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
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
    assert spec.liquid_progress != 0.0  # linear remaps the joint (loop-safe)


def test_mix_hold_zero_is_legacy():
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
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
    img = Img.fromarray(_img(64, 64))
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
    assert p.liquid_method == "water"  # dormant default, no selector


def test_lens_keys_frozen():
    import app.liquid_mix as mx

    assert (mx.WATER_OIL["k"], mx.WATER_OIL["slope"], mx.WATER_OIL["f0"],
            mx.WATER_OIL["glint_pow"], mx.WATER_OIL["glint_gain"]) == \
        (18.0, 3.0, 0.05, 180.0, 1.2)


def test_lens_refracts(monkeypatch):
    import app.liquid_mix as mx

    arr = _img(64, 64)
    amount, kw = _recipe()
    bent = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    monkeypatch.setitem(mx.WATER_OIL, "k", 0.0)
    flat = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    assert bent.tobytes() != flat.tobytes()
    diff = np.abs(bent.astype(np.int32) - flat.astype(np.int32)).mean()
    assert diff > 1.0  # k displaces pixels inside the mask


def test_lens_glint_present():
    arr = _img(64, 64)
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

    arr = _img(64, 64)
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
    arr = _img()
    amount, kw = _motor_kw()
    assert liquid_motor_oil(arr, 0.0, progress=None, seed=21, **kw).tobytes() == arr.tobytes()


def test_motor_deterministic():
    arr = _img()
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=None, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=None, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_motor_loop():
    arr = _img()
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=0.0, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=1.0, seed=21, **kw)
    assert a.tobytes() == b.tobytes()


def test_motor_none_is_peak():
    arr = _img()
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

    arr = _img(64, 64)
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
    arr = _img(64, 64)
    amount, kw = _recipe()
    a = liquid_mix(arr, amount, progress=None, seed=21, **kw)
    m_amount, m_kw = _motor_kw()
    b = liquid_motor_oil(arr, m_amount, progress=None, seed=21, **m_kw)
    assert a.tobytes() != b.tobytes()


def test_motor_sheen_flows():
    # the rainbow travels: mid-loop differs from the joint inside the ring
    arr = _img(64, 64)
    amount, kw = _motor_kw()
    a = liquid_motor_oil(arr, amount, progress=0.0, seed=21, **kw)
    b = liquid_motor_oil(arr, amount, progress=0.5, seed=21, **kw)
    assert a.tobytes() != b.tobytes()
    diff = np.abs(a.astype(np.int32) - b.astype(np.int32)).max(axis=-1)
    assert diff.max() >= 8  # hue rotation moves tones, not just positions


def test_liquid_joint_is_clean():
    # MORPH rule: the joint frame is the clean image (env 0 kills all
    # liquid amounts); mid-loop is deformed. Stills (env None) keep peak.
    from PIL import Image as Img
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset
    img = Img.fromarray(_img())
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
    img = Img.fromarray(_img(64, 64))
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
    img = Img.fromarray(_img(64, 64))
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
    img = Img.fromarray(_img(64, 64))
    wet = Preset(name="w", pre_warp=30.0, pre_goo=0.8, pre_caustic=0.5,
                 liquid_speed=2, liquid_hold=1.5)
    dry = Preset(name="d")
    a = gif_frames(img, wet, frames=5, mode="both", fps=2)
    b = gif_frames(img, dry, frames=5, mode="both", fps=2)
    assert len(a) == 8  # 5 transitions + 1 clean pause per joint
    assert a[0].tobytes() == b[0].tobytes()  # head pause (hold_start)
    assert a[4].tobytes() == a[0].tobytes()  # mid pause before the joint


def test_liquid_random_flags_unified():
    # One table for warp/goo/caustic (no copy-paste per engine): defaults
    # OFF + key-less, metadata roundtrip, stills stay seeded, animated
    # frames roll fresh seeds (same random seed = same sequence).
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.pipeline import RenderSpec, render_spec
    from app.presets import Preset, preset_from_metadata
    img = Img.fromarray(_img(64, 64))
    cases = (
        ("warp_random", {"pre_warp": 30.0}),
        ("goo_random", {"pre_goo": 0.8}),
        ("caustic_random", {"pre_caustic": 0.6}),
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
        assert d[1].tobytes() != b[1].tobytes()  # new run, new fields


def test_warp_random_calm_twist_zero_matches_seeded():
    # Full random + Rise re-rolls only the detail: with Twist 0 there is
    # no detail, so random frames == seeded frames.
    import random as _pyrandom
    from PIL import Image as Img
    from app.anim.frames import gif_frames
    from app.presets import Preset
    img = Img.fromarray(_img(64, 64))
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
    img = Img.fromarray(_img(64, 64))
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
