"""Hermes provider PAL profile (issue #800, SPEC-hermes-plugin-provider IC-1).

Pins the opt-in provider target ``Hermes`` in the four registries plus the
project-config schema enum:

* ``config/ai-providers.yaml`` -> ``providers.Hermes``
* ``config/provider-capabilities.yaml`` -> ``capabilities.Hermes``
* ``config/provider-bootstrap.yaml`` -> ``bootstrap.Hermes``
* ``config/delegation-syntax.yaml`` -> ``delegation_syntax.Hermes``
* ``config/project-config.schema.json`` -> the three provider enum nodes

Scope of the claim: the values are the documented §6a profile. The Hermes seams
are SOURCE-PROVEN only (hermes-agent @6cef38a0); running-installation behaviour
is unmeasured (O19). The profile therefore carries only ``UNVERIFIED`` states,
strictly ``false`` opt-in/mechanics flags and NO model IDs. Nothing in this
module asserts that a Hermes runtime behaves as declared -- those checks are
``[R-O19]`` and belong to the O19 evidence run, not to a test fix.

Run: ``python3 -m pytest tests/test_hermes_provider_pal.py -q``
"""
from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

import pytest
import yaml

_ROOT = Path(__file__).resolve().parent.parent
_CONFIG = _ROOT / "config"

AI_PROVIDERS = _CONFIG / "ai-providers.yaml"
CAPABILITIES = _CONFIG / "provider-capabilities.yaml"
BOOTSTRAP = _CONFIG / "provider-bootstrap.yaml"
DELEGATION_SYNTAX = _CONFIG / "delegation-syntax.yaml"
SCHEMA = _CONFIG / "project-config.schema.json"

PROVIDER = "Hermes"

#: Plugin/role coordinate of the managed project plugin (IC-2/IC-6).
PLUGIN_DIR = ".hermes/plugins"
#: Plugin role-skill coordinate -- the only advertised read surface.
ROLES_COORDINATE = ".hermes/plugins/agent-meta/roles"
#: Generic agent-writer coordinate (review W0b F2): outside the plugin tree.
AGENTS_COORDINATE = ".hermes/agents"

#: Abstract tier vocabulary -- route tiers live here, model IDs never do.
ABSTRACT_TIERS = {"nano", "fast", "balanced", "powerful", "max"}

#: Model-ID shape guard (IC-5/AC-8): a lower-case family name followed by a
#: version number is a model ID, not an abstract tier.
_MODEL_ID_RE = re.compile(r"^[a-z][a-z0-9]*-[0-9]")

#: Provider model families that must never appear in the Hermes block.
_MODEL_FAMILY_RE = re.compile(
    r"\b(claude|gpt|gemini|glm|kimi|sonnet|opus|haiku|llama|mistral)[- ]?\d",
    re.IGNORECASE,
)

#: IC-09 mandatory keys (SPEC-CONTEXT-PROFILES-2026-10-11, Task 0a.5).
_IC09_KEYS = (
    "context_hard_cap_bytes",
    "context_soft_cap_bytes",
    "context_soft_cap_chars",
    "context_soft_cap_lines",
    "roster_in_harness",
    "agents_md_visible_to_subagents",
    "rules_read_channels",
    "skills_discovery_dirs",
    "main_agent_selectable",
    "agents_md_precedence",
    "required_depth",
    "rules_required_suffix",
    "subagent_allowlist_required",
    "read_only_enforcement",
    "strips_html_comments",
    "legacy_artifacts",
    "agent_config_format",
    "surface_verified_state",
)

_SURFACES = {
    "agents", "commands", "skills", "rules", "settings", "mcp",
    "workspace_agents_autoload", "context_file",
}


