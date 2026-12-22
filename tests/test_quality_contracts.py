"""Meta-contracts for the quality pipeline itself (plan 2026-12-22).

If someone deletes the perf job, the failure artifacts, or the recovery
runbook from CI/docs, these tests fail in the normal suite instead of
the degradation going unnoticed. They assert on repository files, not
on mocks.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pytest_registers_perf_marker():
    ini = (ROOT / "pytest.ini").read_text(encoding="utf-8")
    assert "perf:" in ini, "pytest.ini must register the perf marker"


def test_ci_has_all_jobs_with_timeouts_and_artifacts():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for job in ("fast:", "lint:", "gate:", "full:", "perf:"):
        assert job in ci, f"CI job {job} missing"
    assert "timeout-minutes:" in ci, "every CI job needs a timeout"
    assert "upload-artifact" in ci, "CI failures must upload artifacts"
    assert "junitxml" in ci, "CI must emit JUnit reports for triage"
    assert "concurrency:" in ci, "CI must cancel superseded runs"


def test_recovery_runbook_covers_core_scenarios():
    runbook = (ROOT / "docs" / "RECOVERY.md").read_text(encoding="utf-8")
    for needle in ("git revert", "--allow-hash-bless", "numba",
                   "factory-reset", "quarantine"):
        assert needle in runbook, f"RECOVERY.md missing scenario: {needle}"
