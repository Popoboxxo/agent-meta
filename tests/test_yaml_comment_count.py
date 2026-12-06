"""Comment-count contract of the YAML round-trip guard (issue #1407).

``_count_comments`` must count **real** comments only. PyYAML has no comment
token (the scanner skips comments while it builds the tokens), so the only way
to tell a ``#`` comment from a ``#`` inside a scalar is to mask the scalar
spans reported by ``yaml.scan``:

* ``#`` inside a single-line or multi-line scalar is content (AC-1407.1/.3);
* ``#`` inside a block-scalar **body** is content (AC-1407.2b);
* a comment on the block-scalar **heading** line is a real comment
  (AC-1407.2a) — the loader never sees it as part of the scalar;
* an unparsable fragment keeps the historical line-scanner result, never
  raises (AC-1407.5);
* the guard must still detect a lost comment when the serialiser wraps the
  scalar so that the ``#`` lands at the start of a continuation line
  (AC-1407.4) — that was the actual silent-loss bug.

Binding: ``docs/specs/2026-12-06-fleet-f2-followups-spec.md`` (AC-1407.1-6).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.yaml_roundtrip import (  # noqa: E402  (path setup must run first)
    YamlRoundTripLoss,
    _count_comments,
    analyze_roundtrip,
    assert_roundtrip_preserved,
)


def test_ac1407_1_quoted_hash_is_not_a_comment() -> None:
    """AC-1407.1: a ``#`` inside a quoted scalar is content."""
    assert _count_comments('a: "x # y"') == 0


def test_ac1407_2a_block_scalar_heading_comment_counts() -> None:
    """AC-1407.2a: heading comment and following comment count, body does not."""
    text = "roles:\n  dev: |  # why\n    x\n# real\n"
    assert _count_comments(text) == 2


def test_ac1407_2b_block_scalar_body_hash_is_content() -> None:
    """AC-1407.2b: a ``#`` line inside the block-scalar body is content."""
    text = "roles:\n  dev: |\n    # fake\n# real\n"
    assert _count_comments(text) == 1


def test_ac1407_3_multiline_quoted_hash_is_not_a_comment() -> None:
    """AC-1407.3: a ``#`` on a continuation line of a quoted scalar is content."""
    assert _count_comments('a: "x\n# fake\ny"') == 0


def test_ac1407_5_unparsable_fragment_falls_back_without_raising() -> None:
    """AC-1407.5: a ``ScannerError`` falls back to the line scanner."""
    # Unterminated single-quoted scalar: ``yaml.scan`` raises while iterating.
    fragment = "a: 'unclosed\n# x\n"
    with pytest.raises(yaml.YAMLError):
        list(yaml.scan(fragment, Loader=yaml.SafeLoader))
    assert _count_comments(fragment) == 1


def test_ac1407_4_wrapped_scalar_does_not_mask_a_lost_comment() -> None:
    """AC-1407.4: the serialiser wrap must not hide a dropped comment.

    The single-quoted value is long enough that ``yaml.safe_dump`` breaks the
    line right before the ``#``, so the dumped text starts a continuation line
    with ``  #``. The line scanner has no cross-line quote state and counted
    that continuation line, while the original counted its own comment: the
    counts cancelled out and the lost heading comment went unnoticed.
    """
    value = "A" * 77 + " # fake-value " + "B" * 20
    before = "# real comment about the value\na: '" + value + "'\n"
    after = yaml.safe_dump(yaml.safe_load(before), sort_keys=False)

    # Premise guard: the dump really produced a ``#`` continuation line.
    assert any(line.lstrip().startswith("#") for line in after.splitlines())
    assert "# real comment" not in after

    report = analyze_roundtrip(before, after)
    assert report.order_changed is False
    assert report.lost_comments == 1
    assert report.lossy is True
    with pytest.raises(YamlRoundTripLoss):
        assert_roundtrip_preserved(before, after)


def test_ac1407_4_counter_probe_identical_text_is_lossless() -> None:
    """AC-1407.4 counter-check: unchanged text is never reported as lossy."""
    text = "# keep\na: 'x # y'\n"
    assert analyze_roundtrip(text, text).lossy is False
