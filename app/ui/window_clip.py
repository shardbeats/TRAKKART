"""Remaining inline clip/motion UI logic for MainWindow (win-first functions).

Everything else clip-related already delegates to clip_controller; only the
motion-details toggle still carried logic (pure widget visibility + label).
"""

from __future__ import annotations


def toggle_motion_details(win, on: bool) -> None:
    """Show/hide the motion details box and flip its toggle label."""
    try:
        win._motion_details_box.setVisible(bool(on))
        win.btn_motion_details.setText("Details \u25be" if on else "Details \u25b8")
    except Exception:  # noqa: BLE001
        pass
