"""R1 Task 2: firma keyword-only unica + canvas vivo (ruptura D2 aplicada).

Canvas vivo manda: prefs con ``size=1024`` + canvas 1080 -> quick y dialogo
dan 1080 (el dialogo muestra ``1080×1080 (from CANVAS)``).
Firmas: ``run_export``, ``_run_export_sync``, ``export_full``,
``ExportWorker`` y ``ExportDialog`` son keyword-only tras el prefijo
posicional (win / src+preset+out_dir / img+meta) y comparten el mismo
orden unificado (``size, format, quality, mp4, mp4_size, webp, apng,
tiff, social, dpi, icc, sep, sep_trap, sp404``).
"""

import inspect

CANVAS_LIVE = 1080
PREFS_STALE_SIZE = 1024

_PINNED_KEYWORD_PARAMS = ("size", "format", "quality", "dpi", "icc", "social")

_UNIFIED_TAIL = ("size", "format", "quality", "mp4", "mp4_size", "webp",
                 "apng", "tiff", "social", "dpi", "icc", "sep",
                 "sep_trap", "sp404")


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


def _keyword_only_params(fn, names):
    sig = inspect.signature(fn)
    return [name for name in names
            if sig.parameters.get(name) is not None
            and sig.parameters[name].kind is inspect.Parameter.KEYWORD_ONLY]


def _tail_order(fn):
    names = [p.name for p in inspect.signature(fn).parameters.values()]
    return [n for n in names if n in _UNIFIED_TAIL]


def test_no_positional_export_calls():
    """Ruptura D2 aplicada: las 5 firmas son keyword-only tras su prefijo
    y comparten el orden unificado (size ... sp404).

    Prefijos posicionales que se quedan: ``win`` (run_export,
    _run_export_sync), ``src/preset/out_dir`` (export_full,
    ExportWorker) e ``img/meta`` (ExportDialog).
    """
    import app.services.export_service as es
    import app.ui.export_flow as ef
    from app.ui.export_dialog import ExportDialog
    from app.ui.workers import ExportWorker

    targets = {
        "run_export": ef.run_export,
        "_run_export_sync": ef._run_export_sync,
        "export_full": es.export_full,
        "ExportWorker": ExportWorker.__init__,
        "ExportDialog": ExportDialog.__init__,
    }
    not_keyword = {name: [n for n in _PINNED_KEYWORD_PARAMS
                          if n not in _keyword_only_params(fn, _PINNED_KEYWORD_PARAMS)]
                   for name, fn in targets.items()}
    assert not_keyword == {name: [] for name in targets}, (
        "parametros que aun aceptan posicionales: "
        f"{not_keyword} (T2: todo keyword-only)")
    bad_order = {name: _tail_order(fn)
                 for name, fn in targets.items()
                 if _tail_order(fn) != list(_UNIFIED_TAIL)}
    assert bad_order == {}, (
        f"orden unificado roto (size ... sp404): {bad_order}")
