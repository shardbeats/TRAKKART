"""UI geometry pins (cleanup Task 5): 8px rows, documented label widths.

Row spacing is 8 everywhere in the swept builders; the only documented
exceptions are the LIQUID compact irow (Splats/Spread share one 56px row,
pinned by the LIQUID plan) and the dense palette swatch strip. Buddy
labels (form labels wired to a control) measure one of the documented
widths: 120 (sliders/spins), 88 (seed rows), 56 (compact).
"""

from __future__ import annotations

import pytest

LABEL_WIDTHS = (56, 88, 120)


def _stub_win():
    import types

    noop = lambda *a, **k: None  # noqa: E731
    return types.SimpleNamespace(
        _schedule_refresh=noop,
        _status=noop,
        add_custom_color=noop,
        gen_palette=noop,
        shuffle_palette=noop,
        edit_custom_palette=noop,
        extract_palette_from_image=noop,
        clear_custom_colors=noop,
        save_palette_preset=noop,
        import_palette_file=noop,
        export_palette_file=noop,
        pick_duotone_color=noop,
        pick_brand_color=noop,
        pick_border_color=noop,
        set_gradient_ramp=noop,
        _on_fx_toggled=noop,
        _on_fx_move_up=noop,
        _on_fx_move_down=noop,
        _on_fx_add=noop,
        _on_palette_preset_changed=noop,
    )


def _host_with(builders, win):
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    host = QWidget()
    lay = QVBoxLayout(host)
    for build in builders:
        build(win, lay)
    return host


@pytest.fixture
def swept(qt_app):
    from app.ui import mod_controller as _mc
    from app.ui.panels import document as _doc
    from app.ui.panels import grade as _grade
    from app.ui.panels import studio as _studio

    win = _stub_win()
    grade_host = _host_with(
        (_grade.build_tint_section, _grade.build_grade_section,
         _grade.build_texture_section, _grade.build_glitch_section), win)
    doc_host = _host_with((_doc.build_pixel_section,), win)
    studio_host = _host_with(
        (_studio.build_motif_section, _studio.build_fx_stack_section,
         _studio.build_mosh_section, _studio.build_drift_section,
         _studio.build_custom_palette_section, _studio.build_ascii_section,
         _studio.build_stencil_section, _studio.build_riso_section,
         _studio.build_warp_lines_section), win)
    mod_host = _host_with((_mc.build_mod_section,), win)
    return win, grade_host, doc_host, studio_host, mod_host


def _hbox_layouts(host):
    from PySide6.QtWidgets import QHBoxLayout

    return host.findChildren(QHBoxLayout)


def test_swept_rows_use_8px_spacing(swept):
    win, grade_host, doc_host, studio_host, _mod_host = swept
    exempt = {win.palette_strip}  # dense swatch strip, intentionally 4px
    for host in (grade_host, doc_host, studio_host):
        bad = [lay for lay in _hbox_layouts(host)
               if lay not in exempt and lay.spacing() != 8]
        assert bad == []


def test_swept_buddy_labels_use_documented_widths(swept):
    from PySide6.QtWidgets import QLabel

    _win, grade_host, doc_host, studio_host, _mod_host = swept
    bad = []
    for host in (grade_host, doc_host, studio_host):
        for lab in host.findChildren(QLabel):
            if lab.buddy() is None:
                continue
            if lab.minimumWidth() not in LABEL_WIDTHS:
                bad.append((lab.text(), lab.minimumWidth()))
    assert bad == []


def test_mod_sh_seed_uses_seed_row(swept):
    win, _g, _d, _s, mod_host = swept
    assert win.spn_mod_sh_seed.accessibleName() == "S&H seed:"
    assert win.btn_mod_sh_dice.objectName() == "opBtn"
    rows = [lay for lay in _hbox_layouts(mod_host)
            if _contains(lay, win.spn_mod_sh_seed)]
    assert len(rows) == 1 and rows[0].spacing() == 8
    rows = [lay for lay in _hbox_layouts(mod_host)
            if _contains(lay, win.spn_mod_sh_rate)]
    assert len(rows) == 1 and rows[0].spacing() == 8


def _contains(layout, widget):
    for i in range(layout.count()):
        if layout.itemAt(i).widget() is widget:
            return True
    return False


def test_action_bar_jobs_row_geometry(window):
    from PySide6.QtWidgets import QHBoxLayout

    rows = [lay for lay in window.findChildren(QHBoxLayout)
            if _contains(lay, window.spn_jobs)]
    assert len(rows) == 1 and rows[0].spacing() == 8
    assert window.spn_jobs.maximumWidth() == 56


def test_spin_row_helper_geometry(qt_app):
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    from app.ui.panels.widgets import ROW_SPACING, spin_row

    host = QWidget()
    lay = QVBoxLayout(host)
    spn = spin_row(lay, "Probe:", 0, 10, 3, "tip")
    rows = host.findChildren(type(lay.itemAt(0)))
    assert rows and rows[0].spacing() == ROW_SPACING
    assert spn.maximumWidth() == 56
    from PySide6.QtWidgets import QLabel

    lab = [w for w in host.findChildren(QLabel) if w.buddy() is spn]
    assert len(lab) == 1 and lab[0].minimumWidth() == 120
    assert spn.accessibleName() == "Probe:"
