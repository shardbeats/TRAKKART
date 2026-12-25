"""Morph chain playlist + anim visibility sync (params_controller split)."""

from __future__ import annotations


# ------------------------------------------------------------------
# Morph chain + anim visibility sync (owns playlist/crop/budget/hints).
# ------------------------------------------------------------------
def sync_anim_ui(win) -> None:
    """Mode description + ED-march compat hint. No render, just labels."""
    from app.dither import ED_METHODS
    from app.gif import GIF_MODES, mode_desc, mode_label

    try:
        mode = win.cmb_video_mode.currentText()
        if mode not in GIF_MODES:
            mode = "both"
        method = win.cmb_method.currentText()
    except Exception:  # noqa: BLE001
        return
    try:
        for w in getattr(win, "_mod_step_widgets", ()):
            w.setVisible(mode == "mod")
    except Exception:  # noqa: BLE001
        pass
    try:
        blend = getattr(win, "sld_color_blend", None)
        if blend is not None:
            particle = mode in ("dissolve", "morph")
            blend.setEnabled(not particle)
            blend.setToolTip(
                "Tint the dither with the source hue/sat (Color blend); 0 = off"
                " · not applied to Dissolve/Morph animation")
    except Exception:  # noqa: BLE001
        pass
    try:
        hold = getattr(win, "sld_liquid_hold", None)
        if hold is not None:
            tip = getattr(win, "_liquid_hold_tip", None)
            if tip is None:
                tip = hold.toolTip()
                win._liquid_hold_tip = tip
            is_mod = mode == "mod"
            hold.setEnabled(not is_mod)
            msg = ("Not used by Mod (pure threshold ramp: no frame holds). "
                   + tip) if is_mod else tip
            hold.setToolTip(msg)
            hold.setAccessibleDescription(msg)
    except Exception:  # noqa: BLE001
        pass
    # Frames is a derived readout outside particle modes (n = Length x fps),
    # so it only stays visible where it is an independent input: the
    # dissolve/morph transition budget. FPS is user-editable, so it stays
    # on screen in every mode next to Length.
    try:
        _particle = mode in ("dissolve", "morph")
        win.lbl_video_frames.setVisible(_particle)
        win.cmb_video_frames.setVisible(_particle)
        win.lbl_video_fps.setVisible(True)
        win.cmb_video_fps.setVisible(True)
    except Exception:  # noqa: BLE001
        pass
    try:
        win.lbl_mode_desc.setText(f"{mode_label(mode)} — {mode_desc(mode)}")
    except Exception:  # noqa: BLE001
        pass
    frozen = mode in ("phase", "both", "crt") and method in set(ED_METHODS) | {"hilbert"}
    try:
        if mode == "crt":
            hint = (f"March is frozen on {method} (error-diffusion ignores the matrix). "
                    "Roll/tracking/bleed still move.")
        else:
            hint = (f"March is frozen on {method} (error-diffusion ignores the matrix). "
                    "Hue still cycles; wobble/shimmer still move.")
        win.lbl_compat.setText(hint if frozen else "")
        win.btn_use_ordered.setVisible(bool(frozen))
    except Exception:  # noqa: BLE001
        pass
    if mode == "morph":
        try:
            chain = morph_images(win)
            if not chain:
                win.lbl_compat.setText("Morph needs images (MORPH page, Add...) — meanwhile showing dissolve.")
            elif len(chain) == 1:
                win.lbl_compat.setText("Morph A->B ready — play or scrub the video bar frame by frame.")
            else:
                win.lbl_compat.setText(f"Morph chain A + {len(chain)} ready — play or scrub frame by frame.")
            try:
                n = int(win.cmb_video_frames.currentText())
            except (TypeError, ValueError):
                n = 6
            try:
                fps = max(1, int(win.cmb_video_fps.currentText()))
            except (TypeError, ValueError):
                fps = 8
            segs = max(1, len(chain)) if chain else 1
            import math as _math

            try:
                loop_c = bool(win.chk_morph_loop.isChecked())
            except Exception:  # noqa: BLE001
                loop_c = True
            legs_c = segs + (1 if (loop_c and chain) else 0)
            floor = legs_c * max(8, int(_math.ceil(0.8 * fps)))
            if chain and n < floor:
                win.lbl_compat.setText(win.lbl_compat.text() + f" ({n // legs_c}f / {n / legs_c / fps:.1f}s per form — raise Hold or Frames for slower morphs)")
        except Exception:  # noqa: BLE001
            pass
    update_morph_short_hint(win)


