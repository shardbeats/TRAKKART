from __future__ import annotations


def test_empty_and_garbage_normalize_to_empty():
    from app.modulation import normalize_mod

    assert normalize_mod(None) == {}
    assert normalize_mod({}) == {}
    assert normalize_mod("junk") == {}
    assert normalize_mod({"sources": {}, "routes": []}) == {}


def test_unknown_source_or_target_is_dropped():
    from app.modulation import normalize_mod

    raw = {"routes": [
        {"source": "nope", "target": "grain", "depth": 10},
        {"source": "lfo1", "target": "nope", "depth": 10},
    ]}
    assert normalize_mod(raw) == {}


def test_route_canonical_clamps_depth_and_curve():
    from app.modulation import normalize_mod

    raw = {"routes": [{"source": "lfo1", "target": "grain",
                       "depth": 999, "curve": "nope"}]}
    mod = normalize_mod(raw)
    assert mod["routes"] == [{"source": "lfo1", "target": "grain",
                              "depth": 100.0, "curve": "linear"}]
    assert mod["sources"]["lfo1"]["kind"] == "lfo"


def test_only_referenced_sources_are_kept_and_defaults_fill():
    from app.modulation import normalize_mod

    raw = {"sources": {"macro": {"value": 2.0}},
           "routes": [{"source": "sh", "target": "grain", "depth": 5}]}
    mod = normalize_mod(raw)
    assert set(mod["sources"]) == {"sh"}
    assert mod["sources"]["sh"]["kind"] == "sh"
    assert 0.0 <= mod["sources"]["sh"]["seed"] <= 999999


def test_normalize_mod_is_idempotent():
    from app.modulation import normalize_mod

    raw = {"sources": {"lfo1": {"shape": "square", "loops": 3}},
           "routes": [{"source": "lfo1", "target": "grain", "depth": 25},
                      {"source": "lfo1", "target": "grain", "depth": 25},
                      {"source": "macro", "target": "brightness", "depth": -10}]}
    once = normalize_mod(raw)
    assert normalize_mod(once) == once
    assert normalize_mod(normalize_mod(once)) == once


def test_envelope_points_sort_and_loop_close():
    from app.modulation import normalize_mod

    raw = {"sources": {"env1": {"kind": "env", "loop": True,
                                "points": [[1.0, 0.0], [0.0, 1.0],
                                           [0.5, 0.2]]}},
           "routes": [{"source": "env1", "target": "grain", "depth": 10}]}
    pts = normalize_mod(raw)["sources"]["env1"]["points"]
    assert [p[0] for p in pts] == [0.0, 0.5, 1.0]
    assert pts[0][1] == pts[-1][1] == 1.0


def test_env1_default_is_loop_safe_bump():
    from app.modulation import SOURCE_DEFAULTS, normalize_mod

    assert SOURCE_DEFAULTS["env1"]["points"] == [[0.0, 0.0], [0.5, 1.0],
                                                 [1.0, 0.0]]
    pts = normalize_mod(
        {"routes": [{"source": "env1", "target": "grain", "depth": 10}]}
    )["sources"]["env1"]["points"]
    assert pts == [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]
    assert len(pts) == 3
    assert pts[0][1] == pts[-1][1] == 0.0


def test_lfo_canonical_keys_are_loops_not_rate():
    from app.modulation import SOURCE_DEFAULTS, normalize_mod

    src = normalize_mod(
        {"routes": [{"source": "lfo1", "target": "grain", "depth": 10}]}
    )["sources"]["lfo1"]
    assert set(src) == {"kind", "shape", "loops", "phase", "bipolar"}
    assert src["shape"] == "sine"
    assert src["loops"] == 1.0
    assert SOURCE_DEFAULTS["lfo1"]["loops"] == 1.0
    clamped = normalize_mod({
        "sources": {"lfo1": {"loops": 99, "rate": 42, "loop": False}},
        "routes": [{"source": "lfo1", "target": "grain", "depth": 10}],
    })["sources"]["lfo1"]
    assert clamped["loops"] == 8.0
    assert "rate" not in clamped and "loop" not in clamped


def test_sh_rate_clamps_to_positive_bound():
    from app.modulation import SOURCE_DEFAULTS, normalize_mod

    assert SOURCE_DEFAULTS["sh"]["rate"] == 8.0
    src = normalize_mod(
        {"routes": [{"source": "sh", "target": "grain", "depth": 10}]}
    )["sources"]["sh"]
    assert src["rate"] == 8.0
    clamped = normalize_mod({
        "sources": {"sh": {"rate": 9999}},
        "routes": [{"source": "sh", "target": "grain", "depth": 10}],
    })["sources"]["sh"]
    assert clamped["rate"] == 32.0
    low = normalize_mod({
        "sources": {"sh": {"rate": "nope"}},
        "routes": [{"source": "sh", "target": "grain", "depth": 10}],
    })["sources"]["sh"]
    assert low["rate"] == 1.0


