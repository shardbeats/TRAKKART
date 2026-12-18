"""Method stepping + method-gated widget sync (params_controller split)."""

from __future__ import annotations


def sync_method_widgets(win) -> None:
    """Enable method-gated controls (serpentine ED-only, linear ED/ordered/
    hilbert/stencil/warp_lines, angle analytic-screens-only, rosette/LPI
    CMYK-only, palette/depth/threshold/pixel inert under "none" (N4)).

    Called after apply_preset (setters block signals, so the combo signal
    never fires) and on method change. Missing widgets = no-op.
    """
    try:
        from app.dither import ORDERED_MAPS as _OM
        from app.kernels import ED_METHODS as _ED
        from app.ordered_maps import ANALYTIC_SCREENS as _AN

        method = win.cmb_method.currentText()
    except Exception:  # noqa: BLE001
        return
    linear_on = method in _ED or method in _OM or method in ("hilbert", "stencil", "warp_lines")
    dither_on = method != "none"  # N4: passthrough ignores dither controls
    for attr, on in (("chk_serpentine", method in _ED),
                     ("chk_linear", linear_on),
                     ("spn_angle", method in _AN),
                     ("cmb_rosette", method == "cmyk"),
                     ("spn_lpi", method == "cmyk"),
                     ("cmb_pal_preset", dither_on),
                     ("spn_pal_depth", dither_on),
                     ("sld_thr", dither_on),
                     ("spn_pixel", dither_on)):
        try:
            getattr(win, attr).setEnabled(bool(on))
        except Exception:  # noqa: BLE001
            pass


def use_ordered_method(win) -> None:
    if win.cmb_method.findText("bayer8") >= 0:
        win.cmb_method.setCurrentText("bayer8")
    win._sync_anim_ui()
    win._schedule_refresh()


def step_method(win, delta: int) -> str:
    """Arrow-stepping through algorithms (without touching the combo by hand)."""
    from app.dither import VISIBLE_METHODS

    methods = list(VISIBLE_METHODS)
    try:
        cur = win.cmb_method.currentText()
        idx = methods.index(cur) if cur in methods else 0
    except Exception:  # noqa: BLE001
        idx = 0
    nxt = methods[(idx + int(delta)) % len(methods)]
    win.cmb_method.setCurrentText(nxt)
    win._schedule_refresh()
    win._status(f"Method: {nxt}")
    return nxt
