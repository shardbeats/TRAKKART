"""Luz lineal opt-in (P10 Task 1): EOTF sRGB exacta + wrapper apply_method.

Canonico: degradado determinista 64px (mismo patron que
tests/test_reference_hashes.py::_img), paleta SLIME, cmyk con defaults.
"""

import hashlib

import numpy as np
from PIL import Image

from app.dither import (
    METHODS,
    _linear_to_srgb,
    _srgb_to_linear,
    apply_method,
)
from app.palettes import PALETTES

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
