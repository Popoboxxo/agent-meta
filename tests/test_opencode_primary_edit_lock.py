"""Task 8 (#1006, AC-11) — edit lock for the primary orchestrator.

While the runtime gate is active (``orchestrator.mode: strict`` AND the
provider's resolved tier is ``permission``), the primary orchestrator's
``permission.edit: allow`` must not survive: a primary agent that can write
everywhere defeats the gate for the Main Chat. The write scope is therefore
replaced by the scoped allow-list from ``config/provider-tools.yaml``
(``opencode_primary_edit_allow``, ADR-5 option B), or by the scalar ``deny``
when that list is empty (option A, fail-closed).

Contract (IC-3):

* only ``perms.get("edit") == "allow"`` is ever replaced — a role without
  ``Write``/``Edit`` already carries the scalar ``deny`` from
  ``opencode_deny_critical`` and MUST NOT gain the allow-list mapping (a lock
  must never widen a privilege);
* ``"*"`` comes first inside the mapping (last match wins in Opencode);
* the key order of all other permissions is untouched (dict copy, no mutation
  of shared state);
* ``deny_edit=False`` (the default call path) is byte-identical to before.

Run: python3 -m pytest tests/test_opencode_primary_edit_lock.py -q
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from scripts.lib.frontmatter import load_provider_tools_config
from scripts.lib.log import SyncLog
from scripts.lib.provider_transform import (
    _transform_frontmatter_for_opencode,
    transform_agent_content_for_provider,
)
from scripts.lib.providers import load_providers_config

REPO_ROOT = Path(__file__).resolve().parents[1]

# These tests pin the v1 ``permission`` map; the default is v2 since #1727.
_PROVIDER_CONFIG = load_providers_config(
    REPO_ROOT, {"provider-options": {"Opencode": {"surface-version": "v1"}}}
)

# The gate is requested: tier `permission` (provider-capabilities.yaml) plus an
# effectively strict orchestrator (three-tier precedence resolver).
STRICT = {"orchestrator": {"mode": "strict"}}

_SCOPED = {"*": "deny", ".tmp/**": "allow", ".meta-viz/**": "allow"}

# AC-17: the sink glob is derived from `repo_containment.tmp-sink.path`
# (`TmpPaths.relative`), the static list only contributes `.meta-viz/**`.
_SINK_SCOPED = {"*": "deny", "scratch/out/**": "allow", ".meta-viz/**": "allow"}


def _agent_content(tools: tuple[str, ...] = ("Read", "Bash", "Grep", "Write")) -> str:
    """Template-shaped content with a writable tool set by default."""
    tool_lines = "".join(f"  - {tool}\n" for tool in tools)
    return (
        "---\n"
        "name: template-orchestrator\n"
        'version: "0.101.0"\n'
        "description: old description\n"
        "tools:\n"
        f"{tool_lines}"
        "---\n"
        "\n"
        "Koordiniert alle Entwicklungsaufgaben.\n"
    )


def _render(
    role: str = "orchestrator",
    project_config: dict | None = None,
    provider_config: dict | None = None,
    content: str | None = None,
) -> str:
    """Run the full Opencode transform against the real config (or a copy)."""
    config = provider_config if provider_config is not None else _PROVIDER_CONFIG
    entry = config["Opencode"]
    ext = entry.get("agent_ext", ".md")
    return transform_agent_content_for_provider(
        content if content is not None else _agent_content(),
        "Opencode",
        role,
        role,
        "desc",
        f"1-generic/{role}.md@0.101.0",
        project_config if project_config is not None else {},
        REPO_ROOT,
        REPO_ROOT,
        REPO_ROOT / entry["agents_dir"] / f"{role}{ext}",
        config,
        SyncLog(),
    )


def _permission(output: str) -> dict:
    """Parse the rendered frontmatter and return its ``permission`` block."""
    block = output.split("---", 2)[1]
    parsed = yaml.safe_load(block)
    assert isinstance(parsed, dict), parsed
    return parsed["permission"]


# ---------------------------------------------------------------------------
# AC-11 — the lock itself
# ---------------------------------------------------------------------------


def test_primary_orchestrator_edit_is_scoped_under_active_gate() -> None:
    """AC-11: strict orchestrator + permission tier scopes `edit` to the list."""
    permission = _permission(_render(project_config=STRICT))

    assert permission["edit"] == _SCOPED
    assert list(permission["edit"]) == ["*", ".tmp/**", ".meta-viz/**"], (
        "the root deny must come first — last match wins in Opencode"
    )


def test_edit_allow_derived_from_tmp_sink() -> None:
    """AC-17: with `path: scratch/out` the scope follows the sink, not `.tmp`."""
    project_config = {
        "orchestrator": {"mode": "strict"},
        "repo_containment": {"tmp-sink": {"path": "scratch/out"}},
    }

    permission = _permission(_render(project_config=project_config))

    assert permission["edit"] == _SINK_SCOPED
    assert ".tmp/**" not in permission["edit"], (
        "the static `.tmp/**` literal must not survive a configured sink"
    )
    assert list(permission["edit"]) == ["*", "scratch/out/**", ".meta-viz/**"], (
        "the root deny comes first (last match wins); the sink precedes the "
        "static `.meta-viz/**` fallback"
    )


def test_edit_allow_sink_disabled_keeps_static_scope_only() -> None:
    """IC-10: a disabled sink contributes nothing; the static scope remains."""
    project_config = {
        "orchestrator": {"mode": "strict"},
        "repo_containment": {"tmp-sink": {"enabled": False}},
    }

    permission = _permission(_render(project_config=project_config))

    assert permission["edit"] == {"*": "deny", ".meta-viz/**": "allow"}


def test_provider_tools_static_scope_has_no_sink_literal() -> None:
    """The static fallback list carries no sink literal any more (Step 2)."""
    config = load_provider_tools_config(REPO_ROOT)

    assert config["opencode_primary_edit_allow"] == [".meta-viz/**"]


def test_empty_allow_list_falls_back_to_scalar_deny(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR-5: an empty path list degrades to the scalar `edit: deny` (option A)."""
    real = load_provider_tools_config(REPO_ROOT)
    monkeypatch.setattr(
        "scripts.lib.provider_transform.load_provider_tools_config",
        lambda root: {**real, "opencode_primary_edit_allow": []},
    )

    permission = _permission(_render(project_config=STRICT))

    assert permission["edit"] == "deny"


