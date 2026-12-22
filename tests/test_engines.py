from PIL import Image


from app.dither import METHODS, apply_method, error_diffusion, ordered


from app.kernels import COEFFS, ED_METHODS


from app.palettes import get_palette


import hashlib


import numpy as np


from app.dither import (
    _linear_to_srgb,
    _srgb_to_linear,
)


from app.palettes import PALETTES


"""Engine core pins (engines3, kernels, linear light). (merged dic-2026, 0 tests removed)."""


# ---- from tests/test_engines3.py: v1.3 Engines III: 41 methods, cmyk/ascii/edges/motif/stencil/riso/warp_lines, bla...


def _img_engines3(size=64):
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            v = int(x / (size - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def test_method_count_42():
    from app.dither import METHODS

    # 41 engines + "none" passthrough (N1); keep in sync with test_dither.py.
    assert len(METHODS) == 42
    for m in ("bayer32", "lines", "columns", "diag", "grid",
              "white_noise", "blocks", "scan_bayer", "wave_map", "motif",
              "cmyk", "ascii", "edges", "stencil", "riso", "warp_lines",
              "ostromoukhov", "dizzy"):
        assert m in METHODS


def test_new_ordered_render_and_phase():
    from app.dither import ordered

    im = _img_engines3()
    for m in ("bayer32", "lines", "columns", "diag", "grid",
              "white_noise", "blocks", "scan_bayer", "wave_map"):
        out = ordered(im, palette=None, map_name=m)
        assert out.size == (64, 64)
        assert set(out.convert("L").get_flattened_data()) <= {0, 255}
    a = ordered(im, palette=None, map_name="wave_map", phase=0)
    b = ordered(im, palette=None, map_name="wave_map", phase=9)
    assert list(a.get_flattened_data()) != list(b.get_flattened_data())


def test_cmyk_deterministic():
    from app.cmyk import cmyk_halftone

    im = _img_engines3()
    a = cmyk_halftone(im)
    b = cmyk_halftone(im)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    c = cmyk_halftone(im, phase=5)
    assert list(a.get_flattened_data()) != list(c.get_flattened_data())


def test_ascii_palette_and_phase():
    from app.ascii import ascii_render
    from app.palettes import get_palette

    im = _img_engines3()
    a = ascii_render(im, palette=None, phase=0)
    b = ascii_render(im, palette=None, phase=3)
    assert a.size[0] > 0 and b.size[0] > 0
    assert list(a.get_flattened_data()) != list(b.get_flattened_data())
    pal = get_palette("SLIME")
    c = ascii_render(im, palette=pal)
    assert c.size == a.size
    # The palette changes the tint (antialias blends with the background: not an exact subset).
    assert list(c.get_flattened_data()) != list(a.get_flattened_data())


def test_motif_default_and_custom():
    from app.dither import apply_method
    from app.motif import default_config, normalize_config

    im = _img_engines3()
    a = apply_method(im, method="motif", palette=None, motif=None)
    b = apply_method(im, method="motif", palette=None, motif=default_config())
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())
    custom = normalize_config({"bands": [
        {"shape": "ring", "size": 4}, {"shape": "diag", "size": 1},
        {"shape": "square", "size": 3}, {"shape": "line", "size": 2}]})
    c = apply_method(im, method="motif", palette=None, motif=custom)
    assert list(a.get_flattened_data()) != list(c.get_flattened_data())


def test_motif_no_legacy_trace():
    from app.dither import METHODS, apply_method

    assert "shifter" not in METHODS
    assert "motif" in METHODS
    # Unknown legacy name falls back to the bayer4 default instead of matching.
    im = _img_engines3()
    a = apply_method(im, method="shifter", palette=None)
    b = apply_method(im, method="bayer4", palette=None)
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())


def test_black_vector_ink_only():
    from app.vector import raster_to_svg

    im = Image.new("RGB", (8, 4), (255, 255, 255))
    px = im.load()
    for y in range(4):
        for x in range(4):
            px[x, y] = (0, 0, 0)
    svg = raster_to_svg(im, 8, ink_only=True)
    assert "#000000" in svg
    assert svg.count("<rect") == 4  # ink only, no paper
    svg2 = raster_to_svg(im, 8, ink_only=False)
    assert svg2.count("<rect") == 8


def test_step_method_cycles():
    from app.dither import METHODS

    methods = list(METHODS)
    nxt = methods[(methods.index("bayer4") + 1) % len(methods)]
    assert nxt in METHODS and nxt != "bayer4"


# ---- from tests/test_kernels.py: ED kernel tests + new ordered maps. ----


