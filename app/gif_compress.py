"""Vendored gifsicle resolver and runner (offline GIF compression).

gifsicle is GPL-2.0-only and is never linked into this process: it ships as
``third_party/gifsicle/gifsicle.exe`` and is invoked only as a subprocess
(see ``third_party/gifsicle/BUILD-INFO.txt`` for provenance).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GIFSICLE_VERSION = "1.97"
GIF_COMPRESS_MODES = ("off", "balanced", "social")

_EXE_NAME = "gifsicle.exe"


def _candidates():
    """Yield candidate gifsicle locations, highest priority first."""
    seen: set[str] = set()
    ordered: list[Path] = []
    try:
        from app import paths as _paths

        # Dev: repo root. Frozen: PyInstaller bundle dir (sys._MEIPASS).
        ordered.append(_paths.bundle_path("third_party", "gifsicle", _EXE_NAME))
    except Exception:  # noqa: BLE001 - resolver must never raise
        pass
    try:
        if getattr(sys, "frozen", False):
            exe_dir = Path(sys.executable).resolve().parent
            ordered.append(exe_dir / "third_party" / "gifsicle" / _EXE_NAME)
            ordered.append(exe_dir / "_internal" / "third_party" / "gifsicle" / _EXE_NAME)
    except Exception:  # noqa: BLE001 - resolver must never raise
        pass
    try:
        ordered.append(Path(__file__).resolve().parent.parent / "third_party" / "gifsicle" / _EXE_NAME)
    except Exception:  # noqa: BLE001 - resolver must never raise
        pass
    for cand in ordered:
        key = str(cand).lower()
        if key not in seen:
            seen.add(key)
            yield cand
    try:
        on_path = shutil.which("gifsicle") or shutil.which("gifsicle.exe")
    except Exception:  # noqa: BLE001 - resolver must never raise
        on_path = None
    if on_path:
        yield Path(on_path)


def gifsicle_exe(explicit: str | None = None) -> Path | None:
    """Resolve the gifsicle binary. Returns None when missing (never raises).

    Resolution order: explicit arg -> frozen bundle dir -> repo
    ``third_party/gifsicle/`` -> PATH. An explicit path that does not point
    to an existing file resolves to None (no fallback).
    """
    if explicit is not None:
        try:
            cand = Path(explicit)
        except Exception:  # noqa: BLE001 - unparseable path counts as missing
            return None
        try:
            return cand if cand.is_file() else None
        except Exception:  # noqa: BLE001 - unreadable path counts as missing
            return None
    try:
        for cand in _candidates():
            try:
                if cand.is_file():
                    return cand
            except Exception:  # noqa: BLE001 - skip unreadable candidates
                continue
    except Exception:  # noqa: BLE001 - resolver must never raise
        return None
    return None


def run_gifsicle(src: Path, dst: Path, args: list[str], timeout_s: int) -> bool:
    """Run gifsicle on ``src``, delivering the result atomically to ``dst``.

    Executes ``[exe, *args, -o tmp, src]`` with ``subprocess.run(timeout=...)``,
    staging output in a temp file inside the destination dir and renaming it
    onto ``dst`` (atomic replace) only on success, so ``dst`` is never left
    half-written. ``args`` must not contain ``-o``/``--output``.

    Returns False (never raises) on missing binary, timeout, or non-zero exit.
    """
    try:
        exe = gifsicle_exe()
    except Exception:  # noqa: BLE001 - runner must never raise
        return False
    if exe is None:
        return False
    try:
        src_arg = str(Path(src))
        dst_path = Path(dst)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=dst_path.name + ".", suffix=".tmp", dir=str(dst_path.parent))
        os.close(fd)
        tmp = Path(tmp_name)
    except Exception:  # noqa: BLE001 - cannot stage output
        return False
    try:
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc = subprocess.run(
            [str(exe), *list(args), "-o", str(tmp), src_arg],
            timeout=timeout_s,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            creationflags=flags,
        )
        if proc.returncode != 0:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001 - best-effort cleanup
                pass
            return False
    except Exception:  # noqa: BLE001 - timeout, missing binary, spawn errors
        try:
            tmp.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass
        return False
    try:
        os.replace(tmp, dst_path)
    except Exception:  # noqa: BLE001 - cannot publish result
        try:
            tmp.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass
        return False
    return True
