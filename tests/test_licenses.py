"""Pines legales Qt/LGPL: oferta escrita + relink frozen + one-dir (P12 Task 1).

Solo docs + file-pins: la oferta escrita Qt es espejo de la de FFmpeg
(peticion via repo, >=3 anios) y la ruta frozen se verifico contra el
layout real (venv `PySide6/` + build one-dir `dist/portable/TRAKKART/`).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTICES = ROOT / "THIRD-PARTY-NOTICES.md"


def _notices():
    return NOTICES.read_text(encoding="utf-8")


def test_qt_written_offer():
    # Espejo FFmpeg: corresponding source Qt a peticion via repo, >=3 anios.
    text = _notices()
    assert "corresponding source" in text
    assert "Qt" in text
    low = text.lower()
    assert "at least three years" in low
    assert "https://github.com/shardbeats/TRAKKART" in text
    assert "https://download.qt.io" in text
    assert "https://pypi.org/project/PySide6/" in text


def test_qt_relink_names_frozen_path():
    # Ruta frozen explicita + DLLs reales verificadas + reemplazables.
    text = _notices()
    assert "TRAKKART.exe" in text
    assert "_internal" in text
    assert "PySide6" in text
    assert "Qt6Core.dll" in text
    assert "Qt6Gui.dll" in text
    assert "Qt6Widgets.dll" in text
    assert ".pyd" in text
    low = text.lower()
    assert "relink" in low
    assert "replac" in low  # replace/reemplazar: DLLs sustituibles


def test_build_stays_onedir():
    # Guarda el relink: un cambio silencioso a onefile lo romperia.
    text = (ROOT / "build_portable.py").read_text(encoding="utf-8")
    assert "--onedir" in text
    assert "--onefile" not in text
