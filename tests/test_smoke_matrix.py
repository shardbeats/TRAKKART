import pytest
from PIL import Image

from app.dither import METHODS, apply_method
from app.kernels import ED_METHODS
from app.palettes import PALETTES

PALETTE_CASES = {"none": None, "SLIME": PALETTES["SLIME"],
                 "VAPOR": PALETTES["VAPOR"], "EMBER": PALETTES["EMBER"]}


def _img(size=32):
    # 32x32 gradient (patron de tests/test_dither.py::_img adaptado a 32px)
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            v = int(x / (size - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


@pytest.mark.parametrize("method", list(METHODS))
@pytest.mark.parametrize("pname,pal", list(PALETTE_CASES.items()))
def test_smoke_method_palette(method, pname, pal):
    out = apply_method(_img(), method=method, palette=pal)
    assert isinstance(out, Image.Image)
    assert out.size == (32, 32)
    out.convert("RGB")


@pytest.mark.parametrize("kernel", list(ED_METHODS))
def test_smoke_ed_serpentine(kernel):
    out = apply_method(_img(), method=kernel, palette=PALETTES["SLIME"], serpentine=True)
    assert isinstance(out, Image.Image) and out.size == (32, 32)
