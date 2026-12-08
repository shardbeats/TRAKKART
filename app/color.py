"""Shared color math (single home for parse_hex/luma/_rgb clones)."""

from __future__ import annotations


def parse_hex(color: str) -> tuple[int, int, int] | None:
    """Parse #RRGGBB (leading # optional); None on any garbage."""
    s = (color or "").strip().lstrip("#")
    if len(s) != 6:
        return None
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return None


def luma_rec601(arr):
    """Raw Rec.601 luminance (no 0-255 normalization)."""
    return 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]


def luma01(arr):
    """Rec.601 luminance normalized to 0-1."""
    return luma_rec601(arr) / 255.0


def smoothstep01(x):
    """Smoothstep k*k*(3-2k) elementwise."""
    return x * x * (3.0 - 2.0 * x)


def ensure_rgb(img):
    """PIL image -> RGB mode."""
    return img.convert("RGB")