def test_no_lock_without_strict() -> None:
    """No active gate -> the template-derived `allow` is untouched."""
    permission = _permission(_render(project_config={}))

    assert permission["edit"] == "allow"


def test_no_lock_for_non_primary_role() -> None:
    """Only the primary entry is locked; subagents keep their write scope."""
    permission = _permission(_render(role="developer", project_config=STRICT))

    assert permission["edit"] == "allow"


def test_no_lock_when_tier_is_not_permission() -> None:
    """A hook-capable provider resolves to tier `hook`: no permission lock."""
    config = copy.deepcopy(_PROVIDER_CONFIG)
    config["Opencode"].update(has_hooks=True, hook_protocol="claude-code-json")

    permission = _permission(_render(project_config=STRICT, provider_config=config))

    assert permission["edit"] == "allow"


def test_other_permissions_unchanged_under_lock() -> None:
    """The lock replaces exactly one value: every other key and its order stays."""
    content = _agent_content(("Read", "Bash", "Grep", "Write", "Agent", "TodoWrite"))
    locked = _permission(_render(project_config=STRICT, content=content))
    unlocked = _permission(_render(project_config={}, content=content))

    assert list(locked) == list(unlocked)
    for key, value in unlocked.items():
        if key == "edit":
            continue
        assert locked[key] == value, f"permission.{key} must not change under the lock"
    assert locked["edit"] != "allow"
    assert {"bash", "task", "todowrite"} <= set(locked)
    assert "read" not in locked, "v1 must not emit a blanket read: allow (#1697)"


def test_role_without_write_tool_keeps_edit_deny_under_lock() -> None:
    """Regression: the lock must never widen a read-only role's `deny` to allow."""
    permission = _permission(
        _render(project_config=STRICT, content=_agent_content(("Read",))),
    )

    assert permission["edit"] == "deny"
    assert not isinstance(permission["edit"], dict), (
        "a role without Write/Edit must not gain the allow-list mapping"
    )


# Frozen pre-change fixture (RVW-A2-4): the `deny_edit=False` default path must
# keep rendering exactly this — captured from the code before the lock
# parameter existed. A change here means the unlock path is no longer
# byte-identical to the old behaviour.
_GOLDEN_UNLOCKED = (
    "---\n"
    "name: orchestrator\n"
    "version: 0.101.0\n"
    "description: desc\n"
    "mode: subagent\n"
    "generated-from: 1-generic/orchestrator.md@0.101.0\n"
    "permission:\n"
    "  bash: allow\n"
    "  grep: allow\n"
    "  edit: allow\n"
    "---\n"
    "Koordiniert alle Entwicklungsaufgaben.\n"
)


def _default_render(**kwargs) -> str:
    """Render through the pre-lock call shape (positional args only + kwargs)."""
    return _transform_frontmatter_for_opencode(
        _agent_content(),
        "orchestrator",
        "desc",
        "",
        "",
        "1-generic/orchestrator.md@0.101.0",
        REPO_ROOT,
        **kwargs,
    )


def test_default_call_is_byte_identical() -> None:
    """`deny_edit=False` (the default path) matches the pre-change golden."""
    assert _default_render(deny_edit=False) == _GOLDEN_UNLOCKED
    # The parameter default must take the same path as the explicit `False`.
    assert _default_render() == _GOLDEN_UNLOCKED


