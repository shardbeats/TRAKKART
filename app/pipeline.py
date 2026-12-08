"""TRAKKART pipeline: canvas -> pre -> grade -> dither -> brand -> post.

Order (signal chain): adjustments and grade run BEFORE the dither
on continuous tone; texture and glitch run after over the dither.
"""

from __future__ import annotations

from PIL import Image

import numpy as np

from app.adjust import Adjust
from app.dither import apply_method, predither_grain_active
from app.fx import (
    apply_color_blend,
    apply_pre,
    normalize_custom_palette,
    replace_white,
)
from app.fx_dispatch import apply_fx as _apply_fx
from app.grade import gradient_map
from app.grade import posterize as _grade_posterize
from app.palettes import get_palette


def resolve_palette(palette_name: str, custom: list | None):
    from app.palette_library import is_bw

    custom_pal = normalize_custom_palette(custom)
    if custom_pal is not None:
        if is_bw(custom_pal):
            return None, "BW"  # equals pure B&W: fast path, no branches in the UI
        return custom_pal, "custom"
    if palette_name == "SOURCE":
        return "SOURCE", "source"
    return get_palette(palette_name), palette_name


# ---------------------------------------------------------------------------
# RenderSpec: one dataclass for pipeline.render + meta + render_params.
# Before: the same ~40-param list written in render(), meta_dict() and
# preset_to_render_kwargs(). Now: Preset to spec (from_preset), spec
# to render (render_spec) or to dict/meta. render()/meta_dict() stay as
# compatible wrappers (tests + old callers).
# ---------------------------------------------------------------------------
from dataclasses import dataclass, fields


