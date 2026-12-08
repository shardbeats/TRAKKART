"""Params build/apply: BINDINGS table + pure preset assembly + widget apply."""

from __future__ import annotations


# ------------------------------------------------------------------
# Widget readers (single doc CANVAS + single anim VIDEO) + bindings table.
# Adding a control = 1 row in BINDINGS (before: touch build and apply by hand).
# Each row: (field, get(win) -> value, set(win, value)).
# ------------------------------------------------------------------


from app.ui.params_binding import (  # noqa: F401 (set_anim_combo re-exported for MainWindow)
    _slider,
    _spin,
    _combo,
    _check,
    _anim_combo,
    _dspin,
    _brand_get,
    _brand_set,
    _duo_mid_get,
    _duo_mid_set,
    _border_color_get,
    _border_color_set,
    _scan_get,
    _scan_set,
    _glow_radius_get,
    _glow_radius_set,
    anim_combo_int,
    set_anim_combo,
)

from app.ui.method_stepping import sync_method_widgets
from app.ui.morph_chain import sync_anim_ui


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


def doc_dims(win) -> tuple[int, int]:
    """Document W/H (editor-style: spins rule)."""
    from app.canvas import MAX_DIM, MIN_DIM

    try:
        w = max(MIN_DIM, min(MAX_DIM, int(win.spn_canvas_w.value())))
        h = max(MIN_DIM, min(MAX_DIM, int(win.spn_canvas_h.value())))
        return w, h
    except Exception:  # noqa: BLE001
        return (3000, 3000)


def read_motif(win) -> dict | None:
    """Reads the MOTIF panel config. None if widgets are missing (tests)."""
    try:
        from app.motif import normalize_config

        bands = []
        for i in range(4):
            shape = getattr(win, f"cmb_motif_{i}").currentText()
            size = int(getattr(win, f"spn_motif_{i}").value())
            bands.append({"shape": str(shape), "size": size})
        return normalize_config({"bands": bands})
    except Exception:  # noqa: BLE001
        return None


def write_motif(win, cfg: dict | None) -> None:
    """Applies config to the panel (None = default). No signal loops."""
    try:
        from app.motif import default_config, normalize_config

        norm = normalize_config(cfg) if cfg else default_config()
        for i, band in enumerate(norm["bands"]):
            cmb = getattr(win, f"cmb_motif_{i}")
            spn = getattr(win, f"spn_motif_{i}")
            try:
                cmb.blockSignals(True)
                if cmb.findText(band["shape"]) >= 0:
                    cmb.setCurrentText(band["shape"])
            finally:
                cmb.blockSignals(False)
            try:
                spn.blockSignals(True)
                spn.setValue(int(band["size"]))
            finally:
                spn.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass


def read_ascii(win) -> dict | None:
    """Reads the ASCII panel config. None if widgets are missing (tests)."""
    try:
        from app.ascii import CHARSET_PRESETS, normalize_config
        preset = win.cmb_ascii_preset.currentText()
        custom = win.txt_ascii_custom.text().strip()
        return normalize_config({
            "charset": custom or CHARSET_PRESETS.get(preset, ""),
            "columns": int(win.spn_ascii_cols.value()),
            "gamma": float(win.sld_ascii_gamma.value()) / 100.0,
            "color": win.cmb_ascii_color.currentText(),
            "ink": win.txt_ascii_ink.text().strip(),
            "bg": win.txt_ascii_bg.text().strip(),
            "invert": bool(win.chk_ascii_invert.isChecked()),
            "dither": float(win.sld_ascii_dither.value()),
        })
    except Exception:  # noqa: BLE001
        return None


