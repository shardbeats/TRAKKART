"""Dialog openers with inline bodies for MainWindow (win-first functions).

Covers the openers that still carried logic (tutorial, samples, motors
grid). The pure one-line openers (about, shortcuts, manual, logs, settings)
already delegate and stay untouched.
"""

from __future__ import annotations


def show_tutorial(win, manual: bool = False) -> None:
    """Run the first-run tour dialog and mark it seen."""
    from app.tutorial import ensure_samples, mark_seen
    from app.ui.tutorial_dialog import TutorialDialog

    try:
        ensure_samples()
    except Exception:  # noqa: BLE001
        pass
    dlg = TutorialDialog(parent=win)
    dlg.exec()
    try:
        mark_seen()
    except Exception:  # noqa: BLE001
        pass
    if manual:
        win._status("Quick tour done")


def open_samples(win) -> None:
    """Reveal the bundled sample images in the file manager."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    from app.tutorial import ensure_samples

    try:
        paths = ensure_samples()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths[0].parent)))
        win._status(f"Samples: {len(paths)} images")
    except Exception as e:  # noqa: BLE001
        win._status(f"Samples unavailable: {e}")


def open_motors_grid(win) -> None:
    """Motors grid: compare all 38 dither engines on the current image."""
    if win.src is None:
        win._status("Open an image first")
        return
    from app.ui.motors_dialog import MotorsDialog

    MotorsDialog(win).exec()
