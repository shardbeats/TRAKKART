# R4 Verificación Final Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cierre verificado de la re-arquitectura con docs al día y rama limpia.

**Architecture:** Puerta completa + revisión de interacciones R0-R3 + docs (MANUAL/QA/ROADMAP/CHANGELOG) + limpieza de scratch.

**Tech Stack:** Python, pytest, flake8.

**Spec:** `docs/superpowers/specs/2026-12-03-rearch-design.md`

## Global Constraints

- Offline, sin deps; commits en español; flake8 120.
- Export intacto; `main` en sync con `origin/main` al cerrar.
- `git add` explícito; no `.superpowers/`, no scratch.

## Review Focus

- Ningún import posicional roto restante — grep de verificación.
- `reference_hashes.json` sin re-bless salvo justificado — pinear.
- Docs describen la nueva arquitectura (quién es dueño de dims/export/UI) — revisar.
- Scratch fuera del repo borrado — verificar.
- Puerta final verde + push final — evidencia.

---

### Task 1: Puerta final + docs + cierre

**Files:**
- Modify: `ROADMAP.md`, `CHANGELOG.md`, `MANUAL.md`, `QA.md` (lo que aplique)
- Test: toda la suite.

- [ ] **Step 1: Grep de llamadas posicionales restantes + hashes sin cambios**

```bash
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
```

- [ ] **Step 2: Puerta completa + docs + commit + push final**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add ROADMAP.md CHANGELOG.md MANUAL.md QA.md docs/superpowers/plans/2026-12-03-rearch-r0-docsize.md docs/superpowers/plans/2026-12-03-rearch-r1-export.md docs/superpowers/plans/2026-12-03-rearch-r2-ui.md docs/superpowers/plans/2026-12-03-rearch-r3-preview.md docs/superpowers/plans/2026-12-03-rearch-r4-verify.md
git commit -m "docs(rearch): cierre verificado R0-R4"
git push origin main
```
