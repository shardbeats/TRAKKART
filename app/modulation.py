"""Preset modulation matrix: normalization, evaluation and application."""
from __future__ import annotations

import copy
import hashlib
import json
import math

from app.adjust import Adjust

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
    "lfo1": {"kind": "lfo", "shape": "sine", "loops": 1.0,
             "phase": 0.0, "bipolar": True},
    "lfo2": {"kind": "lfo", "shape": "sine", "loops": 1.0,
             "phase": 0.25, "bipolar": True},
    "env1": {"kind": "env", "loop": True, "bipolar": False,
             "points": [[0.0, 0.0], [0.5, 1.0], [1.0, 0.0]]},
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
            "loops": _clamp(raw.get("loops", dflt["loops"]), 1.0, 8.0),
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
        "rate": _clamp(raw.get("rate", dflt["rate"]), 0.25, 64.0),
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


def _signed(value: float, bipolar: bool) -> float:
    """Map a unipolar `value` in [0, 1] to signed [-1, 1] when `bipolar`."""
    return 2.0 * value - 1.0 if bipolar else value


def eval_lfo(cfg: dict, t: float) -> float:
    """Evaluate an LFO source at loop time `t` (one value in [-1, 1] or [0, 1]).

    `frac = (clamp(t) * loops + phase) % 1.0` closes the loop exactly at
    t=0 and t=1 for integer loops. Shapes live in [0, 1] and are mapped to
    signed [-1, 1] only when `bipolar` is true.
    """
    loops = _num(cfg.get("loops", 1.0), 1.0)
    phase = _num(cfg.get("phase", 0.0), 0.0)
    shape = cfg.get("shape", "sine")
    frac = (_clamp(t, 0.0, 1.0) * loops + phase) % 1.0
    if shape == "triangle":
        v = 1.0 - abs(2.0 * frac - 1.0)
    elif shape == "saw":
        v = frac
    elif shape == "square":
        v = 1.0 if frac < 0.5 else 0.0
    else:  # sine
        v = 0.5 + 0.5 * math.sin(2.0 * math.pi * frac)
    return _signed(v, bool(cfg.get("bipolar", True)))


def _eval_points(points, t: float) -> float:
    """Linearly interpolate a sorted [t, v] envelope at `t`, clamped to ends.

    Points are assumed to already span [0, 1] with loop-close baked in by
    normalization; degenerate (equal-t) segments return the segment start.
    """
    pts = points if isinstance(points, (list, tuple)) and points else [[0.0, 0.0], [1.0, 1.0]]
    tt = _clamp(t, 0.0, 1.0)
    for i in range(len(pts) - 1):
        t0 = _num(pts[i][0], 0.0)
        v0 = _num(pts[i][1], 0.0)
        t1 = _num(pts[i + 1][0], 1.0)
        v1 = _num(pts[i + 1][1], 1.0)
        if tt <= t1:
            if t1 == t0:
                return v0
            f = (tt - t0) / (t1 - t0)
            return v0 + f * (v1 - v0)
    return _num(pts[-1][1], 1.0)


def eval_env(cfg: dict, t: float, u: float) -> float:
    """Evaluate an envelope source; looped uses `t`, one-shot uses `u`."""
    tt = t if cfg.get("loop") else u
    v = _eval_points(cfg.get("points"), tt)
    return _signed(v, bool(cfg.get("bipolar", False)))


def eval_sh(cfg: dict, t: float) -> float:
    """Evaluate a sample-and-hold source: a deterministic value per step.

    `step = floor(clamp(t) * rate)`; the step's value is the md5 digest of
    `"{seed}:{step}"` (first 4 bytes as uint32 / 2**32-1), signed by bipolar.
    Finite and deterministic for any finite float rate.
    """
    seed = int(_num(cfg.get("seed", SOURCE_DEFAULTS["sh"]["seed"]),
                    SOURCE_DEFAULTS["sh"]["seed"]))
    rate = _num(cfg.get("rate", SOURCE_DEFAULTS["sh"]["rate"]),
                SOURCE_DEFAULTS["sh"]["rate"])
    step = math.floor(_clamp(t, 0.0, 1.0) * rate)
    digest = hashlib.md5(f"{seed}:{step}".encode("utf-8")).digest()[:4]
    v = int.from_bytes(digest, "big") / (2**32 - 1)
    return _signed(v, bool(cfg.get("bipolar", True)))


def eval_source(source: dict, t: float, u: float) -> float:
    """Dispatch a canonical source to its evaluator; macro ignores time."""
    if not isinstance(source, dict):
        return 0.0
    kind = source.get("kind")
    if kind == "lfo":
        return eval_lfo(source, t)
    if kind == "env":
        return eval_env(source, t, u)
    if kind == "sh":
        return eval_sh(source, t)
    if kind == "macro":
        return _num(source.get("value", SOURCE_DEFAULTS["macro"]["value"]),
                    SOURCE_DEFAULTS["macro"]["value"])
    return 0.0


def _curve(x: float, curve: str) -> float:
    """Apply the route curve to the magnitude, preserving the sign."""
    if curve == "exp":
        return math.copysign(x * x, x)
    if curve == "log":
        return math.copysign(math.sqrt(abs(x)), x)
    return x


