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
    assert clamped["rate"] == 64.0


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
