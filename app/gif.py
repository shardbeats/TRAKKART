"""Animated TRAKKART GIF (GPL-3.0-only). Pillow only, no ffmpeg.

Modes:
  phase  = dither-matrix march (clean, ordered methods)
  hue    = hue cycle (sinus, loops perfectly) + soft light sweep
  both   = phase + hue (legacy default)
  glitch = CRT glitch anim (chroma + slice + wave) + phase march
   mix    = phase + hue + glitch + light sweep + grain shimmer (all together)

ED methods (floyd/atkinson/...) ignore `phase`, so glitch/mix keep
them alive via post-fx animation. Everything deterministic:
same inputs -> same bytes (seed + frame index, no random).

Canonical shim (R2 split): the code lives in app.anim.* and this
module re-exports the full public API so existing imports keep working.
"""

from __future__ import annotations

from app.anim.frames import (GIF_MODE_INFO, _canvas_a, _dissolve_adjust,  # noqa: F401
                             _dissolve_paint, _dissolve_shade, _dissolve_style,
                             _dissolve_tint, _dissolve_trail, _morph_loop,
                             _split_chain_entries, gif_dissolve_frames, gif_frames,
                             gif_morph_frames, iter_dissolve_frames,
                             iter_gif_frames, iter_morph_frames, mode_desc,
                             mode_label)
from app.anim.io import _fit_small, _pingpong, save_apng, save_gif, save_webp  # noqa: F401
from app.anim.limits import (CLIP_MP4_BPX_PER_NOISE, CLIP_MP4_BPX_QUIET,  # noqa: F401
                             GIF_FRAMES_SUGGESTED, GIF_FPS_SUGGESTED, GIF_LIMIT_SIDE,  # noqa: F401
                             GIF_MAX_FPS, GIF_MAX_FRAMES, GIF_MAX_SIDE, GIF_MIN_FPS,
                             GIF_MIN_FRAMES, GIF_MIN_SIDE, GIF_MODES,
                             MAX_GIF_PIXELS, GIF_LIST_MAX, MAX_MP4_FRAMES, MP4_STREAM_MAX,
                             MAX_TOTAL_FRAMES,
                             MP4_BYTES_PER_PX_HOLD, MP4_BYTES_PER_PX_TRANS, MP4_SIZES,
                             VIDEO_DEFAULT_SIZE, VIDEO_MAX_SIZE, VIDEO_MIN_SIZE)
from app.anim.plan import (Segment, _check_gif_budget, _clamp_frames, estimate_apng, estimate_clip_mp4,  # noqa: F401
                           estimate_gif, estimate_gif_compressed,
                           estimate_mp4, estimate_webp, _even_down,
                           leg_transitions, mp4_dims, mp4_dims_exact, plan_segments,
                           plan_dissolve, segment_total, solve_hold_for_length)


__all__ = ["GIF_MODES", "GIF_MODE_INFO", "mode_label", "mode_desc",
           "GIF_MAX_SIDE", "GIF_MIN_SIDE", "GIF_LIMIT_SIDE",
           "GIF_MIN_FPS", "GIF_MAX_FPS", "GIF_MIN_FRAMES", "GIF_MAX_FRAMES",
           "GIF_FPS_SUGGESTED", "GIF_FRAMES_SUGGESTED",
           "VIDEO_DEFAULT_SIZE", "VIDEO_MIN_SIZE", "VIDEO_MAX_SIZE",
           "_fit_small", "_clamp_frames",
           "_dissolve_style", "_dissolve_tint", "_dissolve_trail",
           "_dissolve_shade", "_dissolve_paint", "_dissolve_adjust",
           "_pingpong", "gif_frames",
           "MAX_TOTAL_FRAMES", "GIF_LIST_MAX", "MAX_MP4_FRAMES", "MP4_STREAM_MAX",
           "plan_dissolve", "solve_hold_for_length", "leg_transitions",
           "Segment", "plan_segments", "segment_total",
           "_canvas_a", "_split_chain_entries",
           "iter_dissolve_frames", "_morph_loop", "iter_morph_frames",
           "iter_gif_frames",
           "gif_dissolve_frames", "gif_morph_frames",
           "MAX_GIF_PIXELS", "_check_gif_budget", "save_gif",
           "estimate_gif", "save_webp", "estimate_webp", "estimate_gif_compressed",
           "save_apng", "estimate_apng",
           "MP4_BYTES_PER_PX_TRANS", "MP4_BYTES_PER_PX_HOLD", "MP4_SIZES",
           "CLIP_MP4_BPX_QUIET", "CLIP_MP4_BPX_PER_NOISE",
           "_even_down", "mp4_dims", "mp4_dims_exact", "estimate_mp4", "estimate_clip_mp4"]
