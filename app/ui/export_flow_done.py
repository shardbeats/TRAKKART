"""Export flow completion: collision/show/estimate/morph-src/done/error.

Group module of the export_flow split (Task H): post-accept collision
check, result dialogs, vector estimate, morph helpers and the worker
slots. `show_exported` is resolved through the `export_flow` facade at
call time so the existing `monkeypatch.setattr(export_flow, ...)` pins
keep working.
"""

from __future__ import annotations


def resolve_collision(win, out_dir, options, want_mp4: bool = False,
                      want_webp: bool = False, want_apng: bool = False, want_tiff: bool = False,
                      want_social: bool = False,
                      want_sep: bool = False,
                      want_sp404: bool = False,
                      want_clip: dict | None = None) -> str | None:
    """Post-accept collision check: "overwrite" | "rename" | None (cancel).

    No collision -> "rename" without asking (rename of a free base is a
    no-op). With collision -> modal listing files, safe default = Rename.
    Module-level so tests can stub it like show_exported.
    """
    from pathlib import Path

    from app.exporter import _unique_base, bundle_filenames, mp4_name, webp_name

    out_dir = Path(out_dir)
    sel = options.selection
    names = bundle_filenames(options, has_vector=bool(sel.vector), has_gif=bool(sel.anim))
    if want_mp4:
        names["video"] = mp4_name(options.base)
    if want_webp:
        names["webp"] = webp_name(options.base)
    if want_apng:
        from app.exporter import apng_name as _apng_name

        names["apng"] = _apng_name(options.base)
    if want_tiff:
        from app.exporter import tiff_name as _tiff_name

        names["tiff"] = _tiff_name(options.base)
    if want_social:
        from app.social import pack_names as _pack_names

        for stem, fname in _pack_names(options.base, options.format).items():
            names[f"social_{stem}"] = fname
    if want_sep:
        # Plate hexes need the render; glob the family's exact files.
        try:
            for i, p in enumerate(sorted(out_dir.glob(f"{options.base}_sep_*.png"))):
                names[f"sep{i}"] = p.name
        except OSError:
            pass
    if want_sp404:
        names["sp404"] = f"{options.base}_sp404.bmp"
    if want_clip:
        try:
            from app.ui.clip_controller import clip_names as _clip_names

            for kind, on in (("gif", want_clip.get("gif")), ("mp4", want_clip.get("mp4")),
                             ("zip", want_clip.get("zip"))):
                if on:
                    names[f"clip_{kind}"] = _clip_names(options.base)[kind]
        except Exception:  # noqa: BLE001
            pass
    try:
        existing = [f for f in names.values() if (out_dir / f).exists()]
    except OSError:
        return "rename"
    if not existing:
        return "rename"
    new_base = _unique_base(out_dir, options.base, list(names.values()))
    listed = "\n".join(f"- {f}" for f in existing[:8])
    if len(existing) > 8:
        listed += f"\n- …and {len(existing) - 8} more"
    from PySide6.QtWidgets import QMessageBox

    msg = QMessageBox(QMessageBox.Icon.Warning, "Name exists",
                      f"These files already exist:\n{listed}\n\n"
                      f"Overwrite them, or save as {new_base}?",
                      QMessageBox.StandardButton.Cancel, win)
    b_over = msg.addButton("Overwrite", QMessageBox.ButtonRole.DestructiveRole)
    b_rename = msg.addButton(f"Rename as {new_base}", QMessageBox.ButtonRole.ActionRole)
    msg.setDefaultButton(b_rename)
    msg.exec()
    clicked = msg.clickedButton()
    if clicked is b_over:
        return "overwrite"
    if clicked is b_rename:
        return "rename"
    return None


_SKIP_LABELS = {
    "image": "image", "thumb_1080p": "1080p thumb", "vector": "SVG",
    "anim": "GIF", "webp": "WebP", "apng": "APNG", "video": "MP4",
    "tiff": "TIFF", "sp404": "SP-404",
}


def skipped_note(skipped) -> str:
    """Human names of the outputs the export did not write ('' if none).

    `skipped` is `export_full`'s key list ("anim", "webp", ...). The old
    bool is tolerated (it only reaches here on the exists/skip path).
    """
    if not skipped:
        return ""
    if not isinstance(skipped, (list, tuple, set)):
        return "some outputs"
    labels: list[str] = []
    for key in skipped:
        k = str(key)
        if k.startswith("social_"):
            label = "social " + k.split("_", 1)[1]
        elif k.startswith("sep_"):
            label = "separation " + k.split("_", 1)[1]
        else:
            label = _SKIP_LABELS.get(k, k)
        if label not in labels:
            labels.append(label)
    return ", ".join(labels)


