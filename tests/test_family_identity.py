"""IC-2/IC-7: family roster parsing and identity validation (#877).

Covers AC-7 (roster is the basis for member matching) and AC-8 (identity
deviation between roster and declaration is an ERROR).

Run: python3 -m pytest tests/test_family_identity.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

from pathlib import Path

import pytest
from lib.family import (
    FamilyDeclaration,
    FamilyError,
    FamilyRoster,
    read_family_roster,
    validate_family_identity,
)

CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"


def _write_roster(canon_root: Path, text: str) -> Path:
    canon_root.mkdir(parents=True, exist_ok=True)
    path = canon_root / "family.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _declaration(**overrides) -> FamilyDeclaration:
    values = {
        "slug": "ha-gauge",
        "canon": CANON,
        "member": "ha-go-gauge",
        "checkout": "external/ha-gauge-canon",
        "pinned_commit": PIN,
        "classes": ("rules", "snippets", "contracts"),
    }
    values.update(overrides)
    return FamilyDeclaration(**values)


def _codes(messages: list[str]) -> list[str]:
    return [message.split(":", 1)[0] for message in messages]


# --- read_family_roster ----------------------------------------------------


def test_missing_roster_returns_none(tmp_path):
    assert read_family_roster(tmp_path) is None
    assert read_family_roster(tmp_path / "does-not-exist") is None


def test_roster_parses_family_canon_members(tmp_path):
    _write_roster(
        tmp_path,
        "family: ha-gauge\n"
        f"canon: {CANON}\n"
        "members: [ha-go-gauge, ha-command-gauge]\n",
    )
    assert read_family_roster(tmp_path) == FamilyRoster(
        family="ha-gauge",
        canon=CANON,
        members=("ha-go-gauge", "ha-command-gauge"),
    )


def test_roster_canon_is_optional(tmp_path):
    _write_roster(tmp_path, "family: ha-gauge\nmembers: [ha-go-gauge]\n")
    roster = read_family_roster(tmp_path)
    assert roster is not None
    assert roster.family == "ha-gauge"
    assert roster.canon is None
    assert roster.members == ("ha-go-gauge",)


@pytest.mark.parametrize(
    "text",
    [
        "family: [unclosed\n",  # malformed YAML
        "- just\n- a list\n",  # not a mapping
        "canon: x\nmembers: [a]\n",  # missing family
        "family: ''\n",  # empty family slug
        "family: ha-gauge\ncanon: [x]\n",  # canon not a string
        "family: ha-gauge\nmembers: ha-go-gauge\n",  # members not a list
        "family: ha-gauge\nmembers: [ha-go-gauge, 42]\n",  # non-string member
    ],
)
def test_invalid_roster_raises_family_error(tmp_path, text):
    _write_roster(tmp_path, text)
    with pytest.raises(FamilyError):
        read_family_roster(tmp_path)


# --- validate_family_identity ---------------------------------------------


def test_matching_identity_returns_no_errors():
    roster = FamilyRoster(family="ha-gauge", canon=CANON, members=("ha-go-gauge",))
    assert validate_family_identity(_declaration(), roster) == []


def test_canon_git_suffix_is_normalized_before_comparison():
    roster = FamilyRoster(family="ha-gauge", canon=CANON + ".git", members=())
    assert validate_family_identity(_declaration(), roster) == []


def test_absent_roster_canon_is_not_a_mismatch():
    roster = FamilyRoster(family="ha-gauge", canon=None, members=())
    assert validate_family_identity(_declaration(), roster) == []


def test_family_slug_deviation_is_identity_mismatch():
    roster = FamilyRoster(family="ha-other", canon=CANON, members=())
    messages = validate_family_identity(_declaration(), roster)
    assert _codes(messages) == ["family.identity-mismatch"]
    assert "ha-other" in messages[0]
    assert "ha-gauge" in messages[0]


def test_canon_deviation_is_identity_mismatch():
    roster = FamilyRoster(
        family="ha-gauge", canon="https://github.com/org/other-canon", members=(),
    )
    messages = validate_family_identity(_declaration(), roster)
    assert _codes(messages) == ["family.identity-mismatch"]
    assert "other-canon" in messages[0]


def test_both_deviations_report_one_message_each():
    roster = FamilyRoster(
        family="ha-other", canon="https://github.com/org/other-canon", members=(),
    )
    messages = validate_family_identity(_declaration(), roster)
    assert _codes(messages) == ["family.identity-mismatch"] * 2
