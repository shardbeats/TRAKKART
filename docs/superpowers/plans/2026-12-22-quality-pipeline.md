# Quality Pipeline: CI/CD, test layers, perf budgets — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Elevate TRAKKART from ad-hoc "vibe coding" to an auditable quality pipeline: background CI with failure artifacts, strict perf budgets, and meta-tests that keep the pipeline itself from silently rotting.

**Architecture:** TRAKKART is an offline PySide6 desktop app — there is no HTTP API or SQL database. The requested layers map as: frontend = Qt UI (`app/ui/`), API = services + CLI + MCP stdio (`app/services/`, `app/cli*.py`), business logic = deterministic engines (`app/pipeline.py`, `app/dither*`), database = filesystem persistence (preset/palette JSON, data dir, `tests/reference_hashes.json`). CI already existed (sharded fast, per-change gate, lint, nightly full); this plan closes its gaps instead of replacing it.

**Tech Stack:** GitHub Actions (`.github/workflows/ci.yml`), pytest + pytest-xdist + pytest-bdd + pytest-cov, flake8, `scripts/gate.py`, PowerShell/pwsh on `windows-latest`.

**Spec:** this plan IS the spec (user request 2026-12-22). One subsystem only, so one plan.

## Global Constraints

- Offline/CPU-default behavior byte-identical: no production code changes in this plan, only tests + CI config + docs.
- `tests/reference_hashes.json` untouched; gate guard (`--allow-hash-bless`, exit 2) stays.
- No new pip dependencies (pytest-cov already in `requirements-dev.txt`).
- Tests immutable: never weaken an existing test to force green. Evidence is runner output, pasted.
- Local full suite may hang near 96% on the dev machine: per-change evidence is the `scripts/gate.py` subset; CI `fast`/`full` jobs are the wide nets.
- Code/docstrings English; plan/commits Spanish (project convention).

## Audit baseline (what already existed — verified in repo)

| Capability | State before this plan |
|---|---|
| CI per push/PR | `fast` (3 shards, `-m "not slow"`, numba cache), `lint` (flake8), `gate` (changed-files subset) |
| CI nightly | `full` on cron + `workflow_dispatch`, slow tests included |
| Unit tests | 76 test files, ~1543 test functions (engines, presets, pipeline, clip, GPU parity, safety…) |
| Integration | `tests/test_pipeline.py` chains, `tests/test_interfaces.py` CLI, fuzz sweep in CI shard 0 |
| E2E | `tests/test_e2e.py` (marked `slow`): real offscreen UI journeys open→tweak→export; 24 `features/*.feature` BDD |
| Perf | ad-hoc timings only (`test_config.py` <5s loose assert); no budgets, no per-push perf job |
| Failure visibility | **none**: no JUnit, no artifacts, no job timeouts, no concurrency control |
| Coverage | pytest-cov installed but never run in CI; no baseline, no floor |

## Review Focus

- Perf budget flakiness on loaded CI runners → generous-but-strict medians (10–25× local), warm-up excluded, `TRAKKART_PERF_BUDGETS=off` escape hatch.
- YAML `concurrency` cancelling the nightly run → cancel only on push/PR events.
- Coverage in the nightly job masking real failures → coverage is report-only (artifact) until a baseline exists; no `--cov-fail-under` yet.
- Meta-tests asserting on CI text going stale → they assert presence of jobs/timeouts/artifacts, the minimum contract.
- Perf job duplicating slow `full` costs → perf job runs one file, no xdist, 15-minute timeout.

---

### Task 1: Perf budgets + registered marker

**Files:**
- Create: `tests/test_perf_budgets.py`
- Modify: `pytest.ini` (register `perf:` marker)
- Test: `tests/test_perf_budgets.py`

**Interfaces:**
- Consumes: `app.pipeline.render(img, **kwargs)`, `app.preset_store.list_presets/load_preset`
- Produces: `BUDGETS` dict (cheap bayer8 640px <0.50s, floyd 640px <0.50s, FX stack 640px <1.50s, 5-render slider drag 320px <1.00s, all-presets load <2.00s); median-of-3 after warm-up.