def _img_kernels(size: int = 48) -> Image.Image:
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            v = int(x / (size - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def test_all_ed_kernels_bw():
    for k in ED_METHODS:
        out = error_diffusion(_img_kernels(), kernel=k, palette=None)
        assert set(out.convert("L").get_flattened_data()) <= {0, 255}, k


def test_all_ed_kernels_palette():
    pal = get_palette("SLIME")
    for k in ED_METHODS:
        out = error_diffusion(_img_kernels(32), kernel=k, palette=pal)
        assert set(out.get_flattened_data()) <= set(pal), k


def test_invalid_kernel_falls_back_to_floyd():
    out = error_diffusion(_img_kernels(32), kernel="nope", palette=None)
    ref = error_diffusion(_img_kernels(32), kernel="floyd", palette=None)
    assert list(out.get_flattened_data()) == list(ref.get_flattened_data())


def test_all_methods_dispatch():
    for m in METHODS:
        out = apply_method(_img_kernels(32), method=m, palette=None)
        assert out.size == (32, 32), m


def test_ordered_new_maps():
    for name in ("bayer16", "bayer2", "halftone", "cluster", "pattern", "cross", "bluenoise"):
        out = ordered(_img_kernels(32), palette=None, map_name=name)
        assert out.size == (32, 32), name
        assert set(out.convert("L").get_flattened_data()) <= {0, 255}
        out = ordered(_img_kernels(32), palette=get_palette("VAPOR"), map_name=name)
        assert set(out.get_flattened_data()) <= set(get_palette("VAPOR"))


def test_bluenoise_deterministic():
    a = ordered(_img_kernels(32), palette=None, map_name="bluenoise")
    b = ordered(_img_kernels(32), palette=None, map_name="bluenoise")
    assert list(a.get_flattened_data()) == list(b.get_flattened_data())


def test_coeffs_present():
    assert set(COEFFS.keys()) == set(ED_METHODS)


def test_coeffs_weights_sum_to_one():
    for k, coeffs in COEFFS.items():
        s = sum(w for _, _, w in coeffs)
        if k == "atkinson":  # intentional loss (high contrast)
            assert s == 0.75
        else:
            assert abs(s - 1.0) < 1e-9, k


def test_hilbert_order_covers_once():
    from app.kernels import hilbert_order

    o2 = hilbert_order(2, 2)
    assert [int(i) for i in o2] == [0, 2, 3, 1]  # U-shaped curve
    o = hilbert_order(4, 5)
    assert len(o) == 20 and len(set(int(i) for i in o)) == 20
    assert hilbert_order(4, 5) is o


def test_hilbert_diffusion_deterministic():
    import numpy as np

    from app.kernels import diffuse_hilbert

    arr = np.array(_img_kernels(32).convert("RGB"), dtype=np.float32)
    a = diffuse_hilbert(arr.copy(), get_palette("SLIME"), 128.0)
    b = diffuse_hilbert(arr.copy(), get_palette("SLIME"), 128.0)
    assert (a == b).all()
    assert set(map(tuple, a.reshape(-1, 3).tolist())) <= set(get_palette("SLIME"))


# ---- from tests/test_linear_light.py: Luz lineal opt-in (P10 Task 1): EOTF sRGB exacta + wrapper apply_method. ----


SPECIALS = ("cmyk", "ascii", "edges")


def _gradient(size=64):
    # Degradado determinista (patron de tests/test_reference_hashes.py::_img).
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            v = int(x / (size - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def _hash(img):
    return hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()


def test_srgb_linear_roundtrip():
    # Ida y vuelta 0..255 ~= identidad (+-1 por redondeo a uint8).
    vals = np.arange(256, dtype=np.float32)
    back = _linear_to_srgb(_srgb_to_linear(vals))
    assert np.all(np.abs(back - vals) <= 1.0)
    # Extremos (puntos fijos; 255 con polvo float32, el wrapper usa rint).
    assert float(_srgb_to_linear(np.array([0.0]))[0]) == 0.0
    assert abs(float(_srgb_to_linear(np.array([255.0]))[0]) - 255.0) <= 1e-3
    assert float(_linear_to_srgb(np.array([0.0]))[0]) == 0.0
    assert abs(float(_linear_to_srgb(np.array([255.0]))[0]) - 255.0) <= 1e-3


def test_linear_ed_differs_from_gamma():
    # Gradiente: floyd/bayer/hilbert lineal != gamma, ambos validos.
    img = _gradient()
    pal = PALETTES["SLIME"]
    for method in ("floyd", "bayer8", "hilbert"):
        for palette in (None, pal):
            gamma = apply_method(img, method=method, palette=palette)
            linear = apply_method(img, method=method, palette=palette, linear_light=True)
            assert _hash(gamma) != _hash(linear)
            assert linear.size == (64, 64)
    # BW lineal sigue siendo binario puro.
    bw = apply_method(img, method="floyd", palette=None, linear_light=True)
    assert set(bw.convert("L").get_flattened_data()) <= {0, 255}
    # Con paleta: cada pixel lineal vuelve cerca de la paleta sRGB.
    # (doble cuantizacion uint8 por la curva: tonos oscuros SLIME desvian
    # hasta +-4; el wrapper va con rint segun el spec).
    out = np.array(apply_method(img, method="floyd", palette=pal, linear_light=True))
    allowed = np.asarray(pal, dtype=np.float32)
    dist = np.abs(out[:, :, None, :].astype(np.float32) - allowed[None, None, :, :]).max(axis=-1).min(axis=-1)
    assert float(dist.max()) <= 5.0


def test_linear_off_is_default_identical():
    # apply_method(m, linear_light=False) == apply_method(m) byte-identico.
    img = _gradient()
    pal = PALETTES["SLIME"]
    for method in METHODS:
        default = apply_method(img, method=method, palette=pal)
        off = apply_method(img, method=method, palette=pal, linear_light=False)
        assert list(off.get_flattened_data()) == list(default.get_flattened_data())
    # Tambien sin paleta en una muestra (ED + ordered + hilbert + especial).
    for method in ("floyd", "bayer8", "hilbert", "edges"):
        default = apply_method(img, method=method, palette=None)
        off = apply_method(img, method=method, palette=None, linear_light=False)
        assert list(off.get_flattened_data()) == list(default.get_flattened_data())


def test_linear_ignored_by_specials():
    # cmyk/ascii/edges: el flag no cambia nada (lineal no aplica).
    img = _gradient()
    pal = PALETTES["SLIME"]
    for method in SPECIALS:
        for palette in (None, pal):
            plain = apply_method(img, method=method, palette=palette)
            flagged = apply_method(img, method=method, palette=palette, linear_light=True)
            assert _hash(flagged) == _hash(plain)