def write_ascii(win, cfg: dict | None) -> None:
    """Applies config to the ASCII panel (None = defaults). No signal loops."""
    try:
        from app.ascii import ASCII_DEFAULTS, CHARSET_PRESETS, normalize_config
        norm = normalize_config(cfg) if cfg else dict(ASCII_DEFAULTS)
        # preset combo: match charset or fall back to Classic + custom text
        matched = next((k for k, v in CHARSET_PRESETS.items() if v == norm["charset"]), None)
        try:
            win.cmb_ascii_preset.blockSignals(True)
            win.cmb_ascii_preset.setCurrentText(matched or "Classic")
        finally:
            win.cmb_ascii_preset.blockSignals(False)
        try:
            win.txt_ascii_custom.blockSignals(True)
            win.txt_ascii_custom.setText("" if matched else norm["charset"])
        finally:
            win.txt_ascii_custom.blockSignals(False)
        try:
            win.spn_ascii_cols.blockSignals(True)
            win.spn_ascii_cols.setValue(int(norm["columns"]))
        finally:
            win.spn_ascii_cols.blockSignals(False)
        try:
            win.sld_ascii_gamma.blockSignals(True)
            win.sld_ascii_gamma.setValue(int(float(norm["gamma"]) * 100))
        finally:
            win.sld_ascii_gamma.blockSignals(False)
        try:
            win.cmb_ascii_color.blockSignals(True)
            if win.cmb_ascii_color.findText(norm["color"]) >= 0:
                win.cmb_ascii_color.setCurrentText(norm["color"])
        finally:
            win.cmb_ascii_color.blockSignals(False)
        for attr, val in (("txt_ascii_ink", norm["ink"]), ("txt_ascii_bg", norm["bg"])):
            try:
                w = getattr(win, attr)
                w.blockSignals(True)
                w.setText(str(val))
            finally:
                w.blockSignals(False)
        try:
            win.chk_ascii_invert.blockSignals(True)
            win.chk_ascii_invert.setChecked(bool(norm["invert"]))
        finally:
            win.chk_ascii_invert.blockSignals(False)
        try:
            win.sld_ascii_dither.blockSignals(True)
            win.sld_ascii_dither.setValue(int(float(norm["dither"])))
        finally:
            win.sld_ascii_dither.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass


def read_stencil(win) -> dict | None:
    """Reads the STENCIL panel config. None if widgets are missing (tests)."""
    try:
        from app.stencil import normalize_config

        return normalize_config({
            "k": (None if int(win.sld_stencil_k.value()) <= 0
                  else float(win.sld_stencil_k.value()) / 100.0),
            "grain": float(win.sld_stencil_grain.value()),
        })
    except Exception:  # noqa: BLE001
        return None


def write_stencil(win, cfg: dict | None) -> None:
    """Applies config to the STENCIL panel (None = defaults). No signal loops."""
    try:
        from app.stencil import STENCIL_DEFAULTS, normalize_config

        norm = normalize_config(cfg) if cfg else dict(STENCIL_DEFAULTS)
        k = norm.get("k")
        try:
            win.sld_stencil_k.blockSignals(True)
            win.sld_stencil_k.setValue(0 if k is None else int(round(float(k) * 100)))
        finally:
            win.sld_stencil_k.blockSignals(False)
        try:
            win.sld_stencil_grain.blockSignals(True)
            win.sld_stencil_grain.setValue(int(float(norm.get("grain", 0.0))))
        finally:
            win.sld_stencil_grain.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass


def read_riso(win) -> dict | None:
    """Reads the RISO panel config. None = engine defaults (no knobs yet)."""
    return None


def read_warp(win) -> dict | None:
    """Reads the WARP-LINES panel config. None if widgets are missing (tests)."""
    try:
        from app.warplines import normalize_config

        return normalize_config({
            "pitch_scale": float(win.sld_warp_pitch.value()) / 100.0,
            "amp": float(win.sld_warp_amp.value()) / 100.0,
        })
    except Exception:  # noqa: BLE001
        return None


def write_warp(win, cfg: dict | None) -> None:
    """Applies config to the WARP-LINES panel (None = defaults). No signal loops."""
    try:
        from app.warplines import WARP_LINES_DEFAULTS, normalize_config

        norm = normalize_config(cfg) if cfg else dict(WARP_LINES_DEFAULTS)
        try:
            win.sld_warp_pitch.blockSignals(True)
            win.sld_warp_pitch.setValue(int(round(float(norm.get("pitch_scale", 1.0)) * 100)))
        finally:
            win.sld_warp_pitch.blockSignals(False)
        try:
            win.sld_warp_amp.blockSignals(True)
            win.sld_warp_amp.setValue(int(round(float(norm.get("amp", 0.8)) * 100)))
        finally:
            win.sld_warp_amp.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass


def write_riso(win, cfg: dict | None) -> None:
    """Applies config to the RISO panel (info-only box: nothing to set)."""


def doc_size(win) -> int:
    """Long side (compat: prefs, batch legacy, GIF)."""
    w, h = doc_dims(win)
    return max(w, h)


def gif_anim_frames(win) -> int:
    try:
        return anim_combo_int(win.cmb_video_frames, 6, 2, 900)
    except Exception:  # noqa: BLE001
        return int(getattr(win, "_gif_frames", 6))


def gif_anim_mode(win) -> str:
    from app.gif import GIF_MODES

    try:
        m = win.cmb_video_mode.currentText()
        return m if m in GIF_MODES else "both"
    except Exception:  # noqa: BLE001
        return str(getattr(win, "_gif_mode", "both"))


def gif_anim_fps(win) -> int:
    try:
        return anim_combo_int(win.cmb_video_fps, 8, 2, 60)
    except Exception:  # noqa: BLE001
        return int(getattr(win, "_gif_fps", 8))


def gif_anim_size(win) -> int:
    # No Size in VIDEO: anim renders at document canvas size.
    return int(doc_size(win))


def gif_anim_pingpong(win) -> bool:
    try:
        return bool(win.chk_video_pingpong.isChecked())
    except Exception:  # noqa: BLE001
        return bool(getattr(win, "_gif_pingpong", False))


def valid_slice_bands(win) -> int:
    from app.render_params import normalize_slice_bands

    return normalize_slice_bands(int(win.spn_slice.value()))


def on_ratio_preset(win) -> None:
    """User picked a ratio: fills W/H at current scale (classic editors)."""
    from app.canvas import canvas_size_for, ratio_value

    try:
        ratio = ratio_value(win.cmb_ratio.currentText())
    except Exception:  # noqa: BLE001
        return
    if ratio == "custom":
        sync_docdims(win)
        win._schedule_refresh()
        return
    long_side = max(doc_dims(win))
    try:
        w, h = canvas_size_for(ratio, long_side)
    except KeyError:
        return
    for spn, v in ((win.spn_canvas_w, w), (win.spn_canvas_h, h)):
        try:
            spn.blockSignals(True)
            spn.setValue(int(v))
        finally:
            spn.blockSignals(False)
    try:
        # A ratio preset is a new aspect: the link follows it (Photoshop).
        if bool(getattr(win, "_canvas_link", False)):
            win._canvas_link_ratio = max(1e-6, float(w) / max(1, float(h)))
    except Exception:  # noqa: BLE001
        pass
    sync_docdims(win)
    win._schedule_refresh()


def on_canvas_link(win, on: bool) -> None:
    """Link toggle: locking captures the current W/H aspect (Photoshop)."""
    win._canvas_link = bool(on)
    if on:
        try:
            w = max(1, int(win.spn_canvas_w.value()))
            h = max(1, int(win.spn_canvas_h.value()))
            win._canvas_link_ratio = max(1e-6, float(w) / float(h))
        except Exception:  # noqa: BLE001
            win._canvas_link_ratio = 1.0