def test_signature_is_stable_and_off_when_empty():
    from app.modulation import mod_signature, normalize_mod

    assert mod_signature(None) == "off"
    assert mod_signature({}) == "off"
    a = {"routes": [{"source": "lfo1", "target": "grain", "depth": 25}]}
    b = {"routes": [{"depth": 25, "target": "grain", "source": "lfo1"}]}
    assert mod_signature(a) == mod_signature(b) != "off"
    assert mod_signature(normalize_mod(a)) == mod_signature(a)
    assert mod_signature(a) != mod_signature(
        {"routes": [{"source": "lfo1", "target": "grain", "depth": 30}]})


def test_targets_and_sources_are_closed_sets():
    from dataclasses import fields

    from app.modulation import (ADJUST_TARGETS, MOD_CURVES, MOD_SOURCES,
                                MOD_TARGETS)
    from app.preset_model import Preset
    from app.preset_schema import FIELDS

    assert set(MOD_SOURCES) == {"lfo1", "lfo2", "env1", "env2", "macro", "sh"}
    assert set(MOD_CURVES) == {"linear", "exp", "log"}
    preset_fields = {f.name for f in fields(Preset)}
    assert set(MOD_TARGETS) <= preset_fields | set(ADJUST_TARGETS)
    assert "crop_zoom" not in MOD_TARGETS
    assert "pre_morpho" not in MOD_TARGETS
    field_ranges = {f.name: f.rule for f in FIELDS}
    for target, (lo, hi) in MOD_TARGETS.items():
        if target in field_ranges:
            assert field_ranges[target][0] == "range"
            assert (float(field_ranges[target][1]),
                    float(field_ranges[target][2])) == (float(lo), float(hi))


def test_lfo_shapes_close_the_loop():
    from app.modulation import eval_source

    for shape in ("sine", "triangle", "saw", "square"):
        cfg = {"kind": "lfo", "shape": shape, "loops": 3,
               "phase": 0.0, "bipolar": True}
        assert eval_source(cfg, 0.0, 0.0) == eval_source(cfg, 1.0, 1.0)


def test_lfo_bipolar_and_unipolar():
    from app.modulation import eval_source

    uni = {"kind": "lfo", "shape": "sine", "loops": 1,
           "phase": 0.0, "bipolar": False}
    assert eval_source(uni, 0.0, 0.0) == 0.5
    assert eval_source(dict(uni, bipolar=True), 0.0, 0.0) == 0.0


def test_envelope_loop_and_one_shot_time():
    from app.modulation import eval_source

    loop = {"kind": "env", "loop": True, "bipolar": False,
            "points": [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]}
    assert eval_source(loop, 0.25, 0.25) == 0.5
    one = {"kind": "env", "loop": False, "bipolar": False,
           "points": [[0.0, 0.0], [1.0, 1.0]]}
    assert eval_source(one, 0.0, 0.25) == 0.25
    assert eval_source(one, 0.9, 1.0) == 1.0


def test_sh_is_deterministic_per_step():
    from app.modulation import eval_source

    cfg = {"kind": "sh", "seed": 7, "rate": 4, "bipolar": True}
    assert eval_source(cfg, 0.1, 0.0) == eval_source(cfg, 0.2, 0.0)
    assert eval_source(cfg, 0.1, 0.0) != eval_source(cfg, 0.4, 0.0)


def test_routes_sum_curve_and_clamp():
    from app.modulation import resolve_modulation

    mod = {"sources": {"macro": {"value": 0.5},
                       "lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
                                "phase": 0.0, "bipolar": False}},
           "routes": [
               {"source": "macro", "target": "grain", "depth": 50},
               {"source": "lfo1", "target": "grain", "depth": 50}]}
    assert resolve_modulation(mod, {"grain": 0.0})["grain"] == 50.0

    exp = {"sources": {"macro": {"value": 0.25}},
           "routes": [{"source": "macro", "target": "grain",
                       "depth": 100, "curve": "exp"}]}
    assert resolve_modulation(exp, {"grain": 0.0})["grain"] == 6.25

    neg = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "grain", "depth": -30}]}
    assert resolve_modulation(neg, {"grain": 50.0})["grain"] == 20.0


def test_empty_matrix_returns_no_overrides():
    from app.modulation import resolve_modulation

    assert resolve_modulation({}, {"grain": 40.0}) == {}
    assert resolve_modulation(None, {"grain": 40.0}) == {}


def test_kwargs_apply_keeps_adjust_immutable():
    from app.adjust import Adjust
    from app.modulation import apply_modulation_to_kwargs

    kw = {"grain": 0.0, "adjust": Adjust(brightness=1.0)}
    mod = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "brightness",
                       "depth": 50}]}
    out = apply_modulation_to_kwargs(kw, mod)
    assert out["adjust"].brightness == 2.5
    assert kw["adjust"].brightness == 1.0


