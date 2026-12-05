"""#1445: the CHANGELOG scope is the artifact roots, not any ``agents/`` substring.

``_is_agent_or_command`` is now prefix-based: only ``agents/`` and
``commands/`` at the repository root count. Fixtures under
``tests/fixtures/agents/`` no longer produce a changelog finding.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT = _ROOT / "scripts" / "consistency-check.py"
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.consistency.crossrefs import (  # noqa: E402
    _is_agent_or_command,
    check_changelog_mentions_new_files,
)

_AGENT_BODY = (
    "---\n"
    "name: x\n"
    "version: \"1.0.0\"\n"
    "description: probe\n"
    "tools:\n"
    "- Read\n"
    "---\n\n"
    "probe body\n"
)


def test_is_agent_or_command_is_root_scoped():
    assert _is_agent_or_command("agents/1-generic/x.md") is True
    assert _is_agent_or_command("commands/1-generic/x.md") is True
    assert _is_agent_or_command("tests/fixtures/agents/x.md") is False
    assert _is_agent_or_command("docs/agents/x.md") is False
    assert _is_agent_or_command("agents/.marker") is False


def test_fixture_path_does_not_trigger_a_changelog_finding(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    assert check_changelog_mentions_new_files(
        tmp_path, ["tests/fixtures/agents/x.md"]) == []


def test_real_artifact_path_triggers_a_changelog_finding(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    findings = check_changelog_mentions_new_files(
        tmp_path, ["agents/1-generic/x.md"])
    assert [f.check for f in findings] == ["crossrefs.changelog-missing-entry"]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.email=probe@example.com", "-c", "user.name=Probe", *args],
        cwd=repo, check=True, capture_output=True, text=True,
    )


def test_changed_consistency_check_scopes_the_changelog_to_artifact_roots(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "branch", "-M", "main")
    (repo / "CHANGELOG.md").write_text("## [Unreleased]\n", encoding="utf-8")
    _git(repo, "add", "CHANGELOG.md")
    _git(repo, "commit", "-m", "base")

    _git(repo, "switch", "-c", "probe")
    for rel in ("tests/fixtures/agents/x.md", "agents/1-generic/x.md"):
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_AGENT_BODY, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "probe files")

    result = subprocess.run(
        [sys.executable, str(_SCRIPT), "--root", str(repo), "--changed"],
        capture_output=True, text=True, timeout=120,
    )
    output = result.stdout + result.stderr
    assert "tests/fixtures/agents/x.md" not in output
    assert "agents/1-generic/x.md" in output
    assert "changelog" in output.lower()
