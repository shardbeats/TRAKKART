"""Batch flow: folder dialog + threaded worker + progress + sync runner.

State (`_batch_worker/_cancel/_start/_out`) and widgets stay on MainWindow;
this module holds the behavior. The window keeps `run_batch_dialog()` /
`run_batch()` / `cancel_batch()` / `run_batch_sync()` / `_on_batch_*()` by
delegation. `run_batch_with_input` / `_on_drop_folder` (drag&drop glue that
ends in a batch) live here too.
"""

from __future__ import annotations


def _dialog_cls():
    # Class is resolved in the main_window namespace (no direct import)
    # so tests can substitute it (monkeypatch MW.BatchDialog).
    from app.ui import main_window as _mw

    return _mw.BatchDialog


def run_batch_dialog(win) -> None:
    """Single validated dialog, no two blind dialogs in a row."""
    from dataclasses import replace

    from app.canvas import doc_dimensions

    BatchDialog = _dialog_cls()

    preset = win.current_params()
    canvas_size = None
    if win.src is not None:
        try:
            from app.canvas import to_canvas

            canvas = to_canvas(
                win.src, ratio=win.cmb_ratio.currentText(), mode=win.cmb_crop.currentText(),
                fx=float(win.crop_fx), fy=float(win.crop_fy), zoom=float(win.crop_zoom),
                canvas_w=int(getattr(preset, "canvas_w", 0) or 0),
                canvas_h=int(getattr(preset, "canvas_h", 0) or 0),
            )
            canvas_size = (canvas.width, canvas.height)
        except Exception:  # noqa: BLE001
            canvas_size = None
    doc_w, doc_h = doc_dimensions(preset.ratio, preset.export_size,
                                  int(getattr(preset, "canvas_w", 0) or 0),
                                  int(getattr(preset, "canvas_h", 0) or 0))
    dlg = BatchDialog(
        in_dir="", out_dir=str(win.out_dir), jobs=int(win.spn_jobs.value()),
        vector_export=bool(preset.vector_export), vector_cell=int(preset.vector_cell),
        vector_black=bool(getattr(preset, "vector_black", False)),
        gif_export=bool(preset.gif_export), gif_frames=int(preset.gif_frames),
        gif_mode=preset.gif_mode, gif_fps=int(getattr(preset, "gif_fps", 8)),
        gif_pingpong=bool(getattr(preset, "gif_pingpong", False)),
        canvas_size=canvas_size,
        doc_w=doc_w, doc_h=doc_h,
        format=str(preset.export_format),
        quality=int(preset.export_quality), parent=win)
    if dlg.exec() != dlg.DialogCode.Accepted:
        return
    src, dst, jobs = dlg.paths()
    outs = dlg.output_options()
    seed_mode = str(outs.get("seed_mode", "off") or "off")
    win._batch_zip = bool(outs.get("bundle_zip", False))
    preset = replace(
        preset, vector_export=outs["vector_export"], vector_cell=outs["vector_cell"],
        vector_black=bool(outs.get("vector_black", False)),
        gif_export=outs["gif_export"], gif_frames=outs["gif_frames"],
        gif_mode=outs["gif_mode"], gif_fps=outs.get("gif_fps", 8),
        gif_size=outs.get("gif_size", 1200),
        gif_pingpong=outs.get("gif_pingpong", False),
        canvas_w=outs.get("canvas_w", doc_w), canvas_h=outs.get("canvas_h", doc_h),
        export_size=outs["export_size"],
        export_format=outs["export_format"], export_quality=outs["export_quality"])
    win.run_batch(src, dst, jobs=jobs, preset=preset, seed_mode=seed_mode)


def _worker_cls():
    # Same as _dialog_cls: resolvable via MW for test stubs.
    from app.ui import main_window as _mw

    return _mw.BatchWorker


def run_batch(win, src, dst, jobs: int | None = None, preset=None,
              seed_mode: str = "off") -> None:
    import time
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    BatchWorker = _worker_cls()

    try:
        from app.ui import video_controller as _vc

        _vc.cancel(win)
    except Exception:  # noqa: BLE001
        pass
    if win._batch_worker is not None and win._batch_worker.isRunning():
        return
    try:
        preset = preset or win.current_params()
        preset.validate()
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Invalid preset:\n{e}")
        return
    win._batch_cancel[0] = False
    win._batch_start = time.time()
    win._batch_out = Path(dst)
    win._batch_worker = BatchWorker(
        src, dst, preset, store=win.store,
        jobs=int(jobs) if jobs else int(win.spn_jobs.value()), cancel=win._batch_cancel,
        seed_mode=seed_mode)
    win._batch_worker.progress.connect(win._on_batch_progress)
    win._batch_worker.finished.connect(win._on_batch_finished)
    win._batch_worker.error.connect(win._on_batch_error)
    win.btn_batch.setEnabled(False)
    win.progress.setValue(0)
    win.progress.show()
    win.btn_cancel.show()
    win._batch_worker.start()


