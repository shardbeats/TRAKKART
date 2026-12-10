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
from typing import NamedTuple

from app.anim.limits import GIF_MAX_SIDE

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


class LadderStep(NamedTuple):
    """One compression attempt: gifsicle ``flags`` plus a downscale cap.

    ``scale`` is a max-long-side cap in pixels (``None`` keeps full
    resolution); only the final rung of a targeted ladder may carry one.
    """

    flags: list[str]
    scale: float | None


PRESET_FLAGS: dict[str, list[str]] = {
    "balanced": ["-O3", "--lossy=80"],
    "social": ["-O3", "--lossy=150", "--colors=128"],
}

#: Second social rung: same lossy squeeze with a halved palette.
_SOCIAL_SMALL_FLAGS: list[str] = ["-O3", "--lossy=150", "--colors=64"]

#: Final-rung downscale cap (px): inputs with a longer side than this are
#: shrunk to fit before the last gifsicle pass. Single source: GIF_MAX_SIDE
#: (app.anim.limits), so routine clips keep full resolution while oversized
#: ones still fit a target; small inputs therefore never downscale (the rung
#: just retries the harder flags at full resolution).
_FINAL_RUNG_CAP_PX = float(GIF_MAX_SIDE)

#: Per-rung gifsicle timeout (s).
_RUN_TIMEOUT_S = 120

#: Decimal megabytes (matches the plan-line estimates elsewhere).
_MB = 1_000_000

#: Note appended when gifsicle is missing or every rung fails.
_FALLBACK_NOTE = "gifsicle unavailable, Pillow fallback used"


def _mb_str(n_bytes: int) -> str:
    """Format a byte count as decimal MB with one decimal."""
    return f"{max(0, int(n_bytes)) / _MB:.1f}"


def ladder_steps(preset: str, target_mb: int | None) -> list[LadderStep]:
    """Compression rungs for ``preset``: first rung under target wins.

    ``off`` needs no work (empty ladder); unknown presets fall back to
    ``balanced``. Without a target (or for ``balanced``) there is a single
    best-effort rung at full resolution. The targeted ``social`` ladder
    tightens the palette first and only the final rung may downscale
    (capped at ``_FINAL_RUNG_CAP_PX`` long side).
    """
    name = str(preset if preset is not None else "balanced")
    if name == "off":
        return []
    if name not in PRESET_FLAGS:
        name = "balanced"
    if target_mb is None or name == "balanced":
        return [LadderStep(flags=list(PRESET_FLAGS[name]), scale=None)]
    return [
        LadderStep(flags=list(PRESET_FLAGS["social"]), scale=None),
        LadderStep(flags=list(_SOCIAL_SMALL_FLAGS), scale=None),
        LadderStep(flags=list(_SOCIAL_SMALL_FLAGS), scale=_FINAL_RUNG_CAP_PX),
    ]


def fallback_compress(frames, path: str | Path, preset: str, fps: int) -> Path:
    """Pillow-only recompress: dedupe exact-duplicate consecutive frames.

    Collapses runs of identical frames (durations merge: Pillow already
    fuses identical hold frames cheaply, so dropping them is the whole
    merge), steps the shared palette down to 64 colors for ``social``,
    then writes via ``save_gif``. Dependency-free by design.
    """
    from PIL import Image

    from app.gif import save_gif

    if not frames:
        raise ValueError("no frames")
    try:
        fps_v = max(2, min(60, int(fps)))
    except (TypeError, ValueError):
        fps_v = 8
    kept: list[Image.Image] = []
    for frame in frames:
        cur = frame if frame.mode == "RGB" else frame.convert("RGB")
        if kept:
            prev = kept[-1]
            if prev.size == cur.size and prev.tobytes() == cur.tobytes():
                continue
        kept.append(cur)
    if str(preset) == "social" and kept:
        base = kept[0].quantize(colors=64, method=Image.MEDIANCUT, dither=Image.NONE)
        kept = [item.quantize(palette=base, dither=Image.NONE).convert("RGB") for item in kept]
    return save_gif(kept, Path(path), fps=fps_v)


def _target_bytes(target_mb: int | None) -> int | None:
    """Target in bytes, or None for best-effort (missing/invalid/non-positive)."""
    if target_mb is None:
        return None
    try:
        value = int(float(target_mb) * _MB)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _read_frames(dest: Path) -> tuple[list, int]:
    """Read back GIF frames as RGB plus fps from the first duration."""
    from PIL import Image

    frames: list[Image.Image] = []
    fps = 8
    with Image.open(dest) as im:
        try:
            duration = int(im.info.get("duration", 0))
        except (TypeError, ValueError):
            duration = 0
        if duration > 0:
            fps = max(2, min(60, round(1000 / duration)))
        try:
            count = im.n_frames
        except AttributeError:
            count = 1
        for index in range(max(1, int(count))):
            try:
                im.seek(index)
            except EOFError:
                break
            frames.append(im.convert("RGB"))
    if not frames:
        raise ValueError(f"no frames in {dest}")
    return frames, fps


def _scratch_tmp(dest: Path, suffix: str) -> Path:
    """Create an empty temp file next to ``dest`` (same dir, caller deletes)."""
    fd, name = tempfile.mkstemp(prefix=dest.name + ".", suffix=suffix, dir=str(dest.parent))
    os.close(fd)
    return Path(name)


