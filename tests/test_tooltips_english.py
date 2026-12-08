"""EN-only user copy pin (cleanup Task 7).

Tooltips across `app/ui` are already English (190 literals scanned, zero
accented chars); this test pins that plus the three known Spanish sites:
`motors_dialog.py:31` (user-facing ValueError) and `qt_image.py:82,89`
(docstrings named in the plan). Code comments stay Spanish-free by rule
(`window_assembly.py:507` is a comment, untouched by design).
"""

from __future__ import annotations

import ast
from pathlib import Path

UI_ROOT = Path(__file__).resolve().parent.parent / "app" / "ui"
TOUCHED = ["window_assembly.py", "motors_dialog.py", "qt_image.py"]
ACCENTS = set("ñ¿¡áéíóúüÑÁÉÍÓÚÜ")


def _strings_from(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: list[str] = [ast.get_docstring(tree) or ""]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.append(ast.get_docstring(node) or "")
        if (isinstance(node, ast.Call)
                and isinstance(getattr(node, "func", None), ast.Attribute)
                and node.func.attr == "setToolTip"):
            for arg in node.args[:1]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    out.append(arg.value)
        if isinstance(node, ast.Raise) and getattr(node, "exc", None) is not None:
            for arg in getattr(node.exc, "args", []):
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    out.append(arg.value)
    return out


def test_touched_files_have_no_accented_copy():
    bad = [(f, s) for f in TOUCHED
           for s in _strings_from(UI_ROOT / f) if set(s) & ACCENTS]
    assert bad == []


def test_all_ui_tooltips_have_no_accents():
    bad = []
    for path in sorted(UI_ROOT.rglob("*.py")):
        for s in _strings_from(path):
            if set(s) & ACCENTS:
                bad.append((str(path), s[:80]))
    assert bad == []


def test_motors_dialog_error_is_english():
    src = (UI_ROOT / "motors_dialog.py").read_text(encoding="utf-8")
    assert "No image: open an image before browsing the motors." in src
    assert "Sin imagen" not in src


def test_qt_image_docstrings_are_english():
    src = (UI_ROOT / "qt_image.py").read_text(encoding="utf-8")
    assert "Content key: (size, mode, 256 sampled px)." in src
    assert "1-entry cache: same content -> same object" in src
    assert "Clave por contenido" not in src
    assert "El objeto devuelto" not in src
