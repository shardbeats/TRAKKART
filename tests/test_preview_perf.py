def test_split_is_byte_identical():
    from PIL import Image
    from app.pipeline import RenderSpec, apply_stack, render_base, render_spec
    spec = RenderSpec(method="floyd", palette_name="SLIME")
    img = Image.new("RGB", (64, 48), (120, 40, 200))
    assert list(render_spec(img, spec).getdata()) == list(apply_stack(render_base(img, spec), spec).getdata())


def test_downscale_cache_hits_and_matches():
    from PIL import Image
    from app.services import render_service as _rs
    src = Image.new("RGB", (1920, 1080), (90, 40, 140))
    _rs._DOWNSCALE_CACHE.clear()
    a, fa = _rs.downscale_for_preview(src, 640)
    b, fb = _rs.downscale_for_preview(src.copy(), 640)  # copia: otro objeto, mismo contenido
    assert a is b and fa == fb  # hit por contenido, no por identidad
    ref = src.resize((640, 360), Image.BICUBIC)
    assert list(a.getdata()) == list(ref.getdata())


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