@dataclass
class RenderSpec:
    method: str = "bayer4"
    palette_name: str = "SLIME"
    threshold: float = 128.0
    serpentine: bool = False
    linear_light: bool = False
    rosette: str = "standard"
    cmyk_lpi: int = 0
    dpi: int = 300
    pixel_size: int = 1
    adjust: Adjust | dict | None = None
    ratio: str = "1:1"
    canvas_w: int = 0
    canvas_h: int = 0
    crop_mode: str = "cover"
    focus_x: float = 50.0
    focus_y: float = 50.0
    crop_zoom: float = 1.0
    pre_blur: float = 0.0
    pre_sharpen: int = 0
    pre_hue: float = 0.0
    pre_denoise: int = 0
    pre_smooth: float = 0.0
    pre_warp: float = 0.0
    pre_warp_scale: float = 2.0
    warp_seed: int = 0x51A7
    pre_warp_rise: float = 0.0
    pre_warp_drift: float = 1.0
    pre_warp_twist: float = 1.0
    twist_seed: int | None = None  # per-frame fast-detail seed (full random + Rise; never recipe/meta)
    pre_goo: float = 0.0
    pre_goo_blobs: int = 6
    pre_goo_thresh: float = 0.5
    goo_seed: int = 0x607
    pre_caustic: float = 0.0
    pre_caustic_scale: float = 2.0
    caustic_seed: int = 0xCA57
    pre_morpho: float = 0.0
    pre_morpho_preset: str = "coral"
    morpho_seed: int = 0xBEEF
    pre_ink: float = 0.0
    ink_seed: int = 0x1CE
    ink_scale: float = 1.0
    ink_flow: float = 1.15
    ink_swirl: float = 1.0
    ink_density: float = 0.5
    ink_splats: int = 12
    ink_spread: int = 30
    ink_detail: float = 0.35
    ink_vorticity: float = 20.0
    ink_vel_diss: float = 0.18
    ink_dye_diss: float = 0.24
    ink_dye_gain: float = 2.5
    ink_splat_sigma: float = 0.8
    ink_pressure: int = 24
    ink_cfl: float = 1.2
    ink_vel_side: int = 128
    ink_dye_side: int = 512
    ink_deform: float = 0.5
    liquid_progress: float | None = None
    liquid_env: float | None = None
    liquid_method: str = "water"
    liquid_flow: str = "sine"
    liquid_speed: int = 1
    liquid_hold: float = 0.0
    mix_seed: int = 0x6D17
    glow_radius: float = 0.0
    glow_intensity: float = 0.0
    grain: float = 0.0
    grain_seed: int = 0x7A4B
    grain_shadows: float = 0.0
    detail: float = 0.0
    screen_angle: float | None = None
    vignette: float = 0.0
    scanlines: int = 0
    replace_color: str = ""
    custom_palette: list | None = None
    palette_depth: int = 0
    phase: int = 0
    glitch_chroma: int = 0
    glitch_slice_bands: int = 0
    glitch_slice_max: int = 24
    glitch_slice_seed: int = 0x6A17
    duotone_dark: str = ""
    duotone_light: str = ""
    duotone_mid: float = 50.0
    posterize: int = 0
    split_tone: float = 0.0
    fade: float = 0.0
    gradient_stops: list | None = None
    glow_threshold: int = 0
    color_blend: float = 0.0
    bg_mode: str = "off"
    bg_color: str = "#000000"
    bg_color_b: str = "#FFFFFF"
    bg_angle: float = 0.0
    bg_scale: float = 100.0
    bg_image: Image.Image | None = None
    bg_image_id: int = 0
    halftone: int = 0
    halftone_shape: str = "dots"
    dust: float = 0.0
    dust_seed: int = 0xD57
    border: int = 0
    border_color: str = "#000000"
    letterbox: int = 0
    pixelsort: int = 0
    pixelsort_seed: int = 0x9150
    wave: int = 0
    wave_seed: int = 0x9A9E
    mosh: float = 0.0
    mosh_mode: str = "blocks"
    mosh_seed: int = 0
    mosh_size: int = 100
    grille: int = 0
    jpeg: float = 0.0
    post_blur: float = 0.0
    post_sharpen: int = 0
    fx_stack: list | None = None
    motif: dict | None = None
    ascii: dict | None = None
    stencil: dict | None = None
    riso: dict | None = None
    warp: dict | None = None
    drift_pattern: str = "off"
    drift_amount: float = 0.0
    drift_progress: float | None = None
    drift_loops: float = 1.0
    drift_position: float = 50.0
    drift_seed: int = 0xD81F
    paste_mode: str = "off"
    paste_opacity: float = 0.0
    paste_blend: str = "overlay"
    paste_seed: int = 0x9A57

    @staticmethod
    def from_preset(preset, phase: int = 0, drift_progress: float | None = None,
                    liquid_progress: float | None = None,
                    liquid_env: float | None = None,
                    dpi: int = 300, mod_t: float | None = 0.0) -> "RenderSpec":
        """Preset -> normalized spec. Single conversion (see render_params)."""
        from app.render_params import (
            normalize_grille,
            normalize_halftone,
            normalize_palette_depth,
            normalize_posterize,
            normalize_scanlines,
            normalize_slice_bands,
        )

        from app.liquid_morpho import coerce_morpho_preset

        spec = RenderSpec(
            method=preset.method,
            palette_name=preset.palette,
            threshold=float(preset.threshold),
            serpentine=bool(getattr(preset, "serpentine", False)),
            linear_light=bool(getattr(preset, "linear_light", False)),
            rosette=str(getattr(preset, "rosette", "standard") or "standard"),
            cmyk_lpi=int(getattr(preset, "cmyk_lpi", 0) or 0),
            dpi=max(72, min(600, int(dpi or 300))),
            pixel_size=int(preset.pixel_size),
            adjust=preset.adjust(),
            ratio=preset.ratio,
            canvas_w=int(getattr(preset, "canvas_w", 0) or 0),
            canvas_h=int(getattr(preset, "canvas_h", 0) or 0),
            crop_mode=preset.crop_mode,
            focus_x=float(preset.focus_x),
            focus_y=float(preset.focus_y),
            crop_zoom=float(preset.crop_zoom),
            pre_blur=float(preset.pre_blur),
            pre_sharpen=int(preset.pre_sharpen),
            pre_hue=float(preset.pre_hue),
            pre_denoise=int(preset.pre_denoise),
            pre_smooth=float(preset.pre_smooth),
            pre_warp=float(getattr(preset, "pre_warp", 0.0) or 0.0),
            pre_warp_scale=float(getattr(preset, "pre_warp_scale", 2.0) or 2.0),
            warp_seed=int(getattr(preset, "warp_seed", 0x51A7) or 0),
            pre_goo=float(getattr(preset, "pre_goo", 0.0) or 0.0),
            pre_goo_blobs=int(getattr(preset, "pre_goo_blobs", 6) or 6),
            pre_goo_thresh=float(0.5 if getattr(preset, "pre_goo_thresh", 0.5) is None
                                 else getattr(preset, "pre_goo_thresh", 0.5)),
            goo_seed=int(getattr(preset, "goo_seed", 0x607) or 0),
            pre_caustic=float(getattr(preset, "pre_caustic", 0.0) or 0.0),
            pre_caustic_scale=float(
                2.0 if getattr(preset, "pre_caustic_scale", 2.0) is None
                else getattr(preset, "pre_caustic_scale", 2.0)),
            caustic_seed=int(getattr(preset, "caustic_seed", 0xCA57) or 0),
            pre_morpho=float(getattr(preset, "pre_morpho", 0.0) or 0.0),
            pre_morpho_preset=coerce_morpho_preset(getattr(preset, "pre_morpho_preset", "coral")),
            morpho_seed=int(getattr(preset, "morpho_seed", 0xBEEF) or 0),
            pre_ink=float(getattr(preset, "pre_ink", 0.0) or 0.0),
            ink_seed=int(getattr(preset, "ink_seed", 0x1CE) or 0),
            ink_scale=float(getattr(preset, "ink_scale", 1.0)),
            ink_flow=float(getattr(preset, "ink_flow", 1.15)),
            ink_swirl=float(getattr(preset, "ink_swirl", 1.0)),
            ink_density=float(getattr(preset, "ink_density", 0.5)),
            ink_splats=int(getattr(preset, "ink_splats", 12)),
            ink_spread=int(getattr(preset, "ink_spread", 30)),
            ink_detail=float(getattr(preset, "ink_detail", 0.35)),
            ink_vorticity=float(getattr(preset, "ink_vorticity", 20.0)),
            ink_vel_diss=float(getattr(preset, "ink_vel_diss", 0.18)),
            ink_dye_diss=float(getattr(preset, "ink_dye_diss", 0.24)),
            ink_dye_gain=float(getattr(preset, "ink_dye_gain", 2.5)),
            ink_splat_sigma=float(getattr(preset, "ink_splat_sigma", 0.8)),
            ink_pressure=int(getattr(preset, "ink_pressure", 24)),
            ink_cfl=float(getattr(preset, "ink_cfl", 1.2)),
            ink_vel_side=int(getattr(preset, "ink_vel_side", 128)),
            ink_dye_side=int(getattr(preset, "ink_dye_side", 512)),
            ink_deform=float(getattr(preset, "ink_deform", 0.5)),
            pre_warp_rise=float(getattr(preset, "pre_warp_rise", 0.0) or 0.0),
            pre_warp_drift=float(
                1.0 if getattr(preset, "pre_warp_drift", 1.0) is None
                else getattr(preset, "pre_warp_drift", 1.0)),
            pre_warp_twist=float(
                1.0 if getattr(preset, "pre_warp_twist", 1.0) is None
                else getattr(preset, "pre_warp_twist", 1.0)),
            liquid_progress=(None if liquid_progress is None else float(liquid_progress)),
            liquid_env=(None if liquid_env is None
                        else max(0.0, min(1.0, float(liquid_env)))),
            liquid_method=(str(getattr(preset, "liquid_method", "water") or "water")
                           if str(getattr(preset, "liquid_method", "water") or "water")
                           in ("water", "water_oil") else "water"),
            liquid_flow=(str(getattr(preset, "pre_liquid_flow", "sine") or "sine")
                         if str(getattr(preset, "pre_liquid_flow", "sine") or "sine")
                         in ("sine", "linear", "pingpong") else "sine"),
            liquid_speed=(int(getattr(preset, "liquid_speed", 1) or 1)
                          if int(getattr(preset, "liquid_speed", 1) or 1) in (1, 2, 3, 4) else 1),
            liquid_hold=max(0.0, min(3.0, float(getattr(preset, "liquid_hold", 0.0) or 0.0))),
            mix_seed=int(getattr(preset, "mix_seed", 0x6D17) or 0),
            glow_radius=float(preset.glow_radius),
            glow_intensity=float(preset.glow_intensity),
            grain=float(preset.grain),
            grain_seed=int(getattr(preset, "grain_seed", 0x7A4B) or 0),
            grain_shadows=float(getattr(preset, "grain_shadows", 0.0) or 0.0),
            detail=float(getattr(preset, "detail", 0.0) or 0.0),
            screen_angle=(None if getattr(preset, "screen_angle", None) is None
                          else float(getattr(preset, "screen_angle", None))),
            vignette=float(preset.vignette),
            scanlines=normalize_scanlines(int(preset.scanlines)),
            replace_color=preset.replace_color,
            custom_palette=preset.custom_palette,
            palette_depth=normalize_palette_depth(int(getattr(preset, "palette_depth", 0) or 0)),
            phase=int(phase),
            glitch_chroma=int(preset.glitch_chroma),
            glitch_slice_bands=normalize_slice_bands(int(preset.glitch_slice_bands)),
            glitch_slice_max=int(preset.glitch_slice_max),
            glitch_slice_seed=int(getattr(preset, "glitch_slice_seed", 0x6A17) or 0),
            duotone_dark=str(getattr(preset, "duotone_dark", "")),
            duotone_light=str(getattr(preset, "duotone_light", "")),
            duotone_mid=float(getattr(preset, "duotone_mid", 50.0)),
            posterize=normalize_posterize(int(getattr(preset, "posterize", 0))),
            split_tone=float(getattr(preset, "split_tone", 0.0)),
            fade=float(getattr(preset, "fade", 0.0)),
            gradient_stops=(__import__("copy").deepcopy(getattr(preset, "gradient_stops", None))
                            if getattr(preset, "gradient_stops", None) is not None else None),
            glow_threshold=int(getattr(preset, "glow_threshold", 0)),
            halftone=normalize_halftone(int(getattr(preset, "halftone", 0))),
            halftone_shape=str(getattr(preset, "halftone_shape", "dots")),
            dust=float(getattr(preset, "dust", 0.0)),
            dust_seed=int(getattr(preset, "dust_seed", 0xD57) or 0),
            border=int(getattr(preset, "border", 0)),
            border_color=str(getattr(preset, "border_color", "#000000")),
            letterbox=int(getattr(preset, "letterbox", 0)),
            pixelsort=int(getattr(preset, "pixelsort", 0)),
            pixelsort_seed=int(getattr(preset, "pixelsort_seed", 0x9150) or 0),
            wave=int(getattr(preset, "wave", 0)),
            wave_seed=int(getattr(preset, "wave_seed", 0x9A9E) or 0),
            mosh=float(getattr(preset, "mosh", 0.0)),
            mosh_mode=str(getattr(preset, "mosh_mode", "blocks") or "blocks"),
            mosh_seed=int(getattr(preset, "mosh_seed", 0) or 0),
            mosh_size=int(getattr(preset, "mosh_size", 100) or 100),
            grille=normalize_grille(int(getattr(preset, "grille", 0))),
            jpeg=float(getattr(preset, "jpeg", 0.0) or 0.0),
            post_blur=float(getattr(preset, "post_blur", 0.0) or 0.0),
            post_sharpen=int(getattr(preset, "post_sharpen", 0) or 0),
            fx_stack=(__import__("copy").deepcopy(getattr(preset, "fx_stack", None))
                      if getattr(preset, "fx_stack", None) is not None else None),
            motif=(__import__("copy").deepcopy(getattr(preset, "motif", None))
                   if getattr(preset, "motif", None) is not None else None),
            ascii=(__import__("copy").deepcopy(getattr(preset, "ascii", None))
                   if getattr(preset, "ascii", None) is not None else None),
            stencil=(__import__("copy").deepcopy(getattr(preset, "stencil", None))
                     if getattr(preset, "stencil", None) is not None else None),
            riso=(__import__("copy").deepcopy(getattr(preset, "riso", None))
                  if getattr(preset, "riso", None) is not None else None),
            warp=(__import__("copy").deepcopy(getattr(preset, "warp", None))
                  if getattr(preset, "warp", None) is not None else None),
            drift_pattern=str(getattr(preset, "drift_pattern", "off") or "off"),
            drift_amount=float(getattr(preset, "drift_amount", 0.0) or 0.0),
            drift_progress=(None if drift_progress is None else float(drift_progress)),
            drift_loops=float(getattr(preset, "drift_speed", 1.0) or 1.0),
            drift_position=float(getattr(preset, "drift_position", 50.0)),
            drift_seed=int(getattr(preset, "drift_seed", 0xD81F) or 0),
            paste_mode=str(getattr(preset, "paste_mode", "off") or "off"),
            paste_opacity=float(getattr(preset, "paste_opacity", 0.0) or 0.0),
            paste_blend=str(getattr(preset, "paste_blend", "overlay") or "overlay"),
            paste_seed=int(getattr(preset, "paste_seed", 0x9A57) or 0),
            color_blend=float(getattr(preset, "color_blend", 0.0) or 0.0),
            bg_mode=str(getattr(preset, "bg_mode", "off") or "off"),
            bg_color=str(getattr(preset, "bg_color", "#000000") or "#000000"),
            bg_color_b=str(getattr(preset, "bg_color_b", "#FFFFFF") or "#FFFFFF"),
            bg_angle=float(getattr(preset, "bg_angle", 0.0) or 0.0),
            bg_scale=float(getattr(preset, "bg_scale", 100.0) or 100.0),
        )
        if mod_t is not None:
            from app.modulation import apply_modulation_to_spec
            apply_modulation_to_spec(spec, getattr(preset, "mod", None),
                                     t=float(mod_t), u=float(mod_t))
        return spec

    def as_kwargs(self) -> dict:
        """Spec -> render() kwargs. Shallow, like the previous conversion."""
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def meta(self) -> dict:
        """Params block for metadata.json (no gif/vector: meta_dict adds them)."""
        a = self.adjust if isinstance(self.adjust, Adjust) else Adjust.from_dict(self.adjust)
        _, pal_label = resolve_palette(self.palette_name, self.custom_palette)
        return {
            "method": self.method,
            "palette": pal_label,
            "threshold": float(self.threshold),
            "serpentine": bool(getattr(self, "serpentine", False)),
            "linear_light": bool(getattr(self, "linear_light", False)),
            "detail": float(getattr(self, "detail", 0.0) or 0.0),
            "screen_angle": (None if getattr(self, "screen_angle", None) is None
                             else float(getattr(self, "screen_angle", None))),
            "rosette": str(getattr(self, "rosette", "standard") or "standard"),
            "cmyk_lpi": int(getattr(self, "cmyk_lpi", 0) or 0),
            "dpi": int(getattr(self, "dpi", 300) or 300),
            "pixel_size": int(self.pixel_size),
            "adjust": a.to_dict(),
            "ratio": self.ratio,
            "canvas": {"w": int(self.canvas_w or 0), "h": int(self.canvas_h or 0)},
            "crop_mode": self.crop_mode,
            "focus": [float(self.focus_x), float(self.focus_y)],
            "zoom": float(self.crop_zoom),
            "pre": {"blur": float(self.pre_blur), "sharpen": int(self.pre_sharpen),
                    "hue": float(self.pre_hue), "denoise": int(self.pre_denoise),
                    "smooth": float(self.pre_smooth)},
            "post": {
                "glow_radius": float(self.glow_radius),
                "glow_intensity": float(self.glow_intensity),
                "grain": float(self.grain),
                "grain_seed": int(getattr(self, "grain_seed", 0x7A4B) or 0),
                "grain_shadows": float(getattr(self, "grain_shadows", 0.0) or 0.0),
                "vignette": float(self.vignette),
                "scanlines": int(self.scanlines),
            },
            "replace_color": self.replace_color or "",
            "custom_palette": [list(c) for c in (self.custom_palette or [])] or None,
            "palette_depth": int(self.palette_depth),
            "phase": int(self.phase),
            "glitch": {"chroma": int(self.glitch_chroma),
                       "slice_bands": int(self.glitch_slice_bands),
                       "slice_max": int(self.glitch_slice_max),
                       "slice_seed": int(getattr(self, "glitch_slice_seed", 0x6A17) or 0),
                       "pixelsort": int(self.pixelsort),
                       "pixelsort_seed": int(getattr(self, "pixelsort_seed", 0x9150) or 0),
                       "wave": int(self.wave),
                       "wave_seed": int(getattr(self, "wave_seed", 0x9A9E) or 0),
                       "mosh": float(self.mosh),
                       "mosh_mode": str(getattr(self, "mosh_mode", "blocks")),
                       "mosh_seed": int(getattr(self, "mosh_seed", 0) or 0),
                       "mosh_size": int(getattr(self, "mosh_size", 100) or 100),
                       "grille": int(self.grille)},
            "fx": {"jpeg": float(getattr(self, "jpeg", 0.0) or 0.0),
                   "post_blur": float(getattr(self, "post_blur", 0.0) or 0.0),
                   "post_sharpen": int(getattr(self, "post_sharpen", 0) or 0),
                   "stack": (__import__("copy").deepcopy(self.fx_stack)
                             if self.fx_stack is not None else None)},
            "grade": {
                "duotone": [str(getattr(self, "duotone_dark", "")),
                            str(getattr(self, "duotone_light", "")),
                            float(getattr(self, "duotone_mid", 50.0))],
                "posterize": int(getattr(self, "posterize", 0) or 0),
                "split_tone": float(getattr(self, "split_tone", 0.0) or 0.0),
                "fade": float(getattr(self, "fade", 0.0) or 0.0),
                "gradient_map": [list(s) for s in (getattr(self, "gradient_stops", None) or [])],
                "glow_threshold": int(getattr(self, "glow_threshold", 0) or 0),
                "color_blend": float(getattr(self, "color_blend", 0.0) or 0.0),
            },
            "background": {
                "mode": str(getattr(self, "bg_mode", "off") or "off"),
                "color": str(getattr(self, "bg_color", "#000000") or "#000000"),
                "color_b": str(getattr(self, "bg_color_b", "#FFFFFF") or "#FFFFFF"),
                "angle": float(getattr(self, "bg_angle", 0.0) or 0.0),
                "scale": float(getattr(self, "bg_scale", 100.0) or 100.0),
            },
            "texture": {
                "halftone": int(getattr(self, "halftone", 0) or 0),
                "halftone_shape": str(getattr(self, "halftone_shape", "dots")),
                "dust": float(getattr(self, "dust", 0.0) or 0.0),
                "dust_seed": int(getattr(self, "dust_seed", 0xD57) or 0),
                "border": int(getattr(self, "border", 0) or 0),
                "border_color": str(getattr(self, "border_color", "#000000")),
                "letterbox": int(getattr(self, "letterbox", 0) or 0),
            },
            "drift": {
                "pattern": str(getattr(self, "drift_pattern", "off") or "off"),
                "amount": float(getattr(self, "drift_amount", 0.0) or 0.0),
                "loops": float(getattr(self, "drift_loops", 1.0) or 1.0),
                "position": float(getattr(self, "drift_position", 50.0)),
                "seed": int(getattr(self, "drift_seed", 0xD81F) or 0),
            },
            "liquids": {
                "warp": float(getattr(self, "pre_warp", 0.0) or 0.0),
                "warp_scale": float(getattr(self, "pre_warp_scale", 2.0) or 2.0),
                "warp_seed": int(getattr(self, "warp_seed", 0x51A7) or 0),
                "goo": float(getattr(self, "pre_goo", 0.0) or 0.0),
                "goo_blobs": int(getattr(self, "pre_goo_blobs", 6) or 6),
                "goo_thresh": float(0.5 if getattr(self, "pre_goo_thresh", 0.5) is None
                                    else getattr(self, "pre_goo_thresh", 0.5)),
                "goo_seed": int(getattr(self, "goo_seed", 0x607) or 0),
                "caustic": float(getattr(self, "pre_caustic", 0.0) or 0.0),
                "caustic_scale": float(2.0 if getattr(self, "pre_caustic_scale", 2.0) is None
                                       else getattr(self, "pre_caustic_scale", 2.0)),
                "caustic_seed": int(getattr(self, "caustic_seed", 0xCA57) or 0),
                "morpho": float(getattr(self, "pre_morpho", 0.0) or 0.0),
                "morpho_preset": str(getattr(self, "pre_morpho_preset", "coral") or "coral"),
                "morpho_seed": int(getattr(self, "morpho_seed", 0xBEEF) or 0),
                "ink": float(getattr(self, "pre_ink", 0.0) or 0.0),
                "ink_seed": int(getattr(self, "ink_seed", 0x1CE) or 0),
                "ink_scale": float(getattr(self, "ink_scale", 1.0)),
                "ink_flow": float(getattr(self, "ink_flow", 1.15)),
                "ink_swirl": float(getattr(self, "ink_swirl", 1.0)),
                "ink_density": float(getattr(self, "ink_density", 0.5)),
                "ink_splats": int(getattr(self, "ink_splats", 12)),
                "ink_spread": int(getattr(self, "ink_spread", 30)),
                "ink_detail": float(getattr(self, "ink_detail", 0.35)),
                "ink_vorticity": float(getattr(self, "ink_vorticity", 20.0)),
                "ink_vel_diss": float(getattr(self, "ink_vel_diss", 0.18)),
                "ink_dye_diss": float(getattr(self, "ink_dye_diss", 0.24)),
                "ink_dye_gain": float(getattr(self, "ink_dye_gain", 2.5)),
                "ink_splat_sigma": float(getattr(self, "ink_splat_sigma", 0.8)),
                "ink_pressure": int(getattr(self, "ink_pressure", 24)),
                "ink_cfl": float(getattr(self, "ink_cfl", 1.2)),
                "ink_vel_side": int(getattr(self, "ink_vel_side", 128)),
                "ink_dye_side": int(getattr(self, "ink_dye_side", 512)),
                "ink_deform": float(getattr(self, "ink_deform", 0.5)),
                "warp_rise": float(getattr(self, "pre_warp_rise", 0.0) or 0.0),
                "warp_drift": float(1.0 if getattr(self, "pre_warp_drift", 1.0) is None
                                    else getattr(self, "pre_warp_drift", 1.0)),
                "warp_twist": float(1.0 if getattr(self, "pre_warp_twist", 1.0) is None
                                    else getattr(self, "pre_warp_twist", 1.0)),
                "method": str(getattr(self, "liquid_method", "water") or "water"),
                "flow": str(getattr(self, "liquid_flow", "sine") or "sine"),
                "speed": int(getattr(self, "liquid_speed", 1) or 1),
                "hold": float(getattr(self, "liquid_hold", 0.0) or 0.0),
                "mix_seed": int(getattr(self, "mix_seed", 0x6D17) or 0),
            },
            "paste": {
                "mode": str(getattr(self, "paste_mode", "off") or "off"),
                "opacity": float(getattr(self, "paste_opacity", 0.0) or 0.0),
                "blend": str(getattr(self, "paste_blend", "overlay") or "overlay"),
                "seed": int(getattr(self, "paste_seed", 0x9A57) or 0),
            },
            "motif": (__import__("copy").deepcopy(self.motif)
                      if self.motif is not None else None),
            "ascii": (__import__("copy").deepcopy(self.ascii)
                      if getattr(self, "ascii", None) is not None else None),
            "stencil": (__import__("copy").deepcopy(self.stencil)
                        if getattr(self, "stencil", None) is not None else None),
            "riso": (__import__("copy").deepcopy(self.riso)
                     if getattr(self, "riso", None) is not None else None),
            "warp": (__import__("copy").deepcopy(self.warp)
                     if getattr(self, "warp", None) is not None else None),
        }


