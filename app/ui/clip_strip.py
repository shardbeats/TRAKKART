"""Clip filmstrip: pure layout helper + thumb row wiring."""

from __future__ import annotations

STRIP_MAX_THUMBS = 10


def strip_indices(n: int, max_thumbs: int = STRIP_MAX_THUMBS) -> list[int]:
    """Evenly spaced frame indices for the filmstrip (pure, pinned).

    Always includes 0 and the last frame; short clips show every frame.
    """
    try:
        total = max(0, int(n))
        cap = max(1, int(max_thumbs))
    except (TypeError, ValueError):
        return []
    if total <= 0:
        return []
    if total <= cap:
        return list(range(total))
    if cap == 1:
        # A one-thumb strip can only show the first frame: avoid `cap - 1`
        # division by zero for callers that pass max_thumbs<=1.
        return [0]
    return sorted({round(i * (total - 1) / (cap - 1)) for i in range(cap)})


def build_strip(win) -> None:
    """Filmstrip under the scrub row: raw proxy thumbs, click to jump.

    Thumbs are source pixels (no dither cost); the dithered canvas still
    lands async on arrival. Rebuilt on open (frames are import-fixed).
    """
    try:
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QPushButton

        from app.ui.qt_image import pil_to_pixmap
    except Exception:  # noqa: BLE001
        return
    from app.ui import clip_controller as _cc

    try:
        box = getattr(win, "_clip_strip", None)
        lay = box.layout() if box is not None else None
        if box is None or lay is None:
            return
        while lay.count():
            item = lay.takeAt(0)
            try:
                w = item.widget()
                if w is not None:
                    w.deleteLater()
            except Exception:  # noqa: BLE001
                pass
        sess = _cc._session(win)
        total = _cc.session_total(win)
        indices = _cc.strip_indices(total)
        if sess is not None:
            try:
                from app.clip_session import session_frames_at

                thumbs = list(session_frames_at(sess, indices))
            except Exception:  # noqa: BLE001
                thumbs = []
        else:
            src_frames = list(getattr(win, "_clip_frames", []) or [])
            thumbs = [src_frames[i] for i in indices
                      if i < len(src_frames)]
            indices = indices[:len(thumbs)]
        btns: list = []
        for i, thumb in zip(indices, thumbs):
            try:
                pm = pil_to_pixmap(thumb, max_side=48)
                b = QPushButton()
                b.setIcon(QIcon(pm))
                b.setIconSize(pm.size().boundedTo(QSize(36, 28)))
                b.setFixedSize(42, 34)
                b.setFlat(True)
                b.setToolTip(f"Frame {i + 1}/{total}")
                b.clicked.connect(lambda _c=False, j=i: _cc.scrub(win, int(j)))
                lay.addWidget(b)
                btns.append((b, int(i)))
            except Exception:  # noqa: BLE001
                continue
        lay.addStretch()
        win._clip_thumb_btns = btns
    except Exception:  # noqa: BLE001
        pass
    try:
        _cc.highlight_strip(win, int(getattr(win, "_clip_start", 0) or 0))
    except Exception:  # noqa: BLE001
        pass


def clear_strip(win) -> None:
    """Drop the filmstrip (close clip)."""
    try:
        box = getattr(win, "_clip_strip", None)
        lay = box.layout() if box is not None else None
        if lay is not None:
            while lay.count():
                item = lay.takeAt(0)
                try:
                    w = item.widget()
                    if w is not None:
                        w.deleteLater()
                except Exception:  # noqa: BLE001
                    pass
        win._clip_thumb_btns = []
    except Exception:  # noqa: BLE001
        pass


def highlight_strip(win, idx: int) -> None:
    """Amber frame on the thumb nearest the canvas (cheap, sync)."""
    try:
        btns = list(getattr(win, "_clip_thumb_btns", []) or [])
        if not btns:
            return
        best = min(btns, key=lambda bj: abs(int(bj[1]) - int(idx)))[1]
        for b, j in btns:
            try:
                b.setStyleSheet(
                    "border: 2px solid #F5A623; border-radius: 2px;"
                    if int(j) == int(best) else "")
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


__all__ = ["STRIP_MAX_THUMBS", "strip_indices", "build_strip",
           "clear_strip", "highlight_strip"]
