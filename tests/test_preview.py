from PySide6.QtCore import QSize


from PySide6.QtGui import QPixmap


from app.ui.preview_canvas import PreviewCanvas


from PIL import Image


from app.presets import Preset


"""Preview pins (canvas, perf, unified, canvases). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_preview_canvas.py: Preview canvas: fit, real 100%, pan/clamp and layout safety. ----


def test_fit_uses_viewport_and_centers(qt_app):
    view = PreviewCanvas()
    view.resize(800, 600)
    view.setPixmap(QPixmap(400, 300))
    view.fit()
    rect = view.target_rect()
    assert rect.width() <= 800 and rect.height() <= 600
    assert rect.width() >= 750 and rect.height() >= 560  # fills the canvas
    assert abs(rect.center().x() - 400) < 1
    assert abs(rect.center().y() - 300) < 1
    assert view.zoom_text() == "Fit"


def test_actual_size_is_real_100_percent_and_pan_clamps(qt_app):
    view = PreviewCanvas()
    view.resize(400, 300)
    view.setPixmap(QPixmap(1000, 800))
    view.actual_size()
    assert view.zoom_text() == "100%"
    rect = view.target_rect()
    assert (round(rect.width()), round(rect.height())) == (1000, 800)
    view.pan_by(-10000, -10000)
    rect = view.target_rect()
    assert abs(rect.left() - (400 - 1000)) < 1  # right edge flush
    view.pan_by(10000, 10000)
    rect = view.target_rect()
    assert abs(rect.left()) < 1


def test_zoom_is_manual_and_clamped(qt_app):
    view = PreviewCanvas()
    view.resize(400, 300)
    view.setPixmap(QPixmap(200, 200))
    view.actual_size()
    view.zoom_step(2.0)
    assert view.zoom_text() == "200%"
    view.zoom_step(100.0)
    assert view.zoom_text() == "800%"
    view.fit()
    assert view.is_fit() is True


def test_big_pixmap_never_drives_minimum_size(qt_app):
    view = PreviewCanvas()
    view.setPixmap(QPixmap(3000, 3000))
    assert view.minimumSizeHint() == QSize(200, 200)


def test_empty_canvas_paints_placeholder(qt_app):
    view = PreviewCanvas()
    view.resize(300, 200)
    view.setText("NO IMAGE")
    view.grab()  # super().paintEvent placeholder path, no crash
    assert view.pixmap().isNull()


def test_wipe_drag_emits_percent(qt_app):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    view = PreviewCanvas()
    view.resize(400, 400)
    view.setPixmap(QPixmap(400, 400))
    view.fit()
    view.set_wipe_mode(True)
    got: list[int] = []
    view.wipeDragged.connect(got.append)

    def ev(kind, x, buttons=Qt.LeftButton):
        return QMouseEvent(kind, QPointF(x, 200), Qt.LeftButton, buttons,
                           Qt.KeyboardModifier.NoModifier)

    view.mousePressEvent(ev(QMouseEvent.Type.MouseButtonPress, 100))
    view.mouseMoveEvent(ev(QMouseEvent.Type.MouseMove, 300))
    view.mouseReleaseEvent(ev(QMouseEvent.Type.MouseButtonRelease, 300,
                              Qt.MouseButton.NoButton))
    assert got
    assert 20 <= got[0] <= 28  # left quarter of the fitted image
    assert 72 <= got[-1] <= 80


def test_preview_max_side_tracks_viewport(qt_app):
    from types import SimpleNamespace

    from app.ui.preview_controller import preview_max_side

    view = PreviewCanvas()
    view.resize(1000, 700)
    dpr = max(1.0, float(view.devicePixelRatioF()))
    win = SimpleNamespace(lbl_res=view)
    assert preview_max_side(win) == max(640, min(1600, int(1000 * dpr)))
    view.resize(200, 200)
    assert preview_max_side(win) == 640


def test_document_target_only_when_full_has_detail(qt_app):
    from types import SimpleNamespace

    from PIL import Image

    from app.presets import Preset
    from app.ui.preview_controller import document_target

    p = Preset(name="x", ratio="9:16", canvas_w=1688, canvas_h=3000,
               export_size=3000)
    assert document_target(SimpleNamespace(src=Image.new("RGB", (4000, 3000))),
                           p) == (1688, 3000)
    assert document_target(SimpleNamespace(src=Image.new("RGB", (900, 1200))),
                           p) is None
    wide = Preset(name="x", ratio="custom", canvas_w=1920, canvas_h=800,
                  export_size=1920)
    assert document_target(SimpleNamespace(src=Image.new("RGB", (1080, 1920))),
                           wide) is None


def test_split_is_byte_identical():
    from PIL import Image
    from app.pipeline import RenderSpec, apply_stack, render_base, render_spec
    spec = RenderSpec(method="floyd", palette_name="SLIME")
    img = Image.new("RGB", (64, 48), (120, 40, 200))
    assert list(render_spec(img, spec).get_flattened_data()) == list(apply_stack(render_base(img, spec), spec).get_flattened_data())


def test_stage_cache_reuses_base_on_stack_only_change(monkeypatch):
    from PIL import Image
    from app import pipeline as _pl
    from app.presets import Preset
    from app.services import render_service as _rs
    calls = {"n": 0}
    orig = _pl.apply_method

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(_pl, "apply_method", counting)
    _rs.clear_stage_cache()
    _rs._DOWNSCALE_CACHE.clear()
    img = Image.new("RGB", (96, 64), (120, 40, 200))
    p1 = Preset(name="t", method="floyd", grain=0.0)
    p2 = Preset(name="t", method="floyd", grain=30.0,
                fx_stack=[{"id": "vignette", "enabled": True},
                          {"id": "grain", "enabled": True}])
    a = _rs.render_preview_small(img, p1)
    b = _rs.render_preview_small(img, p2)
    assert calls["n"] == 1  # la base se calculó una vez
    assert list(a.get_flattened_data()) != list(b.get_flattened_data())  # el stack sí se aplicó
    # byte-identical con el render directo (sin caché)
    small, f = _rs.downscale_for_preview(img)
    from app.render_params import preset_to_render_kwargs
    kw = preset_to_render_kwargs(p2)
    _rs.compensate_preview_params(kw, f)
    assert list(b.get_flattened_data()) == list(_pl.render(small, **kw).get_flattened_data())


def test_stage_cache_busts_on_method_change(monkeypatch):
    from PIL import Image
    from app import pipeline as _pl
    from app.presets import Preset
    from app.services import render_service as _rs
    calls = {"n": 0}
    orig = _pl.apply_method

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(_pl, "apply_method", counting)
    _rs.clear_stage_cache()
    _rs._DOWNSCALE_CACHE.clear()
    img = Image.new("RGB", (96, 64), (120, 40, 200))
    _rs.render_preview_small(img, Preset(name="t", method="floyd"))
    _rs.render_preview_small(img, Preset(name="t", method="bayer4"))
    assert calls["n"] == 2
    assert len(_rs._STAGE_CACHE) <= 2


def test_stage_cache_busts_on_grain_shadows_change(monkeypatch):
    # Tone off: grain is stack-only, base reused. Tone on: grain feeds the
    # pre-dither block, so grain/grain_shadows join the key (no stale base).
    from PIL import Image
    from app import pipeline as _pl
    from app.presets import Preset
    from app.services import render_service as _rs
    calls = {"n": 0}
    orig = _pl.apply_method

    def counting(*a, **k):
        calls["n"] += 1
        return orig(*a, **k)

    monkeypatch.setattr(_pl, "apply_method", counting)
    _rs.clear_stage_cache()
    _rs._DOWNSCALE_CACHE.clear()
    img = Image.new("RGB", (96, 64), (120, 40, 200))
    _rs.render_preview_small(img, Preset(name="t", method="floyd", grain=30.0))
    _rs.render_preview_small(img, Preset(name="t", method="floyd",
                                         grain=30.0, grain_shadows=1.0))
    assert calls["n"] == 2  # tone change busts
    _rs.render_preview_small(img, Preset(name="t", method="floyd",
                                         grain=40.0, grain_shadows=1.0))
    assert calls["n"] == 3


def test_downscale_cache_hits_and_matches():
    from PIL import Image
    from app.services import render_service as _rs
    src = Image.new("RGB", (1920, 1080), (90, 40, 140))
    _rs._DOWNSCALE_CACHE.clear()
    a, fa = _rs.downscale_for_preview(src, 640)
    b, fb = _rs.downscale_for_preview(src.copy(), 640)  # copia: otro objeto, mismo contenido
    assert a is b and fa == fb  # hit por contenido, no por identidad
    ref = src.resize((640, 360), Image.BICUBIC)
    assert list(a.get_flattened_data()) == list(ref.get_flattened_data())


def test_downscale_cache_key_distinguishes_recolor():
    from PIL import Image
    from app.services.render_service import _downscale_cache_key as key
    red = Image.new("RGB", (64, 64), (200, 10, 10))
    blue = Image.new("RGB", (64, 64), (10, 10, 200))
    assert key(red, 640) != key(blue, 640)


def test_qimage_cached_hits():
    from PIL import Image
    from app.ui.qt_image import pil_to_qimage_cached as conv
    a = Image.new("RGB", (64, 64), (10, 20, 30))
    assert conv(a) is conv(a.copy())


# ---- from tests/test_preview_unified.py: R3 Task 1 pinnes: preview/anim unificados sin cambiar redondeos. ----


def _preset(**kw):
    base = dict(name="t", ratio="1:1", crop_mode="cover", focus_x=50.0,
                focus_y=50.0, crop_zoom=1.0, canvas_w=0, canvas_h=0)
    base.update(kw)
    return Preset(**base)


def test_contain_matches_pipeline():
    """`full_render_dims` == `to_canvas(...).size` en todos los modos.

    Incluye el caso que rompía la unificación: contain 9:16 con tope de
    documento (el full natural 4000x7111 se recorta a 1688x3000).
    """
    from app.canvas import to_canvas
    from app.services.render_service import full_render_dims

    cases = [
        # (src_w, src_h, ratio, mode, canvas_w, canvas_h, fx, fy, zoom)
        (4000, 3000, "9:16", "contain", 1688, 3000, 50.0, 50.0, 1.0),
        (2000, 2000, "9:16", "contain", 1688, 3000, 50.0, 50.0, 1.0),
        (900, 1200, "9:16", "contain", 1688, 3000, 50.0, 50.0, 1.0),
        (400, 300, "1:1", "contain", 0, 0, 50.0, 50.0, 1.0),
        (300, 400, "16:9", "contain", 0, 0, 50.0, 50.0, 1.0),
        (400, 300, "16:9", "cover", 0, 0, 20.0, 80.0, 1.0),
        (400, 300, "4:3", "cover", 0, 0, 50.0, 50.0, 2.0),
        (400, 300, "3:2", "stretch", 0, 0, 50.0, 50.0, 1.0),
        (400, 300, "9:16", "blur", 0, 0, 50.0, 50.0, 1.0),
        (400, 300, "1:1", "mirror", 0, 0, 50.0, 50.0, 1.0),
        (400, 300, "custom", "contain", 500, 200, 50.0, 50.0, 1.0),
        (400, 300, "custom", "cover", 500, 200, 50.0, 50.0, 1.5),
        (64, 48, "9:16", "contain", 1688, 3000, 50.0, 50.0, 1.0),
    ]
    for sw, sh, ratio, mode, cwv, chv, fx, fy, zoom in cases:
        img = Image.new("RGB", (sw, sh), (10, 20, 30))
        got = full_render_dims(sw, sh, ratio=ratio, crop_mode=mode,
                               focus_x=fx, focus_y=fy, crop_zoom=zoom,
                               canvas_w=cwv, canvas_h=chv)
        ref = to_canvas(img, ratio=ratio, mode=mode, fx=fx, fy=fy,
                        zoom=zoom, canvas_w=cwv, canvas_h=chv).size
        assert got == ref, (sw, sh, ratio, mode, cwv, chv, got, ref)


def test_contain_doc_target_needs_full_detail():
    """Contain 2000x2000 en doc 9:16 1688x3000: el full (1687x3000) no da
    el detalle del doc, así que no hay target (el cálculo sin tope decía
    que sí)."""
    from types import SimpleNamespace

    from app.ui.preview_controller import document_target

    p = _preset(ratio="9:16", crop_mode="contain", canvas_w=1688, canvas_h=3000)
    assert document_target(SimpleNamespace(src=Image.new("RGB", (2000, 2000))), p) is None
    p2 = _preset(ratio="9:16", crop_mode="contain", canvas_w=1688, canvas_h=3000)
    assert document_target(SimpleNamespace(src=Image.new("RGB", (4000, 3000))), p2) == (1688, 3000)


def test_still_anim_same_crop():
    """Mismo preset: still (pipeline) y anim (`_canvas_a`) encuadran igual."""
    from app.anim.frames import _canvas_a
    from app.canvas import to_canvas
    from app.services.render_service import full_render_dims

    src = Image.new("RGB", (320, 240), (10, 20, 30))
    cases = [
        ("16:9", "cover", 0, 0, 20.0, 80.0, 1.0),
        ("9:16", "contain", 0, 0, 50.0, 50.0, 1.0),
        ("1:1", "cover", 0, 0, 50.0, 50.0, 2.0),
        ("4:3", "stretch", 0, 0, 50.0, 50.0, 1.0),
        ("custom", "cover", 500, 200, 50.0, 50.0, 1.5),
    ]
    for ratio, mode, cwv, chv, fx, fy, zoom in cases:
        p = _preset(ratio=ratio, crop_mode=mode, canvas_w=cwv, canvas_h=chv,
                    focus_x=fx, focus_y=fy, crop_zoom=zoom)
        # Valores normalizados del preset (0 = auto -> doc): las tres ramas
        # usan exactamente la misma receta, como en producción.
        pr, pm = p.ratio, str(p.crop_mode)
        pw, ph = int(p.canvas_w or 0), int(p.canvas_h or 0)
        px, py, pz = float(p.focus_x), float(p.focus_y), float(p.crop_zoom)
        anim = _canvas_a(src, p, 640).size  # side >= lado largo: sin reescala
        still = full_render_dims(src.width, src.height, ratio=pr, crop_mode=pm,
                                 focus_x=px, focus_y=py, crop_zoom=pz,
                                 canvas_w=pw, canvas_h=ph)
        ref = to_canvas(src, ratio=pr, mode=pm, fx=px, fy=py,
                        zoom=pz, canvas_w=pw, canvas_h=ph).size
        assert anim == still == ref, (ratio, mode, anim, still, ref)


def test_mp4_exact_unchanged():
    """9:16 a 1080p sigue dando 594x1056; el legacy inexact queda intacto."""
    from app.anim.plan import mp4_dims, mp4_dims_exact

    assert mp4_dims(1688, 3000, "1080p") == (608, 1080)  # legacy inexacto intacto
    assert mp4_dims_exact(1688, 3000, "1080p") == (594, 1056)
    assert mp4_dims_exact(1080, 1920, "1080p") == (594, 1056)
    assert mp4_dims_exact(1688, 3000, "720p") == (396, 704)
    # No 9:16: passthrough byte-idéntico al legacy.
    assert mp4_dims_exact(1920, 1080, "1080p") == mp4_dims(1920, 1080, "1080p")


def test_cache_invalidates_on_recipe_change(monkeypatch):
    """Misma receta = hit; receta o dims distintas = recomputa."""
    from app import pipeline as _pl  # noqa: F401 (calienta el import)
    from app.services import render_service as _rs

    calls = {"n": 0}
    orig = _rs.render_base

    def counting(img, spec):
        calls["n"] += 1
        return orig(img, spec)

    monkeypatch.setattr(_rs, "render_base", counting)
    _rs.clear_preview_caches()
    img = Image.new("RGB", (96, 64), (120, 40, 200))
    p1 = _preset(method="floyd")
    _rs.render_preview_small(img, p1)
    _rs.render_preview_small(img, p1)
    assert calls["n"] == 1  # misma receta: la base se reutiliza
    _rs.render_preview_small(img, _preset(method="bayer4"))
    assert calls["n"] == 2  # receta distinta: invalida
    _rs.render_preview_small(img, _preset(method="bayer4", grain=25.0))
    assert calls["n"] == 2  # solo stack: la base se reutiliza
    _rs.render_preview_small(img, p1, max_side=320)
    assert calls["n"] == 3


def test_cache_keys_are_coherent():
    """Claves por contenido coherentes + topes de la fachada."""
    from app.services import render_service as _rs

    _rs.clear_preview_caches()
    img = Image.new("RGB", (96, 64), (120, 40, 200))
    assert _rs.content_key(img) == _rs.content_key(img.copy())
    assert _rs.content_key(img) != _rs.content_key(Image.new("RGB", (96, 64), (1, 2, 3)))
    assert _rs.content_key(img, 640) != _rs.content_key(img, 320)
    p1 = _preset(method="floyd")
    for i in range(6):
        _rs.render_preview_small(Image.new("RGB", (800, 600), (i * 30 % 256, 40, 200)), p1)
    assert len(_rs._DOWNSCALE_CACHE) <= 4
    assert len(_rs._STAGE_CACHE) <= 2


def test_qimage_and_lut_caches_share_facade():
    """QImage (contenido) y LUT (mapa+dims+motif) bajo la misma fachada."""
    from app import gpu as _gpu
    from app.services import render_service as _rs
    from app.ui.qt_image import pil_to_qimage_cached

    _rs.clear_preview_caches()
    a = Image.new("RGB", (64, 64), (10, 20, 30))
    assert pil_to_qimage_cached(a) is pil_to_qimage_cached(a.copy())
    m1 = _gpu._lut_mask("bayer4", 8, 8, None)
    assert _gpu._lut_mask("bayer4", 8, 8, None) is m1
    assert _gpu._lut_mask("bayer4", 8, 16, None) is not m1
    _rs.clear_preview_caches()
    assert _gpu._lut_mask("bayer4", 8, 8, None) is not m1


# ---- from tests/test_ui_canvases.py: R2 Task 1 pins: one canvas helper + pure build (RED antes de unificar). ----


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
              "spn_goo_seed", "spn_caustic_seed", "spn_morpho_seed", "spn_ink_seed", "spn_liquid_speed",
              "spn_ink_splats", "spn_ink_spread", "spn_ink_pressure",
              "spn_grain_seed", "spn_scan", "spn_poster", "spn_halftone",
              "spn_dust_seed", "spn_letterbox", "spn_slice",
              "spn_slice_seed", "spn_pixelsort_seed",
              "spn_wave_seed", "spn_mosh_seed", "spn_grille",
              "spn_postsharp", "spn_lpi",
              "spn_drift_seed", "spn_dissolve_seed", "spn_paste_seed",
              "spn_pal_seed", "spn_chaos_seed",
              "spn_drift", "spn_motif_0", "spn_motif_1",
              "spn_motif_2", "spn_motif_3")
    _SLIDERS = ("sld_thr", "sld_bri", "sld_con", "sld_sat", "sld_mid",
                "sld_high", "sld_blur", "sld_hue", "sld_smooth", "sld_warp",
                "sld_warp_scale", "sld_warp_rise", "sld_warp_drift",
                "sld_warp_twist", "sld_goo", "sld_goo_thresh", "sld_caustic",
                "sld_caustic_scale", "sld_morpho", "sld_ink", "sld_ink_deform",
                "sld_ink_scale",
                "sld_ink_flow", "sld_ink_swirl", "sld_ink_density",
                "sld_ink_detail", "sld_ink_vorticity", "sld_ink_vel_diss",
                "sld_ink_dye_diss", "sld_ink_dye_gain", "sld_ink_sigma",
                "sld_ink_cfl", "sld_glow", "sld_grain", "sld_grain_shadows",
                "sld_detail", "sld_vig",
                "sld_motion", "sld_mod_step", "sld_color_blend",
                "sld_bg_angle", "sld_bg_scale",
                "sld_duo_mid", "sld_split", "sld_fade",
                "sld_dust", "sld_chroma", "sld_mosh", "sld_mosh_size", "sld_pixelsort",
                "sld_glowrad", "sld_glowthr", "sld_border", "sld_wave",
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
               "cmb_morpho_preset", "cmb_ink_vel_side", "cmb_ink_dye_side",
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
            "cmb_morpho_preset": "coral",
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
            "sld_ink_scale": 130, "sld_ink_flow": 90, "sld_ink_swirl": 110,
            "sld_ink_deform": 70,
            "sld_ink_density": 60, "sld_ink_detail": 30,
            "sld_ink_vorticity": 250, "sld_ink_vel_diss": 10,
            "sld_ink_dye_diss": 25, "sld_ink_dye_gain": 300,
            "sld_ink_sigma": 95, "sld_ink_cfl": 140,
            "spn_ink_splats": 16, "spn_ink_spread": 28, "spn_ink_pressure": 30,
            "cmb_ink_vel_side": "160", "cmb_ink_dye_side": "640",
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


# ---- from Task 5 (hardening): preview/export scale policy pinned. ----


def test_scale_policy_covers_size_sensitive_params():
    import dataclasses

    from app.pipeline import RenderSpec
    from app.services.render_service import NON_SIZE_FIELDS, SCALE_POLICY

    fields = {f.name for f in dataclasses.fields(RenderSpec)}
    assert (set(SCALE_POLICY) | NON_SIZE_FIELDS) == fields
    assert not (set(SCALE_POLICY) & NON_SIZE_FIELDS)
    assert set(SCALE_POLICY.values()) <= {"scaled", "fixed"}


def test_scale_policy_matches_runtime_behaviour():
    from app.services.render_service import (RADIUS_KEYS, SCALE_POLICY,
                                             compensate_preview_params)
    kw = {k: 10 for k in SCALE_POLICY if SCALE_POLICY[k] == "scaled"}
    kw["pixel_size"] = 4
    assert compensate_preview_params(dict(kw), 1.0) == kw  # f=1 is a no-op
    kw["letterbox"] = 10
    out = compensate_preview_params(dict(kw), 0.5)
    assert out["pixel_size"] == 8
    for k in RADIUS_KEYS:
        assert out[k] == 5
    assert out["letterbox"] == 10  # fixed at any f


def test_preview_floors_keep_scanlines_and_halftone():
    # f=0.21 shrinks a 6px period to 1px, below the engine floor (off). The
    # preview must keep the effect visible instead of silently dropping it.
    from app.services.render_service import PREVIEW_FLOORS, compensate_preview_params

    assert PREVIEW_FLOORS == {"scanlines": 2, "halftone": 3, "border": 1}
    for key, floor in PREVIEW_FLOORS.items():
        out = compensate_preview_params({key: 6, "pixel_size": 4}, 0.21)
        assert out[key] >= floor
        assert out[key] > 0


def test_none_method_pipeline_passthrough_with_fx_stack():
    # N3: method="none" reaches the FX stack unquantized (no palette, no
    # pixelation even with pixel_size=4 stored); border still expands.
    import numpy as np
    from PIL import Image as _Image

    from app.pipeline import render

    img = _Image.new("RGB", (64, 64), (200, 50, 90))
    out = render(img, method="none", pixel_size=4, border=8,
                 border_color="#FF0000", scanlines=3)
    assert out.size == (80, 80)
    a = np.asarray(out)
    assert a[0, 0].tolist() == [255, 0, 0]
    block = a[40:43, 40:43].reshape(-1, 3)
    assert any(tuple(px) == (200, 50, 90) for px in block)


def test_none_method_preview_proxy_keeps_border():
    # N3: CPU proxy compensation applies the same to "none" (square source
    # so the default 1:1 canvas does not crop): 640 + 2*round(12*640/2400).
    import numpy as np
    from PIL import Image as _Image

    from app.services.render_service import render_preview_small

    img = _Image.new("RGB", (2400, 2400), (128, 128, 128))
    preset = Preset(name="t", method="none", border=12, border_color="#FF0000")
    out = render_preview_small(img, preset, max_side=640)
    assert out.size == (646, 646)
    assert np.asarray(out)[0, 0].tolist() == [255, 0, 0]
