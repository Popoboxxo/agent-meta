"""Subagent frontmatter controls (issue #1531).

Opt-in, capability-gated Claude Code subagent fields
(https://code.claude.com/docs/en/sub-agents, retrieved 2026-11-30):

* ``disallowedTools: Agent`` for worker agents -- technical anti-recursion
  instead of prompt-only. A worker is every role except the dispatcher roles
  declared in ``role-defaults.yaml::subagent_controls.dispatcher_roles``.
* ``maxTurns`` / ``effort`` -- runaway protection and cost tuning.
* ``skills`` -- preload skills into the subagent context.
* ``omitClaudeMd`` -- slim worker context.

Contract under test:

1. Data invariant: every registered provider declares all five flags as
   booleans and all default to ``false`` (opt-in, byte-identical default),
   each documented with the doc URL and retrieval date.
2. Generator: with the flags off the render is byte-identical; each mechanic
   emits exactly its field under opt-in, driven by capability data (never a
   provider-name branch); ``disallowedTools`` merges without duplicates and
   never reaches the dispatching entry point; a non-bool flag never enables.
3. Resolution/validation: project override > role-defaults > unset, invalid
   values are ignored at render and reported by --validate, and the JSON
   schema rejects wrong types.

Run: python3 -m pytest tests/test_subagent_controls.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

from tests.capability_docs import assert_flag_documented

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.log import SyncLog  # noqa: E402
from lib.provider_transform import transform_agent_content_for_provider  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.subagent_controls import (  # noqa: E402
    CAP_DISALLOWED_TOOLS_AGENT,
    CAP_EFFORT,
    CAP_MAX_TURNS,
    CAP_OMIT_CLAUDE_MD,
    CAP_SKILLS,
    CAPABILITY_KEYS,
    EFFORT_LEVELS,
    declares_dispatch_tool,
    dispatcher_roles,
    is_worker,
    merge_disallowed_tools,
    resolve_effort,
    resolve_max_turns,
    resolve_omit_claude_md,
    resolve_skills,
    subagent_control_updates,
    subagent_control_violations,
)

_CAPABILITIES = _REPO_ROOT / "config" / "provider-capabilities.yaml"
_SCHEMA = _REPO_ROOT / "config" / "project-config.schema.json"
_PROVIDER = "Claude"
_AGENT = """\
---
name: sample-role
description: sample
tools:
  - Read
  - Write
