"""Scan added diff lines for accidental secrets (pre-commit guard).

Reads `git diff HEAD -U0`, looks only at added lines (not `+++` headers),
and reports line-numbered hits with a short label. Placeholder values
(<your-token>, example, changeme, demo, ...) are ignored so docs and
tests can talk about secrets without tripping the guard.

Usage: python scripts/check_secrets.py   (exit 1 on any hit)
"""
from __future__ import annotations

import re
import subprocess
import sys

PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
ASSIGN_RE = re.compile(
    r"(api[_-]?key|access[_-]?token|auth[_-]?token|secret|passwd|password|token)"
    r"\s*[:=]\s*(['\"])([^'\"]{4,})\2",
    re.IGNORECASE,
)
PLACEHOLDER_MARKERS = (
    "<", "example", "your-", "your_", "demo", "changeme",
    "placeholder", "redacted", "xxx", "todo", "fake",
)


def _is_placeholder(value: str) -> bool:
    low = value.strip().lower()
    return any(marker in low for marker in PLACEHOLDER_MARKERS)


def find_secret_lines(lines):
    """Return [(1-based line number, label)] for secret-looking lines."""
    hits = []
    for idx, line in enumerate(lines, start=1):
        if PRIVATE_KEY_RE.search(line):
            hits.append((idx, "private-key"))
            continue
        for m in ASSIGN_RE.finditer(line):
            if not _is_placeholder(m.group(3)):
                hits.append((idx, m.group(1).lower()))
                break
    return hits


def added_lines(diff_text: str):
    """Added (non-header) lines of a unified diff, in order."""
    out = []
    for line in diff_text.splitlines():
        if line.startswith("+++"):
            continue
        if line.startswith("+"):
            out.append(line[1:])
    return out


def main(argv=None) -> int:
    try:
        # The guard's own test fixtures hold fake secrets on purpose;
        # excluding that one file keeps the scan honest everywhere else.
        proc = subprocess.run(
            ["git", "diff", "HEAD", "-U0", "--no-color", "--", ".",
             ":!tests/test_repo_scripts.py"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"check_secrets: cannot run git diff ({exc})", file=sys.stderr)
        return 2
    lines = added_lines(proc.stdout or "")
    hits = find_secret_lines(lines)
    for lineno, label in hits:
        print(f"check_secrets: added line {lineno}: possible secret ({label})",
              file=sys.stderr)
    if hits:
        print("check_secrets: move secrets out of the repo and rotate anything "
              "that was ever committed.", file=sys.stderr)
        return 1
    print(f"check_secrets: clean ({len(lines)} added lines scanned)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
