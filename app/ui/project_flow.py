"""New project / Reset settings (keep image).

Both share one reset core: back to the startup recipe (SLIME_FS) plus
neutral view state. New project additionally empties src/result/history.
Display-only flags (SP-404 preview, video, wipe) are always neutralized.
Nothing touches disk or prefs.
"""

from __future__ import annotations


def _reset_common(win) -> None:
    try:
        win.crop_fx = 50.0
        win.crop_fy = 50.0
        win.crop_zoom = 1.0
    except Exception:  # noqa: BLE001
        pass
    try:
        win._sp404_preview = False
        if getattr(win, "act_sp404", None) is not None:
            win.act_sp404.setChecked(False)
        btn = getattr(win, "btn_sp404_preview", None)
        if btn is not None:
            btn.blockSignals(True)
            btn.setChecked(False)
            try:
                btn.setText("SP-404 OLED Preview: OFF")
            except Exception:  # noqa: BLE001
                pass
            btn.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass
    try:
        win._video_on = False
        win._video_frames = []
        win._video_idx = 0
        win._video_is_draft = False
        # Invalidate an in-flight video render: otherwise a late result
        # repopulates frames after the reset (stale video resurrection).
        win._video_token = int(getattr(win, "_video_token", 0) or 0) + 1
    except Exception:  # noqa: BLE001
        pass
    try:
        if getattr(win, "sld_wipe", None) is not None:
            win.sld_wipe.blockSignals(True)
            win.sld_wipe.setValue(0)
            win.sld_wipe.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass
    try:
        win.morph_src = None
        win.morph_path = ""
        win.morph_list = []
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ui import envelope_controller as _env

        _env.clear_envelopes(win)
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ui import mod_controller as _mc

        _mc.clear_mod(win)
    except Exception:  # noqa: BLE001
        pass
    try:
        win._apply_preset("SLIME_FS")
    except Exception:  # noqa: BLE001
        pass
    try:
        win._sync_crop_label()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._recipe_undo.clear()
        win._last_recipe = None
        win._last_recipe_t = 0.0
    except Exception:  # noqa: BLE001
        pass


