"""TRAKKART presets — JSON in presets/ (bundled + user).

Format: {"name", "method", "palette", "pixel_size", "threshold"}.
Bundled ones are created if missing (never overwrite user edits).
"""

from __future__ import annotations

import copy
import json
from dataclasses import InitVar, asdict, dataclass
from pathlib import Path

from app.adjust import Adjust
from app.canvas import CROP_MODES, CUSTOM_RATIO, ratio_names
from app.dither import METHODS
from app.fx import normalize_custom_palette, parse_hex
from app.gif import GIF_MODES
from app.palettes import palette_names

PRESETS_DIR = Path(__file__).resolve().parent.parent / "presets"

_BUNDLED_DIR = PRESETS_DIR  # repo copy (frozen: _MEIPASS, read-only seed)


def _user_dir() -> Path:
    """Writable user dir (data/presets). Frozen-safe; explicit arg wins."""
    from app.paths import get_presets_dir

    return get_presets_dir()


def _default_dir() -> Path:
    # Test seam: a monkeypatched PRESETS_DIR keeps working as the default.
    if PRESETS_DIR != _BUNDLED_DIR:
        return Path(PRESETS_DIR)
    return _user_dir()


BUNDLED: dict[str, dict] = {
    "SLIME_FS": {"method": "floyd", "palette": "SLIME", "pixel_size": 2, "threshold": 128},
    "VAPOR_BAYER8": {"method": "bayer8", "palette": "VAPOR", "pixel_size": 3, "threshold": 128},
    "EMBER_BW": {"method": "floyd", "palette": "BW", "pixel_size": 2, "threshold": 128},
    "CRT_HARD": {"method": "bayer4", "palette": "BW", "pixel_size": 4, "threshold": 160},
    "ASH_WIND": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                 "dissolve_mode": "wind", "dissolve_amount": 1.0, "dissolve_seed": 53596,
                 "dissolve_wind_x": 140.0, "dissolve_wind_y": -50.0, "dissolve_speed": 1.0},
    "DUST_RANDOM": {"method": "floyd", "palette": "BW", "pixel_size": 2, "threshold": 128,
                    "dissolve_mode": "random", "dissolve_amount": 1.0, "dissolve_seed": 12345,
                    "dissolve_speed": 1.0},
    "CANVAS_916": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                   "ratio": "9:16", "export_size": 1920,
                   "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 30,
                   "dissolve_hold": 2.7, "dissolve_loop": True},
    "SPOTIFY_916": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "ratio": "9:16", "export_size": 1024,
                    "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 30,
                    "dissolve_hold": 1.5, "dissolve_loop": True},
    "YT_THUMB": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                 "ratio": "16:9", "export_size": 1280},
    "DISTRO_3000": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "ratio": "1:1", "export_size": 3000,
                    "export_format": "jpg", "export_quality": 90},
    "APPLE_MOTION": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                     "ratio": "1:1", "export_size": 4000,
                     "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 24,
                     "dissolve_loop": True},
    "APPLE_MOTION_TALL": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                          "ratio": "3:4", "export_size": 3000,
                          "gif_mode": "dissolve", "gif_frames": 64, "gif_fps": 24,
                          "dissolve_loop": True},
    "SQUARE_11": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                  "ratio": "1:1", "export_size": 1080},
    "PORTRAIT_45": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "ratio": "4:5", "export_size": 1350},
    "EMBER_RISE": {"method": "floyd", "palette": "BW", "pixel_size": 2, "threshold": 128,
                   "dissolve_mode": "rise", "dissolve_amount": 1.0, "dissolve_seed": 53596,
                   "dissolve_speed": 1.0},
    "GRAVITY_DROP": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                     "dissolve_mode": "rain", "dissolve_amount": 1.0, "dissolve_seed": 53596,
                     "dissolve_speed": 1.0},
    "POUR_FAKE": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                  "dissolve_mode": "flow", "dissolve_stagger": "rank",
                  "dissolve_amount": 0.5, "dissolve_seed": 777,
                  "dissolve_speed": 1.0},
    "POUR_ARC": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                 "dissolve_mode": "wind", "dissolve_stagger": "sweep",
                 "dissolve_amount": 0.8, "dissolve_seed": 53596,
                 "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                 "dissolve_path": "arc"},
    "INK_SWIRL": {"method": "bayer8", "palette": "SLIME", "pixel_size": 3, "threshold": 128,
                  "dissolve_mode": "flow", "dissolve_stagger": "rank",
                  "dissolve_amount": 0.8, "dissolve_seed": 777,
                  "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                  "dissolve_path": "swirl", "dissolve_tint": 1.0},
    "GHOST_BRAID": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                    "dissolve_mode": "stream", "dissolve_stagger": "rank",
                    "dissolve_amount": 0.8, "dissolve_seed": 4242,
                    "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                    "dissolve_path": "braid", "dissolve_trail": 6},
    "HECKEL_SHADE": {"method": "bayer8", "palette": "BW", "pixel_size": 3, "threshold": 128,
                     "dissolve_mode": "spiral", "dissolve_stagger": "radial",
                     "dissolve_amount": 0.8, "dissolve_seed": 53596,
                     "dissolve_speed": 1.0, "dissolve_travel": 1.0,
                     "dissolve_path": "pour", "dissolve_dotsize": 3,
                     "dissolve_shade": True},
}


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
        "bleed", "hold", "tear"))),
    _Field("mosh_seed", "int", ("range", 0, 999999)),
    _Field("mosh_size", "int", ("range", 10, 200)),
    _Field("grille", "int", ("oneof", (0, 2, 3))),
    _Field("jpeg", "float", ("range", 0.0, 100.0)),
    _Field("post_blur", "float", ("range", 0.0, 5.0)),
    _Field("post_sharpen", "int", ("oneof", (0, 1, 2, 3))),
    _Field("fx_stack", "stack"),
    _Field("motif", "stack"),
    _Field("ascii", "stack"),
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
    _Field("liquid_method", "str", ("oneof", ("water", "water_oil"))),
    _Field("pre_liquid_flow", "str", ("oneof", ("sine", "linear", "pingpong"))),
    _Field("liquid_speed", "int", ("oneof", (1, 2, 3, 4))),
    _Field("liquid_hold", "float", ("range", 0.0, 3.0)),
    _Field("mix_seed", "int", ("range", 0, 999999)),
)


