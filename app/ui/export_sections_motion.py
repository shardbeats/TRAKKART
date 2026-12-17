"""Export dialog — Motion section.

Owns the motion checkboxes (animated GIF, animated WebP, APNG, MP4), the MP4
size combo and the animation-spec label. The spec itself is edited in VIDEO;
here it is only shown. ``ExportDialog`` calls ``build_motion_section`` in
order; layout, texts and defaults are unchanged.
"""

from __future__ import annotations


def build_motion_section(dlg, col, selection, *, mp4: bool = False,
                         mp4_size: str = "1080p", hw_encode: bool = False,
                         gpu_export: bool = False,
                         webp: bool = False,
                         apng: bool = False, gif_frames: int = 6,
                         gif_mode: str = "both", gif_fps: int = 8,
                         gif_pingpong: bool = False,
                         gif_compress: str = "balanced",
                         gif_target_mb: int | None = 10) -> None:
    """Create motion checkboxes + MP4 size row + GIF compress row + spec label."""
    from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QSpinBox

    from app.gif_compress import GIF_COMPRESS_MODES
    from app.ui.dialog_fields import normalize_gif_spec
    from app.ui.panels.widgets import ROW_SPACING, SPIN_W, hlab

    dlg.chk_anim = QCheckBox("Animated GIF")
    dlg.chk_anim.setChecked(selection.anim)
    dlg.chk_anim.setToolTip("Animation for socials (Pillow only)")
    dlg.chk_webp = QCheckBox("Animated WebP")
    dlg.chk_webp.setChecked(bool(webp))
    dlg.chk_webp.setToolTip("Same frames as the GIF, ~1/3 the weight, full color (Pillow only)")
    dlg.chk_apng = QCheckBox("Animated PNG (APNG)")
    dlg.chk_apng.setChecked(bool(apng))
    dlg.chk_apng.setToolTip("Same frames as the GIF, full color like WebP (Pillow only; first frame doubles as the still)")
    from app.video_io import has_video as _has_video

    dlg._video_ok = bool(_has_video())
    dlg.chk_mp4 = QCheckBox("MP4 video")
    dlg.chk_mp4.setChecked(bool(mp4))
    if dlg._video_ok:
        dlg.chk_mp4.setToolTip("H.264 clip at MP4 size below (video backend present)")
    else:
        dlg.chk_mp4.setEnabled(False)
        dlg.chk_mp4.setToolTip("Settings → Extras → Install video")
    hlab(col, "Motion:")
    for chk in (dlg.chk_anim, dlg.chk_webp, dlg.chk_apng, dlg.chk_mp4):
        col.addWidget(chk)
    from PySide6.QtWidgets import QComboBox as _Cmb

    from app.gif import MP4_SIZES

    mp4_row = QHBoxLayout()
    mp4_row.addWidget(QLabel("MP4 size:"))
    dlg.cmb_mp4_size = _Cmb()
    dlg.cmb_mp4_size.addItems(list(MP4_SIZES))
    cur_mp4 = str(mp4_size) if str(mp4_size) in MP4_SIZES else "1080p"
    dlg.cmb_mp4_size.setCurrentText(cur_mp4)
    dlg.cmb_mp4_size.setToolTip("MP4 resolution (main image always stays at canvas size). Canvas keeps the doc exact (Spotify-safe with an exact doc like 576×1024); 720p/1080p snap to the nearest exact 9:16 and stay estimates elsewhere.")
    dlg.cmb_mp4_size.currentTextChanged.connect(dlg._refresh_plan)
    mp4_row.addWidget(dlg.cmb_mp4_size, 1)
    col.addLayout(mp4_row)
    # -- hardware MP4 encode (F3, opt-in): probed at export time; when the
    # machine cannot run it the export falls back to libx264 (noted) --
    dlg.chk_hw_encode = QCheckBox("Hardware MP4 encode")
    dlg.chk_hw_encode.setChecked(bool(hw_encode))
    if dlg._video_ok:
        dlg.chk_hw_encode.setToolTip("Use GPU H.264 (NVENC/QSV/AMF) for MP4 when available; falls back to software H.264, noted in the result")
    else:
        dlg.chk_hw_encode.setEnabled(False)
        dlg.chk_hw_encode.setToolTip("Settings → Extras → Install video")
    col.addWidget(dlg.chk_hw_encode)
    # -- GPU export (G8, opt-in): still/plain frames via the GPU chain when
    # supported; CPU fallback per still/frame, noted in the result --
    dlg.chk_gpu_export = QCheckBox("GPU export (still/animation)")
    dlg.chk_gpu_export.setChecked(bool(gpu_export))
    dlg.chk_gpu_export.setToolTip("Render the still and plain animation frames on GPU when supported; falls back to CPU per frame, noted in the result. Pixels may differ slightly from CPU")
    col.addWidget(dlg.chk_gpu_export)
    # -- GIF compression (R3 keys): off ships legacy bytes, balanced/social
    # run gifsicle; the target only applies to social (1-100MB) --
    from PySide6.QtWidgets import QComboBox as _Cmb2

    compress_row = QHBoxLayout()
    compress_row.setSpacing(ROW_SPACING)
    compress_row.addWidget(QLabel("GIF compression:"))
    dlg.cmb_gif_compress = _Cmb2()
    dlg.cmb_gif_compress.addItems(list(GIF_COMPRESS_MODES))
    cur_compress = str(gif_compress)
    if cur_compress not in GIF_COMPRESS_MODES:
        cur_compress = "balanced"
    dlg.cmb_gif_compress.setCurrentText(cur_compress)
    dlg.cmb_gif_compress.setToolTip("GIF weight: off ships legacy bytes, balanced lossy-trims weight, social targets 1-100MB")
    dlg.cmb_gif_compress.currentTextChanged.connect(lambda _t: _on_compress_changed(dlg))
    compress_row.addWidget(dlg.cmb_gif_compress, 1)
    compress_row.addWidget(QLabel("Target MB:"))
    dlg.spn_gif_target_mb = QSpinBox()
    dlg.spn_gif_target_mb.setRange(1, 100)
    try:
        target = 10 if gif_target_mb is None else int(gif_target_mb)
    except (TypeError, ValueError):
        target = 10
    dlg.spn_gif_target_mb.setValue(max(1, min(100, target)))
    dlg.spn_gif_target_mb.setFixedWidth(SPIN_W)
    dlg.spn_gif_target_mb.setToolTip("GIF size target in MB for social compression (1-100)")
    dlg.spn_gif_target_mb.valueChanged.connect(lambda _v: dlg._refresh_plan())
    compress_row.addWidget(dlg.spn_gif_target_mb)
    col.addLayout(compress_row)
    _sync_compress_enabled(dlg)
    # -- animation: no duplicates (edited only in VIDEO); on/off here --
    dlg._gif_spec = normalize_gif_spec(gif_frames, gif_mode, gif_fps, gif_pingpong)
    dlg.lbl_gifspec = QLabel()
    dlg.lbl_gifspec.setWordWrap(True)
    dlg.lbl_gifspec.setObjectName("subtitleLabel")
    col.addWidget(dlg.lbl_gifspec)
    sync_gifspec_label(dlg)


