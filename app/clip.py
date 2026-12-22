"""TRAKKART clip import (v2.0 Fase A): short clips as first-class input.

Stills stay the core product; a short clip becomes a session-only input
that the still pipeline dithers frame by frame (Fase B). Offline,
Pillow+numpy only (+ imageio-ffmpeg for MP4, same opt-in video backend
as MP4 export). Deterministic, no network.

Rules (see ROADMAP v2.0):
- Session-only: frames live in RAM, never in presets/batch.
- Cap 120f at a 720p proxy (long side <= 720): editing stays light.
- Supported: MP4-family containers (.mp4/.mov/.mkv/.avi/.m4v/.webm,
  any container imageio-ffmpeg reads frames from) + .gif/.webp.
  Without the video backend every
  entry point raises VideoBackendMissing (clean message, no traceback).
- Trim is a [start, end] index range over the imported frames.
- Audio: none in-app (visual preview only); a soundtrack joins at
  MP4 export (Fase C mux).

Thin re-export facade (SPLIT Task J): the logic lives in focused
group modules (`clip_probe` = backend/probe/meta/dims,
`clip_read` = proxy/import/trim/full-length plan,
`clip_dither` = seeds/spec/dither/zip,
`clip_mux` = mp4/audio/scratch/mux/full-length render); this module
keeps every name ever used outside (including the privates
`_require_clip_io`, `_proxy_dims`, `_fit_proxy`, `_clamp_fps`,
`_anim_info`, `_read_anim_frames`, `_read_anim_pil`, `_probe_meta`,
`_read_mp4`, `_spec_for`, `_mp4_duration`, `_scratch_path`,
`_SEED_ATTRS`, `MIN/MAX_CLIP_FPS` and the `VideoBackendMissing`
pin) so no importer or monkeypatch changes behaviour.
"""

from __future__ import annotations

from app.clip_dither import (
    _SEED_ATTRS, _spec_for, dither_clip, iter_dither_clip, save_clip_zip,
)
from app.clip_mux import (
    CLIP_QUALITY_FACTOR, CLIP_QUALITY_Q, CLIP_SOURCE_SIDE,
    _mp4_duration, _scratch_path, audio_duration, iter_dither_source,
    iter_dither_trim_source, mux_soundtrack, track_fit_note,
    write_clip_mp4, write_clip_mp4_long,
)
from app.clip_probe import (
    CLIP_ANIM_EXTS, CLIP_EXTS, CLIP_VIDEO_EXTS, MAX_CLIP_FPS,
    MIN_CLIP_FPS, VideoBackendMissing, _anim_info, _clamp_fps,
    _probe_meta, _require_clip_io, has_clip_io, source_dims,
)
from app.clip_read import (
    CLIP_MAX_FRAMES, CLIP_PROXY_SIDE, LONG_MP4_MAX_FRAMES,
    _fit_proxy, _proxy_dims, _read_anim_frames, _read_anim_pil,
    _read_mp4, clip_duration, clip_full_length, import_clip,
    iter_source_frames, trim_clip,
)
from app.clip_session import (
    CLIP_PROXY_CRF, CLIP_PROXY_MAX_BYTES, CLIP_PROXY_PRESET,
    CLIP_WINDOW_FRAMES, ClipProxyError, ClipSession, build_proxy,
    iter_session_frames, open_clip_session, prune_clip_proxies,
    proxy_cache_path, session_frame, session_frames_at, session_window,
)

__all__ = ["CLIP_MAX_FRAMES", "CLIP_PROXY_SIDE", "CLIP_SOURCE_SIDE",
           "CLIP_QUALITY_Q", "CLIP_QUALITY_FACTOR", "CLIP_EXTS",
           "CLIP_VIDEO_EXTS", "CLIP_ANIM_EXTS",
           "VideoBackendMissing", "has_clip_io",
           "import_clip", "trim_clip", "clip_duration",
           "source_dims", "audio_duration", "track_fit_note",
           "iter_dither_clip", "dither_clip",
           "save_clip_zip", "write_clip_mp4", "mux_soundtrack",
           "LONG_MP4_MAX_FRAMES", "clip_full_length",
           "iter_source_frames", "iter_dither_source",
           "iter_dither_trim_source",
           "write_clip_mp4_long",
           "MIN_CLIP_FPS", "MAX_CLIP_FPS",
           "CLIP_PROXY_CRF", "CLIP_PROXY_PRESET", "CLIP_PROXY_MAX_BYTES",
           "CLIP_WINDOW_FRAMES", "ClipProxyError", "ClipSession",
           "open_clip_session", "build_proxy", "proxy_cache_path",
           "prune_clip_proxies", "session_window", "session_frame",
           "session_frames_at", "iter_session_frames",
           "_require_clip_io", "_proxy_dims", "_fit_proxy",
           "_clamp_fps", "_anim_info", "_read_anim_frames",
           "_read_anim_pil", "_probe_meta", "_read_mp4",
           "_spec_for", "_SEED_ATTRS",
           "_mp4_duration", "_scratch_path"]
