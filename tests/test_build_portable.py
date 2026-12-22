"""F1a: portable build strips the software-GL rasterizer (opengl32sw).

Verified safe by code: app/gpu.py available() falls back to CPU on any
GL-context failure, and Qt widgets run on the raster platform without
the software GL DLL.
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_portable", ROOT / "build_portable.py")
build_portable = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_portable)


def test_build_excludes_pyav():
    # PyAV (~64 MB) is ambient in the dev venv but not in the lock and
    # never imported by the app; imageio's pyav plugin is optional.
    # The bundle must depend only on requirements.lock.txt.
    text = (ROOT / "build_portable.py").read_text(encoding="utf-8")
    assert '"--exclude-module", "av"' in text


def test_strip_software_gl_removes_only_opengl32sw(tmp_path):
    internal = tmp_path / "_internal" / "PySide6"
    internal.mkdir(parents=True)
    (internal / "opengl32sw.dll").write_bytes(b"x")
    (internal / "Qt6Core.dll").write_bytes(b"y")
    removed = build_portable.strip_software_gl(tmp_path)
    assert [p.name for p in removed] == ["opengl32sw.dll"]
    assert not (internal / "opengl32sw.dll").exists()
    assert (internal / "Qt6Core.dll").exists()
