# Recovery runbook — CI / test / data failures

Rule zero: never weaken a test to get green, and never touch
`tests/reference_hashes.json` without the bless protocol below.

## 1. Red CI on push/PR

1. Open the failed job's JUnit artifact (`.ci-results/junit-*.xml`,
   uploaded by `fast`/`full`/`perf` jobs) — it names the exact test.
2. Reproduce locally with the subset gate, not the full suite:
   `python scripts/gate.py --files <changed files>` (add `--list` to
   see which area a file maps to). Local full `pytest tests` may hang
   near 96% on this machine; subset runs are the accepted evidence.
3. If the failure is a real regression: fix forward with a test that
   fails first (RED → GREEN). If the commit itself is the problem and
   already pushed: `git revert <sha>` — never force-push `main`.
4. Env-only failures (missing DLLs, numba cache, stale venv): clear
   `NUMBA_CACHE_DIR` / `.numba_cache`, reinstall from
   `requirements.lock.txt` + `requirements-dev.txt` into a clean venv,
   re-run. The repo `.venv` drifting from the lock is a known cause.

## 2. Reference hashes changed

`scripts/gate.py` exits 2 when `tests/reference_hashes.json` is in the
diff without `--allow-hash-bless`. That guard is intentional.

- Output change unintentional → restore the file
  (`git checkout -- tests/reference_hashes.json`) and find the cause;
  do not bless.
- Output change intended and audited (diff shows only the expected
  entries) → re-run the gate with `--allow-hash-bless` and say so in
  the commit message.
- Known false positive: on `push` events the CI gate job diffs
  `before..after`, so updating a stale branch with `main` produces a
  merge commit whose diff spans all of `main`'s recent history —
  including an already-audited bless of this file. The guard then
  trips even though the PR diff (`base..head`, the `pull_request`
  run) is clean. Trust the PR-run gate; do not re-bless hashes that
  are already blessed on `main`.

## 3. Nightly `full` job hangs or fails intermittently

1. Check `--durations=25` output in the job log / JUnit artifact to
   find where it stalls.
2. Quarantine the single offending test: mark it `slow` (excluded from
   the per-push `fast` job, still run nightly) or
   `@pytest.mark.xfail(strict=False)` with a dated comment and a
   tracking note in `docs/QA.md`. A blanket skip of a whole file is
   not allowed.
3. Quarantine expires: re-run the quarantined test standalone on
   `workflow_dispatch`; remove the mark only with a green standalone
   run plus one green nightly.

## 4. Corrupt or stale user data (app misbehaves locally)

State lives in the data dir (`get_data_dir()`), never in the repo.
The factory-reset procedure = delete/rename that folder; presets/palettes re-seed
from the bundled copies on next launch. Repo files (`presets/`,
`palettes/`) are the pristine source — restore damaged copies with
`git checkout -- presets palettes`.

## 5. Bad release (published build is broken)

Releases are manual and gated: `scripts/check_release.py` must pass
(version in CHANGELOG, tag state sane) before any build.
If a published release is bad: mark it draft/prerelease on GitHub,
`git revert` the offending commits on `main`, bump patch, rebuild.
Never move an existing `vX.Y.Z` tag silently — cut a new patch version.

## 6. Perf budget failures

`perf` job red means preview interaction regressed toward
seconds-scale waits. First check runner noise by re-running the job
once; if reproducible, bisect with `git bisect` over
`tests/test_perf_budgets.py` and fix forward. Raising a budget in
`tests/test_perf_budgets.py` requires measured justification in the
commit message (before/after medians), not just a bigger number.