#: `RenderSpec` fields read by `render_base` (everything pre-stack).
#: The stage cache key is built from these values: if the
#: base ever reads a new field, add it here or the cache
#: will return stale bases.
BASE_FIELDS: tuple[str, ...] = (
    "ratio", "crop_mode", "focus_x", "focus_y", "crop_zoom",
    "canvas_w", "canvas_h",
    "drift_pattern", "drift_amount", "drift_progress", "drift_seed",
    "drift_loops", "drift_position",
    "pre_goo", "pre_goo_blobs", "pre_goo_thresh", "goo_seed",
    "pre_caustic", "pre_caustic_scale", "caustic_seed",
    "pre_morpho", "pre_morpho_preset", "morpho_seed",
    "pre_ink", "ink_seed",
    "ink_scale", "ink_flow", "ink_swirl", "ink_density", "ink_splats",
    "ink_spread", "ink_detail", "ink_vorticity", "ink_vel_diss",
    "ink_dye_diss", "ink_dye_gain", "ink_splat_sigma", "ink_pressure",
    "ink_cfl", "ink_vel_side", "ink_dye_side", "ink_deform",
    "pre_warp", "pre_warp_scale", "pre_warp_rise", "pre_warp_drift",
    "pre_warp_twist", "warp_seed", "twist_seed",
    "liquid_method", "liquid_env", "liquid_progress", "mix_seed",
    "pre_blur", "pre_sharpen", "pre_hue", "pre_denoise", "pre_smooth",
    "duotone_dark", "duotone_light", "duotone_mid", "posterize", "color_blend",
    "bg_mode", "bg_color", "bg_color_b", "bg_angle", "bg_scale", "bg_image_id",
    "palette_name", "custom_palette", "palette_depth",
    "method", "threshold", "serpentine", "linear_light", "rosette", "cmyk_lpi", "dpi",
    "pixel_size", "adjust", "phase", "motif", "ascii", "stencil", "riso", "warp", "replace_color",
    "grain", "grain_seed", "grain_shadows", "detail", "screen_angle",
)


