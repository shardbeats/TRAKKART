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
    assert calls["n"] == 3  # grain feeds the toned base: busts too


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
