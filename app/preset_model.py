"""Preset model: the Preset dataclass (moved verbatim from app/presets.py).

Owns validate/to_dict/from_dict/adjust/to_render_kwargs/meta plus the
R0 derived export_size property. Schema pieces come from app.preset_schema.
"""

from __future__ import annotations

import copy
from dataclasses import InitVar, asdict, dataclass, fields
from typing import ClassVar

from app.adjust import Adjust
from app.canvas import CUSTOM_RATIO
from app.preset_schema import FIELDS, SCHEMA_VERSION, _coerce, _field_default, normalize_method
from app.dither import alias_note


@dataclass
class Preset:
    # Session-only background image: never serialized (not a dataclass field).
    bg_image: ClassVar[object] = None
    bg_image_id: ClassVar[int] = 0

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
    pre_morpho: float = 0.0  # LIQUID E4: reaction-diffusion lift, 0 = off
    pre_morpho_preset: str = "coral"  # coral | mitosis | labyrinth
    morpho_seed: int = 0xBEEF  # pattern seed (re-rollable)
    morpho_random: bool = False  # fresh growth pattern per animated frame (opt-in)
    pre_ink: float = 0.0  # LIQUID E5: Stable-Fluids ink lift, 0 = off
    ink_seed: int = 0x1CE  # splat layout (re-rollable)
    ink_random: bool = False  # fresh splat layout per animated frame (opt-in)
    ink_scale: float = 1.0  # splat radius multiplier 0.25-2.5
    ink_flow: float = 1.15  # momentum multiplier 0.1-2.5
    ink_swirl: float = 1.0  # tangential swirl multiplier 0-2.5
    ink_density: float = 0.5  # alpha curve 0 = light veils, 1 = dense masses
    ink_splats: int = 12  # injection count 3-24
    ink_spread: int = 30  # injection window in steps 4-60
    ink_detail: float = 0.35  # output unsharp 0-1 (0.35 = classic 0.1 gain)
    ink_vorticity: float = 20.0  # curl confinement 0-60
    ink_vel_diss: float = 0.18  # velocity dissipation 0-1
    ink_dye_diss: float = 0.24  # dye dissipation 0-1
    ink_dye_gain: float = 2.5  # dye mass per splat 0.5-5
    ink_splat_sigma: float = 0.8  # splat radius fraction 0.3-1.5
    ink_pressure: int = 24  # Jacobi iterations 8-48
    ink_cfl: float = 1.2  # max displacement per step 0.5-3
    ink_vel_side: int = 128  # velocity/pressure grid 96|128|160
    ink_dye_side: int = 512  # dye grid cap 256|384|512|640
    ink_deform: float = 0.5  # photo drag 0-1 (0 = pigment only)
    liquid_method: str = "water"  # LIQUID v2.17: water | water_oil (frozen recipe)
    pre_liquid_flow: str = "sine"  # timeline envelope: sine | linear | pingpong
    liquid_speed: int = 1  # traversals per clip 1-4 (int: joints stay shut)
    liquid_hold: float = 0.0  # joint dwell 0-3 s nominal (no extra frames)
    mix_seed: int = 0x6D17  # oil blob layout (re-rollable)
    glow_radius: float = 0.0
    glow_intensity: float = 0.0
    grain: float = 0.0
    grain_seed: int = 0x7A4B  # texture grain pattern (re-rollable)
    grain_shadows: float = 0.0  # tone-weighted grain -1..1, 0 = uniform (legacy)
    detail: float = 0.0  # luma-unsharp pre-dither 0-2, 0 = off (legacy)
    screen_angle: float | None = None  # analytic screen rotation 0-179 deg, None = native (legacy)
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
    stencil: dict | None = None  # None = STENCIL_DEFAULTS; {"k" (None = from threshold), "grain"}
    riso: dict | None = None  # None = RISO_DEFAULTS; {"period" (screen cell px), "shift" (misregistration px)}
    warp: dict | None = None  # None = WARP_LINES_DEFAULTS; {"pitch_scale" (line pitch x), "amp" (bend 0-2)}
    # -- v1.4 signal drift + paste-up --
    drift_pattern: str = "off"  # Signal Drift pattern pre-dither
    drift_amount: float = 0.0  # 0-100, 0 = off
    drift_speed: float = 1.0  # traversals per clip 0.25-4.0
    drift_position: float = 50.0  # still freeze 0-100 (50 = mid-traverse)
    drift_seed: int = 0xD81F  # drift mask pattern (re-rollable)
    # -- v1.6 particle disperse (dispersion only) --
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
    # -- v2.20 CRT modulation + Color blend --
    mod_step: float = 6.0  # gif `mod` mode: total threshold travel 0-64
    color_blend: float = 0.0  # 0-100: source chroma over dither luma
    # -- v2.21 backgrounds (alpha delivery) --
    bg_mode: str = "off"        # off | linear | radial | image
    bg_color: str = "#000000"   # background (and linear/radial start)
    bg_color_b: str = "#FFFFFF"  # linear/radial end
    bg_angle: float = 0.0       # linear direction, 0 = left -> right
    bg_scale: float = 100.0     # radial radius 25-200 (100 = corner)
    mod: dict | None = None  # preset modulation matrix (schema 4); None = off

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
        # First: canonicalize the modulation matrix (schema 4) so custom-ratio
        # presets (which return early below) never keep an un-normalized `mod`.
        from app.modulation import normalize_mod
        self.mod = normalize_mod(self.mod) or None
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
        raw_method = data.get("method", _field_default("method"))
        kwargs["method"] = normalize_method(kwargs["method"])
        if kwargs.get("bg_mode") not in ("off", "linear", "radial", "image"):
            kwargs["bg_mode"] = "off"
        p = Preset(**kwargs)
        # Transient (not a field): the UI apply path shows it once so an
        # old recipe naming an alias reports "shiaufan is now stucki".
        note = alias_note(raw_method, p.method)
        if note is not None:
            p._alias_note = note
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

    def to_render_kwargs(self, phase: int = 0, mod_t: float | None = 0.0) -> dict:
        """pipeline.render() kwargs. Single conversion (see render_params)."""
        from app.render_params import preset_to_render_kwargs

        return preset_to_render_kwargs(self, phase=phase, mod_t=mod_t)

    def meta(self) -> dict:
        from app.preset_meta import build_meta

        return build_meta(self)


assert {f.name for f in FIELDS} == {f.name for f in fields(Preset)} | {"export_size"}, (
    "FIELDS out of sync with Preset"
)