def on_canvas_wh_changed(win, edited: str | None = None) -> None:
    """Editing W/H jumps to Custom only (classic editors). No loops: activated never re-flips.

    With the link on, the edited side drives the other (aspect kept,
    clamped to canvas limits): type W on a square canvas and H follows —
    3000 lands 3000×3000.
    """
    from app.canvas import CUSTOM_LABEL, MAX_DIM, MIN_DIM

    if bool(getattr(win, "_canvas_link", False)) and edited in ("w", "h"):
        try:
            ratio = max(1e-6, float(getattr(win, "_canvas_link_ratio", 1.0) or 1.0))
            if edited == "w":
                w = max(MIN_DIM, min(MAX_DIM, int(win.spn_canvas_w.value())))
                h = max(MIN_DIM, min(MAX_DIM, int(round(w / ratio))))
                win.spn_canvas_h.blockSignals(True)
                try:
                    win.spn_canvas_h.setValue(h)
                finally:
                    win.spn_canvas_h.blockSignals(False)
            else:
                h = max(MIN_DIM, min(MAX_DIM, int(win.spn_canvas_h.value())))
                w = max(MIN_DIM, min(MAX_DIM, int(round(h * ratio))))
                win.spn_canvas_w.blockSignals(True)
                try:
                    win.spn_canvas_w.setValue(w)
                finally:
                    win.spn_canvas_w.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
    try:
        if win.cmb_ratio.currentText() != CUSTOM_LABEL:
            win.cmb_ratio.blockSignals(True)
            win.cmb_ratio.setCurrentText(CUSTOM_LABEL)
            win.cmb_ratio.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass
    sync_docdims(win)
    win._schedule_refresh()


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
    ("glow_threshold",) + _spin("spn_glowthr"),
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
    ("border",) + _spin("spn_border"),
    ("border_color", _border_color_get, _border_color_set),
    ("letterbox",) + _spin("spn_letterbox"),
    ("glitch_chroma",) + _slider("sld_chroma"),
    ("glitch_slice_bands",) + _spin("spn_slice"),
    ("glitch_slice_seed",) + _spin("spn_slice_seed"),
    ("pixelsort",) + _spin("spn_pixelsort"),
    ("pixelsort_seed",) + _spin("spn_pixelsort_seed"),
    ("wave",) + _spin("spn_wave"),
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


def sync_docdims(win) -> None:
    try:
        from app.canvas import output_budget_note, output_megapixels
        from app.ui.widgets import set_warning

        w, h = doc_dims(win)
        label = win.cmb_ratio.currentText()
        note = output_budget_note(w, h)
        text = f"{w}×{h} · {label}"
        tip = f"{w}×{h} px · {label}"
        if note:
            text = f"{w}×{h} · {label} · ⚠ {output_megapixels(w, h):g} MP"
            tip = f"{w}×{h} px · {label}\n{note}"
        win.lbl_docdims.setText(text)
        win.lbl_docdims.setToolTip(tip)
        set_warning(win.lbl_docdims, bool(note))
        try:
            win.lbl_video_size.setText(f"{w}×{h}")
            win.lbl_video_size.setToolTip(f"{w}×{h} px (canvas)")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def current_adjust(win):
    from app.adjust import Adjust

    return Adjust(
        brightness=win.sld_bri.value() / 100.0,
        contrast=win.sld_con.value() / 100.0,
        saturation=win.sld_sat.value() / 100.0,
        midtones=getattr(win, "sld_mid", win.sld_bri).value() / 100.0
        if hasattr(win, "sld_mid") else 1.0,
        highlights=float(getattr(win, "sld_high", None).value())
        if hasattr(win, "sld_high") else 0.0,
    )


def _kinds() -> dict:
    from app.presets import FIELDS

    return {f.name: f.kind for f in FIELDS}


def _coerce_kind(kind: str, value, field: str = ""):
    if value is None and field == "screen_angle":
        return None  # screen_angle None = native (only None-able field)
    if kind == "int":
        return int(value)
    if kind == "float":
        return float(value)
    if kind == "str":
        return str(value)
    if kind == "bool":
        return bool(value)
    return value