def update_morph_short_hint(win) -> None:
    """MORPH-page warning when a leg is too short to show the transition.

    Uses the exact plan budget (transition frames per leg, same divmod
    the engine renders): 2 or fewer per leg means joints only, i.e. a
    hard cut with no pour and no mid-flight color; 3-4 is a flash.
    Points at Frames on purpose: holds add stills, they never buy
    transition frames.
    """
    try:
        label = win.lbl_morph_short
    except Exception:  # noqa: BLE001
        return
    try:
        from app.gif import leg_transitions

        extras = morph_chain_data(win)
        if not extras:
            label.setText("")
            return
        try:
            loop = bool(win.chk_morph_loop.isChecked())
        except Exception:  # noqa: BLE001
            loop = True
        legs = len(extras) + (1 if loop else 0)
        try:
            n_req = int(win._anim_combo_int(win.cmb_video_frames, 6, 2, 900))
        except Exception:  # noqa: BLE001
            n_req = 6
        try:
            fps = max(1, int(win._anim_combo_int(win.cmb_video_fps, 8, 2, 60)))
        except Exception:  # noqa: BLE001
            fps = 8
        per_leg = leg_transitions(n_req, legs)
        worst = min(per_leg)
        secs = worst / max(1, fps)
        if worst <= 2:
            label.setText(
                f"⚠ {worst}f per leg (~{secs:.1f}s): hard cut, no transition or color "
                f"(total transition {sum(per_leg)}f over {legs} legs) — raise Frames")
        elif worst <= 4:
            label.setText(
                f"⚠ {worst}f per leg (~{secs:.1f}s): transition too short, color barely "
                f"shows (total transition {sum(per_leg)}f) — raise Frames")
        else:
            label.setText("")
    except Exception:  # noqa: BLE001
        pass


def morph_entries(win) -> list | None:
    """Chain entries (with per-image crop) for morph preview/export.

    None means no chain and no single morph image (dissolve fallback).
    """
    try:
        chain = morph_chain_data(win)
        if chain:
            return chain
        single = getattr(win, "morph_src", None)
        return [single] if single is not None else None
    except Exception:  # noqa: BLE001
        return None


def morph_images(win) -> list:
    """Chain extras B.. as PIL images (playlist first, legacy single second)."""
    chain = morph_chain_data(win)
    imgs = [e["img"] for e in chain if e.get("img") is not None]
    if not imgs:
        single = getattr(win, "morph_src", None)
        if single is not None:
            imgs = [single]
    return imgs


def morph_chain_data(win) -> list:
    """Full chain entries [{img, name, fx, fy, zoom, repeat}] for cover-fit morph."""
    items = list(getattr(win, "morph_list", []) or [])
    out = []
    for entry in items:
        if not isinstance(entry, dict) or entry.get("img") is None:
            continue
        try:
            fx = max(0.0, min(100.0, float(entry.get("fx", 50.0))))
            fy = max(0.0, min(100.0, float(entry.get("fy", 50.0))))
            zm = max(1.0, min(4.0, float(entry.get("zoom", 1.0))))
            entry["fx"], entry["fy"], entry["zoom"] = fx, fy, zm
        except (TypeError, ValueError):
            entry["fx"], entry["fy"], entry["zoom"] = 50.0, 50.0, 1.0
        try:
            rp = max(1, min(8, int(entry.get("repeat", 1) or 1)))
        except (TypeError, ValueError):
            rp = 1
        entry["repeat"] = rp
        out.append({"img": entry["img"], "name": str(entry.get("name", "?")),
                    "fx": fx, "fy": fy, "zoom": zm, "repeat": rp})
    return out


