"""Tests for scripts/issue_hygiene_check.py (issue #1379).

Everything runs offline: issues come from ``--offline-json`` fixtures and
``gh`` is faked via monkeypatch -- no network, no gh binary required.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import issue_hygiene_check as ihc  # scripts/ is on sys.path via conftest

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = REPO_ROOT / "tests" / "fixtures" / "issue-hygiene"
SCRIPT = REPO_ROOT / "scripts" / "issue_hygiene_check.py"


def _issue(number=12, state="OPEN", body="", url=None):
    return {
        "number": number,
        "title": f"issue {number}",
        "state": state,
        "body": body,
        "url": url or f"https://github.com/o/r/issues/{number}",
    }


@pytest.fixture
def offline(tmp_path):
    """Write an --offline-json fixture list and return its path."""

    def write(entries):
        path = tmp_path / "issues.json"
        path.write_text(json.dumps(entries), encoding="utf-8")
        return path

    return write


@pytest.fixture
def pr_body(tmp_path):
    """Write a PR body file and return its path."""

    def write(text):
        path = tmp_path / "pr-body.md"
        path.write_text(text, encoding="utf-8")
        return path

    return write


# ---------------------------------------------------------------------------
# Checkbox counting and drift (AC-1379.2/3/4/5/10)
# ---------------------------------------------------------------------------

def test_finding_reports_open_over_total_with_number_and_url(offline, capsys):
    body = "- [x] done\n- [ ] a\n- [ ] b\n- [ ] c\n"
    path = offline([_issue(number=12, state="CLOSED", body=body)])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 1
    out = capsys.readouterr().out
    assert "issue #12 [CLOSED]: 3/4 open checkbox(es)" in out
    assert "https://github.com/o/r/issues/12" in out


def test_closed_issue_with_open_checkboxes_drifts(offline, capsys):
    path = offline([_issue(state="CLOSED", body="- [ ] still open\n")])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 1
    assert "1/1 open checkbox(es)" in capsys.readouterr().out


def test_open_issue_referenced_by_closing_keyword_drifts(offline, pr_body, capsys):
    path = offline([_issue(state="OPEN", body="- [ ] task\n")])
    body = pr_body("Some text.\n\nCloses #12\n")
    assert ihc.main(["--pr-body", str(body), "--offline-json", str(path)]) == 1
    assert "issue #12 [OPEN]: 1/1 open checkbox(es)" in capsys.readouterr().out


def test_open_issue_without_reference_is_clean(offline, capsys):
    path = offline([_issue(state="OPEN", body="- [ ] task\n")])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 0
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("body", ["- [x] done\n- [X] also done\n", "no task list here\n"])
def test_fully_checked_or_no_checkboxes_is_clean(offline, capsys, body):
    path = offline([_issue(state="CLOSED", body=body)])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 0
    assert capsys.readouterr().out == ""


def test_checkbox_inside_fenced_block_is_not_counted(offline, capsys):
    body = "```markdown\n- [ ] example only\n```\n- [ ] real\n"
    path = offline([_issue(state="CLOSED", body=body)])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 1
    assert "1/1 open checkbox(es)" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Closing-keyword extraction
# ---------------------------------------------------------------------------

def test_closing_keywords_skip_fences_and_blockquotes():
    body = (
        "```\nCloses #1\n```\n"
        "> Fixes #2\n"
        "Closes #3\n"
        "Refs #4\n"
        "prose without a reference\n"
    )
    assert ihc.closing_issue_numbers(body) == [3]


def test_all_issue_refs_on_a_keyword_line_are_collected():
    assert ihc.closing_issue_numbers("Closes #1, #2 and #1 again\n") == [1, 2]


@pytest.mark.parametrize(
    "body",
    [
        "fail-closed handling for #7",
        "auto-fixed path #8",
        "fixed-point math #9",
        "pre-resolved state #10",
        "fix-up #11",
    ],
)
def test_hyphenated_compounds_are_not_closing_keywords(body):
    assert ihc.closing_issue_numbers(body) == []


@pytest.mark.parametrize(
    "keyword",
    [
        "close", "closes", "closed",
        "fix", "fixes", "fixed",
        "resolve", "resolves", "resolved",
    ],
)
@pytest.mark.parametrize("transform", [str.lower, str.capitalize, str.upper])
def test_closing_keyword_variants_still_match(keyword, transform):
    body = f"{transform(keyword)} #12\n"
    assert ihc.closing_issue_numbers(body) == [12]


def test_pr_body_without_closing_keyword_exits_zero(pr_body, monkeypatch):
    def _fail(*args, **kwargs):
        raise AssertionError("no issue lookup without a closing keyword")

    monkeypatch.setattr(ihc.shutil, "which", _fail)
    monkeypatch.setattr(ihc.subprocess, "run", _fail)
    body = pr_body("Refs #12 only.\n")
    assert ihc.main(["--pr-body", str(body)]) == 0


# ---------------------------------------------------------------------------
# Offline determinism and gh failures (AC-1379.6/7)
# ---------------------------------------------------------------------------

def test_offline_mode_never_touches_gh(offline, monkeypatch):
    def _fail(*args, **kwargs):
        raise AssertionError("gh must not be called in --offline-json mode")

    monkeypatch.setattr(ihc.shutil, "which", _fail)
    monkeypatch.setattr(ihc.subprocess, "run", _fail)
    path = offline([_issue(state="CLOSED", body="- [ ] task\n")])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 1


def test_missing_gh_exits_two_with_path_hint(monkeypatch, capsys):
    monkeypatch.setattr(ihc.shutil, "which", lambda name: None)
    assert ihc.main(["--issue", "1"]) == 2
    err = capsys.readouterr().err
    assert "PATH" in err
    assert "gh auth login" in err
    assert "Traceback" not in err


def test_unauthenticated_gh_exits_two_with_login_hint(monkeypatch, capsys):
    monkeypatch.setattr(ihc.shutil, "which", lambda name: "/usr/bin/gh")

    def fake_run(cmd, capture_output=True, text=True, encoding=None, errors=None,
                 **kwargs):
        return subprocess.CompletedProcess(
            cmd, 4, stdout="", stderr="To get started: gh auth login"
        )

    monkeypatch.setattr(ihc.subprocess, "run", fake_run)
    assert ihc.main(["--issue", "1"]) == 2
    err = capsys.readouterr().err
    assert "gh auth login" in err
    assert "PATH" in err
    assert "Traceback" not in err


def test_gh_call_has_a_timeout(monkeypatch):
    """#1593-6: a hung ``gh`` must not hang the check forever."""
    monkeypatch.setattr(ihc.shutil, "which", lambda name: "/usr/bin/gh")
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(_issue()), stderr="")

    monkeypatch.setattr(ihc.subprocess, "run", fake_run)
    ihc.fetch_issue(1, None)
    assert seen["timeout"] == ihc.GH_TIMEOUT_SECONDS
    assert ihc.GH_TIMEOUT_SECONDS > 0


