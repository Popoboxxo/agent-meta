"""Tests for lib.consistency.python_compat (Python-3.9-floor syntax hazards).

Issue #674 roadmap review: check_py39_union_syntax only scanned
scripts/lib/, so the same PEP 604 mistake slipped into tests/ unnoticed;
a second, previously undetected hazard (a backslash inside an f-string
expression, invalid before Python 3.12) also broke the CI matrix. Both
checks now scan scripts/lib/ AND tests/ — pinned here so a future
regression on either scan scope or detection logic is caught locally
instead of only in CI's 3.9/3.11 matrix jobs.
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import lib.consistency.python_compat as python_compat  # noqa: E402
from lib.consistency.python_compat import (  # noqa: E402
    check_fstring_backslash_hazard,
    check_py39_union_syntax,
)


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class TestPy39UnionSyntax:
    def test_flags_union_annotation_in_scripts_lib(self, tmp_path: Path) -> None:
        _write(tmp_path, "scripts/lib/foo.py", "def f(x: int | None) -> None:\n    pass\n")
        findings = check_py39_union_syntax(tmp_path)
        assert len(findings) == 1
        assert findings[0].check == "python.py39-union-syntax"
        assert findings[0].file == "scripts/lib/foo.py"

    def test_flags_union_annotation_in_top_level_scripts(self, tmp_path: Path) -> None:
        """#1154 F11: scripts/*.py (sync.py, admin-server.py, ...) also run on 3.9."""
        _write(tmp_path, "scripts/x.py", "def f(x: int | None) -> None:\n    pass\n")
        _write(tmp_path, "scripts/lib/y.py", "def f(x: int | None) -> None:\n    pass\n")
        findings = check_py39_union_syntax(tmp_path)
        # scripts/lib is reported once, not again via a recursive scripts/ scan.
        assert sorted(f.file for f in findings) == ["scripts/lib/y.py", "scripts/x.py"]

    def test_flags_union_annotation_in_tests(self, tmp_path: Path) -> None:
        """The scope gap this check used to have (issue #674 roadmap review)."""
        _write(tmp_path, "tests/test_foo.py", "def f(x: int | None) -> None:\n    pass\n")
        findings = check_py39_union_syntax(tmp_path)
        assert len(findings) == 1
        assert findings[0].file == "tests/test_foo.py"

    def test_future_import_silences_it(self, tmp_path: Path) -> None:
        _write(
            tmp_path, "tests/test_foo.py",
            "from __future__ import annotations\n\ndef f(x: int | None) -> None:\n    pass\n",
        )
        assert check_py39_union_syntax(tmp_path) == []

    def test_runtime_bitwise_or_is_not_flagged(self, tmp_path: Path) -> None:
        """Plain ``|`` outside an annotation (dict-merge, bitwise-or) is untouched."""
        _write(tmp_path, "tests/test_foo.py", "def f():\n    return {'a': 1} | {'b': 2}\n")
        assert check_py39_union_syntax(tmp_path) == []