def test_spec_apply_keeps_caller_adjust_immutable():
    from app.adjust import Adjust
    from app.modulation import apply_modulation_to_spec
    from app.pipeline import RenderSpec

    spec = RenderSpec(adjust=Adjust(brightness=1.0))
    before = spec.adjust
    mod = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "brightness",
                       "depth": 50}]}
    apply_modulation_to_spec(spec, mod)
    assert spec.adjust.brightness == 2.5
    assert before.brightness == 1.0
    assert spec.adjust is not before


def test_still_applies_matrix_at_t0():
    from app.pipeline import RenderSpec
    from app.presets import Preset

    p = Preset(method="bayer4", palette="SLIME", brightness=1.0,
               mod={"sources": {"macro": {"value": 1.0}},
                    "routes": [{"source": "macro", "target": "brightness",
                                "depth": 50}]})
    kw = p.to_render_kwargs()
    assert kw["adjust"].brightness == 2.5
    plain = RenderSpec.from_preset(p, mod_t=None)
    assert plain.adjust.brightness == 1.0


def test_empty_matrix_is_byte_identical():
    from PIL import Image

    from app.pipeline import render_preset
    from app.presets import Preset

    img = Image.new("RGB", (48, 48), (120, 40, 200))
    a = render_preset(img, Preset(method="bayer4", palette="SLIME"))
    b = render_preset(img, Preset(method="bayer4", palette="SLIME", mod={}))
    assert a.tobytes() == b.tobytes()


def test_meta_carries_mod_signature():
    from app.modulation import mod_signature
    from app.presets import Preset

    p = Preset(mod={"routes": [{"source": "lfo1",
                                "target": "grain", "depth": 25}]})
    assert p.meta()["mod"] == mod_signature(p.mod) != "off"
    assert Preset().meta()["mod"] == "off"


def test_resolve_preset_noop_and_copy_does_not_mutate():
    from app.modulation import resolve_preset
    from app.preset_model import Preset

    empty = Preset(name="t", grain=10.0)
    assert resolve_preset(empty, 0.0, 0.0) is empty

    p = Preset(name="t", grain=0.0, brightness=1.0)
    p.mod = {"sources": {"macro": {"value": 1.0}},
             "routes": [{"source": "macro", "target": "grain", "depth": 50}]}
    out = resolve_preset(p, 0.0, 0.0)
    assert out is not p
    assert out.grain == 50.0
    assert p.grain == 0.0
    assert out.mod is None
    assert p.mod is not None


def _mod_preset(**kwargs):
    from app.presets import Preset

    return Preset(method="bayer4", palette="SLIME", **kwargs)


def test_plain_frames_apply_mod_per_frame():
    from PIL import Image

    from app.gif import gif_frames

    img = Image.new("RGB", (48, 48), (120, 40, 200))
    mod = {"sources": {"lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
                                "phase": 0.0, "bipolar": False}},
           "routes": [{"source": "lfo1", "target": "grain", "depth": 100}]}
    a = gif_frames(img, _mod_preset(grain=0.0), frames=4, mode="both",
                   max_side=48)
    b = gif_frames(img, _mod_preset(grain=0.0, mod=mod), frames=4,
                   mode="both", max_side=48)
    assert [f.tobytes() for f in a] != [f.tobytes() for f in b]


def test_clip_spec_uses_loop_time_and_is_deterministic():
    from app.clip import _spec_for

    p = _mod_preset(grain=0.0, mod={
        "sources": {"lfo1": {"kind": "lfo", "shape": "sine", "loops": 1,
                             "phase": 0.0, "bipolar": False}},
        "routes": [{"source": "lfo1", "target": "grain", "depth": 100}]})
    s0 = _spec_for(p, 0, 4)
    s1 = _spec_for(p, 1, 4)
    assert s0.grain != s1.grain
    assert _spec_for(p, 1, 4).grain == s1.grain


def test_empty_matrix_clip_byte_identical():
    from PIL import Image

    from app.clip import dither_clip

    frames = [Image.new("RGB", (32, 32), (30, 200, 90)) for _ in range(4)]
    a = dither_clip(frames, _mod_preset())
    b = dither_clip(frames, _mod_preset(mod={}))
    assert [f.tobytes() for f in a] == [f.tobytes() for f in b]


def test_particle_mode_bakes_matrix_at_t0():
    from PIL import Image

    from app.gif import gif_frames

    img = Image.new("RGB", (32, 32), (120, 40, 200))
    mod = {"sources": {"macro": {"value": 1.0}},
           "routes": [{"source": "macro", "target": "brightness",
                       "depth": 50}]}
    a = gif_frames(img, _mod_preset(), frames=4, mode="dissolve",
                   max_side=32)
    b = gif_frames(img, _mod_preset(mod=mod), frames=4, mode="dissolve",
                   max_side=32)
    assert [f.tobytes() for f in a] != [f.tobytes() for f in b]
