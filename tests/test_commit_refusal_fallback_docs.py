"""Refused-commit fallback documentation (issue #1674, ADR 0025).

Pins the documented fallback: when a guard, harness or classifier refuses a
worker's sentinel-prefixed `git add`/`git commit`, the worker returns
`STATUS: partial` with reason + staged file list and the caller delegates the
commit to the `git` role — no retry, never ask the user to commit manually.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.auto_commit import render_auto_commit_block  # noqa: E402

_FALLBACK_PHRASES = (
    "STATUS: partial",
    "reason",
    "staged file",
    "`git` role",
    "do not retry",
    "do not ask the user to commit manually",
)

_AUTO = {
    "mode": "auto",
    "triggers": ["task-boundary"],
    "file_count_threshold": 5,
    "secret_scan": True,
}
_CUSTOM = {
    "mode": "custom",
    "custom_script": "scripts/should-commit.sh",
    "secret_scan": True,
}


def test_auto_direct_render_carries_refusal_fallback():
    block = render_auto_commit_block(_AUTO, "direct")
    for phrase in _FALLBACK_PHRASES:
        assert phrase in block, phrase
    assert block.index("#agent-meta:agent=") < block.index("STATUS: partial")


def test_custom_direct_render_carries_refusal_fallback():
    block = render_auto_commit_block(_CUSTOM, "direct")
    for phrase in _FALLBACK_PHRASES:
        assert phrase in block, phrase


def test_use_orchestrator_git_delegation_documents_fallback():
    text = (REPO_ROOT / "rules" / "1-generic" / "use-orchestrator.md").read_text(
        encoding="utf-8"
    )
    section = text.split("## Git Delegation", 1)[1]
    assert "Refused commit (fallback)" in section
    assert "STATUS: partial" in section
    assert "manuellen Commit bitten" in section
    assert "`git`" in section


def test_orchestrator_partial_handling_documents_commit_refusal():
    text = (REPO_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(
        encoding="utf-8"
    )
    assert "worker commit refusal" in text
    assert "STATUS: partial" in text
    assert "delegated immediately to `git`" in text
    assert "never ask the user to commit manually" in text


def test_developer_constraints_document_refusal_fallback_without_issue_ref():
    text = (REPO_ROOT / "agents" / "1-generic" / "developer.md").read_text(
        encoding="utf-8"
    )
    constraints = text.split("<constraints>", 1)[1].split("</constraints>", 1)[0]
    assert "Refused commit fallback" in constraints
    assert "STATUS: partial" in constraints
    assert "`git` role" in constraints
    assert "do not ask the user to commit manually" in constraints
    assert "Issue #1674" not in text


def test_adr_0025_exists_and_is_linked():
    adr = REPO_ROOT / "docs" / "adr" / "0025-commit-sentinel-refusal-fallback.md"
    assert adr.is_file()
    body = adr.read_text(encoding="utf-8")
    assert "Status: Accepted" in body or "- Status: Accepted" in body
    for ref in ("#1674", "#1181", "#1210", "#1335", "ADR 0011", "STATUS: partial"):
        assert ref in body, ref
    index = (REPO_ROOT / "docs" / "INDEX.md").read_text(encoding="utf-8")
    assert "adr/0025-commit-sentinel-refusal-fallback.md" in index
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "#1674" in changelog
