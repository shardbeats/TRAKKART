"""Background section behavior: mode sync, session image load/clear.

State and widgets stay on MainWindow; this module holds the behavior.
The window keeps `choose_background` / `clear_background` / `_sync_bg_ui`
by delegation.
"""

from __future__ import annotations

from pathlib import Path


def _mode(win) -> str:
    try:
        return str(win.cmb_bg_mode.currentData() or "off")
    except Exception:  # noqa: BLE001
        return "off"


def sync_bg_ui(win) -> None:
    """Enable only the controls that matter for the current mode."""
    mode = _mode(win)
    for w in getattr(win, "_bg_angle_widgets", []) or []:
        w.setEnabled(mode == "linear")
    for w in getattr(win, "_bg_scale_widgets", []) or []:
        w.setEnabled(mode == "radial")
    for w in getattr(win, "_bg_image_widgets", []) or []:
        w.setEnabled(mode == "image")
    try:
        name = str(getattr(win, "bg_name", "") or "")
        win.lbl_bg_image.setText(name if name else "(none)")
    except Exception:  # noqa: BLE001
        pass
    try:
        win.btn_bg_clear.setVisible(mode == "image")
    except Exception:  # noqa: BLE001
        pass
    hint = ""
    if mode != "off":
        try:
            from app.compose import has_alpha

            if win.src is not None and not has_alpha(win.src):
                hint = "Background only shows through a transparent PNG"
        except Exception:  # noqa: BLE001
            hint = ""
    try:
        win.lbl_bg_hint.setText(hint)
    except Exception:  # noqa: BLE001
        pass


def choose_background(win) -> None:
    """Pick a session background image (cover) without serializing it."""
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from app.services.image_io import load_path

    path, _ = QFileDialog.getOpenFileName(
        win, "Choose background", "",
        "Images (*.png *.jpg *.jpeg *.webp)")
    if not path:
        return
    try:
        img = load_path(Path(path)).convert("RGB")
    except Exception as e:  # noqa: BLE001
        QMessageBox.warning(win, "TRAKKART", f"Could not open background:\n{e}")
        return
    win.bg_img = img
    win.bg_name = Path(path).name
    win.bg_seq = int(getattr(win, "bg_seq", 0) or 0) + 1
    sync_bg_ui(win)
    win._schedule_refresh()
    win._status(f"Background: {win.bg_name}")


def clear_background(win) -> None:
    """Drop the session background image (keeps the mode as-is)."""
    win.bg_img = None
    win.bg_name = ""
    win.bg_seq = int(getattr(win, "bg_seq", 0) or 0) + 1
    sync_bg_ui(win)
    win._schedule_refresh()
    win._status("Background image cleared")
