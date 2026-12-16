"""BINDINGS table + widget getters/setters (widgets <-> Preset).

Split out of app/ui/params_build.py (pure move, no logic change):
the table rows reference these getters and the params_binding
factories, so they live together here; params_build imports BINDINGS
for its build/apply/read/write paths. gif_anim_mode moved along
because _video_mode_get reads it (self-contained: local app.gif import).
"""

from __future__ import annotations

from app.ui.params_binding import (
    _anim_combo,
    _border_color_get,
    _border_color_set,
    _brand_get,
    _brand_set,
    _check,
    _combo,
    _dspin,
    _duo_mid_get,
    _duo_mid_set,
    _glow_radius_get,
    _glow_radius_set,
    _scan_get,
    _scan_set,
    _slider,
    _spin,
)


# Render-param normalizations applied by build (UI accepts
# intermediates that the engine rounds to the nearest valid one).
def _norms():
    from app.render_params import (
        normalize_grille,
        normalize_halftone,
        normalize_palette_depth,
        normalize_posterize,
        normalize_scanlines,
        normalize_slice_bands,
    )

    return {
        "scanlines": normalize_scanlines,
        "posterize": normalize_posterize,
        "halftone": normalize_halftone,
        "grille": normalize_grille,
        "palette_depth": normalize_palette_depth,
        "glitch_slice_bands": lambda v: normalize_slice_bands(int(v)),
    }


def _video_mode_get(win):
    return gif_anim_mode(win)


def _video_mode_set(win, v):
    w = win.cmb_video_mode
    try:
        w.blockSignals(True)
        if w.findText(str(v)) >= 0:
            w.setCurrentText(str(v))
    finally:
        w.blockSignals(False)


def _pingpong_get(win):
    return bool(win.chk_video_pingpong.isChecked())


def _pingpong_set(win, v):
    w = win.chk_video_pingpong
    try:
        w.blockSignals(True)
        w.setChecked(bool(v))
    finally:
        w.blockSignals(False)


def _morph_loop_get(win):
    try:
        return bool(win.chk_morph_loop.isChecked())
    except Exception:  # noqa: BLE001
        return True


def _morph_loop_set(win, v):
    try:
        w = win.chk_morph_loop
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setChecked(bool(v))
    finally:
        w.blockSignals(False)


def _shade_get(win):
    try:
        return bool(win.chk_dissolve_shade.isChecked())
    except Exception:  # noqa: BLE001
        return False


def _shade_set(win, v):
    try:
        w = win.chk_dissolve_shade
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setChecked(bool(v))
    finally:
        w.blockSignals(False)


def _serp_get(win):
    try:
        return bool(win.chk_serpentine.isChecked())
    except Exception:  # noqa: BLE001
        return False


def _serp_set(win, v):
    try:
        w = win.chk_serpentine
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setChecked(bool(v))
    finally:
        w.blockSignals(False)


def _lin_get(win):
    try:
        return bool(win.chk_linear.isChecked())
    except Exception:  # noqa: BLE001
        return False


def _lin_set(win, v):
    try:
        w = win.chk_linear
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setChecked(bool(v))
    finally:
        w.blockSignals(False)


def _lpi_get(win):
    try:
        v = int(win.spn_lpi.value())
    except Exception:  # noqa: BLE001
        return 0
    return v if v == 0 or v >= 35 else 35  # rulings start at 35


def _lpi_set(win, v):
    try:
        w = win.spn_lpi
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setValue(max(0, min(200, int(v or 0))))
    finally:
        w.blockSignals(False)


def _grain_shadows_get(win):
    try:
        return win.sld_grain_shadows.value() / 100.0
    except Exception:  # noqa: BLE001
        return 0.0


def _grain_shadows_set(win, v):
    try:
        w = win.sld_grain_shadows
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setValue(max(-100, min(100, int(round(float(v) * 100.0)))))
    finally:
        w.blockSignals(False)
    # The tone slider only acts on a nonzero grain base (preset apply
    # blocks signals, so sync here instead of relying on valueChanged).
    try:
        w.setEnabled(win.sld_grain.value() > 0)
    except Exception:  # noqa: BLE001
        pass


