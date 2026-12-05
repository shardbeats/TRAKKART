"""Runtime dependency lock guard (hardening W1 Task 2).

`requirements.txt` only carries floors; these tests pin the installed runtime
set and fail loudly when a dev venv drifts from `requirements.lock.txt`.
"""

import importlib.metadata as md
import pathlib

RUNTIME = ("PySide6", "Pillow", "numpy", "numba", "llvmlite", "imageio", "imageio-ffmpeg")

LOCK_PATH = pathlib.Path(__file__).resolve().parent.parent / "requirements.lock.txt"


def _lock() -> dict[str, str]:
    text = LOCK_PATH.read_text(encoding="utf-8")
    out = {}
    for line in text.splitlines():
        if "==" in line and not line.lstrip().startswith("#"):
            k, v = line.split("==", 1)
            out[k.strip()] = v.strip()
    return out


def test_lock_covers_runtime_set():
    lock = _lock()
    missing = [p for p in RUNTIME if p not in lock]
    assert not missing, f"lock missing: {missing}"


def test_runtime_versions_match_lock():
    lock = _lock()
    drift = {}
    for pkg in RUNTIME:
        try:
            installed = md.version(pkg)
        except md.PackageNotFoundError:
            installed = "not installed"
        if installed != lock[pkg]:
            drift[pkg] = (installed, lock[pkg])
    assert not drift, (
        f"version drift (installed, locked): {drift}; "
        "update requirements.lock.txt deliberately"
    )
