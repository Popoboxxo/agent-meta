"""Rendered issue-block contract after the #1211 default flip.

The four issue-creating templates carry only ``{{ISSUE_*}}`` placeholders
(#1188 T11-T14). With the default flip (#1211 AC-1..AC-3):

* the default (section absent, or ``enabled: true``) renders the resolved
  taxonomy and never any frozen legacy table;
* an explicit ``enabled: false`` renders neutral empty issue variables — no
  legacy tables, no unresolved ``{{ISSUE_*}}`` placeholder, no crash;
* neither a template nor a code constant still carries the legacy tables.

The real production path is rendered (``build_variables`` → ``substitute`` →
``strip_inactive_conditional_blocks``); ``agent_sync`` has no role overlay
anymore.

Run: python -m pytest tests/test_issue_conventions_golden.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib import agent_sync  # noqa: E402
from lib import issue_conventions  # noqa: E402
from lib.config import build_variables  # noqa: E402
from lib.issue_conventions import (  # noqa: E402
    ResolvedTaxonomy,
    render_issue_variables,
    resolve_issue_conventions,
)
from lib.log import SyncLog  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks, substitute  # noqa: E402

CONSUMER_ROLES = ("feedback", "meta-feedback", "bug-feature-analyzer", "git")
ISSUE_VARS = (
    "ISSUE_TAXONOMY_TABLE",
    "ISSUE_LABEL_MAP",
    "ISSUE_TITLE_FORMAT",
    "ISSUE_CLOSING_KEYWORDS",
    "ISSUE_TRIAGE_LABELS",
    "ISSUE_TAXONOMY_ENABLED",
)
NEUTRAL_DISABLED = {
    "ISSUE_TAXONOMY_TABLE": "",
    "ISSUE_LABEL_MAP": "",
    "ISSUE_TITLE_FORMAT": "",
    "ISSUE_CLOSING_KEYWORDS": "",
    "ISSUE_TRIAGE_LABELS": "",
    "ISSUE_TAXONOMY_ENABLED": "false",
}


def _template(role: str) -> str:
    return (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(
        encoding="utf-8")


def _enabled_resolved() -> ResolvedTaxonomy:
    return resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        REPO_ROOT)


# ---------------------------------------------------------------------------
# Frozen legacy fragments as absence pins (literal copies, not code constants)
# ---------------------------------------------------------------------------

LEGACY_FRAGMENTS = {
    "feedback": (
        "| Type | Title prefix | Label(s) | When |\n"
        "|------|--------------|----------|------|\n"
        "| `bug` | `fix:` | `bug` | Reproducible misbehavior |\n"
        "| `feat` | `feat:` | `enhancement` | New capability / feature |\n"
        "| `improvement` | `improvement:` | `improvement` | Improve existing function |\n"
        "| `docs` | `docs:` | `documentation` | Doc gap or outdated |\n"
        "| `security` | `security:` | `security` | Security-relevant problem |\n"
        "| `question` | `question:` | `question` | Need for clarification |\n"
    ),
    "meta-feedback": (
        "## 4. Issue labels (per agent-meta conventions)\n"
        "\n"
        "- `bug`, `enhancement`, `improvement`, `documentation`, `design`, `feature-request`\n"
        "- Platform label if platform-specific\n"
        "- Severity: P0-P3 (as in the `bug-feature-analyzer` matrix)\n"
    ),
    "bug-feature-analyzer": (
        "**Label schema:** apply triage labels consistently: `triage` (awaiting triage), "
        "`needs-info` (follow-up outstanding), `bug` / `feature` (confirmed classification).\n"
        "\n"
        "**Priority rating:**\n"
        "\n"
        "| Criterion | P0 | P1 | P2 | P3 |\n"
        "|-----------|----|----|----|----|\n"
        "| BUG | Data-loss, security | Feature broken | Cosmetic | Typos |\n"
        "| FEATURE | \u2014 | Blocks others | Important | Nice-to-have |\n"
        "| USER-ERROR | \u2014 | Frequent | Occasional | One-off |\n"
    ),
    "git": (
        "**Issue conventions:**\n"
        "\n"
        "**Issue-Titel-Format:** `<type>: <description>` \u2014 Types: `feat`, `fix`, "
        "`docs`, `chore`, `refactor`, `test`, `perf` (identisch zum "
        "Commit-Type-Vokabular, siehe `commit-conventions.md`).\n"
        "**Labels:** exactly one label per issue type from the project's label "
        "taxonomy.\n"
        "**Closing-Keywords:** `Fixes #123`, `Closes #123`, `Resolves #123` im PR/Commit.\n"
    ),
}

_TAXONOMY_HEADER = "| Axis | Value | Label | Color | Description |"


def _render(role: str, config: dict) -> tuple[str, dict]:
    """Render one role through the production path with the given config."""
    variables, _warnings = build_variables(config, REPO_ROOT)
    text = substitute(_template(role), variables, f"{role}.md", SyncLog())
    return strip_inactive_conditional_blocks(text, variables), variables


# ---------------------------------------------------------------------------
# AC-3: no legacy fragment in a template, a code constant or a default render
# ---------------------------------------------------------------------------

def test_templates_are_placeholder_only():
    for role in CONSUMER_ROLES:
        source = _template(role)
        assert LEGACY_FRAGMENTS[role] not in source, role
        assert "{{ISSUE_TAXONOMY_TABLE}}" in source, role


def test_legacy_fragments_absent_from_code_constants():
    source = issue_conventions.__file__
    text = Path(source).read_text(encoding="utf-8")
    legacy_constant = "LEGACY_" + "ROLE_BLOCKS"
    legacy_prefix = "_" + "LEGACY_"
    for marker in (
        "| Type | Title prefix",
        "**Priority rating:**",
        "**Issue-Titel-Format:**",
        legacy_constant,
        legacy_prefix,
    ):
        assert marker not in text, marker
    assert not hasattr(issue_conventions, legacy_constant)
    for fragment in LEGACY_FRAGMENTS.values():
        assert fragment not in text


def test_agent_sync_has_no_legacy_issue_overlay():
    source = Path(agent_sync.__file__).read_text(encoding="utf-8")
    assert "_apply_role_issue_convention_overrides" not in source
    assert "_split_git_issue_naming_block" not in source
    assert ("LEGACY_" + "ROLE_BLOCKS") not in source


# ---------------------------------------------------------------------------
# Default (section absent) renders taxonomy, never legacy
# ---------------------------------------------------------------------------

def test_default_render_contains_taxonomy_and_no_legacy_fragment():
    for role in CONSUMER_ROLES:
        rendered, variables = _render(role, {})
        assert variables["ISSUE_TAXONOMY_ENABLED"] == "true", role
        assert LEGACY_FRAGMENTS[role] not in rendered, role
        assert _TAXONOMY_HEADER in rendered, role
        assert "{{ISSUE_" not in rendered, role


def test_default_render_variables_are_enabled():
    variables, _warnings = build_variables({}, REPO_ROOT)
    assert variables["ISSUE_TAXONOMY_ENABLED"] == "true"
    assert "| type |" in variables["ISSUE_TAXONOMY_TABLE"]
    assert "`fix` \u2192 `bug`" in variables["ISSUE_LABEL_MAP"]
    assert variables["ISSUE_TITLE_FORMAT"] == "{type}: {description}"


# ---------------------------------------------------------------------------
# AC-1: explicit opt-out renders neutral empty variables, no legacy, no crash
# ---------------------------------------------------------------------------

def test_disabled_render_is_neutral_without_legacy_or_placeholder_leak():
    config = {"issue-conventions": {"enabled": False}}
    for role in CONSUMER_ROLES:
        rendered, variables = _render(role, config)
        assert variables["ISSUE_TAXONOMY_ENABLED"] == "false", role
        assert LEGACY_FRAGMENTS[role] not in rendered, role
        assert _TAXONOMY_HEADER not in rendered, role
        assert "{{ISSUE_" not in rendered, role


def test_explicit_disabled_variables_are_neutral():
    variables, _warnings = build_variables(
        {"issue-conventions": {"enabled": False}}, REPO_ROOT)
    for name in ISSUE_VARS:
        assert variables[name] == NEUTRAL_DISABLED[name], name


# ---------------------------------------------------------------------------
# Variables are role-independent (no per-role overlay exists anymore)
# ---------------------------------------------------------------------------

def test_issue_variables_are_role_independent():
    resolved = _enabled_resolved()
    values = render_issue_variables(resolved)
    assert values["ISSUE_TAXONOMY_ENABLED"] == "true"
    assert "| type |" in values["ISSUE_TAXONOMY_TABLE"]
    for role in CONSUMER_ROLES:
        assert render_issue_variables(resolved) == values, role
        assert _TAXONOMY_HEADER in values["ISSUE_TAXONOMY_TABLE"], role
