from __future__ import annotations


from PIL import Image


from app.anim.plan import leg_transitions, plan_segments, segment_total


"""Motion pins (motion, envelopes, segments). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_motion.py: Motion from stills: Signal Drift, Paste-Up, MP4 backend. ----


def _img(size=48):
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            px[x, y] = ((x * 5) % 256, (y * 5) % 256, ((x + y) * 3) % 256)
    return im


def test_drift_off_is_noop_and_unknown_safe():
    from app.drift import DRIFT_PATTERNS, apply_drift

    assert len(DRIFT_PATTERNS) == 9
    im = _img()
    assert list(apply_drift(im, "off", 80).get_flattened_data()) == list(im.get_flattened_data())
    assert list(apply_drift(im, "snow", 0).get_flattened_data()) == list(im.get_flattened_data())
    assert list(apply_drift(im, "nope", 80).get_flattened_data()) == list(im.get_flattened_data())


def test_drift_deterministic_and_phased():
    from app.drift import apply_drift

    im = _img()
    a = apply_drift(im, "snow", 60, phase=0)
    b = apply_drift(im, "snow", 60, phase=0)
    c = apply_drift(im, "snow", 60, phase=3)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    assert list(a.get_flattened_data()) != list(im.get_flattened_data())
    assert list(a.get_flattened_data()) != list(c.get_flattened_data())
    for p in ("hum_bar", "roll", "crawl", "weave", "flicker", "moire", "sweep", "jitter"):
        assert apply_drift(im, p, 60, phase=1).size == im.size


def test_pasteup_off_noop_and_deterministic():
    from app.pasteup import PASTE_BLOTS, PASTE_MODES, apply_paste

    assert set(PASTE_MODES) == {"off", "paper", "riso", "fiber"}
    assert set(PASTE_BLOTS) == {"overlay", "multiply", "screen"}
    im = _img()
    assert list(apply_paste(im, "off", 80).get_flattened_data()) == list(im.get_flattened_data())
    assert list(apply_paste(im, "paper", 0).get_flattened_data()) == list(im.get_flattened_data())
    a = apply_paste(im, "riso", 70, blend="multiply")
    b = apply_paste(im, "riso", 70, blend="multiply")
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    assert list(a.get_flattened_data()) != list(im.get_flattened_data())
    assert apply_paste(im, "fiber", 50, blend="screen").size == im.size


def test_video_backend_missing_skips_cleanly():
    import pytest

    from app.video_io import VideoBackendMissing, has_video, write_mp4

    if has_video():
        pytest.skip("video extra installed: missing-backend path not testable here")
    with pytest.raises(VideoBackendMissing):
        write_mp4([_img(16)], "out.mp4")


def test_write_mp4_roundtrip(tmp_path):
    import pytest

    from app.video_io import has_video, write_mp4

    if not has_video():
        pytest.skip("video extra missing: mp4 write not testable here")
    out = write_mp4([_img(64), _img(64)], tmp_path / "anim.mp4", fps=12)
    assert out.exists() and out.stat().st_size > 1000


def test_write_mp4_exact_dims_and_faststart(tmp_path):
    # R5+R6: no macro-block-16 rescale (108x192 stays 108x192, was 112x192),
    # moov before mdat (faststart) on both writers.
    import pytest

    from app.video_io import has_video, write_mp4, write_mp4_iter

    if not has_video():
        pytest.skip("video extra missing: mp4 write not testable here")
    import imageio.v3 as iio

    im = Image.new("RGB", (108, 192), (200, 50, 50))
    out = write_mp4([im, im], tmp_path / "exact.mp4", fps=12)
    props = iio.improps(str(out))
    assert (props.shape[2], props.shape[1]) == (108, 192)
    raw = out.read_bytes()
    assert 0 <= raw.find(b"moov") < raw.find(b"mdat")

    out2, n = write_mp4_iter(iter([im, im]), tmp_path / "exact_iter.mp4", fps=12)
    assert n == 2
    props2 = iio.improps(str(out2))
    assert (props2.shape[2], props2.shape[1]) == (108, 192)
    raw2 = out2.read_bytes()
    assert 0 <= raw2.find(b"moov") < raw2.find(b"mdat")


def test_gif_drift_animates_frames():
    from app.gif import gif_frames
    from app.presets import Preset

    im = _img()
    p = Preset(name="t", method="bayer8", palette="SLIME",
               drift_pattern="snow", drift_amount=40.0)
    frames = gif_frames(im, p, frames=4, mode="phase")
    assert len(frames) == 4
    assert len({tuple(f.get_flattened_data()) for f in frames}) > 1


def test_drift_loop_covers_full_sweep():
    from app.drift import drift_mask_loop

    h, w = 64, 240
    first = drift_mask_loop(h, w, "sweep", 0.0)
    mid = drift_mask_loop(h, w, "sweep", 0.5)
    last = drift_mask_loop(h, w, "sweep", 0.999)
    assert float(mid.max()) > 0.9  # centered: full strength mid-clip
    assert float(first.mean()) < 0.1  # off-screen start: faint edge only
    assert float(last.mean()) < 0.1  # off-screen end: faint edge only
    assert len({tuple(f.tobytes()) for f in (first, mid, last)}) == 3


def test_drift_loop_closes_all_patterns():
    from app.drift import drift_mask_loop

    h, w = 48, 64
    for pattern in ("hum_bar", "roll", "crawl", "snow", "weave",
                    "flicker", "moire", "sweep", "jitter"):
        a = drift_mask_loop(h, w, pattern, 0.0)
        b = drift_mask_loop(h, w, pattern, 1.0)
        assert (a == b).all(), pattern


def test_gif_drift_sweep_traverses_independent_of_method():
    from app.gif import gif_frames
    from app.presets import Preset

    im = _img(96)
    for method in ("bayer4", "floyd"):
        p = Preset(name="t", method=method, palette="SLIME",
                   drift_pattern="sweep", drift_amount=80.0, drift_speed=1.0)
        frames = gif_frames(im, p, frames=8, mode="phase")
        flats = {tuple(f.get_flattened_data()) for f in frames}
        assert len(flats) > 4


def test_march_closes_the_loop():
    from app.dither import apply_method
    from app.ordered_maps import _ORDERED_DEFS as DEFS, march_offset

    from PIL import Image

    # Tiled matrices: frame n lands exactly on a full period -> seamless loop.
    for name, (mat, _div) in DEFS.items():
        m = int(mat.shape[0])
        for n in (2, 3, 4, 6, 8, 12, 24):
            for amt in (0.4, 1.0, 2.0, 2.9):
                assert march_offset(name, n, n, amt) % m == 0, (name, n, amt)
    # Unknown maps fall back to the legacy small crawl.
    assert march_offset("nope", 3, 6, 1.0) == 6
    assert march_offset("bayer8", 0, 6, 0.0) == 0
    # Full-period march renders a clean loop on bayer8 / 6 frames.
    im = Image.new("RGB", (32, 32), (120, 90, 200))
    seq = [apply_method(im, method="bayer8", palette=None, phase=march_offset("bayer8", i, 6, 1.0))
           for i in range(6)]
    flats = [tuple(f.get_flattened_data()) for f in seq]
    assert len(set(flats)) > 1  # it visibly marches
    assert flats[0] == tuple(apply_method(
        im, method="bayer8", palette=None,
        phase=march_offset("bayer8", 6, 6, 1.0)).get_flattened_data())


def test_motion_amount_freezes_and_scales():
    from app.gif import gif_frames
    from app.presets import Preset

    im = _img()
    base = dict(name="t", method="bayer8", palette="SLIME")
    still = gif_frames(im, Preset(**base, motion_amount=0.0), frames=4, mode="mix")
    assert len({tuple(f.get_flattened_data()) for f in still}) == 1
    classic = gif_frames(im, Preset(**base, motion_amount=1.0), frames=4, mode="mix")
    assert len({tuple(f.get_flattened_data()) for f in classic}) > 1
    strong = gif_frames(im, Preset(**base, motion_amount=2.0), frames=4, mode="mix")
    assert [tuple(f.get_flattened_data()) for f in strong] != [
        tuple(f.get_flattened_data()) for f in classic]


def test_motion_amount_default_is_legacy():
    from app.presets import Preset

    assert Preset(name="t").motion_amount == 1.0
    assert Preset.from_dict({"name": "t"}).to_dict()["motion_amount"] == 1.0


def test_preset_motion_roundtrip():
    from app.presets import Preset

    p = Preset.from_dict({"name": "old", "method": "bayer4", "palette": "SLIME"})
    assert p.drift_pattern == "off" and p.paste_mode == "off"
    assert p.drift_speed == 1.0 and p.drift_position == 50.0
    p2 = Preset.from_dict(p.to_dict())
    assert p2.drift_amount == 0.0 and p2.paste_blend == "overlay"
    assert p2.drift_speed == 1.0 and p2.drift_position == 50.0


def test_still_drift_freezes_at_position():
    from app.pipeline import render_spec, RenderSpec

    im = _img(96)
    left = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                      drift_pattern="sweep", drift_amount=80.0,
                                      drift_position=0.0))
    mid = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                     drift_pattern="sweep", drift_amount=80.0,
                                     drift_position=50.0))
    right = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME",
                                       drift_pattern="sweep", drift_amount=80.0,
                                       drift_position=100.0))
    # Loop ends meet off-screen: 0 == 100, mid-traverse differs.
    assert tuple(left.get_flattened_data()) == tuple(right.get_flattened_data())
    assert tuple(left.get_flattened_data()) != tuple(mid.get_flattened_data())


def test_default_stack_includes_pasteup_neutral():
    from app.pipeline import RenderSpec, render_spec

    im = _img()
    out = render_spec(im, RenderSpec(method="bayer4", palette_name="SLIME"))
    plain = render_spec(im, RenderSpec(
        method="bayer4", palette_name="SLIME",
        fx_stack=[{"id": fid, "enabled": fid != "pasteup"} for fid in
                  ("split_tone", "fade", "glow", "grain", "halftone", "dust",
                   "vignette", "scanlines", "grille", "border", "letterbox",
                   "chroma", "slice", "pixelsort", "wave", "mosh",
                   "jpeg", "post_blur", "post_sharpen", "pasteup")]))
    assert list(out.get_flattened_data()) == list(plain.get_flattened_data())


# ---- from tests/test_envelopes.py: Pins for candidate #3 Fase A: envelope engine (pure, deterministic). ----


def test_flat_and_off():
    from app.envelopes import eval_envelope, normalize_envelope

    assert normalize_envelope(None, "grain") is None
    assert normalize_envelope({"kind": "off"}, "grain") is None
    assert normalize_envelope("junk", "grain") is None
    assert normalize_envelope({"kind": "flat"}, "nope") is None
    spec = normalize_envelope({"kind": "flat", "value": 40}, "grain")
    assert eval_envelope(spec, 0.0, 0.0, "grain") == 40.0
    assert eval_envelope(spec, 1.0, 0.0, "grain") == 40.0
    assert eval_envelope(None, 0.5, 7.0, "grain") == 7.0


def test_ramp_endpoints_and_clamp():
    from app.envelopes import eval_envelope, normalize_envelope

    spec = normalize_envelope({"kind": "ramp", "v0": 0, "v1": 100}, "grain")
    assert eval_envelope(spec, 0.0, 0.0, "grain") == 0.0
    assert eval_envelope(spec, 1.0, 0.0, "grain") == 100.0
    assert eval_envelope(spec, 0.5, 0.0, "grain") == 50.0
    big = normalize_envelope({"kind": "ramp", "v0": -50, "v1": 9999}, "grain")
    assert eval_envelope(big, 0.0, 0.0, "grain") == 0.0
    assert eval_envelope(big, 1.0, 0.0, "grain") == 100.0


def test_lfo_loop_perfect_and_deterministic():
    from app.envelopes import eval_envelope, normalize_envelope

    spec = normalize_envelope({"kind": "lfo", "base": 50, "amp": 20, "loops": 2}, "grain")
    a = eval_envelope(spec, 0.0, 0.0, "grain")
    b = eval_envelope(spec, 1.0, 0.0, "grain")
    assert a == b == 50.0
    mid = eval_envelope(spec, 0.125, 0.0, "grain")
    assert mid == 70.0
    again = eval_envelope(spec, 0.125, 0.0, "grain")
    assert again == mid


def test_keys_interp():
    from app.envelopes import eval_envelope, normalize_envelope

    spec = normalize_envelope({"kind": "keys", "points": [[0, 0], [1, 100]]}, "grain")
    assert eval_envelope(spec, 0.25, 0.0, "grain") == 25.0
    assert eval_envelope(spec, 0.0, 99.0, "grain") == 0.0
    assert normalize_envelope({"kind": "keys", "points": []}, "grain") is None


def test_frame_values_and_signature():
    from app.envelopes import envelopes_signature, frame_values

    fb = {"motion_amount": 1.0, "drift_amount": 10.0, "grain": 5.0}
    flat = frame_values({}, 0.5, fb)
    assert flat == fb
    env = {"grain": {"kind": "ramp", "v0": 0, "v1": 10.0}}
    assert frame_values(env, 0.5, fb)["grain"] == 5.0
    assert frame_values(env, 0.5, fb)["motion_amount"] == 1.0
    assert envelopes_signature({}) == "off"
    assert envelopes_signature(None) == "off"
    s1 = envelopes_signature(env)
    s2 = envelopes_signature({"grain": {"kind": "ramp", "v0": 0, "v1": 10}})
    assert s1 == s2
    assert envelopes_signature({"grain": {"kind": "flat", "value": 1}}) != s1


def test_motion_range_clamps():
    from app.envelopes import eval_envelope, normalize_envelope

    spec = normalize_envelope({"kind": "flat", "value": 99}, "motion_amount")
    assert eval_envelope(spec, 0.0, 1.0, "motion_amount") == 3.0


def test_envelope_peak():
    from app.envelopes import envelope_peak

    assert envelope_peak({}, "grain", 7.0) == 7.0
    assert envelope_peak({"grain": {"kind": "flat", "value": 40}}, "grain") == 40.0
    ramp = {"grain": {"kind": "ramp", "v0": 10, "v1": 90}}
    assert envelope_peak(ramp, "grain") == 90.0
    lfo = {"grain": {"kind": "lfo", "base": 50, "amp": 20, "loops": 2}}
    assert envelope_peak(lfo, "grain") == 70.0
    keys = {"grain": {"kind": "keys", "points": [[0, 5], [0.5, 80], [1, 10]]}}
    assert envelope_peak(keys, "grain") == 80.0


def _preset():
    from app.presets import Preset

    return Preset(method="bayer4", palette="SLIME", pixel_size=1, threshold=128,
                  grain=40.0, drift_pattern="lines", drift_amount=60.0)


def test_empty_envelopes_byte_identical():
    from PIL import Image

    from app.gif import gif_frames

    img = Image.new("RGB", (48, 48), (120, 40, 200))
    a = gif_frames(img, _preset(), frames=4, mode="both", max_side=48)
    b = gif_frames(img, _preset(), frames=4, mode="both", max_side=48, envelopes={})
    assert [f.tobytes() for f in a] == [f.tobytes() for f in b]


def test_ramp_envelope_moves_pixels():
    from PIL import Image

    from app.gif import gif_frames

    img = Image.new("RGB", (48, 48), (120, 40, 200))
    flat = gif_frames(img, _preset(), frames=4, mode="both", max_side=48)
    env = {"grain": {"kind": "ramp", "v0": 0, "v1": 100.0}}
    curved = gif_frames(img, _preset(), frames=4, mode="both", max_side=48, envelopes=env)
    assert [f.tobytes() for f in flat] != [f.tobytes() for f in curved]


def test_clip_envelopes_change_pixels():
    from PIL import Image

    from app.clip import dither_clip

    frames = [Image.new("RGB", (48, 48), (30, 200, 90)) for _ in range(4)]
    flat = dither_clip(frames, _preset())
    env = {"grain": {"kind": "ramp", "v0": 0, "v1": 100.0}}
    curved = dither_clip(frames, _preset(), envelopes=env)
    assert [f.tobytes() for f in flat] != [f.tobytes() for f in curved]
    again = dither_clip(frames, _preset(), envelopes=env)
    assert [f.tobytes() for f in curved] == [f.tobytes() for f in again]


def test_envelope_widgets_session_only(window):
    from app.ui import envelope_controller as _env

    for param in ("motion_amount", "drift_amount", "grain"):
        assert getattr(window, f"cmb_env_{param}").currentText() == "Off"
    assert _env.read_envelopes(window) == {}
    window.cmb_env_grain.setCurrentText("Ramp")
    window.spn_env_grain_a.setValue(0.0)
    window.spn_env_grain_b.setValue(100.0)
    env = _env.read_envelopes(window)
    assert env["grain"]["kind"] == "ramp"
    assert dict(getattr(window, "_envelopes", {})) == env
    # Session-only: preset meta never carries envelopes.
    assert "envelopes" not in window.current_params().meta()
    _env.clear_envelopes(window)
    assert _env.read_envelopes(window) == {}


# ---- from tests/test_segments.py: Phase B (v1.7): segment timeline tests (plan + engine + frames wiring). ----


def _imgs(n=3):
    return [Image.new("RGB", (32, 32), (i * 60, 0, 0)) for i in range(n)]


def test_segments_windows_cover_transitions():
    legs = leg_transitions(8, 2)
    segs = plan_segments(8, 2)
    assert [s.frames for s in segs] == legs
    assert segs[0].start == 0 and segs[-1].end == sum(legs)
    assert all(s.repeat == 1 for s in segs)
    assert segment_total(segs) == sum(legs)


def test_segments_repeat_math_and_clamp():
    segs = plan_segments(8, 2, repeats=[2, 0])
    assert [s.repeat for s in segs] == [2, 1]  # 0 clamps to 1
    assert segment_total(segs) == segs[0].frames * 2 + segs[1].frames
    assert segs[0].name == "A->B"
    loop = plan_segments(8, 2, repeats=[3, 2], loop=True)
    assert [s.repeat for s in loop] == [3, 2]
    assert segment_total(loop) == sum(s.frames * s.repeat for s in loop)


def test_engine_repeats_replay_same_bytes():
    from app.particles.engine import morph_chain_frames

    imgs = _imgs(3)
    base = morph_chain_frames(imgs, method="bayer8", frames=8, seed=7)
    rep = morph_chain_frames(imgs, method="bayer8", frames=8, seed=7,
                             repeats=[2, 1])
    legs = leg_transitions(8, 2)
    assert len(rep) == legs[0] * 2 + legs[1]
    assert [f.tobytes() for f in rep[:legs[0]]] == [f.tobytes() for f in base[:legs[0]]]
    assert [f.tobytes() for f in rep[legs[0]:2 * legs[0]]] == [f.tobytes() for f in base[:legs[0]]]
    assert [f.tobytes() for f in rep[2 * legs[0]:]] == [f.tobytes() for f in base[legs[0]:]]


def test_engine_default_repeats_byte_identical():
    from app.particles.engine import morph_chain_frames

    imgs = _imgs(4)
    a = morph_chain_frames(imgs, method="bayer8", frames=9, seed=7, loop=True)
    b = morph_chain_frames(imgs, method="bayer8", frames=9, seed=7, loop=True,
                           repeats=[1, 1, 1])
    assert [f.tobytes() for f in a] == [f.tobytes() for f in b]


def test_frames_wire_entry_repeats():
    from app.anim.frames import gif_morph_frames, iter_morph_frames

    a = Image.new("RGB", (32, 32), (10, 0, 0))
    b = Image.new("RGB", (32, 32), (200, 0, 0))
    entries = [{"img": b, "fx": 50.0, "fy": 50.0, "zoom": 1.0, "repeat": 2}]
    plain = gif_morph_frames(a, [{"img": b}], frames=8, seed=7)
    doubled = gif_morph_frames(a, entries, frames=8, seed=7)
    legs = leg_transitions(8, 1)
    assert len(doubled) == len(plain) + legs[0]  # one extra leg replay
    streamed = list(iter_morph_frames(a, entries, frames=8, seed=7))
    assert len(streamed) == len(doubled)


def test_split_chain_repeat_clamp():
    from app.anim.frames import _split_chain

    imgs, _crops, reps = _split_chain([{"img": _imgs(1)[0], "repeat": 99}])
    assert reps == [8]  # clamped to max 8
    _i2, _c2, reps2 = _split_chain([{"img": None}])
    assert reps2 == []