def reset_settings_keep_image(win) -> None:
    """Back to init recipe, image kept. Confirm only if an image is loaded."""
    from PySide6.QtWidgets import QMessageBox

    if getattr(win, "src", None) is not None:
        ans = QMessageBox.question(
            win, "Reset settings",
            "Reset all settings to defaults? The image is kept.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ans != QMessageBox.StandardButton.Ok:
            return
    _reset_common(win)
    try:
        win.refresh()
    except Exception:  # noqa: BLE001
        pass
    try:
        win._status("Settings reset to defaults.")
    except Exception:  # noqa: BLE001
        pass


def new_project(win) -> None:
    """Empty project: clear image + clip + back to init recipe."""
    from PySide6.QtWidgets import QMessageBox

    try:
        from app.ui import clip_controller as _clip

        has_clip = _clip.has_clip(win)
    except Exception:  # noqa: BLE001
        _clip = None
        has_clip = False
    if getattr(win, "src", None) is not None or has_clip:
        ans = QMessageBox.question(
            win, "New project",
            "Start an empty project? Image, clip and settings are cleared.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ans != QMessageBox.StandardButton.Ok:
            return
    _reset_common(win)
    # Cancel any in-flight preview before dropping src: nulling a running
    # QThread reference aborts the process (no traceback).
    try:
        from app.ui import preview_controller as _pc

        _pc.cancel(win)
    except Exception:  # noqa: BLE001
        pass
    try:
        win.history.clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.ops import ImageHistory

        win.history = ImageHistory()
    except Exception:  # noqa: BLE001
        pass
    win.src = None
    win.result = None
    win.src_name = "trakkart_cover"
    if _clip is not None:
        try:
            _clip.close_clip(win)  # frees ≤120 proxy frames + dither cache
        except Exception:  # noqa: BLE001
            pass
    try:
        win.lbl_res.setText("No image — open one to start")
    except Exception:  # noqa: BLE001
        pass
    try:
        win.lbl_res_title.setText("DITHER")
    except Exception:  # noqa: BLE001
        pass
    try:
        win._status("New empty project. Open an image to start.")
    except Exception:  # noqa: BLE001
        pass
    try:
        if getattr(win, "btn_empty_open", None) is not None:
            win.btn_empty_open.show()
        if getattr(win, "btn_preview_retry", None) is not None:
            win.btn_preview_retry.hide()
    except Exception:  # noqa: BLE001
        pass


def _clip_ref_for_save(win) -> dict | None:
    """Session clip as a path ref (frames are never embedded)."""
    try:
        from app.ui import clip_controller as _clip

        if not _clip.has_clip(win):
            return None
        info = dict(getattr(win, "_clip_info", {}) or {})
        path = str(info.get("path", "") or "")
        if not path:
            return None
        return {"path": path,
                "start": int(getattr(win, "_clip_start", 0) or 0),
                "end": int(getattr(win, "_clip_end", -1) or -1)}
    except Exception:  # noqa: BLE001
        return None


def _write_envelopes(win, env: dict) -> None:
    """Widgets <- session dict (reverse of `read_envelopes`)."""
    from app.envelopes import normalize_envelopes
    from app.ui.envelope_controller import PARAMS

    try:
        norm = normalize_envelopes(dict(env or {}))
    except Exception:  # noqa: BLE001
        norm = {}
    try:
        win._envelopes = dict(norm)
    except Exception:  # noqa: BLE001
        pass
    labels = {"off": "Off", "flat": "Flat", "ramp": "Ramp", "lfo": "LFO"}
    for param in PARAMS:
        try:
            cmb = getattr(win, f"cmb_env_{param}", None)
            a = getattr(win, f"spn_env_{param}_a", None)
            b = getattr(win, f"spn_env_{param}_b", None)
            if cmb is None or a is None or b is None:
                continue
            cfg = norm.get(param)
            kind = str((cfg or {}).get("kind", "off")).lower()
            cmb.blockSignals(True)
            cmb.setCurrentText(labels.get(kind, "Off"))
            cmb.blockSignals(False)
            a.blockSignals(True)
            b.blockSignals(True)
            if kind == "flat":
                a.setValue(float(cfg.get("value", 0.0)))
            elif kind == "ramp":
                a.setValue(float(cfg.get("v0", 0.0)))
                b.setValue(float(cfg.get("v1", 0.0)))
            elif kind == "lfo":
                a.setValue(float(cfg.get("base", 0.0)))
                b.setValue(float(cfg.get("amp", 0.0)))
            a.blockSignals(False)
            b.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass


def save_project_dialog(win) -> None:
    """Save image + recipe + envelopes + chain + clip-ref (.trakk)."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    if getattr(win, "src", None) is None:
        win._status("Open an image first")
        return
    default = f"{getattr(win, 'src_name', 'trakkart_cover') or 'trakkart_cover'}.trakk"
    path, _ = QFileDialog.getSaveFileName(win, "Save project", default,
                                          "TRAKKART project (*.trakk)")
    if not path:
        return
    try:
        from app import trakk

        out = trakk.save_project(path, **_project_snapshot(win))
        win._status(f"Project saved: {out.name}")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not save project:\n{e}")


def _project_snapshot(win) -> dict:
    """Current document as `trakk.save_project` kwargs (no dialog)."""
    try:
        name = str(win.cmb_preset.currentText())
    except Exception:  # noqa: BLE001
        name = ""
    # Legacy envelopes live in `win._envelopes` (the widget rows are gone,
    # so `read_envelopes` always returns {} and would silently drop
    # envelopes restored from an old .trakk on re-save).
    try:
        env = dict(getattr(win, "_envelopes", {}) or {})
    except Exception:  # noqa: BLE001
        env = {}
    return dict(
        src=win.src,
        preset_dict=win.current_params().to_dict(),
        preset_name=name,
        src_name=getattr(win, "src_name", ""),
        envelopes=env,
        morph=[{k: m.get(k) for k in ("img", "name", "fx", "fy", "zoom", "repeat")}
               for m in (getattr(win, "morph_list", []) or [])],
        clip_ref=_clip_ref_for_save(win),
        background=getattr(win, "bg_img", None),
        background_name=getattr(win, "bg_name", ""))


def apply_project_dict(win, back: dict) -> list[str]:
    """Apply a loaded project (Open or Recover). Returns warnings."""
    from pathlib import Path

    from app.presets import Preset
    from app.ui import clip_controller as _clip
    from app.ui import params_controller as _par

    warnings = list(back.get("warnings") or [])
    win._applying_recipe = True
    try:
        win.history.clear()
        win._recipe_undo.clear()
        win.src = back["src"]
        win.src_name = back["src_name"]
        win.bg_img = back.get("bg_img")
        win.bg_name = back.get("bg_name", "")
        win.bg_seq = int(getattr(win, "bg_seq", 0) or 0) + 1
        win._apply_preset_obj(Preset.from_dict(back["preset_dict"]),
                              name=back["preset_name"] or None)
        _write_envelopes(win, back["envelopes"])
        win.morph_src = None
        win.morph_path = ""
        win.morph_list = list(back["morph"] or [])
        try:
            _par._sync_morph_list_ui(win)
        except Exception:  # noqa: BLE001
            pass
        clip_ref = back.get("clip_ref") or {}
        if isinstance(clip_ref, dict) and clip_ref.get("path"):
            if Path(clip_ref["path"]).exists():
                try:
                    if _clip.open_path(win, clip_ref["path"]):
                        try:
                            win.spn_clip_start.blockSignals(True)
                            win.spn_clip_end.blockSignals(True)
                            win.spn_clip_start.setValue(int(clip_ref.get("start", 0) or 0))
                            win.spn_clip_end.setValue(int(clip_ref.get("end", -1) or -1))
                        finally:
                            win.spn_clip_start.blockSignals(False)
                            win.spn_clip_end.blockSignals(False)
                        _clip.set_range(win)
                except Exception:  # noqa: BLE001
                    warnings.append("clip kept untrimmed")
            else:
                warnings.append(f"clip missing ({Path(clip_ref['path']).name})")
        else:
            _clip.close_clip(win)
        win._last_recipe = win.current_params().to_dict()
        try:
            win._last_recipe_name = str(win.cmb_preset.currentText())
        except Exception:  # noqa: BLE001
            win._last_recipe_name = ""
        import time

        win._last_recipe_t = time.monotonic()
    finally:
        win._applying_recipe = False
    return warnings


def open_project_dialog(win) -> None:
    """Open a .trakk: image + recipe + session (missing bits are reported)."""
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog, QMessageBox

    path, _ = QFileDialog.getOpenFileName(win, "Open project", "",
                                          "TRAKKART project (*.trakk)")
    if not path:
        return
    if getattr(win, "src", None) is not None:
        ans = QMessageBox.question(
            win, "Open project",
            "Open this project? Unsaved work is lost.",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if ans != QMessageBox.StandardButton.Ok:
            return
    try:
        from app import trakk

        back = trakk.load_project(path)
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Invalid project:\n{e}")
        return
    try:
        warns = apply_project_dict(win, back)
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not apply project:\n{e}")
        return
    try:
        win.refresh()
    except Exception:  # noqa: BLE001
        pass
    extra = f" ({'; '.join(warns)})" if warns else ""
    win._status(f"Project opened: {Path(path).name}{extra}")


def recovery_path(data_dir=None):
    """Autosave file (exists = last close was dirty)."""
    from pathlib import Path as _P

    from app.paths import get_data_dir

    base = _P(data_dir) if data_dir else get_data_dir()
    return base / "recovery.trakk"


def clear_autosave(data_dir=None) -> None:
    """Delete the autosave (clean close / recover rejection)."""
    try:
        recovery_path(data_dir).unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass


def autosave_now(win, data_dir=None) -> bool:
    """Save the current document as recovery (atomic, silent)."""
    if getattr(win, "src", None) is None:
        return False
    try:
        import os

        from app import trakk

        rp = recovery_path(data_dir)
        rp.parent.mkdir(parents=True, exist_ok=True)
        tmp = rp.with_name(rp.stem + ".tmp.trakk")
        out = trakk.save_project(tmp, **_project_snapshot(win))
        os.replace(out, rp)
        return True
    except Exception:  # noqa: BLE001
        return False


def maybe_recover_crash(win, data_dir=None) -> bool:
    """Al arrancar: si hay recovery = crash → ofrece restaurar. Nunca eleva."""
    try:
        rp = recovery_path(data_dir)
        exists = rp.exists()
    except Exception:  # noqa: BLE001
        return False
    if not exists:
        return False
    try:
        import time

        when = time.ctime(rp.stat().st_mtime)
    except Exception:  # noqa: BLE001
        when = "last session"
    try:
        from PySide6.QtWidgets import QMessageBox

        ans = QMessageBox.question(
            win, "Recover work?",
            "Found an autosave from a session that did not close cleanly "
            f"({when}). Recover it?",
            QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
    except Exception:  # noqa: BLE001
        return False
    if ans != QMessageBox.StandardButton.Ok:
        clear_autosave(data_dir)
        return False
    try:
        from app import trakk

        back = trakk.load_project(rp)
    except Exception as e:  # noqa: BLE001
        try:
            from PySide6.QtWidgets import QMessageBox as _MB

            _MB.warning(win, "TRAKKART", f"Invalid autosave:\n{e}")
        except Exception:  # noqa: BLE001
            pass
        clear_autosave(data_dir)
        return False
    try:
        warns = apply_project_dict(win, back)
        win.refresh()
    except Exception as e:  # noqa: BLE001
        try:
            from PySide6.QtWidgets import QMessageBox as _MB

            _MB.warning(win, "TRAKKART", f"Could not recover:\n{e}")
        except Exception:  # noqa: BLE001
            pass
        return False
    extra = f" ({'; '.join(warns)})" if warns else ""
    try:
        win._status(f"Recovered autosave ({when}){extra}")
    except Exception:  # noqa: BLE001
        pass
    return True
