"""R1 Task 1 pinnes: export vivo + firmas (Task 2 los mantiene verdes).

Canvas vivo manda: prefs con ``size=1024`` + canvas 1080 -> quick y dialogo
dan 1080 (el dialogo muestra ``1080×1080 (from CANVAS)``).
Firmas: las 4 (``run_export``, ``_run_export_sync``, ``export_full``,
``ExportDialog``) aun aceptan posicionales para
``size/format/quality/dpi/icc/social``; Task 2 las rompe (keyword-only)
y actualiza ``test_no_positional_export_calls`` de forma controlada.
"""

import inspect

CANVAS_LIVE = 1080
PREFS_STALE_SIZE = 1024

_PINNED_KEYWORD_PARAMS = ("size", "format", "quality", "dpi", "icc", "social")


def _set_canvas_1080(window):
    for spn in (window.spn_canvas_w, window.spn_canvas_h):
        spn.blockSignals(True)
        spn.setValue(CANVAS_LIVE)
        spn.blockSignals(False)
    window.refresh()
    preset = window.current_params()
    assert preset.export_size == CANVAS_LIVE == max(preset.canvas_w, preset.canvas_h)
    return preset


def _save_stale_prefs(window, base):
    from app.export_prefs import ExportPrefs, save_prefs

    window.src_name = base
    save_prefs(ExportPrefs(out_dir=str(window.out_dir), base=base,
                           image=True, size=PREFS_STALE_SIZE,
                           src_name=base),
               window._prefs_path)


def test_quick_uses_live_canvas_not_prefs_size(window, qt_app, monkeypatch):
    """Quick con canvas cambiado exporta el canvas vivo, no prefs viejas."""
    from app.ui import export_flow as ef

    _set_canvas_1080(window)
    _save_stale_prefs(window, "quick1080")
    captured = {}
    monkeypatch.setattr(window, "_run_export",
                        lambda *a, **k: captured.update(k))
    ef.export(window, quick=True)
    assert captured, "quick debe llamar a _run_export sin abrir dialogo"
    assert captured["size"] == CANVAS_LIVE
    assert captured["size"] != PREFS_STALE_SIZE


def test_dialog_ignores_prefs_size(window, qt_app, monkeypatch):
    """El dialogo propone el canvas vivo aunque prefs.size sea viejo."""
    from PySide6.QtWidgets import QDialog

    from app.ui import export_flow as ef
    from app.ui.export_dialog import ExportDialog

    _set_canvas_1080(window)
    _save_stale_prefs(window, "dlg1080")
    seen = {}

    class _CaptureDialog:
        DialogCode = QDialog.DialogCode

        def __init__(self, *a, **k):
            seen["args"] = a
            seen["kwargs"] = k

        def exec(self):
            return QDialog.DialogCode.Rejected  # solo importa el init

        def deleteLater(self):
            pass

    monkeypatch.setattr("app.ui.export_dialog.ExportDialog", _CaptureDialog)
    ef.export(window, quick=False)
    assert seen, "el dialogo debe construirse"
    assert seen["kwargs"]["size"] == CANVAS_LIVE
    assert seen["kwargs"]["size"] != PREFS_STALE_SIZE

    from PIL import Image

    from tests.conftest import close_dialog

    dlg = ExportDialog(Image.new("RGB", (64, 64), (90, 60, 140)),
                       {"ratio": "1:1"}, size=CANVAS_LIVE)
    try:
        assert f"{CANVAS_LIVE}×{CANVAS_LIVE} (from CANVAS)" in dlg.lbl_dims.text()
    finally:
        close_dialog(dlg)


def _positional_params(fn, names):
    sig = inspect.signature(fn)
    out = []
    for name in names:
        param = sig.parameters.get(name)
        if param is not None and param.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD):
            out.append(name)
    return out


def test_no_positional_export_calls():
    """PIN pre-T2 (nombre = objetivo T2): hoy las 4 firmas SI aceptan
    posicionales para size/format/quality/dpi/icc/social.

    Task 2 las migra a keyword-only y actualiza este test de forma
    controlada; si este test falla tras T2, es la ruptura aprobada (D2).
    """
    import app.services.export_service as es
    import app.ui.export_flow as ef
    from app.ui.export_dialog import ExportDialog

    targets = {
        "run_export": ef.run_export,
        "_run_export_sync": ef._run_export_sync,
        "export_full": es.export_full,
        "ExportDialog": ExportDialog.__init__,
    }
    still_positional = {name: _positional_params(fn, _PINNED_KEYWORD_PARAMS)
                        for name, fn in targets.items()}
    assert still_positional == {name: list(_PINNED_KEYWORD_PARAMS)
                                for name in targets}, (
        "firmas que aun aceptan posicionales para "
        f"size/format/quality/dpi/icc/social: {still_positional} "
        "(T2: migrar a keyword-only y actualizar este pin)")
