"""TRAKKART export names: sizes, formats, suffixes and file stems.

SPLIT Task K group module: verbatim group moved out of ``app/exporter.py``
(constants, ``*_name`` helpers, ``sanitize_base``, ``_raster_name``).
No behavior change; ``app/exporter.py`` stays as a pure re-export facade.
"""

from __future__ import annotations

from app.canvas import MAX_DIM, MIN_DIM

OVERWRITE_MODES = ("overwrite", "skip", "rename")
EXPORT_FORMATS = ("png", "jpg", "webp")
SIZE_PRESETS = (960, 1080, 1920, 3000, 4096)
MIN_SIDE = MIN_DIM
MAX_SIDE = MAX_DIM
THUMB_LONG_SIDE = 1920
THUMB_SHORT_SIDE = 1080

SUFFIXES = {
    "image": "",  # -> {base}.{ext} per format
    "thumb_1080p": "_thumb1080p",  # -> {base}_thumb1080p.{ext}
    "vector": "_vector.svg",
    "anim": "_gif.gif",
    "metadata": "_metadata.json",
}

# Animation single file (GIF + MP4 share the stem: one motion, two codecs).
MP4_SUFFIX = "_vid.mp4"


def mp4_name(base: str) -> str:
    """`{base}_vid.mp4` (same stem as the GIF)."""
    return f"{base}{MP4_SUFFIX}"


# Animated WebP (R7): same frames as the GIF, ~1/3 the weight.
WEBP_SUFFIX = "_anim.webp"


def webp_name(base: str) -> str:
    """`{base}_anim.webp` (same frames as the GIF)."""
    return f"{base}{WEBP_SUFFIX}"


# Animated PNG/APNG (v2.x #8): same frames as the GIF, full color.
APNG_SUFFIX = "_anim.png"


def apng_name(base: str) -> str:
    """`{base}_anim.png` (same frames as the GIF)."""
    return f"{base}{APNG_SUFFIX}"


# Print master (v1.8): full-doc lossless TIFF, dialog-only extra like
# MP4/WebP (never the main format, so presets/prefs are untouched).
TIFF_SUFFIX = ".tif"


def tiff_name(base: str) -> str:
    """`{base}.tif` (full-doc RGB, LZW, DPI tags)."""
    return f"{base}{TIFF_SUFFIX}"


_FORMAT_EXT = {"png": "png", "jpg": "jpg", "webp": "webp"}


def sanitize_base(base: str) -> str:
    """Safe base name for files (other editors let you type it freely; here it is sanitized).

    No separators (anti `../`), no `_` runs or odd edges, so
    suffixes (`_gif.gif`...) never produce `__`.
    """
    from app.names import is_reserved, safe_stem

    safe = safe_stem(base, "", keep=("-", "_"), fill="_")
    while "__" in safe:
        safe = safe.replace("__", "_")
    safe = safe.strip("_-") or "cover"
    # safe_stem already suffixes reserved names, but the edge-trim above
    # can strip that `_` ("nul" -> "nul_"); re-check before returning.
    return f"{safe}_" if is_reserved(safe) else safe


def _raster_name(base: str, key: str, fmt: str) -> str:
    ext = _FORMAT_EXT[fmt]
    if key == "image":
        return f"{base}.{ext}"
    if key == "thumb_1080p":
        return f"{base}_thumb1080p.{ext}"
    raise KeyError(key)
