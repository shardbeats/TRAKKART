"""Clip controller: session-only clip store + timeline scrub + play.

Thin re-export facade (SPLIT Task E): the logic lives in focused
group modules; this module keeps every name ever used outside
(including the privates `_busy`, `_free_path`, `_export_fps`,
`_recipe_key` and the `STRIP_MAX_THUMBS`/`strip_indices` pins) so no
importer or monkeypatch changes behaviour.
"""

from __future__ import annotations

from app.ui.clip_export import (
    _clip_base, _free_path, clear_audio, clip_names, export_clip,
    pick_audio, render_clip_export, render_clip_export_long,
    render_clip_export_session,
)
from app.ui.clip_io import (
    close_clip, open_dialog, open_path, set_in_at_playhead,
    set_out_at_playhead, set_range,
)
from app.ui.clip_playback import (
    _busy, _cache_cap, _ensure_window, _launch_clip_frame,
    _on_clip_frame_done, _on_clip_frame_error, _paint_clip_frame,
    _src_frame, _wanted_index, _worker_running, next_frame, playpause,
    request_clip_frame, scrub, show_frame, stop,
)
from app.ui.clip_recipe import (
    _recipe_key, _replace, dithered_frame, note_preset_changed, sync_info,
    sync_ui,
)
from app.ui.clip_state import (
    _export_fps, _session, clip_fps, has_clip, motion_source,
    set_motion_source, sync_clip_bar, session_total, trim_range, trimmed,
)
from app.ui.clip_strip import (
    STRIP_MAX_THUMBS, build_strip, clear_strip, highlight_strip,
    strip_indices,
)

__all__ = ["has_clip", "clip_fps", "motion_source", "set_motion_source",
           "sync_clip_bar",
           "trimmed", "_session", "session_total", "trim_range",
           "_ensure_window", "_src_frame", "_cache_cap",
           "open_dialog", "open_path", "close_clip",
           "set_range", "set_in_at_playhead", "set_out_at_playhead",
           "scrub", "show_frame", "playpause",
           "next_frame", "stop", "sync_info", "sync_ui",
           "dithered_frame", "note_preset_changed",
           "request_clip_frame", "strip_indices",
           "build_strip", "clear_strip", "highlight_strip",
           "pick_audio", "clear_audio", "clip_names", "render_clip_export",
           "render_clip_export_long", "render_clip_export_session",
           "export_clip",
           "_busy", "_free_path", "_export_fps", "_recipe_key",
           "_paint_clip_frame", "_worker_running", "_launch_clip_frame",
           "_wanted_index", "_on_clip_frame_done", "_on_clip_frame_error",
           "_replace", "_clip_base", "STRIP_MAX_THUMBS"]
