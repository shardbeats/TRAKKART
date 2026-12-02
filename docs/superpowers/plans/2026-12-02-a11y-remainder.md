# A11y Remainder Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Todo botón solo-símbolo con `accessibleName` + tab order pineado en la fila del stepper, con test auditoría que lo mantiene.

**Architecture:** Test auditoría en `tests/test_ui_a11y.py` (falla primero listando culpables) + `setAccessibleName` espejo-de-tooltip en ~10 botones + `setTabOrder` prev→combo→next→motors en `panels/document.py`; HiDPI documentado como verificado (sin código).

**Tech Stack:** Python, PySide6 (a11y API, `setTabOrder`, `QTest`), pytest offscreen, flake8.

**Spec:** `docs/superpowers/specs/2026-12-02-a11y-remainder-design.md`

## Global Constraints

- Offline, sin deps nuevas; nada a `requirements.txt`.
- Commits en español; flake8 `--max-line-length=120` limpio antes de cada commit.
- Export intacto; sin cambios visuales (solo nombres + orden de foco).
- `git add` explícito; no `.superpowers/`, no scratch.
- Puerta por pieza: `pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov` con `$env:QT_QPA_PLATFORM='offscreen'` EXIT 0 + `tools/fuzz_presets.py --cases 120 --seed 7` ok + flake8 0 en trackeados; push al final de la pieza.

## Review Focus

- Ningún botón solo-símbolo sin nombre tras el cambio — el audit test lo demuestra recorriendo, no con lista fija.
- Los nombres son espejo del tooltip (no inventados) y no cambian con el estado (locks 🔓/🔒, texto del botón intacto).
- Tab: el test mueve foco real (no solo comprueba que `setTabOrder` se llamó).
- Cero cambios visuales: textos, layouts y budgets intactos (`test_panel_fits_viewport` sigue verde).

---

### Task 1: Audit test + nombres

**Files:**
- Modify: `app/ui/panels/studio.py`, `app/ui/panels/document.py`, `app/ui/panels/morph.py`, `app/ui/palette_dialog.py`, `app/ui/export_dialog.py`, `app/ui/window_assembly.py`
- Test: `tests/test_ui_a11y.py` (añadir `test_icon_buttons_have_accessible_names`)

**Interfaces:**
- Consumes: tooltips existentes (fuente de los nombres).
- Produces: botones nombrados; test auditoría verde.

- [ ] **Step 1: Write the failing test**

```python
def test_icon_buttons_have_accessible_names(window):
    from PySide6.QtWidgets import QPushButton
    bad = []
    for b in window.findChildren(QPushButton):
        text = (b.text() or "").strip()
        if text and (len(text) <= 2 and not text[0].isalnum()):
            if not b.accessibleName():
                bad.append(b.objectName() or text)
    assert bad == []
```

(El implementador confirma el predicado contra los ~10 culpables: debe fallar listándolos; botones con texto válido quedan fuera por diseño.)

- [ ] **Step 2: Run test to verify it fails** — FAIL (lista de culpables).

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_a11y.py -q -p no:cacheprovider --no-cov -k icon_buttons
```

- [ ] **Step 3: Añadir `setAccessibleName` espejo-del-tooltip** en cada culpable (FX up/down, morph up/down, pal gen/shuffle, 5 locks con nombre fijo, palette-dlg up/down/del, track-clear X, cancel X). No tocar textos ni layouts.

- [ ] **Step 4: Tests + flake8 + commit**

```bash
C:\venvs\dev\Scripts\python.exe -m pytest tests/test_ui_a11y.py tests/test_layout.py -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\flake8 --max-line-length=120 <ficheros tocados>
git add <solo los ficheros listados> tests/test_ui_a11y.py
git commit -m "feat(a11y): nombres en botones solo-simbolo + audit test"
```

### Task 2: Tab order + docs + puerta + push

**Files:**
- Modify: `app/ui/panels/document.py` (setTabOrder), `MANUAL.md`, `QA.md`, `ROADMAP.md`, `CHANGELOG.md`
- Test: `tests/test_ui_a11y.py` (añadir `test_method_row_tab_order`)

**Interfaces:**
- Consumes: `btn_method_prev`, `cmb_method`, `btn_method_next`, `btn_motors` (existen tras P6/P7).
- Produces: orden prev→combo→next→motors pineado.

- [ ] **Step 1: Test + setTabOrder**

```python
def test_method_row_tab_order(window):
    ...  # foco en prev; Tab → combo; Tab → next; Tab → motors (vía QTest.keyClick o focusNextPrevChild)
```

`setTabOrder` en `document.py` tras crear los 4 widgets (requiere `QWidget.setTabOrder` estático; orden prev→combo→next→motors).

- [ ] **Step 2: Docs** — MANUAL (línea a11y: nombres en botones-símbolo + tab pineado + HiDPI verificado); QA gate; ROADMAP done-note; CHANGELOG entrada.

- [ ] **Step 3: Puerta completa + push**

```bash
$env:QT_QPA_PLATFORM='offscreen'; C:\venvs\dev\Scripts\python.exe -m pytest tests -m 'not slow' -n auto -q -p no:cacheprovider --no-cov
C:\venvs\dev\Scripts\python.exe tools/fuzz_presets.py --cases 120 --seed 7
C:\venvs\dev\Scripts\flake8 --max-line-length=120 $(git ls-files 'app/*.py' 'tests/*.py' 'tools/*.py' | Select-Object)
git add app/ui/panels/document.py tests/test_ui_a11y.py MANUAL.md QA.md ROADMAP.md CHANGELOG.md docs/superpowers/plans/2026-12-02-a11y-remainder.md docs/superpowers/specs/2026-12-02-a11y-remainder-design.md
git commit -m "feat(a11y): tab order fila stepper + docs + puerta"
git push origin main
```

Si el gate falla por causa ajena: reintentar una vez, con el fallo exacto.