def _sync_compress_enabled(dlg) -> None:
    """The MB target only applies to `social`; other presets ignore it."""
    try:
        dlg.spn_gif_target_mb.setEnabled(str(dlg.cmb_gif_compress.currentText()) == "social")
    except Exception:  # noqa: BLE001
        pass


def _on_compress_changed(dlg) -> None:
    """Combo change re-runs the plan refresh (same pattern as `cmb_mp4_size`)."""
    _sync_compress_enabled(dlg)
    try:
        dlg._refresh_plan()
    except Exception:  # noqa: BLE001
        pass


def sync_gifspec_label(dlg) -> None:
    """Refresh the animation-spec line (shown here, edited in MOTION)."""
    from app.exporter import _main_dims
    from app.gif import mode_label

    g = getattr(dlg, "_gif_spec", {})
    try:
        w, h = _main_dims(dlg._meta, int(getattr(dlg, "_doc_size", 3000)))
    except Exception:  # noqa: BLE001
        s = int(getattr(dlg, "_doc_size", 3000))
        w, h = s, s
    m = str(g.get("mode", "both"))
    extra = ""
    if m in ("dissolve", "morph") and getattr(dlg, "_preset", None) is not None:
        try:
            hold = float(getattr(dlg._preset, "dissolve_hold", 0.0) or 0.0)
            if hold > 0:
                extra = f" · Hold {hold:.1f}s/form (GIF capped 256f, MP4 full)"
        except (TypeError, ValueError):
            extra = ""
    dlg.lbl_gifspec.setText(
        f"Animation: {g.get('frames', 6)}f · {mode_label(m)} ({m}) · "
        f"{g.get('fps', 8)}fps"
        f"{' · ping-pong' if g.get('pingpong') else ''} "
        f"· {w}×{h}px (canvas){extra}. Edit it in MOTION."
    )


def gif_opts(dlg) -> dict:
    """Live GIF/extra-output flags for the plan and ``options()``."""
    from app.gif_compress import GIF_COMPRESS_MODES

    g = dict(getattr(dlg, "_gif_spec", {}))
    g["size"] = int(getattr(dlg, "_doc_size", 3000))  # canvas rules the still + GIF
    g["pingpong"] = bool(g.get("pingpong", False))
    g["mp4"] = bool(dlg.chk_mp4.isChecked() and dlg._video_ok)
    g["hw_encode"] = bool(getattr(dlg, "chk_hw_encode", None) is not None
                          and dlg.chk_hw_encode.isChecked() and dlg._video_ok)
    g["gpu_export"] = bool(getattr(dlg, "chk_gpu_export", None) is not None
                           and dlg.chk_gpu_export.isChecked())
    g["webp"] = bool(dlg.chk_webp.isChecked())
    g["apng"] = bool(dlg.chk_apng.isChecked())
    g["tiff"] = bool(dlg.chk_tiff.isChecked())
    g["social"] = bool(dlg.chk_social.isChecked())
    g["sep"] = bool(dlg.chk_sep.isChecked())
    g["sep_trap"] = bool(dlg.chk_trap.isChecked())
    g["sp404"] = bool(dlg.chk_sp404.isChecked())
    try:
        g["mp4_size"] = str(dlg.cmb_mp4_size.currentText())
    except Exception:  # noqa: BLE001
        g["mp4_size"] = "1080p"
    try:
        cur = str(dlg.cmb_gif_compress.currentText())
    except Exception:  # noqa: BLE001
        cur = "balanced"
    g["gif_compress"] = cur if cur in GIF_COMPRESS_MODES else "balanced"
    try:
        g["gif_target_mb"] = max(1, min(100, int(dlg.spn_gif_target_mb.value())))
    except Exception:  # noqa: BLE001
        g["gif_target_mb"] = 10
    return g


__all__ = ["build_motion_section", "gif_opts", "sync_gifspec_label"]
