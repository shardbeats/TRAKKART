"""R2 Task 1 pins: one canvas helper + pure build (RED antes de unificar).

Sin QApplication: fakes livianos en lugar de MainWindow (puerta rapida,
sin Qt real). Si alguno falla, ajustar al comportamiento real verificado,
no al deseado.
"""


# ------------------------------------------------------------------
# Fakes (sin Qt): solo la superficie que tocan el helper y el build.
# ------------------------------------------------------------------
class _StubSpin:
    def __init__(self, win, key):
        self._win = win
        self._key = key

    def value(self):
        return self._win._vals[self._key]

    def setValue(self, v):
        self._win._vals[self._key] = v
        self._win.calls.append(("setValue", self._key, v))

    def blockSignals(self, _b):
        return True


class _StubCombo:
    def __init__(self, win, key):
        self._win = win
        self._key = key

    def currentText(self):
        return self._win._vals[self._key]

    def setCurrentText(self, t):
        self._win._vals[self._key] = t
        self._win.calls.append(("setCurrentText", self._key, t))

    def blockSignals(self, _b):
        return True

    def findText(self, t):
        return 0 if t == self._win._vals[self._key] else -1


class _StubCheck:
    def __init__(self, win, key):
        self._win = win
        self._key = key

    def isChecked(self):
        return bool(self._win._vals[self._key])

    def setChecked(self, b):
        self._win._vals[self._key] = bool(b)
        self._win.calls.append(("setChecked", self._key, bool(b)))

    def blockSignals(self, _b):
        return True


class _StubSlider:
    def __init__(self, win, key):
        self._win = win
        self._key = key

    def value(self):
        return self._win._vals[self._key]

    def setValue(self, v):
        self._win._vals[self._key] = v

    def blockSignals(self, _b):
        return True


class _StubText:
    def __init__(self, win, key):
        self._win = win
        self._key = key

    def text(self):
        return self._win._vals[self._key]

    def setText(self, t):
        self._win._vals[self._key] = t

    def blockSignals(self, _b):
        return True


class _CanvasWin:
    """Fake para los one-clicks: spins + ratio + link + hooks de MainWindow."""

    def __init__(self):
        self.calls = []
        self._vals = {"spn_canvas_w": 3000, "spn_canvas_h": 3000,
                      "cmb_ratio": "1:1", "btn_canvas_link": False,
                      "spn_duration": 0.0}
        self.spn_canvas_w = _StubSpin(self, "spn_canvas_w")
        self.spn_canvas_h = _StubSpin(self, "spn_canvas_h")
        self.cmb_ratio = _StubCombo(self, "cmb_ratio")
        self.btn_canvas_link = _StubCheck(self, "btn_canvas_link")
        self.spn_duration = _StubSpin(self, "spn_duration")

    def _on_canvas_wh_changed(self, _edited=None):
        # Como el path real: tocar W/H salta Ratio a Custom.
        self._vals["cmb_ratio"] = "Custom"
        self.calls.append(("_on_canvas_wh_changed",))

    def _sync_docdims(self):
        self.calls.append(("_sync_docdims",))

    def _schedule_refresh(self):
        self.calls.append(("_schedule_refresh",))


