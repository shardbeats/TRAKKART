"""Unit tests for the deterministic repo scripts in scripts/ (stdlib only).

The scripts are loaded by file path (scripts/ is not a package) so the
tests pin behaviour, not import layout.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load("gate")


def test_match_area_known_and_fallback():
    assert gate.match_area("app/clip_session.py") == "clip"
    assert gate.match_area("app/ui/clip_export.py") == "clip-ui"
    assert gate.match_area("app/ui/video_controller.py") == "clip-ui"
    assert gate.match_area("app/zapato.py") == "core"
    assert gate.match_area("MANUAL.md") == "docs"
    assert gate.match_area("docs/STRUCTURE.md") == "docs"
    assert gate.match_area("tests/test_clip.py") == "self"


def test_collect_targets_dedupes_and_warns_fallback():
    targets, warnings = gate.collect_targets(["app/gif.py", "app/gif_compress.py"])
    flat = [token for target in targets for token in target]
    assert flat.count("tests/test_gif.py") == 1
    assert warnings == []
    targets, warnings = gate.collect_targets(["app/zapato.py"])
    assert any("fallback" in w for w in warnings)
    assert any("tests/test_smoke_matrix.py" in target for target in targets)


def test_docs_only_has_no_pytest_targets():
    targets, warnings = gate.collect_targets(["MANUAL.md", "docs/STRUCTURE.md"])
    assert targets == []
    assert warnings == []


def test_tools_area_maps_to_importing_tests():
    assert gate.match_area("tools/bench/bench.py") == "tools"
    assert gate.match_area("tools/audit/fuzz_presets.py") == "tools"
    assert gate.match_area("tools/measure/measure_spectrum.py") == "tools"
    assert gate.match_area("tools/spikes/gpu_spike_preview.py") == "tools"
    targets, warnings = gate.collect_targets(["tools/bench/bench.py"])
    assert warnings == []
    flat = [token for target in targets for token in target]
    assert "tests/test_bench_smoke.py" in flat
    assert "tests/test_pipeline.py" in flat
    assert "tests/test_ui_a11y.py" in flat


def test_parse_porcelain_handles_rename_and_quoting():
    text = (
        'M  app/gif.py\n'
        'R  viejo nombre.py -> app/gif_compress.py\n'
        '?? "docs/mi archivo.md"\n'
        ' D app/zapato.py\n'
    )
    assert gate.parse_porcelain(text) == [
        "app/gif.py", "app/gif_compress.py", "docs/mi archivo.md", "app/zapato.py"]


def test_hash_guard_blocks_unblessed():
    assert gate.hash_guard(["tests/reference_hashes.json"], allow_bless=False) is False
    assert gate.hash_guard(["tests/reference_hashes.json"], allow_bless=True) is True
    assert gate.hash_guard(["app/gif.py"], allow_bless=False) is True


check_secrets = _load("check_secrets")
check_release = _load("check_release")


def test_secrets_detect_key_and_assignment():
    lines = [
        "-----BEGIN RSA PRIVATE KEY-----",
        "api_key = 'sk-live-123456'",
        "token: 'abcdef123456'",
    ]
    hits = check_secrets.find_secret_lines(lines)
    assert [n for n, _label in hits] == [1, 2, 3]


def test_secrets_ignore_placeholders():
    lines = [
        "api_key = '<your-token>'",
        "example password=demo",
        'token = "your-token-here"',
        "password = 'changeme'",
    ]
    assert check_secrets.find_secret_lines(lines) == []


def test_release_version_found_and_missing():
    assert check_release.read_version('__version__ = "2.22.0"') == "2.22.0"
    changelog = '## [2.22.0] (sin publicar) — x\n## [2.21.1] - y\n'
    assert check_release.version_in_changelog(changelog, "2.22.0") is True
    assert check_release.version_in_changelog(changelog, "9.9.9") is False


def test_every_mapped_test_file_exists():
    missing = []
    for tokens in gate.TEST_TARGETS.values():
        for token in tokens:
            if token.startswith("tests/") and token.endswith(".py"):
                if not (ROOT / token).is_file():
                    missing.append(token)
    assert missing == []
