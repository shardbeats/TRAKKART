"""R0 Task 1 pinnes: doc-size unification pins (RED antes de mover codigo).

Clavan el comportamiento actual para que Task 2 (unificar calculo +
`export_size` derivada) los mantenga verdes. Si alguno falla, ajustar el
valor al comportamiento real verificado, no al deseado.
"""

from PIL import Image

from app.canvas import canvas_size_for, doc_dimensions
from app.exporter import _main_dims


def test_main_dims_agrees_with_doc_dimensions_1_1():
    assert doc_dimensions("1:1", 1080) == (1080, 1080)
    assert _main_dims({"ratio": "1:1"}, 1080) == (1080, 1080)
    assert _main_dims({"ratio": "1:1"}, 1080) == doc_dimensions("1:1", 1080)


def test_custom_non_square_keeps_wh():
    assert doc_dimensions("custom", 3000, 1080, 720) == (1080, 720)
    assert _main_dims({"ratio": "custom", "canvas": {"w": 1080, "h": 720}}, 3000) == (1080, 720)


def test_unknown_ratio_fallback_agrees():
    assert doc_dimensions("bogus", 1080) == _main_dims({"ratio": "bogus"}, 1080)


def test_legacy_916_rounding_unchanged():
    # Redondeo legacy intacto: NO "arreglarlo" (1688*16 != 3000*9 a proposito).
    assert canvas_size_for("9:16", 3000) == (1688, 3000)
    assert doc_dimensions("9:16", 3000) == (1688, 3000)
    assert _main_dims({"ratio": "9:16"}, 3000) == (1688, 3000)


def test_export_size_derived_invariant(window):
    for spn in (window.spn_canvas_w, window.spn_canvas_h):
        spn.blockSignals(True)
        spn.setValue(1080)
        spn.blockSignals(False)
    from app.ui import params_controller as par

    p = par.build_params(window)
    assert (p.canvas_w, p.canvas_h) == (1080, 1080)
    assert p.export_size == max(p.canvas_w, p.canvas_h) == 1080


def test_vector_triple_clone_agrees(window):
    from app.mcp import _vector_cells
    from app.ui import export_flow as flow
    from app.vector import vector_bundle

    from app.presets import Preset

    preset = Preset(name="pin", ratio="1:1", canvas_w=256, canvas_h=256,
                    export_size=256, vector_cell=8)
    img = Image.new("RGB", (256, 256), (120, 40, 80))
    window.src = img.copy()
    _, cols, rows = vector_bundle(img, preset)
    assert (cols, rows) == flow.estimate_vector_cells(window, preset) == _vector_cells(preset, 256, 256)