def _coerce(kind: str, value):
    if kind == "int":
        return int(value)
    if kind == "float":
        return float(value)
    if kind == "str":
        return str(value)
    if kind == "bool":
        return bool(value)
    return value  # colors/stack: passthrough (validates, no transform)


def _field_default(name: str):
    if name == "export_size":
        # Derived property: the dataclass default slot holds the property
        # object (same-name InitVar), so missing keys migrate as 3000.
        return 3000
    return Preset.__dataclass_fields__[name].default


# ---------------------------------------------------------------------------
# Preset schema chain: 0 -> 1 -> 2.
# 0: legacy dicts without "schema" (canvas W/H derived ad hoc via doc_dimensions).
# 1: to_dict stamps {"schema": 1}; from_dict reads d.get("schema", 0):
#    0 runs the legacy canvas migration below; >1 (unknown future) loads
#    known fields best-effort and never raises for the version itself
#    (validate() rules the known fields).
# 2: adds linear_light (P10, default False = current look): to_dict stamps
#    {"schema": 2}; v0/v1 dicts without the key load False via FIELDS default.
# ---------------------------------------------------------------------------
SCHEMA_VERSION = 2


@dataclass
class Preset:
    name: str = ""
    method: str = "bayer4"
    palette: str = "SLIME"
    pixel_size: int = 2
    threshold: int = 128
    serpentine: bool = False  # v1.9: alternate ED scan direction per row
    linear_light: bool = False  # P10: dither ED/ordered/hilbert en luz lineal (EOTF sRGB exacta)
    rosette: str = "standard"  # v1.9B: CMYK screen assignment
    cmyk_lpi: int = 0  # v1.9B: 0 = legacy 8px cell, else lines/inch @ dpi
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    midtones: float = 1.0
    highlights: float = 0.0
    palette_depth: int = 0
    ratio: str = "1:1"
    canvas_w: int = 0  # 0 = auto from ratio+export_size (constructor materializes concrete W/H)
    canvas_h: int = 0  # custom keeps explicit W/H (constructor never touches it)
    crop_mode: str = "cover"
    focus_x: float = 50.0
    focus_y: float = 50.0
    crop_zoom: float = 1.0
    pre_blur: float = 0.0
    pre_sharpen: int = 0
    pre_hue: float = 0.0
    pre_denoise: int = 0
    pre_smooth: float = 0.0
    pre_warp: float = 0.0  # LIQUID E1: domain-warp px, 0 = off
    pre_warp_scale: float = 2.0  # warp noise frequency
    warp_seed: int = 0x51A7  # warp field pattern (re-rollable)
    warp_random: bool = False  # full-random field per animated frame (opt-in: not loop-perfect, not reproducible)
    pre_warp_rise: float = 0.0  # LIQUID warp Rise: upward lava drift 0-1, 0 = classic marble
    pre_warp_drift: float = 1.0  # Rise slow-flow strength 0-1 (1 = full)
    pre_warp_twist: float = 1.0  # Rise fast-twist strength 0-1 (1 = full)
    pre_goo: float = 0.0  # LIQUID E2: metaball lift, 0 = off
    pre_goo_blobs: int = 6  # blob count 1-24
    pre_goo_thresh: float = 0.5  # merge threshold 0-1
    goo_seed: int = 0x607  # blob layout (re-rollable)
    goo_random: bool = False  # fresh blob layout per animated frame (opt-in)
    pre_caustic: float = 0.0  # LIQUID E3: water filaments, 0 = off
    pre_caustic_scale: float = 2.0  # filament frequency 0.5-8
    caustic_seed: int = 0xCA57  # wave directions (re-rollable)
    caustic_random: bool = False  # fresh wave set per animated frame (opt-in)
    liquid_method: str = "water"  # LIQUID v2.17: water | water_oil (frozen recipe)
    pre_liquid_flow: str = "sine"  # timeline envelope: sine | linear | pingpong
    liquid_speed: int = 1  # traversals per clip 1-4 (int: joints stay shut)
    liquid_hold: float = 0.0  # joint dwell 0-3 s nominal (no extra frames)
    mix_seed: int = 0x6D17  # oil blob layout (re-rollable)
    glow_radius: float = 0.0
    glow_intensity: float = 0.0
    grain: float = 0.0
    grain_seed: int = 0x7A4B  # texture grain pattern (re-rollable)
    vignette: float = 0.0
    scanlines: int = 0
    replace_color: str = ""
    custom_palette: list | None = None
    vector_export: bool = False
    vector_cell: int = 8
    vector_black: bool = False  # v1.3: black ink only over transparent (print)
    glitch_chroma: int = 0
    glitch_slice_seed: int = 0x6A17  # slice band offsets (re-rollable)
    glitch_slice_bands: int = 0
    glitch_slice_max: int = 24
    gif_export: bool = False
    gif_frames: int = 6
    gif_mode: str = "both"
    gif_fps: int = 8
    gif_size: int = 1200  # single anim: used by the VIDEO preview and the exported GIF
    gif_pingpong: bool = False
    motion_amount: float = 1.0  # animation intensity: 0 = freeze, 1 = legacy, up to 3
    export_size: InitVar[int | None] = None  # migration input (property below); None = keep/3000
    export_format: str = "png"  # png | jpg | webp
    export_quality: int = 90  # jpg/webp only, 1-100
    # -- grade (pack A) --
    duotone_dark: str = ""  # #RRGGBB or "" = off (needs duotone_light)
    duotone_light: str = ""
    duotone_mid: float = 50.0  # cut 0-100
    posterize: int = 0  # 0 = off, 2-8 levels
    split_tone: float = 0.0  # 0-100
    fade: float = 0.0  # 0-100
    gradient_stops: list | None = None  # N-stop ramp [(pos, hex)]; None/[] = off
    glow_threshold: int = 0  # 0-255, 0 = everything glows
    # -- texture/decay (pack B) --
    halftone: int = 0  # 0 = off, else 3-12 px per cell
    halftone_shape: str = "dots"  # dots | lines
    dust: float = 0.0  # 0-100
    dust_seed: int = 0xD57  # dust/scratch pattern (re-rollable)
    border: int = 0  # 0-64 px, 0 = off
    border_color: str = "#000000"
    letterbox: int = 0  # 0-25 % per side, 0 = off
    # -- extra glitch (pack C) --
    pixelsort: int = 0  # luminance threshold 0-255, 0 = off
    pixelsort_seed: int = 0x9150  # sort tie-break pattern (re-rollable)
    wave: int = 0  # px amplitude 0-30, 0 = off
    wave_seed: int = 0x9A9E  # wave phase pattern (re-rollable)
    mosh: float = 0.0  # 0-100
    mosh_mode: str = "blocks"  # datamosh flavor (app/mosh.py)
    mosh_seed: int = 0  # variation 0-999999 (re-rolls the damage)
    mosh_size: int = 100  # feature scale % (100 = classic)
    grille: int = 0  # 0 = off, 2 | 3
    # -- v1.2 stackable FX --
    jpeg: float = 0.0  # JPEG glitch 0-100, 0 = off
    post_blur: float = 0.0  # post blur 0.0-5.0 (post-dither, in stack)
    post_sharpen: int = 0  # post sharpen 0-3 (post-dither, in stack)
    fx_stack: list | None = None  # None = legacy order; else [{id, enabled}]
    # -- v1.3 motif --
    motif: dict | None = None  # None = default_config(); {"bands": [{shape, size}x4]}
    ascii: dict | None = None  # None = ASCII_DEFAULTS; {"charset", columns, gamma, color, ink, bg, dither, invert}
    # -- v1.4 signal drift + paste-up --
    drift_pattern: str = "off"  # Signal Drift pattern pre-dither
    drift_amount: float = 0.0  # 0-100, 0 = off
    drift_speed: float = 1.0  # traversals per clip 0.25-4.0
    drift_position: float = 50.0  # still freeze 0-100 (50 = mid-traverse)
    drift_seed: int = 0xD81F  # drift mask pattern (re-rollable)
    # -- v1.6 particle disperse (solo dispersion) --
    dissolve_amount: float = 1.0  # 0-2, 0 = off (identity)
    dissolve_seed: int = 53596  # deterministic pattern
    dissolve_wind_x: float = 120.0  # px at full disperse
    dissolve_wind_y: float = -40.0  # px at full disperse
    dissolve_mode: str = "wind"  # 14 particle fields (F1+F3); wind = legacy
    dissolve_stagger: str = "off"  # release order: off | rank | radial | scan | sweep
    dissolve_ease: str = "sine"  # loop envelope: sine (legacy) | cubic | linear | elastic | bounce
    dissolve_dotsize: int = 1  # max dot swell 1-4px with the envelope (1 = legacy 1px)
    dissolve_travel: float = 1.0  # F3 destination matching 0-1 (1 = pour, 0 = legacy cloud-reform)
    dissolve_path: str = "pour"  # F3 travel flourish: pour | arc | swirl | braid
    dissolve_match: str = "smooth"  # F3 pairing: smooth (organic) | morton (legacy blocks)
    dissolve_dot_shape: str = "square"  # F2 dot raster: square (legacy) | round
    dissolve_tint: float = 0.0  # F4 source-color dots 0-1 (0 = legacy BW)
    dissolve_trail: int = 0  # F5 ghost-dot trail frames 0-8 (0 = legacy)
    dissolve_shade: bool = False  # F6 Heckel dot-size by darkness (off = uniform)
    dissolve_speed: float = 1.0  # traversals per clip 0.25-4.0
    dissolve_hold: float = 1.0  # still pause per end, seconds 0-3
    dissolve_length: float = 5.0  # legacy total-length request (compat only:
    # Hold-manda ignores it; Length is derived = (trans + holds) / fps)
    dissolve_loop: bool = True  # morph closes the loop (last -> first, no hard cut)
    paste_mode: str = "off"  # paper | riso | fiber overlay post-dither
    paste_opacity: float = 0.0  # 0-100, 0 = off
    paste_blend: str = "overlay"  # overlay | multiply | screen
    paste_seed: int = 0x9A57  # paper fiber pattern (re-rollable)
    pal_seed: int = 0  # palette 🎲 seed (replayable generation)
    chaos_seed: int = 0  # Surprise me / Adjust 🎲 seed (replayable)

    # R0: export_size is a DERIVED property (max(canvas_w, canvas_h)), not a
    # stored field. The InitVar above keeps `Preset(..., export_size=X)`
    # working as migration input (constructor, from_dict, replace).
    @property
    def export_size(self) -> int:  # noqa: F811 (same-name InitVar above is the migration input)
        """Derived long side of the document (canvas wins)."""
        try:
            return max(int(self.canvas_w or 0), int(self.canvas_h or 0))
        except (TypeError, ValueError):
            return 0

    def __post_init__(self, export_size) -> None:
        """Migrate legacy `export_size` into concrete canvas W/H.

        Only when the canvas is auto (0,0) and the ratio is a preset:
        W/H = canvas_size_for(ratio, export_size) with the legacy rounding
        (no clamping, so out-of-range sizes still fail validate()). Concrete
        canvas wins (export_size ignored); custom never migrates.
        """
        if self.ratio == CUSTOM_RATIO:
            return
        try:
            cw, ch = int(self.canvas_w or 0), int(self.canvas_h or 0)
        except (TypeError, ValueError):
            return
        if cw != 0 or ch != 0:
            return  # concrete (or partial) canvas wins; export_size is derived
        try:
            es = 3000 if export_size is None else int(export_size)
        except (TypeError, ValueError):
            es = 3000
        from app.canvas import RATIOS, canvas_size_for, doc_dimensions

        try:
            if self.ratio in RATIOS:
                w, h = canvas_size_for(self.ratio, es)
            else:  # unknown ratio: same 1:1 fallback as doc_dimensions
                w, h = doc_dimensions(self.ratio, es, 0, 0)
        except (ValueError, KeyError):
            w, h = (3000, 3000)
        self.canvas_w, self.canvas_h = int(w), int(h)

    def validate(self) -> None:
        for spec in FIELDS:
            spec.check_value(getattr(self, spec.name))
        if self.ratio == CUSTOM_RATIO and not (
                64 <= int(self.canvas_w or 0) <= 8000
                and 64 <= int(self.canvas_h or 0) <= 8000):
            raise ValueError(
                f"custom canvas needs concrete W/H 64-8000: "
                f"{self.canvas_w}x{self.canvas_h}")

    def to_dict(self) -> dict:
        d = asdict(self)
        for spec in FIELDS:
            if spec.kind in ("colors", "stack"):
                d[spec.name] = copy.deepcopy(d[spec.name])
            else:
                # getattr (not d[name]): asdict skips the export_size
                # InitVar, but the derived property answers it.
                d[spec.name] = _coerce(spec.kind, getattr(self, spec.name))
        d["schema"] = SCHEMA_VERSION
        return d

    @staticmethod
    def from_dict(d: dict) -> "Preset":
        data = dict(d)
        schema = data.get("schema", 0)
        if schema == 0 and ("canvas_w" not in data or "canvas_h" not in data):
            # Migration: old presets (ratio + export_size) -> concrete W/H.
            from app.canvas import doc_dimensions

            try:
                w, h = doc_dimensions(
                    str(data.get("ratio", "1:1")), int(data.get("export_size", 3000)),
                    int(data.get("canvas_w", 0) or 0), int(data.get("canvas_h", 0) or 0),
                )
            except (ValueError, KeyError):
                w, h = (3000, 3000)
            data.setdefault("canvas_w", w)
            data.setdefault("canvas_h", h)
        kwargs = {
            spec.name: _coerce(spec.kind, data.get(spec.name, _field_default(spec.name)))
            if spec.kind not in ("colors", "stack")
            else copy.deepcopy(data.get(spec.name, _field_default(spec.name)))
            for spec in FIELDS
        }
        p = Preset(**kwargs)
        p.validate()
        return p

    def adjust(self) -> Adjust:
        return Adjust(
            brightness=float(self.brightness),
            contrast=float(self.contrast),
            saturation=float(self.saturation),
            midtones=float(getattr(self, "midtones", 1.0)),
            highlights=float(getattr(self, "highlights", 0.0)),
        )

    def to_render_kwargs(self, phase: int = 0) -> dict:
        """pipeline.render() kwargs. Single conversion (see render_params)."""
        from app.render_params import preset_to_render_kwargs

        return preset_to_render_kwargs(self, phase=phase)

    def meta(self) -> dict:
        from app.pipeline import meta_dict

        m = meta_dict(
            self.method, self.palette, float(self.threshold), int(self.pixel_size),
            self.adjust(), self.ratio, self.crop_mode, float(self.focus_x), float(self.focus_y),
            float(self.crop_zoom),
            float(self.pre_blur), int(self.pre_sharpen),
            float(self.pre_hue), int(self.pre_denoise), float(self.pre_smooth),
            float(self.glow_radius), float(self.glow_intensity),
            float(self.grain), float(self.vignette), int(self.scanlines),
            self.replace_color, self.custom_palette,
            glitch_chroma=int(self.glitch_chroma),
            glitch_slice_bands=int(self.glitch_slice_bands),
            glitch_slice_max=int(self.glitch_slice_max),
            canvas_w=int(getattr(self, "canvas_w", 0) or 0),
            canvas_h=int(getattr(self, "canvas_h", 0) or 0),
            vector_export=bool(self.vector_export),
            vector_cell=int(self.vector_cell),
            gif_export=bool(self.gif_export),
            gif_frames=int(self.gif_frames),
            gif_mode=self.gif_mode,
            gif_fps=int(getattr(self, "gif_fps", 8)),
            gif_size=int(getattr(self, "gif_size", 1200)),
            gif_pingpong=bool(getattr(self, "gif_pingpong", False)),
        )
        from app.ascii import normalize_config as _ascii_norm
        try:
            m["ascii"] = _ascii_norm(getattr(self, "ascii", None))
        except Exception:
            m["ascii"] = _ascii_norm(None)
        m["export"] = {
            "size": int(self.export_size),
            "format": str(self.export_format),
            "quality": int(self.export_quality),
        }
        m["grade"] = {
            "duotone": [self.duotone_dark, self.duotone_light, float(self.duotone_mid)],
            "posterize": int(self.posterize),
            "split_tone": float(self.split_tone),
            "fade": float(self.fade),
            "gradient_map": [list(s) for s in (self.gradient_stops or [])],
            "glow_threshold": int(self.glow_threshold),
        }
        m["texture"] = {
            "halftone": int(self.halftone),
            "halftone_shape": str(self.halftone_shape),
            "dust": float(self.dust),
            "dust_seed": int(getattr(self, "dust_seed", 0xD57) or 0),
            "grain_seed": int(getattr(self, "grain_seed", 0x7A4B) or 0),
            "border": int(self.border),
            "border_color": str(self.border_color),
            "letterbox": int(self.letterbox),
        }
        try:
            m["post"]["grain_seed"] = int(getattr(self, "grain_seed", 0x7A4B) or 0)
        except Exception:  # noqa: BLE001
            pass
        m["glitch"]["pixelsort"] = int(self.pixelsort)
        m["glitch"]["pixelsort_seed"] = int(getattr(self, "pixelsort_seed", 0x9150) or 0)
        m["glitch"]["wave"] = int(self.wave)
        m["glitch"]["wave_seed"] = int(getattr(self, "wave_seed", 0x9A9E) or 0)
        m["glitch"]["slice_seed"] = int(getattr(self, "glitch_slice_seed", 0x6A17) or 0)
        m["glitch"]["mosh"] = float(self.mosh)
        m["glitch"]["mosh_mode"] = str(getattr(self, "mosh_mode", "blocks"))
        m["glitch"]["mosh_seed"] = int(getattr(self, "mosh_seed", 0) or 0)
        m["glitch"]["mosh_size"] = int(getattr(self, "mosh_size", 100) or 100)
        m["glitch"]["grille"] = int(self.grille)
        m["glitch"]["jpeg"] = float(getattr(self, "jpeg", 0.0) or 0.0)
        m["post"] = {
            "blur": float(getattr(self, "post_blur", 0.0) or 0.0),
            "sharpen": int(getattr(self, "post_sharpen", 0) or 0),
        }
        m["liquids"] = {
            "warp": float(self.pre_warp),
            "warp_scale": float(self.pre_warp_scale),
            "warp_seed": int(getattr(self, "warp_seed", 0x51A7) or 0),
            "warp_rise": float(getattr(self, "pre_warp_rise", 0.0) or 0.0),
            "warp_drift": float(1.0 if getattr(self, "pre_warp_drift", 1.0) is None
                                else getattr(self, "pre_warp_drift", 1.0)),
            "warp_twist": float(1.0 if getattr(self, "pre_warp_twist", 1.0) is None
                                else getattr(self, "pre_warp_twist", 1.0)),
            "goo": float(self.pre_goo),
            "goo_blobs": int(self.pre_goo_blobs),
            "goo_thresh": float(self.pre_goo_thresh),
            "goo_seed": int(getattr(self, "goo_seed", 0x607) or 0),
            "caustic": float(self.pre_caustic),
            "caustic_scale": float(self.pre_caustic_scale),
            "caustic_seed": int(getattr(self, "caustic_seed", 0xCA57) or 0),
            # Full-random flags (one per engine; the loop keeps them together).
            **{f"{k}_random": bool(getattr(self, f"{k}_random", False))
               for k in ("warp", "goo", "caustic")},
            "method": str(getattr(self, "liquid_method", "water") or "water"),
            "flow": str(getattr(self, "pre_liquid_flow", "sine") or "sine"),
            "speed": int(getattr(self, "liquid_speed", 1) or 1),
            "hold": float(getattr(self, "liquid_hold", 0.0) or 0.0),
            "mix_seed": int(getattr(self, "mix_seed", 0x6D17) or 0),
        }
        m["gif"]["motion_amount"] = float(getattr(self, "motion_amount", 1.0))
        m["dissolve"] = {
            "amount": float(getattr(self, "dissolve_amount", 1.0)),
            "seed": int(getattr(self, "dissolve_seed", 53596) or 0),
            "mode": str(getattr(self, "dissolve_mode", "wind") or "wind"),
            "stagger": str(getattr(self, "dissolve_stagger", "off") or "off"),
            "ease": str(getattr(self, "dissolve_ease", "sine") or "sine"),
            "dotsize": int(getattr(self, "dissolve_dotsize", 1) or 1),
            "travel": float(getattr(self, "dissolve_travel", 1.0) or 0.0),
            "path": str(getattr(self, "dissolve_path", "pour") or "pour"),
            "match": str(getattr(self, "dissolve_match", "smooth") or "smooth"),
            "dot_shape": str(getattr(self, "dissolve_dot_shape", "square") or "square"),
            "tint": float(getattr(self, "dissolve_tint", 0.0) or 0.0),
            "trail": int(getattr(self, "dissolve_trail", 0) or 0),
            "shade": bool(getattr(self, "dissolve_shade", False)),
            "speed": float(getattr(self, "dissolve_speed", 1.0) or 1.0),
            "wind_x": float(getattr(self, "dissolve_wind_x", 120.0) or 0.0),
            "wind_y": float(getattr(self, "dissolve_wind_y", -40.0) or 0.0),
            "hold": float(getattr(self, "dissolve_hold", 1.0) or 0.0),
            "length": float(getattr(self, "dissolve_length", 5.0) or 5.0),
            "loop": bool(getattr(self, "dissolve_loop", True)),
        }
        m["fx_stack"] = copy.deepcopy(getattr(self, "fx_stack", None))
        m["motif"] = copy.deepcopy(getattr(self, "motif", None))
        m["seeds"] = {
            "grain": int(getattr(self, "grain_seed", 0x7A4B) or 0),
            "dust": int(getattr(self, "dust_seed", 0xD57) or 0),
            "slice": int(getattr(self, "glitch_slice_seed", 0x6A17) or 0),
            "pixelsort": int(getattr(self, "pixelsort_seed", 0x9150) or 0),
            "wave": int(getattr(self, "wave_seed", 0x9A9E) or 0),
            "mosh": int(getattr(self, "mosh_seed", 0) or 0),
            "drift": int(getattr(self, "drift_seed", 0xD81F) or 0),
            "paste": int(getattr(self, "paste_seed", 0x9A57) or 0),
            "dissolve": int(getattr(self, "dissolve_seed", 53596) or 0),
            "palette": int(getattr(self, "pal_seed", 0) or 0),
            "chaos": int(getattr(self, "chaos_seed", 0) or 0),
        }
        return m


