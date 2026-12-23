"""MainWindow session state defaults (single source, API-stable).

`WindowState` owns the plain-data session defaults that used to be
inline literals in `MainWindow.__init__`; the window copies them onto
the same `win.*` attribute names, so every controller keeps working
untouched. Deliberately excluded (live/Qt-owned, still set directly
on the window): image pixels (`src`/`result`/`bg_img`/`morph_src`),
`HistoryStore`/`ImageHistory`/`RecipeUndo`, workers/timers/watchers,
`out_dir`/`store`/`_prefs_path` (constructor args).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class WindowState:
    """Plain session data with the legacy `MainWindow` defaults."""

    src_name: str = "trakkart_cover"
    bg_name: str = ""
    bg_seq: int = 0
    crop_fx: float = 50.0
    crop_fy: float = 50.0
    crop_zoom: float = 1.0
    _canvas_link: bool = False
    _canvas_link_ratio: float = 1.0
    _batch_start: float = 0.0
    _batch_out: Path | None = None
    _batch_zip: bool = False
    _batch_cancel: list = field(default_factory=lambda: [False])
    _export_sync: bool = False
    _vector_export: bool = False
    _vector_cell: int = 8
    _vector_black: bool = False
    _gif_export: bool = False
    _gif_frames: int = 6
    _gif_mode: str = "both"
    _gif_fps: int = 8
    _gif_size: int = 1200
    _gif_pingpong: bool = False
    _export_size: int = 3000
    _export_format: str = "png"
    _export_quality: int = 90
    duotone_dark: str = ""
    duotone_light: str = ""
    border_color: str = "#000000"
    _palette_base: str = "SLIME"
    _palette_dirty: bool = False
    _palette_locks: list = field(default_factory=list)
    _adjust_locks: dict = field(default_factory=dict)
    fx_stack_data: list = field(default_factory=list)
    _preview_token: int = 0
    _preview_pending: bool = False
    _preview_is_proxy: bool = False
    _refine_t0: float = 0.0
    _refine_gen: int = 0
    _refine_gen_started: int = -1
    _comparing: bool = False
    _show_safe: bool = True
    _sp404_preview: bool = False
    _cvd_mode: str = "off"
    _video_on: bool = False
    _video_frames: list = field(default_factory=list)
    _video_idx: int = 0
    _video_playing: bool = True
    _video_token: int = 0
    _video_pending: bool = False
    _video_fingerprint: str = ""
    _video_fingerprint_req: str = ""
    _video_is_draft: bool = False
    morph_path: str = ""
    morph_list: list = field(default_factory=list)
    _envelopes: dict = field(default_factory=dict)
    _mod: dict = field(default_factory=dict)
    _mod_scrub: float = 0.0
    _mod_source_cfg: dict = field(default_factory=dict)
    _clip_frames: list = field(default_factory=list)
    _clip_session: object = None
    _clip_window_start: int = 0
    _clip_info: dict = field(default_factory=dict)
    _clip_start: int = 0
    _clip_end: int = -1
    _clip_dither_cache: dict = field(default_factory=dict)
    _clip_audio: str = ""
    _clip_playing: bool = False
    _clip_token: int = 0
    _clip_pending: object = None
    _watch_src: Path | None = None
    _watch_dst: Path | None = None
    _watch_preset: str = ""
    _watch_busy: bool = False
    _watch_pending: bool = False
    _watch_cancel: list = field(default_factory=lambda: [False])
    viewport_mode: str = "live"
    _full_preview: bool = False
    _last_preview_side: int | None = None
    _last_recipe: dict | None = None
    _last_recipe_name: str = ""
    _last_recipe_t: float = 0.0
    _session_restored: bool = False


__all__ = ["WindowState"]