def _angle_get(win):
    """Screen angle: None = native (spin at 0), else degrees 0-179."""
    try:
        v = int(win.spn_angle.value())
    except Exception:  # noqa: BLE001
        return None
    return None if v <= 0 else float(v)


def _angle_set(win, v):
    try:
        w = win.spn_angle
    except Exception:  # noqa: BLE001
        return
    try:
        w.blockSignals(True)
        w.setValue(0 if v is None else max(0, min(179, int(round(float(v))))))
    finally:
        w.blockSignals(False)


def gif_anim_mode(win) -> str:
    from app.gif import GIF_MODES

    try:
        m = win.cmb_video_mode.currentText()
        return m if m in GIF_MODES else "both"
    except Exception:  # noqa: BLE001
        return str(getattr(win, "_gif_mode", "both"))


def ratio_value_of(win) -> str:
    from app.canvas import ratio_value

    try:
        return ratio_value(win.cmb_ratio.currentText())
    except Exception:  # noqa: BLE001
        return "1:1"


def set_ratio_label(win, value: str) -> None:
    from app.canvas import ratio_label

    try:
        win.cmb_ratio.blockSignals(True)
        win.cmb_ratio.setCurrentText(ratio_label(value))
    finally:
        win.cmb_ratio.blockSignals(False)


def _bg_mode_get(win):
    try:
        return str(win.cmb_bg_mode.currentData() or "off")
    except Exception:  # noqa: BLE001
        return "off"


def _bg_mode_set(win, v):
    try:
        cmb = win.cmb_bg_mode
        idx = cmb.findData(str(v or "off"))
        cmb.blockSignals(True)
        cmb.setCurrentIndex(idx if idx >= 0 else 0)
        cmb.blockSignals(False)
    except Exception:  # noqa: BLE001
        return
    from app.ui.background_flow import sync_bg_ui

    sync_bg_ui(win)


def _bg_color_get(win):
    return str(getattr(win, "bg_color", "#000000") or "#000000")


def _bg_color_set(win, v):
    win.set_bg_color("color", str(v or "#000000"))


def _bg_color_b_get(win):
    return str(getattr(win, "bg_color_b", "#FFFFFF") or "#FFFFFF")


def _bg_color_b_set(win, v):
    win.set_bg_color("color_b", str(v or "#FFFFFF"))


