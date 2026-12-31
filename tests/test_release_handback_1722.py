"""Documented tag-push handback and guard-hint fallback (issue #1722, ADR 0026).

Pins Option A: `release` orchestrates, the `git` role tags and pushes
`refs/tags/<tag>`; when a harness or guard denies that push, no retry and no
other role — return `STATUS: partial` with the exact manual command for the
user. The strict main-chat hint is message-only; no guard weakening, no
sentinel change, no approval bypass.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _version(rel: str) -> str:
    text = (REPO_ROOT / rel).read_text(encoding="utf-8")
    match = re.search(r'^version: "([^"]+)"', text, re.M)
    assert match, rel
    return match.group(1)


def test_generic_release_and_git_versions():
    assert _version("agents/1-generic/release.md") == "1.16.0"
    assert _version("agents/1-generic/git.md") == "2.3.2"


def test_release_workflow_documents_tag_push_handback():
    text = (REPO_ROOT / "agents" / "1-generic" / "release.md").read_text(
        encoding="utf-8"
    )
    workflow = text.split("<workflow>", 1)[1].split("</workflow>", 1)[0]
    assert "Tag-push denial fallback (ADR 0026)" in workflow
    assert "do not retry" in workflow
    assert "do not route the push through another role" in workflow
    assert "STATUS: partial" in workflow
    assert "git push origin refs/tags/<tag>" in workflow
    assert "their own terminal" in workflow


def test_git_template_documents_terminal_denial_fallback():
    text = (REPO_ROOT / "agents" / "1-generic" / "git.md").read_text(
        encoding="utf-8"
    )
    assert "Tag-push denial fallback (ADR 0026)" in text
    assert "terminal denial" in text
    assert "STATUS: partial" in text
    assert "git push origin refs/tags/<tag>" in text
    assert "do not retry" in text
    assert "do not hand it to another role" in text
    assert "their own terminal" in text


def test_platform_release_pins_follow_release_1_16_0():
    for rel in (
        "agents/2-platform/hacs-release.md",
        "agents/2-platform/sharkord-release.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert 'based-on: "1-generic/release.md@1.16.0"' in text, rel


def test_release_gates_doc_section_documents_handback():
    text = (REPO_ROOT / "docs" / "RELEASE_GATES.md").read_text(encoding="utf-8")
    section = text.split("## Tag-Push nach Harness-/Guard-Ablehnung", 1)[1]
    section = section.split("## Checklist-Modus", 1)[0]
    for phrase in (
        "#1722",
        "ADR 0026",
        "git push origin refs/tags/<tag>",
        "STATUS: partial",
        "Kein Retry",
        "keine Selbstfreigabe",
        "#1217",
        "#1151",
        "#683",
        "Exit 2",
        "eigenen",
        "Terminal",
    ):
        assert phrase in section, phrase


def test_adr_0026_exists_and_records_decision_and_deferred_conditions():
    adr = (
        REPO_ROOT
        / "docs"
        / "adr"
        / "0026-user-approved-release-command-main-chat.md"
    )
    assert adr.is_file()
    body = adr.read_text(encoding="utf-8")
    assert "- Status: Accepted" in body
    assert "Datum: 2026-12-31" in body
    for ref in ("#1722", "#1674", "#1217", "#1151", "#683", "#1721"):
        assert ref in body, ref
    for marker in ("**A —", "**B —", "**C —", "Option **A**", "zurückgestellt"):
        assert marker in body, marker
    for condition in (
        "nativer Ask-/Permission-Kanal",
        "niemals",
        "Sentinel",
        "Befehlstext",
        "agent_id",
        "einmalig",
        "protokolliert",
        "Security-Review",
    ):
        assert condition in body, condition


def test_adr_0026_indexed_and_changelog_references_issue():
    index = (REPO_ROOT / "docs" / "INDEX.md").read_text(encoding="utf-8")
    assert "adr/0026-user-approved-release-command-main-chat.md" in index
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "#1722" in changelog
    assert "ADR 0026" in changelog
