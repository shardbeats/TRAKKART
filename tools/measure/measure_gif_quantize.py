"""Measure the GIF palette paths: exact (<=128 colors) vs MEDIANCUT.

Informational tool, not a gate. Builds 30 synthetic frames whose union fits
128 colors (the usual dithered-output case) and times:

* the exact path: union scan + explicit index map (``np.searchsorted``),
* the current fallback: frame-0 MEDIANCUT palette + quantize the rest,
* ``save_gif`` end to end (which picks one of the two).

Frame side is 360 so the 30 frames stay under the 4,000,000-pixel union-scan
budget (3,888,000 px); larger clips deliberately keep the old path.

Usage (repo root, Pillow only)::

    C:\\venvs\\dev\\Scripts\\python.exe tools/measure/measure_gif_quantize.py
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.anim.io import (_GIF_EXACT_PIXELS, _exact_gif_palette,  # noqa: E402
                         _exact_paletted_frame, save_gif)

SIDE = 360
TILE = SIDE // 8
N_FRAMES = 30
COLORS = 64
REPEATS = 3


def _frames(n: int = N_FRAMES, side: int = SIDE) -> list[Image.Image]:
    """30 frames of a 64-color pattern, shifted per frame (small palette)."""
    tile = Image.new("RGB", (TILE, TILE))
    px = tile.load()
    for y in range(TILE):
        for x in range(TILE):
            i = (x + 3 * y) % COLORS
            px[x, y] = ((i * 4) % 256, (i * 7) % 240, (i * 11) % 200)
    out = []
    for k in range(n):
        shifted = ImageChops.offset(tile, k % TILE, (k * 7) % TILE)
        out.append(shifted.resize((side, side), Image.NEAREST))
    return out


def _ms(fn, repeats: int = REPEATS) -> float:
    best = float("inf")
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t0)
    return best * 1000.0


def main() -> None:
    frames = _frames()
    side = frames[0].width
    pixels = len(frames) * side * side

    def exact_build():
        pal, keys = _exact_gif_palette(frames, side, side)
        return [_exact_paletted_frame(f, pal, keys) for f in frames]

    def median_build():
        first = frames[0]
        base = first.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
        return [base] + [f.quantize(palette=base, dither=Image.NONE) for f in frames[1:]]

    stamp = Path(tempfile.mkdtemp())
    out = save_gif(frames, stamp / "measure.gif", fps=8)
    exact = _exact_gif_palette(frames, side, side)

    print(f"GIF palette measurement: {len(frames)} frames "
          f"{side}x{side} = {pixels:,} px (budget {_GIF_EXACT_PIXELS:,})")
    union: set = set()
    for f in frames:
        union.update(color for _, color in f.getcolors(maxcolors=256))
    print(f"union colors: {len(union)} (exact path fits: {len(union) <= 128})")
    print(f"exact scan        : {_ms(lambda: _exact_gif_palette(frames, side, side)):8.2f} ms")
    print(f"exact total       : {_ms(exact_build):8.2f} ms (scan + quantize {len(frames)})")
    print(f"mediancut total   : {_ms(median_build):8.2f} ms (frame 0 + quantize rest)")
    print(f"save_gif end      : {_ms(lambda: save_gif(frames, stamp / 'x.gif', fps=8)):8.2f} ms")
    print(f"path used by save : {'exact' if exact is not None else 'mediancut'}")
    print(f"gif size          : {out.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
