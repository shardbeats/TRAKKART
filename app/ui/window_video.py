"""Remaining inline video logic for MainWindow (win-first functions).

Everything else video-related already delegates to video_controller;
only the async error path still carried logic (stale-token guard plus
the live-QThread retire that must never be dropped).
"""

from __future__ import annotations


def on_video_error(win, msg: str, token: int) -> None:
    """Retire a failed video worker unless a newer generation replaced it."""
    if token != win._video_token:
        return
    from app.ui import thread_safe as _ts

    w = win._video_worker
    win._video_worker = None
    _ts.retire(w)  # never drop a live QThread (hard crash)
    win._report_error("Video error", msg)
