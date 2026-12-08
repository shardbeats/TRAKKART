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
    assert window.spn_goo_blobs.accessibleDescription() != ""
    assert window.cmb_morpho_preset.accessibleDescription() != ""


def test_liquid_side_rows_use_grid_spacing(window):
    box = window._liquid_box
    for attr in ("cmb_liquid_flow", "spn_liquid_speed",
                 "spn_goo_blobs", "cmb_morpho_preset"):
        row = _row_of(box, getattr(window, attr))
        assert row is not None, attr
        assert row.spacing() == 8, attr
        assert row.count() == 3, attr  # [label | control | stretch]
        assert row.itemAt(2).spacerItem() is not None, attr


def _value_label(box, slider):
    from PySide6.QtWidgets import QLabel

    row = _row_of(box, slider)
    assert row is not None
    w = row.itemAt(2).widget()
    assert isinstance(w, QLabel)
    return w


def test_liquid_copy_is_english(window):
    tip = window.sld_ink_deform.toolTip()
    assert "Arrastra" not in tip and "flujo" not in tip
    assert "pigment only" in tip


def test_liquid_percent_sliders_share_unit(window):
    box = window._liquid_box
    for attr, val in (("sld_ink_deform", 50), ("sld_ink_density", 50),
                      ("sld_ink_detail", 35)):
        lbl = _value_label(box, getattr(window, attr))
        getattr(window, attr).setValue(val)
        assert lbl.text().endswith("×"), attr


def test_liquid_no_abbreviated_labels(window):
    from PySide6.QtWidgets import QLabel

    texts = [w.text() for w in window._liquid_box.findChildren(QLabel)]
    assert "Vel. fade:" not in texts
    assert "Velocity fade:" in texts
