"""IC-4: family provenance stamping helpers and managed-block stability (#877).

Covers AC-9 (provenance carrier: frontmatter ``family-source`` plus exactly one
header line) and AC-18 (``v=`` stays ``sha256(body)[:12]``; the pin is part of
the body, never a separate hash input; repeated syncs stay byte-identical).

Run: python3 -m pytest tests/test_family_provenance_stability.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
from lib import managed_block
from lib.family import (
    FAMILY_HEADER_PREFIX,
    FamilySource,
    apply_family_provenance,
    check_family_collisions,
    qualify_rule_name,
    render_family_snippet_block,
)

CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
OTHER_PIN = "fedcba9876543210fedcba9876543210fedcba98"
PROV = f"ha-gauge@{CANON}@{PIN}"


def _source(rules: tuple[Path, ...] = ()) -> FamilySource:
    return FamilySource(
        family="ha-gauge",
        canon=CANON,
        member="ha-go-gauge",
        root=Path("/canon"),
        pinned_commit=PIN,
        rules=rules,
        snippets=(),
        contracts=(),
        provenance=PROV,
    )


def _block_interior(block: str) -> str:
    """Text between the managed markers exactly as ``body_hash`` hashes it."""
    match = re.search(
        r"<!-- agent-meta:managed-begin[^>]*-->(.*?)"
        r"<!-- agent-meta:managed-end -->",
        block,
        re.DOTALL,
    )
    assert match is not None
    return match.group(1)


# --- apply_family_provenance ----------------------------------------------


def test_body_without_frontmatter_gets_minimal_frontmatter_and_header():
    result = apply_family_provenance("Some rule text\n", PROV)

    assert result == (
        "---\n"
        f'family-source: "{PROV}"\n'
        "---\n"
        "\n"
        f"> Family-Source: {PROV}\n"
        "\n"
        "Some rule text\n"
    )


def test_existing_frontmatter_gets_marker_after_opening_fence():
    body = "---\ntitle: naming\nversion: 1\n---\n\n# Naming\n"

    result = apply_family_provenance(body, PROV)

    assert result == (
        "---\n"
        f'family-source: "{PROV}"\n'
        "title: naming\n"
        "version: 1\n"
        "---\n"
        "\n"
        f"> Family-Source: {PROV}\n"
        "\n"
        "# Naming\n"
    )


def test_existing_family_source_line_is_replaced():
    body = (
        '---\nfamily-source: "ha-gauge@old@'
        '1111111111111111111111111111111111111111"\n'
        "title: naming\n---\n\n"
        "> Family-Source: ha-gauge@old@111111\n\n"
        "# Naming\n"
    )

    result = apply_family_provenance(body, PROV)

    assert "ha-gauge@old@" not in result
    assert result.count(f'family-source: "{PROV}"') == 1
    assert result.count(f"> Family-Source: {PROV}") == 1
    assert result.index(f'family-source: "{PROV}"') < result.index("title: naming")


@pytest.mark.parametrize(
    "body",
    [
        "",
        "Plain text\n",
        "---\ntitle: t\n---\n\n# Heading\n\nText\n",
        '---\nfamily-source: "old"\n---\n\n> Family-Source: old\n\nText\n',
    ],
)
def test_stamping_twice_is_byte_identical(body):
    once = apply_family_provenance(body, PROV)

    assert apply_family_provenance(once, PROV) == once


def test_header_line_appears_exactly_once():
    body = (
        f"{FAMILY_HEADER_PREFIX}first\n\nText\n\n"
        f"{FAMILY_HEADER_PREFIX}second\n"
    )

    result = apply_family_provenance(body, PROV)

    assert result.count(FAMILY_HEADER_PREFIX) == 1
    assert f"{FAMILY_HEADER_PREFIX}{PROV}" in result
    assert "first" not in result
    assert "second" not in result


# --- render_family_snippet_block ------------------------------------------


def test_render_family_snippet_block_strips_frontmatter_and_ends_with_one_newline():
    body = (
        "---\nsnippet: entity-naming\nlanguage: markdown\n---\n\n"
        "Naming rules:\n- use entity_id\n\n"
    )

    result = render_family_snippet_block(body, PROV)

    assert result == (
        f"> Family-Source: {PROV}\n"
        "\n"
        "Naming rules:\n"
        "- use entity_id\n"
    )
    assert result.endswith("\n")
    assert not result.endswith("\n\n")
    assert "snippet: entity-naming" not in result


def test_render_family_snippet_block_empty_body_is_header_only():
    assert render_family_snippet_block("", PROV) == f"> Family-Source: {PROV}\n"


def test_render_family_snippet_block_normalizes_crlf():
    result = render_family_snippet_block("line one\r\nline two\r\n", PROV)

    assert result == f"> Family-Source: {PROV}\n\nline one\nline two\n"


# --- naming and collision helpers -----------------------------------------


def test_qualify_rule_name_prefixes_family_slug():
    assert (
        qualify_rule_name("ha-gauge", Path("entity-naming.md"))
        == "ha-gauge-entity-naming.md"
    )
    assert (
        qualify_rule_name("ha-gauge", Path("/canon/rules/entity-naming.md"))
        == "ha-gauge-entity-naming.md"
    )


def test_check_family_collisions_reports_occupied_name_once():
    source = _source(rules=(Path("/canon/rules/entity-naming.md"),))

    messages = check_family_collisions(
        [source], {"ha-gauge-entity-naming.md", "other-rule.md"},
    )

    assert len(messages) == 1
    assert "family.rule-collision" in messages[0]
    assert "ha-gauge-entity-naming.md" in messages[0]
    assert "entity-naming.md" in messages[0]


def test_check_family_collisions_without_overlap_is_empty():
    source = _source(rules=(Path("/canon/rules/entity-naming.md"),))

    assert check_family_collisions([source], {"other-rule.md"}) == []


# --- managed block stays unchanged (pin is not a hash input) --------------


def test_managed_block_stamp_hash_is_sha256_of_body():
    stamped_body = apply_family_provenance("Rule body\n", PROV)
    block = managed_block.render_block("agent-meta", stamped_body)

    hashed = managed_block.stamp_block(block)

    expected = hashlib.sha256(_block_interior(hashed).encode("utf-8")).hexdigest()[:12]
    assert f"v={expected}" in hashed
    assert managed_block.body_hash(hashed) == expected
    assert managed_block.has_drift(hashed) is False


def test_pin_is_hashed_as_part_of_the_body_only():
    stamped_body = apply_family_provenance("Rule body\n", PROV)
    hashed = managed_block.stamp_block(
        managed_block.render_block("agent-meta", stamped_body),
    )

    mutated = hashed.replace(PIN, OTHER_PIN)

    assert managed_block.has_drift(mutated) is True


def test_legacy_block_without_version_is_never_drift():
    block = managed_block.render_block("agent-meta", "body\n")

    assert "v=" not in block
    assert managed_block.has_drift(block) is False
