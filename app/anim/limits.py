"""Animation budget constants (R2 split step 1: zero-dependency leaf).

Single home for GIF/MP4 caps. app.gif imports from here; external
callers keep importing from app.gif (shim).
"""

from __future__ import annotations

GIF_MODES = ("phase", "hue", "both", "glitch", "mix", "crt", "dissolve", "morph", "mod")

GIF_MAX_SIDE = 480
GIF_MIN_SIDE = 240
GIF_LIMIT_SIDE = 8000  # canvas rules: the anim ships at document size
GIF_MIN_FPS = 2
GIF_MAX_FPS = 60
GIF_MIN_FRAMES = 2
GIF_MAX_FRAMES = 64
# Suggested (editable combos: the list guides, the value is free).
GIF_FPS_SUGGESTED = (8, 12, 24, 30, 48, 60)
GIF_FRAMES_SUGGESTED = (4, 6, 8, 12, 24, 32, 48, 64, 96, 128, 256, 450, 900)
# Full-canvas video preview (customizable, default 1200).
VIDEO_DEFAULT_SIZE = 1200
VIDEO_MIN_SIZE = 480
VIDEO_MAX_SIZE = 1920

#: Hard cap on total built frames (transitions + holds + pads).
#: GIF/preview stay here (RAM + format + browsers choke past ~25MB).
MAX_TOTAL_FRAMES = 256
#: GIF/WebP/APNG list cap, independent from MP4: 15s x 60fps = 900f.
#: The MP4 path streams (O(1) RAM) and never depends on this number.
GIF_LIST_MAX = 900
#: Alias documenting MP4's independent ceiling (60s x 60fps streamed).
MAX_MP4_FRAMES = 3600
MP4_STREAM_MAX = MAX_MP4_FRAMES

#: RAM budget for a GIF frame list (pixels): beyond this save_gif would
#: transiently hold ~4 bytes/px (caller list + paletted copy) and OOM a
#: typical machine. Checked with planned totals (builders, approx) and
#: exact dims (save_gif): fewer Frames/Hold, smaller canvas, or WebP/MP4.
MAX_GIF_PIXELS = 1_200_000_000

#: Calibrated H.264 cost at quality=8 (measured 256px bayer8, x264/yuv420p):
#: dithered transition frames are near-incompressible noise (~0.43 B/px),
#: duplicated assembled holds collapse to near-zero (~0.011 B/px, ~40x).
MP4_BYTES_PER_PX_TRANS = 0.43
MP4_BYTES_PER_PX_HOLD = 0.011

#: Clip MP4 cost at quality=8 (measured 720x405 bayer4 BW, x264/yuv420p):
#: quiet (grain 0, moving content) ~0.025 B/px/f; grain 30 ~0.216 B/px/f.
#: Animated grain/dust is fresh noise every frame, so the rate grows
#: ~0.006 B/px per noise point. Rough (±2x across methods/sizes), used
#: only for plan warnings, never to block.
CLIP_MP4_BPX_QUIET = 0.03
CLIP_MP4_BPX_PER_NOISE = 0.006

#: MP4 long-side choices (main image always stays at canvas size).
MP4_SIZES = ("Canvas", "1080p", "720p")

__all__ = ["GIF_MODES", "GIF_MAX_SIDE", "GIF_MIN_SIDE", "GIF_LIMIT_SIDE",
           "GIF_MIN_FPS", "GIF_MAX_FPS", "GIF_MIN_FRAMES", "GIF_MAX_FRAMES",
           "GIF_FPS_SUGGESTED", "GIF_FRAMES_SUGGESTED",
           "VIDEO_DEFAULT_SIZE", "VIDEO_MIN_SIZE", "VIDEO_MAX_SIZE",
           "MAX_TOTAL_FRAMES", "GIF_LIST_MAX", "MAX_MP4_FRAMES", "MP4_STREAM_MAX",
           "MAX_GIF_PIXELS",
           "MP4_BYTES_PER_PX_TRANS", "MP4_BYTES_PER_PX_HOLD", "MP4_SIZES",
           "PHOTOSENSITIVE_MODES", "PHOTOSENSITIVE_MIN_FPS",
           "photosensitive_hint"]

#: Full-frame sweep modes that can exceed 3 flashes/s at high fps
#: (WCAG 2.3.1): informative only, never a limit (the owner owns motion).
PHOTOSENSITIVE_MODES = ("phase", "hue", "both", "mix")
PHOTOSENSITIVE_MIN_FPS = 30


def photosensitive_hint(mode: str, fps: int | float) -> str | None:
    """Honest one-liner for risky motion combos (§12 E4), else None.

    `phase` is the dot march, `hue` the color cycle; `both`/`mix`
    include them. Only informs: export is never limited.
    """
    try:
        rate = float(fps)
    except (TypeError, ValueError):
        return None
    if str(mode or "") in PHOTOSENSITIVE_MODES and rate >= PHOTOSENSITIVE_MIN_FPS:
        return (f"Photosensitive: {mode} at {int(rate)}fps can exceed "
                f"3 flashes/s — pause anytime (P). Export is not limited.")
    return None
