"""Build the portable TRAKKART (one-dir inside a ZIP).

One-dir starts instantly: nothing is extracted on launch. The portable is
shipped as a ZIP the user unzips once:

    dist\\TRAKKART-portable-<version>.zip
        TRAKKART\\
            TRAKKART.exe
            _internal\\   (Qt, numba, imageio-ffmpeg, ...)
            MANUAL.md / LICENSE / NOTICE.md / THIRD-PARTY-NOTICES.md

Usage (from the project root):
    python build_portable.py [--skip-tests] [--full-tests] [--console]

Test gate (same as the old build_exe.py):
  default       fast gate: pytest -q -n auto -m "not slow"
  --full-tests  full serial suite (final release)
  --skip-tests  skip gate (only if HEAD already validated green)

The old `build_exe.py` produced a one-file exe that re-extracted the whole
payload to %TMP% on EVERY launch; it was removed on purpose.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE_DIR = ROOT / "dist" / "portable" / "TRAKKART"
DOCS = ("MANUAL.md", "LICENSE", "LICENSING.md", "TRADEMARK.md", "NOTICE.md", "THIRD-PARTY-NOTICES.md",
        "icon.ico", "icon.png")


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(ROOT))


def strip_software_gl(exe_dir: Path) -> list[Path]:
    """Remove Qt's software GL rasterizer (opengl32sw.dll, ~20 MB).

    Safe by code: the GPU preview (app/gpu.py) falls back to CPU on
    any GL-context failure, and Qt widgets use the raster platform.
    Returns the removed paths (usually zero or one).
    """
    removed = []
    for p in sorted(exe_dir.rglob("opengl32sw.dll")):
        p.unlink()
        removed.append(p)
        print(f"[TRAKKART] stripped software GL: {p.relative_to(exe_dir)}")
    return removed


def app_version() -> str:
    sys.path.insert(0, str(ROOT))
    from app import __version__

    return str(__version__)


def write_version_info(version: str, exe_name: str = "TRAKKART.exe") -> Path:
    """VSVersionInfo so Explorer shows Product/File version (no more 0.0.0.0)."""
    nums = (version.split("-")[0].split(".") + ["0", "0", "0"])[:4]
    major, minor, patch, build = (int(n) if str(n).isdigit() else 0 for n in nums)
    out = ROOT / "build" / "version_info.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(filevers=(%d, %d, %d, %d), prodvers=(%d, %d, %d, %d),\n"
        "    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
        "  kids=[StringFileInfo([StringTable('040904B0', [\n"
        "    StringStruct('CompanyName', 'ShardBeats'),\n"
        "    StringStruct('FileDescription', 'TRAKKART - offline cover art studio'),\n"
        "    StringStruct('FileVersion', '%s'),\n"
        "    StringStruct('InternalName', '%s'),\n"
        "    StringStruct('LegalCopyright', 'GPL-3.0-only (app); bundled FFmpeg is GPLv3; bundled gifsicle is GPL-2.0'),\n"
        "    StringStruct('OriginalFilename', '%s'),\n"
        "    StringStruct('ProductName', 'TRAKKART'),\n"
        "    StringStruct('ProductVersion', '%s')])]),\n"
        "  VarFileInfo([VarStruct('Translation', [1033, 1200])])]\n"
        ")\n" % (major, minor, patch, build, major, minor, patch, build, version,
                 exe_name.rsplit(".", 1)[0], exe_name, version),
        encoding="utf-8",
    )
    return out


def ffmpeg_build_info(py: str) -> str:
    """Release record for the bundled GPLv3 FFmpeg (version + hash + sources).

    GPLv3 compliance needs the exact binary identified and its source
    reachable; never hand-edit the generated file.
    """
    exe = subprocess.check_output(
        [py, "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        text=True,
    ).strip().splitlines()[-1]
    version = subprocess.check_output(
        [exe, "-version"], text=True, stderr=subprocess.STDOUT,
    )
    digest = hashlib.sha256()
    with open(exe, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return (
        "FFmpeg build shipped with this TRAKKART release\n"
        "================================================\n\n"
        f"Executable: {Path(exe).name}\n"
        f"SHA-256: {digest.hexdigest()}\n\n"
        f"{version}\n"
        "License: GPLv3 (see licenses/GPL-3.0.txt).\n\n"
        "Corresponding source\n"
        "--------------------\n"
        "FFmpeg (match the version printed above):\n"
        "  https://ffmpeg.org/releases/\n"
        "Build provider files (pinned by imageio-ffmpeg):\n"
        "  https://github.com/imageio/imageio-ffmpeg/blob/main/tools/ffmpeg-sources.json\n"
        "GPL libraries linked in this build:\n"
        "  x264: https://code.videolan.org/videolan/x264\n"
        "  x265: https://bitbucket.org/multicoreware/x265_git\n\n"
        "Written offer: the corresponding source for this GPLv3 binary is\n"
        "available on request through https://github.com/shardbeats/TRAKKART\n"
        "for at least three years from the release date.\n"
    )


def write_ffmpeg_info(py: str) -> None:
    """Best-effort: write FFMPEG-BUILD-INFO.txt next to the built exe."""
    try:
        info = ffmpeg_build_info(py)
        (EXE_DIR / "FFMPEG-BUILD-INFO.txt").write_text(info, encoding="utf-8")
        print("[TRAKKART] wrote FFMPEG-BUILD-INFO.txt")
    except Exception as e:  # noqa: BLE001
        print(f"[TRAKKART] WARNING: FFMPEG-BUILD-INFO.txt not written: {e}")


def gifsicle_build_info() -> str:
    """Release record for the bundled GPL-2.0 gifsicle (version + hash + sources).

    GPL-2.0 compliance needs the exact binary identified and its source
    reachable; never hand-edit the generated file.
    """
    exe = ROOT / "third_party" / "gifsicle" / "gifsicle.exe"
    version = subprocess.check_output(
        [str(exe), "--version"], text=True, stderr=subprocess.STDOUT,
        timeout=60,
    )
    digest = hashlib.sha256()
    with open(exe, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return (
        "gifsicle build shipped with this TRAKKART release\n"
        "==================================================\n\n"
        f"Executable: {exe.name}\n"
        f"SHA-256: {digest.hexdigest()}\n\n"
        f"{version}\n"
        "License: GPL-2.0-only, separate process (see licenses/GPL-2.0.txt).\n\n"
        "Corresponding source\n"
        "--------------------\n"
        "gifsicle upstream (match the version printed above):\n"
        "  http://www.lcdf.org/gifsicle/ (Eddie Kohler)\n"
        "Windows port archive pinned by third_party/gifsicle/BUILD-INFO.txt:\n"
        "  https://eternallybored.org/misc/gifsicle/releases/\n\n"
        "Written offer: the corresponding source for this GPL-2.0 binary is\n"
        "available on request through https://github.com/shardbeats/TRAKKART\n"
        "for at least three years from the release date.\n"
    )


def write_gifsicle_info() -> None:
    """Best-effort: write GIFSICLE-BUILD-INFO.txt next to the built exe."""
    try:
        info = gifsicle_build_info()
        (EXE_DIR / "GIFSICLE-BUILD-INFO.txt").write_text(info, encoding="utf-8")
        print("[TRAKKART] wrote GIFSICLE-BUILD-INFO.txt")
    except Exception as e:  # noqa: BLE001
        print(f"[TRAKKART] WARNING: GIFSICLE-BUILD-INFO.txt not written: {e}")


def maybe_sign(exe: Path) -> None:
    """Sign with signtool if TRAKKART_PFX is set; warn (don't fail) otherwise."""
    pfx = os.environ.get("TRAKKART_PFX", "").strip()
    if not pfx:
        print("[TRAKKART] unsigned build (set TRAKKART_PFX to sign, see installer/SIGNING.md).")
        return
    pwd = os.environ.get("TRAKKART_PFX_PASSWORD", "")
    ts = os.environ.get("TRAKKART_TIMESTAMP_URL", "http://timestamp.digicert.com").strip()
    cmd = ["signtool", "sign", "/fd", "SHA256", "/f", pfx, "/tr", ts, "/td", "SHA256"]
    if pwd:
        cmd += ["/p", pwd]
    cmd.append(str(exe))
    try:
        run(cmd)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"[TRAKKART] WARNING: signing failed ({e}). Ship unsigned or fix signtool/PFX.")