def _load(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _ai_providers() -> dict:
    return _load(AI_PROVIDERS).get("providers") or {}


def _capabilities() -> dict:
    return _load(CAPABILITIES).get("capabilities") or {}


def _hermes_provider() -> dict:
    entry = _ai_providers().get(PROVIDER)
    assert isinstance(entry, dict), (
        f"config/ai-providers.yaml has no providers.{PROVIDER} entry (IC-1)"
    )
    return entry


def _hermes_caps() -> dict:
    entry = _capabilities().get(PROVIDER)
    assert isinstance(entry, dict), (
        f"config/provider-capabilities.yaml has no capabilities.{PROVIDER} "
        "entry (IC-1)"
    )
    return entry


# ---------------------------------------------------------------------------
# (a) registration in all four files
# ---------------------------------------------------------------------------


def test_provider_registered_in_all_four_files():
    assert PROVIDER in _ai_providers()
    assert PROVIDER in _capabilities()
    assert PROVIDER in (_load(BOOTSTRAP).get("bootstrap") or {})
    assert PROVIDER in (_load(DELEGATION_SYNTAX).get("delegation_syntax") or {})


def test_strict_opt_in_defaults_are_false():
    """Every opt-in flag is a real bool ``false`` (strict-bool reader)."""
    caps = _hermes_caps()
    opt_in = [key for key in caps if key.startswith("hermes-plugin-")]
    assert opt_in, "no hermes-plugin-* flags declared"
    for flag in opt_in:
        assert isinstance(caps[flag], bool), f"{flag} must be a bool"
        assert caps[flag] is False, (
            f"{flag} must default to false (opt-in; AC-1 byte invariance)"
        )


def test_master_flag_and_w0b_components_are_declared():
    caps = _hermes_caps()
    for flag in (
        "hermes-plugin-export",
        "hermes-plugin-skills",
        "hermes-plugin-routes",
        "hermes-plugin-rules",
        "hermes-plugin-hooks",
        "hermes-plugin-mcp",
        "hermes-plugin-project-config",
    ):
        assert flag in caps, f"missing W0b flag {flag}"


# ---------------------------------------------------------------------------
# (b) ai-providers.yaml contract
# ---------------------------------------------------------------------------


def test_provider_locator_values():
    entry = _hermes_provider()
    # Review W0b F2: the generic writer surface (agents_dir) must stay OUTSIDE
    # the managed plugin tree -- `<plugin_dir>/agent-meta` is owned by
    # hermes_plugin.py alone, so an unmanaged `roles/<role>.md` may never land
    # there (not even with every plugin flag off).
    assert entry["agents_dir"] == AGENTS_COORDINATE
    assert entry["agent_ext"] == ".md"
    assert entry["plugin_dir"] == PLUGIN_DIR
    managed_plugin_root = PurePosixPath(PLUGIN_DIR) / "agent-meta"
    agents_dir = PurePosixPath(entry["agents_dir"])
    assert managed_plugin_root not in agents_dir.parents, (
        "agents_dir must not live inside the managed plugin tree"
    )


def test_provider_surface_contract_values():
    entry = _hermes_provider()
    assert entry["surface-version"] == "v1"
    assert entry["agent-discovery"] is False
    assert entry["model-format"] == "{model}"
    transform = entry["agent-transform"]
    assert isinstance(transform, dict)
    assert isinstance(transform["tools-format"], str)
    assert transform["tool-name-map"] == {}
    assert transform["reject-fields"] == []


def test_provider_no_optional_surfaces():
    entry = _hermes_provider()
    assert entry["has_rules"] is False
    assert entry["has_hooks"] is False
    assert entry["has_commands"] is False
    assert entry["has_settings"] is False
    assert entry["capabilities"] == ["skills", "context-embedded-rules"]


def test_provider_repo_context_file_contract():
    """Hermes reads AGENTS.md as project context (#1701).

    Runtime read is unmeasured (surface_verified_state.context_file stays
    UNVERIFIED, R-O19), but the sync must target AGENTS.md (not null).
    """
    entry = _hermes_provider()
    assert entry["context_file"] == "AGENTS.md"
    assert entry["context_template"] == "templates/configs/AGENTS.project-template.md"
    assert entry["personal_agents_file"] is False


def test_q29_keys_are_declared_in_the_capability_entry():
    """Q29/IC-09 keys have exactly ONE source: provider-capabilities.yaml.

    The provider-entry schema rejects unknown keys by design; duplicating
    ``rules_read_channels``/``roster_in_harness``/``surface_verified_state`` in
    ai-providers.yaml could only drift from the IC-09 consumer data.
    """
    caps = _hermes_caps()
    assert caps["rules_read_channels"] == []
    assert caps["roster_in_harness"] is False
    states = caps["surface_verified_state"]
    assert set(states) == _SURFACES
    assert set(states.values()) == {"UNVERIFIED"}, (
        "the Hermes surface is unmeasured (O19) -- every state is UNVERIFIED"
    )
    assert not {
        "rules_read_channels", "roster_in_harness", "surface_verified_state",
    } & set(_hermes_provider())


# ---------------------------------------------------------------------------
# (c) provider-capabilities.yaml contract (§6a)
# ---------------------------------------------------------------------------


def test_provider_wide_capabilities():
    caps = _hermes_caps()
    assert caps["skills"] is True
    assert caps["artifact-validation"] is True
    assert caps["artifact-validation-reason"] is None
    assert caps["mcp-remote-transport"] == "url"
    assert caps["subagent_dispatch"] is False
    assert caps["parallel_execution"] is False
    assert caps["file_based_agents"] is False
    assert caps["text_mentions"] is False
    assert caps["hooks"] is False
    assert caps["commands"] is False
    assert caps["runtime_gate"] == "advisory"
    assert caps["supports-permission-deny"] is False
    assert caps["route_intent_tool"] is False
    assert caps["ask_user_tool"] is False
    assert caps["subagent-shell"] is False
    assert caps["subagent-shell-verified-state"] == "UNVERIFIED"
    assert caps["worker_control_tools"] == []
    assert caps["fanout_mechanism"] == "sequential-fallback"
    assert caps["barrier_collect"] is False
    assert caps["structured_handoff"] is False
    assert caps["handoff_format"] == "json"


def test_runtime_model_override_structure():
    declaration = _hermes_caps()["runtime_model_override"]
    assert declaration["supported"] is False
    assert declaration["verified_state"] == "UNVERIFIED"
    assert declaration["tool_param"] is None
    assert declaration["value_kind"] is None
    assert declaration["token_map"] == {}
    assert declaration["probe_ref"] is None


def test_topology_structures():
    caps = _hermes_caps()
    assert caps["topology_support"] == {
        "primary": False, "subagent": False, "hybrid": False,
    }
    assert caps["topology_degrade"] == {
        "primary": "subagent", "subagent": "sequential-text", "hybrid": "subagent",
    }
    assert caps["orchestrator_instances"] == {
        "multiple": False, "reason": "parallel_execution: false",
    }
    assert caps["topology_verified_state"] == {
        "primary": "UNVERIFIED",
        "subagent": "UNVERIFIED",
        "hybrid": "UNVERIFIED",
        "multiple": "UNVERIFIED",
    }


def test_ic09_keys_present_and_typed():
    caps = _hermes_caps()
    missing = [key for key in _IC09_KEYS if key not in caps]
    assert not missing, f"missing IC-09 keys: {missing}"
    assert caps["skills_discovery_dirs"] == [ROLES_COORDINATE]
    assert caps["rules_read_channels"] == []
    assert caps["main_agent_selectable"] is False
    assert caps["agents_md_precedence"] in {"concatenate", "nearest"}
    assert caps["required_depth"] >= 2
    assert caps["read_only_enforcement"] in {
        "tools", "permission-map", "sandbox", "none",
    }
    assert caps["agent_config_format"] in {"toml", "yaml", "json", "markdown", None}
    states = caps["surface_verified_state"]
    assert set(states) == _SURFACES
    assert set(states.values()) == {"UNVERIFIED"}


# ---------------------------------------------------------------------------
# (d) no model IDs anywhere in the Hermes profile
# ---------------------------------------------------------------------------


def _hermes_blocks() -> dict[str, object]:
    return {
        "providers.Hermes": _hermes_provider(),
        "capabilities.Hermes": _hermes_caps(),
        "bootstrap.Hermes": _load(BOOTSTRAP)["bootstrap"][PROVIDER],
        "delegation_syntax.Hermes": _load(DELEGATION_SYNTAX)["delegation_syntax"][PROVIDER],
    }


def _walk_strings(value, path=""):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _walk_strings(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk_strings(item, f"{path}[{index}]")


@pytest.mark.parametrize("label", sorted(_hermes_blocks()))
def test_no_model_id_pattern_in_hermes_profile(label):
    block = _hermes_blocks()[label]
    offenders = [
        (path, text)
        for path, text in _walk_strings(block)
        if _MODEL_ID_RE.match(text.strip())
    ]
    assert not offenders, (
        f"{label} contains model-ID-shaped values: {offenders} (AC-8: only "
        "abstract tiers, no model IDs)"
    )


@pytest.mark.parametrize("label", sorted(_hermes_blocks()))
def test_no_model_family_name_in_hermes_profile(label):
    block = _hermes_blocks()[label]
    offenders = [
        (path, text)
        for path, text in _walk_strings(block)
        if _MODEL_FAMILY_RE.search(text)
    ]
    assert not offenders, (
        f"{label} names a provider model family: {offenders} (AC-8)"
    )


def test_delegation_route_tier_vocabulary_only():
    """Any tier-like value in the delegation block stays in the abstract set."""
    block = _load(DELEGATION_SYNTAX)["delegation_syntax"][PROVIDER]
    for key in ("bootstrap", "tool_preamble"):
        assert key in block
    assert block["bootstrap"] == "file-based"
    assert block["tool_preamble"] == "false"
    assert block["auto_parallel"] is False
    notation = block["pipeline_notation"]
    for key in (
        "task_fmt", "mention_fmt", "loop_start", "loop_item", "parallel_start",
        "parallel_item", "fanout_start", "fanout_item", "conditional_start",
        "conditional_item", "sequential_start", "sequential_item",
    ):
        assert isinstance(notation.get(key), str), f"pipeline_notation.{key}"
    # No parallel promise: the capability data denies parallel execution. The
    # marker set mirrors scripts/lib/consistency/fanout_contracts.py so the
    # test and the consistency check agree on "reads sequential".
    sequential_markers = (
        "nacheinander", "der reihe nach", "sequenziell", "sequential",
        "sequentially",
    )

    def _reads_sequential(text: str) -> bool:
        lowered = text.lower()
        return any(marker in lowered for marker in sequential_markers)

    for key in ("parallel_start", "fanout_start"):
        assert _reads_sequential(notation[key]), (
            f"pipeline_notation.{key} must carry a sequential formulation "
            "(parallel_execution: false)"
        )
    assert _reads_sequential(block["fanout"])
    assert _reads_sequential(block["parallel_group"])


def test_bootstrap_contract():
    block = _load(BOOTSTRAP)["bootstrap"][PROVIDER]
    assert block["mechanism"] == "file-based"
    assert block["action"] == "none"
    assert block["marker_id"] == PROVIDER
    assert block["context_file"] is None
    assert block["instructions_mode"] == "static"
    assert isinstance(block["description"], str) and block["description"]


# ---------------------------------------------------------------------------
# (e) schema enum
# ---------------------------------------------------------------------------


def test_schema_provider_enums_contain_hermes():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    properties = schema["properties"]
    for path in (
        ("ai-provider",),
        ("default-provider",),
        ("ai-providers", "items"),
    ):
        node = properties
        for step in path:
            node = node[step]
        assert PROVIDER in node["enum"], (
            f"schema {'/'.join(path)} enum is missing {PROVIDER}"
        )


def test_schema_enum_matches_registry():
    """The enum is generated from the registry -- no drift, no manual list."""
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    declared = set(_ai_providers()) | set(_capabilities())
    for node in (
        schema["properties"]["ai-provider"],
        schema["properties"]["default-provider"],
        schema["properties"]["ai-providers"]["items"],
    ):
        assert set(node["enum"]) == declared


# ---------------------------------------------------------------------------
# (f) no invented verification / no ../../@ markers escalation
# ---------------------------------------------------------------------------


def test_no_verified_state_claims():
    """A source-proven seam is not a runtime proof: no VERIFIED-* state."""
    caps = _hermes_caps()
    states = list(caps["surface_verified_state"].values())
    states += list(caps["topology_verified_state"].values())
    assert all(state == "UNVERIFIED" for state in states), (
        "Hermes states must stay UNVERIFIED until O19 evidence exists"
    )


def test_runtime_assumption_is_marked():
    """The runtime-dependent profile is marked `[R-O19]` where it is declared."""
    text = AI_PROVIDERS.read_text(encoding="utf-8")
    hermes_section = text.split("  Hermes:", 1)
    assert len(hermes_section) == 2, "no Hermes block in config/ai-providers.yaml"
    assert "[R-O19]" in hermes_section[1].split("# Provider-agnostic model", 1)[0]


def test_abstract_tier_vocabulary_is_the_documented_one():
    assert ABSTRACT_TIERS == {"nano", "fast", "balanced", "powerful", "max"}


def test_all_providers_constant_covers_hermes():
    """``tests.conftest.ALL_PROVIDERS`` is registry-derived (no local list).

    W0b-T2 requires the derivation to pick Hermes up without a conftest edit:
    the parametrised provider matrix must run over ten providers.
    """
    from tests.conftest import ALL_PROVIDERS

    assert PROVIDER in ALL_PROVIDERS
    assert len(ALL_PROVIDERS) == 10