def cancel_batch(win) -> None:
    win._batch_cancel[0] = True
    win._status("Cancelling batch...")


def run_batch_sync(win, src, dst) -> list[dict]:
    """Synchronous batch (tests + scripts)."""
    from app.batch import batch_process

    return batch_process(src, dst, win.current_params(), store=win.store)


def on_progress(win, done: int, total: int, name: str) -> None:
    import time

    win.progress.setValue(int(done / total * 100) if total else 100)
    elapsed = time.time() - (win._batch_start or time.time())
    fps = done / elapsed if elapsed > 0 else 0.0
    if fps > 0:
        eta = (total - done) / fps
        m, s = divmod(int(eta), 60)
        h, m = divmod(m, 60)
        eta_str = f"{h}h {m}m {s}s" if h > 0 else f"{m}m {s}s"
    else:
        eta_str = "…"
    short = name if len(name) <= 24 else name[:21] + "…"
    win._status(f"Batch {done}/{total} · {fps:.1f} img/s · ETA {eta_str} · {short}")


def _batch_warning(results: list[dict]) -> str:
    """First per-file warning from the run (empty when there is none).

    `bg_mode="image"` cannot carry the session image into a batch, so every
    rendered file reports the same fallback; the summary shows it once.
    """
    for r in results or []:
        w = str((r or {}).get("warning", "") or "")
        if w:
            return w
    return ""


def on_finished(win, results: list[dict]) -> None:
    from PySide6.QtWidgets import QMessageBox

    win.btn_batch.setEnabled(True)
    win.progress.hide()
    win.btn_cancel.hide()
    ok = sum(1 for r in results if r["status"] == "ok")
    sk = sum(1 for r in results if r["status"] == "skipped")
    er = sum(1 for r in results if r["status"] == "error")
    cancelled = " (cancelled)" if win._batch_cancel[0] else ""
    where = f" → {win._batch_out}" if win._batch_out else ""
    zipped = ""
    if getattr(win, "_batch_zip", False) and not cancelled and win._batch_out:
        try:
            from app.pack import bundle_zip

            dest = bundle_zip(win._batch_out)
            zipped = f" · zipped: {dest.name}"
        except Exception as e:  # noqa: BLE001
            zipped = f" · zip failed: {e}"
    win._batch_zip = False
    warn = _batch_warning(results)
    note = f" · {warn}" if warn else ""
    win._status(f"Batch done: {ok} ok, {sk} skipped, {er} errors{cancelled}{where}{zipped}{note}")
    detail = f"Batch done:\n{ok} ok, {sk} skipped, {er} errors{cancelled}.{where}{zipped}"
    if warn:
        detail += f"\n\nWarning: {warn}"
    QMessageBox.information(win, "TRAKKART", detail)


def on_error(win, msg: str) -> None:
    from PySide6.QtWidgets import QMessageBox

    from app.log import friendly_message, split_report_tag

    win.btn_batch.setEnabled(True)
    win.progress.hide()
    win.btn_cancel.hide()
    rid, clean = split_report_tag(msg)
    hint = friendly_message(clean or msg)
    detail = f"Batch error [{rid}]:\n{hint}" if rid else f"Batch error:\n{hint}"
    QMessageBox.warning(win, "TRAKKART", detail)


def run_batch_with_input(win, src) -> None:
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog

    dst = QFileDialog.getExistingDirectory(win, "Output folder")
    if not dst:
        return
    win.run_batch(Path(src), Path(dst))


def on_drop_folder(win, src) -> None:
    """Dropping a folder ONLY processes with the toggle armed + confirmation."""
    from PySide6.QtWidgets import QMessageBox

    from app.batch import EXTS

    if not win.chk_batch_drop.isChecked():
        win._status("Folder received: enable 'Drop folder = batch' or use the Batch button")
        return
    try:
        files = [f for f in src.iterdir() if f.is_file() and f.suffix.lower() in EXTS]
    except OSError as e:
        QMessageBox.warning(win, "TRAKKART", f"Could not read the folder:\n{e}")
        return
    if not files:
        win._status("The folder has no compatible images")
        return
    preset = win.current_params()
    ok = QMessageBox.question(
        win, "Drop batch",
        f"Process {len(files)} images with preset '{preset.name or 'current'}'?\nOutput: {win.out_dir}",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if ok != QMessageBox.StandardButton.Yes:
        win._status("Batch cancelled")
        return
    win.run_batch(src, win.out_dir)
