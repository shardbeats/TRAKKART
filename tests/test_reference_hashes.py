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

# Second table (Task 15): parametrized renders, additive keys only.
# Key format: f"{method}|{param}={value}" joined by "+".
INK3 = [(0, 0, 0), (128, 128, 128), (255, 255, 255)]

# (key, apply_method kwargs, canvas, palette-tag). Canvas None = 32px
# canonical gradient; palette-tag None = SLIME, "3ink" = INK3.
PARAM_CASES = [
    ("floyd|serpentine=True", {"serpentine": True}, None, None),
    ("atkinson|serpentine=True", {"serpentine": True}, None, None),
    ("ostromoukhov|serpentine=True", {"serpentine": True}, None, None),
    ("bayer8|pixel_size=2", {"pixel_size": 2}, None, None),
    ("bayer8|pixel_size=3", {"pixel_size": 3}, None, None),
    ("floyd|pixel_size=2", {"pixel_size": 2}, None, None),
    ("floyd|pixel_size=3", {"pixel_size": 3}, None, None),
    ("bayer8|size=97x61", {}, (97, 61), None),
    ("floyd|size=97x61", {}, (97, 61), None),
    ("wave_map|phase=3", {"phase": 3}, None, None),
    ("motif|phase=3", {"phase": 3}, None, None),
    ("floyd|palette=3ink", {}, None, "3ink"),
    ("bayer8|palette=3ink", {}, None, "3ink"),
]


def _img(size=32, canvas=None):
    # 32x32 gradient (patron de tests/test_smoke_matrix.py::_img);
    # canvas=(w, h) stretches the same pattern to odd sizes.
    w, h = canvas if canvas else (size, size)
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            v = int(x / (w - 1) * 255)
            px[x, y] = (v, v // 2, 255 - v)
    return im


def _current_hashes():
    palette = PALETTES["SLIME"]
    hashes = {}
    for method in METHODS:
        out = apply_method(_img(), method=method, palette=palette)
        hashes[method] = hashlib.sha256(out.convert("RGB").tobytes()).hexdigest()
    return hashes


def _current_param_hashes():
    palette = PALETTES["SLIME"]
    hashes = {}
    for key, kwargs, canvas, pal_tag in PARAM_CASES:
        method = key.split("|")[0]
        pal = INK3 if pal_tag == "3ink" else palette
        out = apply_method(_img(canvas=canvas), method=method, palette=pal, **kwargs)
        hashes[key] = hashlib.sha256(out.convert("RGB").tobytes()).hexdigest()
    return hashes


def _split_tables(blessed):
    base = {k: v for k, v in blessed.items() if "|" not in k}
    params = {k: v for k, v in blessed.items() if "|" in k}
    return base, params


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
            old, _ = _split_tables(json.loads(JSON_PATH.read_text(encoding="utf-8")))
        diff = _diff_lines(old, current)
        merged = dict(json.loads(JSON_PATH.read_text(encoding="utf-8"))) if JSON_PATH.exists() else {}
        merged.update(current)
        for key in list(merged):
            if "|" not in key and key not in current:
                del merged[key]
        JSON_PATH.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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
    blessed, _ = _split_tables(json.loads(JSON_PATH.read_text(encoding="utf-8")))
    diff = _diff_lines(blessed, current)
    assert not diff, (
        "pixeles cambiados en %d motor(es):\n%s\n"
        "Si el cambio es intencional, re-bendice con BLESS=1 "
        "pytest tests/test_reference_hashes.py (mirando el diff)." % (len(diff), "\n".join(diff))
    )


def test_reference_hashes_parametrized():
    """Second table (Task 15): parametrized renders, additive keys only."""
    current = _current_param_hashes()
    if os.environ.get("BLESS") == "1":
        old = {}
        if JSON_PATH.exists():
            _, old = _split_tables(json.loads(JSON_PATH.read_text(encoding="utf-8")))
        diff = _diff_lines(old, current)
        merged = dict(json.loads(JSON_PATH.read_text(encoding="utf-8"))) if JSON_PATH.exists() else {}
        merged.update(current)  # Fail-closed: removed PARAM_CASES keys linger and fail the pin until re-blessed.
        JSON_PATH.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if diff:
            print("BLESS diff (%d params):\n%s" % (len(diff), "\n".join(diff)))
        else:
            print("BLESS: sin cambios (%d params)" % len(current))
        return
    if not JSON_PATH.exists():
        raise AssertionError(
            "tests/reference_hashes.json ausente; regenera con BLESS=1 "
            "pytest tests/test_reference_hashes.py (tras revisar el diff)"
        )
    _, blessed = _split_tables(json.loads(JSON_PATH.read_text(encoding="utf-8")))
    diff = _diff_lines(blessed, current)
    assert not diff, (
        "pixeles cambiados en %d param(s):\n%s\n"
        "Si el cambio es intencional, re-bendice con BLESS=1 "
        "pytest tests/test_reference_hashes.py (mirando el diff)." % (len(diff), "\n".join(diff))
    )
