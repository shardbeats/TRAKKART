"""Preset modulation matrix: pure normalization + stable signature."""
from __future__ import annotations

import hashlib
import json
import math

MOD_SOURCES = ("lfo1", "lfo2", "env1", "env2", "macro", "sh")
LFO_SHAPES = ("sine", "triangle", "saw", "square")
MOD_CURVES = ("linear", "exp", "log")
ADJUST_TARGETS = ("brightness", "contrast", "saturation", "midtones",
                  "highlights")

MOD_TARGETS = {
    "threshold": (1.0, 254.0),
    "brightness": (0.0, 3.0), "contrast": (0.0, 3.0),
    "saturation": (0.0, 3.0), "midtones": (0.0, 2.0),
    "highlights": (-100.0, 100.0),
    "pre_blur": (0.0, 5.0), "pre_hue": (-180.0, 180.0),
    "pre_smooth": (0.0, 5.0),
    "glow_radius": (0.0, 50.0), "glow_intensity": (0.0, 100.0),
    "grain": (0.0, 100.0), "grain_shadows": (-1.0, 1.0),
    "detail": (0.0, 2.0), "vignette": (0.0, 100.0),
    "color_blend": (0.0, 100.0), "duotone_mid": (0.0, 100.0),
    "split_tone": (0.0, 100.0), "fade": (0.0, 100.0),
    "dust": (0.0, 100.0), "jpeg": (0.0, 100.0),
    "post_blur": (0.0, 5.0),
    "drift_amount": (0.0, 100.0), "drift_position": (0.0, 100.0),
    "motion_amount": (0.0, 3.0),
    "paste_opacity": (0.0, 100.0),
    "bg_angle": (0.0, 360.0), "bg_scale": (25.0, 200.0),
}

SOURCE_DEFAULTS = {
    "lfo1": {"kind": "lfo", "shape": "sine", "rate": 1.0, "loop": True,
             "phase": 0.0, "bipolar": True},
    "lfo2": {"kind": "lfo", "shape": "sine", "rate": 1.0, "loop": True,
             "phase": 0.25, "bipolar": True},
    "env1": {"kind": "env", "loop": True, "bipolar": False,
             "points": [[0.0, 0.0], [1.0, 1.0]]},
    "env2": {"kind": "env", "loop": True, "bipolar": False,
             "points": [[0.0, 1.0], [0.5, 0.0], [1.0, 1.0]]},
    "macro": {"kind": "macro", "value": 0.5},
    "sh": {"kind": "sh", "seed": 1234, "rate": 8.0, "bipolar": True},
}


