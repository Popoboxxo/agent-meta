"""Capability-gated subagent frontmatter controls (issue #1531).

Claude Code subagent definitions accept optional frontmatter fields that
bound a worker's autonomy and context (https://code.claude.com/docs/en/sub-agents,
retrieved 2026-11-30):

* ``disallowedTools`` -- tools to deny, removed from the inherited/specified
  list. Listing ``Agent`` there is the *technical* anti-recursion: a worker
  cannot spawn further subagents even when its tool pool would allow it
  (prompt-only anti-recursion stays the fallback on every other provider).
* ``maxTurns`` -- runaway protection: maximum agentic turns before the
  subagent stops with a partial result.
* ``effort`` -- cost tuning: reasoning effort level (``low`` .. ``max``;
  available levels depend on the model).
* ``skills`` -- preload skill content into the subagent context at startup.
* ``omitClaudeMd`` -- slim worker context: start without the user/project/
  local CLAUDE.md files.

Every mechanic is opt-in through its own capability flag in
``config/provider-capabilities.yaml`` (default ``false``: an un-opted project
keeps the pre-#1531 render byte-identical). The flags are data -- no provider
name is ever branched on. Values are per-role configurable with the existing
precedence: project override > ``role-defaults.yaml`` role entry > unset.

Worker classification is role metadata, not a provider name: a role listed in
``role-defaults.yaml::subagent_controls.dispatcher_roles`` legitimately
dispatches subagents (the entry point) and is exempt; every other role is a
worker. A role whose template declares the dispatch tool in its own ``tools``
list is exempt as well -- it dispatches by declaration, and denying the tool it
holds would only produce a contradictory render (``tools: [..., Agent]`` plus
``disallowedTools: [Agent]``). Without that metadata no role is classified as
a worker (fail-safe inert): locking the entry point out of its dispatch tool
would break the system, while a missed disallow only loses the hardening.
"""
from __future__ import annotations

import re
from pathlib import Path

from .providers import provider_capability_flag_enabled
from .role_config import load_roles_config

#: Capability flag: add ``Agent`` to a worker's ``disallowedTools``.
CAP_DISALLOWED_TOOLS_AGENT = "subagent-disallowed-tools-agent"
#: Capability flag: emit ``maxTurns`` from the configured value.
CAP_MAX_TURNS = "subagent-max-turns"
#: Capability flag: emit ``effort`` from the configured value.
CAP_EFFORT = "subagent-effort"
#: Capability flag: emit ``skills`` (preloaded skills) from the configured value.
CAP_SKILLS = "subagent-skills"
#: Capability flag: emit ``omitClaudeMd`` from the configured value.
CAP_OMIT_CLAUDE_MD = "subagent-omit-claude-md"

#: Every flag, in documentation order. Each registered provider must declare
#: all of them explicitly as booleans (invariant test:
#: tests/test_subagent_controls.py).
CAPABILITY_KEYS: tuple[str, ...] = (
    CAP_DISALLOWED_TOOLS_AGENT,
    CAP_MAX_TURNS,
    CAP_EFFORT,
    CAP_SKILLS,
    CAP_OMIT_CLAUDE_MD,
)

#: The dispatch tool a worker must never hold. The issue names exactly this
#: token; ``Task`` is only its legacy alias in Claude Code.
DISALLOWED_DISPATCH_TOOL = "Agent"

#: Documented ``effort`` levels (https://code.claude.com/docs/en/sub-agents,
#: retrieved 2026-11-30). Available levels depend on the model, so the enum is
#: the documented superset.
EFFORT_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh", "max")

#: Project-config override map per mechanic: role -> value.
PROJECT_OVERRIDE_KEYS: dict[str, str] = {
    CAP_MAX_TURNS: "max-turns-overrides",
    CAP_EFFORT: "effort-overrides",
    CAP_SKILLS: "subagent-skills-overrides",
    CAP_OMIT_CLAUDE_MD: "omit-claude-md-overrides",
}

#: ``role-defaults.yaml`` role attribute per mechanic.
ROLE_DEFAULT_KEYS: dict[str, str] = {
    CAP_MAX_TURNS: "max_turns",
    CAP_EFFORT: "effort",
    CAP_SKILLS: "subagent_skills",
    CAP_OMIT_CLAUDE_MD: "omit_claude_md",
}

#: Frontmatter field emitted per mechanic.
FRONTMATTER_FIELDS: dict[str, str] = {
    CAP_MAX_TURNS: "maxTurns",
    CAP_EFFORT: "effort",
    CAP_SKILLS: "skills",
    CAP_OMIT_CLAUDE_MD: "omitClaudeMd",
}