class _ParamsWin:
    """Fake para build_params: un stub por widget leido en BINDINGS/extras."""

    _SPINS = ("spn_pixel", "spn_pal_depth", "spn_canvas_w", "spn_canvas_h",
              "spn_sharp", "spn_denoise", "spn_warp_seed", "spn_goo_blobs",
              "spn_goo_seed", "spn_caustic_seed", "spn_liquid_speed",
              "spn_grain_seed", "spn_scan", "spn_poster", "spn_halftone",
              "spn_dust_seed", "spn_border", "spn_letterbox", "spn_slice",
              "spn_slice_seed", "spn_pixelsort", "spn_pixelsort_seed",
              "spn_wave", "spn_wave_seed", "spn_mosh_seed", "spn_grille",
              "spn_postsharp", "spn_lpi",
              "spn_drift_seed", "spn_dissolve_seed", "spn_paste_seed",
              "spn_pal_seed", "spn_chaos_seed", "spn_glowrad",
              "spn_glowthr", "spn_drift", "spn_motif_0", "spn_motif_1",
              "spn_motif_2", "spn_motif_3")
    _SLIDERS = ("sld_thr", "sld_bri", "sld_con", "sld_sat", "sld_mid",
                "sld_high", "sld_blur", "sld_hue", "sld_smooth", "sld_warp",
                "sld_warp_scale", "sld_warp_rise", "sld_warp_drift",
                "sld_warp_twist", "sld_goo", "sld_goo_thresh", "sld_caustic",
                "sld_caustic_scale", "sld_glow", "sld_grain", "sld_grain_shadows",
                "sld_detail", "sld_vig",
                "sld_motion", "sld_duo_mid", "sld_split", "sld_fade",
                "sld_dust", "sld_chroma", "sld_mosh", "sld_mosh_size",
                "sld_jpeg", "sld_postblur", "sld_drift", "sld_drift_speed",
                "sld_drift_position", "sld_dissolve_amount",
                "sld_dissolve_wind_x", "sld_dissolve_wind_y",
                "sld_dissolve_dotsize", "sld_dissolve_travel",
                "sld_dissolve_tint", "sld_dissolve_trail",
                "sld_dissolve_speed", "sld_dissolve_hold", "sld_paste_op",
                "sld_liquid_hold",
                "sld_ascii_gamma", "sld_ascii_dither")
    _COMBOS = ("cmb_method", "cmb_rosette", "cmb_liquid_flow", "cmb_ratio",
               "cmb_crop", "cmb_halftone", "cmb_mosh_mode", "cmb_drift",
               "cmb_dissolve_mode", "cmb_dissolve_stagger", "cmb_dissolve_ease",
               "cmb_dissolve_path", "cmb_dissolve_match",
               "cmb_dissolve_dot_shape", "cmb_paste", "cmb_paste_blend",
               "cmb_video_frames", "cmb_video_fps", "cmb_video_mode",
               "cmb_preset", "cmb_ascii_preset", "cmb_ascii_color",
               "cmb_motif_0", "cmb_motif_1", "cmb_motif_2", "cmb_motif_3")
    _CHECKS = ("chk_serpentine", "chk_linear", "chk_warp_random",
               "chk_goo_random", "chk_caustic_random", "chk_video_pingpong",
               "chk_morph_loop", "chk_dissolve_shade", "chk_ascii_invert")
    _DSPINS = ("spn_duration",)
    _TEXTS = ("txt_ascii_custom", "txt_ascii_ink", "txt_ascii_bg")

    def __init__(self):
        self.calls = []
        self._vals = {}
        for name in self._SPINS:
            w = _StubSpin(self, name)
            setattr(self, name, w)
            self._vals[name] = 0
        for name in self._SLIDERS:
            setattr(self, name, _StubSlider(self, name))
            self._vals[name] = 0
        for name in self._COMBOS:
            setattr(self, name, _StubCombo(self, name))
            self._vals[name] = ""
        for name in self._CHECKS:
            setattr(self, name, _StubCheck(self, name))
            self._vals[name] = False
        for name in self._DSPINS:
            setattr(self, name, _StubSpin(self, name))
            self._vals[name] = 0.0
        for name in self._TEXTS:
            setattr(self, name, _StubText(self, name))
            self._vals[name] = ""
        # Valores no-default para que la igualdad sea significativa.
        self._vals.update({
            "cmb_method": "bayer4", "cmb_preset": "pin",
            "cmb_rosette": "standard", "cmb_ratio": "1:1",
            "cmb_crop": "cover", "cmb_liquid_flow": "sine",
            "cmb_halftone": "dots", "cmb_mosh_mode": "blocks",
            "cmb_drift": "off", "cmb_dissolve_mode": "wind",
            "cmb_dissolve_stagger": "off", "cmb_dissolve_ease": "sine",
            "cmb_dissolve_path": "pour", "cmb_dissolve_match": "smooth",
            "cmb_dissolve_dot_shape": "square", "cmb_paste": "off",
            "cmb_paste_blend": "overlay", "cmb_video_frames": "6",
            "cmb_video_fps": "8", "cmb_video_mode": "both",
            "cmb_ascii_preset": "Classic", "cmb_ascii_color": "white",
            "spn_pixel": 3, "sld_thr": 200, "sld_bri": 150,
            "sld_con": 110, "sld_sat": 90, "sld_mid": 100,
            "sld_high": 5, "spn_pal_depth": 0,
            "spn_canvas_w": 1080, "spn_canvas_h": 1080,
            "spn_scan": 4, "spn_poster": 3, "spn_halftone": 5,
            "spn_slice": 4, "spn_grille": 2, "sld_glow": 0,
            "spn_duration": 5.0, "sld_dissolve_amount": 100,
            "sld_dissolve_hold": 10, "spn_ascii_cols": 0,
            "cmb_motif_0": "dot", "cmb_motif_1": "line",
            "cmb_motif_2": "ring", "cmb_motif_3": "square",
            "spn_motif_0": 8, "spn_motif_1": 6,
            "spn_motif_2": 4, "spn_motif_3": 5,
        })
        # Extras de Preset fuera de BINDINGS (atributos planos, sin Qt).
        self._palette_base = "SLIME"
        self.crop_fx = 50.0
        self.crop_fy = 50.0
        self.crop_zoom = 1.0
        self.custom_colors = [(10, 20, 30), (200, 100, 50)]
        self._vector_export = False
        self._vector_cell = 8
        self._vector_black = False
        self._gif_export = False
        self._export_format = "png"
        self._export_quality = 90
        self.duotone_dark = ""
        self.duotone_light = ""
        self.gradient_stops = []
        self.fx_stack_data = None
        self.brand_color = ""
        self.border_color = "#000000"
        self.spn_ascii_cols = _StubSpin(self, "spn_ascii_cols")


