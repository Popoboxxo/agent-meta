"""#1004 part F: `read_only_bash` never grants commit authority.

Part F gives the `planner` the `Bash` tool for its exact read-only argv
allowlist. `Bash` alone used to imply the `direct` capability class
("Bash AND Edit/Write commits itself"), so the planner would have entered the
commit-authority allowlist and received an `AUTO_COMMIT_BLOCK` -- a commit
grant nobody asked for, contradicting `#1181` ("Bash in the planner is not a
commit grant").

The role-defaults flag `read_only_bash: true` is the narrow opt-out, modeled on
the existing `report_write_only` precedent: the flag is the opt-in, the tools
check keeps it honest (no `Bash` -> not applicable, `*` wildcard -> never
read-only), the derived authority drops to `notify`, and a project grant cannot
escalate it. All assertions run against the real repository templates and the
real role-defaults registry.

Run: python3 -m pytest tests/test_auto_commit_read_only_bash.py -q
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lib import auto_commit as ac

REPO_ROOT = Path(__file__).resolve().parents[1]


def _project(mode: str = "auto", roles=("planner", "developer", "git")) -> dict:
    return {
        "auto_commit": {"mode": mode, "triggers": ["task-boundary"]},
        "roles": list(roles),
        "ai-providers": ["Claude"],
    }


def test_planner_declares_read_only_bash():
    assert ac.is_read_only_bash("planner", REPO_ROOT) is True


def test_planner_derives_notify_instead_of_direct():
    assert ac.role_commit_authority("planner", REPO_ROOT) == ac.AUTHORITY_NOTIFY


def test_planner_is_not_commit_eligible():
    assert ac.is_role_eligible("planner", REPO_ROOT) is False


def test_other_bash_roles_stay_direct():
    # Control: a role with Bash + Write and no flag keeps `direct`.
    assert ac.is_read_only_bash("developer", REPO_ROOT) is False
    assert ac.role_commit_authority("developer", REPO_ROOT) == ac.AUTHORITY_DIRECT


def test_flag_without_bash_is_not_read_only():
    # Honesty check: the flag alone never silences a role (documenter has the
    # Bash without any read-only claim, the explorer has Write without Bash).
    assert "Bash" not in ac._role_tools("explorer", REPO_ROOT)
    assert ac.is_read_only_bash("explorer", REPO_ROOT) is False
    assert ac.is_read_only_bash("does-not-exist", REPO_ROOT) is False


def test_wildcard_bash_is_never_read_only(monkeypatch):
    monkeypatch.setattr(
        ac, "_role_defaults_entry",
        lambda _role, _root: {"read_only_bash": True},
    )
    monkeypatch.setattr(ac, "_role_tools", lambda *a, **kw: {"*"})
    assert ac.is_read_only_bash("wild", REPO_ROOT) is False


def test_grant_cannot_escalate_read_only_bash():
    assert (
        ac.effective_commit_authority(
            "planner", REPO_ROOT, None, {"planner": ac.AUTHORITY_DIRECT}
        )
        == ac.AUTHORITY_NOTIFY
    )
    assert (
        ac.resolve_commit_grant(
            "planner",
            {"authority_overrides": {"planner": "direct"}, "mode": "auto"},
            None,
            REPO_ROOT,
            guard_enabled=True,
        )
        == (ac.AUTHORITY_NOTIFY, False)
    )


def test_grant_on_read_only_bash_is_a_violation():
    config = {
        "auto_commit": {
            "mode": "auto",
            "authority_overrides": {
                "planner": {"authority": "direct", "acknowledge_full_shell": True}
            },
        },
        "roles": ["planner", "developer"],
        "ai-providers": ["Claude"],
    }
    violations = ac.authority_override_violations(config, REPO_ROOT)
    assert any(
        "auto_commit.authority_overrides.planner" in v and "read_only_bash" in v
        for v in violations
    ), violations


def test_resolved_allowlist_excludes_planner():
    resolved = ac.resolve_auto_commit_config(
        _project(), ["planner", "developer", "git"], REPO_ROOT
    )
    assert "planner" not in resolved["eligible_roles"]
    assert "developer" in resolved["eligible_roles"]


def test_planner_render_has_no_direct_commit_claim():
    resolved = ac.resolve_auto_commit_config(
        _project(), ["planner", "developer", "git"], REPO_ROOT
    )
    block = ac.render_auto_commit_block(
        resolved,
        ac.role_commit_authority("planner", REPO_ROOT),
        role="planner",
    )
    assert "commit directly" not in block.lower()
    assert "#agent-meta:agent=" not in block