def _num(value, default) -> float:
    """Coerce to float; non-numeric / NaN / inf fall back to `default`."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return float(default)
    if math.isnan(f) or math.isinf(f):
        return float(default)
    return f


def _clamp(value, lo, hi) -> float:
    """Clamp to [lo, hi]; non-numeric / NaN / inf fall back to `lo`."""
    v = _num(value, lo)
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def _norm_points(raw_points, default_points, loop: bool) -> list:
    """Normalize an envelope's [t, v] points into a sorted, loop-closed list.

    Clamps both axes to [0, 1], sorts by t, drops duplicate t (keeping the
    last), inserts missing endpoints at t=0/t=1, caps at 32 points, and for
    loop=True forces the last value to equal the first (closed loop).
    """
    pts = []
    if isinstance(raw_points, (list, tuple)):
        for p in raw_points:
            if isinstance(p, (list, tuple)) and len(p) == 2:
                pts.append([_clamp(p[0], 0.0, 1.0), _clamp(p[1], 0.0, 1.0)])
    if not pts:
        pts = [list(p) for p in default_points]
    pts.sort(key=lambda p: p[0])
    dedup = []
    for p in pts:
        if dedup and dedup[-1][0] == p[0]:
            dedup[-1] = p
        else:
            dedup.append(p)
    pts = dedup
    if pts[0][0] != 0.0:
        pts.insert(0, [0.0, pts[0][1]])
    if pts[-1][0] != 1.0:
        pts.append([1.0, pts[-1][1]])
    if len(pts) > 32:
        pts = pts[:32]
    if loop:
        pts[-1][1] = pts[0][1]
    return pts


def _norm_source(sid: str, raw) -> dict:
    """Normalize one source, dispatched by its id (`sid`)."""
    raw = raw if isinstance(raw, dict) else {}
    if sid in ("lfo1", "lfo2"):
        dflt = SOURCE_DEFAULTS[sid]
        shape = raw.get("shape")
        return {
            "kind": "lfo",
            "shape": shape if shape in LFO_SHAPES else dflt["shape"],
            "rate": _num(raw.get("rate", dflt["rate"]), dflt["rate"]),
            "loop": bool(raw.get("loop", dflt["loop"])),
            "phase": _clamp(raw.get("phase", dflt["phase"]), 0.0, 1.0),
            "bipolar": bool(raw.get("bipolar", dflt["bipolar"])),
        }
    if sid in ("env1", "env2"):
        dflt = SOURCE_DEFAULTS[sid]
        loop = bool(raw.get("loop", dflt["loop"]))
        return {
            "kind": "env",
            "loop": loop,
            "bipolar": bool(raw.get("bipolar", dflt["bipolar"])),
            "points": _norm_points(raw.get("points"), dflt["points"], loop),
        }
    if sid == "macro":
        dflt = SOURCE_DEFAULTS[sid]
        return {
            "kind": "macro",
            "value": _clamp(raw.get("value", dflt["value"]), 0.0, 1.0),
        }
    dflt = SOURCE_DEFAULTS[sid]  # sh
    return {
        "kind": "sh",
        "seed": int(_clamp(raw.get("seed", dflt["seed"]), 0, 999999)),
        "rate": _num(raw.get("rate", dflt["rate"]), dflt["rate"]),
        "bipolar": bool(raw.get("bipolar", dflt["bipolar"])),
    }


def normalize_mod(raw) -> dict:
    """Normalize a modulation dict; {} when there are no valid routes.

    A route is valid when its source is in MOD_SOURCES and its target is in
    MOD_TARGETS. Depth is clamped to [-100, 100]; curve falls back to linear.
    Exact duplicates collapse; routes sort by (source, target, curve, depth).
    Only referenced sources are kept, normalized from their defaults.
    """
    if not isinstance(raw, dict):
        return {}
    routes_raw = raw.get("routes")
    if not isinstance(routes_raw, (list, tuple)):
        return {}
    seen = set()
    routes = []
    for r in routes_raw:
        if not isinstance(r, dict):
            continue
        source = r.get("source")
        target = r.get("target")
        if source not in MOD_SOURCES or target not in MOD_TARGETS:
            continue
        depth = _clamp(_num(r.get("depth", 0), 0), -100.0, 100.0)
        curve = r.get("curve") if r.get("curve") in MOD_CURVES else "linear"
        key = (source, target, curve, depth)
        if key in seen:
            continue
        seen.add(key)
        routes.append(key)
    if not routes:
        return {}
    routes.sort()
    raw_sources = raw.get("sources")
    raw_sources = raw_sources if isinstance(raw_sources, dict) else {}
    referenced = {s for (s, _t, _c, _d) in routes}
    sources = {
        sid: _norm_source(sid, raw_sources.get(sid))
        for sid in MOD_SOURCES
        if sid in referenced
    }
    return {
        "sources": sources,
        "routes": [
            {"source": s, "target": t, "depth": d, "curve": c}
            for (s, t, c, d) in routes
        ],
    }


def mod_signature(raw) -> str:
    """Stable md5-based signature of the normalized modulation (12 hex chars).

    Returns "off" when normalization yields no routes, so the empty case
    never collides with a real (even zero-depth) modulation.
    """
    mod = normalize_mod(raw)
    if not mod:
        return "off"
    s = json.dumps(mod, sort_keys=True, separators=(",", ":"))
    return hashlib.md5(s.encode("utf-8")).hexdigest()[:12]