class TestFstringBackslashHazard:
    def test_flags_backslash_inside_fstring_expression(self, tmp_path: Path) -> None:
        _write(
            tmp_path, "tests/test_foo.py",
            "def f():\n    assert 'p' == f\"p {r'C:\\\\x'}\"\n",
        )
        findings = check_fstring_backslash_hazard(tmp_path)
        assert len(findings) == 1
        assert findings[0].check == "python.fstring-backslash-expr"
        assert findings[0].file == "tests/test_foo.py"

    def test_scans_scripts_lib_too(self, tmp_path: Path) -> None:
        _write(
            tmp_path, "scripts/lib/foo.py",
            "def f():\n    return f\"p {r'C:\\\\x'}\"\n",
        )
        findings = check_fstring_backslash_hazard(tmp_path)
        assert len(findings) == 1
        assert findings[0].file == "scripts/lib/foo.py"

    def test_backslash_in_literal_text_is_not_flagged(self, tmp_path: Path) -> None:
        """A backslash in the f-string's plain text (outside {...}) is legal on every version."""
        _write(tmp_path, "tests/test_foo.py", "def f(name):\n    return f'C:\\\\x {name}'\n")
        assert check_fstring_backslash_hazard(tmp_path) == []

    def test_clean_fstring_expression_is_not_flagged(self, tmp_path: Path) -> None:
        _write(tmp_path, "tests/test_foo.py", "def f(name):\n    return f'hello {name}'\n")
        assert check_fstring_backslash_hazard(tmp_path) == []

    def test_flags_via_syntaxerror_on_pre_312_interpreters(self, tmp_path, monkeypatch) -> None:
        """On Python < 3.12 this hazard IS a SyntaxError -- ast.parse() never
        produces a tree to inspect at all. This suite's own interpreter may
        be 3.12+ (where the pattern parses fine), so the real 3.9/3.11
        behavior is simulated here instead of relying on the local Python
        version (issue #674 roadmap: this exact gap made the check pass
        locally while failing on CI's 3.9/3.11 matrix jobs)."""
        _write(tmp_path, "tests/test_foo.py", "def f():\n    pass\n")

        def _raise(*_args, **_kwargs):
            raise SyntaxError("f-string expression part cannot include a backslash")

        monkeypatch.setattr(python_compat.ast, "parse", _raise)
        findings = check_fstring_backslash_hazard(tmp_path)
        assert len(findings) == 1
        assert findings[0].check == "python.fstring-backslash-expr"

    def test_unrelated_syntax_error_is_not_flagged(self, tmp_path, monkeypatch) -> None:
        """A SyntaxError with a different message is out of this check's scope."""
        _write(tmp_path, "tests/test_foo.py", "def f():\n    pass\n")

        def _raise(*_args, **_kwargs):
            raise SyntaxError("invalid syntax")

        monkeypatch.setattr(python_compat.ast, "parse", _raise)
        assert check_fstring_backslash_hazard(tmp_path) == []

    def test_format_spec_subtree_is_inspected(self, tmp_path: Path) -> None:
        """#1594/B6: a ``FormattedValue.format_spec`` is not a blind spot.

        ``ast.walk`` reaches the ``JoinedStr`` nested in ``format_spec``, so a
        backslash inside a *nested* spec expression is already reported; the
        specs below carry no hazard and stay silent (all parse on 3.9).
        """
        _write(
            tmp_path, "tests/test_foo.py",
            "def f(x, w, p):\n"
            "    return [f'{x:>10}', f'{x:{w}}', f'{x:.{p}f}']\n",
        )
        assert check_fstring_backslash_hazard(tmp_path) == []

    def test_multiline_expression_segment_is_checked(self, tmp_path: Path) -> None:
        """A ``{...}`` expression spanning several lines: the backslash on a
        later line must still be found (triple-quoted f-string so the hazard
        is also parseable on the 3.9/3.11 matrix interpreters)."""
        _write(
            tmp_path, "tests/test_foo.py",
            "def f():\n"
            "    return f\"\"\"{len(\n"
            "        r'C:\\\\x')}\"\"\"\n",
        )
        findings = check_fstring_backslash_hazard(tmp_path)
        assert len(findings) == 1
        assert findings[0].check == "python.fstring-backslash-expr"

    def test_multiline_expression_without_backslash_is_clean(self, tmp_path: Path) -> None:
        _write(
            tmp_path, "tests/test_foo.py",
            "def f():\n"
            "    return f\"\"\"{len(\n"
            "        'abc')}\"\"\"\n",
        )
        assert check_fstring_backslash_hazard(tmp_path) == []

    def test_multibyte_text_before_expression_keeps_byte_offsets(self, tmp_path: Path) -> None:
        """``col_offset`` is a UTF-8 byte offset, not a character index: multibyte
        text before the f-string on the same line must not shift the range."""
        _write(
            tmp_path, "tests/test_foo.py",
            "# äöüß — Multibyte-Kommentar\ndef f():\n"
            "    return 'äöü' + f\"{r'C:\\\\x'}\"\n",
        )
        findings = check_fstring_backslash_hazard(tmp_path)
        assert len(findings) == 1
        assert findings[0].file == "tests/test_foo.py"

    def test_generated_line_offsets_agree_with_get_source_segment(self, tmp_path: Path) -> None:
        """The byte-offset range equals ``ast.get_source_segment`` on mixed input:
        multi-line expressions, ``\\r\\n`` line ends, a form feed and multibyte."""
        import ast as _ast

        source = (
            "def f(x):\r\n"
            "    a = f\"{x}\"\r\n"
            "    b = f\"\"\"{len(\n        'y')}\"\"\"\r\n"
            "    c = 'ä' + f\"{x!r:>4}\"\n"
            "    # form feed \x0c stays inside the line\n"
            "    return a, b, c\n"
        )
        _write(tmp_path, "tests/test_foo.py", source)
        tree = _ast.parse(source)
        data = source.encode("utf-8")
        offsets = python_compat._line_byte_offsets(data)
        values = [
            v.value
            for node in _ast.walk(tree)
            if isinstance(node, _ast.JoinedStr)
            for v in node.values
            if isinstance(v, _ast.FormattedValue)
        ]
        assert values
        for node in values:
            segment = _ast.get_source_segment(source, node) or ""
            expected = "\\" in segment
            assert python_compat._segment_bytes_has_backslash(data, offsets, node) is expected

    def test_flags_backslash_inside_a_nested_format_spec(self, tmp_path: Path) -> None:
        """#1594/B6: ``f"{x:{r'\\d'}}"`` -- a SyntaxError on Python < 3.12.

        Assembled by concatenation so this test file itself carries no
        f-string with a backslash (the suite scans ``tests/`` too).
        """
        _write(
            tmp_path, "tests/test_foo.py",
            "def f(x):\n"
            "    return f\"{x:{" + "r'\\d'" + "}}\"\n",
        )
        findings = check_fstring_backslash_hazard(tmp_path)
        assert len(findings) == 1
        assert findings[0].check == "python.fstring-backslash-expr"
