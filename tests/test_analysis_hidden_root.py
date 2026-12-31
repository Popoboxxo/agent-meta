"""Regression tests for scripts/lib/analysis.py hidden-directory filtering."""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.lib.analysis import analyze_project  # noqa: E402


def test_hidden_ancestor_of_root_does_not_filter_files(tmp_path):
    root = tmp_path / ".hidden-parent" / "project"
    root.mkdir(parents=True)
    (root / "a.py").write_text("import b\n", encoding="utf-8")
    (root / "b.py").write_text("x = 1\n", encoding="utf-8")
    (root / ".hidden").mkdir()
    (root / ".hidden" / "c.py").write_text("y = 2\n", encoding="utf-8")

    deps = analyze_project(root)

    assert set(deps) == {"a.py", "b.py"}
    assert deps["a.py"] == ["b.py"]
