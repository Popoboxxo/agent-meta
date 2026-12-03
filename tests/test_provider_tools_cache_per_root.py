"""Regression: load_provider_tools_config must cache per root, not process-wide."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lib import frontmatter as fm  # noqa: E402


def _write_cfg(root: Path, text: str) -> None:
    cfg = root / fm.PROVIDER_TOOLS_CONFIG
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text, encoding="utf-8")


def test_different_roots_return_different_data(tmp_path, monkeypatch):
    monkeypatch.setattr(fm, "_provider_tools_cache", None)
    a, b = tmp_path / "a", tmp_path / "b"
    _write_cfg(a, "x: 1\n")
    _write_cfg(b, "y: 2\n")
    assert fm.load_provider_tools_config(a) == {"x": 1}
    assert fm.load_provider_tools_config(b) == {"y": 2}
    assert fm.load_provider_tools_config(a) == {"x": 1}


def test_empty_result_for_one_root_does_not_poison_another(tmp_path, monkeypatch):
    monkeypatch.setattr(fm, "_provider_tools_cache", None)
    missing, real = tmp_path / "missing", tmp_path / "real"
    missing.mkdir()
    _write_cfg(real, "z: 3\n")
    assert fm.load_provider_tools_config(missing) == {}
    assert fm.load_provider_tools_config(real) == {"z": 3}