def test_gh_timeout_exits_two_with_hint(monkeypatch, capsys):
    """#1593-6: ``TimeoutExpired`` becomes a HygieneError, never a traceback."""
    monkeypatch.setattr(ihc.shutil, "which", lambda name: "/usr/bin/gh")

    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 1))

    monkeypatch.setattr(ihc.subprocess, "run", fake_run)
    assert ihc.main(["--issue", "1"]) == 2
    err = capsys.readouterr().err
    assert "did not answer within" in err
    assert "Traceback" not in err


def test_usage_error_exits_two(capsys):
    assert ihc.main([]) == 2
    assert "nothing to check" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Citation mode (AC-1379.8)
# ---------------------------------------------------------------------------

def _citation_body():
    return (
        "Valid: `tests/fixtures/issue-hygiene/a.py:3`\n"
        "Missing: `tests/fixtures/issue-hygiene/gibtsnicht.py:3`\n"
        "Out of range: `tests/fixtures/issue-hygiene/a.py:999`\n"
        "Bare name: `a.py:3`\n"
    )


def test_citation_findings_are_warn_only(offline, capsys):
    path = offline([_issue(state="OPEN", body=_citation_body())])
    assert ihc.main(["--issue", "12", "--offline-json", str(path), "--check-citations"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert not any("tests/fixtures/issue-hygiene/a.py:3`" in line for line in lines)
    assert sum("unresolved" in line for line in lines) == 1
    assert sum("range" in line for line in lines) == 1
    shorthand = [line for line in lines if "shorthand" in line]
    assert len(shorthand) == 1
    assert "`a.py:3`" in shorthand[0]


def test_citation_range_and_valid_boundaries(offline, capsys):
    body = (
        "`tests/fixtures/issue-hygiene/a.py:10`\n"
        "`tests/fixtures/issue-hygiene/b.md:3`\n"
        "`tests/fixtures/issue-hygiene/b.md:4`\n"
        "`tests/fixtures/issue-hygiene/a.py:5-3`\n"
    )
    path = offline([_issue(state="OPEN", body=body)])
    assert ihc.main(["--issue", "12", "--offline-json", str(path), "--check-citations"]) == 0
    lines = capsys.readouterr().out.splitlines()
    # a.py:10 and b.md:3 are valid; b.md:4 and a.py:5-3 are range findings.
    assert sum("range" in line for line in lines) == 2
    assert not any("b.md:3`" in line for line in lines)
    assert any("b.md:4`" in line and "3 line(s)" in line for line in lines)


def test_citations_ignored_without_opt_in(offline, capsys):
    path = offline([_issue(state="OPEN", body=_citation_body())])
    assert ihc.main(["--issue", "12", "--offline-json", str(path)]) == 0
    assert capsys.readouterr().out == ""


# ---------------------------------------------------------------------------
# CLI end-to-end
# ---------------------------------------------------------------------------

def test_cli_exit_code_through_the_real_interpreter(offline, pr_body):
    path = offline([_issue(state="CLOSED", body="- [ ] task\n")])
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--issue", "12", "--offline-json", str(path)],
        capture_output=True, text=True, cwd=str(REPO_ROOT),
    )
    assert result.returncode == 1
    assert "1/1 open checkbox(es)" in result.stdout


# ---------------------------------------------------------------------------
# Rule and CI wiring (AC-1379.1/9)
# ---------------------------------------------------------------------------

def test_issue_lifecycle_rule_documents_checkbox_sync():
    text = (REPO_ROOT / "rules" / "1-generic" / "issue-lifecycle.md").read_text("utf-8")
    for marker in ("Vollfix", "Teilfix", "Nach dem Merge", "repo-relativ", "Shorthand"):
        assert marker in text


def test_validate_workflow_wires_issue_hygiene():
    import yaml

    wf = yaml.safe_load(
        (REPO_ROOT / ".github/workflows/validate.yml").read_text("utf-8")
    )
    job = wf["jobs"]["issue-hygiene"]
    assert job["if"] == "github.event_name == 'pull_request'"
    assert job["permissions"] == {
        "contents": "read", "issues": "read", "pull-requests": "read",
    }
    assert job["env"]["GH_TOKEN"] == "${{ github.token }}"
    steps = job["steps"]
    detect = next(step for step in steps if step.get("id") == "detect")
    assert "has_closing" in detect["run"]
    assert "$GITHUB_OUTPUT" in detect["run"]
    check = next(step for step in steps if "open checkboxes" in step.get("name", ""))
    assert check["if"] == "steps.detect.outputs.has_closing == 'true'"
    assert "issue_hygiene_check.py" in check["run"]
    assert "exit 1" in check["run"]
    assert "::notice::" in check["run"]
    # Drift must actually gate the workflow's single required check.
    assert "issue-hygiene" in wf["jobs"]["validate-gate"]["needs"]
