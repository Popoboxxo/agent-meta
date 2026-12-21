"""#1004 part F (IC-7, AC-12/AC-13): planner read-only Bash allowlist.

The planner gains ``Bash`` with an **exact argv allowlist** (no shell
composition, no redirection, no mutating git) so it can verify its own
``file:line`` anchors and run the scope/ref checks. The runtime cannot enforce
argv granularity for every provider, so the role classifies the allowlist as a
**Convention boundary** — never as a security boundary.

Pinned here:
  * frontmatter contains ``Bash`` (and keeps ``Write`` for the plan artifact),
  * the fenced allowlist block is exact (15 read-only argv forms),
  * no mutating git verb and no shell metacharacter inside the block,
  * the forbidden list is documented,
  * the boundary classification and the degradation sentence exist,
  * no commit-authority claim leaks into the role (the #1181 grant stays a
    config-driven render, not a planner right).

Run: python3 -m pytest tests/test_planner_bash_allowlist.py -q
"""
from __future__ import annotations

import re
from pathlib import Path

from scripts.lib.frontmatter import parse_frontmatter_file

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "agents" / "1-generic" / "planner.md"

_SYNC = "python3 {{AGENT_META_REL_PATH}}scripts"
#: IC-7 allowlist, exact order (spec lists 14 forms; the plan asks for 15 —
#: ``git rev-parse --short`` is the read-only ref reader the anchors need).
EXPECTED_ALLOWLIST = [
    "git status --short [-- <rel-path>]",
    "git log --oneline -n <N> [-- <rel-path>]",
    "git diff --stat [-- <rel-path>]",
    "git diff --name-only [-- <rel-path>]",
    "git show <ref>:<rel-path>",
    "git ls-files [-- <rel-path>]",
    "git grep -n <pattern> [-- <rel-path>]",
    "git rev-parse --short <ref>",
    _SYNC + "/check_plan_refs.py --plans <plan> [--ref <ref>]",
    _SYNC + "/check_plan_scope.py --plan <plan> --base <ref> [--working-tree]",
    "ls <rel-path>",
    "find <rel-path> -name <pattern>",
    "rg -n <pattern> <rel-path>",
    "grep -n <pattern> <rel-path>",
    "wc -l <rel-path>",
]
#: IC-7: every mutating git verb (and the file-moving coreutils) stays out.
FORBIDDEN_GIT_VERBS = (
    "add", "commit", "push", "pull", "checkout", "switch", "branch", "stash",
    "config", "init", "reset", "restore", "rebase", "merge", "tag", "mv", "rm",
)
#: IC-7 forbidden list that the prose must name explicitly.
FORBIDDEN_DOCUMENTED = (
    "bash -c", "eval", "xargs", "sed -i", "rm", "mv", "cp", "tee",
    "pip", "npm", "curl", "wget", "python3 -c", "..",
)


def _text() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


def _allowlist_block() -> list:
    m = re.search(r"## Bash allowlist \(exact argv forms\).*?```text\n(.*?)```", _text(), re.DOTALL)
    assert m, "`## Bash allowlist (exact argv forms)` block with ```text fence missing"
    return [ln for ln in m.group(1).splitlines() if ln.strip()]


def _allowlist_section() -> str:
    """Allowlist section text: from its heading to the next ``## `` or ``</workflow>``."""
    start = _text().index("## Bash allowlist")
    rest = _text()[start:]
    ends = [i for i in (rest.find("\n## ", 1), rest.find("</workflow>")) if i > 0]
    return rest[: min(ends)] if ends else rest


def test_bash_in_frontmatter():
    fm = parse_frontmatter_file(TEMPLATE)
    assert "Bash" in list(fm["tools"])
    # O3: Write stays — it is the only way to persist the plan artifact.
    assert "Write" in list(fm["tools"])
    assert tuple(map(int, str(fm["version"]).split("."))) >= (1, 9, 0)


def test_allowlist_block_present():
    assert _allowlist_block() == EXPECTED_ALLOWLIST
    assert len(EXPECTED_ALLOWLIST) == 15


def test_allowlist_has_no_mutating_git():
    block = "\n".join(_allowlist_block())
    for verb in FORBIDDEN_GIT_VERBS:
        assert not re.search(rf"\bgit {verb}\b", block), verb
        assert not re.search(rf"\b{verb}\b", block), verb
    assert "git commit" not in block


def test_allowlist_has_no_shell_metacharacters():
    for line in _allowlist_block():
        bare = re.sub(r"<[A-Za-z_-]+>", "", line)   # drop <N>/<rel-path>/<plan>/<ref>
        assert not re.search(r"[;|&$()`<>]", bare), line
        assert "{{TMP_SINK_PATH}}" not in bare, line
        assert not bare.strip().startswith("/"), line


def test_forbidden_list_documented():
    section = _allowlist_section()
    for token in FORBIDDEN_DOCUMENTED:
        assert token in section, token
    assert "Anything not listed here is forbidden" in section
    assert "integer from 1 to 50" in section


def test_convention_boundary_named():
    text = _text()
    assert "Convention boundary" in text
    assert "read_only_enforcement" in text
    # No security-boundary claim (IC-7: the spec claims none, no new hook).
    low = text.lower()
    assert "keine security boundary" in low or "not a security boundary" in low
    assert "hook" not in low or "kein neuer hook" in low or "no new hook" in low


def test_no_commit_grant_claim():
    text = _text()
    block = "\n".join(_allowlist_block())
    assert "git commit" not in block
    assert "#1181" not in text
    # The grant stays a config-driven render, never a planner right.
    assert "{{AUTO_COMMIT_BLOCK}}" not in text.split("{{#if AUTO_COMMIT_ENABLED}}")[0]
    assert "{{#if AUTO_COMMIT_ENABLED}}" in text
