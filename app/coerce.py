"""Shared numeric coercion helpers (single home for _num/_clamp clones)."""

from __future__ import annotations

import math


def num(value, default: float) -> float:
    """Coerce to float; non-numeric / NaN / inf fall back to `default`."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return float(default)
    if math.isnan(f) or math.isinf(f):
        return float(default)
    return f


def clamp(value, lo: float, hi: float) -> float:
    """Clamp to [lo, hi]; non-numeric / NaN / inf fall back to `lo`."""
    v = num(value, lo)
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def coerce_float(value, default: float) -> float:
    """Coerce to float without finiteness checks (None -> default)."""
    if value is None:
        return float(default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def coerce_int(value, default: int) -> int:
    """Coerce to int without finiteness checks (None -> default)."""
    if value is None:
        return int(default)
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def coerce_seed(seed) -> int:
    """Coerce any seed to a uint32 int (bad types -> 0, never raises)."""
    try:
        return int(seed) % (2 ** 32)
    except (TypeError, ValueError):
        return 0