def _has_xdist(py: str) -> bool:
    try:
        r = subprocess.run([py, "-c", "import xdist"],
                           capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def parse_lock(path: Path) -> dict[str, str]:
    """`{package: version}` from a `name==version` requirements lock."""
    out: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "==" not in line:
            continue
        name, version = line.split("==", 1)
        out[name.strip()] = version.strip()
    return out


def lock_drift(lock: dict[str, str]) -> dict[str, tuple[str, str]]:
    """{package: (installed, locked)} for every package off the lock."""
    import importlib.metadata as md

    drift: dict[str, tuple[str, str]] = {}
    for name, want in lock.items():
        try:
            got = md.version(name)
        except Exception:  # noqa: BLE001 - missing metadata is drift too
            got = "not installed"
        if got != want:
            drift[name] = (got, want)
    return drift


def main() -> int:
    ap = argparse.ArgumentParser()
    gate = ap.add_mutually_exclusive_group()
    gate.add_argument("--skip-tests", action="store_true",
                      help="skip test gate (only if this HEAD already validated green)")
    gate.add_argument("--full-tests", action="store_true",
                      help="full serial suite gate for final release (slow, 30-60+ min)")
    ap.add_argument("--console", action="store_true")
    args = ap.parse_args()

    py = sys.executable
    lock_path = ROOT / "requirements.lock.txt"
    if lock_path.is_file():
        # Install + verify the reference set BEFORE the gate, so the tests
        # validate exactly the versions this build will ship.
        run([py, "-m", "pip", "install", "-r", str(lock_path)])
        drift = lock_drift(parse_lock(lock_path))
        if drift:
            print("[TRAKKART] ERROR: installed runtime drifted from "
                  "requirements.lock.txt:")
            for name, (got, want) in sorted(drift.items()):
                print(f"  {name}: installed {got}, locked {want}")
            return 2
        print(f"[TRAKKART] runtime matches {lock_path.name}")
    else:
        print(f"[TRAKKART] WARNING: {lock_path.name} missing; installing "
              "requirements.txt (unlocked).")
        run([py, "-m", "pip", "install", "-r", "requirements.txt"])

    if args.full_tests:
        run([py, "-m", "pytest", "tests", "-q"])
    elif not args.skip_tests:
        cmd = [py, "-m", "pytest", "tests", "-q", "-m", "not slow"]
        if _has_xdist(py):
            cmd += ["-n", "auto"]
        else:
            print("[TRAKKART] pytest-xdist missing: fast gate runs serial "
                  "(pip install -r requirements-dev.txt for parallel).")
        run(cmd)
    else:
        print("[TRAKKART] test gate skipped (--skip-tests). "
              "Only safe if this HEAD already passed the suite.")

    run([py, "-m", "pip", "install", "pyinstaller"])

    version = app_version()
    print(f"[TRAKKART] portable version: {version}")
    if EXE_DIR.exists():
        shutil.rmtree(EXE_DIR, ignore_errors=True)

    cmd = [
        py, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir",
        "--name", "TRAKKART",
        "--distpath", "dist/portable",
        "--workpath", "build/portable",
        "--specpath", "build/portable",
        *(["--console"] if args.console else ["--windowed"]),
        # PyAV (~64 MB) is ambient in the build venv but not in the lock
        # and never imported by the app; imageio's pyav plugin is optional
        # at runtime. Exclude it so the bundle depends only on the lock.
        "--exclude-module", "av",
        # imageio reads its version via importlib.metadata at import time.
        "--copy-metadata", "imageio",
        "--copy-metadata", "imageio-ffmpeg",
        "--copy-metadata", "numpy",
        "--copy-metadata", "Pillow",
        "--copy-metadata", "PySide6",
        "--copy-metadata", "numba",
        "--copy-metadata", "llvmlite",
        "--version-file", str(write_version_info(version, "TRAKKART.exe")),
        "main.py",
    ]
    # Bundled at runtime via app.paths.bundle_path (frozen _MEIPASS / dev root).
    for name in ("MANUAL.md", "LICENSE", "NOTICE.md", "THIRD-PARTY-NOTICES.md",
                 "icon.png", "icon.ico", "app/ui/theme.qss",
                 "app/fonts/JetBrainsMono-Regular.ttf", "app/fonts/OFL.txt"):
        p = ROOT / name
        if p.exists():
            cmd[cmd.index("main.py"):cmd.index("main.py")] = [
                "--add-data", f"{p}{os.pathsep}."]
    for name in ("GPL-3.0.txt", "LGPL-3.0.txt", "GPL-2.0.txt"):
        p = ROOT / "licenses" / name
        if p.exists():
            cmd[cmd.index("main.py"):cmd.index("main.py")] = [
                "--add-data", f"{p}{os.pathsep}licenses"]
    gif_exe = ROOT / "third_party" / "gifsicle" / "gifsicle.exe"
    if gif_exe.exists():
        cmd[cmd.index("main.py"):cmd.index("main.py")] = [
            "--add-data", f"{gif_exe}{os.pathsep}third_party/gifsicle"]
    icon = ROOT / "icon.ico"
    if icon.exists():
        cmd[cmd.index("main.py"):cmd.index("main.py")] = ["--icon", str(icon)]

    run(cmd)

    exe = EXE_DIR / "TRAKKART.exe"
    if not exe.is_file():
        print(f"ERROR: {exe} was not created.")
        return 1
    strip_software_gl(EXE_DIR)
    maybe_sign(exe)

    for name in DOCS:
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, EXE_DIR / name)
    lic_dir = ROOT / "licenses"
    if lic_dir.is_dir():
        shutil.copytree(lic_dir, EXE_DIR / "licenses", dirs_exist_ok=True)
    gif_dir = ROOT / "third_party" / "gifsicle"
    if gif_dir.is_dir():
        shutil.copytree(gif_dir, EXE_DIR / "third_party" / "gifsicle", dirs_exist_ok=True)
    write_ffmpeg_info(py)
    write_gifsicle_info()

    out = ROOT / "dist" / f"TRAKKART-portable-{version}.zip"
    if out.exists():
        out.unlink()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(EXE_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, Path("TRAKKART") / p.relative_to(EXE_DIR))

    print(f"OK: {out} ({out.stat().st_size / 1e6:.1f} MB)")
    print("Unzip once, then run TRAKKART\\TRAKKART.exe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