def _run_ladder(dest: Path, preset: str, steps: list[LadderStep], orig_size: int,
                target_mb: int | None, target_bytes: int | None, notify: list[str]) -> Path | None:
    """Try each rung on a same-dir temp file; first rung under target wins.

    The finished temp is atomically moved onto ``dest`` (``os.replace``).
    Returns ``dest`` on success (notes appended) or None when every rung
    failed, so the caller can route to the Pillow fallback.
    """
    from PIL import Image

    from app.gif import save_gif

    pending: list[Path] = []
    best_tmp: Path | None = None
    best_size: int | None = None
    try:
        for step in steps:
            out_tmp = _scratch_tmp(dest, ".cmp.tmp")
            pending.append(out_tmp)
            src = dest
            scaled_mark = ""
            scratch: Path | None = None
            try:
                if step.scale is not None:
                    with Image.open(dest) as im:
                        width, height = im.size
                    cap = float(step.scale)
                    longest = max(int(width), int(height))
                    if cap > 0 and longest > cap:
                        ratio = cap / longest
                        new_size = (max(1, int(width * ratio)), max(1, int(height * ratio)))
                        frames, fps = _read_frames(dest)
                        small = [frame.resize(new_size, Image.BICUBIC) for frame in frames]
                        # Pillow infers format from the suffix: the input copy
                        # must end in .gif (outputs keep .cmp.tmp; gifsicle
                        # takes -o explicitly and ignores the suffix).
                        scratch = _scratch_tmp(dest, ".gif")
                        pending.append(scratch)
                        # Pillow copy of the input (never mutates the caller file).
                        save_gif(small, scratch, fps=fps)
                        src = scratch
                        scaled_mark = f", downscaled to {new_size[0]}x{new_size[1]}"
                ok = run_gifsicle(src, out_tmp, list(step.flags), _RUN_TIMEOUT_S)
            except Exception:  # noqa: BLE001 - timeouts route to fallback (defensive: runner never raises)
                ok = False
            if not ok:
                continue
            try:
                size = out_tmp.stat().st_size
            except OSError:
                continue
            if best_size is None or size < best_size:
                best_tmp, best_size = out_tmp, size
            if target_bytes is None or size <= target_bytes:
                os.replace(out_tmp, dest)
                pending.remove(out_tmp)
                if best_tmp is out_tmp:
                    best_tmp = None
                notify.append(f"GIF compressed {_mb_str(orig_size)}→{_mb_str(size)}MB ({preset}{scaled_mark})")
                return dest
        if best_tmp is not None and best_size is not None:
            os.replace(best_tmp, dest)
            pending.remove(best_tmp)
            notify.append(f"GIF target {target_mb}MB missed, shipping smallest {_mb_str(best_size)}MB")
            return dest
        return None
    finally:
        for tmp in pending:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001 - best-effort cleanup
                pass


def _fallback_ship(dest: Path, preset: str, orig_size: int, target_mb: int | None,
                   target_bytes: int | None, notify: list[str]) -> Path:
    """Pillow fallback route: recompress in place, then report size vs target."""
    frames, fps = _read_frames(dest)
    # Pillow infers GIF from the suffix, so the staged copy must end in
    # .gif; published onto dest only on success (same pattern as run_gifsicle).
    tmp = _scratch_tmp(dest, ".gif")
    try:
        fallback_compress(frames, tmp, preset, fps)
        os.replace(tmp, dest)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:  # noqa: BLE001 - best-effort cleanup
            pass
        raise
    notify.append(_FALLBACK_NOTE)
    try:
        new_size = dest.stat().st_size
    except OSError:
        new_size = orig_size
    if target_bytes is not None and new_size > target_bytes:
        notify.append(f"GIF target {target_mb}MB missed, shipping smallest {_mb_str(new_size)}MB")
    else:
        notify.append(f"GIF compressed {_mb_str(orig_size)}→{_mb_str(new_size)}MB ({preset})")
    return dest


def compress_gif(path: str | Path, preset: str, target_mb: int | None, notify: list[str]) -> Path:
    """Compress the GIF at ``path`` in place, reporting each step to ``notify``.

    ``off`` returns the input untouched (no notes). Otherwise each ladder
    rung runs gifsicle on a same-dir temp file and the first rung under
    ``target_mb`` (or the single best-effort rung when it is None) is
    moved onto ``path``. A missing binary, timeout, or non-zero exit on
    every rung routes to the Pillow fallback plus a note; a target no rung
    reaches ships the smallest attempt plus a miss note. Never raises:
    any unexpected failure ships the original with a skip note.
    """
    dest = Path(path)
    name = str(preset if preset is not None else "off")
    if name == "off":
        return dest
    if name not in GIF_COMPRESS_MODES:
        name = "balanced"
    try:
        try:
            orig_size = dest.stat().st_size
        except OSError:
            try:
                notify.append("GIF compression skipped, shipping original")
            except Exception:  # noqa: BLE001 - notify is best effort
                pass
            return dest
        target_bytes = _target_bytes(target_mb)
        steps = ladder_steps(name, target_mb)
        if gifsicle_exe() is not None and steps:
            shipped = _run_ladder(dest, name, steps, orig_size, target_mb, target_bytes, notify)
            if shipped is not None:
                return shipped
        return _fallback_ship(dest, name, orig_size, target_mb, target_bytes, notify)
    except Exception:  # noqa: BLE001 - compress_gif never raises (TimeoutExpired lands here too)
        try:
            notify.append("GIF compression skipped, shipping original")
        except Exception:  # noqa: BLE001 - notify is best effort
            pass
        return dest
