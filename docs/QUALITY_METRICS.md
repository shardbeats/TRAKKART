# QUALITY_METRICS — TRAKKART

Gates (TRAKK SUITE standard). All must be PASS for release.

| Gate | What it measures | Threshold | Where |
|---|---|---|---|
| `pass_rate` | % pytest tests passing | 100% | `tools/audit/quality_metrics.py` |
| `coverage` | branch coverage over `app/` | ≥80% | `.coveragerc` + `coverage json` |
| `gherkin` | passing `.feature` scenarios | 61/61 | `features/*.feature` via pytest-bdd |
| `export_smoke` | main image + thumb bundle generated | each PNG >500B | `app/exporter.py` + smoke in metrics |
| `no_leak` | no banned content or personal data | 0 hits | scan of `app/`, `features/`, `tests/` |

Report: `data/quality_report.json` (generated, do not commit).

Banned in `app/`: local user paths, emails, non-GPL license expressions.
Reason: keep the codebase GPL-3.0-only with no personal data (see `LICENSING.md` for earlier terms).