# ---------------------------------------------------------------------------
# Worker classification (role metadata, never a provider name)
# ---------------------------------------------------------------------------

def declares_dispatch_tool(frontmatter: dict, tool: str = DISALLOWED_DISPATCH_TOOL) -> bool:
    """Whether a role template declares *tool* in its own ``tools`` list.

    Accepts the two documented frontmatter shapes (YAML list or
    comma/space-separated string). A specifier entry (``Agent(...)``) covers
    the bare tool name, same as :func:`merge_disallowed_tools`. Such a role is
    a dispatcher by declaration: it must never be rendered with the same tool
    in ``disallowedTools``.
    """
    tools = (frontmatter or {}).get("tools")
    if isinstance(tools, str):
        entries = [part for part in re.split(r"[,\s]+", tools) if part]
    elif isinstance(tools, (list, tuple)):
        entries = list(tools)
    else:
        return False
    return any(
        isinstance(entry, str) and (entry == tool or entry.startswith(f"{tool}("))
        for entry in entries
    )


def dispatcher_roles(agent_meta_root: Path) -> frozenset[str]:
    """Roles that legitimately dispatch subagents.

    Read from ``role-defaults.yaml::subagent_controls.dispatcher_roles``.
    Empty when the block is missing or malformed (callers then classify no
    role as a worker).
    """
    block = load_roles_config(agent_meta_root).get("subagent_controls") or {}
    raw = block.get("dispatcher_roles") if isinstance(block, dict) else None
    if not isinstance(raw, list):
        return frozenset()
    return frozenset(
        entry for entry in raw if isinstance(entry, str) and entry
    )


def is_worker(role: str, agent_meta_root: Path) -> bool:
    """True when *role* must not dispatch further subagents.

    Fail-safe: without dispatcher metadata no role is a worker (the mechanic
    stays inert instead of locking the entry point out of its dispatch tool).
    """
    dispatchers = dispatcher_roles(agent_meta_root)
    return bool(dispatchers) and role not in dispatchers


def merge_disallowed_tools(current, extra: list[str]) -> list[str]:
    """Merge *extra* tool names into an existing ``disallowedTools`` value.

    ``current`` accepts the two documented shapes (YAML list or
    comma/space-separated string). Order is preserved, duplicates are dropped,
    and a specifier entry (``Agent(...)``) already covers the bare tool name.
    Any other shape is replaced by the merged list (fail-safe under opt-in).
    """
    if current is None:
        entries: list = []
    elif isinstance(current, str):
        entries = [part for part in re.split(r"[,\s]+", current) if part]
    elif isinstance(current, (list, tuple)):
        entries = list(current)
    else:
        entries = []

    merged = list(entries)
    for tool in extra:
        if not tool:
            continue
        covered = any(
            isinstance(entry, str)
            and (entry == tool or entry.startswith(f"{tool}("))
            for entry in merged
        )
        if not covered:
            merged.append(tool)
    return merged


# ---------------------------------------------------------------------------
# Per-role values (project override > role-defaults > unset)
# ---------------------------------------------------------------------------

def _is_positive_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _valid_value(cap: str, value) -> bool:
    if cap == CAP_MAX_TURNS:
        return _is_positive_int(value)
    if cap == CAP_EFFORT:
        return isinstance(value, str) and value in EFFORT_LEVELS
    if cap == CAP_SKILLS:
        return (
            isinstance(value, list)
            and bool(value)
            and all(isinstance(item, str) and item for item in value)
        )
    if cap == CAP_OMIT_CLAUDE_MD:
        return isinstance(value, bool)
    return False


def _raw_value(cap: str, role: str, project_config: dict, agent_meta_root: Path):
    """First configured value for *cap* and *role* (no type check yet)."""
    overrides = (project_config or {}).get(PROJECT_OVERRIDE_KEYS[cap])
    if isinstance(overrides, dict) and role in overrides:
        return overrides[role]
    role_entry = load_roles_config(agent_meta_root)["roles"].get(role) or {}
    if isinstance(role_entry, dict):
        return role_entry.get(ROLE_DEFAULT_KEYS[cap])
    return None


def resolve_control_value(
    cap: str, role: str, project_config: dict, agent_meta_root: Path,
):
    """Resolve one control's value or ``None`` (unset / invalid -> no field).

    Invalid values are ignored at render time; ``--validate`` reports them
    (``subagent_control_violations``).
    """
    value = _raw_value(cap, role, project_config, agent_meta_root)
    return value if _valid_value(cap, value) else None


def resolve_max_turns(role: str, project_config: dict, agent_meta_root: Path) -> int | None:
    """Positive turn limit for *role* (``None`` when unset/invalid)."""
    return resolve_control_value(CAP_MAX_TURNS, role, project_config, agent_meta_root)