def test_social_bandcamp_share_helper(monkeypatch):
    import app.ui.panels.document as doc

    calls = []
    real = doc._apply_canvas_preset

    def _spy(win, w, h, ratio):
        calls.append((w, h, ratio))
        return real(win, w, h, ratio)

    monkeypatch.setattr(doc, "_apply_canvas_preset", _spy)
    for fn, w, h in ((doc._apply_social_square_canvas, 1080, 1080),
                     (doc._apply_bandcamp_canvas, 1400, 1400)):
        calls.clear()
        win = _CanvasWin()
        fn(win)
        assert calls == [(w, h, "1:1")]
        assert (win.spn_canvas_w.value(), win.spn_canvas_h.value()) == (w, h)
        assert win.cmb_ratio.currentText() == "1:1"


def test_spotify_sp404_share_helper(monkeypatch):
    from app.canvas import CUSTOM_LABEL
    import app.ui.panels.document as doc

    calls = []
    real = doc._apply_canvas_preset

    def _spy(win, w, h, ratio):
        calls.append((w, h, ratio))
        return real(win, w, h, ratio)

    monkeypatch.setattr(doc, "_apply_canvas_preset", _spy)
    win = _CanvasWin()
    doc._apply_spotify_canvas(win)
    assert calls == [(576, 1024, "9:16")]
    assert (win.spn_canvas_w.value(), win.spn_canvas_h.value()) == (576, 1024)
    assert win.cmb_ratio.currentText() == "9:16"
    assert win.spn_duration.value() == 5.0  # sacred Length intacto

    calls.clear()
    win = _CanvasWin()
    doc._apply_sp404_canvas(win)
    assert calls == [(128, 64, CUSTOM_LABEL)]
    assert (win.spn_canvas_w.value(), win.spn_canvas_h.value()) == (128, 64)
    assert win.cmb_ratio.currentText() == CUSTOM_LABEL


def test_pure_build_matches_widgets():
    from app.ui import params_controller as par

    win = _ParamsWin()
    p1 = par.build_params(win)
    raw = par.build_params_dict(win)
    # Dict plano: sin widgets ni Qt dentro.
    for v in raw.values():
        assert not isinstance(v, (_StubSpin, _StubCombo, _StubCheck,
                                  _StubSlider, _StubText))
    p2 = par.build_params_from_dict(raw)
    assert p2.to_dict() == p1.to_dict()
    assert (p2.canvas_w, p2.canvas_h) == (1080, 1080)
    assert p2.export_size == 1080
    # El puro aplica las mismas normas que el build desde widgets.
    raw2 = dict(raw)
    raw2["scanlines"] = 1
    assert par.build_params_from_dict(raw2).scanlines == 2