# ---------------------------------------------------------------------------
# Topology independence — the orchestrator stays "Router, not Worker"
# ---------------------------------------------------------------------------
#
# Running the orchestrator as a spawned subagent (`orchestrator.topology:
# subagent`, issue #1190) demotes `mode: primary` -> `mode: subagent`. The
# agent-level write lock must NOT follow that demotion: the lock is a property
# of the ROLE (router), not of the position. Every other role keeps the
# historic coupling to `mode: primary`.

_SUBAGENT_TOPOLOGY = {"orchestrator": {"mode": "strict", "topology": "subagent"}}
_PRIMARY_TOPOLOGY = {"orchestrator": {"mode": "strict", "topology": "primary"}}


def _orchestrator_content() -> str:
    """Template-shaped content with the real orchestrator tool set (no Bash)."""
    return _agent_content(("TodoWrite", "Agent", "Read", "Write"))


def _frontmatter(output: str) -> dict:
    parsed = yaml.safe_load(output.split("---", 2)[1])
    assert isinstance(parsed, dict), parsed
    return parsed


def _render_v2(
    role: str = "orchestrator",
    project_config: dict | None = None,
    content: str | None = None,
) -> str:
    """Render through the native v2 surface (project `surface-version: v2`)."""
    config = copy.deepcopy(_PROVIDER_CONFIG)
    config["Opencode"]["surface-version"] = "v2"
    config["Opencode"]["agent-transform"]["frontmatter-mechanism"] = (
        "opencode-native-v2"
    )
    entry = config["Opencode"]
    ext = entry.get("agent_ext", ".md")
    return transform_agent_content_for_provider(
        content if content is not None else _orchestrator_content(),
        "Opencode",
        role,
        role,
        "desc",
        f"1-generic/{role}.md@0.101.0",
        project_config if project_config is not None else {},
        REPO_ROOT,
        REPO_ROOT,
        REPO_ROOT / entry["agents_dir"] / f"{role}{ext}",
        config,
        SyncLog(),
    )


def test_orchestrator_subagent_topology_keeps_scoped_edit_lock() -> None:
    """`mode: subagent` must not hand the orchestrator a write-anywhere scope."""
    fm = _frontmatter(_render(project_config=_SUBAGENT_TOPOLOGY))

    assert fm["mode"] == "subagent"
    assert fm["permission"]["edit"] == _SCOPED
    assert list(fm["permission"]["edit"]) == ["*", ".tmp/**", ".meta-viz/**"], (
        "the root deny must come first — last match wins in Opencode"
    )


def test_orchestrator_primary_topology_lock_is_unchanged() -> None:
    """Regression: `topology: primary` renders the historic scoped lock."""
    fm = _frontmatter(_render(project_config=_PRIMARY_TOPOLOGY))

    assert fm["mode"] == "primary"
    assert fm["permission"]["edit"] == _SCOPED


def test_non_orchestrator_subagent_topology_has_no_lock() -> None:
    """Every other role keeps the historic coupling: no primary -> no lock."""
    permission = _permission(
        _render(role="developer", project_config=_SUBAGENT_TOPOLOGY),
    )

    assert permission["edit"] == "allow"


def test_non_orchestrator_rendering_is_byte_identical_under_subagent_topology() -> None:
    """The topology must not leak into a non-orchestrator artifact."""
    assert _render(role="developer", project_config=_SUBAGENT_TOPOLOGY) == (
        _render(role="developer", project_config={})
    )


def test_orchestrator_subagent_topology_locks_v2_surface() -> None:
    """The v2 permission list gets the same treatment as the v1 map."""
    fm = _frontmatter(_render_v2(project_config=_SUBAGENT_TOPOLOGY))

    assert fm["mode"] == "subagent"
    permissions = fm["permissions"]
    assert permissions[0] == {"action": "edit", "resource": "*", "effect": "deny"}
    assert {"action": "edit", "resource": ".tmp/**", "effect": "allow"} in permissions
    assert {
        "action": "edit", "resource": ".meta-viz/**", "effect": "allow",
    } in permissions
    assert {"action": "shell", "resource": "*", "effect": "deny"} in permissions
    assert {"action": "subagent", "resource": "*", "effect": "allow"} in permissions
    # No surviving `edit: allow` on `*`.
    assert {"action": "edit", "resource": "*", "effect": "allow"} not in permissions


def test_non_orchestrator_subagent_topology_keeps_v2_edit_allow() -> None:
    fm = _frontmatter(
        _render_v2(role="developer", project_config=_SUBAGENT_TOPOLOGY),
    )

    assert {"action": "edit", "resource": "*", "effect": "allow"} in fm["permissions"]


def test_non_orchestrator_v2_rendering_is_byte_identical_under_subagent_topology() -> None:
    assert _render_v2(role="developer", project_config=_SUBAGENT_TOPOLOGY) == (
        _render_v2(role="developer", project_config={})
    )