def _safe_name(name: str) -> str:
    from app.names import safe_stem

    return safe_stem(name, "preset")


# Fail-fast guard: the schema covers exactly the dataclass fields.
assert {f.name for f in FIELDS} == set(Preset.__dataclass_fields__), (
    "FIELDS out of sync with Preset"
)


def ensure_bundled(presets_dir: Path | None = None) -> list[str]:
    """Create missing bundled presets. Returns created names."""
    d = Path(presets_dir) if presets_dir else _default_dir()
    d.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for name, params in BUNDLED.items():
        path = d / f"{name}.json"
        if not path.exists():
            p = Preset(name=name, **params)
            p.validate()
            path.write_text(json.dumps(p.to_dict(), indent=2), encoding="utf-8")
            created.append(name)
    return created


def save_preset(preset: Preset, presets_dir: Path | None = None) -> Path:
    preset.validate()
    if not preset.name.strip():
        raise ValueError("preset needs a name")
    d = Path(presets_dir) if presets_dir else _default_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{_safe_name(preset.name)}.json"
    path.write_text(json.dumps(preset.to_dict(), indent=2), encoding="utf-8")
    return path


def load_preset(name: str, presets_dir: Path | None = None) -> Preset:
    base = name[:-5] if name.endswith(".json") else name
    if presets_dir is not None:
        d = Path(presets_dir)
        path = d / f"{base}.json"
        if not path.exists():
            raise FileNotFoundError(f"preset does not exist: {name}")
        return Preset.from_dict(json.loads(path.read_text(encoding="utf-8")))
    # User dir first (own edits shadow bundled), repo copy as fallback.
    if PRESETS_DIR != _BUNDLED_DIR:
        search = [Path(PRESETS_DIR)]  # test seam
    else:
        search = [_user_dir(), PRESETS_DIR]
    for d in search:
        path = d / f"{base}.json"
        if path.exists():
            return Preset.from_dict(json.loads(path.read_text(encoding="utf-8")))
    raise FileNotFoundError(f"preset does not exist: {name}")