version: "1.0.0"
---
Body line.
"""


def _providers() -> dict:
    with _CAPABILITIES.open(encoding="utf-8") as f:
        return yaml.safe_load(f)["capabilities"]


# --- 1. data invariant ------------------------------------------------------


def test_every_provider_declares_all_flags_default_false():
    """Every registered provider carries all five flags explicitly, default false."""
    providers = _providers()
    assert providers, "sanity: no providers in provider-capabilities.yaml"
    for name, caps in providers.items():
        for flag in CAPABILITY_KEYS:
            assert flag in caps, f"{name}: missing {flag}"
            assert isinstance(caps[flag], bool), f"{name}.{flag} must be a bool"
            assert caps[flag] is False, (
                f"{name}.{flag} must default to false (opt-in, #1531)"
            )


def test_flags_document_the_doc_url_and_retrieval_date():
    """AC-1531-1: every new flag records its doc URL and retrieval date."""
    header = _CAPABILITIES.read_text(encoding="utf-8").split("capabilities:", 1)[0]
    for flag in CAPABILITY_KEYS:
        assert_flag_documented(
            header, flag, ("https://code.claude.com/docs/en/sub-agents",))


def test_role_metadata_classifies_workers():
    """Worker = every role except the declared dispatcher roles."""
    assert dispatcher_roles(_REPO_ROOT) == frozenset({"orchestrator"})
    assert is_worker("orchestrator", _REPO_ROOT) is False
    assert is_worker("developer", _REPO_ROOT) is True
    assert is_worker("senior-developer", _REPO_ROOT) is True


def test_missing_dispatcher_metadata_is_inert(tmp_path):
    """Fail-safe: without metadata no role is locked out of its dispatch tool."""
    root = _root(tmp_path, "roles:\n  developer:\n    model: balanced\n")
    assert dispatcher_roles(root) == frozenset()
    assert is_worker("orchestrator", root) is False
    assert is_worker("developer", root) is False


# --- 2. generator ----------------------------------------------------------


def _transform(tmp_path: Path, caps: dict | None, config: dict | None = None,
               role: str = "developer", content: str = _AGENT,
               provider: str = _PROVIDER, log: SyncLog | None = None) -> str:
    provider_config = load_providers_config(_REPO_ROOT)
    target = tmp_path / ".claude" / "agents" / f"{role}.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    return transform_agent_content_for_provider(
        content, provider, role, role, "sample", f"agents/1-generic/{role}.md",
        config or {}, _REPO_ROOT, tmp_path, target, provider_config, log or SyncLog(),
        provider_capabilities=None if caps is None else {provider: caps},
    )


def _frontmatter(text: str) -> dict:
    assert text.startswith("---\n"), text[:80]
    block, _body = text.split("\n---", 1)
    return yaml.safe_load(block[4:]) or {}


_ALL_ON = {
    CAP_DISALLOWED_TOOLS_AGENT: True,
    CAP_MAX_TURNS: True,
    CAP_EFFORT: True,
    CAP_SKILLS: True,
    CAP_OMIT_CLAUDE_MD: True,
}
_ALL_VALUES = {
    "max-turns-overrides": {"developer": 12},
    "effort-overrides": {"developer": "high"},
    "subagent-skills-overrides": {"developer": ["pdf", "docx"]},
    "omit-claude-md-overrides": {"developer": True},
}


def test_default_render_is_byte_identical(tmp_path):
    """AC-1531-2: without opt-in the render is unchanged -- even with values set."""
    reference = _transform(tmp_path, caps=None)
    for caps in ({}, {flag: False for flag in CAPABILITY_KEYS}):
        assert _transform(tmp_path, caps=caps, config=_ALL_VALUES) == reference


@pytest.mark.parametrize("flag", CAPABILITY_KEYS)
def test_non_bool_flag_never_enables(tmp_path, flag):
    """Fail-safe: only a real bool ``true`` opts in (same as commands)."""
    rendered = _transform(tmp_path, caps={flag: "true"}, config=_ALL_VALUES)
    assert rendered == _transform(tmp_path, caps=None)


def test_disallowed_tools_agent_is_worker_only(tmp_path):
    caps = {CAP_DISALLOWED_TOOLS_AGENT: True}

    worker = _frontmatter(_transform(tmp_path, caps, role="developer"))
    assert worker["disallowedTools"] == ["Agent"]

    dispatcher = _frontmatter(_transform(tmp_path, caps, role="orchestrator"))
    assert "disallowedTools" not in dispatcher


def test_agent_tool_declaring_role_is_never_locked_out(tmp_path):
    """A template that declares Agent in tools is a dispatcher by declaration:
    denying the same tool would render a contradiction."""
    content = _AGENT.replace(
        "tools:\n  - Read\n  - Write\n", "tools:\n  - Read\n  - Agent\n")
    rendered = _frontmatter(
        _transform(tmp_path, {CAP_DISALLOWED_TOOLS_AGENT: True}, content=content)
    )
    assert "disallowedTools" not in rendered
    assert declares_dispatch_tool({"tools": ["Read", "Agent"]}) is True
    assert declares_dispatch_tool({"tools": "Read, Agent(reviewer)"}) is True
    assert declares_dispatch_tool({"tools": ["Read"]}) is False
    assert declares_dispatch_tool({}) is False


def test_every_template_declaring_agent_is_dispatcher_or_exempt():
    """Cross-check against the real templates: no role may render both
    ``tools: [... Agent]`` and ``disallowedTools: [Agent]``; every Agent-holding
    template is either a declared dispatcher or exempt by its own declaration,
    and every other tool-holding non-dispatcher is a hardened worker."""
    dispatchers = dispatcher_roles(_REPO_ROOT)
    caps = {CAP_DISALLOWED_TOOLS_AGENT: True}
    offenders = []
    exempt = []
    workers = []
    for path in sorted((_REPO_ROOT / "agents").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---\n"):
            continue
        frontmatter = yaml.safe_load(text.split("\n---", 1)[0][4:]) or {}
        if not frontmatter.get("tools"):
            continue  # nothing declared: not classifiable here
        role = path.stem
        updates = subagent_control_updates(role, frontmatter, {}, _REPO_ROOT, caps)
        if declares_dispatch_tool(frontmatter):
            assert role in dispatchers or declares_dispatch_tool(frontmatter)
            if "disallowedTools" in updates:
                offenders.append(role)
            exempt.append(role)
        elif role not in dispatchers:
            workers.append(role)
            assert updates.get("disallowedTools") == ["Agent"], role
    assert exempt, "sanity: no template declares Agent"
    assert workers, "sanity: no worker template found"
    assert offenders == []


def test_disallowed_tools_merges_with_existing_list(tmp_path):
    content = _AGENT.replace(
        "tools:\n  - Read\n  - Write\n",
        "tools:\n  - Read\ndisallowedTools:\n  - Bash\n  - Agent\n",
    )
    rendered = _frontmatter(
        _transform(tmp_path, {CAP_DISALLOWED_TOOLS_AGENT: True}, content=content)
    )
    assert rendered["disallowedTools"] == ["Bash", "Agent"], "no duplicate Agent"


def test_disallowed_tools_merges_with_existing_string(tmp_path):
    content = _AGENT.replace(
        "tools:\n  - Read\n  - Write\n",
        "tools:\n  - Read\ndisallowedTools: Bash, Edit\n",
    )
    rendered = _frontmatter(
        _transform(tmp_path, {CAP_DISALLOWED_TOOLS_AGENT: True}, content=content)
    )
    assert rendered["disallowedTools"] == ["Bash", "Edit", "Agent"]


def test_merge_disallowed_tools_shapes():
    assert merge_disallowed_tools(None, ["Agent"]) == ["Agent"]
    assert merge_disallowed_tools("Bash Edit", ["Agent"]) == ["Bash", "Edit", "Agent"]
    assert merge_disallowed_tools(["Agent(reviewer)"], ["Agent"]) == ["Agent(reviewer)"]
    assert merge_disallowed_tools(["Agent"], ["Agent"]) == ["Agent"]
    assert merge_disallowed_tools({"odd": True}, ["Agent"]) == ["Agent"]


@pytest.mark.parametrize("flag,field,expected", [
    (CAP_MAX_TURNS, "maxTurns", 12),
    (CAP_EFFORT, "effort", "high"),
    (CAP_SKILLS, "skills", ["pdf", "docx"]),
    (CAP_OMIT_CLAUDE_MD, "omitClaudeMd", True),
])
def test_each_mechanic_emits_under_opt_in(tmp_path, flag, field, expected):
    rendered = _frontmatter(_transform(tmp_path, {flag: True}, config=_ALL_VALUES))
    assert rendered[field] == expected


def test_all_mechanics_together(tmp_path):
    """AC-1531-3: the full opt-in covers every mechanic in one render."""
    rendered = _frontmatter(_transform(tmp_path, _ALL_ON, config=_ALL_VALUES))
    assert rendered["disallowedTools"] == ["Agent"]
    assert rendered["maxTurns"] == 12
    assert rendered["effort"] == "high"
    assert rendered["skills"] == ["pdf", "docx"]
    assert rendered["omitClaudeMd"] is True


@pytest.mark.parametrize("flag", CAPABILITY_KEYS)
def test_no_emission_when_flag_off_even_with_config(tmp_path, flag):
    """A configured value never leaks without its capability opt-in."""
    field = {
        CAP_MAX_TURNS: "maxTurns",
        CAP_EFFORT: "effort",
        CAP_SKILLS: "skills",
        CAP_OMIT_CLAUDE_MD: "omitClaudeMd",
        CAP_DISALLOWED_TOOLS_AGENT: "disallowedTools",
    }[flag]
    rendered = _frontmatter(_transform(tmp_path, caps={}, config=_ALL_VALUES))
    assert field not in rendered


def test_no_emission_without_configured_value(tmp_path):
    rendered = _frontmatter(_transform(tmp_path, _ALL_ON))
    for field in ("maxTurns", "effort", "skills", "omitClaudeMd"):
        assert field not in rendered


def test_orchestrator_still_receives_the_value_mechanics(tmp_path):
    """Only the anti-recursion merge is worker-scoped, not the other controls."""
    config = {
        "max-turns-overrides": {"orchestrator": 40},
        "effort-overrides": {"orchestrator": "max"},
    }
    rendered = _frontmatter(_transform(tmp_path, _ALL_ON, config=config,
                                        role="orchestrator"))
    assert "disallowedTools" not in rendered
    assert rendered["maxTurns"] == 40
    assert rendered["effort"] == "max"


def test_opt_in_without_the_transform_step_warns(tmp_path):
    """A flag on a provider that cannot render it must not be a silent no-op."""
    log = SyncLog()
    _transform(tmp_path, {CAP_MAX_TURNS: True}, provider="Gemini", log=log)
    assert any("no render effect" in warning for warning in log.warnings), log.warnings

    log = SyncLog()
    _transform(tmp_path, {CAP_MAX_TURNS: True}, log=log)
    assert not any("no render effect" in warning for warning in log.warnings)


# --- 3. resolution / validation --------------------------------------------


def _root(tmp_path: Path, role_defaults: str) -> Path:
    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    (root / "config" / "role-defaults.yaml").write_text(
        role_defaults, encoding="utf-8")
    return root


def test_project_override_wins_over_role_defaults(tmp_path):
    root = _root(
        tmp_path,
        "roles:\n  developer:\n    max_turns: 3\n    effort: low\n"
        "    subagent_skills: [pdf]\n    omit_claude_md: true\n",
    )
    project = {
        "max-turns-overrides": {"developer": 9},
        "effort-overrides": {"developer": "max"},
        "subagent-skills-overrides": {"developer": ["docx"]},
        "omit-claude-md-overrides": {"developer": False},
    }
    assert resolve_max_turns("developer", project, root) == 9
    assert resolve_effort("developer", project, root) == "max"
    assert resolve_skills("developer", project, root) == ["docx"]
    assert resolve_omit_claude_md("developer", project, root) is False


def test_role_defaults_resolve_without_project_override(tmp_path):
    root = _root(
        tmp_path,
        "roles:\n  developer:\n    max_turns: 3\n    effort: low\n"
        "    subagent_skills: [pdf]\n    omit_claude_md: true\n",
    )
    assert resolve_max_turns("developer", {}, root) == 3
    assert resolve_effort("developer", {}, root) == "low"
    assert resolve_skills("developer", {}, root) == ["pdf"]
    assert resolve_omit_claude_md("developer", {}, root) is True
    # Unset everywhere -> no field.
    assert resolve_max_turns("developer", {}, _REPO_ROOT) is None


@pytest.mark.parametrize("project", [
    {"max-turns-overrides": {"developer": 0}},
    {"max-turns-overrides": {"developer": True}},  # bool is not a turn count
    {"max-turns-overrides": {"developer": "5"}},
    {"effort-overrides": {"developer": "extreme"}},
    {"subagent-skills-overrides": {"developer": []}},
    {"subagent-skills-overrides": {"developer": ["ok", 3]}},
    {"omit-claude-md-overrides": {"developer": "yes"}},
])
def test_invalid_values_are_ignored_at_render(tmp_path, project):
    value_caps = {
        CAP_MAX_TURNS: True,
        CAP_EFFORT: True,
        CAP_SKILLS: True,
        CAP_OMIT_CLAUDE_MD: True,
    }
    assert _frontmatter(_transform(tmp_path, value_caps, config=project)) == (
        _frontmatter(_transform(tmp_path, caps={}))
    )


def test_effort_levels_match_the_documented_enum():
    assert EFFORT_LEVELS == ("low", "medium", "high", "xhigh", "max")
    # The Python enum and the project schema enum are one contract: a level
    # accepted at render time must validate, and vice versa.
    schema = yaml.safe_load(_SCHEMA.read_text(encoding="utf-8"))
    assert list(EFFORT_LEVELS) == (
        schema["properties"]["effort-overrides"]["additionalProperties"]["enum"]
    )


def test_violations_reports_invalid_project_values():
    messages = subagent_control_violations({
        "max-turns-overrides": {"developer": 0},
        "effort-overrides": {"developer": "extreme"},
        "subagent-skills-overrides": {"developer": "pdf"},
        "omit-claude-md-overrides": {"developer": "yes"},
    }, _REPO_ROOT)
    assert len(messages) == 4, messages
    joined = "\n".join(messages)
    assert "max-turns-overrides.developer" in joined
    assert "effort-overrides.developer" in joined
    assert "subagent-skills-overrides.developer" in joined
    assert "omit-claude-md-overrides.developer" in joined


def test_violations_reports_non_mapping_and_role_defaults(tmp_path):
    root = _root(
        tmp_path,
        "roles:\n  developer:\n    max_turns: -1\n"
        "subagent_controls:\n  dispatcher_roles: orchestrator\n",
    )
    messages = subagent_control_violations(
        {"effort-overrides": ["high"]}, root)
    joined = "\n".join(messages)
    assert "'effort-overrides' must be a mapping" in joined
    assert "roles.developer.max_turns" in joined
    assert "dispatcher_roles" in joined


def test_shipped_data_is_clean():
    assert subagent_control_violations({}, _REPO_ROOT) == []


def test_schema_rejects_invalid_types():
    """AC-1531-3: the project schema types every new key."""
    jsonschema = pytest.importorskip("jsonschema")
    schema = yaml.safe_load(_SCHEMA.read_text(encoding="utf-8"))["properties"]

    def errors(key: str, value) -> list[str]:
        validator = jsonschema.Draft7Validator(schema[key])
        return [error.message for error in validator.iter_errors(value)]

    assert not errors("max-turns-overrides", {"developer": 12})
    assert errors("max-turns-overrides", {"developer": 0})
    assert errors("max-turns-overrides", {"developer": "12"})
    assert not errors("effort-overrides", {"developer": "high"})
    assert errors("effort-overrides", {"developer": "extreme"})
    assert not errors("subagent-skills-overrides", {"developer": ["pdf"]})
    assert errors("subagent-skills-overrides", {"developer": "pdf"})
    assert errors("subagent-skills-overrides", {"developer": [""]})
    assert not errors("omit-claude-md-overrides", {"developer": True})
    assert errors("omit-claude-md-overrides", {"developer": "yes"})
