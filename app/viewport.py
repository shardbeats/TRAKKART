"""TRAKKART viewport modes (GPL-3.0-only). No Qt, pure logic.

Full / Live / Still (debounced live-iteration control):
- full:  debounce 0ms, every change re-renders immediately (fast machines).
- live:  debounced preview; core-adjust sliders refresh sooner (120ms)
          than heavy ones (350ms). Default.
- still:  no auto-refresh at all; refresh via Refresh (F5) only.
          For weak PCs or huge canvases.

Fast path: HEAVY_PARAMS need the long debounce; everything else is fast.
"""

from __future__ import annotations

MODES = ("full", "live", "still")

LIVE_FAST_MS = 120
LIVE_SLOW_MS = 350

# Params whose render cost spikes (blur/denoise convolve full-res).
HEAVY_PARAMS = ("pre_blur", "pre_denoise", "pre_smooth")

try:
    from app.kernels import ED_METHODS as _ED_METHODS
except Exception:  # noqa: BLE001
    _ED_METHODS = (
        "floyd", "atkinson", "burkes", "sierra", "jjn", "stucki",
        "stevenson", "shiaufan", "filterlite", "sierralite", "sierra3",
    )

# Serial diffusion methods: per-pixel dependency, no cheap path even with
# numba on large canvases, so sliders must not render them synchronously.
HEAVY_METHODS = tuple(_ED_METHODS) + ("hilbert",)


def normalize_mode(mode: str | None) -> str:
    m = str(mode or "").lower()
    return m if m in MODES else "live"


def resolve_interval(mode: str | None, fast: bool = False) -> int | None:
    """Debounce ms for a change, or None (still = no auto-refresh)."""
    m = normalize_mode(mode)
    if m == "full":
        return 0
    if m == "still":
        return None
    return LIVE_FAST_MS if fast else LIVE_SLOW_MS


def is_heavy_preset(preset) -> bool:
    """True when a background thread pays off (pre-FX or serial diffusion)."""
    try:
        method = str(getattr(preset, "method", "") or "").lower()
    except Exception:  # noqa: BLE001
        method = ""
    if method in HEAVY_METHODS:
        return True
    try:
        blur = float(getattr(preset, "pre_blur", 0.0) or 0.0)
        denoise = int(getattr(preset, "pre_denoise", 0) or 0)
        smooth = float(getattr(preset, "pre_smooth", 0.0) or 0.0)
    except (TypeError, ValueError):
        blur = denoise = smooth = 0.0
    try:
        ink = float(getattr(preset, "pre_ink", 0.0) or 0.0)
    except (TypeError, ValueError):
        ink = 0.0
    # Ink joins the heavy set (H2): its solver bake (~0.7s) must never run
    # synchronously on the GUI thread; worker + draft tier handle it.
    return blur > 0 or denoise > 0 or smooth > 0 or ink > 0


def mode_label(mode: str | None) -> str:
    return {"full": "Full", "live": "Live", "still": "Still"}.get(normalize_mode(mode), "Live")


__all__ = [
    "HEAVY_METHODS",
    "HEAVY_PARAMS",
    "LIVE_FAST_MS",
    "LIVE_SLOW_MS",
    "MODES",
    "is_heavy_preset",
    "mode_label",
    "normalize_mode",
    "resolve_interval",
]
