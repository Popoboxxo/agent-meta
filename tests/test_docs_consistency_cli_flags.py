"""#1594 B14: the cli-reference check reads argparse flags from the AST.

The flag extraction used to scan ``scripts/sync.py`` line by line. That missed
an option string that sits on its own line::

    parser.add_argument(
        "--config",

(an undocumented flag stayed silent) and it produced false positives for a
commented-out call -- ``# parser.add_argument("--retired")`` -- or any quoted
``--flag`` sharing a line with an ``add_argument(`` mention, which turned into a
spurious ERROR.

Both directions are pinned here, plus the fallback for an unparseable source.

Run: python3 -m pytest tests/test_docs_consistency_cli_flags.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib.consistency.docs import (  # noqa: E402
    _DOC_FLAG,
    _flags_by_ast,
    check_sync_cli_docs,
)
from lib.consistency.report import Severity  # noqa: E402

_CLI_REF = "docs/api/cli-reference.md"


def _framework(root: Path, sync_source: str, doc_text: str = "# CLI\n") -> Path:
    """Minimal framework root: ``scripts/sync.py`` plus the cli reference."""
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "api").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "sync.py").write_text(sync_source, encoding="utf-8")
    (root / "docs" / "api" / "cli-reference.md").write_text(
        doc_text, encoding="utf-8")
    return root


def _undocumented(findings) -> set:
    return {f.message.split("'")[1] for f in findings}


# ---------------------------------------------------------------------------
# False negative: the option string is on the next line
# ---------------------------------------------------------------------------

def test_flag_split_across_lines_is_reported(tmp_path):
    root = _framework(tmp_path, """\
parser.add_argument(
    "--split-flag",
    action="store_true",
    help="documented nowhere",
)
""")

    findings = check_sync_cli_docs(root)

    assert _undocumented(findings) == {"--split-flag"}
    assert findings[0].severity == Severity.ERROR
    assert findings[0].file == _CLI_REF


def test_documented_split_flag_is_silent(tmp_path):
    root = _framework(
        tmp_path,
        """\
parser.add_argument(
    "--split-flag",
    action="store_true",
)
""",
        doc_text="| `--split-flag` | does the thing |\n",
    )

    assert check_sync_cli_docs(root) == []


# ---------------------------------------------------------------------------
# False positives: commented-out call, quoted flag on a mention line
# ---------------------------------------------------------------------------

def test_commented_out_call_is_not_a_flag(tmp_path):
    root = _framework(
        tmp_path,
        """\
parser.add_argument("--real", action="store_true")
# parser.add_argument("--retired", action="store_true")
""",
        doc_text="| `--real` | does the thing |\n",
    )

    assert check_sync_cli_docs(root) == []


def test_quoted_flag_on_a_mention_line_is_not_a_flag(tmp_path):
    root = _framework(
        tmp_path,
        '''\
parser.add_argument("--real", action="store_true")
_LEGACY_HINT = "parser.add_argument('--legacy') was removed"
''',
        doc_text="| `--real` | does the thing |\n",
    )

    assert check_sync_cli_docs(root) == []


# ---------------------------------------------------------------------------
# AST extraction itself + fallback for an unparseable source
# ---------------------------------------------------------------------------

def test_ast_extraction_ignores_short_options_and_non_literals(tmp_path):
    source = """\
parser.add_argument("--long-flag", "-l", action="store_true")
parser.add_argument(NAME)
"""
    (tmp_path / "sync.py").write_text(source, encoding="utf-8")

    assert _flags_by_ast(source) == {"--long-flag"}


def test_unparseable_source_falls_back_to_the_line_scan(tmp_path):
    root = _framework(
        tmp_path,
        'parser.add_argument("--broken-flag")\nthis is not python(\n',
    )

    findings = check_sync_cli_docs(root)

    assert _undocumented(findings) == {"--broken-flag"}


# ---------------------------------------------------------------------------
# F2: AST extraction accepts only the token shape the doc side can match
# ---------------------------------------------------------------------------

def test_ast_extraction_ignores_flags_the_doc_side_cannot_match(tmp_path):
    """``--foo_bar``/``--x.y`` would be a permanent, unfixable finding."""
    source = """\
parser.add_argument("--foo_bar", action="store_true")
parser.add_argument("--x.y", action="store_true")
parser.add_argument("--valid-flag", action="store_true")
"""

    assert _flags_by_ast(source) == {"--valid-flag"}


def test_ast_and_doc_side_agree_on_the_flag_token_shape(tmp_path):
    """Invariant behind F2: every collected flag is expressible in the docs."""
    source = """\
parser.add_argument("--foo_bar", action="store_true")
parser.add_argument("--x.y", action="store_true")
parser.add_argument("--triple---dash", action="store_true")
parser.add_argument("--valid-flag", action="store_true")
"""
    flags = _flags_by_ast(source)
    doc_text = "".join(f"| `{flag}` | does the thing |\n" for flag in flags)
    root = _framework(tmp_path, source, doc_text)

    assert set(_DOC_FLAG.findall(doc_text)) == flags
    assert check_sync_cli_docs(root) == []


def test_unmatchable_flag_produces_no_finding(tmp_path):
    root = _framework(
        tmp_path,
        'parser.add_argument("--foo_bar", action="store_true")\n',
    )

    assert check_sync_cli_docs(root) == []


# ---------------------------------------------------------------------------
# F3: a stray backtick must not swallow the following documented flag
# ---------------------------------------------------------------------------

def test_stray_backtick_does_not_swallow_the_next_documented_flag(tmp_path):
    """``[^`]*`` crossed the newline and consumed the real ``--real-flag`` entry."""
    root = _framework(
        tmp_path,
        'parser.add_argument("--real-flag", action="store_true")\n',
        doc_text=(
            "Wrap with `--stray-token until the line ends\n"
            "\n"
            "| `--real-flag` | does the thing |\n"
        ),
    )

    assert check_sync_cli_docs(root) == []


def test_flag_documented_on_its_own_line_still_matches(tmp_path):
    root = _framework(
        tmp_path,
        'parser.add_argument("--single-flag", action="store_true")\n',
        doc_text="| `--single-flag` | does the thing |\n",
    )

    assert check_sync_cli_docs(root) == []
