# AGENTS.md — TRAKKART rules index

Always-present rules for anyone (human or agent) working on TRAKKART.
Read this first, then follow the linked file for the topic at hand.
This file is an index: the linked docs own the detail — do not duplicate
them here.

## What TRAKKART is

Offline, CPU-local cover-art studio for Windows (PySide6 desktop app,
GPL-3.0-only). No server, no accounts, no telemetry/phone-home, no
microservices. See `PRODUCT.md` for product context and `DESIGN.md`
for the visual system.

## Non-negotiables

- **Offline by design.** Nothing may require network at runtime except
  the user-initiated image-URL download (`app/services/image_io.py`).
  No analytics, no update checks, no hosted backend.
- **No new pip dependencies** unless the task explicitly asks for one.
  Runtime deps are pinned in `requirements.lock.txt` (exact versions);
  `requirements.txt` holds floors only. Current runtime: PySide6,
  Pillow, numpy, numba, llvmlite, imageio, imageio-ffmpeg.
- **Python floor is 3.11** (`pyproject.toml` `requires-python >=3.11`);
  reference dev venv is 3.14. The lock must install on both.
- **`tests/reference_hashes.json` is byte-identical by default.** Never
  re-bless (`BLESS=1`) without reviewing the diff and a human decision.
  See `docs/QA.md` section "Reference hashes".
- **No schema/preset-key renames** unless tasked. New preset fields are
  additive only; old presets must keep loading with identical bytes.
- **Version source of truth:** `app/__init__.py` (`__version__`). Bump
  procedure in `docs/MAINTENANCE.md`.
- **Code and docstrings in English.** Plans/commits may be in Spanish.
- **Secrets never land in the repo.** Scan diffs before committing
  (keys, tokens, passwords, private keys).

## Topic rules

| Topic | File |
|---|---|
| Layers, composition root, DI-lite | `docs/ARCHITECTURE.md` |
| Where things live, naming, prohibitions | `docs/STRUCTURE.md` |
| Per-commit test subset by area | `docs/TEST_MAP.md` |
| dev / test / CI / prod environments | `docs/ENVIRONMENTS.md` |
| Security audits (per feature, ASVS-lite) | `docs/SECURITY.md` |
| Test gate, seams, reference hashes | `docs/QA.md` |
| Coverage policy (fail_under 80) | `docs/QUALITY_METRICS.md` |
| Versioning, deps, release builds | `docs/MAINTENANCE.md` |
| User manuals (ES/EN) | `MANUAL.md`, `MANUAL_EN.md` |
| Roadmap | `docs/ROADMAP.md` |
| Third-party licence notices | `THIRD-PARTY-NOTICES.md`, `LICENSING.md` |
| Design specs & plans (dated) | `docs/superpowers/specs/`, `docs/superpowers/plans/` |

## Quality gate (per commit)

```
pytest tests -m "not slow" -n 4
flake8 app tests --max-line-length=120
```

Qt runs offscreen in tests (`QT_QPA_PLATFORM=offscreen`, set by
`tests/conftest.py`). `-n auto` can OOM on the dev machine (Qt xdist
workers); `-n 4` is the proven-green local config.

`scripts/gate.py` resolves the affected subset from the diff
(`docs/TEST_MAP.md`); `scripts/check_secrets.py` and
`scripts/check_release.py` are pre-commit/pre-release guards.

## Working agreements

- Fix work happens on `main` in the primary checkout unless a task
  says otherwise; worktrees own their branches — never delete
  host-owned branches/worktrees.
- No push/tag/publish without explicit authorization.
- Never sweep owner-owned untracked files (`.impeccable/`, `DESIGN.md`,
  `PRODUCT.md`, `docs/INK_REFERENCE_BRIEF.md`) into a commit unless
  the task says so.