def _stems(d: Path) -> list[str]:
    if not d.exists():
        return []
    return sorted(p.stem for p in d.glob("*.json"))


def list_presets(presets_dir: Path | None = None) -> list[str]:
    if presets_dir is not None:
        return _stems(Path(presets_dir))
    if PRESETS_DIR != _BUNDLED_DIR:
        return _stems(Path(PRESETS_DIR))  # test seam
    return sorted(set(_stems(_user_dir())) | set(_stems(PRESETS_DIR)))


def delete_preset(name: str, presets_dir: Path | None = None) -> bool:
    base = name[:-5] if name.endswith(".json") else name
    if presets_dir is not None:
        dirs = [Path(presets_dir)]
    elif PRESETS_DIR != _BUNDLED_DIR:
        dirs = [Path(PRESETS_DIR)]  # test seam
    else:
        dirs = [_user_dir(), PRESETS_DIR]
    for d in dirs:
        path = d / f"{base}.json"
        if path.exists():
            path.unlink()
            return True
    return False


def preset_from_metadata(data: dict, name: str | None = None) -> "Preset":
    """Build a Preset from an export _metadata.json dict (nested params).

    Metadata is an export record, not a preset: params are nested
    (params.glitch.mosh, params.gif.frames...) and palette may be
    "custom" with a custom_palette list. Missing keys fall back to
    Preset defaults via from_dict (old exports predate drift fields).
    """
    from app.palettes import palette_names

    if not isinstance(data, dict):
        raise ValueError("metadata must be a JSON object")
    params = data.get("params")
    if not isinstance(params, dict):
        raise ValueError("not a TRAKKART metadata file (missing params)")

    def _get(d: dict, key: str, default=None):
        v = d.get(key, default) if isinstance(d, dict) else default
        return default if v is None else v

    adjust = _get(params, "adjust", {}) or {}
    canvas = _get(params, "canvas", {}) or {}
    focus = _get(params, "focus", [50.0, 50.0]) or [50.0, 50.0]
    pre = _get(params, "pre", {}) or {}
    post = _get(params, "post", {}) or {}
    glitch = _get(params, "glitch", {}) or {}
    gif = _get(params, "gif", {}) or {}
    export = _get(params, "export", {}) or _get(data, "export", {}) or {}
    grade = _get(params, "grade", {}) or {}
    texture = _get(params, "texture", {}) or {}
    fx = _get(params, "fx", {}) or {}
    dissolve = _get(params, "dissolve", {}) or {}
    drift = _get(params, "drift", {}) or {}
    paste = _get(params, "paste", {}) or {}
    liquids = _get(params, "liquids", {}) or {}
    seeds = _get(params, "seeds", {}) or {}
    duotone = _get(grade, "duotone", ["", "", 50.0]) or ["", "", 50.0]

    raw_palette = str(_get(params, "palette", "SLIME") or "SLIME")
    names = set(palette_names())
    palette = raw_palette if raw_palette in names else "SLIME"
    try:
        focus_x = float(focus[0])
    except (TypeError, IndexError, ValueError):
        focus_x = 50.0
    try:
        focus_y = float(focus[1])
    except (TypeError, IndexError, ValueError):
        focus_y = 50.0
    try:
        duo_dark = str(duotone[0] or "")
        duo_light = str(duotone[1] or "")
        duo_mid = float(duotone[2])
    except (TypeError, IndexError, ValueError):
        duo_dark, duo_light, duo_mid = "", "", 50.0

    flat: dict = {
        "name": str(name or data.get("base") or "imported_metadata"),
        "method": str(_get(params, "method", "bayer4") or "bayer4"),
        "palette": palette,
        "pixel_size": _get(params, "pixel_size", 2),
        "threshold": _get(params, "threshold", 128),
        "brightness": _get(adjust, "brightness", 1.0),
        "contrast": _get(adjust, "contrast", 1.0),
        "saturation": _get(adjust, "saturation", 1.0),
        "midtones": _get(adjust, "midtones", 1.0),
        "highlights": _get(adjust, "highlights", 0.0),
        "palette_depth": _get(params, "palette_depth", 0),
        "ratio": str(_get(params, "ratio", "1:1") or "1:1"),
        "canvas_w": _get(canvas, "w", 0),
        "canvas_h": _get(canvas, "h", 0),
        "crop_mode": str(_get(params, "crop_mode", "cover") or "cover"),
        "focus_x": focus_x,
        "focus_y": focus_y,
        "crop_zoom": _get(params, "zoom", 1.0),
        "pre_blur": _get(pre, "blur", 0.0),
        "pre_sharpen": _get(pre, "sharpen", 0),
        "pre_hue": _get(pre, "hue", 0.0),
        "pre_denoise": _get(pre, "denoise", 0),
        "pre_smooth": _get(pre, "smooth", 0.0),
        "pre_warp": _get(liquids, "warp", 0.0),
        "pre_warp_scale": _get(liquids, "warp_scale", 2.0),
        "warp_seed": _get(liquids, "warp_seed", 0x51A7),
        "pre_warp_rise": _get(liquids, "warp_rise", 0.0),
        "pre_warp_drift": _get(liquids, "warp_drift", 1.0),
        "pre_warp_twist": _get(liquids, "warp_twist", 1.0),
        "pre_goo": _get(liquids, "goo", 0.0),
        "pre_goo_blobs": _get(liquids, "goo_blobs", 6),
        "pre_goo_thresh": _get(liquids, "goo_thresh", 0.5),
        "goo_seed": _get(liquids, "goo_seed", 0x607),
        "pre_caustic": _get(liquids, "caustic", 0.0),
        "pre_caustic_scale": _get(liquids, "caustic_scale", 2.0),
        "caustic_seed": _get(liquids, "caustic_seed", 0xCA57),
        "liquid_method": _get(liquids, "method", "water"),
        "pre_liquid_flow": _get(liquids, "flow", "sine"),
        "liquid_speed": _get(liquids, "speed", 1),
        "liquid_hold": _get(liquids, "hold", 0.0),
        "mix_seed": _get(liquids, "mix_seed", 0x6D17),
        "custom_palette": _get(params, "custom_palette", None),
        "glitch_chroma": _get(glitch, "chroma", 0),
        "glitch_slice_bands": _get(glitch, "slice_bands", 0),
        "glitch_slice_max": _get(glitch, "slice_max", 24),
        "glitch_slice_seed": _get(glitch, "slice_seed", 0x6A17),
        "gif_export": bool(_get(gif, "export", False)),
        "gif_frames": _get(gif, "frames", 6),
        "gif_mode": str(_get(gif, "mode", "both") or "both"),
        "gif_fps": _get(gif, "fps", 8),
        "gif_size": _get(gif, "size", 1200),
        "gif_pingpong": bool(_get(gif, "pingpong", False)),
        "motion_amount": _get(gif, "motion_amount", 1.0),
        "dissolve_amount": _get(dissolve, "amount", 1.0),
        "dissolve_seed": _get(dissolve, "seed", 53596),
        "dissolve_mode": str(_get(dissolve, "mode", "wind") or "wind"),
        "dissolve_stagger": str(_get(dissolve, "stagger", "off") or "off"),
        "dissolve_ease": str(_get(dissolve, "ease", "sine") or "sine"),
        "dissolve_dotsize": _get(dissolve, "dotsize", 1),
        "dissolve_travel": _get(dissolve, "travel", 1.0),
        "dissolve_path": str(_get(dissolve, "path", "pour") or "pour"),
        "dissolve_match": str(_get(dissolve, "match", "smooth") or "smooth"),
        "dissolve_dot_shape": str(_get(dissolve, "dot_shape", "square") or "square"),
        "dissolve_tint": _get(dissolve, "tint", 0.0),
        "dissolve_trail": _get(dissolve, "trail", 0),
        "dissolve_shade": bool(_get(dissolve, "shade", False)),
        "dissolve_speed": _get(dissolve, "speed", 1.0),
        "dissolve_wind_x": _get(dissolve, "wind_x", 120.0),
        "dissolve_wind_y": _get(dissolve, "wind_y", -40.0),
        "dissolve_hold": _get(dissolve, "hold", 1.0),
        "dissolve_length": _get(dissolve, "length", 5.0),
        "dissolve_loop": bool(_get(dissolve, "loop", True)),
        "export_size": _get(export, "size", 3000),
        "export_format": str(_get(export, "format", "png") or "png"),
        "export_quality": _get(export, "quality", 90),
        "duotone_dark": duo_dark,
        "duotone_light": duo_light,
        "duotone_mid": duo_mid,
        "posterize": _get(grade, "posterize", 0),
        "split_tone": _get(grade, "split_tone", 0.0),
        "fade": _get(grade, "fade", 0.0),
        "gradient_stops": [list(s) for s in (_get(grade, "gradient_map", []) or [])],
        "glow_threshold": _get(grade, "glow_threshold", 0),
        "halftone": _get(texture, "halftone", 0),
        "halftone_shape": str(_get(texture, "halftone_shape", "dots") or "dots"),
        "dust": _get(texture, "dust", 0.0),
        "dust_seed": _get(texture, "dust_seed", 0xD57),
        "grain_seed": _get(texture, "grain_seed", 0x7A4B),
        "border": _get(texture, "border", 0),
        "border_color": str(_get(texture, "border_color", "#000000") or "#000000"),
        "letterbox": _get(texture, "letterbox", 0),
        "pixelsort": _get(glitch, "pixelsort", 0),
        "pixelsort_seed": _get(glitch, "pixelsort_seed", 0x9150),
        "wave": _get(glitch, "wave", 0),
        "wave_seed": _get(glitch, "wave_seed", 0x9A9E),
        "mosh": _get(glitch, "mosh", 0.0),
        "mosh_mode": str(_get(glitch, "mosh_mode", "blocks") or "blocks"),
        "mosh_seed": _get(glitch, "mosh_seed", 0),
        "mosh_size": _get(glitch, "mosh_size", 100),
        "grille": _get(glitch, "grille", 0),
        "jpeg": _get(glitch, "jpeg", _get(fx, "jpeg", 0.0)),
        "drift_pattern": str(_get(drift, "pattern", "off") or "off"),
        "drift_amount": _get(drift, "amount", 0.0),
        "drift_speed": _get(drift, "loops", 1.0),
        "drift_position": _get(drift, "position", 50.0),
        "drift_seed": _get(drift, "seed", _get(seeds, "drift", 0xD81F)),
        "paste_mode": str(_get(paste, "mode", "off") or "off"),
        "paste_opacity": _get(paste, "opacity", 0.0),
        "paste_blend": str(_get(paste, "blend", "overlay") or "overlay"),
        "paste_seed": _get(paste, "seed", _get(seeds, "paste", 0x9A57)),
        "pal_seed": _get(seeds, "palette", 0),
        "chaos_seed": _get(seeds, "chaos", 0),
        "post_blur": _get(fx, "post_blur", _get(post, "blur", 0.0)),
        "post_sharpen": _get(fx, "post_sharpen", _get(post, "sharpen", 0)),
        "fx_stack": _get(params, "fx_stack", None),
        "motif": _get(params, "motif", None),
        "ascii": _get(params, "ascii", None),
        "vector_export": bool(_get(params, "vector_export", False)),
        "vector_cell": _get(params, "vector_cell", 8),
    }
    # Full-random flags (one per liquid engine; loop keeps them together).
    for _k in ("warp", "goo", "caustic"):
        flat[f"{_k}_random"] = bool(_get(liquids, f"{_k}_random", False))
    return Preset.from_dict(flat)