def build_params_dict(win) -> dict:
    """Raw widget values as plain data (Qt stays here, no norms applied)."""
    from app.palettes import palette_names
    from app.ui import mod_controller as _mc

    data: dict = {}
    for field, get, _set in BINDINGS:
        data[field] = get(win)
    data["mod"] = _mc.read_mod(win)
    base = win._palette_base if win._palette_base in palette_names() else "SLIME"
    data.update({
        "name": win.cmb_preset.currentText(),
        "palette": base,
        "focus_x": float(win.crop_fx),
        "focus_y": float(win.crop_fy),
        "crop_zoom": float(win.crop_zoom),
        "custom_palette": [list(c) for c in win.custom_colors] or None,
        "vector_export": bool(win._vector_export),
        "vector_cell": int(win._vector_cell),
        "vector_black": bool(getattr(win, "_vector_black", False)),
        "gif_export": bool(win._gif_export),
        "gif_size": int(gif_anim_size(win)),
        "export_size": int(doc_size(win)),
        "export_format": str(win._export_format),
        "export_quality": int(win._export_quality),
        "duotone_dark": win.duotone_dark,
        "duotone_light": win.duotone_light,
        "gradient_stops": [list(s) for s in (getattr(win, "gradient_stops", None) or [])],
        "glitch_slice_max": 24,
        "fx_stack": getattr(win, "fx_stack_data", None),
        "motif": read_motif(win),
        "ascii": read_ascii(win),
        "stencil": read_stencil(win),
        "riso": read_riso(win),
        "warp": read_warp(win),
    })
    return data


def build_params_from_dict(data: dict):
    """Preset from plain data. Pure (no Qt): norms + coercion + assembly.

    `build_params` collects the widgets into a dict and delegates here,
    so this is the single assembly tested without a window.
    """
    from app.fx_stack import normalize_stack
    from app.presets import Preset

    kinds = _kinds()
    norms = _norms()
    kwargs: dict = {}
    for field, _get, _set in BINDINGS:
        if field not in data:
            continue
        v = data[field]
        if field in norms:
            v = norms[field](v)
        kwargs[field] = _coerce_kind(kinds[field], v, field)
    return Preset(
        name=data.get("name", ""),
        palette=data.get("palette", "SLIME"),
        focus_x=float(data.get("focus_x", 50.0)),
        focus_y=float(data.get("focus_y", 50.0)),
        crop_zoom=float(data.get("crop_zoom", 1.0)),
        custom_palette=data.get("custom_palette"),
        vector_export=bool(data.get("vector_export", False)),
        vector_cell=int(data.get("vector_cell", 8)),
        vector_black=bool(data.get("vector_black", False)),
        gif_export=bool(data.get("gif_export", False)),
        gif_size=int(data.get("gif_size", 1200)),
        export_size=data.get("export_size"),
        export_format=str(data.get("export_format", "png")),
        export_quality=int(data.get("export_quality", 90)),
        duotone_dark=data.get("duotone_dark", ""),
        duotone_light=data.get("duotone_light", ""),
        gradient_stops=data.get("gradient_stops"),
        glitch_slice_max=int(data.get("glitch_slice_max", 24)),
        fx_stack=normalize_stack(data.get("fx_stack")),
        motif=data.get("motif"),
        ascii=data.get("ascii"),
        stencil=data.get("stencil"),
        riso=data.get("riso"),
        warp=data.get("warp"),
        mod=data.get("mod"),
        **kwargs,
    )


def build_params(win):
    """Preset from widgets. Single source (the UI is the editor)."""
    p = build_params_from_dict(build_params_dict(win))
    p.bg_image = getattr(win, "bg_img", None)
    p.bg_image_id = int(getattr(win, "bg_seq", 0) or 0)
    return p


def apply_preset(win, name: str) -> None:
    from app.presets import load_preset

    try:
        p = load_preset(name)
    except Exception:
        return
    apply_preset_obj(win, p, name=name)


