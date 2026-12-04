"""Qt key-event entry points for MainWindow (win-first functions).

Both shortcuts live here together (compare-hold and video playpause) so the
accept-vs-propagate order stays in one place. Each returns True when the event
was handled; the MainWindow wrapper calls super() only when False.
"""

from __future__ import annotations


def key_press(win, event) -> bool:
    """Dispatch compare-hold and playpause shortcuts. True when handled."""
    try:
        from app import shortcuts as _keys

        hold = _keys.effective_for(win, "view_compare_hold")
        if (hold and _keys.event_matches(event, hold)
                and not event.isAutoRepeat() and win.src is not None):
            win._comparing = True
            win._paint_compare_orig()
            event.accept()
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        from PySide6.QtWidgets import QApplication as _QApp
        from PySide6.QtWidgets import QAbstractSpinBox as _QAbs
        from PySide6.QtWidgets import QComboBox as _QCmb
        from PySide6.QtWidgets import QLineEdit as _QLE
        from PySide6.QtWidgets import QPlainTextEdit as _QPTE
        from PySide6.QtWidgets import QTextEdit as _QTE

        from app import shortcuts as _keys2

        seq = _keys2.effective_for(win, "video_playpause")
        if seq and _keys2.event_matches(event, seq) and not event.isAutoRepeat():
            fw = _QApp.focusWidget()
            editable = isinstance(fw, (_QLE, _QAbs, _QTE, _QPTE))
            if isinstance(fw, _QCmb) and fw.isEditable():
                editable = True
            if not editable:
                win._on_video_playpause()
                event.accept()
                return True
    except Exception:  # noqa: BLE001
        pass
    try:
        from PySide6.QtWidgets import QApplication as _QApp2
        from PySide6.QtWidgets import QAbstractSpinBox as _QAbs2
        from PySide6.QtWidgets import QComboBox as _QCmb2
        from PySide6.QtWidgets import QLineEdit as _QLE2
        from PySide6.QtWidgets import QPlainTextEdit as _QPTE2
        from PySide6.QtWidgets import QTextEdit as _QTE2

        from app import shortcuts as _keys3

        seq = _keys3.effective_for(win, "view_motors_grid")
        if seq and _keys3.event_matches(event, seq) and not event.isAutoRepeat():
            if _QApp2.activeModalWidget() is not None:
                return False
            fw = _QApp2.focusWidget()
            editable = isinstance(fw, (_QLE2, _QAbs2, _QTE2, _QPTE2))
            if isinstance(fw, _QCmb2) and fw.isEditable():
                editable = True
            if not editable:
                win.open_motors_grid()
                event.accept()
                return True
    except Exception:  # noqa: BLE001
        pass
    return False


def key_release(win, event) -> bool:
    """Release the compare-hold overlay. True when handled."""
    try:
        from app import shortcuts as _keys

        hold = _keys.effective_for(win, "view_compare_hold")
        if (hold and _keys.event_matches(event, hold)
                and not event.isAutoRepeat() and win._comparing):
            win._comparing = False
            win._paint_compare_result()
            event.accept()
            return True
    except Exception:  # noqa: BLE001
        pass
    return False