def base_key_fields(spec: "RenderSpec") -> tuple[str, ...]:
    """Stage-cache key fields (subset of BASE_FIELDS).

    With `grain_shadows == 0` the pre-dither grain block is skipped, so the
    base never reads `grain`/`grain_seed`: stack-only grain drags keep
    reusing the cached base (pinned by test_preview_*). With tone active
    the base does read them, so they join the key (no stale previews).
    """
    if not predither_grain_active(getattr(spec, "grain", 0.0),
                                  getattr(spec, "grain_shadows", 0.0)):
        return tuple(f for f in BASE_FIELDS if f not in ("grain", "grain_seed"))
    return BASE_FIELDS


def render_base(img: Image.Image, spec: RenderSpec) -> Image.Image:
    """Pipeline hasta el dither (canvas -> pre -> grade -> dither -> brand).

    Sin el stack post-dither: el resultado es la base cacheable. Mecánico:
    era la primera mitad de `render_spec`, sin cambios de lógica.
    """
    s = spec
    from app.compose import compose_canvas

    canvas = compose_canvas(img, s, getattr(s, "bg_image", None))
    if str(getattr(s, "drift_pattern", "off") or "off") != "off" \
            and float(getattr(s, "drift_amount", 0.0) or 0.0) > 0:
        from app.drift import apply_drift_loop

        if getattr(s, "drift_progress", None) is not None:
            canvas = apply_drift_loop(canvas, pattern=str(s.drift_pattern),
                                      amount=float(s.drift_amount),
                                      progress=float(s.drift_progress),
                                      seed=int(getattr(s, "drift_seed", 0xD81F) or 0),
                                      loops=float(getattr(s, "drift_loops", 1.0) or 1.0))
        else:
            # Still: frozen traverse at drift_position (50 = mid, visible).
            try:
                pos = max(0.0, min(100.0, float(getattr(s, "drift_position", 50.0)))) / 100.0
            except (TypeError, ValueError):
                pos = 0.5
            canvas = apply_drift_loop(canvas, pattern=str(s.drift_pattern),
                                      amount=float(s.drift_amount), progress=pos,
                                      seed=int(getattr(s, "drift_seed", 0xD81F) or 0),
                                      loops=1.0)
    # LIQUID order: goo -> caustic -> warp -> water_oil -> morpho -> ink.
    # Photometric lifts stack in recipe order; single-effect recipes
    # are byte-identical regardless of position.
    if float(getattr(s, "pre_goo", 0.0) or 0.0) > 0:
        from app.liquid_goo import liquid_goo

        _th = getattr(s, "pre_goo_thresh", 0.5)
        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_goo(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_goo", 0.0) or 0.0) * _env,
            blobs=int(getattr(s, "pre_goo_blobs", 6) or 6),
            thresh=float(0.5 if _th is None else _th),
            seed=int(getattr(s, "goo_seed", 0x607) or 0),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress))))
    if float(getattr(s, "pre_caustic", 0.0) or 0.0) > 0:
        from app.liquid_caustic import liquid_caustic

        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_caustic(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_caustic", 0.0) or 0.0) * _env,
            scale=float(2.0 if getattr(s, "pre_caustic_scale", 2.0) is None
                        else getattr(s, "pre_caustic_scale", 2.0)),
            seed=int(getattr(s, "caustic_seed", 0xCA57) or 0),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress))))
    if float(getattr(s, "pre_warp", 0.0) or 0.0) > 0:
        from app.liquid_warp import liquid_warp

        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_warp(
            np.asarray(canvas),
            amount_px=float(getattr(s, "pre_warp", 0.0) or 0.0) * _env,
            scale=float(getattr(s, "pre_warp_scale", 2.0) or 2.0),
            seed=int(getattr(s, "warp_seed", 0x51A7) or 0),
            rise=float(getattr(s, "pre_warp_rise", 0.0) or 0.0),
            drift=float(1.0 if getattr(s, "pre_warp_drift", 1.0) is None
                        else getattr(s, "pre_warp_drift", 1.0)),
            twist=float(1.0 if getattr(s, "pre_warp_twist", 1.0) is None
                        else getattr(s, "pre_warp_twist", 1.0)),
            twist_seed=(None if getattr(s, "twist_seed", None) is None
                        else int(getattr(s, "twist_seed"))),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress))))
    if str(getattr(s, "liquid_method", "water") or "water") == "water_oil":
        from app.liquid_mix import WATER_OIL, liquid_mix

        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_mix(
            np.asarray(canvas),
            amount=float(WATER_OIL["amount"]) * _env,
            blobs=int(WATER_OIL["blobs"]),
            thresh=float(WATER_OIL["thresh"]),
            edge=float(WATER_OIL["edge"]),
            seed=int(getattr(s, "mix_seed", 0x6D17) or 0),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress))))
    if float(getattr(s, "pre_morpho", 0.0) or 0.0) > 0:
        from app.liquid_morpho import liquid_morpho

        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_morpho(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_morpho", 0.0) or 0.0) * _env,
            preset=str(getattr(s, "pre_morpho_preset", "coral") or "coral"),
            seed=int(getattr(s, "morpho_seed", 0xBEEF) or 0),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress))))
    if float(getattr(s, "pre_ink", 0.0) or 0.0) > 0:
        from app.liquid_ink import liquid_ink

        _env = getattr(s, "liquid_env", None)
        _env = 1.0 if _env is None else max(0.0, min(1.0, float(_env)))
        canvas = Image.fromarray(liquid_ink(
            np.asarray(canvas),
            amount=float(getattr(s, "pre_ink", 0.0) or 0.0) * _env,
            seed=int(getattr(s, "ink_seed", 0x1CE) or 0),
            progress=(None if getattr(s, "liquid_progress", None) is None
                      else float(s.liquid_progress)),
            scale=float(getattr(s, "ink_scale", 1.0)),
            flow=float(getattr(s, "ink_flow", 1.15)),
            swirl=float(getattr(s, "ink_swirl", 1.0)),
            density=float(getattr(s, "ink_density", 0.5)),
            splats=int(getattr(s, "ink_splats", 12)),
            spread=int(getattr(s, "ink_spread", 30)),
            detail=float(getattr(s, "ink_detail", 0.35)),
            vorticity=float(getattr(s, "ink_vorticity", 20.0)),
            vel_diss=float(getattr(s, "ink_vel_diss", 0.18)),
            dye_diss=float(getattr(s, "ink_dye_diss", 0.24)),
            dye_gain=float(getattr(s, "ink_dye_gain", 2.5)),
            splat_sigma=float(getattr(s, "ink_splat_sigma", 0.8)),
            pressure=int(getattr(s, "ink_pressure", 24)),
            cfl=float(getattr(s, "ink_cfl", 1.2)),
            vel_side=int(getattr(s, "ink_vel_side", 128)),
            dye_side=int(getattr(s, "ink_dye_side", 512)),
            deform=float(getattr(s, "ink_deform", 0.5))))
    if s.pre_blur or s.pre_sharpen or s.pre_hue or s.pre_denoise or s.pre_smooth:
        canvas = apply_pre(canvas, blur=s.pre_blur, sharpen=s.pre_sharpen, hue=s.pre_hue,
                           denoise=s.pre_denoise, smooth=s.pre_smooth)
    if s.duotone_dark or s.duotone_light:
        canvas = gradient_map(canvas, color_dark=s.duotone_dark, color_light=s.duotone_light,
                              mid=float(s.duotone_mid))
    if s.posterize:
        canvas = _grade_posterize(canvas, levels=int(s.posterize))
    pal, _ = resolve_palette(s.palette_name, s.custom_palette)
    if pal == "SOURCE":
        from app.palette_extract import extract_palette

        pal = extract_palette(canvas, n=int(s.palette_depth or 6))
    else:
        from app.render_params import apply_palette_depth

        pal = apply_palette_depth(pal, int(s.palette_depth or 0))
    dithered = apply_method(
        canvas,
        method=s.method,
        palette=pal,
        threshold=float(s.threshold),
        serpentine=bool(getattr(s, "serpentine", False)),
        linear_light=bool(getattr(s, "linear_light", False)),
        rosette=str(getattr(s, "rosette", "standard") or "standard"),
        lpi=int(getattr(s, "cmyk_lpi", 0) or 0),
        dpi=int(getattr(s, "dpi", 300) or 300),
        pixel_size=int(s.pixel_size),
        adjust=s.adjust,
        phase=int(s.phase),
        motif=getattr(s, "motif", None),
        ascii=getattr(s, "ascii", None),
        stencil=getattr(s, "stencil", None),
        riso=getattr(s, "riso", None),
        warp=getattr(s, "warp", None),
        grain=float(getattr(s, "grain", 0.0) or 0.0),
        grain_seed=int(getattr(s, "grain_seed", 0x7A4B) or 0),
        grain_shadows=float(getattr(s, "grain_shadows", 0.0) or 0.0),
        detail=float(getattr(s, "detail", 0.0) or 0.0),
        screen_angle=getattr(s, "screen_angle", None),
    )
    if s.replace_color:
        dithered = replace_white(dithered, color=s.replace_color)
    if float(getattr(s, "color_blend", 0.0) or 0.0) > 0:
        dithered = apply_color_blend(dithered, canvas, float(s.color_blend))
    return dithered


