"""Numba parity oracle: subprocess A/B render check (Task 15).

Renders the dither matrix twice in fresh subprocesses -- once with the
numba JIT enabled, once with ``NUMBA_DISABLE_JIT=1`` -- and asserts exact
pixel equality. The env var must be set before app code is imported in
the child (njit reads it at import/compile time), so the parent only
passes environments and never imports the app itself.

Exit 0 when every hash matches, 1 otherwise (or when a child crashes).
"""

import json
import os
import subprocess
import sys

CHILD = r"""
import hashlib, json
from PIL import Image
from app.dither import METHODS, apply_method
from app.kernels import ED_METHODS
from app.palettes import PALETTES

def _img(size=32, canvas=None):
    w, h = canvas if canvas else (size, size)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = int(x / (w - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im

def _sha(im):
    return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()

pal = PALETTES["SLIME"]
ink3 = [(0, 0, 0), (128, 128, 128), (255, 255, 255)]
hashes = {}
for method in METHODS:
    hashes[method] = _sha(apply_method(_img(), method=method, palette=pal))
for method in ED_METHODS:
    hashes["%s|serpentine=True" % method] = _sha(
        apply_method(_img(), method=method, palette=pal, serpentine=True))
hashes["floyd|pixel_size=2"] = _sha(
    apply_method(_img(), method="floyd", palette=pal, pixel_size=2))
hashes["bayer8|size=97x61"] = _sha(
    apply_method(_img(canvas=(97, 61)), method="bayer8", palette=pal))
hashes["floyd|size=97x61"] = _sha(
    apply_method(_img(canvas=(97, 61)), method="floyd", palette=pal))
hashes["floyd|palette=3ink"] = _sha(
    apply_method(_img(), method="floyd", palette=ink3))
print(json.dumps(hashes, sort_keys=True))
"""


def _run(extra_env):
    env = dict(os.environ)
    env.pop("NUMBA_DISABLE_JIT", None)
    env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-c", CHILD],
        capture_output=True, text=True, env=env, cwd=os.getcwd(),
    )
    return proc


def main():
    jit = _run({})
    nojit = _run({"NUMBA_DISABLE_JIT": "1"})
    if jit.returncode != 0:
        print("parity oracle: JIT child failed:\n%s" % jit.stderr[-2000:])
        return 1
    if nojit.returncode != 0:
        print("parity oracle: NOJIT child failed:\n%s" % nojit.stderr[-2000:])
        return 1
    try:
        a = json.loads(jit.stdout.strip().splitlines()[-1])
        b = json.loads(nojit.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        print("parity oracle: unparsable child output: %s" % exc)
        return 1
    divergent = [k for k in a if a[k] != b.get(k)]
    missing = [k for k in a if k not in b] + [k for k in b if k not in a]
    if divergent or missing:
        for key in divergent:
            print("DIVERGE %s:\n  jit=%s\n  nojit=%s" % (key, a[key], b[key]))
        for key in missing:
            print("MISSING %s" % key)
        return 1
    print("parity oracle: %d renders identical (JIT == NOJIT)" % len(a))
    return 0


if __name__ == "__main__":
    sys.exit(main())
