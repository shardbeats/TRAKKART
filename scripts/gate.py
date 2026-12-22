"""Deterministic per-commit test gate.

Selects the pytest subset for the areas touched by the working diff
(or by --files), runs each target, then flake8 over app/tests.
This module owns the executable area -> targets table; docs/TEST_MAP.md
is its human-readable summary (gate.py --list wins on disagreement).

Usage:
    python scripts/gate.py                  # areas from git status/diff
    python scripts/gate.py --files app/clip_session.py MANUAL.md
    python scripts/gate.py --list           # print the area -> targets table
    python scripts/gate.py --full           # whole not-slow suite (may hang)
    python scripts/gate.py --allow-hash-bless   # permit reference_hashes.json in diff
"""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys

HASH_FILE = "tests/reference_hashes.json"

# Ordered (area, path prefixes) rules. First match wins; keep ux/ui-generic
# after the specific ui-clips rule and the docs rule after features/tests.
RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("docs", (".md", "docs/", "README", "CHANGELOG", "MANUAL", "LICENSE",
              "AGENTS.md", "ROADMAP", "QA.md", "MAINTENANCE.md", "PRODUCT.md",
              "DESIGN.md", "LICENSING.md", "NOTICE", "TRADEMARK",
              "THIRD-PARTY", "CONTRIBUTING", "QUALITY_METRICS")),
    ("clip-ui", ("app/ui/clip", "app/ui/video", "app/ui/window_video.py")),
    ("clip", ("app/clip", "app/video_io.py")),
    ("gif", ("app/gif.py", "app/gif_compress.py", "app/anim/")),
    ("presets", ("app/preset", "app/presets.py")),
    ("pipeline", ("app/pipeline.py", "app/render_params.py")),
    ("liquid-gpu", ("app/liquid", "app/liquids.py", "app/accelerate.py", "app/gpu")),
    ("fx", ("app/fx", "app/dither.py", "app/color", "app/cmyk.py", "app/riso.py",
            "app/grade.py", "app/adjust.py", "app/glitch.py", "app/mosh.py")),
    ("services", ("app/services/", "app/headless.py", "app/cli.py", "app/mcp.py")),
    ("export", ("app/exporter.py", "app/export_writers.py", "app/export_prefs.py")),
    ("scripts", ("scripts/",)),
    ("tools", ("tools/",)),
    ("features", ("features/",)),
    ("ui", ("app/ui/",)),
)

VIDEO_K = ("video_spec or video_toggle or video_top or video_fps or video_on "
           "or video_done or video_start or video_worker")

# area -> pytest argv tokens (file, optionally "-k", expr)
TEST_TARGETS: dict[str, list[str]] = {
    "docs": [],
    "clip-ui": ["tests/test_ui_video.py", "-k", VIDEO_K],
    "clip": ["tests/test_clip.py", "tests/test_clip_session.py"],
    "gif": ["tests/test_gif.py", "tests/test_gif_compress.py"],
    "presets": ["tests/test_presets.py", "tests/test_pipeline.py",
                "tests/test_reference_hashes.py", "tests/test_meta_map.py"],
    "pipeline": ["tests/test_pipeline.py", "tests/test_preview.py",
                 "tests/test_smoke_matrix.py"],
    "liquid-gpu": ["tests/test_liquid.py", "tests/test_gpu_parity.py",
                   "tests/test_numba_parity.py", "tests/test_ink_resize_kernel.py",
                   "tests/test_accelerate.py"],
    "fx": ["tests/test_fx.py", "tests/test_dither.py", "tests/test_color.py",
           "tests/test_pipeline.py", "tests/test_reference_hashes.py"],
    "services": ["tests/test_headless.py", "tests/test_interfaces.py"],
    "export": ["tests/test_export.py", "tests/test_export_sizes.py",
               "tests/test_resolve_out.py"],
    "scripts": ["tests/test_repo_scripts.py"],
    "tools": ["tests/test_bench_smoke.py", "tests/test_pipeline.py",
              "tests/test_ui_a11y.py"],
    "features": ["tests/test_e2e.py"],
    "ui": ["tests/test_window.py", "tests/test_ui_basics.py", "tests/test_ux.py"],
    "core": ["tests/test_smoke_matrix.py", "tests/test_pipeline.py",
             "tests/test_reference_hashes.py"],
}


def _norm(path: str) -> str:
    p = path.replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def match_area(relpath: str) -> str:
    """Return the TEST_MAP area name for a repo-relative path."""
    p = _norm(relpath)
    if p.startswith("tests/test_") and p.endswith(".py"):
        return "self"
    if p == "tests/reference_hashes.json":
        return "hashes"
    for area, prefixes in RULES:
        if any(p == pref or p.startswith(pref) for pref in prefixes):
            return area
    return "core"


