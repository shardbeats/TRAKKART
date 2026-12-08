"""Shared headless contract (GPL-3.0-only): bundled seeding + one-file bundle.

Single home for what the headless CLI (`app.cli`) and the MCP stdio
server (`app.mcp`) share: frozen-safe seeding of bundled presets /
palettes and the one-file batch bundle path. No Qt, no network —
safe for `--cli` / `--mcp` subprocess probes.
"""

from __future__ import annotations


def seed_bundled() -> None:
    """Frozen-safe seeding, same as run_cli (fresh machine, empty data dir)."""
    from app.paths import get_palettes_dir, get_presets_dir
    from app.palette_library import ensure_bundled_palettes
    from app.presets import ensure_bundled

    ensure_bundled(get_presets_dir())
    ensure_bundled_palettes(get_palettes_dir())


def single_bundle(src, dst, preset) -> dict:
    """One file through the batch bundle path (thin over `cli._single`)."""
    from pathlib import Path

    from app.cli import _single

    return _single(Path(src), Path(dst), preset)


__all__ = ["seed_bundled", "single_bundle"]
