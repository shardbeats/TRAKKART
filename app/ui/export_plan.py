"""Export plan section: base inputs + live plan + weights + readiness.

Owns the "carpeta/base" inputs (file name, folder, document size, format,
quality, DPI), the "Files to write" plan list with weight estimates, the
collision counting, and the distributor-readiness hints. ``ExportDialog``
builds nothing here itself; it calls the builders below and delegates
``_refresh_plan`` / ``_sync_distro_label`` to this module.
"""

from __future__ import annotations

from pathlib import Path


def fmt_size(n: int) -> str:
    """Human weight for the plan list (``_fmt_size`` canonical home)."""
    if n >= 1024 * 1024:
        return f"~{n / (1024 * 1024):.1f}MB"
    if n >= 1024:
        return f"~{n // 1024}KB"
    return f"~{n}B"


def build_base_section(dlg, col, *, base: str, out_dir, size: int,
                       format: str, quality: int, dpi: int, icc: bool) -> None:
    """File name + folder + document + format/quality/DPI rows."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QCheckBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPushButton,
        QSpinBox,
    )

    from app.exporter import MAX_SIDE, MIN_SIDE
    from app.ui.dialog_fields import build_folder_row, build_format_quality
    from app.ui.panels.widgets import hlab

    # -- file name (dedicated section: base + reset + sanitized preview) --
    hlab(col, "File name:")
    name_row = QHBoxLayout()
    dlg._init_base = base
    dlg.edit_base = QLineEdit(base)
    dlg.edit_base.setPlaceholderText("trakkart_cover")
    dlg.edit_base.setToolTip("Base for every file: unsafe characters become _")
    dlg.edit_base.textChanged.connect(dlg._refresh_plan)
    name_row.addWidget(dlg.edit_base, 1)
    dlg.btn_name_reset = QPushButton("Reset")
    dlg.btn_name_reset.setToolTip("Restore the initial name")
    dlg.btn_name_reset.clicked.connect(lambda: dlg.edit_base.setText(dlg._init_base))
    name_row.addWidget(dlg.btn_name_reset)
    col.addLayout(name_row)
    dlg.lbl_basename = QLabel()
    dlg.lbl_basename.setWordWrap(True)
    dlg.lbl_basename.setObjectName("subtitleLabel")
    col.addWidget(dlg.lbl_basename)
    # -- destination --
    dest_row, dlg.edit_dir, dlg.btn_browse = build_folder_row(
        "Folder:", str(out_dir), dlg, on_browse=dlg._browse)
    col.addLayout(dest_row)
    # -- single document: size comes from CANVAS, shown here only --
    dlg._doc_size = max(MIN_SIDE, min(MAX_SIDE, int(size)))
    doc_row = QHBoxLayout()
    doc_row.addWidget(QLabel("Document:"))
    dlg.lbl_dims = QLabel()
    dlg.lbl_dims.setMinimumWidth(130)
    dlg.lbl_dims.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    dlg.lbl_dims.setToolTip("Main image renders at the CANVAS document size")
    doc_row.addWidget(dlg.lbl_dims, 1)
    col.addLayout(doc_row)
    # -- format (extension rules like classic editors; here the combo) --
    fmt_row = QHBoxLayout()
    fmt_row.addWidget(QLabel("Format:"))
    dlg.cmb_format, dlg.spn_quality = build_format_quality(format, quality)
    dlg.cmb_format.setToolTip("PNG: lossless, ideal dither · JPG: small, artifacts · WebP: small, modern")
    dlg.cmb_format.currentTextChanged.connect(dlg._refresh_plan)
    fmt_row.addWidget(dlg.cmb_format, 1)
    fmt_row.addWidget(QLabel("Quality:"))
    dlg.spn_quality.setToolTip("Quality for JPG/WebP (PNG ignores it)")
    dlg.spn_quality.valueChanged.connect(dlg._refresh_plan)
    fmt_row.addWidget(dlg.spn_quality)
    col.addLayout(fmt_row)
    dlg.chk_lossless = QCheckBox("Lossless (force PNG)")
    dlg.chk_lossless.setToolTip("Ignores format combo: exports main + thumb as PNG")
    dlg.chk_lossless.setChecked(False)
    dlg.chk_lossless.stateChanged.connect(dlg._on_lossless)
    dlg.chk_icc = QCheckBox("Embed sRGB ICC")
    dlg.chk_icc.setChecked(bool(icc))
    dlg.chk_icc.setToolTip("Embeds the sRGB profile in JPG/PNG/WebP/TIFF (off = byte-identical files)")
    # -- resolution tags (print; distributors ignore DPI, RISO does not) --
    dpi_row = QHBoxLayout()
    dpi_row.addWidget(QLabel("DPI:"))
    dlg.spn_dpi = QSpinBox()
    dlg.spn_dpi.setRange(72, 600)
    dlg.spn_dpi.setValue(max(72, min(600, int(dpi or 300))))
    dlg.spn_dpi.setFixedWidth(80)
    dlg.spn_dpi.setToolTip("Resolution tags on JPG/PNG/TIFF + separations + metadata")
    dlg.spn_dpi.valueChanged.connect(dlg._refresh_plan)
    dpi_row.addWidget(dlg.spn_dpi)
    dpi_row.addWidget(QLabel("(tags only: pixels never change)"))
    dpi_row.addStretch()
    col.addLayout(dpi_row)


def build_results_section(dlg, col) -> None:
    """Distro hints + collision policy + plan list + totals."""
    from PySide6.QtWidgets import QLabel, QListWidget

    from app.ui.panels.widgets import hlab

    # -- distributor readiness (honest hints, nothing blocked) --
    dlg.lbl_distro = QLabel()
    dlg.lbl_distro.setWordWrap(True)
    dlg.lbl_distro.setObjectName("subtitleLabel")
    col.addWidget(dlg.lbl_distro)
    # -- collision: always rename (never lose a file) --
    dlg.lbl_policy = QLabel("Existing files are kept: repeats save as name_2, name_3…")
    dlg.lbl_policy.setWordWrap(True)
    dlg.lbl_policy.setObjectName("subtitleLabel")
    col.addWidget(dlg.lbl_policy)
    # -- plan (classic editors show estimated size: here the list + ~weight) --
    hlab(col, "Files to write:")
    dlg.list_files = QListWidget()
    dlg.list_files.setMinimumHeight(140)
    dlg.list_files.setMaximumHeight(220)
    dlg.list_files.setAccessibleName("Files to write")
    col.addWidget(dlg.list_files, 1)
    dlg.lbl_total = QLabel()
    col.addWidget(dlg.lbl_total)
    dlg.lbl_exists = QLabel()
    dlg.lbl_exists.setWordWrap(True)
    dlg.lbl_exists.setObjectName("subtitleLabel")
    col.addWidget(dlg.lbl_exists)


def current_selection(dlg):
    """Still-output selection from the Stills checkboxes."""
    from app.exporter import ExportSelection

    return ExportSelection(
        image=dlg.chk_image.isChecked(),
        thumb_1080p=dlg.chk_thumb.isChecked(),
        vector=dlg.chk_vector.isChecked(),
        anim=dlg.chk_anim.isChecked(),
        metadata=dlg.chk_meta.isChecked(),
        black_vector=dlg.chk_black.isChecked(),
    )


def current_size(dlg) -> int:
    """Canvas document size (single source; shown, never edited here)."""
    return int(getattr(dlg, "_doc_size", 3000))


def doc_wh(dlg) -> tuple[int, int]:
    """Main render dims from canvas meta + document size."""
    from app.exporter import _main_dims

    try:
        return _main_dims(dlg._meta, current_size(dlg))
    except Exception:  # noqa: BLE001
        s = current_size(dlg)
        return (s, s)


def sync_distro_label(dlg) -> None:
    """Distributor readiness hints (never blocks; honest, not nagging)."""
    try:
        from app.distro import distro_summary, validate_session
        from app.ui.widgets import set_warning

        dw, dh = doc_wh(dlg)
        fmt = "png" if dlg.chk_lossless.isChecked() else dlg.cmb_format.currentText()
        try:
            sw, sh = dlg._img.size
        except Exception:  # noqa: BLE001
            sw, sh = 0, 0
        checks = validate_session(dw, dh, fmt, sw, sh, int(dlg.spn_quality.value()))
        ok, summary = distro_summary(checks)
        bad = [c.hint for c in checks if not c.ok and c.hint]
        dlg.lbl_distro.setText("Distro 3000: ✓ ready" if ok
                               else "Distro 3000: " + " · ".join(bad[:2]))
        set_warning(dlg.lbl_distro, not ok)
        dlg.lbl_distro.setToolTip(summary)
    except Exception:  # noqa: BLE001
        pass


def _is_checked(dlg, name: str) -> bool:
    """Read a dialog checkbox defensively (missing/disabled never raises)."""
    chk = getattr(dlg, name, None)
    try:
        return bool(chk is not None and chk.isChecked())
    except Exception:  # noqa: BLE001
        return False


def _list_budget_note(n_frames: int, w: int, h: int) -> str:
    """Warn up front when GIF/WebP/APNG can't build their frame list.

    The MP4 streams on its own and the export skips those formats, so
    this never blocks the export: it says what will be omitted before the
    (possibly long) render starts, instead of failing at the very end.
    """
    try:
        from app.gif import GIF_LIST_MAX, MAX_GIF_PIXELS

        n = int(n_frames)
        w, h = max(1, int(w)), max(1, int(h))
    except Exception:  # noqa: BLE001
        return ""
    if n > int(GIF_LIST_MAX):
        return (f"⚠ List formats: {n}f > {GIF_LIST_MAX}f max — "
                "GIF/WebP/APNG will be skipped; MP4 still exports.")
    total = n * w * h
    if total > int(MAX_GIF_PIXELS):
        gb = total * 4 / 1_000_000_000
        return (f"⚠ List formats: ~{gb:.1f}GB for {n}f at {w}×{h} "
                f"(budget {MAX_GIF_PIXELS // 1_000_000}MP) — "
                "GIF/WebP/APNG will be skipped; MP4 still exports.")
    return ""


def _particle_gif_plan(dlg, go_d) -> tuple:
    """Return (transition frames, forms) for dissolve/morph, else (None, None)."""
    try:
        mode = str(go_d.get("mode", "both"))
        if mode in ("dissolve", "morph") and getattr(dlg, "_preset", None) is not None:
            from app.gif import MAX_TOTAL_FRAMES, plan_dissolve

            preset = getattr(dlg, "_preset", None)
            hold = float(getattr(preset, "dissolve_hold", 0.0) or 0.0)
            plan = plan_dissolve(int(go_d["frames"]),
                                 1, max(2, min(60, int(go_d.get("fps", 8)))),
                                 hold, None, cap=MAX_TOTAL_FRAMES)
            return int(plan["n_trans"]), 2
    except Exception:  # noqa: BLE001
        pass
    return None, None


def _build_still_plan(dlg, go_d, gif_trans, gif_forms) -> list:
    """Update canvas/base labels and return the still-export plan rows."""
    try:
        from app.canvas import output_budget_note, output_megapixels
        from app.exporter import ExportOptions, plan_export, sanitize_base
        from app.ui.widgets import set_warning

        w, h = doc_wh(dlg)
        note = output_budget_note(w, h)
        if not dlg._still_enabled:
            dlg.lbl_dims.setText("— (clip only, no stills)")
            dlg.lbl_dims.setToolTip("Open a still to enable the document outputs")
            set_warning(dlg.lbl_dims, False)
        else:
            dlg.lbl_dims.setText(f"{w}×{h} (from CANVAS)")
            dlg.lbl_dims.setToolTip("Main image renders at the CANVAS document size")
        if note and dlg._still_enabled:
            dlg.lbl_dims.setText(
                f"{w}×{h} (from CANVAS) · ⚠ {output_megapixels(w, h):g} MP")
            dlg.lbl_dims.setToolTip(
                "Main image renders at the CANVAS document size\n" + note)
        set_warning(dlg.lbl_dims, bool(note))
        safe = sanitize_base(dlg.edit_base.text().strip() or "cover")
        dlg.lbl_basename.setText(f"Files start with: {safe}")
        opts = ExportOptions(
            base=dlg.edit_base.text().strip() or "cover",
            selection=current_selection(dlg),
            overwrite="rename",
            size=current_size(dlg),
            format=dlg.cmb_format.currentText(),
            quality=int(dlg.spn_quality.value()),
            dpi=int(dlg.spn_dpi.value()),
            icc=bool(dlg.chk_icc.isChecked()),
        )
        if not dlg._still_enabled or dlg._img is None:
            return []  # clip-only: no still files planned
        return plan_export(
            dlg._img, opts, meta=dlg._meta,
            has_vector=True, has_gif=True,
            extra={"vector_cells": dlg._vector_cells or (0, 0),
                   "gif_frames": int(go_d["frames"]),
                   "gif_size": int(go_d["size"]),
                   "gif_compress": str(go_d.get("gif_compress", "off")),
                   "gif_trans": gif_trans, "gif_forms": gif_forms},
        )
    except ValueError:
        return []


def _append_mp4_row(dlg) -> tuple:
    """Append the MP4 plan row; return (filename, estimate, readiness hint)."""
    if not (dlg.chk_mp4.isChecked() and dlg._video_ok):
        return "", 0, ""
    mp4_fname = ""
    mp4_hint = ""
    est = 0
    try:
        dw, dh = doc_wh(dlg)
        go = dlg._gif_opts()
        nf = int(go["frames"])
        fps_m = max(2, min(60, int(go.get("fps", 8))))
        mode_m = str(go.get("mode", "both"))
        total_m = nf
        n_trans_m = min(64, max(2, nf))
        if mode_m in ("dissolve", "morph") and getattr(dlg, "_preset", None) is not None:
            try:
                from app.gif import MAX_MP4_FRAMES, plan_dissolve

                p = getattr(dlg, "_preset", None)
                hold_m = float(getattr(p, "dissolve_hold", 0.0) or 0.0)
                # Chain length unknown here (session-only); 1 segment
                # is the conservative estimate for the plan line.
                # Hold-manda: derived total, no Length target.
                plan_m = plan_dissolve(nf, 1, fps_m, hold_m,
                                       None, cap=MAX_MP4_FRAMES)
                total_m = int(plan_m["total"])
                n_trans_m = int(plan_m["n_trans"])
            except Exception:  # noqa: BLE001
                total_m = nf
        from app.gif import estimate_mp4, mp4_dims_exact
        from app.exporter import mp4_name, sanitize_base as _san

        mw, mh = mp4_dims_exact(dw, dh, str(go.get("mp4_size", "1080p")))
        est = estimate_mp4(mw, mh, n_trans_m, max(0, total_m - n_trans_m))
        mp4_fname = mp4_name(_san(dlg.edit_base.text().strip() or "cover"))
        dlg.list_files.addItem(f"{mp4_fname}  ({fmt_size(est)} · {mw}×{mh})")
        if est > 400 * 1024 * 1024:
            mp4_hint = (f"⚠ MP4 ~{fmt_size(est)} — heavy: pick 720p, "
                        "30fps, less Hold or fewer frames.")
        elif est > 100 * 1024 * 1024:
            mp4_hint = (f"MP4 ~{fmt_size(est)} — consider 720p / "
                        "30fps / less Hold.")
        # Spotify strictness (9:16 exact + 720-1080 tall + 3-8s):
        # the plan ships snapped dims (mw×mh), so the note only
        # explains what snapping changed and what is still off.
        actual_m = total_m / max(1, fps_m)
        if abs(dw / max(1, dh) - 9 / 16) < 0.01:
            from app.canvas import is_exact_ratio as _is_exact

            try:
                doc_exact = bool(_is_exact(dw, dh, "9:16"))
            except Exception:  # noqa: BLE001
                doc_exact = True
            notes_916: list[str] = []
            if not doc_exact:
                notes_916.append(
                    f"inexact doc — MP4 ships snapped exact "
                    f"({mw}×{mh}); SPOTIFY_916 (576×1024) + "
                    f"MP4 Canvas is exact end to end.")
            if mh < 720 or mh > 1080:
                notes_916.append(
                    f"MP4 is {mh}px tall — Spotify wants "
                    f"720-1080 (Canvas keeps the doc height).")
            if actual_m < 3.0 or actual_m > 8.0:
                notes_916.append("out of the Spotify 3–8s window.")
            if notes_916:
                note = "· 9:16 Spotify: " + " ".join(notes_916)
                mp4_hint = f"{mp4_hint} {note}" if mp4_hint else note
    except Exception:  # noqa: BLE001
        pass
    return mp4_fname, est, mp4_hint


def _append_animated_image_row(dlg, kind: str, gif_trans, gif_forms) -> tuple:
    """Append the WebP or APNG plan row; return (filename, estimate)."""
    if not getattr(dlg, f"chk_{kind}").isChecked():
        return "", 0
    fname = ""
    est = 0
    try:
        from app.exporter import apng_name, sanitize_base, webp_name
        from app.gif import estimate_apng, estimate_webp

        dw, dh = doc_wh(dlg)
        if gif_trans is None:
            go = dlg._gif_opts()
            n_trans, forms = int(go["frames"]), 0
        else:
            n_trans, forms = gif_trans, gif_forms
        if kind == "webp":
            est = estimate_webp(n_trans, dw, dh, forms)
            fname = webp_name(sanitize_base(dlg.edit_base.text().strip() or "cover"))
        else:
            est = estimate_apng(n_trans, dw, dh, forms)
            fname = apng_name(sanitize_base(dlg.edit_base.text().strip() or "cover"))
        dlg.list_files.addItem(f"{fname}  ({fmt_size(est)} · {dw}×{dh})")
    except Exception:  # noqa: BLE001
        pass
    return fname, est


def _append_tiff_row(dlg) -> tuple:
    """Append the TIFF plan row; return (filename, estimate)."""
    if not dlg.chk_tiff.isChecked():
        return "", 0
    fname = ""
    est = 0
    try:
        from app.exporter import estimate_tiff, sanitize_base, tiff_name

        dw, dh = doc_wh(dlg)
        est = estimate_tiff(dw, dh)
        fname = tiff_name(sanitize_base(dlg.edit_base.text().strip() or "cover"))
        dlg.list_files.addItem(f"{fname}  ({fmt_size(est)} · {dw}×{dh} LZW)")
    except Exception:  # noqa: BLE001
        return "", 0
    return fname, est


def _append_social_rows(dlg) -> tuple:
    """Append the social-pack rows; return (estimate, file count)."""
    if not dlg.chk_social.isChecked():
        return 0, 0
    try:
        from app.exporter import sanitize_base
        from app.social import estimate_pack, pack_names

        fmt_eff = "png" if dlg.chk_lossless.isChecked() else dlg.cmb_format.currentText()
        base_eff = sanitize_base(dlg.edit_base.text().strip() or "cover")
        est = estimate_pack(fmt_eff, int(dlg.spn_quality.value()))
        for stem, fname in pack_names(base_eff, fmt_eff).items():
            dlg.list_files.addItem(f"{fname}  ({stem})")
        dlg.list_files.addItem(f"3 social files  ({fmt_size(est)} total)")
        return est, 3
    except Exception:  # noqa: BLE001
        return 0, 0


def _append_sep_row(dlg) -> tuple:
    """Append the separations summary row; return (estimate, file count)."""
    if not dlg.chk_sep.isChecked():
        return 0, 0
    # R9: plate hexes need the render (SOURCE extracts); the plan
    # shows the count line, the post-accept alert lists exact files.
    try:
        from app.exporter import sanitize_base
        from app.separations import estimate_sep, plate_count

        dw, dh = doc_wh(dlg)
        n_plates = plate_count(getattr(dlg, "_preset", None))
        est = estimate_sep(dw, dh, n_plates)
        safe = sanitize_base(dlg.edit_base.text().strip() or "cover")
        trap = " · trap" if dlg.chk_trap.isChecked() else ""
        dlg.list_files.addItem(
            f"{safe}_sep_*.png  ({n_plates} plates{trap} · {fmt_size(est)})")
        return est, 1
    except Exception:  # noqa: BLE001
        return 0, 0


def _append_sp404_row(dlg) -> tuple:
    """Append the SP-404 one-liner row; return (estimate, file count)."""
    if not dlg.chk_sp404.isChecked():
        return 0, 0
    from app.exporter import sanitize_base

    # One 128x64 1-bit BMP of the current still (~1KB); the user
    # renames/organizes it (startup_N / screen_saver_N) by hand.
    safe = sanitize_base(dlg.edit_base.text().strip() or "cover")
    dlg.list_files.addItem(f"{safe}_sp404.bmp (128×64 1-bit · ~1KB)")
    return 2048, 1


def _append_clip_rows(dlg) -> tuple:
    """Append clip output rows; return (names, mp4 warn, track warn, est, count)."""
    clip_names: list[str] = []
    clip_mp4_warn = ""
    clip_track_warn = ""
    total = 0
    count = 0
    full_video_len = None
    short_est = 0
    if getattr(dlg, "_clip_info", None) is None:
        return clip_names, clip_mp4_warn, clip_track_warn, total, count
    try:
        from app.exporter import sanitize_base
        from app.ui.clip_controller import clip_names as _clip_names

        safe = sanitize_base(dlg.edit_base.text().strip() or "cover")
        try:
            full_mp4 = bool(
                dlg.chk_clip_full is not None
                and dlg.chk_clip_full.isChecked()
                and dlg.chk_clip_full.isEnabled())
        except Exception:  # noqa: BLE001
            full_mp4 = False
        full_note = ""
        full_est = 0
        full_video_len = None
        if full_mp4:
            try:
                from app.clip import clip_full_length
                from app.gif import estimate_clip_mp4

                ci = dlg._clip_info
                plan = clip_full_length(str(ci.get("path", "")),
                                        float(ci.get("start_s", 0.0) or 0.0))
                total_f = plan["total_frames"]
                try:
                    fps_f = max(2, min(60, int(dlg.spn_clip_fps.value())))
                except Exception:  # noqa: BLE001
                    fps_f = 24
                if total_f:
                    full_video_len = total_f / max(1, fps_f)
                noise = dlg._clip_noise()
                cw, ch_ = dlg._clip_est_wh()
                full_est = (estimate_clip_mp4(cw, ch_, total_f or 0, noise,
                                              dlg._clip_q())
                            if total_f else 0)
                res_tag = "source" if dlg._clip_res() == "source" else "720p"
                q_tag = f"q{dlg._clip_q()}"
                full_note = (f"full {total_f}f"
                             if total_f is not None else "full length")
                full_note += f", {res_tag}, {q_tag}"
                if full_est:
                    full_note += f", {fmt_size(full_est)}"
                if plan.get("capped"):
                    full_note += ", capped 3600f"
            except Exception:  # noqa: BLE001
                full_note = "full length"
        for kind, want in (("gif", dlg.chk_clip_gif.isChecked()),
                           ("mp4", dlg.chk_clip_mp4.isChecked() and dlg._video_ok),
                           ("zip", dlg.chk_clip_zip.isChecked())):
            if want:
                fname = _clip_names(safe)[kind]
                clip_names.append(fname)
                if kind == "mp4":
                    if full_mp4:
                        dlg.list_files.addItem(
                            f"{fname}  ({full_note}, streaming, rendered at export)")
                        total += full_est
                    else:
                        short_est = dlg._clip_short_mp4_est()
                        if short_est:
                            res_tag = ("source" if dlg._clip_res() == "source"
                                       else "720p")
                            dlg.list_files.addItem(
                                f"{fname}  (trim {dlg._clip_info.get('span', 0)}f"
                                f", {res_tag}, q{dlg._clip_q()}"
                                f", {fmt_size(short_est)}, rendered at export)")
                            total += short_est
                        else:
                            dlg.list_files.addItem(
                                f"{fname}  (clip, rendered at export)")
                else:
                    dlg.list_files.addItem(f"{fname}  (clip, rendered at export)")
                count += 1
                if kind == "mp4":
                    est = full_est if full_mp4 else short_est
                    for thresh, word in ((400 * 1024 * 1024, "heavy"),
                                         (100 * 1024 * 1024,
                                          "consider 720p / lower grain")):
                        if est and est > thresh:
                            clip_mp4_warn = f"Clip MP4 ~{fmt_size(est)} — {word}."
                            break
    except Exception:  # noqa: BLE001
        clip_names = []
        clip_mp4_warn = ""
        clip_track_warn = ""
    if (dlg.chk_clip_mp4 is not None and dlg._clip_info is not None
            and dlg.chk_clip_mp4.isChecked()):
        clip_track_warn = dlg._clip_track_warn(full_video_len)
    return clip_names, clip_mp4_warn, clip_track_warn, total, count


def _count_clashes(dlg, plan, mp4_fname, webp_fname, apng_fname, clip_names) -> int:
    """Count existing destination files that overlap the plan."""
    try:
        from app.exporter import sanitize_base
        from app.social import pack_names as _pack_names

        dest = Path(dlg.edit_dir.text())
        clashing = sum(1 for _, fname, _ in plan if (dest / fname).exists())
        if mp4_fname and (dest / mp4_fname).exists():
            clashing += 1
        if webp_fname and (dest / webp_fname).exists():
            clashing += 1
        if apng_fname and (dest / apng_fname).exists():
            clashing += 1
        if dlg.chk_tiff.isChecked():
            try:
                from app.exporter import tiff_name as _tiff_name

                tiff = _tiff_name(sanitize_base(dlg.edit_base.text().strip() or "cover"))
                if (dest / tiff).exists():
                    clashing += 1
            except OSError:
                pass
        if dlg.chk_social.isChecked():
            try:
                fmt_c = ("png" if dlg.chk_lossless.isChecked()
                         else dlg.cmb_format.currentText())
                base_c = sanitize_base(dlg.edit_base.text().strip() or "cover")
                clashing += sum(1 for f in _pack_names(base_c, fmt_c).values()
                                if (dest / f).exists())
            except OSError:
                pass
        if dlg.chk_sep.isChecked():
            try:
                safe = sanitize_base(dlg.edit_base.text().strip() or "cover")
                clashing += sum(1 for _ in dest.glob(f"{safe}_sep_*.png"))
            except OSError:
                pass
        for fname in clip_names:
            try:
                if (dest / fname).exists():
                    clashing += 1
            except OSError:
                pass
        return clashing
    except OSError:
        return 0


def _list_budget_hint(dlg, go_d) -> str:
    """Warn when list formats would exceed the frame/RAM budget."""
    try:
        mode_l = str(go_d.get("mode", "both"))
        want_list = (_is_checked(dlg, "chk_anim") or _is_checked(dlg, "chk_webp")
                     or _is_checked(dlg, "chk_apng"))
        if want_list and mode_l not in ("dissolve", "morph"):
            dw, dh = doc_wh(dlg)
            side = int(go_d.get("size", max(dw, dh)) or max(dw, dh))
            r = side / max(1, max(dw, dh))
            return _list_budget_note(
                int(go_d.get("frames", 0)),
                max(1, round(dw * r)), max(1, round(dh * r)))
    except Exception:  # noqa: BLE001
        pass
    return ""


def refresh_plan(dlg) -> None:
    """Rebuild the plan list, weights, collision and readiness notes."""
    if not getattr(dlg, "_ready", False):
        return
    # R8: particle GIF plan once (256f cap, chain unknown -> 1 segment):
    # transitions + forms feed the hold-collapse-aware anim estimate
    # below AND the WebP line (same capped list).
    go_d = dlg._gif_opts()
    gif_trans, gif_forms = _particle_gif_plan(dlg, go_d)
    plan = _build_still_plan(dlg, go_d, gif_trans, gif_forms)
    dlg.list_files.clear()
    total = 0
    for _, fname, est in plan:
        dlg.list_files.addItem(f"{fname}  ({fmt_size(est)})")
        total += est
    n = len(plan)
    mp4_fname, mp4_est, mp4_hint = _append_mp4_row(dlg)
    if mp4_fname:
        total += mp4_est
        n += 1
    webp_fname, webp_est = _append_animated_image_row(dlg, "webp", gif_trans, gif_forms)
    if webp_fname:
        total += webp_est
        n += 1
    apng_fname, apng_est = _append_animated_image_row(dlg, "apng", gif_trans, gif_forms)
    if apng_fname:
        total += apng_est
        n += 1
    tiff_fname, tiff_est = _append_tiff_row(dlg)
    if tiff_fname:
        total += tiff_est
        n += 1
    social_est, social_count = _append_social_rows(dlg)
    total += social_est
    n += social_count
    sep_est, sep_count = _append_sep_row(dlg)
    total += sep_est
    n += sep_count
    sp404_est, sp404_count = _append_sp404_row(dlg)
    total += sp404_est
    n += sp404_count
    clip_names, clip_mp4_warn, clip_track_warn, clip_est, clip_count = _append_clip_rows(dlg)
    total += clip_est
    n += clip_count
    dlg.lbl_total.setText(
        f"{n} {'file' if n == 1 else 'files'} · {fmt_size(total)} total (approx)")
    dlg.btn_export.setEnabled(n > 0)
    clashing = _count_clashes(dlg, plan, mp4_fname, webp_fname, apng_fname, clip_names)
    notes = []
    if clashing:
        notes.append(f"⚠ {clashing} already exist — you'll be asked")
    if clip_mp4_warn:
        notes.append(clip_mp4_warn)
    if clip_track_warn:
        notes.append(clip_track_warn)
    # List formats (GIF/WebP/APNG) build one frame list at document size;
    # over the count/RAM budget they fail honest after the MP4 streams.
    # Say it before the render starts (the MP4 itself is independent).
    list_hint = _list_budget_hint(dlg, go_d)
    if list_hint:
        notes.append(list_hint)
    if mp4_hint:
        notes.append(mp4_hint)
    dlg.lbl_exists.setText("\n".join(notes))
    sync_distro_label(dlg)


__all__ = ["build_base_section", "build_results_section", "current_selection",
           "current_size", "doc_wh", "fmt_size", "refresh_plan",
           "sync_distro_label"]