def collect_targets(paths):
    """Map changed paths to (pytest argv lists, warnings), deduped in order."""
    targets: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    warnings: list[str] = []
    for raw in paths:
        p = _norm(raw)
        if not p:
            continue
        area = match_area(p)
        if area == "self":
            argv = [p]
        elif area == "hashes":
            argv = ["tests/test_reference_hashes.py"]
        elif area == "core":
            msg = f"unknown area for {p}: using core fallback targets"
            if msg not in warnings:
                warnings.append(msg)
            argv = TEST_TARGETS["core"]
        else:
            argv = TEST_TARGETS.get(area, [])
        # Split multi-file targets into one invocation per file so a
        # hanging file never masks the rest, preserving -k pairs.
        invocations = _split_invocations(argv)
        for inv in invocations:
            key = tuple(inv)
            if inv and key not in seen:
                seen.add(key)
                targets.append(inv)
    return targets, warnings


def _split_invocations(tokens):
    """Split ['a.py', 'b.py', '-k', 'expr'] into [['a.py'], ['b.py'], ...]."""
    files: list[str] = []
    tail: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "-k" and i + 1 < len(tokens):
            tail = [tok, tokens[i + 1]]
            break
        files.append(tok)
        i += 1
    return [[f, *tail] for f in files]


def parse_porcelain(text: str) -> list[str]:
    """Extract destination paths from `git status --porcelain` output."""
    out: list[str] = []
    for line in text.splitlines():
        if len(line) < 4:
            continue
        rest = line[3:].strip()
        if " -> " in rest:
            rest = rest.split(" -> ")[-1].strip()
        if len(rest) >= 2 and rest[0] == '"' and rest[-1] == '"':
            rest = rest[1:-1]
        if rest:
            out.append(_norm(rest))
    return out


def hash_guard(paths, allow_bless: bool) -> bool:
    """True unless the reference hashes file is touched without blessing."""
    if allow_bless:
        return True
    return HASH_FILE not in {_norm(p) for p in paths}


def changed_paths() -> list[str]:
    paths: list[str] = []
    for cmd in (["git", "status", "--porcelain"],
                ["git", "diff", "--name-only", "HEAD"]):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if cmd[1] == "status":
            found = parse_porcelain(proc.stdout or "")
        else:
            found = [_norm(x) for x in (proc.stdout or "").splitlines() if x.strip()]
        for p in found:
            if p not in paths:
                paths.append(p)
    return paths


def _run(argv, env) -> int:
    print("+ " + " ".join(shlex.quote(a) for a in argv), flush=True)
    proc = subprocess.run(argv, env=env)
    return int(proc.returncode)


def format_table() -> str:
    lines = ["area -> pytest targets"]
    for area in sorted(TEST_TARGETS):
        tokens = TEST_TARGETS[area]
        lines.append(f"{area}: {' '.join(tokens) if tokens else '(none)'}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic test gate.")
    parser.add_argument("--files", nargs="*", default=None,
                        help="paths to map (default: working diff)")
    parser.add_argument("--list", action="store_true", help="print the area table")
    parser.add_argument("--full", action="store_true",
                        help="run the whole not-slow suite (slow; may hang here)")
    parser.add_argument("--allow-hash-bless", action="store_true",
                        help="permit tests/reference_hashes.json in the diff")
    parser.add_argument("--no-flake", action="store_true", help="skip flake8")
    args = parser.parse_args(argv)

    if args.list:
        print(format_table())
        return 0

    paths = [_norm(p) for p in args.files] if args.files is not None else changed_paths()
    if not hash_guard(paths, args.allow_hash_bless):
        print(f"gate: {HASH_FILE} is in the diff; re-run with --allow-hash-bless "
              "after a human-reviewed BLESS, or revert the file.", file=sys.stderr)
        return 2

    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")

    if args.full:
        print("gate: --full runs pytest tests -m 'not slow' -n 4 "
              "(known to hang near 96% on this machine)")
        code = _run([sys.executable, "-m", "pytest", "tests", "-m", "not slow",
                     "-n", "4", "-q"], env)
        if code or args.no_flake:
            return code
        return _run([sys.executable, "-m", "flake8", "app", "tests",
                     "--max-line-length=120"], env)

    targets, warnings = collect_targets(paths)
    for w in warnings:
        print(f"gate: warning: {w}", file=sys.stderr)
    if targets:
        print(f"gate: {len(paths)} changed path(s) -> {len(targets)} pytest invocation(s)")
    else:
        print("gate: docs-only diff, no pytest targets")

    code = 0
    for argv in targets:
        rc = _run([sys.executable, "-m", "pytest", *argv, "-q"], env)
        if rc and not code:
            code = rc
    if not args.no_flake:
        rc = _run([sys.executable, "-m", "flake8", "app", "tests",
                   "--max-line-length=120"], env)
        if rc and not code:
            code = rc
    return code


if __name__ == "__main__":
    raise SystemExit(main())