def on_morph_selected(win) -> None:
    """Show which chain image the crop button will edit."""
    try:
        items = list(getattr(win, "morph_list", []) or [])
        row = int(win.morph_list_widget.currentRow())
    except Exception:  # noqa: BLE001
        return
    try:
        rep_spin = getattr(win, "spn_morph_repeat", None)
        if rep_spin is not None:
            entry = items[row] if 0 <= row < len(items) else None
            try:
                rv = max(1, min(8, int((entry or {}).get("repeat", 1) or 1)))
            except (TypeError, ValueError):
                rv = 1
            rep_spin.blockSignals(True)
            try:
                rep_spin.setValue(rv)
            finally:
                rep_spin.blockSignals(False)
    except Exception:  # noqa: BLE001
        pass
    if not 0 <= row < len(items):
        try:
            win.lbl_morph_crop.setText("Crop: select a chain image")
        except Exception:  # noqa: BLE001
            pass
        return
    entry = items[row]
    if not isinstance(entry, dict):
        return
    try:
        fx = float(entry.get("fx", 50.0))
        fy = float(entry.get("fy", 50.0))
        zm = float(entry.get("zoom", 1.0))
        win.lbl_morph_crop.setText(
            f"Crop {row + 2}: {entry.get('name', '?')} "
            f"({fx:.0f}, {fy:.0f} · {zm:.1f}x) — Adjust crop...")
    except Exception:  # noqa: BLE001
        pass


def open_morph_crop(win) -> bool:
    """Visual crop of the selected chain image (frame locked to A).

    Same CropEditorDialog as IMAGE, with ratio/mode/W/H locked: only
    fx/fy/zoom (and optional rotation) come back into the entry.
    """
    from PySide6.QtWidgets import QMessageBox

    try:
        items = list(getattr(win, "morph_list", []) or [])
        row = int(win.morph_list_widget.currentRow())
    except Exception:  # noqa: BLE001
        return False
    if not 0 <= row < len(items) or not isinstance(items[row], dict):
        try:
            QMessageBox.information(win, "TRAKKART", "Select a chain image first.")
        except Exception:  # noqa: BLE001
            pass
        return False
    entry = items[row]
    try:
        from app.canvas import CUSTOM_RATIO
        from app.ui.crop_editor import CropEditorDialog

        if getattr(win, "src", None) is not None:
            from app.ui.params_build import doc_dims

            aw, ah = doc_dims(win)
        else:
            aw, ah = 1200, 1200
        dlg = CropEditorDialog(
            entry["img"].copy(),
            ratio=CUSTOM_RATIO, mode="cover",
            fx=float(entry.get("fx", 50.0)), fy=float(entry.get("fy", 50.0)),
            zoom=float(entry.get("zoom", 1.0)),
            canvas_w=int(aw), canvas_h=int(ah),
            fixed_frame=True, parent=win,
            show_safe=bool(getattr(win, "_show_safe", True)),
        )
        ok = dlg.exec() == dlg.DialogCode.Accepted
        if ok:
            entry["fx"] = max(0.0, min(100.0, float(dlg.fx)))
            entry["fy"] = max(0.0, min(100.0, float(dlg.fy)))
            entry["zoom"] = max(1.0, min(4.0, float(dlg.zoom)))
            if int(getattr(dlg, "turns", 0) or 0):
                entry["img"] = dlg.image.copy()
            win.morph_list = items
            on_morph_selected(win)
            win._schedule_refresh()
            win._status(f"Crop set for {entry.get('name', '?')}: "
                        f"({entry['fx']:.0f}, {entry['fy']:.0f} · {entry['zoom']:.1f}x)")
        dlg.deleteLater()
        return bool(ok)
    except Exception as e:  # noqa: BLE001
        try:
            QMessageBox.warning(win, "TRAKKART", f"Could not crop:\n{e}")
        except Exception:  # noqa: BLE001
            pass
        return False


