"""Hashes de referencia por motor + bless (P9).

Configuracion canonica: imagen degradada de 32px (mismo patron que
tests/test_smoke_matrix.py::_img), paleta SLIME, serpentine=False
(por defecto). Sin BLESS el test compara contra
tests/reference_hashes.json y falla listando los motores cambiados;
con BLESS=1 regenera el JSON (imprime el diff) y pasa.
"""

import hashlib
import json
import os
from pathlib import Path

from PIL import Image

from app.dither import METHODS, apply_method
from app.palettes import PALETTES

JSON_PATH = Path(__file__).with_name("reference_hashes.json")


def _img(size=32):
    # 32x32 gradient (patron de tests/test_smoke_matrix.py::_img).
    im = Image.new("RGB", (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            v = int(x / (size - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def _current_hashes():
    palette = PALETTES["SLIME"]
    hashes = {}
    for method in METHODS:
        out = apply_method(_img(), method=method, palette=palette)
        hashes[method] = hashlib.sha256(out.convert("RGB").tobytes()).hexdigest()
    return hashes


def _diff_lines(old, new):
    lines = []
    for method in new:
        if method not in old:
            lines.append(f"+ {method}: motor nuevo (sin hash bendecido)")
        elif old[method] != new[method]:
            lines.append(f"~ {method}: {old[method][:12]}... -> {new[method][:12]}...")
    for method in old:
        if method not in new:
            lines.append(f"- {method}: motor eliminado del roster")
    return lines


def test_reference_hashes():
    current = _current_hashes()
    if os.environ.get("BLESS") == "1":
        old = {}
        if JSON_PATH.exists():
            old = json.loads(JSON_PATH.read_text(encoding="utf-8"))
        diff = _diff_lines(old, current)
        JSON_PATH.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if diff:
            print("BLESS diff (%d motores):\n%s" % (len(diff), "\n".join(diff)))
        else:
            print("BLESS: sin cambios (%d motores)" % len(current))
        return
    if not JSON_PATH.exists():
        raise AssertionError(
            "tests/reference_hashes.json ausente; regenera con BLESS=1 "
            "pytest tests/test_reference_hashes.py (tras revisar el diff)"
        )
    blessed = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    diff = _diff_lines(blessed, current)
    assert not diff, (
        "pixeles cambiados en %d motor(es):\n%s\n"
        "Si el cambio es intencional, re-bendice con BLESS=1 "
        "pytest tests/test_reference_hashes.py (mirando el diff)." % (len(diff), "\n".join(diff))
    )