def resolve_effort(role: str, project_config: dict, agent_meta_root: Path) -> str | None:
    """Effort level for *role* (``None`` when unset/invalid)."""
    return resolve_control_value(CAP_EFFORT, role, project_config, agent_meta_root)


def resolve_skills(role: str, project_config: dict, agent_meta_root: Path) -> list[str] | None:
    """Skills to preload for *role* (``None`` when unset/invalid/empty)."""
    return resolve_control_value(CAP_SKILLS, role, project_config, agent_meta_root)


def resolve_omit_claude_md(role: str, project_config: dict, agent_meta_root: Path) -> bool | None:
    """``omitClaudeMd`` for *role* (``None`` when unset/invalid)."""
    return resolve_control_value(CAP_OMIT_CLAUDE_MD, role, project_config, agent_meta_root)


def subagent_control_updates(
    role: str,
    current_frontmatter: dict,
    project_config: dict,
    agent_meta_root: Path,
    caps: dict | None,
) -> dict:
    """Frontmatter updates for the opted-in subagent controls of *role*.

    Every mechanic needs its strict capability flag (``is True``) AND a
    configured value; with all flags off the result is ``{}`` (byte-identical
    default). ``disallowedTools`` merges into the existing value instead of
    replacing it and is only applied to workers.
    """
    updates: dict = {}

    if (
        provider_capability_flag_enabled(caps, CAP_DISALLOWED_TOOLS_AGENT)
        and is_worker(role, agent_meta_root)
        and not declares_dispatch_tool(current_frontmatter)
    ):
        current = (current_frontmatter or {}).get("disallowedTools")
        merged = merge_disallowed_tools(current, [DISALLOWED_DISPATCH_TOOL])
        if merged != current:
            updates["disallowedTools"] = merged

    for cap in (CAP_MAX_TURNS, CAP_EFFORT, CAP_SKILLS, CAP_OMIT_CLAUDE_MD):
        if not provider_capability_flag_enabled(caps, cap):
            continue
        value = resolve_control_value(cap, role, project_config, agent_meta_root)
        if value is not None:
            updates[FRONTMATTER_FIELDS[cap]] = value

    return updates


# ---------------------------------------------------------------------------
# Validation (--validate; never raises)
# ---------------------------------------------------------------------------

def _value_error(cap: str, label: str, value) -> str | None:
    if _valid_value(cap, value):
        return None
    if cap == CAP_MAX_TURNS:
        expected = "a positive integer"
    elif cap == CAP_EFFORT:
        expected = "one of " + ", ".join(EFFORT_LEVELS)
    elif cap == CAP_SKILLS:
        expected = "a non-empty list of non-empty strings"
    else:
        expected = "a boolean"
    return f"{label} must be {expected}, got {value!r}."


def subagent_control_violations(config: dict, agent_meta_root: Path) -> list[str]:
    """Type errors of the subagent-control values (project + role-defaults).

    Covers every override map in the project config and the per-role
    ``role-defaults.yaml`` attributes plus the dispatcher metadata. Returns
    human-readable messages; empty means clean.
    """
    messages: list[str] = []

    for cap, project_key in PROJECT_OVERRIDE_KEYS.items():
        overrides = (config or {}).get(project_key)
        if overrides is None:
            continue
        if not isinstance(overrides, dict):
            messages.append(
                f"'{project_key}' must be a mapping of role -> value, "
                f"got {type(overrides).__name__}."
            )
            continue
        for role, value in sorted(overrides.items()):
            error = _value_error(cap, f"'{project_key}.{role}'", value)
            if error:
                messages.append(error)

    roles = load_roles_config(agent_meta_root)["roles"]
    for role, entry in sorted(roles.items()):
        if not isinstance(entry, dict):
            continue
        for cap, role_key in ROLE_DEFAULT_KEYS.items():
            if role_key not in entry:
                continue
            error = _value_error(
                cap, f"role-defaults.yaml roles.{role}.{role_key}", entry[role_key],
            )
            if error:
                messages.append(error)

    block = load_roles_config(agent_meta_root).get("subagent_controls") or {}
    if block and not isinstance(block, dict):
        messages.append(
            "'subagent_controls' in role-defaults.yaml must be a mapping."
        )
    elif isinstance(block, dict) and "dispatcher_roles" in block:
        raw = block["dispatcher_roles"]
        if not isinstance(raw, list) or not all(
            isinstance(entry, str) and entry for entry in (raw or [])
        ):
            messages.append(
                "role-defaults.yaml subagent_controls.dispatcher_roles must be "
                f"a list of role names, got {raw!r}."
            )

    return messages