def _sync_morph_list_ui(win) -> None:
    """Refresh playlist widget + compat single-image aliases + hints."""
    from app.disintegrate import MAX_MORPH_IMAGES

    items = list(getattr(win, "morph_list", []) or [])
    try:
        lst = win.morph_list_widget
        lst.blockSignals(True)
        lst.clear()
        for i, entry in enumerate(items):
            name = str((entry or {}).get("name", f"img{i + 2}"))
            try:
                rep = max(1, min(8, int((entry or {}).get("repeat", 1) or 1)))
            except (TypeError, ValueError):
                rep = 1
            lst.addItem(f"{i + 2}: {name}" + (f" ×{rep}" if rep > 1 else ""))
        if not items:
            from PySide6.QtCore import Qt as _Qt
            from PySide6.QtGui import QColor
            from PySide6.QtWidgets import QListWidgetItem

            hint = QListWidgetItem("No chain images yet · Add... builds A → B → C")
            hint.setFlags(_Qt.NoItemFlags)
            hint.setForeground(QColor("#5A5D61"))
            lst.addItem(hint)
    except Exception:  # noqa: BLE001
        pass
    finally:
        try:
            win.morph_list_widget.blockSignals(False)
        except Exception:  # noqa: BLE001
            pass
    on_morph_selected(win)
    # Legacy single-image alias: first extra = B (old preview/export paths).
    try:
        if items:
            win.morph_src = items[0]["img"].copy()
            win.morph_path = str(items[0].get("name", ""))
        else:
            win.morph_src = None
            win.morph_path = ""
    except Exception:  # noqa: BLE001
        pass
    try:
        if items:
            win.lbl_morph.setText(f"Chain: A + {len(items)} ({MAX_MORPH_IMAGES - 1 - len(items)} slots free)")
        else:
            win.lbl_morph.setText("B: (none — morph falls back to dissolve)")
    except Exception:  # noqa: BLE001
        pass
    try:
        win._sync_anim_ui()
    except Exception:  # noqa: BLE001
        pass
    update_morph_short_hint(win)