def apply_preset_obj(win, p, name: str | None = None) -> None:
    """Apply a Preset object to the widgets (recipe undo / .trakk).

    Same as `apply_preset` but without loading by name. The combo only
    changes if the name exists in the list (with blocked signals:
    no reload retrigger); otherwise the recipe still applies.
    """
    from app.canvas import doc_dimensions
    from app.palette_library import palette_colors

    cw, ch = doc_dimensions(p.ratio, p.export_size,
                            int(getattr(p, "canvas_w", 0) or 0),
                            int(getattr(p, "canvas_h", 0) or 0))
    p.canvas_w, p.canvas_h = int(cw), int(ch)
    for field, _get, set in BINDINGS:
        if field == "method":
            continue  # alias-aware loader below maps + notes renames
        set(win, getattr(p, field))
    from app.ui.panels.document import set_method_combo

    set_method_combo(win, getattr(p, "method", "bayer4"))
    # Explicit recipe load: the manual serpentine touch belonged to the
    # previous recipe (E2 reviewer note). The preset above applied its own
    # serpentine value, so clear the flag and let later method steps
    # re-default from SERP_DEFAULT_ON again.
    win._serp_touched = False
    # Crop vars (no direct widget).
    win.crop_fx = float(p.focus_x)
    win.crop_fy = float(p.focus_y)
    win.crop_zoom = float(p.crop_zoom)
    win._sync_crop_label()
    # The palette in use is the custom strip: from the preset, or the built-in base.
    # SOURCE has no swatches: keeps the current strip as editable.
    win._palette_base = p.palette
    if p.palette == "SOURCE":
        win._palette_dirty = False
    else:
        base_colors = palette_colors(p.palette)
        win._set_custom_colors(
            [tuple(c) for c in (p.custom_palette or [])] or base_colors,
            dirty=False,
        )
        win._palette_dirty = False
    win.refresh_palette_list()
    # FX stack (v1.2): None = legacy -> default; sync list + ADD.
    from app.ui import fx_stack_controller as _fx

    _fx.set_stack(win, getattr(p, "fx_stack", None))
    # Motif (v1.3): panel config; None = default.
    write_motif(win, getattr(p, "motif", None))
    write_ascii(win, getattr(p, "ascii", None))
    write_stencil(win, getattr(p, "stencil", None))
    write_riso(win, getattr(p, "riso", None))
    write_warp(win, getattr(p, "warp", None))
    # Outputs: the preset is the recipe; dialogs apply it per operation.
    win._vector_export = bool(p.vector_export)
    win._vector_cell = int(p.vector_cell)
    win._vector_black = bool(getattr(p, "vector_black", False))
    win._gif_export = bool(p.gif_export)
    win._gif_frames = int(p.gif_frames)
    win._gif_mode = str(p.gif_mode)
    win._gif_fps = int(getattr(p, "gif_fps", 8))
    win._gif_size = int(getattr(p, "gif_size", 1200))
    win._gif_pingpong = bool(getattr(p, "gif_pingpong", False))
    win._export_size = int(p.export_size)
    win._export_format = str(p.export_format)
    win._export_quality = int(p.export_quality)
    # Single doc: CANVAS W/H (setters block signals: no flips).
    sync_docdims(win)
    # Grade + remaining labels.
    win.duotone_dark = str(p.duotone_dark or "")
    win.duotone_light = str(p.duotone_light or "")
    win._sync_duo_label()
    try:
        win.gradient_stops = [list(s) for s in (getattr(p, "gradient_stops", None) or [])]
    except (TypeError, ValueError):
        win.gradient_stops = []
    win._sync_gradient_label()
    win.border_color = str(p.border_color or "#000000")
    win.lbl_border.setText(win.border_color)
    sync_anim_ui(win)
    win._sync_duration_ui()
    sync_method_widgets(win)  # setters block signals: refresh ED/CMYK gating
    if name is not None:
        if win.cmb_preset.findText(name) < 0:
            win.refresh_presets()
        if win.cmb_preset.findText(name) >= 0:
            win.cmb_preset.blockSignals(True)
            win.cmb_preset.setCurrentText(name)
            win.cmb_preset.blockSignals(False)
    from app.ui import mod_controller as _mc

    _mc.apply_mod(win, getattr(p, "mod", None))
    win.refresh()
    # Alias rename note last: refresh() rewrites the status line, so an old
    # recipe naming shiaufan/sierra reports e.g. "sierra is now sierralite".
    from app.dither import alias_note, canonical

    raw_method = str(getattr(p, "method", ""))
    note = (getattr(p, "_alias_note", "")
            or alias_note(raw_method, canonical(raw_method)) or "")
    if note:
        try:
            win._status(str(note))
        except Exception:  # noqa: BLE001
            pass


def refresh_presets(win) -> None:
    from app.presets import list_presets

    win.cmb_preset.blockSignals(True)
    win.cmb_preset.clear()
    win.cmb_preset.addItems(list_presets())
    win.cmb_preset.blockSignals(False)


