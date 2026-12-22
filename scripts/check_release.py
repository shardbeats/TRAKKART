"""Mechanical release-readiness check (version sources only).

Asserts the version in app/__init__.py appears as a `[x.y.z]` heading in
CHANGELOG.md. Reports whether the git tag `v<version>` exists (informative:
a missing tag is fine before release day, an existing one is expected after).

Usage: python scripts/check_release.py   (exit 1 on version mismatch)
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_RE = re.compile(r"""__version__\s*[:=]\s*["']([^"']+)["']""")
HEADING_RE = re.compile(r"^##\s+\[([^\]]+)\]", re.MULTILINE)


def read_version(init_text: str):
    """First __version__ assignment in app/__init__.py text, or None."""
    m = VERSION_RE.search(init_text or "")
    return m.group(1) if m else None


def version_in_changelog(text: str, version: str) -> bool:
    """True when `## [<version>]` opens a CHANGELOG section."""
    if not version:
        return False
    return version in HEADING_RE.findall(text or "")


def _tag_exists(version: str) -> bool:
    try:
        proc = subprocess.run(
            ["git", "tag", "-l", f"v{version}"],
            capture_output=True, text=True, timeout=30, cwd=ROOT,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return f"v{version}" in (proc.stdout or "").split()


def main(argv=None) -> int:
    init_path = ROOT / "app" / "__init__.py"
    changelog_path = ROOT / "CHANGELOG.md"
    version = read_version(
        init_path.read_text(encoding="utf-8") if init_path.is_file() else "")
    if not version:
        print("check_release: no __version__ found in app/__init__.py",
              file=sys.stderr)
        return 1
    changelog = (changelog_path.read_text(encoding="utf-8")
                 if changelog_path.is_file() else "")
    if not version_in_changelog(changelog, version):
        print(f"check_release: [{version}] has no CHANGELOG.md section",
              file=sys.stderr)
        return 1
    tag = f"v{version}"
    state = "exists" if _tag_exists(version) else "missing (ok before release)"
    print(f"check_release: version {version} OK; tag {tag}: {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