BINDINGS: tuple = (
    ("method",) + _combo("cmb_method"),
    ("serpentine", _serp_get, _serp_set),
    ("linear_light", _lin_get, _lin_set),
    ("rosette",) + _combo("cmb_rosette"),
    ("cmyk_lpi", _lpi_get, _lpi_set),
    ("pixel_size",) + _spin("spn_pixel"),
    ("threshold",) + _slider("sld_thr"),
    ("brightness",) + _slider("sld_bri", 100.0),
    ("contrast",) + _slider("sld_con", 100.0),
    ("saturation",) + _slider("sld_sat", 100.0),
    ("midtones",) + _slider("sld_mid", 100.0),
    ("highlights",) + _slider("sld_high"),
    ("palette_depth",) + _spin("spn_pal_depth"),
    ("ratio", ratio_value_of, set_ratio_label),
    ("canvas_w",) + _spin("spn_canvas_w"),
    ("canvas_h",) + _spin("spn_canvas_h"),
    ("crop_mode",) + _combo("cmb_crop"),
    ("pre_blur",) + _slider("sld_blur", 10.0),
    ("pre_sharpen",) + _spin("spn_sharp"),
    ("pre_hue",) + _slider("sld_hue"),
    ("pre_denoise",) + _spin("spn_denoise"),
    ("pre_smooth",) + _slider("sld_smooth", 10.0),
    ("pre_warp",) + _slider("sld_warp"),
    ("pre_warp_scale",) + _slider("sld_warp_scale", 10.0),
    ("warp_seed",) + _spin("spn_warp_seed"),
    ("warp_random",) + _check("chk_warp_random"),
    ("pre_warp_rise",) + _slider("sld_warp_rise", 100.0),
    ("pre_warp_drift",) + _slider("sld_warp_drift", 100.0),
    ("pre_warp_twist",) + _slider("sld_warp_twist", 100.0),
    ("pre_goo",) + _slider("sld_goo", 100.0),
    ("pre_goo_thresh",) + _slider("sld_goo_thresh", 100.0),
    ("pre_goo_blobs",) + _spin("spn_goo_blobs"),
    ("goo_seed",) + _spin("spn_goo_seed"),
    ("goo_random",) + _check("chk_goo_random"),
    ("pre_caustic",) + _slider("sld_caustic", 100.0),
    ("pre_caustic_scale",) + _slider("sld_caustic_scale", 10.0),
    ("caustic_seed",) + _spin("spn_caustic_seed"),
    ("caustic_random",) + _check("chk_caustic_random"),
    ("pre_morpho",) + _slider("sld_morpho", 100.0),
    ("pre_morpho_preset",) + _combo("cmb_morpho_preset"),
    ("morpho_seed",) + _spin("spn_morpho_seed"),
    ("morpho_random",) + _check("chk_morpho_random"),
    ("pre_ink",) + _slider("sld_ink", 100.0),
    ("ink_deform",) + _slider("sld_ink_deform", 100.0),
    ("ink_seed",) + _spin("spn_ink_seed"),
    ("ink_scale",) + _slider("sld_ink_scale", 100.0),
    ("ink_flow",) + _slider("sld_ink_flow", 100.0),
    ("ink_swirl",) + _slider("sld_ink_swirl", 100.0),
    ("ink_density",) + _slider("sld_ink_density", 100.0),
    ("ink_splats",) + _spin("spn_ink_splats"),
    ("ink_spread",) + _spin("spn_ink_spread"),
    ("ink_detail",) + _slider("sld_ink_detail", 100.0),
    ("ink_vorticity",) + _slider("sld_ink_vorticity", 10.0),
    ("ink_vel_diss",) + _slider("sld_ink_vel_diss", 100.0),
    ("ink_dye_diss",) + _slider("sld_ink_dye_diss", 100.0),
    ("ink_dye_gain",) + _slider("sld_ink_dye_gain", 100.0),
    ("ink_splat_sigma",) + _slider("sld_ink_sigma", 100.0),
    ("ink_pressure",) + _spin("spn_ink_pressure"),
    ("ink_cfl",) + _slider("sld_ink_cfl", 100.0),
    ("ink_vel_side",) + _combo("cmb_ink_vel_side"),
    ("ink_dye_side",) + _combo("cmb_ink_dye_side"),
    ("ink_random",) + _check("chk_ink_random"),
    # liquid_method + mix_seed parked 2026-11-30 (no Method UI; fields stay dormant in Preset)
    ("pre_liquid_flow",) + _combo("cmb_liquid_flow"),
    ("liquid_speed",) + _spin("spn_liquid_speed"),
    ("liquid_hold",) + _slider("sld_liquid_hold", 10.0),
    ("glow_radius", _glow_radius_get, _glow_radius_set),
    ("glow_intensity",) + _slider("sld_glow"),
    ("glow_threshold",) + _slider("sld_glowthr"),
    ("grain",) + _slider("sld_grain"),
    ("grain_seed",) + _spin("spn_grain_seed"),
    ("grain_shadows", _grain_shadows_get, _grain_shadows_set),
    ("detail",) + _slider("sld_detail", 100.0),
    ("screen_angle", _angle_get, _angle_set),
    ("vignette",) + _slider("sld_vig"),
    ("scanlines", _scan_get, _scan_set),
    ("replace_color", _brand_get, _brand_set),
    ("gif_frames",) + _anim_combo("cmb_video_frames", 2, 900, 6),
    ("gif_mode", _video_mode_get, _video_mode_set),
    ("gif_fps",) + _anim_combo("cmb_video_fps", 2, 60, 8),
    ("gif_pingpong", _pingpong_get, _pingpong_set),
    ("motion_amount",) + _slider("sld_motion", 100.0),
    ("mod_step",) + _slider("sld_mod_step"),
    ("color_blend",) + _slider("sld_color_blend"),
    ("bg_mode", _bg_mode_get, _bg_mode_set),
    ("bg_color", _bg_color_get, _bg_color_set),
    ("bg_color_b", _bg_color_b_get, _bg_color_b_set),
    ("bg_angle",) + _slider("sld_bg_angle"),
    ("bg_scale",) + _slider("sld_bg_scale"),
    ("duotone_mid", _duo_mid_get, _duo_mid_set),
    ("posterize",) + _spin("spn_poster"),
    ("split_tone",) + _slider("sld_split"),
    ("fade",) + _slider("sld_fade"),
    ("halftone",) + _spin("spn_halftone"),
    ("halftone_shape",) + _combo("cmb_halftone"),
    ("dust",) + _slider("sld_dust"),
    ("dust_seed",) + _spin("spn_dust_seed"),
    ("border",) + _slider("sld_border"),
    ("border_color", _border_color_get, _border_color_set),
    ("letterbox",) + _spin("spn_letterbox"),
    ("glitch_chroma",) + _slider("sld_chroma"),
    ("glitch_slice_bands",) + _spin("spn_slice"),
    ("glitch_slice_seed",) + _spin("spn_slice_seed"),
    ("pixelsort",) + _slider("sld_pixelsort"),
    ("pixelsort_seed",) + _spin("spn_pixelsort_seed"),
    ("wave",) + _slider("sld_wave"),
    ("wave_seed",) + _spin("spn_wave_seed"),
    ("mosh",) + _slider("sld_mosh"),
    ("mosh_mode",) + _combo("cmb_mosh_mode"),
    ("mosh_seed",) + _spin("spn_mosh_seed"),
    ("mosh_size",) + _slider("sld_mosh_size"),
    ("grille",) + _spin("spn_grille"),
    ("jpeg",) + _slider("sld_jpeg"),
    ("post_blur",) + _slider("sld_postblur", 10.0),
    ("post_sharpen",) + _spin("spn_postsharp"),
    ("drift_pattern",) + _combo("cmb_drift"),
    ("drift_amount",) + _slider("sld_drift"),
    ("drift_speed",) + _slider("sld_drift_speed", 100.0),
    ("drift_position",) + _slider("sld_drift_position"),
    ("drift_seed",) + _spin("spn_drift_seed"),
    ("dissolve_amount",) + _slider("sld_dissolve_amount", 100.0),
    ("dissolve_seed",) + _spin("spn_dissolve_seed"),
    ("dissolve_wind_x",) + _slider("sld_dissolve_wind_x"),
    ("dissolve_wind_y",) + _slider("sld_dissolve_wind_y"),
    ("dissolve_mode",) + _combo("cmb_dissolve_mode"),
    ("dissolve_stagger",) + _combo("cmb_dissolve_stagger"),
    ("dissolve_ease",) + _combo("cmb_dissolve_ease"),
    ("dissolve_dotsize",) + _slider("sld_dissolve_dotsize", 1.0),
    ("dissolve_travel",) + _slider("sld_dissolve_travel", 100.0),
    ("dissolve_path",) + _combo("cmb_dissolve_path"),
    ("dissolve_match",) + _combo("cmb_dissolve_match"),
    ("dissolve_dot_shape",) + _combo("cmb_dissolve_dot_shape"),
    ("dissolve_tint",) + _slider("sld_dissolve_tint", 100.0),
    ("dissolve_trail",) + _slider("sld_dissolve_trail", 1.0),
    ("dissolve_shade", _shade_get, _shade_set),
    ("dissolve_speed",) + _slider("sld_dissolve_speed", 100.0),
    ("dissolve_hold",) + _slider("sld_dissolve_hold", 10.0),
    ("dissolve_length",) + _dspin("spn_duration"),
    ("dissolve_loop", _morph_loop_get, _morph_loop_set),
    ("paste_mode",) + _combo("cmb_paste"),
    ("paste_opacity",) + _slider("sld_paste_op"),
    ("paste_blend",) + _combo("cmb_paste_blend"),
    ("paste_seed",) + _spin("spn_paste_seed"),
    ("pal_seed",) + _spin("spn_pal_seed"),
    ("chaos_seed",) + _spin("spn_chaos_seed"),
)
