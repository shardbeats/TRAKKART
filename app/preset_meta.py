"""Preset metadata builder: Preset -> export metadata dict.

Extracted verbatim from Preset.meta() so the model stays focused on
validation/serialization. Preset.meta() delegates here.
"""

from __future__ import annotations

import copy


def build_meta(preset) -> dict:
    from app.pipeline import meta_dict

    m = meta_dict(
        preset.method, preset.palette, float(preset.threshold), int(preset.pixel_size),
        preset.adjust(), preset.ratio, preset.crop_mode, float(preset.focus_x), float(preset.focus_y),
        float(preset.crop_zoom),
        float(preset.pre_blur), int(preset.pre_sharpen),
        float(preset.pre_hue), int(preset.pre_denoise), float(preset.pre_smooth),
        float(preset.glow_radius), float(preset.glow_intensity),
        float(preset.grain), float(preset.vignette), int(preset.scanlines),
        preset.replace_color, preset.custom_palette,
        glitch_chroma=int(preset.glitch_chroma),
        glitch_slice_bands=int(preset.glitch_slice_bands),
        glitch_slice_max=int(preset.glitch_slice_max),
        canvas_w=int(getattr(preset, "canvas_w", 0) or 0),
        canvas_h=int(getattr(preset, "canvas_h", 0) or 0),
        vector_export=bool(preset.vector_export),
        vector_cell=int(preset.vector_cell),
        gif_export=bool(preset.gif_export),
        gif_frames=int(preset.gif_frames),
        gif_mode=preset.gif_mode,
        gif_fps=int(getattr(preset, "gif_fps", 8)),
        gif_size=int(getattr(preset, "gif_size", 1200)),
        gif_pingpong=bool(getattr(preset, "gif_pingpong", False)),
        mod_step=float(getattr(preset, "mod_step", 6.0) or 0.0),
        color_blend=float(getattr(preset, "color_blend", 0.0) or 0.0),
        bg_mode=str(getattr(preset, "bg_mode", "off") or "off"),
        bg_color=str(getattr(preset, "bg_color", "#000000") or "#000000"),
        bg_color_b=str(getattr(preset, "bg_color_b", "#FFFFFF") or "#FFFFFF"),
        bg_angle=float(getattr(preset, "bg_angle", 0.0) or 0.0),
        bg_scale=float(getattr(preset, "bg_scale", 100.0) or 100.0),
        serpentine=bool(preset.serpentine),
        linear_light=bool(preset.linear_light),
        rosette=str(getattr(preset, "rosette", "standard") or "standard"),
        cmyk_lpi=int(getattr(preset, "cmyk_lpi", 0) or 0),
        grain_seed=int(getattr(preset, "grain_seed", 0x7A4B) or 0),
        grain_shadows=float(getattr(preset, "grain_shadows", 0.0) or 0.0),
        detail=float(getattr(preset, "detail", 0.0) or 0.0),
        screen_angle=(None if getattr(preset, "screen_angle", None) is None
                      else float(getattr(preset, "screen_angle", None))),
        motif=getattr(preset, "motif", None),
        stencil=getattr(preset, "stencil", None),
        riso=getattr(preset, "riso", None),
        warp=getattr(preset, "warp", None),
    )
    from app.ascii import normalize_config as _ascii_norm
    try:
        m["ascii"] = _ascii_norm(getattr(preset, "ascii", None))
    except Exception:
        m["ascii"] = _ascii_norm(None)
    m["export"] = {
        "size": int(preset.export_size),
        "format": str(preset.export_format),
        "quality": int(preset.export_quality),
    }
    m["grade"] = {
        "duotone": [preset.duotone_dark, preset.duotone_light, float(preset.duotone_mid)],
        "posterize": int(preset.posterize),
        "split_tone": float(preset.split_tone),
        "fade": float(preset.fade),
        "gradient_map": [list(s) for s in (preset.gradient_stops or [])],
        "glow_threshold": int(preset.glow_threshold),
        "color_blend": float(getattr(preset, "color_blend", 0.0) or 0.0),
    }
    m["texture"] = {
        "halftone": int(preset.halftone),
        "halftone_shape": str(preset.halftone_shape),
        "dust": float(preset.dust),
        "dust_seed": int(getattr(preset, "dust_seed", 0xD57) or 0),
        "grain_seed": int(getattr(preset, "grain_seed", 0x7A4B) or 0),
        "border": int(preset.border),
        "border_color": str(preset.border_color),
        "letterbox": int(preset.letterbox),
    }
    try:
        m["post"]["grain_seed"] = int(getattr(preset, "grain_seed", 0x7A4B) or 0)
    except Exception:  # noqa: BLE001
        pass
    m["glitch"]["pixelsort"] = int(preset.pixelsort)
    m["glitch"]["pixelsort_seed"] = int(getattr(preset, "pixelsort_seed", 0x9150) or 0)
    m["glitch"]["wave"] = int(preset.wave)
    m["glitch"]["wave_seed"] = int(getattr(preset, "wave_seed", 0x9A9E) or 0)
    m["glitch"]["slice_seed"] = int(getattr(preset, "glitch_slice_seed", 0x6A17) or 0)
    m["glitch"]["mosh"] = float(preset.mosh)
    m["glitch"]["mosh_mode"] = str(getattr(preset, "mosh_mode", "blocks"))
    m["glitch"]["mosh_seed"] = int(getattr(preset, "mosh_seed", 0) or 0)
    m["glitch"]["mosh_size"] = int(getattr(preset, "mosh_size", 100) or 100)
    m["glitch"]["grille"] = int(preset.grille)
    m["glitch"]["jpeg"] = float(getattr(preset, "jpeg", 0.0) or 0.0)
    m["post"] = {
        **(m.get("post", {}) or {}),
        "blur": float(getattr(preset, "post_blur", 0.0) or 0.0),
        "sharpen": int(getattr(preset, "post_sharpen", 0) or 0),
    }
    m["liquids"] = {
        "warp": float(preset.pre_warp),
        "warp_scale": float(preset.pre_warp_scale),
        "warp_seed": int(getattr(preset, "warp_seed", 0x51A7) or 0),
        "warp_rise": float(getattr(preset, "pre_warp_rise", 0.0) or 0.0),
        "warp_drift": float(1.0 if getattr(preset, "pre_warp_drift", 1.0) is None
                            else getattr(preset, "pre_warp_drift", 1.0)),
        "warp_twist": float(1.0 if getattr(preset, "pre_warp_twist", 1.0) is None
                            else getattr(preset, "pre_warp_twist", 1.0)),
        "goo": float(preset.pre_goo),
        "goo_blobs": int(preset.pre_goo_blobs),
        "goo_thresh": float(preset.pre_goo_thresh),
        "goo_seed": int(getattr(preset, "goo_seed", 0x607) or 0),
        "caustic": float(preset.pre_caustic),
        "caustic_scale": float(preset.pre_caustic_scale),
        "caustic_seed": int(getattr(preset, "caustic_seed", 0xCA57) or 0),
        "morpho": float(preset.pre_morpho),
        "morpho_preset": str(getattr(preset, "pre_morpho_preset", "coral") or "coral"),
        "morpho_seed": int(getattr(preset, "morpho_seed", 0xBEEF) or 0),
        "ink": float(preset.pre_ink),
        "ink_seed": int(getattr(preset, "ink_seed", 0x1CE) or 0),
        "ink_scale": float(getattr(preset, "ink_scale", 1.0)),
        "ink_flow": float(getattr(preset, "ink_flow", 1.15)),
        "ink_swirl": float(getattr(preset, "ink_swirl", 1.0)),
        "ink_density": float(getattr(preset, "ink_density", 0.5)),
        "ink_splats": int(getattr(preset, "ink_splats", 12)),
        "ink_spread": int(getattr(preset, "ink_spread", 30)),
        "ink_detail": float(getattr(preset, "ink_detail", 0.35)),
        "ink_vorticity": float(getattr(preset, "ink_vorticity", 20.0)),
        "ink_vel_diss": float(getattr(preset, "ink_vel_diss", 0.18)),
        "ink_dye_diss": float(getattr(preset, "ink_dye_diss", 0.24)),
        "ink_dye_gain": float(getattr(preset, "ink_dye_gain", 2.5)),
        "ink_splat_sigma": float(getattr(preset, "ink_splat_sigma", 0.8)),
        "ink_pressure": int(getattr(preset, "ink_pressure", 24)),
        "ink_cfl": float(getattr(preset, "ink_cfl", 1.2)),
        "ink_vel_side": int(getattr(preset, "ink_vel_side", 128)),
        "ink_dye_side": int(getattr(preset, "ink_dye_side", 512)),
        "ink_deform": float(getattr(preset, "ink_deform", 0.5)),
        # Full-random flags (one per engine; the loop keeps them together).
        **{f"{k}_random": bool(getattr(preset, f"{k}_random", False))
           for k in ("warp", "goo", "caustic", "morpho", "ink")},
        "method": str(getattr(preset, "liquid_method", "water") or "water"),
        "flow": str(getattr(preset, "pre_liquid_flow", "sine") or "sine"),
        "speed": int(getattr(preset, "liquid_speed", 1) or 1),
        "hold": float(getattr(preset, "liquid_hold", 0.0) or 0.0),
        "mix_seed": int(getattr(preset, "mix_seed", 0x6D17) or 0),
    }
    m["gif"]["motion_amount"] = float(getattr(preset, "motion_amount", 1.0))
    m["dissolve"] = {
        "amount": float(getattr(preset, "dissolve_amount", 1.0)),
        "seed": int(getattr(preset, "dissolve_seed", 53596) or 0),
        "mode": str(getattr(preset, "dissolve_mode", "wind") or "wind"),
        "stagger": str(getattr(preset, "dissolve_stagger", "off") or "off"),
        "ease": str(getattr(preset, "dissolve_ease", "sine") or "sine"),
        "dotsize": int(getattr(preset, "dissolve_dotsize", 1) or 1),
        "travel": float(getattr(preset, "dissolve_travel", 1.0) or 0.0),
        "path": str(getattr(preset, "dissolve_path", "pour") or "pour"),
        "match": str(getattr(preset, "dissolve_match", "smooth") or "smooth"),
        "dot_shape": str(getattr(preset, "dissolve_dot_shape", "square") or "square"),
        "tint": float(getattr(preset, "dissolve_tint", 0.0) or 0.0),
        "trail": int(getattr(preset, "dissolve_trail", 0) or 0),
        "shade": bool(getattr(preset, "dissolve_shade", False)),
        "speed": float(getattr(preset, "dissolve_speed", 1.0) or 1.0),
        "wind_x": float(getattr(preset, "dissolve_wind_x", 120.0) or 0.0),
        "wind_y": float(getattr(preset, "dissolve_wind_y", -40.0) or 0.0),
        "hold": float(getattr(preset, "dissolve_hold", 1.0) or 0.0),
        "length": float(getattr(preset, "dissolve_length", 5.0) or 5.0),
        "loop": bool(getattr(preset, "dissolve_loop", True)),
    }
    m["fx_stack"] = copy.deepcopy(getattr(preset, "fx_stack", None))
    m["motif"] = copy.deepcopy(getattr(preset, "motif", None))
    m["stencil"] = copy.deepcopy(getattr(preset, "stencil", None))
    m["riso"] = copy.deepcopy(getattr(preset, "riso", None))
    m["warp"] = copy.deepcopy(getattr(preset, "warp", None))
    m["seeds"] = {
        "grain": int(getattr(preset, "grain_seed", 0x7A4B) or 0),
        "dust": int(getattr(preset, "dust_seed", 0xD57) or 0),
        "slice": int(getattr(preset, "glitch_slice_seed", 0x6A17) or 0),
        "pixelsort": int(getattr(preset, "pixelsort_seed", 0x9150) or 0),
        "wave": int(getattr(preset, "wave_seed", 0x9A9E) or 0),
        "mosh": int(getattr(preset, "mosh_seed", 0) or 0),
        "drift": int(getattr(preset, "drift_seed", 0xD81F) or 0),
        "paste": int(getattr(preset, "paste_seed", 0x9A57) or 0),
        "dissolve": int(getattr(preset, "dissolve_seed", 53596) or 0),
        "palette": int(getattr(preset, "pal_seed", 0) or 0),
        "chaos": int(getattr(preset, "chaos_seed", 0) or 0),
    }
    from app.modulation import mod_signature
    m["mod"] = mod_signature(preset.mod)
    return m
