"""LIQUID section structure pins (ui-review fix, Task 1)."""

from __future__ import annotations


def _row_of(box, widget):
    from PySide6.QtWidgets import QHBoxLayout

    for lay in box.findChildren(QHBoxLayout):
        try:
            if lay.indexOf(widget) != -1:
                return lay
        except Exception:  # noqa: BLE001
            continue
    return None


def _label_for(box, text):
    from PySide6.QtWidgets import QLabel

    for w in box.findChildren(QLabel):
        if w.text() == text:
            return w
    return None


def test_liquid_side_rows_share_label_column(window):
    box = window._liquid_box
    pairs = (("Flow:", "cmb_liquid_flow"), ("Speed:", "spn_liquid_speed"),
             ("Blobs:", "spn_goo_blobs"), ("Preset:", "cmb_morpho_preset"))
    for text, attr in pairs:
        lab = _label_for(box, text)
        assert lab is not None, text
        assert lab.minimumWidth() == 120, text
        assert lab.buddy() is getattr(window, attr), text


def test_liquid_side_controls_have_explicit_names(window):
    assert window.cmb_liquid_flow.accessibleName() == "Liquid flow"
    assert window.spn_liquid_speed.accessibleName() == "Liquid speed"
    assert window.spn_goo_blobs.accessibleName() == "Goo blob count"
    assert window.cmb_morpho_preset.accessibleName() == "Morpho preset"
    assert window.cmb_liquid_flow.accessibleDescription() != ""
    assert window.spn_liquid_speed.accessibleDescription() != ""


def test_liquid_side_rows_use_grid_spacing(window):
    box = window._liquid_box
    for attr in ("cmb_liquid_flow", "spn_liquid_speed",
                 "spn_goo_blobs", "cmb_morpho_preset"):
        row = _row_of(box, getattr(window, attr))
        assert row is not None, attr
        assert row.spacing() == 8, attr
