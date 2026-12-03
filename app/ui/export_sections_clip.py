"""Export dialog — Clip (session footage) section.

Owns the clip info label, the clip output checkboxes (GIF / MP4 / frame ZIP /
full-length MP4), the clip FPS / size / quality rows and the soundtrack row,
plus every clip helper the plan needs (proxy dims, res/quality, noise and
weight estimates, track warnings) and ``clip_options()`` for ``export_flow``.
``ExportDialog`` calls ``build_clip_section`` in order and delegates the
helpers here; layout, texts and defaults are unchanged.
"""

from __future__ import annotations


def build_clip_section(dlg, col, *, clip_fps=None, clip_track: str = "") -> bool:
    """Create the clip block; ``False`` when there is no clip (no widgets)."""
    if dlg._clip_info is None:
        dlg.chk_clip_gif = dlg.chk_clip_mp4 = dlg.chk_clip_zip = None
        dlg.chk_clip_full = None
        dlg.cmb_clip_res = dlg.cmb_clip_q = None
        return False
    from PySide6.QtWidgets import (
        QCheckBox,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPushButton,
        QSpinBox,
    )

    from app.ui.panels.widgets import hlab

    # -- clip (session footage): rendered here, not in the MOTION panel --
    hlab(col, "Clip (session footage):")
    dlg.lbl_clipinfo = QLabel()
    dlg.lbl_clipinfo.setWordWrap(True)
    dlg.lbl_clipinfo.setObjectName("subtitleLabel")
    col.addWidget(dlg.lbl_clipinfo)
    try:
        ci = dlg._clip_info
        dlg.lbl_clipinfo.setText(
            f"{ci.get('name', 'clip')} · {ci.get('span', ci.get('frames', 0))}f "
            f"@{ci.get('fps', 24)}fps (trim {ci.get('start', 0)}-{ci.get('end', 0)}"
            f" = {ci.get('duration', 0.0):.1f}s, dithered)")
        if ci.get("truncated"):
            dlg.lbl_clipinfo.setText(dlg.lbl_clipinfo.text() + " · capped at 120f")
    except Exception:  # noqa: BLE001
        pass
    dlg.chk_clip_gif = QCheckBox("Clip GIF (trimmed range, dithered)")
    dlg.chk_clip_mp4 = QCheckBox("Clip MP4 (libx264, dithered)")
    dlg.chk_clip_zip = QCheckBox("Clip frame ZIP (PNG sequence)")
    for chk in (dlg.chk_clip_gif, dlg.chk_clip_mp4, dlg.chk_clip_zip):
        chk.setChecked(False)
        chk.stateChanged.connect(dlg._refresh_plan)
        col.addWidget(chk)
    dlg.chk_clip_full = QCheckBox("Full length MP4 (streaming, from in-point)")
    dlg.chk_clip_full.setChecked(False)
    dlg.chk_clip_full.setToolTip(
        "MP4 renders the whole clip from Start at (s), streamed in 120f windows "
        "(preview + GIF/ZIP stay on the trim range). Capped at 3600f.")
    dlg.chk_clip_full.stateChanged.connect(dlg._refresh_plan)
    dlg.chk_clip_full.setEnabled(False)  # needs MP4 on (toggled below)
    dlg.chk_clip_mp4.stateChanged.connect(
        lambda _s: dlg.chk_clip_full.setEnabled(
            bool(dlg.chk_clip_mp4.isChecked()) and dlg._video_ok))
    col.addWidget(dlg.chk_clip_full)
    if not dlg._video_ok:
        dlg.chk_clip_mp4.setEnabled(False)
        dlg.chk_clip_mp4.setToolTip("Settings → Extras → Install video")
        dlg.chk_clip_full.setEnabled(False)
        dlg.chk_clip_full.setToolTip("Settings → Extras → Install video")
    clip_fps_row = QHBoxLayout()
    clip_fps_row.addWidget(QLabel("Clip FPS:"))
    dlg.spn_clip_fps = QSpinBox()
    dlg.spn_clip_fps.setRange(2, 60)
    try:
        default_fps = int(clip_fps if clip_fps is not None
                          else dlg._clip_info.get("fps", 24))
    except (TypeError, ValueError):
        default_fps = 24
    dlg.spn_clip_fps.setValue(max(2, min(60, default_fps)))
    dlg.spn_clip_fps.setToolTip("Clip export fps (preview Length = frames / fps)")
    dlg.spn_clip_fps.valueChanged.connect(dlg._refresh_plan)
    clip_fps_row.addWidget(dlg.spn_clip_fps)
    col.addLayout(clip_fps_row)
    clip_q_row = QHBoxLayout()
    clip_q_row.addWidget(QLabel("Clip size:"))
    from PySide6.QtWidgets import QComboBox as _QC

    dlg.cmb_clip_res = _QC()
    dlg.cmb_clip_res.addItems(["Proxy 720p (light)", "Source ≤1920 (heavy)"])
    dlg.cmb_clip_res.setToolTip(
        "MP4 pixels: Proxy reuses the 720p session frames (fast); "
        "Source re-decodes the trim/full range at native size (≤1920, heavy). "
        "GIF/ZIP stay proxy.")
    dlg.cmb_clip_res.currentIndexChanged.connect(lambda _i: dlg._refresh_plan())
    clip_q_row.addWidget(dlg.cmb_clip_res, 1)
    clip_q_row.addWidget(QLabel("Quality:"))
    dlg.cmb_clip_q = _QC()
    dlg.cmb_clip_q.addItems(["Balanced (q8)", "Compact (q5, smaller)", "High (q10, larger)"])
    dlg.cmb_clip_q.setToolTip("MP4 quality: imageio q (higher = bigger/sharper grain).")
    dlg.cmb_clip_q.currentIndexChanged.connect(lambda _i: dlg._refresh_plan())
    col.addLayout(clip_q_row)
    track_row = QHBoxLayout()
    track_row.addWidget(QLabel("Track:"))
    dlg.edit_track = QLineEdit(str(clip_track or ""))
    dlg.edit_track.setPlaceholderText("Soundtrack (optional, MP4 only)")
    dlg.edit_track.setToolTip("Audio file muxed at MP4 export (-c:v copy -c:a aac, cut at clip end); empty = silent MP4")
    dlg.edit_track.textChanged.connect(lambda _t: dlg._refresh_plan())
    track_row.addWidget(dlg.edit_track, 1)
    dlg.btn_track = QPushButton("Browse...")
    dlg.btn_track.setToolTip("Pick the soundtrack (offline file, never analyzed)")
    dlg.btn_track.clicked.connect(dlg._browse_track)
    track_row.addWidget(dlg.btn_track)
    dlg.btn_track_clear = QPushButton("X")
    dlg.btn_track_clear.setFixedWidth(32)
    dlg.btn_track_clear.setToolTip("Clear the soundtrack (back to silent MP4)")
    dlg.btn_track_clear.setAccessibleName("Clear the soundtrack (back to silent MP4)")
    dlg.btn_track_clear.clicked.connect(lambda: dlg.edit_track.setText(""))
    track_row.addWidget(dlg.btn_track_clear)
    col.addLayout(track_row)
    return True


