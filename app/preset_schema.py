"""Preset schema: declarative field table, coercion and schema version.

Single source of truth for field names, kinds, validation rules and
the SCHEMA_VERSION chain. Moved verbatim from app/presets.py (SPLIT F).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.canvas import CROP_MODES, ratio_names
from app.dither import METHODS
from app.fx import normalize_custom_palette, parse_hex
from app.gif import GIF_MODES
from app.palettes import palette_names


# ---------------------------------------------------------------------------
# Declarative field schema: single source for validate/to_dict/from_dict.
# Adding a field = 1 @dataclass line + 1 line here (was: 5 edits).
# kind: int|float|str|bool|colors. rule: ("range", lo, hi) | ("oneof", values|key)
#        | ("hex",) | ("hexreq",) | ("palette",) | () = no check.
# Dynamic oneof keys: METHODS, PALETTES, RATIOS, CROPS, GIFMODES.
# ---------------------------------------------------------------------------
def _canvas_ratios():
    from app.canvas import CUSTOM_RATIO, ratio_names

    return [*ratio_names(), CUSTOM_RATIO]


_DYNAMIC_CHOICES = {
    "METHODS": lambda: METHODS,
    "PALETTES": palette_names,
    "RATIOS": ratio_names,
    "CANVAS_RATIOS": _canvas_ratios,
    "CROPS": lambda: CROP_MODES,
    "GIFMODES": lambda: GIF_MODES,
}


@dataclass(frozen=True)
class _Field:
    name: str
    kind: str
    rule: tuple = ()

    def _oneof_values(self):
        key = self.rule[1]
        vals = _DYNAMIC_CHOICES[key]() if isinstance(key, str) else key
        return tuple(vals)

    def check_value(self, value) -> None:
        if not self.rule:
            return
        kind = self.rule[0]
        if kind == "range":
            _, lo, hi = self.rule
            v = float(value)
            if not lo <= v <= hi:
                raise ValueError(f"{self.name} out of range {lo:g}-{hi:g}: {value}")
        elif kind == "range0":
            # 0 = auto (follows ratio+export_size); else, normal range.
            _, lo, hi = self.rule
            v = float(value)
            if v != 0 and not lo <= v <= hi:
                raise ValueError(f"{self.name} out of range 0 or {lo:g}-{hi:g}: {value}")
        elif kind == "range_none":
            # None = native/off (missing-key migration); else, normal range.
            if value is None:
                return
            _, lo, hi = self.rule
            v = float(value)
            if not lo <= v <= hi:
                raise ValueError(f"{self.name} out of range {lo:g}-{hi:g}: {value}")
        elif kind == "oneof":
            vals = self._oneof_values()
            ok = str(value) in [str(x) for x in vals] if self.kind == "str" else value in vals
            # numerics with bool: int(True)==1, avoided by comparing types via int()
            if not ok and self.kind == "int":
                try:
                    ok = int(value) in [int(x) for x in vals]
                except (TypeError, ValueError):
                    ok = False
            if not ok:
                raise ValueError(f"invalid {self.name}: {value!r}")
        elif kind == "hex":
            if value and parse_hex(value) is None:
                raise ValueError(f"{self.name} is not #RRGGBB hex: {value!r}")
        elif kind == "hexreq":
            if parse_hex(value) is None:
                raise ValueError(f"{self.name} is not #RRGGBB hex: {value!r}")
        elif kind == "palette":
            normalize_custom_palette(value)
        else:  # pragma: no cover - tabla cerrada
            raise ValueError(f"unknown rule: {kind}")


FIELDS: tuple[_Field, ...] = (
    _Field("name", "str"),
    _Field("method", "str", ("oneof", "METHODS")),
    _Field("palette", "str", ("oneof", "PALETTES")),
    _Field("pixel_size", "int", ("range", 1, 8)),
    _Field("threshold", "int", ("range", 1, 254)),
    _Field("serpentine", "bool"),
    _Field("linear_light", "bool"),
    _Field("rosette", "str", ("oneof", ("standard", "alt", "single"))),
    _Field("cmyk_lpi", "int", ("range0", 35, 200)),
    _Field("brightness", "float", ("range", 0.0, 3.0)),
    _Field("contrast", "float", ("range", 0.0, 3.0)),
    _Field("saturation", "float", ("range", 0.0, 3.0)),
    _Field("midtones", "float", ("range", 0.0, 2.0)),
    _Field("highlights", "float", ("range", -100.0, 100.0)),
    _Field("palette_depth", "int", ("range", 0, 16)),
    _Field("ratio", "str", ("oneof", "CANVAS_RATIOS")),
    _Field("canvas_w", "int", ("range0", 64, 8000)),
    _Field("canvas_h", "int", ("range0", 64, 8000)),
    _Field("crop_mode", "str", ("oneof", "CROPS")),
    _Field("focus_x", "float", ("range", 0.0, 100.0)),
    _Field("focus_y", "float", ("range", 0.0, 100.0)),
    _Field("crop_zoom", "float", ("range", 1.0, 4.0)),
    _Field("pre_blur", "float", ("range", 0.0, 5.0)),
    _Field("pre_sharpen", "int", ("oneof", (0, 1, 2, 3))),
    _Field("pre_hue", "float", ("range", -180.0, 180.0)),
    _Field("pre_denoise", "int", ("oneof", (0, 1, 2, 3, 4, 5))),
    _Field("pre_smooth", "float", ("range", 0.0, 5.0)),
    _Field("glow_radius", "float", ("range", 0.0, 50.0)),
    _Field("glow_intensity", "float", ("range", 0.0, 100.0)),
    _Field("grain", "float", ("range", 0.0, 100.0)),
    _Field("grain_seed", "int", ("range", 0, 999999)),
    _Field("grain_shadows", "float", ("range", -1.0, 1.0)),
    _Field("detail", "float", ("range", 0.0, 2.0)),
    # screen_angle uses range_none (None-able range): None = native screen
    # (missing-key migration for old dicts), else degrees 0-179.
    _Field("screen_angle", "float", ("range_none", 0.0, 179.0)),
    _Field("vignette", "float", ("range", 0.0, 100.0)),
    _Field("scanlines", "int", ("oneof", (0, 2, 3, 4, 6, 8))),
    _Field("replace_color", "str", ("hex",)),
    _Field("custom_palette", "colors", ("palette",)),
    _Field("vector_export", "bool"),
    _Field("vector_cell", "int", ("range", 4, 16)),
    _Field("vector_black", "bool"),
    _Field("glitch_chroma", "int", ("range", 0, 20)),
    _Field("glitch_slice_seed", "int", ("range", 0, 999999)),
    _Field("glitch_slice_bands", "int", ("oneof", (0, 2, 3, 4, 6, 8, 12, 16))),
    _Field("glitch_slice_max", "int", ("range", 0, 64)),
    _Field("gif_export", "bool"),
    _Field("gif_frames", "int", ("range", 2, 900)),
    _Field("gif_mode", "str", ("oneof", "GIFMODES")),
    _Field("gif_fps", "int", ("range", 2, 60)),
    _Field("gif_size", "int", ("range", 64, 8000)),
    _Field("gif_pingpong", "bool"),
    _Field("motion_amount", "float", ("range", 0.0, 3.0)),
    _Field("mod_step", "float", ("range", 0.0, 64.0)),
    _Field("color_blend", "float", ("range", 0.0, 100.0)),
    _Field("bg_mode", "str", ("oneof", ("off", "linear", "radial", "image"))),
    _Field("bg_color", "str", ("hex",)),
    _Field("bg_color_b", "str", ("hex",)),
    _Field("bg_angle", "float", ("range", 0.0, 360.0)),
    _Field("bg_scale", "float", ("range", 25.0, 200.0)),
    # export_size is DERIVED (property = max(canvas_w, canvas_h)): the FIELDS
    # entry keeps validate()/to_dict()/from_dict/fuzz walking it, but it is
    # never stored — the constructor kwarg is migration input only.
    _Field("export_size", "int", ("range", 64, 8000)),
    _Field("export_format", "str", ("oneof", ("png", "jpg", "webp"))),
    _Field("export_quality", "int", ("range", 1, 100)),
    _Field("duotone_dark", "str", ("hex",)),
    _Field("duotone_light", "str", ("hex",)),
    _Field("duotone_mid", "float", ("range", 0.0, 100.0)),
    _Field("posterize", "int", ("oneof", (0, 2, 3, 4, 5, 6, 7, 8))),
    _Field("split_tone", "float", ("range", 0.0, 100.0)),
    _Field("fade", "float", ("range", 0.0, 100.0)),
    _Field("gradient_stops", "stack"),
    _Field("glow_threshold", "int", ("range", 0, 255)),
    _Field("halftone", "int", ("oneof", (0, *range(3, 13)))),
    _Field("halftone_shape", "str", ("oneof", ("dots", "lines"))),
    _Field("dust", "float", ("range", 0.0, 100.0)),
    _Field("dust_seed", "int", ("range", 0, 999999)),
    _Field("border", "int", ("range", 0, 64)),
    _Field("border_color", "str", ("hexreq",)),
    _Field("letterbox", "int", ("range", 0, 25)),
    _Field("pixelsort", "int", ("range", 0, 255)),
    _Field("pixelsort_seed", "int", ("range", 0, 999999)),
    _Field("wave", "int", ("range", 0, 30)),
    _Field("wave_seed", "int", ("range", 0, 999999)),
    _Field("mosh", "float", ("range", 0.0, 100.0)),
    _Field("mosh_mode", "str", ("oneof", (
        "blocks", "smear", "ghost", "rows", "chroma", "crush", "speckle",
        "bleed", "hold", "tear", "vsort", "drip", "prism"))),
    _Field("mosh_seed", "int", ("range", 0, 999999)),
    _Field("mosh_size", "int", ("range", 10, 200)),
    _Field("grille", "int", ("oneof", (0, 2, 3))),
    _Field("jpeg", "float", ("range", 0.0, 100.0)),
    _Field("post_blur", "float", ("range", 0.0, 5.0)),
    _Field("post_sharpen", "int", ("oneof", (0, 1, 2, 3))),
    _Field("fx_stack", "stack"),
    _Field("motif", "stack"),
    _Field("ascii", "stack"),
    _Field("stencil", "stack"),
    _Field("riso", "stack"),
    _Field("warp", "stack"),
    _Field("drift_pattern", "str", ("oneof", (
        "off", "hum_bar", "roll", "crawl", "snow",
        "weave", "flicker", "moire", "sweep", "jitter"))),
    _Field("drift_amount", "float", ("range", 0.0, 100.0)),
    _Field("drift_speed", "float", ("range", 0.25, 4.0)),
    _Field("drift_position", "float", ("range", 0.0, 100.0)),
    _Field("drift_seed", "int", ("range", 0, 999999)),
    _Field("dissolve_amount", "float", ("range", 0.0, 2.0)),
    _Field("dissolve_seed", "int", ("range", 0, 999999)),
    _Field("dissolve_wind_x", "float", ("range", -500.0, 500.0)),
    _Field("dissolve_wind_y", "float", ("range", -500.0, 500.0)),
    _Field("dissolve_mode", "str", ("oneof", ("wind", "random", "burst", "suction",
                                              "vortex", "rain", "rise", "wave",
                                              "ripple", "flow", "blocks",
                                              "spiral", "stream", "scatter"))),
    _Field("dissolve_stagger", "str", ("oneof", ("off", "rank", "radial", "scan", "sweep"))),
    _Field("dissolve_ease", "str", ("oneof", ("sine", "cubic", "linear", "elastic", "bounce"))),
    _Field("dissolve_dotsize", "int", ("range", 1, 4)),
    _Field("dissolve_travel", "float", ("range", 0.0, 1.0)),
    _Field("dissolve_path", "str", ("oneof", ("pour", "arc", "swirl", "braid"))),
    _Field("dissolve_match", "str", ("oneof", ("morton", "smooth", "hilbert", "radial"))),
    _Field("dissolve_dot_shape", "str", ("oneof", ("square", "round"))),
    _Field("dissolve_tint", "float", ("range", 0.0, 1.0)),
    _Field("dissolve_trail", "int", ("range", 0, 8)),
    _Field("dissolve_shade", "bool"),
    _Field("dissolve_speed", "float", ("range", 0.25, 4.0)),
    _Field("dissolve_hold", "float", ("range", 0.0, 3.0)),
    _Field("dissolve_length", "float", ("range", 0.0, 99.9)),
    _Field("dissolve_loop", "bool"),
    _Field("paste_mode", "str", ("oneof", ("off", "paper", "riso", "fiber"))),
    _Field("paste_opacity", "float", ("range", 0.0, 100.0)),
    _Field("paste_blend", "str", ("oneof", ("overlay", "multiply", "screen"))),
    _Field("paste_seed", "int", ("range", 0, 999999)),
    _Field("pal_seed", "int", ("range", 0, 999999)),
    _Field("chaos_seed", "int", ("range", 0, 999999)),
    _Field("pre_warp", "float", ("range", 0.0, 200.0)),
    _Field("pre_warp_scale", "float", ("range", 0.5, 8.0)),
    _Field("warp_seed", "int", ("range", 0, 999999)),
    _Field("warp_random", "bool"),
    _Field("pre_warp_rise", "float", ("range", 0.0, 1.0)),
    _Field("pre_warp_drift", "float", ("range", 0.0, 1.0)),
    _Field("pre_warp_twist", "float", ("range", 0.0, 1.0)),
    _Field("pre_goo", "float", ("range", 0.0, 1.0)),
    _Field("pre_goo_blobs", "int", ("range", 1, 24)),
    _Field("pre_goo_thresh", "float", ("range", 0.0, 1.0)),
    _Field("goo_seed", "int", ("range", 0, 999999)),
    _Field("goo_random", "bool"),
    _Field("pre_caustic", "float", ("range", 0.0, 1.0)),
    _Field("pre_caustic_scale", "float", ("range", 0.5, 8.0)),
    _Field("caustic_seed", "int", ("range", 0, 999999)),
    _Field("caustic_random", "bool"),
    _Field("pre_morpho", "float", ("range", 0.0, 1.0)),
    _Field("pre_morpho_preset", "str", ("oneof", ("coral", "mitosis", "labyrinth"))),
    _Field("morpho_seed", "int", ("range", 0, 999999)),
    _Field("morpho_random", "bool"),
    _Field("pre_ink", "float", ("range", 0.0, 1.0)),
    _Field("ink_seed", "int", ("range", 0, 999999)),
    _Field("ink_random", "bool"),
    _Field("ink_scale", "float", ("range", 0.25, 2.5)),
    _Field("ink_flow", "float", ("range", 0.1, 2.5)),
    _Field("ink_swirl", "float", ("range", 0.0, 2.5)),
    _Field("ink_density", "float", ("range", 0.0, 1.0)),
    _Field("ink_splats", "int", ("range", 3, 24)),
    _Field("ink_spread", "int", ("range", 4, 60)),
    _Field("ink_detail", "float", ("range", 0.0, 1.0)),
    _Field("ink_vorticity", "float", ("range", 0.0, 60.0)),
    _Field("ink_vel_diss", "float", ("range", 0.0, 1.0)),
    _Field("ink_dye_diss", "float", ("range", 0.0, 1.0)),
    _Field("ink_dye_gain", "float", ("range", 0.5, 5.0)),
    _Field("ink_splat_sigma", "float", ("range", 0.3, 1.5)),
    _Field("ink_pressure", "int", ("range", 8, 48)),
    _Field("ink_cfl", "float", ("range", 0.5, 3.0)),
    _Field("ink_vel_side", "int", ("oneof", (96, 128, 160))),
    _Field("ink_dye_side", "int", ("oneof", (256, 384, 512, 640))),
    _Field("ink_deform", "float", ("range", 0.0, 1.0)),
    _Field("liquid_method", "str", ("oneof", ("water", "water_oil"))),
    _Field("pre_liquid_flow", "str", ("oneof", ("sine", "linear", "pingpong"))),
    _Field("liquid_speed", "int", ("oneof", (1, 2, 3, 4))),
    _Field("liquid_hold", "float", ("range", 0.0, 3.0)),
    _Field("mix_seed", "int", ("range", 0, 999999)),
    _Field("mod", "stack"),
)


def _coerce(kind: str, value):
    if kind == "float" and value is None:
        return None  # None-able float (screen_angle None = native screen)
    if kind == "int":
        return int(value)
    if kind == "float":
        return float(value)
    if kind == "str":
        return str(value)
    if kind == "bool":
        return bool(value)
    return value  # colors/stack: passthrough (validates, no transform)


def normalize_method(value) -> str:
    """Load-boundary alias resolution: shiaufan->stucki, sierra->sierralite,
    diag->pattern (redundancy matrix d = 0.0000, pattern canonical).

    Unknown ids pass through (check_value rejects them later); the schema
    still accepts the full METHODS roster so old dicts validate.
    """
    from app.dither import canonical

    return canonical(str(value))


def _field_default(name: str):
    # Lazy: Preset lives in app.preset_model since SPLIT F (was a module global).
    from app.preset_model import Preset
    if name == "export_size":
        # Derived property: the dataclass default slot holds the property
        # object (same-name InitVar), so missing keys migrate as 3000.
        return 3000
    return Preset.__dataclass_fields__[name].default


# ---------------------------------------------------------------------------
# Preset schema chain: 0 -> 1 -> 2 -> 3 -> 4.
# 0: legacy dicts without "schema" (canvas W/H derived ad hoc via doc_dimensions).
# 1: to_dict stamps {"schema": 1}; from_dict reads d.get("schema", 0):
#    0 runs the legacy canvas migration below; >1 (unknown future) loads
#    known fields best-effort and never raises for the version itself
#    (validate() rules the known fields).
# 2: adds linear_light (P10, default False = current look): to_dict stamps
#    {"schema": 2}; v0/v1 dicts without the key load False via FIELDS default.
# 3: adds grain_shadows (tone-weighted pre-dither grain, default 0.0 =
#    uniform/legacy): same missing-key migration as v2. Still unreleased:
#    later tasks extend 3 with one migration line each (never touch 0->1->2).
#    stencil (Task 9): Preset.stencil dict | None, missing key -> None
#    (stack-kind passthrough, no coercion).
#    detail (Task 12): Preset.detail float 0-2, missing key -> 0.0
#    (luma-unsharp pre-dither, 0 = off = legacy bytes).
#    screen_angle (Task 13): Preset.screen_angle float | None, missing
#    key -> None (analytic screen rotation 0-179 deg, None = native).
#    riso (Task 10): Preset.riso dict | None, missing key -> None
#    (stack-kind passthrough, no coercion).
#    warp (Task 11): Preset.warp dict | None, missing key -> None
#    (stack-kind passthrough, no coercion).
# 4: adds mod (preset modulation matrix, default None = off); missing key -> None.
# ---------------------------------------------------------------------------
SCHEMA_VERSION = 4