- [x] **Step 1:** Write failing contract first — `tests/test_quality_contracts.py::test_pytest_registers_perf_marker` (RED verified: marker missing).
- [x] **Step 2:** Write `tests/test_perf_budgets.py` with the five budgets above; run locally → all pass (local medians 0.001–0.057s).
- [x] **Step 3:** Register `perf:` in `pytest.ini`.
- [x] **Step 4:** Re-run → GREEN, no `PytestUnknownMarkWarning`.

### Task 2: Integration chain tests (module chaining, IO round-trip)

**Files:**
- Create: `tests/test_integration_chain.py`
- Test: `tests/test_integration_chain.py`

**Interfaces:**
- Consumes: `app.preset_store.list_presets/load_preset`, `app.pipeline.render_preset`, PIL save/reopen
- Produces: characterization that every bundled preset renders a small source, and one full chain (PNG on disk → preset render → PNG → reopen) is pixel-identical and deterministic across two renders.

- [x] **Step 1:** Write both tests (characterization of existing behavior; they pass immediately — that is the point: pinning, not new features).
- [x] **Step 2:** Run → GREEN.

### Task 3: CI hardening (job timeouts, artifacts, concurrency, perf job, coverage baseline)

**Files:**
- Modify: `.github/workflows/ci.yml`
- Test: `tests/test_quality_contracts.py::test_ci_has_all_jobs_with_timeouts_and_artifacts`

**Interfaces:**
- Produces: `concurrency` (cancel push/PR only), `timeout-minutes` per job (fast 45 / lint 15 / gate 30 / perf 15 / full 90), `--junitxml=.ci-results/…` + `upload-artifact` on failure for `fast`/`perf`, always-upload for `full`, new `perf` job (push/PR, `tests/test_perf_budgets.py`), `full` gains `--cov=app --cov-report=term-missing --cov-report=xml` (report-only).

- [x] **Step 1:** Contract test RED (no `perf:` job) — verified.
- [x] **Step 2:** Apply the five edits above.
- [x] **Step 3:** Re-run contract test → GREEN; validate YAML parses (`yaml.safe_load`, jobs = fast/lint/gate/perf/full).

### Task 4: Recovery runbook

**Files:**
- Create: `docs/RECOVERY.md`
- Test: `tests/test_quality_contracts.py::test_recovery_runbook_covers_core_scenarios`

**Interfaces:** covers red-CI triage (JUnit artifact → `scripts/gate.py` subset → fix-forward or `git revert`), hash-bless protocol (`--allow-hash-bless` only for audited intended diffs, else `git checkout`), numba/venv env resets, nightly hang quarantine (mark `slow`/`xfail` dated, never whole-file skip), data-dir factory-reset, release rollback via `scripts/check_release.py`, perf-budget bisect protocol.

- [x] **Step 1:** Contract test RED (file missing) — verified.
- [x] **Step 2:** Write `docs/RECOVERY.md` with all six scenarios.
- [x] **Step 3:** Re-run → GREEN.

### Task 5: Verification gate + commit

- [x] **Step 1:** Run the three new files together + `tests/test_repo_scripts.py` → 20 passed; flake8 clean; `python scripts/gate.py --files <all touched>` → green (incl. core fallback: smoke matrix, pipeline, reference hashes); `git diff` shows no `app/` code and no reference-hashes diff.
- [x] **Step 2:** Committed locally in Spanish. **Not pushed** — push awaits explicit user authorization (project rule); the unpublished v2.23.0 bump is untouched.

## Follow-ups (explicitly NOT in this plan)

- Set `--cov-fail-under` in the nightly `full` job once the first baseline artifact exists (ratchet, never lower).
- Promote the `perf` job to a required branch-protection check in GitHub settings (manual, repository settings UI).
- Add a Python 3.14 CI job (local dev venv is 3.14; CI is 3.11 via unified lock) — weekly/manual cadence to bound cost.
- Slim the nightly `full` job using `--durations=25` history (the top wall-clock offenders are the quarantine candidates).
- Add explicit `scripts/gate.py` areas for `pytest.ini` / `.github/workflows/ci.yml` → `tests/test_quality_contracts.py` (today they take the core fallback with a warning).