def apply_stack(base: Image.Image, spec: RenderSpec) -> Image.Image:
    """Aplica el stack post-dither sobre una base. No muta `base`."""
    from app.fx_stack import normalize_stack

    out = base
    for entry in normalize_stack(spec.fx_stack):
        if entry.get("enabled", True):
            out = _apply_fx(spec, out, entry["id"])
    return out


def render_spec(img: Image.Image, spec: RenderSpec) -> Image.Image:
    """Full pipeline over a RenderSpec: canvas -> pre -> grade -> dither -> brand -> STACK.

    The post-dither stack is ordered and switchable (v1.2). None = order
    legacy (byte-identical to the previous fixed chain).
    """
    return apply_stack(render_base(img, spec), spec)


def render(img: Image.Image, **kwargs) -> Image.Image:
    """Compat: render over kwargs (tests and old callers)."""
    return render_spec(img, RenderSpec(**kwargs))


def render_preset(img: Image.Image, preset, phase: int = 0, dpi: int = 300,
                  mod_t: float | None = 0.0) -> Image.Image:
    """Shortcut: render_spec(img, RenderSpec.from_preset(preset, phase, dpi))."""
    spec = RenderSpec.from_preset(preset, phase=phase, dpi=dpi, mod_t=mod_t)
    spec.bg_image = getattr(preset, "bg_image", None)
    spec.bg_image_id = int(getattr(preset, "bg_image_id", 0) or 0)
    return render_spec(img, spec)