def resolve_modulation(mod, base: dict, t: float = 0.0, u: float = 0.0) -> dict[str, float]:
    """Resolve routes to absolute overrides: base + sum(deltas), clamped.

    Only targets that actually have routes are returned. Each route
    contributes `curve(eval_source(...)) * depth/100 * (hi - lo)` to its
    target; the summed delta is added to `base.get(target, 0.0)` and
    clamped to the target's preset range.
    """
    mod = normalize_mod(mod)
    if not mod:
        return {}
    sums: dict[str, float] = {}
    for route in mod["routes"]:
        src = mod["sources"][route["source"]]
        value = _curve(eval_source(src, t, u), route["curve"])
        target = route["target"]
        lo, hi = MOD_TARGETS[target]
        sums[target] = sums.get(target, 0.0) + value * (route["depth"] / 100.0) * (hi - lo)
    out: dict[str, float] = {}
    for target, total in sums.items():
        lo, hi = MOD_TARGETS[target]
        out[target] = _clamp(base.get(target, 0.0) + total, lo, hi)
    return out


def _adjust_dict(adj) -> dict:
    """Read an adjust as a dict of ADJUST_TARGETS values (Adjust/dict/None)."""
    if isinstance(adj, Adjust):
        return adj.to_dict()
    if isinstance(adj, dict):
        return {k: _num(v, 0.0) for k, v in adj.items() if k in ADJUST_TARGETS}
    return {}


def base_from_spec(spec) -> dict[str, float]:
    """Collect the current values of MOD_TARGETS fields present on `spec`.

    `motion_amount` is absent from RenderSpec (preset/anim-only) so it is
    skipped; the adjust grades come from `spec.adjust`.
    """
    base: dict[str, float] = {}
    for target in MOD_TARGETS:
        if target in ADJUST_TARGETS:
            continue
        if hasattr(spec, target):
            base[target] = _num(getattr(spec, target), 0.0)
    base.update(_adjust_dict(getattr(spec, "adjust", None)))
    return base


def base_from_kwargs(kwargs: dict) -> dict[str, float]:
    """Collect the current MOD_TARGETS values from render kwargs + adjust."""
    if not isinstance(kwargs, dict):
        return {}
    base: dict[str, float] = {}
    for target in MOD_TARGETS:
        if target in ADJUST_TARGETS:
            continue
        if target in kwargs:
            base[target] = _num(kwargs[target], 0.0)
    base.update(_adjust_dict(kwargs.get("adjust")))
    return base


def apply_values_to_kwargs(kwargs: dict, vals: dict[str, float]) -> dict:
    """Return a shallow copy of `kwargs` with the resolved values applied.

    Keys absent from `kwargs` are skipped (except ADJUST_TARGETS, which are
    folded into a fresh `Adjust`). The caller's dict and `Adjust` are never
    mutated.
    """
    out = dict(kwargs)
    adjust_vals = {k: v for k, v in vals.items() if k in ADJUST_TARGETS}
    if adjust_vals:
        d = _adjust_dict(out.get("adjust"))
        d.update(adjust_vals)
        out["adjust"] = Adjust(**d)
    for k, v in vals.items():
        if k in ADJUST_TARGETS:
            continue
        if k in kwargs:
            out[k] = v
    return out


def apply_modulation_to_spec(spec, mod, t: float = 0.0, u: float = 0.0) -> object:
    """Resolve `mod` against `spec` and mutate the spec in place.

    Values with no matching spec field/attribute (`motion_amount`) are
    skipped. Adjust grades replace `spec.adjust` with a copied `Adjust`
    (never the caller's object). Returns the same spec.
    """
    vals = resolve_modulation(mod, base_from_spec(spec), t, u)
    adjust_vals = {k: v for k, v in vals.items() if k in ADJUST_TARGETS}
    if adjust_vals:
        d = _adjust_dict(getattr(spec, "adjust", None))
        d.update(adjust_vals)
        spec.adjust = Adjust(**d)
    for k, v in vals.items():
        if k in ADJUST_TARGETS:
            continue
        if hasattr(spec, k):
            setattr(spec, k, v)
    return spec


def apply_modulation_to_kwargs(kwargs: dict, mod, t: float = 0.0, u: float = 0.0) -> dict:
    """Resolve `mod` against `kwargs` and return a new kwargs dict."""
    return apply_values_to_kwargs(kwargs, resolve_modulation(mod, base_from_kwargs(kwargs), t, u))


def resolve_preset(preset, t: float = 0.0, u: float = 0.0) -> object:
    """Return a copy of `preset` with the matrix baked at (t, u).

    An empty matrix returns the same object untouched. Otherwise a shallow
    copy is made, the resolved values are set on it, and its `mod` is cleared
    so a later `to_render_kwargs()` does not apply the matrix twice.
    """
    mod = normalize_mod(getattr(preset, "mod", None))
    if not mod:
        return preset
    p = copy.copy(preset)
    base = {target: _num(getattr(preset, target), 0.0) for target in MOD_TARGETS}
    vals = resolve_modulation(mod, base, t, u)
    for target, value in vals.items():
        setattr(p, target, value)
    p.mod = None
    return p