def on_preset_changed(win, name: str) -> None:
    if name:
        win._apply_preset(name)


def save_current_preset(win) -> None:
    from PySide6.QtWidgets import QInputDialog, QMessageBox

    from app.presets import save_preset

    name, ok = QInputDialog.getText(win, "Save preset", "Name:")
    if not ok or not name.strip():
        return
    try:
        p = win.current_params()
        p.name = name.strip()
        save_preset(p)
        win.refresh_presets()
        win.cmb_preset.setCurrentText(name.strip())
        win._status(f"Preset saved: {name.strip()}")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not save:\n{e}")


def share_export(win) -> None:
    import json
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog, QMessageBox

    path, _ = QFileDialog.getSaveFileName(win, "Export preset", "my_preset.json", "JSON (*.json)")
    if not path:
        return
    try:
        p = win.current_params()
        p.name = Path(path).stem
        Path(path).write_text(json.dumps(p.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        win._status(f"Preset exported: {Path(path).name}")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not export:\n{e}")


def share_import(win) -> None:
    import json
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from app.presets import Preset, preset_from_metadata, save_preset

    path, _ = QFileDialog.getOpenFileName(win, "Import preset", "", "JSON (*.json)")
    if not path:
        return
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("params"), dict):
            p = preset_from_metadata(raw, Path(path).stem.replace("_metadata", ""))
        else:
            p = Preset.from_dict(raw)
        save_preset(p)
        win.refresh_presets()
        win._apply_preset(p.name)
        win._status(f"Preset imported: {p.name}")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Invalid preset:\n{e}")


def share_pack_export(win) -> None:
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from app.pack import export_pack
    from app.presets import list_presets

    path, _ = QFileDialog.getSaveFileName(win, "Export pack", "trakkart_pack.zip",
                                          "Pack (*.zip)")
    if not path:
        return
    try:
        from app.paths import get_palettes_dir, get_presets_dir

        names = list_presets()
        out = export_pack(names, get_presets_dir(), get_palettes_dir(), path)
        win._status(f"Pack exported: {out.name} ({len(names)} presets)")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not export pack:\n{e}")


def share_pack_import(win) -> None:
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from app.pack import import_pack

    path, _ = QFileDialog.getOpenFileName(win, "Import pack", "", "Pack (*.zip)")
    if not path:
        return
    try:
        from app.paths import get_palettes_dir, get_presets_dir

        rep = import_pack(path, get_presets_dir(), get_palettes_dir())
        win.refresh_presets()
        n = len(rep["presets_imported"]) + len(rep["palettes_imported"])
        s = len(rep["presets_skipped"]) + len(rep["palettes_skipped"])
        win._status(f"Pack imported: {n} new, {s} skipped (already have them)")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Invalid pack:\n{e}")


def import_metadata(win, path=None) -> bool:
    """Load an export _metadata.json: apply values + sibling image if present.

    Returns True when a preset was applied. Used by File > Import metadata
    and by drag&drop of *_metadata.json.
    """
    import json
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from app.presets import preset_from_metadata, save_preset

    if path is None:
        picked, _ = QFileDialog.getOpenFileName(
            win, "Import metadata", "", "Metadata JSON (*_metadata.json *.json)")
        if not picked:
            return False
        path = picked
    try:
        meta_path = Path(str(path))
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
        base = meta_path.stem
        if base.endswith("_metadata"):
            base = base[: -len("_metadata")]
        p = preset_from_metadata(raw, base)
        save_preset(p)
        win.refresh_presets()
        win._apply_preset(p.name)
        # Sibling still: <base>.png/.jpg/.webp next to the metadata.
        loaded_image = False
        try:
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                cand = meta_path.parent / f"{base}{ext}"
                if cand.is_file():
                    win._load_path(cand)
                    loaded_image = True
                    break
        except Exception:  # noqa: BLE001
            pass
        win._status(f"Metadata imported: {p.name}"
                    + ("" if loaded_image else " (values only, image not found)"))
        return True
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Invalid metadata:\n{e}")
        return False