def pick_morph_image(win) -> bool:
    """Append an image to the morph chain (B, C, ... up to 5 extras)."""
    from pathlib import Path

    from PySide6.QtWidgets import QFileDialog

    from app.disintegrate import MAX_MORPH_IMAGES
    from app.services.image_io import load_path as _load

    items = list(getattr(win, "morph_list", []) or [])
    if len(items) >= MAX_MORPH_IMAGES - 1:
        try:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.information(win, "TRAKKART",
                                    f"Chain is full ({MAX_MORPH_IMAGES} images max: A + {MAX_MORPH_IMAGES - 1}).")
        except Exception:  # noqa: BLE001
            pass
        return False
    path, _ = QFileDialog.getOpenFileName(
        win, f"Morph image ({chr(66 + len(items))})", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
    if not path:
        return False
    try:
        img = _load(Path(path))
    except Exception:  # noqa: BLE001
        try:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.warning(win, "TRAKKART", f"Could not open:\n{path}")
        except Exception:  # noqa: BLE001
            pass
        return False
    items.append({"img": img.copy(), "name": str(Path(path).name),
                  "fx": 50.0, "fy": 50.0, "zoom": 1.0, "repeat": 1})
    win.morph_list = items
    _sync_morph_list_ui(win)
    try:
        win.morph_list_widget.setCurrentRow(len(items) - 1)
    except Exception:  # noqa: BLE001
        pass
    ensure_morph_budget(win)
    try:
        mode = str(win.cmb_video_mode.currentText())
    except Exception:  # noqa: BLE001
        mode = ""
    if mode == "morph" and not bool(getattr(win, "_video_on", False)):
        try:
            win.chk_video.setChecked(True)  # toggle re-renders video live
            win._status(f"Chain +1: {Path(path).name} — video preview on")
        except Exception:  # noqa: BLE001
            win._schedule_refresh()
    else:
        win._schedule_refresh()
    return True


def remove_morph_selected(win) -> None:
    """Remove the selected chain image."""
    items = list(getattr(win, "morph_list", []) or [])
    try:
        row = int(win.morph_list_widget.currentRow())
    except Exception:  # noqa: BLE001
        return
    if 0 <= row < len(items):
        items.pop(row)
        win.morph_list = items
        _sync_morph_list_ui(win)
        win._schedule_refresh()


def move_morph_selected(win, delta: int) -> None:
    """Reorder the selected chain image (-1 earlier, +1 later)."""
    items = list(getattr(win, "morph_list", []) or [])
    try:
        row = int(win.morph_list_widget.currentRow())
    except Exception:  # noqa: BLE001
        return
    nxt = row + int(delta)
    if 0 <= row < len(items) and 0 <= nxt < len(items):
        items[row], items[nxt] = items[nxt], items[row]
        win.morph_list = items
        _sync_morph_list_ui(win)
        try:
            win.morph_list_widget.setCurrentRow(nxt)
        except Exception:  # noqa: BLE001
            pass
        win._schedule_refresh()


def set_morph_repeat(win, value: int) -> None:
    """Store the per-leg repeat (1-8) on the selected chain entry."""
    items = list(getattr(win, "morph_list", []) or [])
    try:
        row = int(win.morph_list_widget.currentRow())
    except Exception:  # noqa: BLE001
        return
    if not 0 <= row < len(items) or not isinstance(items[row], dict):
        return
    try:
        items[row]["repeat"] = max(1, min(8, int(value)))
    except (TypeError, ValueError):
        items[row]["repeat"] = 1
    win.morph_list = items
    _sync_morph_list_ui(win)
    try:
        win.morph_list_widget.setCurrentRow(row)
    except Exception:  # noqa: BLE001
        pass
    win._schedule_refresh()


def clear_morph_image(win) -> None:
    """Forget the whole chain (morph falls back to dissolve)."""
    win.morph_list = []
    _sync_morph_list_ui(win)
    win._schedule_refresh()


def ensure_morph_budget(win) -> bool:
    """Grow total Frames so every chain segment keeps watchable time.

    Per-segment floor: 8 frames AND ~0.8s at current fps. Only grows
    (never shrinks below the floor), capped at 64. Returns True when
    Frames were bumped. Call on chain growth and on switch to morph mode.
    """
    try:
        from app.gif import GIF_MAX_FRAMES

        mode = str(win.cmb_video_mode.currentText())
    except Exception:  # noqa: BLE001
        return False
    if mode != "morph":
        return False
    chain = morph_chain_data(win)
    if not chain:
        return False
    try:
        segs = len(chain)
        try:
            loop = bool(win.chk_morph_loop.isChecked())
        except Exception:  # noqa: BLE001
            loop = True
        legs = segs + (1 if loop else 0)
        fps = max(1, int(win._anim_combo_int(win.cmb_video_fps, 8, 2, 60)))
        n = int(win._anim_combo_int(win.cmb_video_frames, 6, 2, 900))
    except Exception:  # noqa: BLE001
        return False
    import math

    floor = legs * max(8, int(math.ceil(0.8 * fps)))
    want = min(int(GIF_MAX_FRAMES), max(n, floor))
    if want <= n:
        return False
    try:
        win._set_anim_combo(win.cmb_video_frames, want)
        win._status(f"Chain x{segs}: frames {n}->{want} to keep transitions readable")
    except Exception:  # noqa: BLE001
        pass
    return True
