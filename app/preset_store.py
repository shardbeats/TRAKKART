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

    flat: dict = {
        "name": str(name or data.get("base") or "imported_metadata"),
        "method": str(_get(params, "method", "bayer4") or "bayer4"),
        "palette": palette,
        "pixel_size": _get(params, "pixel_size", 2),
        "threshold": _get(params, "threshold", 128),
        "serpentine": bool(_get(params, "serpentine", False)),
        "linear_light": bool(_get(params, "linear_light", False)),
        "detail": _get(params, "detail", 0.0),
        "screen_angle": _get(params, "screen_angle", None),
        "rosette": str(_get(params, "rosette", "standard") or "standard"),
        "cmyk_lpi": _get(params, "cmyk_lpi", 0),
        "replace_color": _get(params, "replace_color", ""),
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
        "pre_morpho": _get(liquids, "morpho", 0.0),
        "pre_morpho_preset": _get(liquids, "morpho_preset", "coral"),
        "morpho_seed": _get(liquids, "morpho_seed", 0xBEEF),
        "pre_ink": _get(liquids, "ink", 0.0),
        "ink_seed": _get(liquids, "ink_seed", 0x1CE),
        "ink_scale": _get(liquids, "ink_scale", 1.0),
        "ink_flow": _get(liquids, "ink_flow", 1.15),
        "ink_swirl": _get(liquids, "ink_swirl", 1.0),
        "ink_density": _get(liquids, "ink_density", 0.5),
        "ink_splats": _get(liquids, "ink_splats", 12),
        "ink_spread": _get(liquids, "ink_spread", 30),
        "ink_detail": _get(liquids, "ink_detail", 0.35),
        "ink_vorticity": _get(liquids, "ink_vorticity", 20.0),
        "ink_vel_diss": _get(liquids, "ink_vel_diss", 0.18),
        "ink_dye_diss": _get(liquids, "ink_dye_diss", 0.24),
        "ink_dye_gain": _get(liquids, "ink_dye_gain", 2.5),
        "ink_splat_sigma": _get(liquids, "ink_splat_sigma", 0.8),
        "ink_pressure": _get(liquids, "ink_pressure", 24),
        "ink_cfl": _get(liquids, "ink_cfl", 1.2),
        "ink_vel_side": _get(liquids, "ink_vel_side", 128),
        "ink_dye_side": _get(liquids, "ink_dye_side", 512),
        "ink_deform": _get(liquids, "ink_deform", 0.5),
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
        "mod_step": _get(gif, "mod_step", 6.0),
        "motion_amount": _get(gif, "motion_amount", 1.0),
        "bg_mode": str(_get(background, "mode", "off") or "off"),
        "bg_color": str(_get(background, "color", "#000000") or "#000000"),
        "bg_color_b": str(_get(background, "color_b", "#FFFFFF") or "#FFFFFF"),
        "bg_angle": float(_get(background, "angle", 0.0) or 0.0),
        "bg_scale": float(_get(background, "scale", 100.0) or 100.0),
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
        "color_blend": _get(grade, "color_blend", 0.0),
        "halftone": _get(texture, "halftone", 0),
        "halftone_shape": str(_get(texture, "halftone_shape", "dots") or "dots"),
        "dust": _get(texture, "dust", 0.0),
        "dust_seed": _get(texture, "dust_seed", 0xD57),
        "grain": _get(post, "grain", 0.0),
        "grain_shadows": _get(post, "grain_shadows", 0.0),
        "grain_seed": _get(texture, "grain_seed", _get(post, "grain_seed", 0x7A4B)),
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
        "stencil": _get(params, "stencil", None),
        "riso": _get(params, "riso", None),
        "warp": _get(params, "warp", None),
        "ascii": _get(params, "ascii", None),
        "vector_export": bool(_get(params, "vector_export", False)),
        "vector_cell": _get(params, "vector_cell", 8),
    }
    # Full-random flags (one per liquid engine; loop keeps them together).
    for _k in ("warp", "goo", "caustic", "morpho", "ink"):
        flat[f"{_k}_random"] = bool(_get(liquids, f"{_k}_random", False))
    return Preset.from_dict(flat)
