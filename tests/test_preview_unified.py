"""R3 Task 1 pinnes: preview/anim unificados sin cambiar redondeos.

- contain en preview no sobreestima vs pipeline (incluido el tope de documento).
- still y anim con el mismo preset dan el mismo crop.
- mp4 exact 9:16 intacto (594x1056 a 1080p).
- la caché se invalida al cambiar receta/dims.
"""

from PIL import Image

from app.presets import Preset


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
    assert calls["n"] == 3  # dims distintas: otra entrada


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