def _clean_notes(notify) -> list[str]:
    """Non-blank compression notes (never None downstream)."""
    try:
        return [str(n) for n in (notify or []) if str(n).strip()]
    except TypeError:
        return []


def status_tail(note: str, notify=None) -> str:
    """One-line export status suffix: skipped keys + compression notes."""
    bits = []
    if note:
        bits.append(f"skipped: {note}")
    bits.extend(_clean_notes(notify))
    return f" ({' · '.join(bits)})" if bits else ""


def show_exported(win, out_dir, names: list[str], note: str = "",
                  notify=None) -> None:
    """Exported dialog with a 'Show in folder' action (module-level for tests).

    `note` names the parts skipped (budget/exists) so the result is honest
    without a second modal. `notify` appends the compression step notes
    (fallback/missed-target) to the same text: every skip/fallback/
    missed-target surfaces here AND in one `win._status(...)` line at the
    call site — never log-only. Tests stub this like QMessageBox.information.
    """
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QMessageBox

    text = "Exported:\n" + "\n".join(names)
    if note:
        text += f"\n\nSkipped: {note}"
    for line in _clean_notes(notify):
        text += f"\n{line}"
    msg = QMessageBox(QMessageBox.Icon.Information, "TRAKKART",
                      text,
                      QMessageBox.StandardButton.Close, win)
    show_btn = msg.addButton("Show in folder", QMessageBox.ButtonRole.ActionRole)
    msg.exec()
    if msg.clickedButton() is show_btn:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_dir)))


def estimate_vector_cells(win, preset) -> tuple[int, int] | None:
    """Estimated SVG cells for the dialog plan (cheap, no dither)."""
    if win.src is None:
        return None
    try:
        from app.vector import doc_vector_grid

        return doc_vector_grid(win.src, preset)
    except Exception:  # noqa: BLE001
        return None


def _morph_imgs(win) -> list | None:
    """Chain entries (with per-image crop) for morph export (None = dissolve)."""
    try:
        from app.ui import params_controller as _par

        chain = _par.morph_chain_data(win)
        if chain:
            return chain
        single = getattr(win, "morph_src", None)
        return [single] if single is not None else None
    except Exception:  # noqa: BLE001
        return None


def morph_src_for_mode(win, mode: str) -> list | None:
    """Session chain only feeds particle modes; anything else ignores it.

    Without this gate a stale MORPH playlist leaks into mix/phase/hue
    exports (the engine ignores img_b there today, but the export must
    not depend on that coincidence).
    """
    if str(mode) not in ("dissolve", "morph"):
        return None
    return _morph_imgs(win)


def _snapshot_morph(src_list):
    """Copy morph chain entries so the worker never touches live images."""
    if not src_list:
        return src_list
    out = []
    for entry in src_list:
        if isinstance(entry, dict):
            img = entry.get("img")
            try:
                cp = img.copy() if img is not None else None
            except Exception:  # noqa: BLE001
                cp = img
            out.append({**entry, "img": cp} if cp is not None else entry)
        else:
            try:
                out.append(entry.copy())
            except Exception:  # noqa: BLE001
                out.append(entry)
    return out


def _reset_export_progress(win) -> None:
    """Restore the shared action-bar after a background export."""
    bar = getattr(win, "progress", None)
    if bar is None:
        return
    try:
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.hide()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._export_progress_t0 = None
    except Exception:  # noqa: BLE001
        pass


def on_export_done(win, paths: dict, skipped, base: str, out_dir,
                   notify=None) -> None:
    """Export worker success slot (GUI thread): dialogs + status + cleanup."""
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    from app.ui import export_flow as _ef
    from app.ui.thread_safe import retire

    w = getattr(win, "_export_worker", None)
    win._export_worker = None
    retire(w)  # the emit happens inside run(): never drop a live QThread
    _reset_export_progress(win)
    if skipped and not paths:
        QMessageBox.information(
            win, "TRAKKART",
            f"Skipped: {base} already exists (policy: skip).")
        win._status(f"Export skipped (exists): {base}")
        return
    note = skipped_note(skipped)
    notes = _clean_notes(notify)
    _ef.show_exported(win, Path(out_dir).resolve(),
                      [p.name for p in paths.values()], note, notify=notes)
    win._status(f"Exported to {Path(out_dir).resolve()}{status_tail(note, notes)}")


def on_export_error(win, msg: str) -> None:
    """Export worker error slot (GUI thread): report + cleanup."""
    from app.ui.thread_safe import retire

    w = getattr(win, "_export_worker", None)
    win._export_worker = None
    retire(w)
    _reset_export_progress(win)
    win._report_error("Export error", msg)


__all__ = ["resolve_collision", "show_exported", "status_tail",
           "estimate_vector_cells",
           "_morph_imgs", "morph_src_for_mode", "_snapshot_morph",
           "on_export_done", "on_export_error"]