def clip_wh(dlg) -> tuple[int, int]:
    """Proxy dims for clip weight estimates (0, 0 when unknown)."""
    try:
        w, h = (dlg._clip_info or {}).get("size", [0, 0])
        return max(0, int(w)), max(0, int(h))
    except (TypeError, ValueError):
        return (0, 0)


def clip_res(dlg) -> str:
    """Clip MP4 pixels: "source" only when the combo says so."""
    try:
        if (dlg.cmb_clip_res is not None
                and dlg.cmb_clip_res.currentIndex() == 1):
            return "source"
    except Exception:  # noqa: BLE001
        pass
    return "proxy"


def clip_q(dlg) -> int:
    """Clip MP4 quality q (5/8/10, default Balanced)."""
    try:
        idx = int(dlg.cmb_clip_q.currentIndex())
    except Exception:  # noqa: BLE001
        return 8
    return {0: 8, 1: 5, 2: 10}.get(idx, 8)


def clip_est_wh(dlg) -> tuple[int, int]:
    """Estimate dims for the selected res (source probe, proxy fallback)."""
    if clip_res(dlg) == "source":
        try:
            from app.clip import CLIP_SOURCE_SIDE, _proxy_dims, source_dims

            path = str((dlg._clip_info or {}).get("path", "") or "")
            nat = source_dims(path) if path else None
            if nat:
                return _proxy_dims(int(nat[0]), int(nat[1]), CLIP_SOURCE_SIDE)
        except Exception:  # noqa: BLE001
            pass
    return clip_wh(dlg)


