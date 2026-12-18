"""Issue #1593: ``google-generativeai`` is an optional dev-tool dependency.

``scripts/translate_docs.py`` must import/exec cleanly when the package is
missing; the error is raised only on use, mentions the install command, and
``main()`` returns non-zero without touching any file. With a fake client the
translation behavior stays as before (one model instance, per-file failures).
"""
from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TRANSLATE_DOCS = REPO_ROOT / "scripts" / "translate_docs.py"


def _load_module(monkeypatch, fake_genai=None, block_import=False):
    """Exec translate_docs.py with either a blocked or a fake genai module."""
    if block_import:
        monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))
        monkeypatch.setitem(sys.modules, "google.generativeai", None)
    elif fake_genai is not None:
        google_mod = types.ModuleType("google")
        google_mod.generativeai = fake_genai
        monkeypatch.setitem(sys.modules, "google", google_mod)
        monkeypatch.setitem(sys.modules, "google.generativeai", fake_genai)
    spec = importlib.util.spec_from_file_location(
        "translate_docs_optional_dependency", TRANSLATE_DOCS
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # must never import genai or exit
    return mod


def _fake_genai(counts, response_text="Hello World", error=None):
    class _Response:
        text = response_text

    class _Model:
        def generate_content(self, _prompt):
            counts["generate"] += 1
            if error is not None:
                raise error
            return _Response()

    def _configure(**_kwargs):
        counts["configure"] += 1

    def _generative_model(_name):
        counts["model"] += 1
        return _Model()

    mod = types.ModuleType("google.generativeai")
    mod.configure = _configure
    mod.GenerativeModel = _generative_model
    return mod


# ---------------------------------------------------------------------------
# Missing dependency: import is fine, only use fails
# ---------------------------------------------------------------------------


def test_module_exec_succeeds_without_google_generativeai(monkeypatch):
    mod = _load_module(monkeypatch, block_import=True)
    assert callable(mod.main)
    assert callable(mod.translate_markdown)


def test_load_model_raises_clear_error_on_use(monkeypatch):
    mod = _load_module(monkeypatch, block_import=True)
    with pytest.raises(mod.OptionalDependencyError) as excinfo:
        mod._load_model()
    assert "pip install google-generativeai" in str(excinfo.value)


def test_main_returns_nonzero_and_keeps_files_without_dependency(
    tmp_path, monkeypatch, capsys
):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "guide.md"
    doc.write_text("Hallo Welt", encoding="utf-8")

    mod = _load_module(monkeypatch, block_import=True)
    rc = mod.main(docs)
    captured = capsys.readouterr()

    assert rc != 0
    assert "pip install google-generativeai" in captured.out + captured.err
    assert doc.read_text(encoding="utf-8") == "Hallo Welt"
    assert [p.name for p in docs.iterdir()] == ["guide.md"]


# ---------------------------------------------------------------------------
# With a fake client: behavior unchanged
# ---------------------------------------------------------------------------


def test_model_is_created_once_and_reused_across_files(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "one.md").write_text("Eins", encoding="utf-8")
    (docs / "two.md").write_text("Zwei", encoding="utf-8")

    counts = {"configure": 0, "model": 0, "generate": 0}
    mod = _load_module(
        monkeypatch, fake_genai=_fake_genai(counts, response_text="Translated")
    )
    assert mod.main(docs) == 0

    assert counts["model"] == 1
    assert counts["configure"] == 1
    assert counts["generate"] == 2
    assert (docs / "one.md").read_text(encoding="utf-8") == "Translated"
    assert (docs / "two.md").read_text(encoding="utf-8") == "Translated"


def test_generation_failure_keeps_source_and_returns_nonzero(
    tmp_path, monkeypatch, capsys
):
    docs = tmp_path / "docs"
    docs.mkdir()
    doc = docs / "guide.md"
    doc.write_text("Hallo Welt", encoding="utf-8")

    counts = {"configure": 0, "model": 0, "generate": 0}
    mod = _load_module(
        monkeypatch,
        fake_genai=_fake_genai(counts, error=RuntimeError("boom")),
    )
    rc = mod.main(docs)
    out = capsys.readouterr().out

    assert rc != 0
    assert "❌ Failed to translate" in out
    assert doc.read_text(encoding="utf-8") == "Hallo Welt"
    assert [p.name for p in docs.iterdir()] == ["guide.md"]
