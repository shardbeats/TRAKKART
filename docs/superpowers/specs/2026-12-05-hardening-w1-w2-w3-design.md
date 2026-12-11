# Hardening W1–W3 spec (post-advisor triage, dic-2026)

Scope chosen from the Claude advisory after verifying every claim against the
code. Refuted items (alias rework, nogil, numba cache, moderngl risk,
serpentine migration, metadata paths) are explicitly out of scope.

## W1 — build/runtime hardening (confirmed findings)

1. `ensure_faulthandler()` raises `RuntimeError: sys.stderr is None` under a
   `--windowed` build; `main.py` swallows it, so crash dumps are silently off.
   Fix: always pass an explicit file in the data dir (`faulthandler.log`).
2. ffmpeg may flash a console window from a GUI-subsystem parent:
   `imageio_ffmpeg` passes no `creationflags`. Fix: wrap ffmpeg invocations so
   `subprocess.Popen` receives `CREATE_NO_WINDOW` on Windows (scoped + locked).
3. Runtime deps are unpinned (`>=` only). Fix: exact `requirements.lock.txt` +
   a guard test that fails with a clear message when installed versions drift +
   one startup log line with the versions.
4. Export metadata must be proven free of absolute paths/user names (it looks
   clean today; pin it with a test).

## W2 — performance correctness (byte-neutral)

5. LIQUID sims recompute from step 0 every animation frame. Fix: continuation
   cache keyed by engine parameters + input fingerprint, advancing only
   forward, with a **bitwise equivalence test** (continue == from-zero).
6. Undo history is capped by count (20 full images), not bytes. Fix: dual cap
   (count + bytes), evicting oldest, keeping at least one.
7. Preview compensation scales `pixel_size` + `RADIUS_KEYS` only. Fix: audit
   every scale-sensitive parameter, scale what must scale, and pin the policy
   with a test so future params cannot silently diverge preview↔export.

## W3 — GIF palette exactness

8. `save_gif` always builds a 128-color MEDIANCUT palette even when the frames
   already contain ≤128 exact colors. Fix: exact-palette path when the union
   fits (no color loss), keep MEDIANCUT otherwise; add a local measurement tool
   (not a gate).

## Ruling: ICC

Not changed. The owner's earlier explicit decision was "opt-in, OFF by
default"; embedding is pixel-neutral but changing file metadata defaults is a
product decision. Recorded, not implemented.

## Constraints

Offline, no new deps; code EN, docs/commits ES; gate per task (not-slow -n auto,
fuzz 120/seed 7, flake8-120); no pixel/hash changes to existing renders.