def clip_noise(dlg) -> float:
    """Peak animated noise (grain/dust) for the clip estimate.

    Preset flats, envelope-aware on grain (peak over the curve).
    Rough by design; the estimator documents ±2x.
    """
    base = 0.0
    try:
        p = getattr(dlg, "_preset", None)
        base = max(float(getattr(p, "grain", 0.0) or 0.0),
                   float(getattr(p, "dust", 0.0) or 0.0))
    except (TypeError, ValueError):
        base = 0.0
    try:
        win = dlg.parent()
        env = dict(getattr(win, "_envelopes", {}) or {})
        if env:
            from app.envelopes import envelope_peak

            base = max(base, float(envelope_peak(env, "grain", base)))
    except Exception:  # noqa: BLE001
        pass
    return max(0.0, min(100.0, base))


def clip_short_mp4_est(dlg) -> int:
    """Weight estimate for the trim-range clip MP4 (0 when unknown)."""
    try:
        from app.gif import estimate_clip_mp4

        n = max(0, int((dlg._clip_info or {}).get("span", 0)))
        w, h = clip_est_wh(dlg)
        if n <= 0 or w <= 0 or h <= 0:
            return 0
        return int(estimate_clip_mp4(w, h, n, clip_noise(dlg), clip_q(dlg)))
    except Exception:  # noqa: BLE001
        return 0


def clip_track_warn(dlg, full_video_len: float | None = None) -> str:
    """Track-vs-clip note for the plan ("" = nothing to say).

    Missing track file -> silent MP4 (mux rule); known durations go
    through ``track_fit_note``. Probes are memoized per path so typing
    in the track field never re-spawns ffmpeg.
    """
    try:
        track = str(dlg.edit_track.text()).strip()
    except Exception:  # noqa: BLE001
        return ""
    if not track:
        return ""
    from pathlib import Path as _P

    if not _P(track).is_file():
        return "Track not found → silent MP4."
    try:
        if track not in dlg._track_dur_cache:
            from app.clip import audio_duration

            try:
                dlg._track_dur_cache[track] = audio_duration(track)
            except Exception:  # noqa: BLE001
                dlg._track_dur_cache[track] = None
        track_s = dlg._track_dur_cache.get(track)
    except Exception:  # noqa: BLE001
        track_s = None
    if track_s is None:
        return "Track length unknown."
    try:
        if full_video_len is not None and full_video_len > 0:
            video_len = float(full_video_len)
        else:
            video_len = float((dlg._clip_info or {}).get("duration", 0.0) or 0.0)
    except (TypeError, ValueError):
        return ""
    try:
        from app.clip import track_fit_note

        note = track_fit_note(track_s, video_len)
    except Exception:  # noqa: BLE001
        return ""
    return f"Track: {note}" if note else ""


def clip_options(dlg) -> dict | None:
    """Clip export choice (None when no clip or nothing checked).

    {gif, mp4, zip, fps, track}: consumed by export_flow, which owns
    the render + naming (dialog base, first-free per file).
    """
    if getattr(dlg, "_clip_info", None) is None:
        return None
    try:
        gif = bool(dlg.chk_clip_gif.isChecked())
        mp4 = bool(dlg.chk_clip_mp4.isChecked() and dlg._video_ok)
        zip_ = bool(dlg.chk_clip_zip.isChecked())
        full = bool(mp4 and dlg.chk_clip_full.isChecked()
                    and dlg.chk_clip_full.isEnabled())
        fps = max(2, min(60, int(dlg.spn_clip_fps.value())))
        track = str(dlg.edit_track.text()).strip()
    except Exception:  # noqa: BLE001
        return None
    if not (gif or mp4 or zip_):
        return None
    try:
        res = clip_res(dlg)
        q = clip_q(dlg)
    except Exception:  # noqa: BLE001
        res, q = "proxy", 8
    return {"gif": gif, "mp4": mp4, "zip": zip_, "fps": fps,
            "track": track, "full": full, "res": res, "quality": q}


__all__ = ["build_clip_section", "clip_est_wh", "clip_noise", "clip_options",
           "clip_q", "clip_res", "clip_short_mp4_est", "clip_track_warn",
           "clip_wh"]
