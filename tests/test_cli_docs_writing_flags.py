"""CLI docs must state which flags write (#1474, #1475).

Both issues were documentation defects around a write set:

* #1474: ``--fail-on-p0`` was framed as a measuring pre-step, which reads as
  "read-only" and hides that it writes the full provider surface plus the
  ``.meta-config`` sidecars.
* #1475: the new ``--hash-report`` side channel had to be documented together
  with its containment rule (tmp sink only).

The assertions pin the wording so it cannot silently drift back.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_CLI_REF = _ROOT / "docs" / "api" / "cli-reference.md"


def _parser():
    if str(_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(_ROOT / "scripts"))
    import sync

    return sync._build_arg_parser()


def _flag_help(flag: str) -> str:
    for action in _parser()._actions:
        if flag in action.option_strings:
            return action.help or ""
    raise AssertionError(f"{flag} not found in the parser")


def test_help_states_that_the_flag_performs_a_writing_sync():
    help_text = _flag_help("--fail-on-p0")

    assert "writing" in help_text.lower(), help_text
    # The write set is named, not implied.
    for fragment in (".meta-config", "sync.log"):
        assert fragment in help_text, (fragment, help_text)


def test_help_states_that_only_the_exit_code_is_opt_in():
    help_text = _flag_help("--fail-on-p0")

    assert "exit code" in help_text.lower(), help_text


def test_help_does_not_frame_the_flag_as_read_only():
    help_text = _flag_help("--fail-on-p0").lower()

    for framing in ("read-only", "read only", "measure only", "writes nothing",
                    "no writes", "measurement only"):
        assert framing not in help_text, (framing, help_text)


def _cli_reference_row(flag: str) -> str:
    """The table row whose first cell starts with *flag* (options may follow)."""
    pattern = re.compile(r"^\|\s*`" + re.escape(flag) + r"[\s`]")
    for line in _CLI_REF.read_text(encoding="utf-8").splitlines():
        if pattern.match(line):
            return line
    raise AssertionError(f"{flag} row not found in {_CLI_REF}")


def test_cli_reference_row_names_the_write_set():
    row = _cli_reference_row("--fail-on-p0")

    assert "writing sync" in row.lower(), row
    for fragment in ("CLAUDE.md", ".meta-config", "sync.log"):
        assert fragment in row, (fragment, row)


def test_cli_reference_row_states_the_validate_baseline_consequence():
    row = _cli_reference_row("--fail-on-p0")

    assert "artifact-locations.legacy-write" in row, row
    assert "artifact-locations.resolved.json" in row, row


def test_hash_report_flag_is_documented_with_its_containment_rule():
    """#1475: the side channel is documented, including where its file may live."""
    row = _cli_reference_row("--hash-report")

    assert "tmp sink" in row.lower(), row
    assert "--dry-run" in row or "implies" in row, row
    assert "generated-file-hashes.json" in row, row
    assert "context-hashes.json" in row, row
    for code in ("sync.tmp-sink.disabled", "sync.hash-report.out-outside-tmp-sink"):
        assert code in row, (code, row)


def test_cli_reference_neighbour_rows_keep_their_writes_nothing_wording():
    """The read-only neighbours are the reference style; they must stay clear."""
    for flag in ("--cleanup-preview", "--health", "--labels"):
        row = _cli_reference_row(flag)
        assert re.search(r"[Ww]rites nothing", row), (flag, row)