def meta_dict(
    method: str,
    palette_name: str,
    threshold: float,
    pixel_size: int,
    adjust: Adjust | dict | None = None,
    ratio: str = "1:1",
    crop_mode: str = "cover",
    focus_x: float = 50.0,
    focus_y: float = 50.0,
    crop_zoom: float = 1.0,
    pre_blur: float = 0.0,
    pre_sharpen: int = 0,
    pre_hue: float = 0.0,
    pre_denoise: int = 0,
    pre_smooth: float = 0.0,
    glow_radius: float = 0.0,
    glow_intensity: float = 0.0,
    grain: float = 0.0,
    vignette: float = 0.0,
    scanlines: int = 0,
    replace_color: str = "",
    custom_palette: list | None = None,
    phase: int = 0,
    glitch_chroma: int = 0,
    glitch_slice_bands: int = 0,
    glitch_slice_max: int = 24,
    canvas_w: int = 0,
    canvas_h: int = 0,
    vector_export: bool = False,
    vector_cell: int = 8,
    gif_export: bool = False,
    gif_frames: int = 6,
    gif_mode: str = "both",
    gif_fps: int = 8,
    gif_size: int = 480,
    gif_pingpong: bool = False,
    mod_step: float = 6.0,
    color_blend: float = 0.0,
    ascii: dict | None = None,
    serpentine: bool = False,
    linear_light: bool = False,
    rosette: str = "standard",
    cmyk_lpi: int = 0,
    dpi: int = 300,
    grain_seed: int = 0x7A4B,
    grain_shadows: float = 0.0,
    detail: float = 0.0,
    screen_angle: float | None = None,
    motif: dict | None = None,
    stencil: dict | None = None,
    riso: dict | None = None,
    warp: dict | None = None,
    bg_mode: str = "off",
    bg_color: str = "#000000",
    bg_color_b: str = "#FFFFFF",
    bg_angle: float = 0.0,
    bg_scale: float = 100.0,
) -> dict:
    """Compat (positional signature intact for tests): spec + gif/vector extras."""
    spec = RenderSpec(
        method=method, palette_name=palette_name, threshold=threshold,
        pixel_size=pixel_size, adjust=adjust, ratio=ratio,
        canvas_w=canvas_w, canvas_h=canvas_h, crop_mode=crop_mode,
        focus_x=focus_x, focus_y=focus_y, crop_zoom=crop_zoom,
        pre_blur=pre_blur, pre_sharpen=pre_sharpen, pre_hue=pre_hue,
        pre_denoise=pre_denoise, pre_smooth=pre_smooth,
        glow_radius=glow_radius, glow_intensity=glow_intensity,
        grain=grain, grain_seed=grain_seed, grain_shadows=grain_shadows,
        detail=detail, screen_angle=screen_angle, vignette=vignette,
        scanlines=scanlines,
        serpentine=serpentine, linear_light=linear_light,
        rosette=rosette, cmyk_lpi=cmyk_lpi, dpi=dpi,
        motif=motif, stencil=stencil, riso=riso, warp=warp,
        replace_color=replace_color, custom_palette=custom_palette,
        phase=phase, ascii=ascii, glitch_chroma=glitch_chroma,
        glitch_slice_bands=glitch_slice_bands, glitch_slice_max=glitch_slice_max,
        color_blend=color_blend,
        bg_mode=bg_mode, bg_color=bg_color, bg_color_b=bg_color_b,
        bg_angle=bg_angle, bg_scale=bg_scale,
    )
    m = spec.meta()
    m["gif"] = {"export": bool(gif_export), "frames": int(gif_frames),
                "mode": gif_mode, "fps": int(gif_fps), "size": int(gif_size),
                "pingpong": bool(gif_pingpong), "mod_step": float(mod_step)}
    m["vector_export"] = bool(vector_export)
    m["vector_cell"] = int(vector_cell)
    return m
