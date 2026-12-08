"""Preset store: bundled/user preset JSON IO (moved verbatim from app/presets.py).

Owns PRESETS_DIR/_BUNDLED_DIR, BUNDLED, ensure/save/load/list/delete and
preset_from_metadata. The model lives in app.preset_model, the schema in
app.preset_schema; app.presets re-exports everything.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.preset_model import Preset


PRESETS_DIR = Path(__file__).resolve().parent.parent / "presets"

_BUNDLED_DIR = PRESETS_DIR  # repo copy (frozen: _MEIPASS, read-only seed)


def _user_dir() -> Path:
    """Writable user dir (data/presets). Frozen-safe; explicit arg wins."""
    from app.paths import get_presets_dir

    return get_presets_dir()


def _default_dir() -> Path:
    # Test seam: a monkeypatched PRESETS_DIR keeps working as the default.
    # Values are read through the app.presets facade (see _seam).
    _presets_dir, _bundled_dir = _seam()
    if _presets_dir != _bundled_dir:
        return Path(_presets_dir)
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


def _safe_name(name: str) -> str:
    from app.names import safe_stem

    return safe_stem(name, "preset")


def _seam():
    """(PRESETS_DIR, _BUNDLED_DIR) honoring facade-level test patches.

    Tests patch `app.presets.PRESETS_DIR` (the facade re-exports the
    canonical values defined here), so the store reads them back through
    the facade module at call time instead of its own globals.
    Unpatched, both bindings are the same objects defined below.
    """
    _facade = sys.modules.get("app.presets")
    if _facade is None:
        return PRESETS_DIR, _BUNDLED_DIR
    return (getattr(_facade, "PRESETS_DIR", PRESETS_DIR),
            getattr(_facade, "_BUNDLED_DIR", _BUNDLED_DIR))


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
    _presets_dir, _bundled_dir = _seam()
    if _presets_dir != _bundled_dir:
        search = [Path(_presets_dir)]  # test seam
    else:
        search = [_user_dir(), _presets_dir]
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
    _presets_dir, _bundled_dir = _seam()
    if _presets_dir != _bundled_dir:
        return _stems(Path(_presets_dir))  # test seam
    return sorted(set(_stems(_user_dir())) | set(_stems(_presets_dir)))


def delete_preset(name: str, presets_dir: Path | None = None) -> bool:
    base = name[:-5] if name.endswith(".json") else name
    _presets_dir, _bundled_dir = _seam()
    if presets_dir is not None:
        dirs = [Path(presets_dir)]
    elif _presets_dir != _bundled_dir:
        dirs = [Path(_presets_dir)]  # test seam
    else:
        dirs = [_user_dir(), _presets_dir]
    for d in dirs:
        path = d / f"{base}.json"
        if path.exists():
            path.unlink()
            return True
    return False


# Row-driven metadata mapping: (preset_key, section, key, default).
#
# Row order mirrors the legacy flat-dict order; rows are independent
# single-section `_get` reads, so there is no cross-row precedence.
# Override precedence lives only in the explicit fallbacks inside
# `preset_from_metadata` (texture -> post, glitch -> fx, drift/paste ->
# seeds), which stay as code because one row cannot express
# "try section A, then section B".
META_MAP: tuple = (
    ("pixel_size", "params", "pixel_size", 2),
    ("threshold", "params", "threshold", 128),
    ("detail", "params", "detail", 0.0),
    ("screen_angle", "params", "screen_angle", None),
    ("cmyk_lpi", "params", "cmyk_lpi", 0),
    ("replace_color", "params", "replace_color", ""),
    ("brightness", "adjust", "brightness", 1.0),
    ("contrast", "adjust", "contrast", 1.0),
    ("saturation", "adjust", "saturation", 1.0),
    ("midtones", "adjust", "midtones", 1.0),
    ("highlights", "adjust", "highlights", 0.0),
    ("palette_depth", "params", "palette_depth", 0),
    ("canvas_w", "canvas", "w", 0),
    ("canvas_h", "canvas", "h", 0),
    ("crop_zoom", "params", "zoom", 1.0),
    ("pre_blur", "pre", "blur", 0.0),
    ("pre_sharpen", "pre", "sharpen", 0),
    ("pre_hue", "pre", "hue", 0.0),
    ("pre_denoise", "pre", "denoise", 0),
    ("pre_smooth", "pre", "smooth", 0.0),
    ("pre_warp", "liquids", "warp", 0.0),
    ("pre_warp_scale", "liquids", "warp_scale", 2.0),
    ("warp_seed", "liquids", "warp_seed", 0x51A7),
    ("pre_warp_rise", "liquids", "warp_rise", 0.0),
    ("pre_warp_drift", "liquids", "warp_drift", 1.0),
    ("pre_warp_twist", "liquids", "warp_twist", 1.0),
    ("pre_goo", "liquids", "goo", 0.0),
    ("pre_goo_blobs", "liquids", "goo_blobs", 6),
    ("pre_goo_thresh", "liquids", "goo_thresh", 0.5),
    ("goo_seed", "liquids", "goo_seed", 0x607),
    ("pre_caustic", "liquids", "caustic", 0.0),
    ("pre_caustic_scale", "liquids", "caustic_scale", 2.0),
    ("caustic_seed", "liquids", "caustic_seed", 0xCA57),
    ("pre_morpho", "liquids", "morpho", 0.0),
    ("pre_morpho_preset", "liquids", "morpho_preset", "coral"),
    ("morpho_seed", "liquids", "morpho_seed", 0xBEEF),
    ("pre_ink", "liquids", "ink", 0.0),
    ("ink_seed", "liquids", "ink_seed", 0x1CE),
    ("ink_scale", "liquids", "ink_scale", 1.0),
    ("ink_flow", "liquids", "ink_flow", 1.15),
    ("ink_swirl", "liquids", "ink_swirl", 1.0),
    ("ink_density", "liquids", "ink_density", 0.5),
    ("ink_splats", "liquids", "ink_splats", 12),
    ("ink_spread", "liquids", "ink_spread", 30),
    ("ink_detail", "liquids", "ink_detail", 0.35),
    ("ink_vorticity", "liquids", "ink_vorticity", 20.0),
    ("ink_vel_diss", "liquids", "ink_vel_diss", 0.18),
    ("ink_dye_diss", "liquids", "ink_dye_diss", 0.24),
    ("ink_dye_gain", "liquids", "ink_dye_gain", 2.5),
    ("ink_splat_sigma", "liquids", "ink_splat_sigma", 0.8),
    ("ink_pressure", "liquids", "ink_pressure", 24),
    ("ink_cfl", "liquids", "ink_cfl", 1.2),
    ("ink_vel_side", "liquids", "ink_vel_side", 128),
    ("ink_dye_side", "liquids", "ink_dye_side", 512),
    ("ink_deform", "liquids", "ink_deform", 0.5),
    ("liquid_method", "liquids", "method", "water"),
    ("pre_liquid_flow", "liquids", "flow", "sine"),
    ("liquid_speed", "liquids", "speed", 1),
    ("liquid_hold", "liquids", "hold", 0.0),
    ("mix_seed", "liquids", "mix_seed", 0x6D17),
    ("custom_palette", "params", "custom_palette", None),
    ("glitch_chroma", "glitch", "chroma", 0),
    ("glitch_slice_bands", "glitch", "slice_bands", 0),
    ("glitch_slice_max", "glitch", "slice_max", 24),
    ("glitch_slice_seed", "glitch", "slice_seed", 0x6A17),
    ("gif_frames", "gif", "frames", 6),
    ("gif_fps", "gif", "fps", 8),
    ("gif_size", "gif", "size", 1200),
    ("mod_step", "gif", "mod_step", 6.0),
    ("motion_amount", "gif", "motion_amount", 1.0),
    ("dissolve_amount", "dissolve", "amount", 1.0),
    ("dissolve_seed", "dissolve", "seed", 53596),
    ("dissolve_dotsize", "dissolve", "dotsize", 1),
    ("dissolve_travel", "dissolve", "travel", 1.0),
    ("dissolve_tint", "dissolve", "tint", 0.0),
    ("dissolve_trail", "dissolve", "trail", 0),
    ("dissolve_speed", "dissolve", "speed", 1.0),
    ("dissolve_wind_x", "dissolve", "wind_x", 120.0),
    ("dissolve_wind_y", "dissolve", "wind_y", -40.0),
    ("dissolve_hold", "dissolve", "hold", 1.0),
    ("dissolve_length", "dissolve", "length", 5.0),
    ("export_size", "export", "size", 3000),
    ("export_quality", "export", "quality", 90),
    ("posterize", "grade", "posterize", 0),
    ("split_tone", "grade", "split_tone", 0.0),
    ("fade", "grade", "fade", 0.0),
    ("glow_threshold", "grade", "glow_threshold", 0),
    ("color_blend", "grade", "color_blend", 0.0),
    ("halftone", "texture", "halftone", 0),
    ("dust", "texture", "dust", 0.0),
    ("dust_seed", "texture", "dust_seed", 0xD57),
    ("grain", "post", "grain", 0.0),
    ("grain_shadows", "post", "grain_shadows", 0.0),
    ("border", "texture", "border", 0),
    ("letterbox", "texture", "letterbox", 0),
    ("pixelsort", "glitch", "pixelsort", 0),
    ("pixelsort_seed", "glitch", "pixelsort_seed", 0x9150),
    ("wave", "glitch", "wave", 0),
    ("wave_seed", "glitch", "wave_seed", 0x9A9E),
    ("mosh", "glitch", "mosh", 0.0),
    ("mosh_seed", "glitch", "mosh_seed", 0),
    ("mosh_size", "glitch", "mosh_size", 100),
    ("grille", "glitch", "grille", 0),
    ("drift_amount", "drift", "amount", 0.0),
    ("drift_speed", "drift", "loops", 1.0),
    ("drift_position", "drift", "position", 50.0),
    ("paste_opacity", "paste", "opacity", 0.0),
    ("pal_seed", "seeds", "palette", 0),
    ("chaos_seed", "seeds", "chaos", 0),
    ("fx_stack", "params", "fx_stack", None),
    ("motif", "params", "motif", None),
    ("stencil", "params", "stencil", None),
    ("riso", "params", "riso", None),
    ("warp", "params", "warp", None),
    ("ascii", "params", "ascii", None),
    ("vector_cell", "params", "vector_cell", 8),
)


# Every preset_schema.FIELDS key either has a META_MAP row above or is
# listed here (checked by tests/test_meta_map.py):
# - validated/parsed at the call site (name from args; palette against
#   the library; focus/duo lists; gradient key rename + row copy);
# - nested cross-section fallback, first section wins (grain_seed:
#   texture -> post; jpeg: glitch -> fx; drift_seed: drift -> seeds;
#   paste_seed: paste -> seeds; post_blur/sharpen: fx -> post);
# - falsy-normalized wrappers (str-or-empty, float-or, bool);
# - absent from metadata entirely (Preset.from_dict default applies).
META_EXEMPT: frozenset = frozenset({
    "name",
    "palette",
    "focus_x",
    "focus_y",
    "duotone_dark",
    "duotone_light",
    "duotone_mid",
    "gradient_stops",
    "grain_seed",
    "jpeg",
    "drift_seed",
    "paste_seed",
    "post_blur",
    "post_sharpen",
    "method",
    "ratio",
    "crop_mode",
    "rosette",
    "gif_mode",
    "bg_mode",
    "bg_color",
    "bg_color_b",
    "bg_angle",
    "bg_scale",
    "dissolve_mode",
    "dissolve_stagger",
    "dissolve_ease",
    "dissolve_path",
    "dissolve_match",
    "dissolve_dot_shape",
    "export_format",
    "halftone_shape",
    "mosh_mode",
    "drift_pattern",
    "paste_mode",
    "paste_blend",
    "border_color",
    "serpentine",
    "linear_light",
    "gif_export",
    "gif_pingpong",
    "dissolve_shade",
    "dissolve_loop",
    "vector_export",
    "warp_random",
    "goo_random",
    "caustic_random",
    "morpho_random",
    "ink_random",
    "glow_radius",
    "glow_intensity",
    "vignette",
    "scanlines",
    "vector_black",
    "mod",
})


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
    background = _get(params, "background", {}) or {}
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

    sections = {
        "params": params,
        "adjust": adjust,
        "canvas": canvas,
        "pre": pre,
        "post": post,
        "glitch": glitch,
        "gif": gif,
        "export": export,
        "grade": grade,
        "background": background,
        "texture": texture,
        "fx": fx,
        "dissolve": dissolve,
        "drift": drift,
        "paste": paste,
        "liquids": liquids,
        "seeds": seeds,
    }
    flat: dict = {"name": str(name or data.get("base") or "imported_metadata")}
    for _preset_key, _section, _meta_key, _default in META_MAP:
        flat[_preset_key] = _get(sections[_section], _meta_key, _default)
    # -- call-site normalizations (META_EXEMPT): verbatim legacy semantics --
    flat["method"] = str(_get(params, "method", "bayer4") or "bayer4")
    flat["palette"] = palette
    flat["serpentine"] = bool(_get(params, "serpentine", False))
    flat["linear_light"] = bool(_get(params, "linear_light", False))
    flat["rosette"] = str(_get(params, "rosette", "standard") or "standard")
    flat["ratio"] = str(_get(params, "ratio", "1:1") or "1:1")
    flat["crop_mode"] = str(_get(params, "crop_mode", "cover") or "cover")
    flat["focus_x"] = focus_x
    flat["focus_y"] = focus_y
    flat["gif_export"] = bool(_get(gif, "export", False))
    flat["gif_mode"] = str(_get(gif, "mode", "both") or "both")
    flat["gif_pingpong"] = bool(_get(gif, "pingpong", False))
    flat["bg_mode"] = str(_get(background, "mode", "off") or "off")
    flat["bg_color"] = str(_get(background, "color", "#000000") or "#000000")
    flat["bg_color_b"] = str(_get(background, "color_b", "#FFFFFF") or "#FFFFFF")
    flat["bg_angle"] = float(_get(background, "angle", 0.0) or 0.0)
    flat["bg_scale"] = float(_get(background, "scale", 100.0) or 100.0)
    flat["dissolve_mode"] = str(_get(dissolve, "mode", "wind") or "wind")
    flat["dissolve_stagger"] = str(_get(dissolve, "stagger", "off") or "off")
    flat["dissolve_ease"] = str(_get(dissolve, "ease", "sine") or "sine")
    flat["dissolve_path"] = str(_get(dissolve, "path", "pour") or "pour")
    flat["dissolve_match"] = str(_get(dissolve, "match", "smooth") or "smooth")
    flat["dissolve_dot_shape"] = str(_get(dissolve, "dot_shape", "square") or "square")
    flat["dissolve_shade"] = bool(_get(dissolve, "shade", False))
    flat["dissolve_loop"] = bool(_get(dissolve, "loop", True))
    flat["export_format"] = str(_get(export, "format", "png") or "png")
    flat["duotone_dark"] = duo_dark
    flat["duotone_light"] = duo_light
    flat["duotone_mid"] = duo_mid
    flat["gradient_stops"] = [list(s) for s in (_get(grade, "gradient_map", []) or [])]
    flat["halftone_shape"] = str(_get(texture, "halftone_shape", "dots") or "dots")
    flat["grain_seed"] = _get(texture, "grain_seed", _get(post, "grain_seed", 0x7A4B))
    flat["border_color"] = str(_get(texture, "border_color", "#000000") or "#000000")
    flat["mosh_mode"] = str(_get(glitch, "mosh_mode", "blocks") or "blocks")
    flat["jpeg"] = _get(glitch, "jpeg", _get(fx, "jpeg", 0.0))
    flat["drift_pattern"] = str(_get(drift, "pattern", "off") or "off")
    flat["drift_seed"] = _get(drift, "seed", _get(seeds, "drift", 0xD81F))
    flat["paste_mode"] = str(_get(paste, "mode", "off") or "off")
    flat["paste_blend"] = str(_get(paste, "blend", "overlay") or "overlay")
    flat["paste_seed"] = _get(paste, "seed", _get(seeds, "paste", 0x9A57))
    flat["post_blur"] = _get(fx, "post_blur", _get(post, "blur", 0.0))
    flat["post_sharpen"] = _get(fx, "post_sharpen", _get(post, "sharpen", 0))
    flat["vector_export"] = bool(_get(params, "vector_export", False))
    # Full-random flags (one per liquid engine; loop keeps them together).
    for _k in ("warp", "goo", "caustic", "morpho", "ink"):
        flat[f"{_k}_random"] = bool(_get(liquids, f"{_k}_random", False))
    return Preset.from_dict(flat)
