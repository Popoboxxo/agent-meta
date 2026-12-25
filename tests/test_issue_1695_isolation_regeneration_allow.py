"""Issue #1695: sanctioned managed-block regeneration under provider isolation.

Isolation denies Claude direct ``Read``/``Edit`` on ``**/AGENTS.md`` while
generated context files still carry derived values inside their managed block.
The sanctioned narrow path is ``scripts/sync.py --regenerate-managed-blocks``.

Covered here:
* Claude settings get the exact, wildcard-free ``permissions.allow`` entries
  for the regeneration command and the consumer + root self-host full sync
  (#1735, ADR-0022) while the isolation deny rules stay intact;
* existing user allow entries survive, are never duplicated or claimed, and the
  managed list is tracked in the companion state file (migration/idempotency);
* the Claude settings template carries the same exact allow entries for new
  projects (no broad Bash(*), no Edit/Read allow on AGENTS.md);
* OpenCode v1 and v2 delegated workers (developer) can run the command under
  active runtime-gate + isolation rules while the orchestrator/entry point stays
  denied, and the runtime-gate plugin allowlist stays unchanged.

Run: python3 -m pytest tests/test_issue_1695_isolation_regeneration_allow.py -q
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import isolation, provider_transform, runtime_gate  # noqa: E402
from lib.config import substitute  # noqa: E402
from lib.frontmatter import _parse_frontmatter_yaml  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.providers import (  # noqa: E402
    load_provider_capabilities,
    load_providers_config,
)

_REGEN_COMMAND = "python3 scripts/sync.py --regenerate-managed-blocks"
# #1735 / ADR-0022: the six origin/self-host root full-sync literals. Governed
# Option B APPROVED 2026-12-25 via OpenCode main-chat structured question
# (session 2026-12-24/25; approver dduchrow / Daniel Duchrow, maintainer):
# Q1=B "governed root release" reverses the earlier deliberate root exclusion;
# Q2=Claude Code (Auto Mode) scopes this to the Claude allowlist only. The
# self-modification/TOCTOU and provider-isolation-disabled auto-run risk was
# explicitly presented and accepted with the Q1=B choice (see ADR-0022).
_ROOT_FULL_SYNC_ALLOW = [
    "Bash(python scripts/sync.py)",
    "Bash(python scripts/sync.py --config .meta-config/project.yaml)",
    "Bash(python scripts/sync.py --only-variables)",
    "Bash(python3 scripts/sync.py)",
    "Bash(python3 scripts/sync.py --config .meta-config/project.yaml)",
    "Bash(python3 scripts/sync.py --only-variables)",
]
_EXPECTED_ALLOW = [
    "Bash(python scripts/sync.py --regenerate-managed-blocks)",
    "Bash(python3 scripts/sync.py --regenerate-managed-blocks)",
    "Bash(python .agent-meta/scripts/sync.py --regenerate-managed-blocks)",
    "Bash(python3 .agent-meta/scripts/sync.py --regenerate-managed-blocks)",
    # #1735: plain full sync, consumer submodule path.
    "Bash(python .agent-meta/scripts/sync.py)",
    "Bash(python .agent-meta/scripts/sync.py --config .meta-config/project.yaml)",
    "Bash(python .agent-meta/scripts/sync.py --only-variables)",
    "Bash(python3 .agent-meta/scripts/sync.py)",
    "Bash(python3 .agent-meta/scripts/sync.py --config .meta-config/project.yaml)",
    "Bash(python3 .agent-meta/scripts/sync.py --only-variables)",
    # #1735 / ADR-0022: root self-host full sync, now sanctioned (Q1=B/Q2); the
    # six exact literals are appended via _ROOT_FULL_SYNC_ALLOW.
] + _ROOT_FULL_SYNC_ALLOW

_CLAUDE = {
    "isolation-dirs": [".claude/", "CLAUDE.md"],
    "isolation-private-paths": [
        ".claude/agent-memory/",
        ".claude/agent-memory-local/",
        ".claude/settings.local.json",
        ".claude/agent-meta-state.json",
    ],
    "isolation-mechanism": "claude-settings-deny",
    "settings_file": ".claude/settings.json",
}
_OPENCODE = {
    "isolation-dirs": [".opencode/", "opencode.json", "AGENTS.md"],
    "isolation-mechanism": "opencode-permissions",
}


def _claude_registry() -> dict:
    return {"Claude": copy.deepcopy(_CLAUDE), "Opencode": copy.deepcopy(_OPENCODE)}


def _sync_claude(tmp_path: Path, *, exceptions=None, log: SyncLog | None = None) -> SyncLog:
    log = log or SyncLog()
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], _claude_registry(), log, False,
        exceptions=exceptions,
    )
    return log


def _settings(tmp_path: Path) -> dict:
    return json.loads(
        (tmp_path / ".claude" / "settings.json").read_text(encoding="utf-8")
    )


def _state(tmp_path: Path) -> dict:
    return json.loads(
        (tmp_path / ".claude" / "agent-meta-state.json").read_text(encoding="utf-8")
    )


# ---------------------------------------------------------------------------
# Claude: exact allow entries + intact isolation deny
# ---------------------------------------------------------------------------

def test_claude_allow_is_narrow_and_isolation_deny_stays_active(tmp_path: Path):
    _sync_claude(tmp_path)
    settings = _settings(tmp_path)
    permissions = settings["permissions"]
    allow = permissions["allow"]
    deny = permissions["deny"]

    assert isolation.claude_sanctioned_allow_entries() == _EXPECTED_ALLOW
    assert sorted(allow) == sorted(_EXPECTED_ALLOW)
    assert len(allow) == len(_EXPECTED_ALLOW), "no duplicates"

    # Isolation deny for the shared context file is unchanged (issue #1698 form).
    for entry in ("Read(**/AGENTS.md)", "Edit(**/AGENTS.md)",
                  "Read(.opencode/**)", "Edit(.opencode/**)"):
        assert entry in deny, deny

    # Narrowness: exact anchored literals only -- regen or full sync, root or
    # .agent-meta/ path, with at most the one sanctioned arg. No wildcard, no
    # destructive/extra flag, no shell chaining/redirect/substitution, no broad
    # read/edit/write allow and no AGENTS.md path allow (ADR-0022).
    for entry in allow:
        assert re.fullmatch(
            r"Bash\(python3? (?:\.agent-meta/)?scripts/sync\.py"
            r"(?: --regenerate-managed-blocks"
            r"| --config \.meta-config/project\.yaml"
            r"| --only-variables)?\)",
            entry,
        ), entry
        for forbidden in ("--force", "--restore", "--init"):
            assert forbidden not in entry, entry
        assert "*" not in entry
        assert not re.search(r"[;|&><`]|\$\(", entry), entry
        assert "AGENTS.md" not in entry
        assert not entry.startswith(("Edit(", "Read(", "Write("))

    # ADR-0022 governed root self-host full sync: the non-.agent-meta,
    # non-regen allows are exactly the six sanctioned root literals.
    root_entries = {
        entry for entry in allow
        if ".agent-meta/" not in entry
        and "--regenerate-managed-blocks" not in entry
    }
    assert root_entries == set(_ROOT_FULL_SYNC_ALLOW), sorted(root_entries)

    state = _state(tmp_path)
    assert state["isolation-deny"] == deny
    assert sorted(state[isolation._STATE_CLAUDE_ALLOW_KEY]) == sorted(_EXPECTED_ALLOW)


def test_claude_allow_preserves_user_entries_without_duplicates(tmp_path: Path):
    settings_path = tmp_path / ".claude" / "settings.json"
    settings_path.parent.mkdir(parents=True)
    preexisting_managed = _EXPECTED_ALLOW[0]
    settings_path.write_text(
        json.dumps({
            "permissions": {
                "allow": ["Bash(git status)", preexisting_managed],
                "deny": ["Bash(rm -rf:*)"],
            }
        }) + "\n",
        encoding="utf-8",
    )

    _sync_claude(tmp_path)
    allow = _settings(tmp_path)["permissions"]["allow"]

    assert "Bash(git status)" in allow, "user allow entry survives"
    assert allow.count(preexisting_managed) == 1, "no duplicate for pre-existing entry"
    for entry in _EXPECTED_ALLOW:
        assert allow.count(entry) == 1, (entry, allow)
    assert allow.count("Bash(git status)") == 1

    # A pre-existing identical entry stays user-owned (not claimed as managed).
    state = _state(tmp_path)
    assert preexisting_managed not in state[isolation._STATE_CLAUDE_ALLOW_KEY]
    assert sorted(state[isolation._STATE_CLAUDE_ALLOW_KEY]) == sorted(
        entry for entry in _EXPECTED_ALLOW if entry != preexisting_managed
    )


def test_claude_allow_migration_idempotency_and_sibling_state(tmp_path: Path):
    settings_path = tmp_path / ".claude" / "settings.json"
    state_path = tmp_path / ".claude" / "agent-meta-state.json"
    settings_path.parent.mkdir(parents=True)
    stale_managed = "Bash(old-sync.py --regenerate-managed-blocks)"
    settings_path.write_text(
        json.dumps({
            "permissions": {
                "allow": [stale_managed, "Bash(ls)"],
                "deny": ["Bash(git push --force:*)"],
            }
        }) + "\n",
        encoding="utf-8",
    )
    state_path.write_text(
        json.dumps({
            "isolation-deny": [],
            "mcp-deny": ["mcp__srv__tool"],
            isolation._STATE_CLAUDE_ALLOW_KEY: [stale_managed],
        }) + "\n",
        encoding="utf-8",
    )

    _sync_claude(tmp_path)
    settings = _settings(tmp_path)
    allow = settings["permissions"]["allow"]
    assert stale_managed not in allow, "stale managed allow entry is migrated out"
    assert "Bash(ls)" in allow
    assert "Bash(git push --force:*)" in settings["permissions"]["deny"]
    for entry in _EXPECTED_ALLOW:
        assert entry in allow
    state = _state(tmp_path)
    assert state["mcp-deny"] == ["mcp__srv__tool"], "sibling namespace survives"
    assert sorted(state[isolation._STATE_CLAUDE_ALLOW_KEY]) == sorted(_EXPECTED_ALLOW)

    first_settings = settings_path.read_bytes()
    first_state = state_path.read_bytes()
    _sync_claude(tmp_path)
    assert settings_path.read_bytes() == first_settings
    assert state_path.read_bytes() == first_state


def test_claude_allow_merge_skips_non_list_allow_without_data_loss(tmp_path: Path):
    settings_path = tmp_path / ".claude" / "settings.json"
    settings_path.parent.mkdir(parents=True)
    settings_path.write_text(
        json.dumps({"permissions": {"allow": "ask", "deny": []}}) + "\n",
        encoding="utf-8",
    )

    log = _sync_claude(tmp_path)
    settings = _settings(tmp_path)
    assert settings["permissions"]["allow"] == "ask", "non-list value is untouched"
    assert any("permissions.allow is not a list" in w for w in log.warnings)
    assert "Edit(**/AGENTS.md)" in settings["permissions"]["deny"]


def test_claude_settings_template_carries_same_narrow_allow_entries():
    template = json.loads(
        (_REPO_ROOT / "templates" / "configs" /
         "CLAUDE.settings-template.json").read_text(encoding="utf-8")
    )
    allow = template["permissions"]["allow"]
    assert isolation.claude_sanctioned_allow_entries() == _EXPECTED_ALLOW
    assert allow == _EXPECTED_ALLOW
    assert not any(entry.startswith(("Edit(", "Read(", "Write(")) for entry in allow)
    assert not any("*" in entry or "AGENTS.md" in entry for entry in allow)


@pytest.mark.parametrize("rel_path", [".agent-meta/", ""])
def test_update_meta_render_matches_allow_strings(rel_path: str):
    """#1735 / ADR-0022: consumer and origin/self-host renders are allow-listed.

    Governed Option B, APPROVED 2026-12-25 via OpenCode main-chat structured
    question (session 2026-12-24/25; approver dduchrow / Daniel Duchrow,
    maintainer of agent-meta). Q1=B "governed root release" reverses the earlier
    deliberate exclusion of the root ``scripts/sync.py`` full sync in the
    self-hosted origin; Q2=Claude Code (Auto Mode) scopes the allowlist to the
    Claude ``_CLAUDE_SANCTIONED`` entries / ``~/.claude/settings.json`` -- the
    OpenCode topology, strict gate and ``opencode.json`` permissions are
    unchanged. The approval accepts the self-modification/TOCTOU risk: live
    root ``sync.py`` and its imported modules are editable, and an agent or
    injected prompt could also set ``provider-isolation: disabled``, so an
    unreviewed full sync may run without classifier/human prompting. Only the
    exact base command allow entry is pinned here; the ``--config`` /
    ``--only-variables`` forms are in ``_EXPECTED_ALLOW``. No wildcards,
    chaining, redirects or destructive flags.
    """
    template = (_REPO_ROOT / "commands" / "1-generic" / "update-meta.md").read_text(
        encoding="utf-8"
    )
    rendered = substitute(
        template, {"AGENT_META_REL_PATH": rel_path}, "update-meta.md", SyncLog()
    )
    command = f"python3 {rel_path}scripts/sync.py"
    assert f"{command} $ARGUMENTS" in rendered
    assert not re.search(r"\bpython (\S*/)?scripts/sync\.py", rendered)
    # ADR-0022 (Q1=B/Q2): the exact rendered base command is pre-approved for
    # BOTH the consumer submodule path and the origin/self-host root path.
    assert f"Bash({command})" in _EXPECTED_ALLOW


# ---------------------------------------------------------------------------
# OpenCode v1/v2: delegated worker shell allow, orchestrator stays denied
# ---------------------------------------------------------------------------

def _opencode_config(surface: str) -> dict:
    config = {
        "ai-providers": ["Claude", "Opencode"],
        "orchestrator": {"mode": "strict"},
    }
    if surface == "v2":
        config["provider-options"] = {"Opencode": {"surface-version": "v2"}}
    return config


def _seed_opencode_global(tmp_path: Path, surface: str) -> tuple[dict, dict]:
    config = _opencode_config(surface)
    registry = load_providers_config(_REPO_ROOT, config)
    log = SyncLog()
    isolation.sync_runtime_gate(
        tmp_path, config, "Opencode", registry, _REPO_ROOT, log, False,
    )
    if surface == "v2":
        isolation.reconcile_surface_gate(
            tmp_path, config, "Opencode", registry, _REPO_ROOT, log, False,
            active_set=None,
        )
    isolation.sync_provider_isolation(
        tmp_path, ["Claude", "Opencode"], registry, log, False,
        agent_meta_root=_REPO_ROOT,
    )
    document = json.loads((tmp_path / "opencode.json").read_text(encoding="utf-8"))
    return document, registry


def _render_opencode_fm(role: str, surface: str) -> dict:
    config = _opencode_config(surface)
    registry = load_providers_config(_REPO_ROOT, config)
    content = (
        _REPO_ROOT / "agents" / "1-generic" / f"{role}.md"
    ).read_text(encoding="utf-8")
    rendered = provider_transform.transform_agent_content_for_provider(
        content, "Opencode", role, role, "desc",
        f"1-generic/{role}.md@1.0.0", config, _REPO_ROOT, _REPO_ROOT,
        _REPO_ROOT / ".opencode" / "agents" / f"{role}.md", registry, SyncLog(),
        provider_capabilities=load_provider_capabilities(_REPO_ROOT),
    )
    return _parse_frontmatter_yaml(rendered)


def _wildcard_match(pattern: str, resource: str) -> bool:
    regex = "".join(
        ".*" if ch == "*" else "." if ch == "?" else re.escape(ch)
        for ch in pattern
    )
    return re.fullmatch(regex, resource) is not None


def _v1_rules(value) -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [("*", value)]
    if isinstance(value, dict):
        return [(str(k), str(v)) for k, v in value.items()]
    return []


def _effective_v1(document: dict, agent_fm: dict, action: str, resource: str):
    rules = _v1_rules((document.get("permission") or {}).get(action))
    rules += _v1_rules((agent_fm.get("permission") or {}).get(action))
    decision = None
    for pattern, effect in rules:
        if _wildcard_match(pattern, resource):
            decision = effect
    return decision


def _effective_v2(document: dict, agent_fm: dict, action: str, resource: str):
    rules = list(document.get("permissions") or [])
    rules += list(agent_fm.get("permissions") or [])
    decision = None
    for entry in rules:
        if not isinstance(entry, dict) or entry.get("action") != action:
            continue
        if _wildcard_match(str(entry.get("resource", "")), resource):
            decision = entry.get("effect")
    return decision


@pytest.mark.parametrize("surface", ["v1", "v2"])
def test_opencode_delegated_worker_allows_regen_orchestrator_stays_denied(
    tmp_path: Path, surface: str,
):
    document, _registry = _seed_opencode_global(tmp_path, surface)
    developer = _render_opencode_fm("developer", surface)
    orchestrator = _render_opencode_fm("orchestrator", surface)

    action = "bash" if surface == "v1" else "shell"
    effective = _effective_v1 if surface == "v1" else _effective_v2

    assert effective(document, developer, action, _REGEN_COMMAND) == "allow", (
        f"{surface}: delegated worker must be able to run the sanctioned command"
    )
    assert effective(document, orchestrator, action, _REGEN_COMMAND) == "deny", (
        f"{surface}: orchestrator/entry point must stay denied"
    )

    # Isolation itself stays active: foreign provider paths remain edit-denied.
    assert effective(document, developer, "edit", ".claude/settings.json") == "deny"
    if surface == "v1":
        assert document["permission"]["edit"][".claude/**"] == "deny"
        assert document["permission"]["bash"]["**"] == "deny"
    else:
        assert {
            "action": "edit", "resource": ".claude/**", "effect": "deny",
        } in document["permissions"]
        assert {
            "action": "shell", "resource": "**", "effect": "deny",
        } in document["permissions"]


def test_runtime_gate_plugin_allowlist_keeps_delegated_roles_not_orchestrator():
    allowlist = runtime_gate._plugin_agent_allowlist(_REPO_ROOT)
    assert "developer" in allowlist
    assert "orchestrator" not in allowlist
