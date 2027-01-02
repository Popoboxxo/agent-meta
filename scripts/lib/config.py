"""Config loading, validation, variable building and substitution."""
from __future__ import annotations

import copy
import io
import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .agents import (
    _source_layer,
    build_agent_hints,
    build_agent_table,
    build_routing_tool_definitions_for_providers,
)
from .artifact_locations import (
    ArtifactLocationsError,
    CLASS_REGISTRY,
    artifact_mode_flags,
    load_presets,
    resolve_artifact_locations,
    resolve_se_projection,
    validate_kind,
    validate_naming,
    validate_path,
    validate_preset,
    validate_scratch_sources,
    validate_subdir,
)
from .context_profile import (
    context_profile_log_lines,
    context_profile_provider_variables,
    resolve_context_profile,
)
from .io import SyncError, _load_yaml_or_json, load_yaml_file, yaml_safe_load
from .log import SyncLog
from .variables import (  # re-exported for callers/tests (Issue #565)
    _effective_topology_flags,
    _parse_gitmodules,
    _instance_flags,
    _orch_mode_flags,
    _resolve_orch_mode,
    _subagent_permission_flags,
    _topology_flags,
    _VALID_SUBAGENT_PERMISSION_MODES,
    derive_agent_meta_repo,
    normalize_subagent_permission_mode,
    render_worker_control_tools,
    repo_containment_variables,
    strip_inactive_conditional_blocks,  # noqa: F401
    substitute,  # noqa: F401
)
from .active_set import ActiveSet, active_set_variables, compute_active_set
from .approval import VALID_MODES, resolve_approval_mode
from .frontmatter import collect_sources
from .subagent_permissions import (
    missing_tools_roles,
    render_subagent_permission_block,
    resolve_effective_subagent_permission_mode,
)
from .test_environments import (
    build_test_environment_variables,
    validate_test_environments,
)
from .pipelines import (
    PIPELINES_EFFECTIVE_KEY,
    apply_overrides,
    check_pipeline_config,
    filter_pipelines_by_active_set,
    format_pipeline_drop,
    build_pipeline_variables,
    generate_pipeline_match_table,
    is_valid_pipeline_name,
    load_quality_pipelines,
    lost_security_selections,
    pipeline_config_notices,
    pipeline_var_stem,
    validate_pipelines,
)
from .analysis import FileAffinityAnalyzer, analyze_project
from .consistency.placeholders import _BUILTIN_VARS
from .consistency.report import Finding, Severity
from .context_templates.builder import TemplateBuilder
from .conventions import (
    RENDERED_CONVENTIONS_DOMAINS,
    render_convention_block,
    resolve_conventions,
)
from .platform import apply_platform_variable_cascade
from .delegation_table import (
    exclude_name_only,
    get_active_agents_data,
    get_intent_routing_table,
)
from .dod import (
    resolve_dod,
    resolve_dod_preset_name,
    resolve_spec_plan_bundle,
)
from .providers import (
    build_provider_routing,
    load_provider_capabilities,
    load_providers_config,
    provider_has_capability,
    registered_provider_names,
    resolve_providers,
    validate_provider_registry,
)
from .reflection import (
    apply_project_overrides,
    load_project_overrides,
    load_reflection_pairs,
)
from .containment_extra_roots import extra_roots_config_error
from .repo_containment import (
    TMP_SINK_CLEANUP_MODES,
    TmpSinkError,
    default_repo_containment_block,
    resolve_sink_absolute,
    system_temp_root,
    temp_root_error,
    tmp_sink_location_error,
    tmp_sink_path_error,
)
from .routing_manifest import (
    ROUTING_MODEL_KEY,
    RoutingModel,
    resolve_routing_model,
)
from .routing_text import _shown
from .tier_mapping import (  # noqa: F401 - DEFAULT_TASK_SIZE_LIMITS re-exported
    DEFAULT_TASK_SIZE_LIMITS,
    task_size_limits,
)
from .roles import (
    build_role_map,
    load_roles_config,
    resolve_activation_gates,
    resolve_local_delegation,
    resolve_local_workers,
)

try:
    import yaml as _yaml
    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False

try:
    import jsonschema as _jsonschema
    _JSONSCHEMA_AVAILABLE = True
except ImportError:
    _JSONSCHEMA_AVAILABLE = False


#: Framework default for the ``payload.t`` (task line) length in characters.
#: Single source of truth (issue #812): rendered as ``{{A2A_T_SIZE_LIMIT}}`` by
#: ``_build_orch_variables`` and used by
#: ``DelegationSyntaxEngine.validate_envelope`` as the fallback limit. Mirrored
#: by ``maxLength`` in ``schemas/a2a-handoff.schema.json`` and
#: ``schemas/handoffs/task-spec.schema.json`` (a test locks the values together).
DEFAULT_A2A_T_SIZE_LIMIT = 300

#: Single source for the ``max-parallel-agents`` default (schema default 2)
#: and its ceiling (schema maximum 5). Consumers that resolve the value
#: without a config object — e.g. the plan parallel-matrix check (#1004) —
#: import these instead of duplicating the literals.
DEFAULT_MAX_PARALLEL_AGENTS = 2
MAX_PARALLEL_AGENTS_CEILING = 5

#: Content-based dedupe for the ``! Config validation warnings`` block.
#: Sync validation runs the config check more than once (issue #321), so the
#: *identical* warnings must appear at most once. Unlike a boolean latch, this
#: is keyed to the exact (config path, warning signature): a different config
#: or a different error set still emits its warnings. This matters for
#: long-lived processes (admin-server, multi-project sync in one interpreter)
#: where a global "already emitted" flag would silently drop all later
#: diagnostics. The lock makes the check-then-add atomic for concurrent
#: ``load_config`` callers.
_EMITTED_VALIDATION_WARNINGS: set = set()
_VALIDATION_WARNINGS_LOCK = threading.Lock()


def resolve_a2a_t_size_limit(config: dict) -> int:
    """Resolve ``orchestrator.handoff.t-size-limit`` (default 300, floor 1).

    Provider-agnostic single source of truth for the ``payload.t`` ceiling:
    both the ``{{A2A_T_SIZE_LIMIT}}`` template variable and the A2A envelope
    validator derive from this value. Non-integer / boolean values fall back to
    :data:`DEFAULT_A2A_T_SIZE_LIMIT` instead of leaking a wrong type.
    """
    orch_config = config.get("orchestrator", {}) if isinstance(config, dict) else {}
    handoff_cfg = orch_config.get("handoff", {}) if isinstance(orch_config, dict) else {}
    if isinstance(handoff_cfg, dict):
        raw = handoff_cfg.get("t-size-limit", DEFAULT_A2A_T_SIZE_LIMIT)
    else:
        raw = DEFAULT_A2A_T_SIZE_LIMIT
    if not isinstance(raw, int) or isinstance(raw, bool):
        return DEFAULT_A2A_T_SIZE_LIMIT
    return max(1, raw)


#: Single source of truth for the ``orchestrator.delegation`` granularity
#: defaults (D5/D9, SPEC-local-model-routing IC-2):
#: ``task-sizes`` thresholds (XL ``None`` = unlimited; DEFAULT_TASK_SIZE_LIMITS
#: lives in tier_mapping and is re-exported above), the optional per-dispatch
#: file cap (``None`` = off) and the local file cap (default 1, one file per
#: local dispatch).
DEFAULT_MAX_FILES_PER_DISPATCH: int | None = None
DEFAULT_LOCAL_MAX_FILES: int = 1
#: D10: runtime local-delegation instructions are ON by default.
DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS: bool = True

#: D11 spawn limits: the nine model classes (three source pool classes and six
#: tier classes) and their built-in default matrix (``None`` = unlimited /
#: disabled: unlimited ``max-total`` or no class cap for ``max-parallel``).
SPAWN_LIMIT_CLASSES: tuple[str, ...] = (
    "local", "free", "preferred",
    "nano", "fast", "balanced", "powerful", "max", "ultra",
)
DEFAULT_SPAWN_LIMITS: dict[str, dict[str, int | None]] = {
    "local": {"max-parallel": 1, "max-total": 1},
    "free": {"max-parallel": 4, "max-total": None},
    "preferred": {"max-parallel": 3, "max-total": 4},
    "nano": {"max-parallel": 4, "max-total": None},
    "fast": {"max-parallel": 4, "max-total": None},
    "balanced": {"max-parallel": 3, "max-total": 4},
    "powerful": {"max-parallel": 1, "max-total": 2},
    "max": {"max-parallel": 1, "max-total": 1},
    "ultra": {"max-parallel": 1, "max-total": 1},
}
_SPAWN_LIMIT_KEYS: tuple[str, ...] = ("max-parallel", "max-total")

_TASK_SIZE_CLASSES: tuple[str, ...] = ("S", "M", "L", "XL")
_LOCAL_ON_ZERO_WRITE_VALUES: tuple[str, ...] = ("block", "escalate")
_LOCAL_DELEGATION_MODES: tuple[str, ...] = ("off", "allowlist", "all-workers")


def resolve_delegation_limits(config: dict) -> dict:
    """Resolve ``orchestrator.delegation`` granularity limits defensively.

    Returns ``{"task-sizes": {"S", "M", "L", "XL"},
    "max-files-per-dispatch": int | None, "local-max-files": int}``. Missing
    keys fall back to the defaults; any malformed/non-mapping value falls back
    to the default for that key. Never raises — load-time validation
    (``_validate_delegation``) owns hard errors.
    """
    orchestrator = config.get("orchestrator") if isinstance(config, dict) else None
    delegation = orchestrator.get("delegation") if isinstance(orchestrator, dict) else None
    if not isinstance(delegation, dict):
        delegation = {}

    sizes: dict = task_size_limits(config)

    raw_cap = delegation.get("max-files-per-dispatch", DEFAULT_MAX_FILES_PER_DISPATCH)
    if raw_cap is None:
        max_files = None
    elif isinstance(raw_cap, int) and not isinstance(raw_cap, bool) and raw_cap >= 1:
        max_files = raw_cap
    else:
        max_files = DEFAULT_MAX_FILES_PER_DISPATCH

    raw_local = delegation.get("local-max-files", DEFAULT_LOCAL_MAX_FILES)
    if isinstance(raw_local, int) and not isinstance(raw_local, bool) and raw_local >= 1:
        local_max_files = raw_local
    else:
        local_max_files = DEFAULT_LOCAL_MAX_FILES

    return {
        "task-sizes": sizes,
        "max-files-per-dispatch": max_files,
        "local-max-files": local_max_files,
    }


def _declared_spawn_limits(config: object) -> dict | None:
    """Return the declared ``orchestrator.delegation.spawn-limits`` mapping.

    Global project scope only (no ``provider-overrides``). Returns ``None``
    when the config, orchestrator, delegation or spawn-limits block is absent
    or not a mapping; never raises.
    """
    if not isinstance(config, dict):
        return None
    orchestrator = config.get("orchestrator")
    if not isinstance(orchestrator, dict):
        return None
    delegation = orchestrator.get("delegation")
    if not isinstance(delegation, dict):
        return None
    spawn_limits = delegation.get("spawn-limits")
    return spawn_limits if isinstance(spawn_limits, dict) else None


def _spawn_limits_configured(config: object) -> bool:
    """True iff ``orchestrator.delegation.spawn-limits`` is present + mapping."""
    return _declared_spawn_limits(config) is not None


def resolve_max_parallel_agents(config: dict) -> int:
    """Resolve the effective global ``max-parallel-agents`` ceiling (D11).

    Top-level ``max-parallel-agents`` (default 2, allowed 1..5). Absent,
    explicit ``null`` or malformed values fall back to
    :data:`DEFAULT_MAX_PARALLEL_AGENTS`; a value above
    :data:`MAX_PARALLEL_AGENTS_CEILING` is clamped to the ceiling defensively
    (load-time validation rejects it with ``max-parallel-agents.invalid``).
    Never raises.
    """
    if not isinstance(config, dict):
        return DEFAULT_MAX_PARALLEL_AGENTS
    raw = config.get("max-parallel-agents", DEFAULT_MAX_PARALLEL_AGENTS)
    if not isinstance(raw, int) or isinstance(raw, bool):
        return DEFAULT_MAX_PARALLEL_AGENTS
    if raw < 1:
        return DEFAULT_MAX_PARALLEL_AGENTS
    if raw > MAX_PARALLEL_AGENTS_CEILING:
        return MAX_PARALLEL_AGENTS_CEILING
    return raw


def resolve_spawn_limits(config: dict) -> dict[str, dict[str, int | None]]:
    """Resolve ``orchestrator.delegation.spawn-limits`` per class (D11).

    Returns all nine :data:`SPAWN_LIMIT_CLASSES` with
    ``{"max-parallel": int | None, "max-total": int | None}``. A missing
    block/class/key yields the built-in :data:`DEFAULT_SPAWN_LIMITS` value;
    an explicit ``null`` stays ``None`` (unlimited/disabled — never replaced
    by the default); an explicit integer >= 1 overrides; malformed values
    fall back to the default for that key. Unknown classes/subkeys are
    ignored; never raises — load-time validation owns hard errors.
    """
    resolved: dict[str, dict[str, int | None]] = {
        class_name: dict(DEFAULT_SPAWN_LIMITS[class_name])
        for class_name in SPAWN_LIMIT_CLASSES
    }
    declared = _declared_spawn_limits(config)
    if declared is None:
        return resolved
    for class_name in SPAWN_LIMIT_CLASSES:
        if class_name not in declared:
            continue
        class_cfg = declared[class_name]
        if not isinstance(class_cfg, dict):
            continue
        for key in _SPAWN_LIMIT_KEYS:
            if key not in class_cfg:
                continue
            raw = class_cfg[key]
            if raw is None:
                resolved[class_name][key] = None
            elif (
                isinstance(raw, int)
                and not isinstance(raw, bool)
                and raw >= 1
            ):
                resolved[class_name][key] = raw
    return resolved


def resolve_effective_spawn_limits(
    config: dict,
) -> dict[str, dict[str, int | None]]:
    """Resolve effective per-class spawn limits (D11).

    ``max-parallel = min(resolve_max_parallel_agents(config), class cap)``
    where an explicit ``null`` class cap uses the global ceiling; the result
    is always an ``int >= 1`` bounded by the effective global ceiling.
    ``max-total`` is returned unchanged (``int | None``; ``None`` = unlimited).
    Never raises.
    """
    resolved = resolve_spawn_limits(config)
    ceiling = resolve_max_parallel_agents(config)
    effective: dict[str, dict[str, int | None]] = {}
    for class_name in SPAWN_LIMIT_CLASSES:
        class_cfg = resolved[class_name]
        class_cap = class_cfg["max-parallel"]
        parallel = ceiling if class_cap is None else min(ceiling, class_cap)
        effective[class_name] = {
            "max-parallel": max(1, parallel),
            "max-total": class_cfg["max-total"],
        }
    return effective


def _spawn_limit_value_state(class_cfg: dict, key: str) -> tuple[str, int | None]:
    """Classify one configured spawn-limit value defensively.

    Returns ``(state, value)`` where state is ``"default"`` (key absent),
    ``"null"`` (explicit ``null``), ``"configured"`` (int >= 1) or
    ``"invalid"`` (malformed, resolver falls back to the default).
    """
    if key not in class_cfg:
        return "default", None
    raw = class_cfg[key]
    if raw is None:
        return "null", None
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 1:
        return "configured", raw
    return "invalid", None


def _render_spawn_limits_block(config: dict) -> str:
    """Render ``ORCH_SPAWN_LIMITS_BLOCK`` from ``resolve_effective_spawn_limits``.

    Single render source for the D11 spawn-limit prompt contract: all nine
    classes with effective values, configured/clamped notes, classification
    precedence, worker-only scope, tracker counters and stop rule. Global
    project scope (no provider variation); numbers are never hardcoded in the
    template prose.
    """
    resolved = resolve_spawn_limits(config)
    effective = resolve_effective_spawn_limits(config)
    ceiling = resolve_max_parallel_agents(config)
    declared = _declared_spawn_limits(config) or {}
    lines = [
        "Spawn-Limits (per model class; global `orchestrator.delegation.spawn-limits`; "
        "soft token-burn protection / Convention boundary — no runtime interception, "
        "no hard quota, no config write at runtime):",
        f"- Global max-parallel-agents ceiling: {ceiling} (absolute parallelism "
        "ceiling; effective class max-parallel = min(global ceiling, class cap); "
        "class caps above the ceiling are allowed in config but clamped; explicit "
        "null class max-parallel = no class cap and uses the global ceiling).",
        "- Effective per-class limits (global project scope; missing class/key = "
        "built-in default; explicit null max-total = unlimited):",
    ]
    for class_name in SPAWN_LIMIT_CLASSES:
        class_cfg = declared.get(class_name)
        class_cfg = class_cfg if isinstance(class_cfg, dict) else {}
        eff_parallel = effective[class_name]["max-parallel"]
        eff_total = effective[class_name]["max-total"]
        parallel_state, _ = _spawn_limit_value_state(class_cfg, "max-parallel")
        total_state, _ = _spawn_limit_value_state(class_cfg, "max-total")
        default_parallel = DEFAULT_SPAWN_LIMITS[class_name]["max-parallel"]

        if parallel_state == "null":
            parallel_text = (
                f"max-parallel={eff_parallel} (explicit null = no class cap; "
                f"uses global ceiling {ceiling})"
            )
        elif parallel_state == "configured":
            configured_parallel = resolved[class_name]["max-parallel"]
            if configured_parallel > ceiling:
                parallel_text = (
                    f"max-parallel={eff_parallel} (configured cap "
                    f"{configured_parallel}, clamped to global ceiling {ceiling})"
                )
            else:
                parallel_text = (
                    f"max-parallel={eff_parallel} (configured class cap)"
                )
        elif parallel_state == "invalid":
            parallel_text = (
                f"max-parallel={eff_parallel} (built-in default; malformed "
                "configured value ignored)"
            )
        elif default_parallel is not None and default_parallel > ceiling:
            parallel_text = (
                f"max-parallel={eff_parallel} (default class cap "
                f"{default_parallel}, clamped to global ceiling {ceiling})"
            )
        else:
            parallel_text = f"max-parallel={eff_parallel} (default)"

        total_value = "unlimited" if eff_total is None else str(eff_total)
        if total_state == "configured":
            total_text = f"max-total={total_value} (configured)"
        elif total_state == "null":
            total_text = f"max-total={total_value} (explicit null = unlimited)"
        elif total_state == "invalid":
            total_text = (
                f"max-total={total_value} (built-in default; malformed "
                "configured value ignored)"
            )
        else:
            total_text = f"max-total={total_value} (default)"
        # Nested under the "Effective per-class limits" parent bullet so the
        # rendered class rows are not top-level ``- <source>:`` pool items:
        # a doc row such as ``- preferred: max-parallel=…`` must not satisfy an
        # anchored ``^- preferred: `` pool-line grep (e.g. scenario 109 under
        # ``ignore-preferred: true``). The 2-space indent matches the existing
        # nested-list style (see the §4b sub-bullets in the orchestrator template).
        lines.append(f"  - {class_name}: {parallel_text}, {total_text}")

    lines.extend([
        "- Classification (single class per worker dispatch; classify before "
        "dispatch): explicit local path (local-workers, model: local / "
        "model-override-all.<P>: local, allowed dynamic local policy pick, D10 "
        "runtime local instruction with local model/source, source=\"local\") -> "
        "local; else source pool free -> preferred -> local (source wins over "
        "tier; a preferred model mapped to the powerful tier -> preferred); else "
        "tier class/token alias (haiku -> fast, sonnet -> balanced, opus -> "
        "powerful) or highest-cost mapped tier (ultra > max > powerful > "
        "balanced > fast > nano); unclassified -> balanced (never exempt). Input "
        "precedence: source=\"local\"/local token first, else model ID; role only "
        "resolves static worker paths; a configured dynamic local-delegation "
        "policy alone never yields local.",
        "- Scope: worker dispatches only. The orchestrator spawn "
        "`main_chat -> orchestrator` is NOT a SPAWN_COUNTS entry and is never "
        "limit-checked (classification for role=\"orchestrator\" is informational "
        "only). Every worker dispatch counts, including retries, re-dispatches "
        "and D9 escalate dispatches under the target model's class; D3/D8/D10 "
        "local dispatches count under `local`.",
        "- Assignment: one assignment = one orchestrator run from the user "
        "request to the final answer across all waves/turns/barriers; counters "
        "survive turns/resume of the same assignment and reset only on a new "
        "user assignment (new user request/session).",
        "- Tracker/checkpoint counters: `SPAWN_COUNTS: "
        "<class>=<n>/<max-total|unlimited>` per class (assignment-scoped) and "
        "in-flight per class `SPAWN_INFLIGHT: <class>=<n>` (or derived from "
        "status-table `in_progress` rows carrying `spawn-class=<class>`). "
        "Increment at dispatch: SPAWN_COUNTS[class]++ and "
        "SPAWN_INFLIGHT[class]++; decrement SPAWN_INFLIGHT[class] only on the "
        "terminal report/barrier when the row leaves `in_progress`. Retries and "
        "re-dispatches are new spawns and increment SPAWN_COUNTS again.",
        "- Pre-dispatch check: per-class effective max-parallel = "
        "min(MAX_PARALLEL_AGENTS, class cap) (explicit null = global ceiling); "
        "max-total per assignment. Split into waves when concurrency would "
        "exceed a class max-parallel; never dispatch a spawn that exceeds "
        "max-total.",
        "- Exceed rule (never silent, never looped): default = stop and tell "
        "the user (no silent continue, no config write, no auto-increase, no "
        "retry, no loop). Blocker names class, counter/limit and planned "
        "target, and offers options: another non-exhausted class/role, a new "
        "assignment (resets counters), or the user raises/removes "
        "orchestrator.delegation.spawn-limits.<class>.max-parallel|max-total or "
        "sets it to null. For max-parallel: split into waves; if simultaneous "
        "over-cap parallelism is explicitly demanded, stop and tell the user. "
        "When the §11 ask channel is available the stop notice may be one "
        "single question; never auto-proceed without a user reply.",
        "- Audit: record spawn-class=<class> (<source|tier|default>) and "
        "`spawn-limit: <class> blocked (...)` / `spawn-limit: <class> split "
        "(...)` in the tracker/audit.",
    ])
    return "\n".join(lines)


def _resolve_global_on_zero_write(orchestrator: object) -> str:
    """Global-scope effective ``on-zero-write`` enum (default ``block``)."""
    if not isinstance(orchestrator, dict):
        return "block"
    block = orchestrator.get("local-delegation")
    if not isinstance(block, dict):
        return "block"
    raw = block.get("on-zero-write")
    if isinstance(raw, str) and raw in _LOCAL_ON_ZERO_WRITE_VALUES:
        return raw
    return "block"


def _local_delegation_configured(config: object) -> bool:
    """True when any declared scope enables ``local-delegation``/local workers.

    Global or any provider-scope ``local-delegation.mode`` is non-off, or any
    provider scope sets ``local-workers: true`` (IC-5 base flag).
    """
    if not isinstance(config, dict):
        return False
    orchestrator = config.get("orchestrator")
    if not isinstance(orchestrator, dict):
        return False
    global_block = orchestrator.get("local-delegation")
    if (
        isinstance(global_block, dict)
        and global_block.get("mode") in _LOCAL_DELEGATION_MODES
        and global_block.get("mode") != "off"
    ):
        return True
    overrides = orchestrator.get("provider-overrides")
    if not isinstance(overrides, dict):
        return False
    for provider_block in overrides.values():
        if not isinstance(provider_block, dict):
            continue
        if provider_block.get("local-workers") is True:
            return True
        block = provider_block.get("local-delegation")
        if (
            isinstance(block, dict)
            and block.get("mode") in _LOCAL_DELEGATION_MODES
            and block.get("mode") != "off"
        ):
            return True
    return False


# Top-level fields with a meaningful default value.
# Each entry: field_name -> (default_value, description)
# Schema-driven defaults take precedence; these are fallbacks for fields
# that don't have defaults in project-config.schema.json.
_CONFIG_FIELD_DEFAULTS: dict = {
    # "agent-meta-version" is intentionally NOT hardcoded here — it is derived
    # from the VERSION file via config_field_defaults() (issue #731) so the
    # default can never drift behind the framework version again.
    "rules-preset": "default",
    "dod-preset": "rapid-prototyping",
    "speech-mode": "full",
    "tier-preset": "Normal",
    "se-focus": False,
    "max-parallel-agents": DEFAULT_MAX_PARALLEL_AGENTS,
}

_CONFIG_FIELD_DESCRIPTIONS: dict = {
    "agent-meta-version": "Version of agent-meta used to generate this config",
    "rules-preset": "Which rules are active: default (all), minimal (situational off), silent (only essentials)",
    "dod-preset": "Definition of Done rigor: rapid-prototyping, standard, full, strict",
    "speech-mode": "Agent verbosity: full, short, caveman, asozial, business, submissive, etc.",
    "tier-preset": "Model tier budget: Cheap, Normal, Advanced, Expensive, Expensive as Hell",
    "se-focus": "Systems Engineering mode: stricter validation, formal traceability",
    "max-parallel-agents": "Maximum number of parallel agent spawns (1-5)",
}

# Preset keys resolved through the platforms: cascade at runtime
# (platform.resolve_preset_name via resolve_dod_preset_name/resolve_conventions).
# fill_defaults() must NEVER persist these: writing the raw schema default
# (dod-preset "full") into project.yaml on the first sync would shadow the
# cascade on every later sync -- the resolver already has a clean runtime
# fallback and needs no persisted value (PR #709 finding 1).
_CASCADE_MANAGED_PRESET_KEYS = frozenset({"dod-preset", "conventions-preset"})

# Preset/flag defaults that only an explicit `--fill-defaults`/`--init` may
# materialize. A plain sync auto-fill leaves them virtual: they resolve
# through the runtime fallbacks (`config_field_defaults`, platforms cascade),
# and persisting them on every sync would rewrite third-party project.yaml
# files (issues #1074, #1092). `repo_containment` and `project.short` are
# deliberately NOT in this set — they are structural and must be visible.
_SYNC_SKIPPED_DEFAULT_KEYS = frozenset({
    "rules-preset",
    "speech-mode",
    "tier-preset",
    "se-focus",
    "max-parallel-agents",
    "debug-mode",
    "allow-committed-secrets",
    # #1187: regression guard for a future generic nested-default materialization.
    # The section has no top-level default; its meaningful values (orchestrator-roles,
    # pointer-text) must never be persisted by a plain sync.
    "project-context-injection",
    # #1609: the model catalog hotload opt-in stays virtual. Materializing it
    # would rewrite every existing project.yaml on the next sync (the default is
    # false, and the writer gates on `is True` at runtime anyway).
    "model-catalog-hotload",
})

# dod sub-fields with defaults (mirrors the "full" preset in dod-presets.config.yaml)
_DOD_FIELD_DEFAULTS: dict = {
    "req-traceability": True,
    "tests-required": True,
    "codebase-overview": True,
    "security-audit": False,
    "ai-security-review": False,
    "prompt-governance": False,
    "lifecycle-ownership": False,
    "se-required": "false",
}

# Fallback values for variables that MUST always resolve, even in a minimal
# hand-written project.yaml that never ran the interactive `--setup` wizard
# (issue #733). They are applied as `setdefault` AFTER the project's own
# `variables:` entries are loaded, so an explicit project value always wins.
#
# The five language variables mirror the framework's own Sprachregeln table
# (AGENTS.md): user communication/input German, external docs English, internal
# docs German, code/commits English. Without them the always-copied
# rules/1-generic/language.md and commit-conventions.md shipped literal
# `{{COMMUNICATION_LANGUAGE}}` tokens to every consumer project.
#
# PROJECT_GOAL / PROJECT_LANGUAGES / CODE_CONVENTIONS get an empty-string
# fallback so agent personas render a blank field instead of a leaked
# placeholder; PROJECT_GOAL is additionally re-derived from PROJECT_DESCRIPTION
# below when one is available.
#
# Issue #1683: the two command aliases (TEST_COMMAND is rendered by the context
# metadata/release templates, TEST_COMMANDS by the tester/documenter templates),
# PROJECT_DESCRIPTION and RELEASE_CUSTOM_CHECKLIST_BLOCK are standard variables
# of a minimal project set. They fall back to explicit, self-documenting markers
# instead of empty strings or leaked tokens: a minimal hand-written
# project.yaml must neither ship a literal {{VAR}} nor abort at the 2.1.0 D3(a)
# grace deadline. An explicit variables: entry (or project.description for
# PROJECT_DESCRIPTION) always wins.
#
# Deliberately NOT part of _VARIABLE_FALLBACKS: the optimizer reads that dict
# as "build_variables always resolves this name", and partial/legacy configs
# without a `project:` block (test fixtures, pre-project configs) must keep
# TEST_COMMAND(S)/PROJECT_DESCRIPTION undefined so the
# active-set.unresolved-placeholder check still reports them. They are applied
# below only when the config declares a schema-required `project:` section
# (the shape of a real hand-written/minimal project.yaml).
_TEST_COMMAND_UNSET_MARKER = (
    "(not configured — set variables.TEST_COMMAND in .meta-config/project.yaml)"
)
_TEST_COMMANDS_UNSET_MARKER = (
    "(not configured — set variables.TEST_COMMANDS in .meta-config/project.yaml)"
)
_PROJECT_VARIABLE_FALLBACKS: dict[str, str] = {
    # Empty fallback (same neutral-field policy as #733/#1517) so a minimal
    # config without project.description never leaks the token or aborts at
    # the 2.1.0 D3(a) grace deadline. project.description and an explicit
    # variables.PROJECT_DESCRIPTION still win; the setup wizard writes
    # project.description.
    "PROJECT_DESCRIPTION": "",
    "TEST_COMMAND": _TEST_COMMAND_UNSET_MARKER,
    "TEST_COMMANDS": _TEST_COMMANDS_UNSET_MARKER,
    # Conventions are role-gated and omitted entirely when the role is inactive;
    # agent-meta-manager's release-checklist documentation references this token
    # unconditionally, so a fresh default-role config would leak it until 2.1.0
    # aborts (issue #1683). The release convention renderer overwrites this with
    # the real block when the release role is active.
    "RELEASE_CUSTOM_CHECKLIST_BLOCK": "",
}
_VARIABLE_FALLBACKS: dict[str, str] = {
    "COMMUNICATION_LANGUAGE": "Deutsch",
    "USER_INPUT_LANGUAGE": "Deutsch",
    "DOCS_LANGUAGE": "Englisch",
    "INTERNAL_DOCS_LANGUAGE": "Deutsch",
    "CODE_LANGUAGE": "Englisch",
    "PROJECT_GOAL": "",
    "COMMIT_TRAILERS": "",
    "COMMIT_TRAILERS_SET": "false",
    "PROJECT_LANGUAGES": "",
    "CODE_CONVENTIONS": "",
    # Issue #1517: the always-generated project-metadata partial
    # (templates/context/partials/project-metadata.md) renders these five in
    # the root context file (AGENTS.md/CLAUDE.md/...) of every consumer. A
    # minimal hand-written project.yaml sets none of them, so the literal
    # tokens shipped into every generated context file. Neutral empty default
    # = blank field instead of a leaked placeholder (same policy as #733);
    # an explicit variables: entry still wins, and the platform cascade
    # (platform._CASCADED_VARIABLE_FIELDS for PLATFORM/BUILD_COMMAND/
    # ENTRY_POINT_PATTERN) runs later in build_variables() and overrides the
    # fallback when a platform-configs/<name>.defaults.yaml defines a value.
    "PLATFORM": "",
    "BUILD_COMMAND": "",
    "DEV_STACK_RELOAD": "",
    "ENTRY_POINT_PATTERN": "",
    "KEY_PATTERNS": "",
    # Merge-policy render variables (issue #783, IC-5): derived by
    # build_variables from git.merge-policy/merge-enforcement; these defaults
    # keep {{MERGE_*}} placeholders resolved on paths that never run
    # build_variables, with the neutral manual/off state and a closed gate.
    "MERGE_POLICY_BLOCK": "",
    "MERGE_POLICY_NOTICE": "",
    "MERGE_POLICY_MODE": "manual",
    "MERGE_ENFORCEMENT": "off",
    "MERGE_GATE_ENABLED": "false",
}


# ---------------------------------------------------------------------------
# Project-context injection scope (issue #1187)
# ---------------------------------------------------------------------------
# Stable enums: the schema, the resolver and the renderer share these tuples.
PROJECT_CONTEXT_MODES: tuple[str, ...] = (
    "all", "core+orchestrator", "core+whitelist", "core")
_ORCHESTRATOR_VALUES: tuple[str, ...] = ("inherit", "include", "exclude")
_POINTER_LANGUAGES: tuple[str, ...] = ("en", "de", "project")
# Plan-facing aliases so callers can use either the public or the private name.
PROJECT_CONTEXT_ORCHESTRATOR_VALUES = _ORCHESTRATOR_VALUES
PROJECT_CONTEXT_POINTER_LANGUAGES = _POINTER_LANGUAGES

# Single source of truth for the pointer sentence (spec §3.2/§3.2.1). Only the
# literal ``{context_file}`` token is substituted; see format_project_context_pointer.
_PROJECT_CONTEXT_POINTER_TEXTS: dict[str, str] = {
    "en": "Project context: read `{context_file}` first — it is the single source for "
          "project-specific facts (embedded here only when "
          "`project-context-injection.mode` includes this role).",
    "de": "Projektkontext: lies zuerst `{context_file}` — sie ist die einzige Quelle für "
          "projektspezifische Fakten (hier nur eingebettet, wenn "
          "`project-context-injection.mode` diese Rolle einschließt).",
}
_POINTER_LANGUAGE_ALIASES: dict[str, str] = {
    "de": "de", "deutsch": "de", "german": "de", "ger": "de",
    "en": "en", "englisch": "en", "english": "en", "eng": "en",
}


def _validate_project_context_role_names(names, role_map: dict, error_code: str) -> None:
    """Raise SyncError with ALL unknown role names (sorted, comma-separated)."""
    unknown = sorted({name for name in names if name not in role_map})
    if unknown:
        raise SyncError(
            f"project-context-injection.{error_code}: "
            f"unknown role(s): {', '.join(unknown)} (not in role registry)")


def _validate_project_context_pointer_text(text: str) -> None:
    """Enforce the four hard pointer-text rules (spec §3.2.1)."""
    if "\n" in text or "\r" in text:
        raise SyncError(
            "project-context-injection.pointer-text-multiline: pointer-text must be "
            "a single physical line")
    # Everything except the one allowed literal token is an unknown token.
    remainder = text.replace("{context_file}", "")
    tokens = set(re.findall(r"\{[^{}]*\}", remainder))
    # Lone/unescaped braces (e.g. `{{context_file}}` -> '{}') are errors too.
    tokens.update(re.findall(r"\{+|\}+", remainder))
    if tokens:
        raise SyncError(
            "project-context-injection.pointer-text-unknown-token: "
            f"unsupported token(s): {', '.join(sorted(tokens))}")
    count = text.count("{context_file}")
    if count != 1:
        raise SyncError(
            "project-context-injection.pointer-text-context-file-count: "
            f"'{{context_file}}' must appear exactly once, found {count}")


def resolve_project_context_scope(
    config: dict, agent_meta_root: Path,
    provider_config: dict | None = None,
    communication_language: str | None = None,
    warn_sink: list[str] | None = None,
) -> dict:
    """Resolve the project-wide ``project-context-injection`` scope (issue #1187).

    Returns a dict with ``mode``, ``whitelist``, ``orchestrator``,
    ``orchestrator_roles`` (tuple), ``pointer_text``, ``pointer_language``
    (resolved) and ``present``. Raises :class:`SyncError` for invalid enums,
    unknown configured role names and malformed pointer text.

    ``provider_config=None`` loads ``config/ai-providers.yaml``; tests inject a
    fake registry. ``communication_language`` is the already-defaulted
    ``variables['COMMUNICATION_LANGUAGE']`` value, passed in so this resolver
    does not re-implement that fallback chain. ``warn_sink`` collects the
    once-per-run D6/D8 warnings drained into ``build_variables``' pre_warnings.
    """
    section = config.get("project-context-injection") if isinstance(config, dict) else None
    present = isinstance(section, dict)
    if not present:
        section = {}

    mode = section.get("mode", "all")
    orchestrator = section.get("orchestrator", "inherit")
    pointer_language = section.get("pointer-language", "en")
    if mode not in PROJECT_CONTEXT_MODES:
        raise SyncError(
            f"project-context-injection.mode-unknown: unknown mode {mode!r}; "
            f"expected one of {', '.join(PROJECT_CONTEXT_MODES)}")
    if orchestrator not in _ORCHESTRATOR_VALUES:
        raise SyncError(
            f"project-context-injection.orchestrator-unknown: unknown value "
            f"{orchestrator!r}; expected one of {', '.join(_ORCHESTRATOR_VALUES)}")
    if pointer_language not in _POINTER_LANGUAGES:
        raise SyncError(
            f"project-context-injection.pointer-language-unknown: unknown value "
            f"{pointer_language!r}; expected one of {', '.join(_POINTER_LANGUAGES)}")

    warnings = warn_sink if warn_sink is not None else []
    role_map = build_role_map(agent_meta_root)

    whitelist = list(section.get("whitelist") or [])
    _validate_project_context_role_names(whitelist, role_map, "whitelist-unknown-role")

    # D5: an explicit key (including []) replaces the derived default wholly;
    # only explicitly configured names are registry-checked (derived names come
    # from the provider registry, not from project config).
    if "orchestrator-roles" in section:
        orchestrator_roles = tuple(section["orchestrator-roles"] or [])
        _validate_project_context_role_names(
            orchestrator_roles, role_map, "orchestrator-roles-unknown")
    else:
        registry = (
            provider_config if provider_config is not None
            else load_providers_config(agent_meta_root)
        )
        derived = {"orchestrator"}
        for provider in resolve_providers(config, registry):
            primary_role = (registry.get(provider) or {}).get("primary-role")
            if primary_role:
                derived.add(primary_role)
        orchestrator_roles = tuple(sorted(derived))

    # D6: `exclude` never raises. At most one orchestrator warning per call;
    # exclude-overrides-mode wins over empty-orchestrator-set.
    if orchestrator == "exclude" and mode in ("all", "core+orchestrator"):
        roles_text = ", ".join(sorted(orchestrator_roles)) or "none"
        warnings.append(
            "project-context-injection.exclude-overrides-mode: "
            f"mode={mode} + orchestrator=exclude — "
            f"orchestrator roles ({roles_text}) excluded; exclude wins")
    elif (mode == "core+orchestrator" and orchestrator != "exclude"
          and not orchestrator_roles):
        warnings.append(
            "project-context-injection.empty-orchestrator-set: "
            f"mode={mode} + orchestrator-roles=[] — "
            "no role receives the block (mode degenerates to core)")

    # D8: pointer-text > pointer-language > en. The language is resolved
    # independently so the returned scope always reports a concrete language.
    if pointer_language == "project":
        alias_key = (communication_language or "").strip().lower()
        resolved_language = _POINTER_LANGUAGE_ALIASES.get(alias_key)
        if resolved_language is None:
            resolved_language = "en"
            warnings.append(
                "project-context-injection.pointer-language-fallback: "
                f"COMMUNICATION_LANGUAGE={communication_language!r} has no pointer "
                "text — falling back to 'en'")
    else:
        resolved_language = pointer_language

    configured_text = section.get("pointer-text")
    if configured_text is not None:
        _validate_project_context_pointer_text(configured_text)
        pointer_text = configured_text
    else:
        pointer_text = _PROJECT_CONTEXT_POINTER_TEXTS[resolved_language]

    return {
        "mode": mode,
        "whitelist": whitelist,
        "orchestrator": orchestrator,
        "orchestrator_roles": orchestrator_roles,
        "pointer_text": pointer_text,
        "pointer_language": resolved_language,
        "present": present,
    }


def format_project_context_pointer(template: str, context_file: str) -> str:
    """Substitute the single allowed ``{context_file}`` token (pure, no I/O).

    Token validity is enforced at resolve time, so this never raises for a
    scope returned by :func:`resolve_project_context_scope`.
    """
    return template.format(context_file=context_file)


def project_context_injected_for_role(scope: dict, role: str) -> bool:
    """Pure per-role injection decision (spec §3.1); never raises.

    ``scope`` is a resolved scope dict (see :func:`resolve_project_context_scope`).
    Missing keys fall back to the historic ``all`` behavior, so an empty scope
    embeds context for everyone. ``orchestrator='inherit'`` means "mode default",
    not "include"; only ``include`` promotes the orchestrator set outside
    ``core+orchestrator``. ``exclude`` always wins (D6).
    """
    mode = scope.get("mode", "all")
    orchestrator = scope.get("orchestrator", "inherit")
    orchestrator_roles = scope.get("orchestrator_roles") or ()
    whitelist = scope.get("whitelist") or ()
    is_orchestrator = role in orchestrator_roles

    if mode == "all":
        # "all" except the orchestrator set when exclude overrides the mode.
        return not (orchestrator == "exclude" and is_orchestrator)
    if mode == "core":
        # Nobody, unless include promotes the orchestrator set.
        return orchestrator == "include" and is_orchestrator
    if mode == "core+orchestrator":
        # Only the orchestrator set; exclude degenerates the mode to core.
        return orchestrator != "exclude" and is_orchestrator
    if mode == "core+whitelist":
        # Only the whitelist; the orchestrator set joins on include only.
        return role in whitelist or (orchestrator == "include" and is_orchestrator)
    # Unknown mode: fail closed (resolver rejects such modes before this point).
    return False


# Top-level keys whose project-config.schema.json type is scalar/array. An
# explicit YAML null for these means "unset" (absent), NOT an empty mapping.
# Mirrors the schema and acts as a fallback when the schema is unavailable;
# see _non_object_top_level_keys().
_KNOWN_NON_OBJECT_KEYS = frozenset({
    "$schema", "_comment", "agent-meta-version", "ai-provider",
    "default-provider", "ai-providers", "platforms", "roles", "tier-preset",
    "se-focus", "dod-preset", "conventions-preset", "debug-mode",
    "max-parallel-agents", "speech-mode", "provider-isolation",
    "allow-committed-secrets", "mcp-servers",
})


def _framework_root() -> Path:
    """Return the agent-meta framework root that contains this module.

    In a downstream project this resolves to the ``.agent-meta/`` submodule
    checkout (where ``config/`` and ``agents/`` live), in self-hosting mode to
    the repository root itself.
    """
    return Path(__file__).resolve().parent.parent.parent


def _schema_top_level_props() -> dict:
    """``properties`` of ``config/project-config.schema.json`` ({} if unreadable)."""
    schema_path = _framework_root() / "config" / "project-config.schema.json"
    try:
        with schema_path.open(encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    # A malformed schema (list/scalar root, non-mapping properties) degrades to
    # "no schema information" instead of raising AttributeError.
    if not isinstance(data, dict):
        return {}
    props = data.get("properties", {})
    return props if isinstance(props, dict) else {}


def _non_object_top_level_keys() -> frozenset[str]:
    """Top-level schema keys that are NOT mappings (scalar/array typed).

    Read from ``config/project-config.schema.json`` so the set cannot drift
    when a new scalar key is added; ``_KNOWN_NON_OBJECT_KEYS`` is unioned in
    as a fallback for a missing/unreadable schema.
    """
    derived = {
        key for key, prop in _schema_top_level_props().items()
        if isinstance(prop, dict) and prop.get("type") not in (None, "object")
    }
    return frozenset(derived) | _KNOWN_NON_OBJECT_KEYS


def _normalize_null_blocks(config: dict) -> None:
    """Treat an explicit YAML null like an absent key (issue #741).

    Readers fetch mapping blocks with ``config.get("block", {})``. When the
    key is present with a null value, ``.get()`` returns ``None`` instead of
    the default and the following ``.get(...)`` raises
    ``AttributeError: 'NoneType' object has no attribute 'get'``.

    Mapping blocks are rewritten to an empty mapping so ``config["block"]`` /
    ``config.get("block")`` is always a safe dict. Scalar/array keys keep
    their documented "null == unset" semantics (e.g.
    ``platform.resolve_preset_name`` falls through to the platform cascade for
    a null ``dod-preset``), so they are dropped instead of coerced to ``{}``.
    """
    non_object = _non_object_top_level_keys()
    for key in [k for k, value in config.items() if value is None]:
        if key in non_object:
            del config[key]
        else:
            config[key] = {}


def _object_top_level_keys() -> frozenset[str]:
    """Top-level keys the schema declares as ``type: object``."""
    return frozenset(
        key for key, prop in _schema_top_level_props().items()
        if isinstance(prop, dict) and prop.get("type") == "object"
    )


def _normalize_non_mapping_blocks(config: dict) -> None:
    """Replace a non-mapping value of a mapping block with ``{}`` (#1155).

    ``viz: true`` or ``hooks: {x: true}`` used to crash readers that chain
    ``.get()`` with ``AttributeError``; warn and treat the block as empty.
    """
    for key in _object_top_level_keys():
        value = config.get(key)
        if value is not None and not isinstance(value, dict):
            print(f"  !  WARNING: '{key}' must be a mapping, got "
                  f"{type(value).__name__} — ignored", file=sys.stderr)
            config[key] = {}
    hooks = config.get("hooks")
    if isinstance(hooks, dict):
        for name, entry in hooks.items():
            if not isinstance(entry, dict):
                print(f"  !  WARNING: 'hooks.{name}' must be a mapping like "
                      f"{{enabled: true}}, got {type(entry).__name__} — ignored",
                      file=sys.stderr)
                hooks[name] = {}


def _resolve_config_path(config_path: Path) -> Path:
    """Resolve the base config path exactly like ``load_config`` always did.

    A missing ``.json`` path falls back to its existing ``.yaml`` sibling
    (migration path: old ``--config`` still works); a path that still does not
    exist exits 1 with ``ERROR: config not found: <path>``.
    """
    if config_path.exists():
        return config_path
    if config_path.suffix == ".json":
        yaml_path = config_path.with_suffix(".yaml")
        if yaml_path.exists():
            return yaml_path
    print(f"ERROR: config not found: {config_path}", file=sys.stderr)
    sys.exit(1)


def _parse_config_file(config_path: Path, *, force_yaml: bool = False) -> dict:
    """Parse one YAML/JSON config file with ``load_config``'s exact error contract.

    ``force_yaml=True`` parses YAML regardless of the suffix: a local overlay is
    ``<config>.local`` (suffix ``.local``), not ``.yaml``. Error messages:
    ``ERROR: YAML parse error in <path> (line L, col C): ...``,
    ``ERROR: PyYAML not installed but <name> requires it. Run: pip install pyyaml``
    and ``ERROR: JSON parse error in <path> (line L, col C): ...``.
    """
    suffix = config_path.suffix.lower()
    if force_yaml or suffix in (".yaml", ".yml"):
        if not _YAML_AVAILABLE:
            print(f"ERROR: PyYAML not installed but {config_path.name} requires it. "
                  f"Run: pip install pyyaml", file=sys.stderr)
            sys.exit(1)
        try:
            with config_path.open(encoding="utf-8") as f:
                return yaml_safe_load(f) or {}
        except _yaml.YAMLError as exc:
            # Provide file name and line info for easier debugging
            mark = getattr(exc, "problem_mark", None)
            location = f" (line {mark.line + 1}, col {mark.column + 1})" if mark else ""
            print(
                f"ERROR: YAML parse error in {config_path}{location}: {exc}",
                file=sys.stderr,
            )
            sys.exit(1)
    try:
        with config_path.open(encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as exc:
        print(
            f"ERROR: JSON parse error in {config_path} (line {exc.lineno}, col {exc.colno}): {exc.msg}",
            file=sys.stderr,
        )
        sys.exit(1)


def _finalize_config(config: dict, config_path: Path) -> dict:
    """Shared tail of the config load path: normalize, validate, coerce.

    Order is part of the contract: ``_normalize_null_blocks``,
    ``_normalize_auto_commit_mode``, ``_normalize_subagent_permissions_mode``,
    ``_normalize_routing_format``, ``_normalize_routing_complexity``,
    ``normalize_release_checklist_mode``, ``_validate_config`` and finally
    ``_normalize_non_mapping_blocks``. Mutates and returns *config*.
    """
    _normalize_null_blocks(config)
    _normalize_auto_commit_mode(config)
    _normalize_subagent_permissions_mode(config)
    _normalize_routing_format(config)
    _normalize_routing_complexity(config)
    from .release_checklist import normalize_release_checklist_mode
    normalize_release_checklist_mode(config)
    _validate_config(config, config_path)
    # After validation: strict validators must still reject bad values
    # (repo_containment: 'yes' -> exit 1) before the lenient coercion runs.
    _normalize_non_mapping_blocks(config)
    # #1700: register the loaded project's provider-options for capability
    # consumers that only receive the framework root (single effective view).
    from .providers import set_active_project_config
    set_active_project_config(_framework_root(), config)
    return config


def load_config(config_path: Path) -> dict:
    """Load exactly ONE config file (the base), without a local overlay.

    If the provided path ends in .json but a sibling .yaml file exists,
    the YAML file is preferred (migration path: old --config still works).

    This is the loader for write-back paths that persist the whole mapping
    through config-aware writers (``fill_defaults``,
    ``update_deactivation_config``) and for every reader that deliberately
    wants the shared, committed view. The sync read path uses
    :func:`load_effective_config` instead.
    """
    resolved = _resolve_config_path(config_path)
    return _finalize_config(_parse_config_file(resolved), resolved)


# ---------------------------------------------------------------------------
# Local config overlay (`.meta-config/project.yaml.local`, issue #832)
# ---------------------------------------------------------------------------

#: Suffix appended to a YAML config path for its local overlay.
LOCAL_OVERLAY_SUFFIX = ".local"

#: Schema annotation that admits a top-level key into a local overlay. It is an
#: allowlist (absence = not allowed, fail-closed); the schema allows unknown
#: keywords (``additionalProperties: true``), so it is pure metadata.
_LOCAL_OVERLAY_ANNOTATION = "x-local-overlay"

#: Authority blocks that never accept an overlay, even if a future schema edit
#: annotates them by mistake (IC-3 rule 4). Dotted entries protect a subtree.
_EXPLICITLY_BLOCKED: tuple[str, ...] = (
    "orchestrator",
    "repo_containment",
    "auto_commit",
    "subagent_permissions",
    "provider-isolation",
    "provider-isolation-exceptions",
    "runtime-gate",
    "hooks",
    "provider-overrides",
    "permission-mode-overrides",
    "admin-ui",
    "fleet",
    "auth",
    "allow-committed-secrets",
    "spec-plan-workflow.approval",
)

#: Runtime-reader registry (share of the authoritative source with the hooks).
_RUNTIME_READER_REGISTRY_RELPATH = "config/runtime-config-readers.yaml"

#: Sentinel for a dotted-path lookup that does not resolve.
_MISSING = object()


def local_overlay_path(config_path: Path) -> Path | None:
    """Return ``<config>.local`` for YAML configs, ``None`` otherwise.

    ``project.yaml`` -> ``project.yaml.local``;
    ``agent-meta.config.yaml`` -> ``agent-meta.config.yaml.local``.
    Built by string concatenation, never with ``with_suffix()`` (which would
    replace ``.yaml`` with ``.local``). JSON configs have no overlay. A
    ``.yml`` base works too, but only the two standard names are auto-ignored
    in git (see ``lib.gitignore.FRAMEWORK_LOCAL_ENTRIES``); an explicitly
    passed ``foo.yml.local`` is not.
    """
    if Path(config_path).suffix.lower() in (".yaml", ".yml"):
        return Path(str(config_path) + LOCAL_OVERLAY_SUFFIX)
    return None


def merge_local_overlay(base: dict, overlay: dict) -> dict:
    """Pure recursive merge; returns a new dict and never mutates its inputs.

    dict -> recursive, list -> replace, scalar -> replace, ``None`` in the
    overlay deletes the key from the result. An empty overlay mapping is a
    no-op for that key.
    """
    result = copy.deepcopy(base)
    _merge_overlay_into(result, overlay)
    return result


def _merge_overlay_into(target: dict, overlay: dict) -> None:
    """Merge *overlay* into *target* (already a private copy) in place."""
    for key, value in overlay.items():
        if value is None:
            target.pop(key, None)
        elif isinstance(value, dict):
            if not value:
                continue  # empty mapping: no-op for that key
            existing = target.get(key)
            if not isinstance(existing, dict):
                existing = {}
                target[key] = existing
            _merge_overlay_into(existing, value)
        else:
            target[key] = copy.deepcopy(value)


def load_effective_config(
    config_path: Path,
    *,
    local: bool = True,
    log: SyncLog | None = None,
) -> dict:
    """Base config + optional local overlay, normalized and validated.

    Exactly ``load_config`` semantics on the MERGED mapping. Without an
    overlay the result is deep-equal to ``load_config`` and no extra log line
    is emitted. Only YAML configs have an overlay: a JSON config with an
    existing ``<config>.local`` gets a WARNING and is otherwise unchanged.
    ``local=False`` (``--no-local-config``) ignores an existing overlay for CI
    determinism and notes that once in the log.

    Overlay values never reach the log (NFR-2): the ``local-config`` note
    names the overlay path and its top-level key names only.
    """
    base = _resolve_config_path(config_path)
    base_cfg = _parse_config_file(base)
    overlay_path = local_overlay_path(base)
    if overlay_path is None:
        # JSON/other config: no overlay support, but never silently ignore one.
        ignored = Path(str(base) + LOCAL_OVERLAY_SUFFIX)
        if ignored.exists():
            print(f"WARNING: {ignored} ignored: only YAML configs support a local overlay.",
                  file=sys.stderr)
        return _finalize_config(base_cfg, base)
    if not overlay_path.exists():
        return _finalize_config(base_cfg, base)
    if not local:
        if log is not None:
            log.note("local-config", f"ignored {overlay_path} due to --no-local-config")
        return _finalize_config(base_cfg, base)

    _warn_overlay_permissions(overlay_path)
    overlay_cfg = _parse_config_file(overlay_path, force_yaml=True)
    _validate_local_overlay(overlay_cfg, overlay_path)
    merged = merge_local_overlay(base_cfg, overlay_cfg)
    _enforce_protected_equality(base_cfg, merged, overlay_path)
    if log is not None:
        keys = ", ".join(sorted(str(key) for key in overlay_cfg))
        log.note("local-config", f"loaded {overlay_path} (keys: {keys})")
    return _finalize_config(merged, base)


def _overlay_reject(overlay_path: Path, message: str) -> None:
    """Print ``ERROR: <overlay>: <message>`` and exit 1."""
    print(f"ERROR: {overlay_path}: {message}", file=sys.stderr)
    sys.exit(1)


def _overlay_allowed_error(overlay_path: Path, path: str,
                           allowed: frozenset[str]) -> None:
    _overlay_reject(
        overlay_path,
        f"key '{path}' is not allowed in a local overlay. "
        f"Allowed: {', '.join(sorted(allowed))}.",
    )


def _local_overlay_allowed_paths(schema_path: Path | None = None) -> frozenset[str]:
    """Top-level schema properties annotated ``x-local-overlay: true``.

    ``schema_path`` defaults to ``<framework root>/config/project-config.schema.json``.
    A missing, unreadable or invalid schema is fail-closed: ERROR + exit 1,
    never a silent empty set. An empty annotation set is valid: every overlay
    key is then rejected.
    """
    if schema_path is None:
        schema_path = _framework_root() / "config" / "project-config.schema.json"
    schema_path = Path(schema_path)
    try:
        with schema_path.open(encoding="utf-8") as f:
            props = json.load(f).get("properties")
        if not isinstance(props, dict):
            raise ValueError("no 'properties' mapping")
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot read local-overlay allowlist from {schema_path}: {exc}",
              file=sys.stderr)
        sys.exit(1)
    return frozenset(
        str(key) for key, prop in props.items()
        if isinstance(prop, dict) and prop.get(_LOCAL_OVERLAY_ANNOTATION) is True
    )


def _registry_error(path: Path, reason: object) -> None:
    print(f"ERROR: cannot read runtime-reader registry {path}: {reason}",
          file=sys.stderr)
    sys.exit(1)


def _load_local_overlay_registry() -> tuple[list[str], list[str], list[re.Pattern]]:
    """Return ``(reader keys, credential keys, credential name patterns)``.

    Fail-closed: an unreadable or malformed registry exits 1. Only reached
    when an overlay actually exists, so projects without one are unaffected.
    """
    path = _framework_root() / _RUNTIME_READER_REGISTRY_RELPATH
    try:
        with path.open(encoding="utf-8") as f:
            data = yaml_safe_load(f)
    except OSError as exc:
        _registry_error(path, exc)
    except Exception as exc:  # noqa: BLE001 - yaml.YAMLError without importing yaml
        _registry_error(path, exc)
    if not isinstance(data, dict):
        _registry_error(path, "not a mapping")
    readers = data.get("readers")
    credentials = data.get("credentials")
    if not isinstance(readers, list) or not isinstance(credentials, dict):
        _registry_error(path, "missing readers/credentials block")
    reader_keys = [
        str(entry.get("key")) for entry in readers
        if isinstance(entry, dict) and entry.get("key")
    ]
    credential_keys = [
        str(entry.get("key")) for entry in (credentials.get("keys") or [])
        if isinstance(entry, dict) and entry.get("key")
    ]
    patterns: list[re.Pattern] = []
    for raw in credentials.get("name_patterns") or []:
        try:
            patterns.append(re.compile(str(raw), re.IGNORECASE))
        except re.error as exc:
            _registry_error(path, f"invalid credential name pattern {raw!r}: {exc}")
    return reader_keys, credential_keys, patterns


def _path_is_or_under(path: str, prefix: str) -> bool:
    """True when *path* equals *prefix* or lies below it (dotted paths)."""
    return path == prefix or path.startswith(prefix + ".")


def _matches_name_pattern(segment: str, patterns: list[re.Pattern]) -> bool:
    """True when a path segment matches a credential name pattern."""
    return any(pattern.search(segment) for pattern in patterns)


def _walk_overlay_paths(node: dict, prefix: str = ""):
    """Yield ``(dotted path, value)`` for every key of an overlay mapping."""
    for key, value in node.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        yield path, value
        if isinstance(value, dict) and value:
            yield from _walk_overlay_paths(value, path)


def _validate_local_overlay(
    overlay: dict, overlay_path: Path,
) -> None:
    """Hard-reject any overlay path that is not admissible (IC-3 rules 1-5).

    Reads the runtime-reader registry once and fails closed if it is
    unreadable.
    """
    if not isinstance(overlay, dict):
        _overlay_reject(
            overlay_path,
            f"local config must be a mapping, got {type(overlay).__name__}.",
        )
    for key, value in overlay.items():
        if value is None:
            _overlay_reject(
                overlay_path,
                f"local config value for '{key}' is null; a top-level null "
                "cannot delete a key. Remove it from the overlay.",
            )
    allowed = _local_overlay_allowed_paths()
    reader_keys, credential_keys, patterns = _load_local_overlay_registry()
    for path, _value in _walk_overlay_paths(overlay):
        top = path.split(".", 1)[0]
        if top not in allowed:
            _overlay_allowed_error(overlay_path, path, allowed)
        if any(_path_is_or_under(path, key) for key in reader_keys):
            _overlay_reject(
                overlay_path,
                f"key '{path}' is read at runtime from project.yaml "
                "(config/runtime-config-readers.yaml) and cannot be "
                "overridden locally.",
            )
        if (any(_path_is_or_under(path, key) for key in credential_keys)
                or any(_matches_name_pattern(seg, patterns)
                       for seg in path.split("."))):
            _overlay_allowed_error(overlay_path, path, allowed)
        if any(_path_is_or_under(path, key) or _path_is_or_under(key, path)
               for key in _EXPLICITLY_BLOCKED):
            _overlay_allowed_error(overlay_path, path, allowed)


def _lookup_dotted(config: object, path: str):
    """Dotted-path lookup; a walk through a non-mapping yields ``_MISSING``."""
    current = config
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return _MISSING
        current = current[part]
    return current


def _collect_credential_paths(config: dict,
                              patterns: list[re.Pattern]) -> set[str]:
    """Every path in *config* whose segment matches a credential pattern."""
    found: set[str] = set()

    def walk(node: object, prefix: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                path = f"{prefix}.{key}" if prefix else str(key)
                if _matches_name_pattern(str(key), patterns):
                    found.add(path)
                walk(value, path)
        elif isinstance(node, list):
            for item in node:
                walk(item, prefix)

    walk(config, "")
    return found


def _enforce_protected_equality(
    base: dict, merged: dict, overlay_path: Path,
) -> None:
    """Hard-reject a merge result that changes a protected key's value (rule 6).

    Protected are the runtime-reader keys, the registry credential keys and
    every base path whose segment matches a credential pattern. Catches parent
    replacements the path gate cannot see (``variables: "x"``,
    ``variables: []``, ``variables: {TEST_COMMAND: null}``) and a type change
    of a protected top-level block. Exits 1 with the documented message.
    """
    reader_keys, credential_keys, patterns = _load_local_overlay_registry()
    protected = set(reader_keys) | set(credential_keys)
    protected |= _collect_credential_paths(base, patterns)

    def reject(path: str) -> None:
        _overlay_reject(
            overlay_path,
            f"protected key '{path}' differs from project.yaml after merge "
            "(read at runtime). Keep it unchanged or remove it from the overlay.",
        )

    for path in sorted(protected):
        if _lookup_dotted(base, path) != _lookup_dotted(merged, path):
            reject(path)
    blocks = {path.split(".", 1)[0] for path in protected}
    for block in sorted(blocks):
        if block not in base:
            continue
        if type(base.get(block)) is not type(merged.get(block)):
            reject(block)


def _warn_overlay_permissions(overlay_path: Path) -> None:
    """Warn once per load when the overlay is group/world-readable (POSIX).

    The overlay is never written (and therefore never chmod-ed) by the syncer;
    ``project.yaml`` itself stays hardened by ``harden_admin_config_files``.
    """
    if os.name != "posix":
        return
    try:
        mode = overlay_path.stat().st_mode
    except OSError:
        return
    if mode & 0o077:
        print(f"WARNING: {overlay_path} is group/world-readable; "
              f"run: chmod 600 {overlay_path}", file=sys.stderr)


def _normalize_auto_commit_mode(config: dict) -> None:
    """Issue #699: an unquoted YAML/JSON `mode: off` (or no/false/on/yes/true)
    under auto_commit parses as a Python bool, not the string mode name --
    `False != "off"` then reads as "enabled" everywhere downstream (config.py's
    AUTO_COMMIT_ENABLED, auto_commit.py's resolve_auto_commit_config, the JSON
    allowlist the bash guard hook trusts). Canonicalize in place right after
    parsing -- the single funnel every consumer reads from -- so a stray bool
    always normalizes to "off" (safe-side default, same convention as
    COMPACT_MODE below: commit authority must be explicitly opted in with a
    quoted mode name, never inferred from a YAML boolean)."""
    ac_cfg = config.get("auto_commit")
    if isinstance(ac_cfg, dict) and isinstance(ac_cfg.get("mode"), bool):
        ac_cfg["mode"] = "off"


def _normalize_routing_format(config: dict) -> None:
    """Read an unquoted ``format: off`` (YAML ``False``) as ``"off"``.

    Covers ``routing-overrides`` and ``provider-overrides.<P>.routing-overrides``.
    ``True`` stays as it is: no format is called "on", so it must be reported.
    """
    overrides = config.get("provider-overrides")
    for scope in (config, *(overrides.values() if isinstance(overrides, dict) else ())):
        block = scope.get("routing-overrides") if isinstance(scope, dict) else None
        if isinstance(block, dict) and block.get("format") is False:
            block["format"] = "off"


def _normalize_routing_complexity(config: dict) -> None:
    """Restore literal ``yes``/``no`` keys in the project complexity scale.

    PyYAML 1.1 reads an unquoted ``yes:``/``no:`` key as a boolean, so the
    criterion block would lose its field names before the resolver sees it.
    Only the project block is touched, and only when it is present.
    """
    extensions = config.get("routing-extensions")
    if isinstance(extensions, dict) and "complexity" in extensions:
        from .routing_complexity import plain_keys
        extensions["complexity"] = plain_keys(extensions["complexity"])


def _normalize_subagent_permissions_mode(config: dict) -> None:
    """Canonicalize YAML-1.1 booleans in ``subagent_permissions`` to ``"off"``.

    An unquoted ``mode: off|no|false|on|yes|true`` parses as a Python bool; the
    policy must be opted in with a quoted enum name, so every bool normalizes to
    the safe-side default ``"off"`` (both the global mode and every
    ``provider-overrides.<Provider>.mode``). AC-A3: no bool ever reaches the
    resolver. Runs in the single ``load_config`` funnel after parsing.
    """
    block = config.get("subagent_permissions")
    if not isinstance(block, dict):
        return
    if isinstance(block.get("mode"), bool):
        block["mode"] = "off"
    overrides = block.get("provider-overrides")
    if isinstance(overrides, dict):
        for entry in overrides.values():
            if isinstance(entry, dict) and isinstance(entry.get("mode"), bool):
                entry["mode"] = "off"


#: Normative ``mode`` x ``topology`` interaction matrix (spec section
#: "mode × topology-Interaktionsmatrix"). Row = effective orchestrator mode,
#: column = declared topology. The values are cell semantics, not a second
#: resolver: ``primary`` puts the orchestrator at the entry point, ``subagent``
#: has the main chat spawn 1..N, ``hybrid`` is position-agnostic by declaration
#: (v1 degrades every hybrid cell to ``subagent`` via the capability fallback).
#: ``main-chat`` is the only dominance cell; ``orchestrator_topology_cell``
#: maps it to ``error`` (same scope) or ``inert`` (cross scope, P2 WARNING).
ORCHESTRATOR_TOPOLOGY_MATRIX: dict[tuple[str, str], str] = {
    ("strict", "primary"): "entry",
    ("strict", "subagent"): "spawned",
    ("strict", "hybrid"): "position-agnostic",
    ("advisory", "primary"): "entry",
    ("advisory", "subagent"): "spawned",
    ("advisory", "hybrid"): "position-agnostic",
    ("main-chat", "primary"): "error",
    ("main-chat", "subagent"): "error",
    ("main-chat", "hybrid"): "error",
}


def orchestrator_topology_cell(
    mode: str, topology: str, *, same_scope: bool = True
) -> str:
    """Return the normative 3x3 cell for *mode* x *topology* (AC-5).

    ``same_scope`` distinguishes the hard validator error from the cross-scope
    P2 WARNING (``inert``): ``mode: main-chat`` in the same object as a
    topology is a contradiction, while a provider override ``main-chat`` under
    a global topology merely makes the topology inert.

    Raises ``KeyError`` for an unknown mode/topology — the matrix is data, not
    a normalizer.
    """
    if mode == "main-chat":
        return "error" if same_scope else "inert"
    return ORCHESTRATOR_TOPOLOGY_MATRIX[(mode, topology)]


def _topology_error(config_path: Path, message: str) -> None:
    print(f"ERROR: {config_path}: {message}", file=sys.stderr)
    sys.exit(1)


#: Hard bounds of ``orchestrator.max-instances`` (OQ-3 = A). The schema mirrors
#: these; this stdlib path is what actually aborts ``sync`` / ``--validate``.
_MAX_INSTANCES_LIMIT = 8


def _validated_max_instances(orch: dict, config_path: Path) -> int:
    """Return the declared instance count, defaulting to 1 when unset.

    ``max-instances`` is the canonical multiplicity key; ``singleton`` is only
    a presence-only alias. Missing => 1 (today's behaviour). A non-integer,
    boolean or out-of-range value is a hard error, not a silent clamp.
    """
    if "max-instances" not in orch:
        return 1
    value = orch.get("max-instances")
    if isinstance(value, bool) or not isinstance(value, int):
        _topology_error(
            config_path,
            "orchestrator.max-instances must be an integer between 1 and "
            f"{_MAX_INSTANCES_LIMIT} (got {value!r}).",
        )
    if not 1 <= value <= _MAX_INSTANCES_LIMIT:
        _topology_error(
            config_path,
            "orchestrator.max-instances must be between 1 and "
            f"{_MAX_INSTANCES_LIMIT} (got {value}). "
            "Use 1 for the single-orchestrator default.",
        )
    return value


def _validate_orchestrator_topology(config: dict, config_path: Path) -> None:
    """Hard-reject same-scope ``mode`` x ``topology`` contradictions (IC-8).

    Runs after ``_validate_providers`` and before the warn-only schema block,
    so both ``sync`` and ``sync --validate`` abort (rc != 0) without requiring
    ``jsonschema``. Pinned P1 substrings (AC-17):

    * ``unknown orchestrator.topology``
    * ``orchestrator.topology conflicts with orchestrator.mode: main-chat``
    * ``orchestrator.topology conflicts with orchestrator.enabled: false``
    * ``provider-overrides.<P>.topology conflicts with
      provider-overrides.<P>.mode: main-chat``

    P3 (multi-instance) adds the same-scope multiplicity rules (D5):

    * ``orchestrator.singleton conflicts with orchestrator.max-instances``
    * ``orchestrator.singleton: false is not supported (use max-instances)``
    * ``orchestrator.topology: primary conflicts with
      orchestrator.max-instances``
    * ``orchestrator.max-instances`` outside ``1..8``

    ``singleton`` is presence-only: key existence, never truthiness, decides
    whether the alias was declared. A *cross-scope* ``primary`` (provider
    override) with a global N>1 is deliberately NOT rejected here — it is the
    ``instances-clamped`` WARNING and effective N=1 (AC-9).
    """
    from .topology import VALID_TOPOLOGIES

    orch = config.get("orchestrator")
    if not isinstance(orch, dict):
        return

    valid_values = "'primary', 'subagent', 'hybrid'"

    instance_count = _validated_max_instances(orch, config_path)

    project_topology = orch.get("topology")
    project_topology_value = None
    if project_topology is not None:
        value = str(project_topology).strip()
        project_topology_value = value
        if value not in VALID_TOPOLOGIES:
            _topology_error(
                config_path,
                f"unknown orchestrator.topology value {value!r}. "
                f"Valid values are: {valid_values}. "
                "Hint: omit the key to keep the provider-derived default.",
            )
        if orch.get("enabled") is False:
            _topology_error(
                config_path,
                "orchestrator.topology conflicts with "
                "orchestrator.enabled: false. The role does not exist when "
                "the orchestrator is disabled; remove one of the two keys.",
            )
        if _resolve_orch_mode(orch, validate=False) == "main-chat":
            _topology_error(
                config_path,
                "orchestrator.topology conflicts with orchestrator.mode: "
                "main-chat. main-chat supersedes every topology in the same "
                "scope; remove one of the two keys.",
            )

    # (d) singleton is a presence-only alias for exactly one orchestrator.
    # Presence is decided by key existence, never by truthiness; ``false`` is
    # rejected with a hint because the schema enum [true] is only an
    # editor/warning channel, not the hard exit.
    if "singleton" in orch:
        singleton_value = orch.get("singleton")
        if singleton_value is not True:
            if singleton_value is False:
                _topology_error(
                    config_path,
                    "orchestrator.singleton: false is not supported "
                    "(use max-instances). Omit the key for the derived "
                    "default, or set max-instances explicitly.",
                )
            _topology_error(
                config_path,
                "orchestrator.singleton must be true when present "
                f"(got {singleton_value!r}). 'false' is not supported "
                "(use max-instances).",
            )
        if instance_count > 1:
            _topology_error(
                config_path,
                "orchestrator.singleton conflicts with "
                "orchestrator.max-instances. singleton means exactly one "
                "orchestrator; remove the alias or set max-instances: 1.",
            )

    # (e) primary x N>1 in the SAME scope. A provider-scoped ``primary``
    # override with a global N>1 is the cross-scope WARNING (clamped to 1),
    # not a validator error.
    if project_topology_value == "primary" and instance_count > 1:
        _topology_error(
            config_path,
            "orchestrator.topology: primary conflicts with "
            "orchestrator.max-instances. primary is a single entry-point "
            "orchestrator; set max-instances: 1 or leave the topology unset.",
        )

    overrides = orch.get("provider-overrides")
    if not isinstance(overrides, dict):
        return
    for provider, entry in overrides.items():
        if not isinstance(entry, dict):
            continue
        override_topology = entry.get("topology")
        if override_topology is None:
            continue
        value = str(override_topology).strip()
        if value not in VALID_TOPOLOGIES:
            _topology_error(
                config_path,
                f"unknown orchestrator.topology value {value!r} in "
                f"provider-overrides.{provider}. "
                f"Valid values are: {valid_values}.",
            )
        override_mode = entry.get("mode")
        if (
            override_mode is not None
            and str(override_mode).strip().lower() == "main-chat"
        ):
            _topology_error(
                config_path,
                f"provider-overrides.{provider}.topology conflicts with "
                f"provider-overrides.{provider}.mode: main-chat. main-chat "
                "supersedes every topology in the same scope; remove one of "
                "the two keys.",
            )


def _validate_project_rules(config: dict, config_path: Path) -> None:
    """Hard-reject invalid project-owned rule declarations (#1349, IC-3).

    Wires the semantic validator into config loading: every IC-3 hard error
    (name, collision, duplicate source, path, self-reference) aborts before any
    sync write. An options-only entry without a resolvable rule is only a
    warning (inside the validator) and never aborts here.
    """
    from .rules import validate_project_rules

    agent_meta_root = _framework_root()
    project_root = config_path.parent.parent
    try:
        provider_config = load_providers_config(agent_meta_root, config)
        active_set = set(resolve_providers(config, provider_config))
    except (OSError, ValueError, TypeError):
        provider_config = None
        active_set = None

    errors = validate_project_rules(
        config, project_root, agent_meta_root,
        active_set=active_set, provider_config=provider_config,
    )
    if not errors:
        return
    for message in errors:
        print(f"ERROR: {config_path}: {message}", file=sys.stderr)
    sys.exit(1)


def _validate_speech_mode(config: dict, config_path: Path) -> None:
    """Hard-reject a non-string / unknown 'speech-mode' (e.g. YAML ``off`` -> False, #1688)."""
    from .rules import speech_mode_error

    message = speech_mode_error(_framework_root(), config)
    if message:
        print(f"ERROR: {config_path}: {message}", file=sys.stderr)
        sys.exit(1)


def _validate_family(config: dict, config_path: Path) -> None:
    """Hard-reject invalid ``family:`` declarations before any sync write (#877).

    Delegates to ``lib.family.validate_family_config`` (IC-1): shape and
    patterns, checkout containment, checkout existence and pin == HEAD.
    Prints ``ERROR: <config_path>: family: <message>`` to stderr and calls
    ``sys.exit(1)`` on any error. No-op when ``family:`` is absent
    (invariant 1: the channel stays off and output is byte-identical).
    """
    from .family import validate_family_config

    project_root = config_path.parent.parent
    errors = validate_family_config(config, project_root)
    if not errors:
        return
    for message in errors:
        print(f"ERROR: {config_path}: family: {message}", file=sys.stderr)
    sys.exit(1)


def _emit_provider_option_warnings(config: dict, config_path: Path) -> None:
    """Print non-fatal ``provider-options`` warnings once per run (#1700).

    Uses the shared content-keyed warning dedupe set so the several config
    loads per sync run (and long-lived multi-project processes) emit each
    distinct warning only once for its config path.
    """
    from .providers import provider_option_warnings

    warnings = provider_option_warnings(_framework_root(), config)
    if not warnings:
        return
    signature = ("provider-options", str(config_path), tuple(warnings))
    with _VALIDATION_WARNINGS_LOCK:
        if signature in _EMITTED_VALIDATION_WARNINGS:
            return
        _EMITTED_VALIDATION_WARNINGS.add(signature)
    for message in warnings:
        print(f"  !  WARNING: {config_path}: {message}", file=sys.stderr)


def _is_judged_elsewhere(path) -> bool:
    """Whether a schema error path lies in a section with its own check.

    (Provider-scoped) routing-overrides and routing-extensions belong to the
    routing resolver, quality-pipelines to check_pipeline_config().
    """
    parts = list(path)
    return parts[:1] in (["routing-overrides"], ["routing-extensions"],
                         ["quality-pipelines"]) or (
        parts[:1] == ["provider-overrides"] and parts[2:3] == ["routing-overrides"])


def _validate_config(config: dict, config_path: Path) -> None:
    """Validate config before sync.

    Six kinds of checks:

    1. Hard-fatal model inheritance checks (_validate_model_inheritance):
       wrong-typed 'model-inherit-main-chat' entries and per-provider
       conflicts with 'model-override-all' abort the sync (stderr + exit 1),
       because resolve_model() would silently prefer override-all and defeat
       the inheritance feature. Runs unconditionally — stdlib only, does
       NOT require jsonschema.

    1b. Hard-fatal model-routing checks (_validate_model_routing, IC-5 of
       SPEC-ORCHESTRATOR-MODEL-ROUTING): routing mode/pin/collector conflicts
       abort with stderr + exit 1. Only runs when an orchestrator block is
       configured; stdlib only, does NOT require jsonschema.

    1c. Hard-fatal model-range checks (_validate_model_range, IC-2/IC-3 of
       SPEC-model-range-960): shape, known size keys/tiers, min <= max and
       monotonicity over the present S/M/L/XL subset abort with stderr +
       exit 1. Only runs when a top-level model_range block is present;
       stdlib only, does NOT require jsonschema.

    2. Hard-fatal provider-registry checks (_validate_providers): unknown
       'ai-provider'/'ai-providers'/'default-provider' names abort the sync
       instead of silently falling back to Claude (issue #732).

    2b. Hard-fatal provider-entry schema check (_validate_provider_registry):
       every entry of the framework's config/ai-providers.yaml must satisfy
       schemas/provider-entry.schema.json; an unknown key, a type error or a
       missing required field aborts with provider + field (issue #1239).
       stdlib fallback when jsonschema is not installed — same message contract.

    3. Hard-fatal orchestrator topology checks
       (_validate_orchestrator_topology): unknown enum values and same-scope
       ``main-chat`` x topology contradictions abort the sync (stderr +
       exit 1). stdlib only, no jsonschema.

    4. Hard-fatal repo-containment checks (_validate_repo_containment):
       wrong types and unsafe tmp-sink paths abort the sync (stderr + exit 1).
       Structure/path checks always run, even when the mode is disabled, so a
       later opt-in never surfaces a dormant misconfiguration.

    5. Hard-fatal semantic matrix checks (_validate_artifact_locations): the
       11 artifact-locations error codes (Spec 4.1, AC-11) are checked
       independently of jsonschema. Structure/path checks always run, even
       with ``enabled: false``; only the SE start-critical check depends on an
       active systems-engineering cascade.

    6. Schema validation against agent-meta.schema.json if jsonschema is
       available. Unknown keys (additionalProperties, closed-schema typo guard)
       abort with stderr + exit 1; other schema violations are printed as
       warnings so existing projects without the dependency continue to work
       unchanged.
    """
    _validate_model_inheritance(config, config_path)
    _validate_model_range(config, config_path)
    _validate_delegation(config, config_path)
    _validate_max_parallel_agents(config, config_path)
    if _orchestrator_scope(config):
        _validate_model_routing(
            config,
            config_path,
            load_providers_config(_framework_root(), config),
            _resolve_active_set(
                None, config, _framework_root(), config_path.parent.parent
            ),
        )
    _validate_providers(config, config_path)
    _validate_provider_registry(config_path)
    _validate_orchestrator_topology(config, config_path)
    _validate_repo_containment(config, config_path)
    _validate_artifact_locations(config, config_path, _framework_root())
    _validate_fleet_auth(config, config_path)
    _validate_subagent_permissions(config, config_path)
    _validate_subagent_controls(config, config_path)
    _validate_spec_plan_approval(config, config_path)
    _validate_project_rules(config, config_path)
    _validate_speech_mode(config, config_path)
    _validate_family(config, config_path)
    validate_test_environments(config, config_path)
    from .release_checklist import validate_release_checklist
    validate_release_checklist(config, config_path)

    # #1700: unknown provider-options.<P> keys and invalid/factual entries in
    # the provider-options.<P>.capabilities overlay warn instead of being
    # silently ignored (always runs, independent of the optional jsonschema).
    _emit_provider_option_warnings(config, config_path)

    if not _JSONSCHEMA_AVAILABLE:
        # Explicit, correctly-worded pointer: jsonschema ENABLES this check
        # (issue #737). Kept on stderr and non-fatal so projects without the
        # optional dependency are not broken, only informed.
        print(
            "  i  jsonschema not installed — schema validation skipped "
            "(install jsonschema to enable it).",
            file=sys.stderr,
        )
        return

    schema_path = Path(__file__).resolve().parent.parent.parent / "config/project-config.schema.json"
    if not schema_path.exists():
        schema_path = Path(__file__).resolve().parent.parent.parent / "agent-meta.schema.json"
    if not schema_path.exists():
        return

    try:
        with schema_path.open(encoding="utf-8") as f:
            schema = json.load(f)
        validator = _jsonschema.Draft7Validator(schema)
        errors = sorted(
            # Sections with their own check are judged only there, so the result
            # is the same with and without jsonschema (grace period, IC-6/IC-16).
            (e for e in validator.iter_errors(config) if not _is_judged_elsewhere(e.path)),
            key=lambda e: list(e.path))
        if errors:
            additional = [e for e in errors if e.validator == "additionalProperties"]
            # #1700: unknown provider-options.<Provider>.* keys are warned by
            # _emit_provider_option_warnings() with actionable guidance; keep
            # them non-fatal here. All other additionalProperties are strict
            # typos (#1785).
            strict_additional = [
                e for e in additional
                if not (list(e.path)[:1] == ["provider-options"] and len(e.path) == 2)
            ]
            if strict_additional:
                print(
                    f"ERROR: {config_path}: unknown config key(s) (closed schema, "
                    f"strict typo guard):",
                    file=sys.stderr,
                )
                for err in strict_additional[:5]:
                    path = ".".join(str(p) for p in err.path) or "(root)"
                    print(f"       {path}: {err.message}", file=sys.stderr)
                if len(strict_additional) > 5:
                    print(f"       ... and {len(strict_additional) - 5} more", file=sys.stderr)
                sys.exit(1)

            # Dedupe by the *content* of this run's warnings, not a process-level
            # boolean latch. A second config with different errors must still
            # emit its own warnings (issue #321 / long-lived processes).
            signature = tuple(
                (".".join(str(p) for p in err.path) or "(root)", err.message)
                for err in errors
            )
            key = (str(config_path), signature)
            with _VALIDATION_WARNINGS_LOCK:
                if key in _EMITTED_VALIDATION_WARNINGS:
                    return
                _EMITTED_VALIDATION_WARNINGS.add(key)
            # The hint must NOT read like jsonschema enables suppression: this
            # branch only runs when jsonschema IS installed (the unavailable
            # case returned above), so installing it produces the warnings, not
            # their removal (issue #737).
            print(f"  !  Config validation warnings ({len(errors)}) — "
                  f"fix the reported fields (or run --fill-defaults) to clear "
                  f"them:", file=sys.stderr)
            for err in errors[:5]:  # cap at 5 to avoid noise
                path = ".".join(str(p) for p in err.path) or "(root)"
                print(f"       {path}: {err.message}", file=sys.stderr)
            if len(errors) > 5:
                print(f"       ... and {len(errors) - 5} more", file=sys.stderr)
    except Exception as exc:  # noqa: BLE001 — best-effort, but never silent (#1155)
        # Broken schema JSON, jsonschema.UnknownType, ...: warn, do not crash.
        print(f"  !  WARNING: schema validation skipped: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr)


def _validate_fleet_auth(config: dict, config_path: Path) -> None:
    """Warn when ``auth.oidc.enabled`` lacks issuer/audience (issue #1518, AC 7).

    Warn-only on purpose: sync.py never runs the fleet server, so this must not
    abort a sync. The fleet server itself refuses to start in this state.
    """
    auth = config.get("auth")
    if not isinstance(auth, dict):
        return
    oidc = auth.get("oidc")
    if not isinstance(oidc, dict) or oidc.get("enabled") is not True:
        return
    audience = oidc.get("audience")
    audiences = audience if isinstance(audience, list) else [audience]
    present = {
        "issuer": isinstance(oidc.get("issuer"), str) and oidc["issuer"].strip(),
        "audience": audiences and all(
            isinstance(item, str) and item.strip() for item in audiences),
    }
    missing = [name for name, ok in present.items() if not ok]
    if missing:
        print(f"  !  {config_path}: auth.oidc.enabled is true but "
              f"{' and '.join('auth.oidc.' + name for name in missing)} "
              f"missing — the fleet server will refuse to start.",
              file=sys.stderr)


def _validate_providers(config: dict, config_path: Path) -> None:
    """Hard-reject unknown provider names (issue #732).

    ``ai-provider``, ``ai-providers`` and ``default-provider`` must only
    contain names registered in the provider registry
    (``config/provider-capabilities.yaml`` / ``config/ai-providers.yaml``).
    Before this check an unknown name was silently dropped by
    ``resolve_providers()``, which then fell back to Claude — a typo like
    ``ai-providers: [Claud]`` produced a silent Claude run. Fail loud with the
    registered provider list instead.
    """
    try:
        registry = registered_provider_names(_framework_root())
    except (OSError, ValueError):
        # Optional-file semantics: if the framework registry is unreadable,
        # don't turn that into a config error — resolve_providers() still has
        # its own guard.
        return
    if not registry:
        return
    known = set(registry)

    def _reject(value: object, field: str) -> None:
        print(
            f"ERROR: {config_path}: unknown provider {value!r} in '{field}'.",
            file=sys.stderr,
        )
        print(
            f"  Registered providers: {', '.join(registry)}",
            file=sys.stderr,
        )
        print(
            "  Fix: use one of the registered provider names "
            "(see config/provider-capabilities.yaml).",
            file=sys.stderr,
        )
        sys.exit(1)

    for field in ("ai-provider", "default-provider"):
        value = config.get(field)
        if isinstance(value, str) and value not in known:
            _reject(value, field)

    raw = config.get("ai-providers")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str) and item not in known:
                _reject(item, "ai-providers")
    elif isinstance(raw, str) and raw not in known:
        _reject(raw, "ai-providers")


def _validate_provider_registry(config_path: Path) -> None:
    """Hard-reject invalid provider registry entries (issue #1239 / C3).

    Validates the framework's ``config/ai-providers.yaml`` against
    ``schemas/provider-entry.schema.json``: a known-keys-only entry contract
    (unknown key -> error), declared value types (type error -> error) and the
    required identity fields. Every violation prints ``provider '<name>':
    ... '<field>'`` and aborts with ``sys.exit(1)``, so ``sync.py --validate``
    fails loudly instead of the sync silently reading a misspelled key.

    ``jsonschema`` is optional: ``providers.validate_provider_registry`` has a
    stdlib fallback with the same message contract, so this check runs in both
    environments (unlike the warn-only project-config schema block below).
    """
    try:
        errors = validate_provider_registry(_framework_root())
    except (OSError, ValueError, SyncError):
        # Optional-file semantics: an unreadable framework registry is not a
        # project-config error (load_providers_config has its own guard).
        return
    except Exception as exc:  # noqa: BLE001 — never crash load_config (#1155 F8)
        # Unexpected schema/validator build failures (e.g.
        # jsonschema.exceptions.UnknownType) must warn and skip, exactly like
        # the project-config schema block below: a broken validator is not a
        # hard provider-registry finding, and load_config must not crash.
        print(
            f"  !  WARNING: schema validation skipped: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return
    if not errors:
        return
    print(
        f"ERROR: {config_path}: invalid provider registry entry "
        f"({len(errors)} violation(s)):",
        file=sys.stderr,
    )
    for message in errors:
        print(f"  {message}", file=sys.stderr)
    print(
        "  Fix: correct the field, or extend "
        "schemas/provider-entry.schema.json when a new key is intended.",
        file=sys.stderr,
    )
    sys.exit(1)


#: Token replaced in ``TEST_COMMANDS``/``CODE_QUALITY_RULES`` (IC-05/AC-13).
PYTEST_BASETEMP_TOKEN = "{{PYTEST_BASETEMP}}"


def _shell_double_quote(value: str) -> str:
    """Escape *value* so it is literal inside shell double quotes.

    Inside ``"..."`` the shell still expands ``$`` and backticks and treats a
    backslash as an escape, so those characters must be escaped; everything
    else (spaces included) is already literal.
    """
    return (value.replace("\\", "\\\\").replace("$", "\\$")
            .replace("`", "\\`").replace('"', '\\"'))


def _replace_pytest_basetemp_token(value: str, basetemp: str) -> str:
    """Replace ``{{PYTEST_BASETEMP}}`` with the shell-quoted basetemp (AC-13/AC-34).

    The value is embedded as ``--basetemp="<path>"`` (with ``$``/backtick/
    backslash escaped) so a temp root containing spaces survives
    ``shlex.split`` as exactly one argument and a path containing shell
    metacharacters is not expanded. An already-quoted token
    (``"{{PYTEST_BASETEMP}}"``) is rewritten without doubling the quotes.
    ``basetemp`` is validated upstream by :func:`lib.tmp_paths.resolve_pytest_basetemp`.
    """
    quoted = _shell_double_quote(basetemp)
    if f'"{PYTEST_BASETEMP_TOKEN}"' in value:
        value = value.replace(f'"{PYTEST_BASETEMP_TOKEN}"', quoted)
    return value.replace(PYTEST_BASETEMP_TOKEN, f'"{quoted}"')


def _path_is_inside(root: Path, candidate: str) -> bool:
    """True when ``candidate`` resolves to ``root`` or below (realpath-based)."""
    try:
        base = os.path.realpath(os.fspath(root))
        return os.path.commonpath([base, os.path.realpath(candidate)]) == base
    except ValueError:  # different drives
        return False


def _validate_repo_containment(config: dict, config_path: Path) -> None:
    """Hard-validate the optional 'repo_containment' block (spec §4.3).

    Structure and path checks run ALWAYS — even when the mode is disabled
    (``enabled: false``) — so enabling it later never surfaces a dormant
    misconfiguration. Any violation prints a clear stderr message (including
    the offending value/path) and aborts the sync via ``sys.exit(1)``: the
    only hard exit for containment.
    """
    rc = config.get("repo_containment")
    if rc is None:
        return

    def _fail(message: str) -> None:
        print(f"ERROR: {config_path}: {message}", file=sys.stderr)
        sys.exit(1)

    if not isinstance(rc, dict):
        _fail(
            "invalid 'repo_containment': expected a mapping, "
            f"got {type(rc).__name__}."
        )

    if "enabled" in rc and not isinstance(rc["enabled"], bool):
        _fail(
            "invalid 'repo_containment.enabled': expected true/false (bool), "
            f"got {rc['enabled']!r} ({type(rc['enabled']).__name__})."
        )

    # Issue #1637: the protected-path write override is a widening switch, so
    # a non-boolean value is a hard error rather than a silent safe-side.
    if "allow-protected-write" in rc and not isinstance(
        rc["allow-protected-write"], bool
    ):
        _fail(
            "invalid 'repo_containment.allow-protected-write': expected "
            f"true/false (bool), got {rc['allow-protected-write']!r} "
            f"({type(rc['allow-protected-write']).__name__})."
        )

    overrides = rc.get("provider-overrides")
    if overrides is not None:
        if not isinstance(overrides, dict):
            _fail(
                "invalid 'repo_containment.provider-overrides': expected a "
                f"mapping, got {type(overrides).__name__}."
            )
        try:
            registry = registered_provider_names(_framework_root())
        except (OSError, ValueError) as exc:
            registry = []
            # Degraded state: an empty registry makes the `if known and ...`
            # guard below skip the unknown-provider check entirely, silently
            # accepting a typo'd provider name. Make that visible instead.
            print(
                f"  !  WARNING: {config_path}: provider registry could not be "
                "read — skipping the unknown-provider check for "
                f"'repo_containment.provider-overrides' ({exc}).",
                file=sys.stderr,
            )
        known = set(registry)
        for provider, entry in overrides.items():
            if known and provider not in known:
                _fail(
                    f"unknown provider {provider!r} in "
                    "'repo_containment.provider-overrides'. "
                    f"Registered providers: {', '.join(registry)}"
                )
            if not isinstance(entry, dict):
                _fail(
                    f"invalid 'repo_containment.provider-overrides.{provider}': "
                    f"expected a mapping, got {type(entry).__name__}."
                )
            if "enabled" in entry and not isinstance(entry["enabled"], bool):
                _fail(
                    "invalid 'repo_containment.provider-overrides."
                    f"{provider}.enabled': expected true/false (bool), got "
                    f"{entry['enabled']!r} ({type(entry['enabled']).__name__})."
                )

    # Issue #1415: harness extra-root keys (repo-local sources are rejected).
    extra_error = extra_roots_config_error(rc, config_path.parent.parent)
    if extra_error:
        _fail(extra_error)

    sink = rc.get("tmp-sink")
    if sink is None:
        return
    if not isinstance(sink, dict):
        _fail(
            "invalid 'repo_containment.tmp-sink': expected a mapping, "
            f"got {type(sink).__name__}."
        )

    for key in ("enabled", "gitignore"):
        if key in sink and not isinstance(sink[key], bool):
            _fail(
                f"invalid 'repo_containment.tmp-sink.{key}': expected "
                f"true/false (bool), got {sink[key]!r} "
                f"({type(sink[key]).__name__})."
            )

    cleanup = sink.get("cleanup")
    if cleanup is not None and cleanup not in TMP_SINK_CLEANUP_MODES:
        _fail(
            "invalid 'repo_containment.tmp-sink.cleanup': expected one of "
            f"{', '.join(TMP_SINK_CLEANUP_MODES)}, got {cleanup!r}."
        )

    # system-temp-exception matrix (AC-15/AC-38, IC-12). Validated here — the
    # single hard exit — so the resolver can stay non-exiting library code. An
    # absent block inherits the framework defaults (enabled + pytest-basetemp)
    # and is always valid.
    exception = sink.get("system-temp-exception")
    if exception is not None:
        if not isinstance(exception, dict):
            _fail(
                "invalid 'repo_containment.tmp-sink.system-temp-exception': "
                f"expected a mapping, got {type(exception).__name__}."
            )
        for key in ("enabled", "pytest-basetemp", "toolchain-caches"):
            if key in exception and not isinstance(exception[key], bool):
                _fail(
                    "invalid 'repo_containment.tmp-sink.system-temp-exception."
                    f"{key}': expected true/false (bool), got "
                    f"{exception[key]!r} ({type(exception[key]).__name__})."
                )
        exc_enabled = exception.get("enabled", True)
        exc_pytest_basetemp = exception.get("pytest-basetemp", True)
        if exc_pytest_basetemp and not exc_enabled:
            _fail(
                "invalid 'repo_containment.tmp-sink.system-temp-exception': "
                "'pytest-basetemp: true' requires 'enabled: true'."
            )
        exc_toolchain_caches = exception.get("toolchain-caches", False)
        if exc_toolchain_caches and not exc_enabled:
            _fail(
                "invalid 'repo_containment.tmp-sink.system-temp-exception': "
                "'toolchain-caches: true' requires 'enabled: true'."
            )
        reason = exception.get("reason")
        if exc_enabled and (not isinstance(reason, str) or not reason.strip()):
            _fail(
                "invalid 'repo_containment.tmp-sink.system-temp-exception."
                "reason': required when the exception is enabled "
                "(document why writes leave the repo)."
            )
        explicit_root = exception.get("temp-root")
        if explicit_root is not None:
            problem = temp_root_error(
                explicit_root, config_path.parent.parent,
                resolve_sink_absolute(config_path.parent.parent, config),
            )
            if problem:
                _fail(
                    "invalid 'repo_containment.tmp-sink.system-temp-exception."
                    f"temp-root': {problem}."
                )
        sink_enabled = sink.get("enabled", True)
        uses_system_temp = exc_pytest_basetemp and (
            exc_enabled or not sink_enabled
        )
        if uses_system_temp:
            # Un-pinned root: the framework pin TMPDIR=<sink> is not evidence
            # about the platform temp root (#1189).
            project_root = config_path.parent.parent
            try:
                temp_root = system_temp_root(
                    project_root, resolve_sink_absolute(project_root, config),
                    explicit_root,
                )
            except TmpSinkError as exc:
                _fail(str(exc))
            if _path_is_inside(project_root, temp_root):
                _fail(
                    "tmp-sink.system-temp-exception: platform temp root "
                    f"{temp_root!r} is inside the project root — the "
                    "exception cannot take effect. If this is a stale "
                    "framework pin: open a new shell or re-run "
                    "'python scripts/sync.py'."
                )

    path = sink.get("path")
    if path is not None:
        project_root = config_path.parent.parent
        error = tmp_sink_path_error(path, project_root)
        if not error and isinstance(path, str):
            error = tmp_sink_location_error(path, project_root)
        if error:
            _fail(
                f"invalid 'repo_containment.tmp-sink.path' {path!r}: {error}. "
                "Migration: change tmp-sink.path to a relative path inside "
                "the repo, e.g. '.tmp' (default) or 'scratch/out'."
            )


#: Classes whose ``mode: off`` keeps audit evidence through a documented
#: frontmatter sink instead of an explicit parent (Spec §3.1, se-critic.md).
#: The sink only exists while the SE cascade is active.
_FRONTMATTER_SINK_CLASSES = frozenset({"reviews"})

#: Classes that may be switched off outright (Spec §4.1 / AC-11):
#: ``se-requirements`` is the cascade root (no parent exists) and
#: ``se-decomposition`` may be written directly by the architect.
_MODE_OFF_EXEMPT = frozenset({"se-requirements", "se-decomposition"})


def _se_cascade_active(config: dict) -> bool:
    """True when the systems-engineering cascade is enabled in this config."""
    block = config.get("systems-engineering")
    if isinstance(block, dict) and block.get("enabled"):
        return True
    return bool(config.get("SE_ENABLED"))


def _validate_artifact_locations(
    config: dict, config_path: Path, agent_meta_root: Path
) -> None:
    """Hard-validate the semantic ``artifact-locations`` matrix (Spec §4.1).

    The T4 resolver owns the individual ``validate_*`` helpers and the stable
    error codes; this hook translates their ``ArtifactLocationsError`` into a
    user-facing stderr line plus ``sys.exit(1)``. It runs independently of
    jsonschema and always performs the structural checks, even when the matrix
    master switch is ``enabled: false`` — only the SE start-critical check is
    cascade-dependent.

    Check order: structure -> kind -> naming -> path -> mode/parent ->
    SE start-critical -> subdir -> preset -> scratch single source ->
    legacy intersection -> unmanaged intersection.
    """
    section = config.get("artifact-locations")
    if not isinstance(section, dict) or not section:
        return

    def _fail(code: str, message: str) -> None:
        print(f"ERROR: {config_path}: {code}: {message}", file=sys.stderr)
        sys.exit(1)

    def _fail_error(error: ArtifactLocationsError, field: Optional[str] = None) -> None:
        message = error.message
        if field is not None:
            message = f"invalid '{field}': {message}"
        _fail(error.code, message)

    raw_classes = section.get("classes") or {}
    classes = raw_classes if isinstance(raw_classes, dict) else {}
    valid_names = {
        name for name in classes if isinstance(classes[name], dict) and name in CLASS_REGISTRY
    }

    # 1. kind: class-scoped enum, checked independently of jsonschema (AC-13).
    for name in valid_names:
        kind_value = classes[name].get("kind", ()) or ()
        values = [kind_value] if isinstance(kind_value, str) else kind_value
        for value in values:
            try:
                validate_kind(value, name)
            except ArtifactLocationsError as exc:
                _fail_error(exc)

    # 2. naming: closed token canon + class applicability (D3).
    for name in valid_names:
        naming = classes[name].get("naming")
        if naming:
            try:
                validate_naming(naming, name)
            except ArtifactLocationsError as exc:
                _fail_error(exc)

    # 3. path structure: always relative and inside the project root.
    for name in valid_names:
        path = classes[name].get("path")
        if path:
            try:
                validate_path(path, name)
            except ArtifactLocationsError as exc:
                _fail_error(exc)

    # 4. mode + fallback-parent.
    cascade_active = _se_cascade_active(config)
    for name in valid_names:
        entry = classes[name]
        mode = entry.get("mode")
        parent = entry.get("fallback-parent")
        if parent is not None and parent not in CLASS_REGISTRY:
            _fail(
                "artifact-locations.fallback-parent-unknown",
                f"invalid 'artifact-locations.classes.{name}.fallback-parent': "
                f"unknown class '{parent}'",
            )
        if name in _MODE_OFF_EXEMPT:
            continue
        has_sink = cascade_active and name in _FRONTMATTER_SINK_CLASSES
        if mode == "off" and parent is None and not has_sink:
            _fail(
                "artifact-locations.mode-parent-missing",
                f"invalid 'artifact-locations.classes.{name}.mode': 'off' "
                "requires 'fallback-parent' or a frontmatter sink",
            )

    # 5. SE start-critical: only with an active cascade (AC-11).
    se_requirements = classes.get("se-requirements")
    if (
        cascade_active
        and isinstance(se_requirements, dict)
        and se_requirements.get("mode") == "off"
    ):
        _fail(
            "artifact-locations.se-required-off",
            "invalid 'artifact-locations.classes.se-requirements.mode': the "
            "cascade cannot start without requirements — 'se-decomposition' "
            "is the allowed alternative",
        )

    # 6. subdir: a single flat path segment for SE leaf classes.
    for name in valid_names:
        subdir = classes[name].get("subdir")
        if subdir:
            try:
                validate_subdir(subdir, name)
            except ArtifactLocationsError as exc:
                _fail_error(exc)

    # 7. preset: unknown names are hard errors (no silent default fallback).
    preset_name = section.get("preset")
    if preset_name is not None:
        try:
            validate_preset(preset_name, load_presets(agent_meta_root))
        except ArtifactLocationsError as exc:
            _fail_error(exc, field="artifact-locations.preset")

    # 8. scratch single source (D1): a hard error even with enabled: false,
    #    because two write targets for one sink are never acceptable.
    try:
        validate_scratch_sources(config, classes)
    except ArtifactLocationsError as exc:
        _fail_error(exc)

    # 9./10. legacy[] and unmanaged[] may not shadow an active class path.
    matrix = resolve_artifact_locations(config, agent_meta_root, None)
    active_paths = {resolved.path for resolved in matrix.classes.values() if resolved.path}
    for key, code in (
        ("legacy", "artifact-locations.legacy-intersect"),
        ("unmanaged", "artifact-locations.unmanaged-intersect"),
    ):
        entries = section.get(key) or ()
        if not isinstance(entries, (list, tuple)):
            continue
        for entry in entries:
            if entry in active_paths:
                _fail(
                    code,
                    f"invalid 'artifact-locations.{key}': '{entry}' is also an active class path",
                )


def _validate_subagent_controls(config: dict, config_path: Path) -> None:
    """Hard-validate the subagent-control values (issue #1531).

    Every per-role value (project override maps and ``role-defaults.yaml``
    attributes) must have the documented type before a render could silently
    drop it: ``maxTurns`` a positive integer, ``effort`` one of the documented
    levels, ``skills`` a non-empty list of non-empty strings, ``omitClaudeMd``
    a boolean. The dispatcher metadata must be a list of role names. Shared
    with the consistency path via
    ``subagent_controls.subagent_control_violations``.
    """
    from .subagent_controls import subagent_control_violations

    messages = subagent_control_violations(config, _framework_root())
    if not messages:
        return
    for message in messages:
        print(f"ERROR: {config_path}: {message}", file=sys.stderr)
    sys.exit(1)


def _validate_subagent_permissions(config: dict, config_path: Path) -> None:
    """Hard-validate ``subagent_permissions`` (Feature A, §4.2).

    The ONLY place with a hard exit for the policy; every read path
    (consistency, Admin UI) uses the non-exiting resolver in
    ``subagent_permissions.py`` instead.

    Always validates structure/enum. When the effective mode is ``strict`` for
    at least one active provider, every active role's RESOLVED template (real
    override chain via ``collect_sources`` + ``extends:`` composition) must
    declare a non-empty ``tools:`` list (B2/Q2). The structured return format is
    intentionally not checked here — it is not verifiable at config time.
    """
    block = config.get("subagent_permissions")
    if block is None:
        return
    if not isinstance(block, dict):
        print(
            f"ERROR: {config_path}: 'subagent_permissions' must be a mapping, "
            f"got {type(block).__name__}.",
            file=sys.stderr,
        )
        sys.exit(1)

    # ── 1. Structure / enum (always) ─────────────────────────────────────
    mode_value = block.get("mode")
    if mode_value is not None and normalize_subagent_permission_mode(mode_value) is None:
        print(
            f"ERROR: {config_path}: invalid subagent_permissions.mode "
            f"{mode_value!r}. Valid values are: "
            f"{sorted(_VALID_SUBAGENT_PERMISSION_MODES)}.",
            file=sys.stderr,
        )
        sys.exit(1)

    overrides = block.get("provider-overrides")
    if overrides is not None and not isinstance(overrides, dict):
        print(
            f"ERROR: {config_path}: 'subagent_permissions.provider-overrides' "
            f"must be a mapping, got {type(overrides).__name__}.",
            file=sys.stderr,
        )
        sys.exit(1)

    if isinstance(overrides, dict) and overrides:
        try:
            registry = registered_provider_names(_framework_root())
        except (OSError, ValueError):
            registry = []
        known = set(registry)
        for provider, entry in sorted(overrides.items()):
            if registry and provider not in known:
                print(
                    f"ERROR: {config_path}: unknown provider {provider!r} in "
                    "'subagent_permissions.provider-overrides'.",
                    file=sys.stderr,
                )
                print(
                    f"  Registered providers: {', '.join(registry)}",
                    file=sys.stderr,
                )
                print(
                    "  Fix: use one of the registered provider names "
                    "(see config/provider-capabilities.yaml).",
                    file=sys.stderr,
                )
                sys.exit(1)
            if not isinstance(entry, dict):
                print(
                    f"ERROR: {config_path}: "
                    f"'subagent_permissions.provider-overrides.{provider}' must "
                    f"be a mapping, got {type(entry).__name__}.",
                    file=sys.stderr,
                )
                sys.exit(1)
            entry_mode = entry.get("mode")
            if entry_mode is not None and normalize_subagent_permission_mode(entry_mode) is None:
                print(
                    f"ERROR: {config_path}: invalid "
                    f"subagent_permissions.provider-overrides.{provider}.mode "
                    f"{entry_mode!r}. Valid values are: "
                    f"{sorted(_VALID_SUBAGENT_PERMISSION_MODES)}.",
                    file=sys.stderr,
                )
                sys.exit(1)

    # ── 2. Strict obligation on active roles ─────────────────────────────
    agent_meta_root = _framework_root()
    try:
        provider_config = load_providers_config(agent_meta_root)
        active_providers = resolve_providers(config, provider_config)
    except ValueError:
        # _validate_providers() already hard-failed on unknown provider names;
        # this guard only protects direct callers.
        return

    strict_active = any(
        resolve_effective_subagent_permission_mode(config, provider) == "strict"
        for provider in active_providers
    )
    if not strict_active:
        return

    platforms = config.get("platforms", [])
    role_map = build_role_map(agent_meta_root)
    # #958, R11/IC-6: the consumer project root is the second role source --
    # without it a project role is silently absent from this scan (its token
    # view would contradict the rendered reality). Same derivation as the
    # ActiveSet below (config_path = <project>/.meta-config/project.yaml).
    project_root = config_path.parent.parent
    role_sources, _ = collect_sources(
        agent_meta_root, platforms, project_root=project_root)
    # Semantics change (IC-18 no. 18): without a `roles:` key this scan used
    # "all roles with a source"; it now uses the ActiveSet. load_config has no
    # sync context, so the ActiveSet is computed locally (strict mode only).
    active_set = compute_active_set(
        config, agent_meta_root, project_root, warn_sink=[])
    orch_mode = _resolve_orch_mode(config.get("orchestrator", {}))

    active_roles: list[str] = []
    for role in role_map:
        # Only roles the provider sync actually generates as files are in
        # scope (a role without a resolved source file is never written).
        if role not in role_sources:
            continue
        if not active_set.has(role):
            continue
        if role == "orchestrator" and orch_mode == "main-chat":
            continue
        active_roles.append(role)

    # Project-local roles (#958, R11): they are not part of the framework
    # ROLE_MAP, so the loop above never visits them. The ActiveSet knows them
    # (source == "project"); only roles with a resolved source file are in
    # scope, exactly like the framework roles.
    for role in sorted(active_set.roles):
        if active_set.sources.get(role) != "project":
            continue
        if role in role_sources:
            active_roles.append(role)

    missing = missing_tools_roles(
        active_roles, agent_meta_root, platforms, project_root=project_root)
    if not missing:
        return

    def _rel_source(path: Path) -> str:
        try:
            return str(path.relative_to(agent_meta_root)).replace("\\", "/")
        except ValueError:
            return str(path)

    print(
        f"ERROR: {config_path}: subagent_permissions.mode='strict' requires an "
        "explicit",
        file=sys.stderr,
    )
    print(
        "  allow/deny declaration (a non-empty `tools:` list) for every active "
        "role.",
        file=sys.stderr,
    )
    print("  Missing tools:", file=sys.stderr)
    width = max((len(role) for role in missing), default=0)
    for role in missing:
        source = role_sources.get(role)
        source_label = _rel_source(source) if source is not None else "(unresolved)"
        print(f"    {role:<{width}}  -> {source_label}", file=sys.stderr)
    print(
        "  Fix: add a `tools:` list to the resolved template path above, or set",
        file=sys.stderr,
    )
    print(
        "  subagent_permissions.mode to 'warn' or 'off'.",
        file=sys.stderr,
    )
    sys.exit(1)


def _validate_spec_plan_approval(config: dict, config_path: Path) -> None:
    """Hard-validate ``spec-plan-workflow.approval`` (issue #1337, IC-2).

    The ONLY place with a hard exit for the approval mode; every read path
    uses the non-exiting ``approval.resolve_approval_mode`` instead. Runs
    regardless of ``spec-plan-workflow.enabled`` -- structure checks always
    run, so a later opt-in never surfaces a dormant misconfiguration.

    ``approval.mode: null`` is rejected on purpose (unlike
    ``_validate_subagent_permissions``, which skips a ``None`` mode): a
    ``None`` value is a configuration error, not a default, and must never
    reach the render.
    """
    block = config.get("spec-plan-workflow")
    if not isinstance(block, dict) or "approval" not in block:
        return
    approval = block["approval"]
    if not isinstance(approval, dict):
        print(
            f"ERROR: {config_path}: 'spec-plan-workflow.approval' must be a "
            f"mapping, got {type(approval).__name__}.",
            file=sys.stderr,
        )
        sys.exit(1)
    unknown = sorted(set(approval) - {"mode"})
    if unknown:
        print(
            f"ERROR: {config_path}: unknown key "
            f"'spec-plan-workflow.approval.{unknown[0]}'. "
            "Allowed keys: ['mode'].",
            file=sys.stderr,
        )
        sys.exit(1)
    if "mode" in approval:
        mode = approval["mode"]
        if not isinstance(mode, str) or mode not in VALID_MODES:
            print(
                f"ERROR: {config_path}: invalid "
                f"spec-plan-workflow.approval.mode {mode!r}. Valid values "
                f"are: {sorted(VALID_MODES)}.",
                file=sys.stderr,
            )
            sys.exit(1)


def _validate_model_inheritance(config: dict, config_path: Path) -> None:
    """Hard-validate 'model-inherit-main-chat' typing and mutual exclusivity.

    Any violation aborts via SystemExit(1) — same fatal pattern load_config()
    already uses for YAML/JSON parse errors. Checks:

    1. The block must be a mapping and every provider entry must be a bool.
       Non-bool values would be silently ignored by resolve_model(), so they
       are rejected here instead of being swallowed.

    2. 'model-override-all' and 'model-inherit-main-chat' are mutually
       exclusive per provider: resolve_model() returns on a truthy
       override-all entry before inheritance is ever consulted, so a truthy
       value in both for the same provider is a config bug.
       'false' counts as unset; different providers never conflict.

    3. Soft check (warning only, sync continues): if inheritance is active
       for a provider but 'model-overrides' still defines per-role entries
       for the same provider (nested per-provider mapping or legacy flat
       role map, the latter applying to Claude only), those entries are
       dead config — resolve_model() takes the inherit branch before ever
       consulting them. Each affected provider gets a single-line stderr
       warning; this never aborts the sync.
    """
    inherit = config.get("model-inherit-main-chat")
    if not inherit:  # missing / empty / falsy scalar — nothing to validate
        return

    if not isinstance(inherit, dict):
        print(
            f"ERROR: {config_path}: invalid 'model-inherit-main-chat': "
            f"expected a mapping of provider -> true/false, "
            f"got {type(inherit).__name__}.",
            file=sys.stderr,
        )
        sys.exit(1)

    type_errors = [
        f"  '{provider}': expected true/false (bool), got {value!r} "
        f"({type(value).__name__})"
        for provider, value in sorted(inherit.items())
        if not isinstance(value, bool)
    ]
    if type_errors:
        print(
            f"ERROR: {config_path}: invalid 'model-inherit-main-chat' entries "
            "(every provider entry must be a bool):",
            file=sys.stderr,
        )
        for type_error in type_errors:
            print(type_error, file=sys.stderr)
        sys.exit(1)

    override_all = config.get("model-override-all")
    if isinstance(override_all, dict):
        conflicts = [
            provider
            for provider, value in sorted(inherit.items())
            if value and override_all.get(provider)
        ]
        if conflicts:
            print(
                f"ERROR: {config_path}: conflicting model configuration for "
                f"provider(s): {', '.join(conflicts)}.",
                file=sys.stderr,
            )
            for provider in conflicts:
                print(
                    f"  Provider '{provider}' is set in BOTH 'model-override-all' AND "
                    "'model-inherit-main-chat' — these two keys are mutually exclusive "
                    "per provider.",
                    file=sys.stderr,
                )
                print(
                    f"  Fix: delete one of the two keys for '{provider}', e.g. remove "
                    f"the '{provider}: ...' line under 'model-override-all:' OR remove "
                    f"'{provider}' (or the whole block) under 'model-inherit-main-chat:'.",
                    file=sys.stderr,
                )
            sys.exit(1)

    # Soft check (warning only): per-role entries under 'model-overrides'
    # for a provider with active inheritance are dead config —
    # resolve_model() returns on the inherit branch before consulting them.
    overrides = config.get("model-overrides")
    if isinstance(overrides, dict):
        shadowed = [
            (provider, sorted(roles))
            for provider, roles in sorted(overrides.items())
            if inherit.get(provider) and isinstance(roles, dict) and roles
        ]
        for provider, role_names in shadowed:
            print(
                f"  !  WARNING: {config_path}: 'model-inherit-main-chat' is "
                f"active for provider '{provider}', so the per-role entries "
                f"under 'model-overrides.{provider}' ({', '.join(role_names)}) "
                "are ignored — remove them or disable inheritance.",
                file=sys.stderr,
            )
        # Legacy flat shape ('model-overrides.<role>: <tier>') applies only to
        # providers with the 'model-overrides-flat' capability (see
        # roles.py::resolve_model, SR-A-13) — warn when dead.
        _pcs = load_providers_config(Path(__file__).resolve().parents[2], config)
        flat_providers = [
            p for p in sorted(inherit)
            if inherit.get(p) and provider_has_capability(_pcs.get(p), "model-overrides-flat")
        ]
        flat_roles = sorted(
            role
            for role, value in overrides.items()
            if flat_providers and not isinstance(value, dict)
        )
        if flat_roles:
            print(
                f"  !  WARNING: {config_path}: 'model-inherit-main-chat' is "
                f"active for provider '{', '.join(flat_providers)}', so the flat per-role entries "
                f"under 'model-overrides' ({', '.join(flat_roles)}) "
                "are ignored — remove them or disable inheritance.",
                file=sys.stderr,
            )


# ---------------------------------------------------------------------------
# Orchestrator model routing (SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07, IC-5)
# ---------------------------------------------------------------------------

#: Enum values of ``orchestrator(.provider-overrides.<P>).model-routing``.
_ROUTING_MODES = ("static", "orchestrator-decides")

#: Boolean ignore switches (``model-routing.ignore-type`` is checked here).
_ROUTING_IGNORE_FLAGS = (
    "ignore-tiers",
    "ignore-free",
    "ignore-preferred",
    "ignore-local",
)

#: Model source allowlist vocabulary and the ignore keys a same-scope conflict
#: is checked against (SPEC-model-source-allowlist, IC-3).
_ALLOWLIST_SOURCES = ("tiers", "free", "preferred", "local")
_ALLOWLIST_IGNORE_KEYS = (
    "ignore-tiers",
    "ignore-free",
    "ignore-preferred",
    "ignore-local",
)

#: Keys whose presence in the *project* turns on the empty-pool check; registry
#: defaults alone never trigger it (IC-5).
_ROUTING_PROJECT_KEYS = frozenset(
    {
        "model",
        "model-routing",
        "ignore-tiers",
        "ignore-free",
        "ignore-preferred",
        "ignore-local",
        "allowed-sources",
        "apply-to-orchestrator",
        "allow-free-for-security",
        "allow-local-for-security",
        "free-models",
        "preferred-models",
        "local-models",
        "local-workers",
        "local-delegation",
        "model-literal-overrides",
    }
)

#: Allowed keys of a ``local-delegation`` block (IC-3; schema
#: ``additionalProperties: false`` is only soft-validated in the CLI).
_LOCAL_DELEGATION_BLOCK_KEYS = frozenset(
    {
        "mode",
        "allowed-roles",
        "max-task-size",
        "on-zero-write",
        "runtime-instructions",
    }
)

#: ``best_for`` contract (AC-13): one line, at most this many characters.
_BEST_FOR_MAX_LENGTH = 120


def _orchestrator_scope(config: dict) -> dict:
    """The global ``orchestrator`` block as a mapping (``{}`` when absent)."""
    orchestrator = config.get("orchestrator")
    return orchestrator if isinstance(orchestrator, dict) else {}


def _provider_scope(config: dict, provider: str) -> dict:
    """``orchestrator.provider-overrides.<provider>`` as a mapping."""
    overrides = _orchestrator_scope(config).get("provider-overrides")
    if not isinstance(overrides, dict):
        return {}
    scope = overrides.get(provider)
    return scope if isinstance(scope, dict) else {}


def _provider_entry(provider_config: dict, provider: str) -> dict:
    """One provider registry entry as a mapping (``{}`` for absent/invalid)."""
    entry = (provider_config or {}).get(provider)
    return entry if isinstance(entry, dict) else {}


def _routing_project_configured(config: dict, provider: str) -> bool:
    """True when the project (global or provider scope) sets a routing key."""
    if any(key in _orchestrator_scope(config) for key in _ROUTING_PROJECT_KEYS):
        return True
    return any(key in _provider_scope(config, provider) for key in _ROUTING_PROJECT_KEYS)


def _routing_scopes(config: dict):
    """Yield ``(label, scope)`` for the global block and every provider override."""
    orchestrator = _orchestrator_scope(config)
    if not orchestrator:
        return
    yield "orchestrator", orchestrator
    overrides = orchestrator.get("provider-overrides")
    if not isinstance(overrides, dict):
        return
    for provider in sorted(overrides):
        scope = overrides[provider]
        if isinstance(scope, dict):
            yield f"orchestrator.provider-overrides.{provider}", scope


def _collector_raw_list(
    config: dict, provider_config: dict, provider: str, key: str
) -> tuple[object, bool]:
    """Effective raw collector list and whether it came from the project.

    Mirrors :func:`scripts.lib.roles._collector_entries`: a project list replaces
    the registry list wholly; the raw (un-normalized) entries are returned so the
    validator can see type errors the resolver would silently coerce.
    """
    override = _provider_scope(config, provider)
    if key in override:
        return override[key], True
    return _provider_entry(provider_config, provider).get(key), False


def _collector_model_violation(
    model: str, provider: str, provider_config: dict
) -> str:
    """Reason why a formatted collector model id violates the provider contract."""
    entry = _provider_entry(provider_config, provider)
    model_format = str(entry.get("model-format") or "{model}")
    if "{model}" in model_format:
        prefix, _, suffix = model_format.partition("{model}")
        if prefix and model.startswith(prefix + prefix):
            return (
                f"model {model!r} carries the model-format prefix twice "
                f"(model-format {model_format!r})"
            )
        if not (model.startswith(prefix) and model.endswith(suffix)):
            return f"model {model!r} does not match model-format {model_format!r}"
    transform = entry.get("agent-transform")
    pattern = transform.get("model-pattern") if isinstance(transform, dict) else None
    if pattern:
        try:
            if not re.fullmatch(str(pattern), model):
                return f"model {model!r} does not match model-pattern {pattern!r}"
        except re.error:
            # A broken registry pattern is a registry defect, not an entry error.
            pass
    catalog = entry.get("model-catalog")
    # Q6: catalog containment only when the provider declares a catalog.
    if isinstance(catalog, list) and catalog:
        catalog_ids = {str(item) for item in catalog}
        if model.split("#", 1)[0] not in catalog_ids:
            return f"model {model!r} is not in the provider model-catalog"
    return ""


def _effective_role_literal(
    provider: str, provider_config: dict, config: dict, role: str = "orchestrator"
) -> str:
    """Effective per-role literal (project > registry), ``""`` when unset.

    Mirrors :func:`scripts.lib.provider_transform._effective_model_literal` for
    the role map only: the provider-wide ``model-literal`` is deliberately NOT
    part of this value (it is the ``literal-shadow`` WARNING, not a double pin).
    """
    effective: dict = {}
    registry = _provider_entry(provider_config, provider).get(
        "model-literal-overrides"
    )
    project = _provider_scope(config, provider).get("model-literal-overrides")
    if isinstance(registry, dict):
        effective.update(registry)
    if isinstance(project, dict):
        effective.update(project)
    literal = effective.get(role)
    return str(literal) if literal else ""


def _validate_collector_entries(
    config: dict,
    provider: str,
    provider_config: dict,
    error,
) -> None:
    """Validate the effective collector lists of one provider (AC-13)."""
    from .roles import apply_model_format

    seen: dict[str, str] = {}
    for key in ("free-models", "preferred-models", "local-models"):
        raw, from_project = _collector_raw_list(config, provider_config, provider, key)
        if not isinstance(raw, list):
            # Wrong container types are a schema warning, not an IC-5 code; the
            # resolver already treats them as "no entries".
            continue
        for index, item in enumerate(raw):
            location = (
                f"orchestrator.provider-overrides.{provider}.{key}[{index}]"
                if from_project
                else f"{provider}.{key}[{index}] (registry)"
            )
            if isinstance(item, dict):
                model = item.get("model")
                best_for = item.get("best_for")
            elif isinstance(item, str):
                model, best_for = item, None
            else:
                model, best_for = None, None
            if not isinstance(model, str) or not model.strip():
                error(
                    "model-collector.empty-model",
                    f"{location}: model must be a non-empty string "
                    f"(got {model!r})",
                )
                continue
            if best_for is not None and (
                not isinstance(best_for, str)
                or not best_for.strip()
                or "\n" in best_for
                or "\r" in best_for
                or len(best_for) > _BEST_FOR_MAX_LENGTH
            ):
                error(
                    "model-collector.best-for-invalid",
                    f"{location}: best_for must be a non-empty single line of "
                    f"at most {_BEST_FOR_MAX_LENGTH} characters "
                    f"(got {best_for!r})",
                )
            formatted = apply_model_format(model, provider_config, provider)
            if formatted in seen:
                error(
                    "model-collector.duplicate",
                    f"{location}: model {formatted!r} duplicates {seen[formatted]}",
                )
            else:
                seen[formatted] = location
            violation = _collector_model_violation(formatted, provider, provider_config)
            if violation:
                error("model-collector.invalid-model", f"{location}: {violation}")


def _validate_literal_roles(
    config: dict, provider: str, provider_config: dict, error
) -> None:
    """``model-literal-overrides`` keys must exist in the roles registry."""
    from .roles import load_roles_config

    known_roles = set(load_roles_config(_framework_root()).get("roles") or {})
    if not known_roles:
        return
    effective: dict = {}
    registry = _provider_entry(provider_config, provider).get(
        "model-literal-overrides"
    )
    project = _provider_scope(config, provider).get("model-literal-overrides")
    if isinstance(registry, dict):
        effective.update(registry)
    if isinstance(project, dict):
        effective.update(project)
    for role in sorted(effective):
        if role not in known_roles:
            error(
                "model-literal.unknown-role",
                f"{provider}: model-literal-overrides role {role!r} is not in "
                "the roles registry",
            )


def _validate_model_range(config: dict, config_path: Path) -> None:
    """Hard-validate the optional top-level ``model_range`` policy.

    Single load-time owner of every ``model-range.*`` ERROR code. Violations
    abort with ``sys.exit(1)`` (stderr, one
    ``ERROR: <path>: <code>: <message>`` line per finding). Missing
    ``model_range`` is a silent no-op (AC-1); an empty mapping is accepted
    and inert. ``min == max`` is valid (acts as a pin) and monotonicity is
    checked over the present subset only (sparse blocks allowed).

    Codes: ``model-range.invalid`` (block/entry not a mapping with string
    ``min``/``max``), ``model-range.size-unknown`` (key not in
    ``MODEL_RANGE_SIZES``), ``model-range.tier-unknown`` (bound not in
    ``_KNOWN_TIERS``), ``model-range.min-above-max`` (names the size),
    ``model-range.non-monotone`` (names the offending size pair).
    Stdlib only, provider-agnostic.
    """
    if "model_range" not in config:
        return
    block = config["model_range"]
    errors: list[tuple[str, str]] = []

    def error(code: str, message: str) -> None:
        errors.append((code, message))

    if not isinstance(block, dict):
        error(
            "model-range.invalid",
            f"model_range must be a mapping of size class to {{min, max}}, "
            f"got {type(block).__name__}",
        )
    else:
        _collect_model_range_errors(block, error)

    if errors:
        for code, message in errors:
            print(f"ERROR: {config_path}: {code}: {message}", file=sys.stderr)
        sys.exit(1)


def _validate_model_range_entry(
    size: str, bracket: object, known_tiers: set[str], error
) -> tuple[str, str] | None:
    """Validate one ``model_range.<size>`` entry; return its bracket or None."""
    from .tier_mapping import tier_rank

    if not isinstance(bracket, dict):
        error(
            "model-range.invalid",
            f"model_range.{size} must be a mapping with 'min' and "
            f"'max', got {type(bracket).__name__}",
        )
        return None
    lo = bracket.get("min")
    hi = bracket.get("max")
    if not isinstance(lo, str) or not isinstance(hi, str):
        error(
            "model-range.invalid",
            f"model_range.{size}: 'min' and 'max' must be strings "
            f"(got min={lo!r}, max={hi!r})",
        )
        return None
    if lo not in known_tiers or hi not in known_tiers:
        error(
            "model-range.tier-unknown",
            f"model_range.{size}: unknown tier bound(s) "
            f"min={lo!r}, max={hi!r}; known tiers are "
            f"{sorted(known_tiers)}",
        )
        return None
    if tier_rank(lo) > tier_rank(hi):
        error(
            "model-range.min-above-max",
            f"model_range.{size}: min {lo!r} ranks above max {hi!r}",
        )
        return None
    return (lo, hi)


def _validate_model_range_monotonicity(
    ordered: list[tuple[str, tuple[str, str]]], error
) -> None:
    """Report ``min``/``max`` rank decreases between consecutive sizes."""
    from .tier_mapping import tier_rank

    for (prev_size, (p_lo, p_hi)), (next_size, (n_lo, n_hi)) in zip(
        ordered, ordered[1:]
    ):
        for bound, prev_val, next_val in (
            ("min", p_lo, n_lo),
            ("max", p_hi, n_hi),
        ):
            if tier_rank(prev_val) > tier_rank(next_val):
                error(
                    "model-range.non-monotone",
                    f"model_range.{bound} decreases from {prev_size} "
                    f"({prev_val!r}) to {next_size} ({next_val!r})",
                )


def _collect_model_range_errors(block: dict, error) -> None:
    """Validate the ``model_range`` mapping and report via ``error``."""
    from .roles import _KNOWN_TIERS
    from .tier_mapping import MODEL_RANGE_SIZES

    for size in block:
        if size not in MODEL_RANGE_SIZES:
            error(
                "model-range.size-unknown",
                f"model_range key {size!r} is not one of "
                f"{list(MODEL_RANGE_SIZES)}",
            )
    brackets: dict[str, tuple[str, str]] = {}
    for size in MODEL_RANGE_SIZES:
        if size not in block:
            continue
        checked = _validate_model_range_entry(size, block[size], _KNOWN_TIERS, error)
        if checked is not None:
            brackets[size] = checked
    ordered = [
        (size, brackets[size])
        for size in MODEL_RANGE_SIZES
        if size in brackets
    ]
    _validate_model_range_monotonicity(ordered, error)


def _validate_delegation(config: dict, config_path: Path) -> None:
    """Hard-validate ``orchestrator.delegation`` granularity limits (IC-3).

    Single load-time owner of ``delegation.task-sizes.invalid``,
    ``delegation.task-sizes.non-monotone``,
    ``delegation.max-files-per-dispatch.invalid`` and
    ``delegation.local-max-files.invalid``. A missing orchestrator/delegation
    block or a non-mapping ``delegation`` block is a silent no-op. All
    findings are collected and reported as
    ``ERROR: <path>: <code>: <message>`` before exiting 1. Stdlib only,
    provider-agnostic.
    """
    orchestrator = config.get("orchestrator") if isinstance(config, dict) else None
    if not isinstance(orchestrator, dict):
        return
    delegation = orchestrator.get("delegation")
    if not isinstance(delegation, dict):
        return
    errors: list[tuple[str, str]] = []

    def error(code: str, message: str) -> None:
        errors.append((code, message))

    if "task-sizes" in delegation:
        _collect_task_size_errors(delegation["task-sizes"], error)

    if "max-files-per-dispatch" in delegation:
        raw_cap = delegation["max-files-per-dispatch"]
        if raw_cap is not None and not (
            isinstance(raw_cap, int)
            and not isinstance(raw_cap, bool)
            and raw_cap >= 1
        ):
            error(
                "delegation.max-files-per-dispatch.invalid",
                "orchestrator.delegation.max-files-per-dispatch must be an "
                f"integer >= 1 or null, got {raw_cap!r}",
            )

    if "local-max-files" in delegation:
        raw_local = delegation["local-max-files"]
        if not (
            isinstance(raw_local, int)
            and not isinstance(raw_local, bool)
            and raw_local >= 1
        ):
            error(
                "delegation.local-max-files.invalid",
                "orchestrator.delegation.local-max-files must be an integer "
                f">= 1, got {raw_local!r}",
            )

    if "spawn-limits" in delegation:
        _collect_spawn_limits_errors(delegation["spawn-limits"], error)

    if errors:
        for code, message in errors:
            print(f"ERROR: {config_path}: {code}: {message}", file=sys.stderr)
        sys.exit(1)


def _collect_spawn_limits_errors(block: object, error) -> None:
    """Validate ``orchestrator.delegation.spawn-limits`` (D11); report via ``error``."""
    if not isinstance(block, dict):
        error(
            "delegation.spawn-limits.invalid",
            "orchestrator.delegation.spawn-limits must be a mapping of class "
            f"limits, got {type(block).__name__}",
        )
        return

    for class_name in sorted(block, key=str):
        class_cfg = block[class_name]
        if class_name not in SPAWN_LIMIT_CLASSES:
            error(
                "delegation.spawn-limits.invalid",
                f"orchestrator.delegation.spawn-limits unknown class "
                f"{class_name!r}; allowed: {', '.join(SPAWN_LIMIT_CLASSES)}",
            )
            continue
        if not isinstance(class_cfg, dict):
            error(
                "delegation.spawn-limits.invalid",
                f"orchestrator.delegation.spawn-limits.{class_name} must be a "
                f"mapping, got {type(class_cfg).__name__}",
            )
            continue
        for subkey in sorted(class_cfg, key=str):
            if subkey not in _SPAWN_LIMIT_KEYS:
                error(
                    "delegation.spawn-limits.invalid",
                    f"orchestrator.delegation.spawn-limits.{class_name} unknown "
                    f"key {subkey!r}; allowed: max-parallel, max-total",
                )
        for subkey, code in (
            ("max-parallel", "delegation.spawn-limits.max-parallel-invalid"),
            ("max-total", "delegation.spawn-limits.max-total-invalid"),
        ):
            if subkey not in class_cfg:
                continue
            raw = class_cfg[subkey]
            if raw is None:
                continue
            if (
                isinstance(raw, int)
                and not isinstance(raw, bool)
                and raw >= 1
            ):
                continue
            error(
                code,
                f"orchestrator.delegation.spawn-limits.{class_name}.{subkey} "
                f"must be an integer >= 1 or null, got {raw!r}",
            )


def _validate_max_parallel_agents(config: dict, config_path: Path) -> None:
    """Hard-validate top-level ``max-parallel-agents`` (D11, Audit N-26).

    Runs unconditionally in :func:`_validate_config`, independent of any
    orchestrator/delegation block. A present, non-``None`` value that is not
    an integer (Python ``bool`` rejected) in 1..``MAX_PARALLEL_AGENTS_CEILING``
    fails with ``max-parallel-agents.invalid``. An explicit ``null`` is
    treated defensively as absent/unset (even on an un-normalized admin
    candidate config); absent or valid 1..5 is accepted. Stdlib only.
    """
    if not isinstance(config, dict) or "max-parallel-agents" not in config:
        return
    raw = config["max-parallel-agents"]
    if raw is None:
        return
    if (
        isinstance(raw, int)
        and not isinstance(raw, bool)
        and 1 <= raw <= MAX_PARALLEL_AGENTS_CEILING
    ):
        return
    # Raise a catchable validation error instead of a deep ``sys.exit``.
    # SystemExit is a BaseException (not Exception), so the old exit killed
    # in-process pytest (_validate_config) and the admin pre-write guard's
    # candidate validation instead of being collected/translated. The CLI
    # load boundary maps SyncError to ERROR + exit 1 and the admin guard
    # translates it to HTTP 400 (PR #1774 cluster D). The code/message
    # contract (max-parallel-agents.invalid, range, default, value) is
    # unchanged; config_path is added by the CLI boundary handler.
    raise SyncError(
        f"max-parallel-agents.invalid: "
        f"max-parallel-agents must be an integer in range "
        f"1..{MAX_PARALLEL_AGENTS_CEILING} "
        f"(default {DEFAULT_MAX_PARALLEL_AGENTS}), got {raw!r}"
    )


def _collect_task_size_errors(block: object, error) -> None:
    """Validate ``orchestrator.delegation.task-sizes``; report via ``error``."""
    if not isinstance(block, dict):
        error(
            "delegation.task-sizes.invalid",
            "orchestrator.delegation.task-sizes must be a mapping of "
            f"S/M/L/XL, got {type(block).__name__}",
        )
        return

    known_invalid = False
    effective: dict = dict(DEFAULT_TASK_SIZE_LIMITS)
    for size, raw in block.items():
        if size not in _TASK_SIZE_CLASSES:
            error(
                "delegation.task-sizes.invalid",
                f"orchestrator.delegation.task-sizes unknown class {size!r}; "
                "allowed: S, M, L, XL",
            )
            continue
        if size == "XL" and raw is None:
            effective[size] = None
            continue
        if isinstance(raw, int) and not isinstance(raw, bool) and raw >= 1:
            effective[size] = raw
            continue
        error(
            "delegation.task-sizes.invalid",
            f"orchestrator.delegation.task-sizes.{size} must be an integer >= 1"
            + (" or null" if size == "XL" else "")
            + f", got {raw!r}",
        )
        known_invalid = True

    if known_invalid:
        return

    s_val, m_val = effective["S"], effective["M"]
    l_val, xl_val = effective["L"], effective["XL"]
    for first_name, first_value, second_name, second_value in (
        ("S", s_val, "M", m_val),
        ("M", m_val, "L", l_val),
    ):
        if first_value >= second_value:
            error(
                "delegation.task-sizes.non-monotone",
                f"orchestrator.delegation.task-sizes {first_name}="
                f"{first_value} must be < {second_name}={second_value}",
            )
    if xl_val is not None and l_val >= xl_val:
        error(
            "delegation.task-sizes.non-monotone",
            f"orchestrator.delegation.task-sizes L={l_val} must be "
            f"< XL={xl_val}",
        )


def _validate_local_delegation_scope(
    label: str, block: object, known_roles: set[str], error
) -> None:
    """Validate one declared ``local-delegation`` block (IC-3 item 1)."""
    if not isinstance(block, dict):
        error(
            "local-delegation.invalid",
            f"{label}.local-delegation must be a mapping, "
            f"got {type(block).__name__}",
        )
        return

    for key in sorted(block, key=str):
        if key not in _LOCAL_DELEGATION_BLOCK_KEYS:
            error(
                "local-delegation.invalid",
                f"{label}.local-delegation unknown key {key!r}; allowed: "
                f"{sorted(_LOCAL_DELEGATION_BLOCK_KEYS)}",
            )

    if "mode" in block:
        raw_mode = block["mode"]
        if not (
            isinstance(raw_mode, str) and raw_mode in _LOCAL_DELEGATION_MODES
        ):
            error(
                "local-delegation.invalid",
                f"{label}.local-delegation.mode: {raw_mode!r} is not one of "
                f"{list(_LOCAL_DELEGATION_MODES)}",
            )

    if "allowed-roles" in block:
        raw_roles = block["allowed-roles"]
        if not isinstance(raw_roles, list):
            error(
                "local-delegation.unknown-role",
                f"{label}.local-delegation.allowed-roles must be a list of "
                f"role names, got {type(raw_roles).__name__}",
            )
        else:
            seen_roles: set[str] = set()
            for index, entry in enumerate(raw_roles):
                if not isinstance(entry, str) or not entry.strip():
                    error(
                        "local-delegation.unknown-role",
                        f"{label}.local-delegation.allowed-roles[{index}] must "
                        f"be a non-empty role name string, got {entry!r}",
                    )
                    continue
                if entry in seen_roles:
                    error(
                        "local-delegation.invalid",
                        f"{label}.local-delegation.allowed-roles[{index}]: "
                        f"duplicate role {entry!r}",
                    )
                    continue
                seen_roles.add(entry)
                if known_roles and entry not in known_roles:
                    error(
                        "local-delegation.unknown-role",
                        f"{label}.local-delegation.allowed-roles[{index}]: "
                        f"role {entry!r} is not in the roles registry",
                    )

    if "max-task-size" in block:
        raw_size = block["max-task-size"]
        if raw_size is not None and not (
            isinstance(raw_size, str) and raw_size in ("S", "M")
        ):
            error(
                "local-delegation.invalid",
                f"{label}.local-delegation.max-task-size: {raw_size!r} is not "
                "one of ['S', 'M', None]",
            )

    if "on-zero-write" in block:
        raw_zero = block["on-zero-write"]
        if not (
            isinstance(raw_zero, str)
            and raw_zero in _LOCAL_ON_ZERO_WRITE_VALUES
        ):
            error(
                "local-delegation.on-zero-write-invalid",
                f"{label}.local-delegation.on-zero-write: {raw_zero!r} is not "
                f"one of {list(_LOCAL_ON_ZERO_WRITE_VALUES)}",
            )

    if "runtime-instructions" in block:
        raw_runtime = block["runtime-instructions"]
        if not isinstance(raw_runtime, bool):
            error(
                "local-delegation.runtime-instructions-invalid",
                f"{label}.local-delegation.runtime-instructions: "
                f"{raw_runtime!r} is not a boolean",
            )


def _static_local_token_path(
    role: str,
    config: dict,
    provider: str,
    roles_cfg: dict,
) -> str | None:
    """Path of the explicit static token that resolves ``role`` to ``local``.

    Mirrors the static precedence of ``_resolve_model_raw`` (``model-override-
    all.<P>`` > ``model-inherit-main-chat.<P>`` > per-role ``model-overrides``
    > ``role-defaults`` > ``tier-overrides``). ``local-workers`` is deliberately
    excluded: it is owned by ``local-workers.security-blocked`` (IC-3 item 6).
    Defensive, never raises.
    """
    try:
        override_all = config.get("model-override-all")
        if isinstance(override_all, dict):
            raw_all = override_all.get(provider)
            if raw_all:
                if str(raw_all) == "local":
                    return f"model-override-all.{provider}"
                return None

        inherit = config.get("model-inherit-main-chat")
        if isinstance(inherit, dict) and inherit.get(provider):
            return None

        tier_or_id = ""
        explicit_override = False
        path = ""
        model_overrides = config.get("model-overrides")
        if not isinstance(model_overrides, dict):
            model_overrides = {}
        provider_specific = model_overrides.get(provider)
        if isinstance(provider_specific, dict) and role in provider_specific:
            tier_or_id = str(provider_specific[role])
            explicit_override = True
            path = f"model-overrides.{provider}.{role}"
        elif role in model_overrides:
            flat_value = model_overrides[role]
            if not isinstance(flat_value, dict):
                tier_or_id = str(flat_value)
                explicit_override = True
                path = f"model-overrides.{role}"

        if (
            not tier_or_id
            and role != "orchestrator"
            and resolve_local_workers(config, provider)
        ):
            tier_or_id = "local"
            path = ""

        if not tier_or_id:
            roles = roles_cfg.get("roles") if isinstance(roles_cfg, dict) else None
            entry = roles.get(role) if isinstance(roles, dict) else None
            default_model = entry.get("model") if isinstance(entry, dict) else None
            if default_model:
                tier_or_id = str(default_model)
                path = f"role-defaults.{role}.model"

        if not explicit_override:
            tier_overrides = config.get("tier-overrides")
            if isinstance(tier_overrides, dict) and role in tier_overrides:
                tier_or_id = str(tier_overrides[role])
                path = f"tier-overrides.{role}"

        if tier_or_id == "local" and path:
            return path
        return None
    except Exception:  # noqa: BLE001 - validators never raise raw exceptions
        return None


def _validate_model_routing(
    config: dict,
    config_path: Path,
    provider_config: dict,
    active_set: ActiveSet,
) -> None:
    """Hard-validate the orchestrator model-routing block (IC-5, OMR-09).

    Single load-time owner of every IC-5 ERROR code: all violations abort with
    ``sys.exit(1)`` (stderr, one ``ERROR: <path>: <code>: <message>`` line per
    finding). The consistency runner (OMR-13) reports WARNING/INFO only and
    never duplicates these errors; warnings such as ``model-routing.inert``,
    ``model-routing.degraded`` or ``model-routing.security-free-optin`` are
    therefore deliberately NOT emitted here.

    Checked here: ``model-routing.invalid`` / ``main-chat-conflict`` /
    ``override-all-conflict`` / ``inherit-conflict`` / ``empty-pool`` /
    ``security-free-only`` / ``ignore-type``, ``orchestrator-model.conflict`` /
    ``unresolved`` / ``ignored-source`` / ``global-nonportable`` / ``double-pin``
    and ``model-collector.duplicate`` / ``empty-model`` / ``best-for-invalid`` /
    ``invalid-model`` / ``unknown-provider`` / ``model-literal.unknown-role``.

    ``provider_config`` is the loaded provider registry (with the project's
    surface selections applied) and ``active_set`` the per-sync ActiveSet (used
    only to know whether a security-critical role is active). Data-driven: no
    provider name is branched on.
    """
    from .model_resolution import _classify_model_source, resolve_source_allowlist
    from .roles import (
        _CLAUDE_ALIASES,
        _KNOWN_TIERS,
        _SOURCE_TOKENS,
        _resolve_tier_to_model,
        _security_critical_roles,
        has_routing_effective_tiers,
        resolve_model_collectors,
        resolve_routing_scope,
    )

    orchestrator = _orchestrator_scope(config)
    if not orchestrator:
        return
    provider_config = provider_config or {}
    errors: list[tuple[str, str]] = []
    try:
        roles_cfg = load_roles_config(_framework_root()) or {}
    except Exception:  # noqa: BLE001 - validator must never raise raw errors
        roles_cfg = {}
    if not isinstance(roles_cfg, dict):
        roles_cfg = {}
    known_roles = set(roles_cfg.get("roles") or {}) if isinstance(
        roles_cfg.get("roles"), dict
    ) else set()

    def error(code: str, message: str) -> None:
        errors.append((code, message))

    # --- Declared scopes: enum values, flag types, same-scope contradictions.
    for label, scope in _routing_scopes(config):
        mode_value = scope.get("model-routing")
        if mode_value is not None and mode_value not in _ROUTING_MODES:
            error(
                "model-routing.invalid",
                f"{label}.model-routing: {mode_value!r} is not one of "
                f"{list(_ROUTING_MODES)}",
            )
        for flag in _ROUTING_IGNORE_FLAGS:
            if flag in scope and not isinstance(scope[flag], bool):
                error(
                    "model-routing.ignore-type",
                    f"{label}.{flag}: expected a boolean, got {scope[flag]!r}",
                )
        if "allow-local-for-security" in scope and not isinstance(
            scope["allow-local-for-security"], bool
        ):
            error(
                "model-routing.flag-type",
                f"{label}.allow-local-for-security: expected a boolean, got "
                f"{scope['allow-local-for-security']!r}",
            )
        if "allowed-sources" in scope:
            raw_allowed = scope.get("allowed-sources")
            if raw_allowed is not None:
                if not isinstance(raw_allowed, list):
                    error(
                        "allowed-sources.invalid",
                        f"{label}.allowed-sources: expected a list or null, got "
                        f"{raw_allowed!r}",
                    )
                else:
                    if not raw_allowed:
                        error(
                            "allowed-sources.empty",
                            f"{label}.allowed-sources: must not be empty; omit "
                            "the key or use null for unrestricted",
                        )
                    invalid_reasons: list[str] = []
                    unknown_tokens: list[str] = []
                    seen_entries: list[object] = []
                    has_non_string = False
                    has_duplicate = False
                    for entry in raw_allowed:
                        if entry in seen_entries:
                            has_duplicate = True
                        else:
                            seen_entries.append(entry)
                        if not isinstance(entry, str):
                            has_non_string = True
                            continue
                        if (
                            entry not in _ALLOWLIST_SOURCES
                            and entry not in unknown_tokens
                        ):
                            unknown_tokens.append(entry)
                    if has_non_string:
                        invalid_reasons.append("all entries must be strings")
                    if has_duplicate:
                        invalid_reasons.append("duplicate entries are not allowed")
                    if invalid_reasons:
                        error(
                            "allowed-sources.invalid",
                            f"{label}.allowed-sources: "
                            + "; ".join(invalid_reasons),
                        )
                    if unknown_tokens:
                        error(
                            "allowed-sources.unknown-source",
                            f"{label}.allowed-sources: unknown source token(s) "
                            f"{', '.join(repr(t) for t in unknown_tokens)}; "
                            "allowed tokens are "
                            + ", ".join(_ALLOWLIST_SOURCES),
                        )
            colliding = [
                key for key in _ALLOWLIST_IGNORE_KEYS if key in scope
            ]
            if colliding:
                error(
                    "allowed-sources.ignore-conflict",
                    f"{label}: 'allowed-sources' conflicts with same-scope "
                    "ignore key(s): " + ", ".join(colliding),
                )
        if "apply-to-orchestrator" in scope and not isinstance(
            scope.get("apply-to-orchestrator"), bool
        ):
            error(
                "allowed-sources.flag-type",
                f"{label}.apply-to-orchestrator: expected a boolean, got "
                f"{scope.get('apply-to-orchestrator')!r}",
            )
        if "local-workers" in scope:
            if label == "orchestrator":
                error(
                    "local-workers.scope-invalid",
                    f"{label}.local-workers: only allowed under "
                    "orchestrator.provider-overrides.<P>, got "
                    f"{scope['local-workers']!r}",
                )
            elif not isinstance(scope["local-workers"], bool):
                error(
                    "model-routing.local-workers-type",
                    f"{label}.local-workers: expected a boolean, got "
                    f"{scope['local-workers']!r}",
                )
        if "local-delegation" in scope:
            _validate_local_delegation_scope(
                label, scope["local-delegation"], known_roles, error
            )
        if (
            mode_value == "orchestrator-decides"
            and str(scope.get("mode") or "").strip().lower() == "main-chat"
        ):
            # Same scope only. Cross scope stays inert (WARNING, OMR-13).
            error(
                "model-routing.main-chat-conflict",
                f"{label}: model-routing 'orchestrator-decides' conflicts "
                "with mode 'main-chat' in the same scope",
            )

    # --- Global pin portability: a global pin applies to every provider.
    global_pin = orchestrator.get("model")
    if global_pin:
        pin_text = str(global_pin)
        if pin_text in _SOURCE_TOKENS:
            error(
                "orchestrator-model.global-nonportable",
                f"orchestrator.model: {pin_text!r} is a provider-specific "
                "source token; set it under provider-overrides.<P>.model",
            )
        elif pin_text not in _KNOWN_TIERS and pin_text not in _CLAUDE_ALIASES:
            error(
                "orchestrator-model.global-nonportable",
                f"orchestrator.model: {pin_text!r} is not a portable tier "
                "(or legacy alias); pin provider ids under "
                "provider-overrides.<P>.model",
            )

    overrides = orchestrator.get("provider-overrides")
    if isinstance(overrides, dict):
        for provider in sorted(overrides):
            if provider not in provider_config:
                error(
                    "model-collector.unknown-provider",
                    f"orchestrator.provider-overrides.{provider}: "
                    f"{provider!r} is not a registered provider",
                )

    try:
        active_providers = resolve_providers(
            config, provider_config, tolerate_unknown=True
        )
    except ValueError:  # _validate_providers() owns the hard failure
        active_providers = []
    targeted = set(active_providers)
    if isinstance(overrides, dict):
        targeted.update(p for p in overrides if p in provider_config)

    override_all = config.get("model-override-all")
    inherit = config.get("model-inherit-main-chat")
    active_roles = (
        active_set.roles if active_set is not None else frozenset()
    )

    for provider in sorted(targeted):
        scope = resolve_routing_scope(config, provider)
        decides = scope.get("model-routing") == "orchestrator-decides"
        override_all_active = isinstance(override_all, dict) and bool(
            override_all.get(provider)
        )
        inherit_active = isinstance(inherit, dict) and bool(inherit.get(provider))
        security_roles = sorted(_security_critical_roles() & active_roles)
        collectors = resolve_model_collectors(provider, provider_config, config)
        ignore = collectors.get("ignore") or {}
        local_active = not ignore.get("local") and bool(collectors.get("local"))
        allow = resolve_source_allowlist(config, provider)
        allowed = allow.get("allowed-sources")
        apply_orch = bool(allow.get("apply-to-orchestrator"))

        def _excluded_by_allowlist(src: str) -> bool:
            return allowed is not None and src not in allowed

        if decides and override_all_active:
            error(
                "model-routing.override-all-conflict",
                f"{provider}: model-routing 'orchestrator-decides' conflicts "
                f"with 'model-override-all.{provider}'",
            )
        if decides and inherit_active:
            error(
                "model-routing.inherit-conflict",
                f"{provider}: model-routing 'orchestrator-decides' conflicts "
                f"with 'model-inherit-main-chat.{provider}: true'",
            )

        if override_all_active:
            token = str(override_all.get(provider))
            src = _classify_model_source(
                provider, provider_config, config, token
            )
            if src is not None and _excluded_by_allowlist(src):
                error(
                    "allowed-sources.override-all-conflict",
                    f"{provider}: 'model-override-all.{provider}' = {token!r} "
                    f"selects source {src!r}, which the allowlist excludes",
                )

        # --- Orchestrator pin: conflicts, resolution, ignored source, double pin.
        # The pin is governed by the orchestrator-scope ignore view (explicit
        # flags plus the allowlist only when apply-to-orchestrator is true).
        orch_collectors = resolve_model_collectors(
            provider, provider_config, config, apply_allowlist=apply_orch
        )
        orch_ignore = orch_collectors.get("ignore") or {}
        pin = str(scope.get("model") or "")
        if pin:
            if override_all_active or inherit_active:
                conflicting = (
                    "model-override-all" if override_all_active else "model-inherit-main-chat"
                )
                error(
                    "orchestrator-model.conflict",
                    f"{provider}: the orchestrator pin {pin!r} conflicts with "
                    f"'{conflicting}'",
                )
            if pin in _SOURCE_TOKENS and orch_ignore.get(pin):
                error(
                    "orchestrator-model.ignored-source",
                    f"{provider}: the orchestrator pin {pin!r} selects an "
                    "ignored collector",
                )
            elif (
                pin in _KNOWN_TIERS or pin in _CLAUDE_ALIASES
            ) and apply_orch and allowed is not None and "tiers" not in allowed:
                error(
                    "orchestrator-model.ignored-source",
                    f"{provider}: the orchestrator pin {pin!r} selects an "
                    "ignored tier path",
                )
            elif not _resolve_tier_to_model(
                pin,
                provider,
                provider_config,
                config,
                apply_allowlist=apply_orch,
            ):
                error(
                    "orchestrator-model.unresolved",
                    f"{provider}: the orchestrator pin {pin!r} resolves to no "
                    "model",
                )
            if _effective_role_literal(provider, provider_config, config):
                error(
                    "orchestrator-model.double-pin",
                    f"{provider}: the orchestrator pin {pin!r} and "
                    "model-literal-overrides.orchestrator are both set",
                )

        # --- Pool checks. main-chat emits no orchestrator artifact: the routing
        # keys have no consumer there (cross-scope inert semantics).
        mode = _resolve_orch_mode(
            orchestrator, _provider_scope(config, provider), validate=False
        )
        if mode != "main-chat" and (
            decides or _routing_project_configured(config, provider)
        ):
            free_active = not ignore.get("free") and bool(collectors.get("free"))
            preferred_active = not ignore.get("preferred") and bool(
                collectors.get("preferred")
            )
            routing_tiers = has_routing_effective_tiers(
                provider, provider_config, config
            )
            if (
                not routing_tiers
                and not free_active
                and not preferred_active
                and not local_active
            ):
                error(
                    "model-routing.empty-pool",
                    f"{provider}: the effective pool is empty (no "
                    "routing-effective tiers, no active free/preferred/local "
                    "entries)",
                )
            else:
                if (
                    not routing_tiers
                    and local_active
                    and not free_active
                    and not preferred_active
                    and security_roles
                    and not scope.get("allow-local-for-security")
                ):
                    error(
                        "model-routing.security-local-only",
                        f"{provider}: the effective pool is local-only and "
                        f"security-critical role(s) {', '.join(security_roles)} "
                        "are active without 'allow-local-for-security'",
                    )
                if (
                    not routing_tiers
                    and free_active
                    and not preferred_active
                    and not local_active
                    and security_roles
                    and not scope.get("allow-free-for-security")
                ):
                    error(
                        "model-routing.security-free-only",
                        f"{provider}: the effective pool is free-only and "
                        f"security-critical role(s) {', '.join(security_roles)} "
                        "are active without 'allow-free-for-security'",
                    )

        # --- local-workers validation (per targeted provider).
        if resolve_local_workers(config, provider):
            explicit_ignore_local = bool(
                resolve_routing_scope(config, provider).get("ignore-local")
            )
            if override_all_active:
                error(
                    "local-workers.override-all-conflict",
                    f"{provider}: local-workers conflicts with "
                    f"'model-override-all.{provider}'",
                )
            if inherit_active:
                error(
                    "local-workers.inherit-conflict",
                    f"{provider}: local-workers conflicts with "
                    f"'model-inherit-main-chat.{provider}: true'",
                )
            if _excluded_by_allowlist("local") and not explicit_ignore_local:
                error(
                    "allowed-sources.local-workers-conflict",
                    f"{provider}: local-workers is enabled while the allowlist "
                    "excludes the local source",
                )
            if explicit_ignore_local:
                error(
                    "local-workers.ignored-local",
                    f"{provider}: local-workers is enabled while the local "
                    "collector is ignored",
                )
            elif not local_active and not _excluded_by_allowlist("local"):
                error(
                    "local-workers.unresolved",
                    f"{provider}: local-workers is enabled but no active local "
                    "model resolves",
                )
            if security_roles and not scope.get("allow-local-for-security"):
                error(
                    "local-workers.security-blocked",
                    f"{provider}: local-workers is enabled and active "
                    f"security-critical role(s) {', '.join(security_roles)} "
                    "have no 'allow-local-for-security' opt-in",
                )

        # --- Explicit static local assignment security check.
        if security_roles and not scope.get("allow-local-for-security"):
            by_path: dict[str, list[str]] = {}
            for role in security_roles:
                path = _static_local_token_path(
                    role, config, provider, roles_cfg
                )
                if path:
                    by_path.setdefault(path, []).append(role)
            for path in sorted(by_path):
                error(
                    "model-routing.security-local-override",
                    f"{provider}: security-critical role(s) "
                    f"{', '.join(by_path[path])} resolve the local model via "
                    f"{path} without 'allow-local-for-security'",
                )

        # --- Effective local-delegation policy checks.
        policy = resolve_local_delegation(config, provider)
        policy_mode = policy.get("mode")
        if policy_mode != "off" and not local_active:
            error(
                "local-delegation.unresolved",
                f"{provider}: local-delegation mode {policy_mode!r} requires "
                "an active, non-ignored local model pool",
            )
        if policy_mode == "allowlist" and not scope.get("allow-local-for-security"):
            critical = _security_critical_roles()
            blocked = sorted(
                {
                    role
                    for role in (policy.get("allowed-roles") or [])
                    if isinstance(role, str) and role in critical
                }
            )
            if blocked:
                error(
                    "local-delegation.security-role-blocked",
                    f"{provider}: local-delegation allowlist contains "
                    f"security-critical role(s) {', '.join(blocked)} without "
                    "'allow-local-for-security'",
                )

        # --- Collectors and literal role names (per provider, every scope).
        _validate_collector_entries(config, provider, provider_config, error)
        _validate_literal_roles(config, provider, provider_config, error)

    if errors:
        for code, message in errors:
            print(f"ERROR: {config_path}: {code}: {message}", file=sys.stderr)
        sys.exit(1)


def find_agent_meta_root(script_path: Path) -> Path:
    # script_path = scripts/sync.py → scripts/ → agent-meta root
    return script_path.parent.parent


def _relative_root_name(agent_meta_root: Path) -> str:
    """Name *agent_meta_root* relative to the cwd, never an absolute path.

    Falls back to the bare directory name when the root lies outside the
    working directory (then ``os.path.relpath`` would return ``../..`` noise).
    """
    try:
        rel = os.path.relpath(str(agent_meta_root), str(Path.cwd()))
    except (OSError, ValueError):  # different drives on Windows
        return agent_meta_root.name
    if rel.startswith(os.pardir):
        return agent_meta_root.name
    return rel


_SUBMODULE_NAME = ".agent-meta"


def _project_relative_posix(agent_meta_root: Path, project_root: Path) -> str:
    """*agent_meta_root* relative to *project_root* as a POSIX path (``""`` if fuzzy)."""
    try:
        rel = os.path.relpath(str(agent_meta_root), str(project_root))
    except (OSError, ValueError):  # different drives on Windows
        return ""
    return Path(rel).as_posix().strip("/")


def _gitmodules_declares(project_root: Path, rel_path: str) -> bool:
    """True when ``<project_root>/.gitmodules`` declares *rel_path* as a submodule."""
    gitmodules = project_root / ".gitmodules"
    if not gitmodules.is_file():
        return False
    try:
        pairs = _parse_gitmodules(gitmodules.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return False
    want = rel_path.strip().strip("/")
    return any(path.strip().strip("/") == want for path, _url in pairs if path.strip())


def _framework_root_expected(agent_meta_root: Path, project_root: Optional[Path]) -> bool:
    """True when *project_root* is a consumer that expects a framework checkout.

    A guard hit is only legitimate when the root is *supposed* to be a checkout:

    * ``project_root is None`` — no project context yet (e.g. before the config
      is auto-detected): keep the pre-#1388 strict behaviour.
    * self-hosting (``agent_meta_root == project_root``) — the project *is* the
      framework, so no submodule checkout is expected at all.
    * submodule layout — ``.gitmodules`` of the project declares *agent_meta_root*
      as a submodule (path entry), or the root is the conventional
      ``<project>/.agent-meta`` next to a real superproject ``.git``.

    Any other layout (framework copy in a scratch/temp tree, out-of-tree
    checkout) is not a broken consumer checkout and must not be blocked.
    """
    if project_root is None:
        return True
    try:
        if agent_meta_root.resolve() == Path(project_root).resolve():
            return False
    except OSError:  # pragma: no cover - unresolvable path on exotic filesystems
        return True
    rel = _project_relative_posix(agent_meta_root, project_root)
    if rel and not rel.startswith("../") and rel != "..":
        return _gitmodules_declares(project_root, rel)
    if agent_meta_root.name == _SUBMODULE_NAME:
        parent = agent_meta_root.parent
        return (parent / ".git").exists() or _gitmodules_declares(parent, _SUBMODULE_NAME)
    return False


def framework_checkout_problem(
    agent_meta_root: Path,
    project_root: Optional[Path] = None,
) -> Optional[str]:
    """Explain why an *expected* framework checkout is not usable.

    Returns ``None`` when the root is usable **or** when no checkout is expected
    at all (see :func:`_framework_root_expected`), otherwise a single-line
    reason that names the root relative to the working directory (never an
    absolute path). For an expected checkout, checks in order, first failure
    wins:

    1. the root must exist and be a directory
       → ``framework root '<name>' does not exist``
    2. the root must contain a ``.git`` entry (a *file* for a submodule
       checkout, a *directory* for a plain clone)
       → ``framework root '<name>' is not a git checkout``

    All checks are pure filesystem probes: no ``git`` subprocess, so the
    function is cheap, side-effect free and works without a git binary. A
    missing ``.git`` entry alone already fails for an expected checkout (an
    empty ``.agent-meta`` directory means the submodule was never initialised).
    Precedence: expectation before existence, so a scratch/temporary copy of the
    framework (issue: temp-tree syncs) is never mistaken for a broken submodule;
    then existence before git-ness, so a missing directory never reports a
    misleading "not a git checkout".
    """
    if not _framework_root_expected(agent_meta_root, project_root):
        return None
    if not agent_meta_root.is_dir():
        return f"framework root '{_relative_root_name(agent_meta_root)}' does not exist"
    if not (agent_meta_root / ".git").exists():
        return f"framework root '{_relative_root_name(agent_meta_root)}' is not a git checkout"
    return None


def _load_schema_variable_keys(agent_meta_root: Path) -> list[str]:
    """Return the list of known variable keys from agent-meta.schema.json."""
    schema_path = agent_meta_root / "config/project-config.schema.json"
    if not schema_path.exists():
        schema_path = agent_meta_root / "agent-meta.schema.json"
    if not schema_path.exists():
        return []
    try:
        with schema_path.open(encoding="utf-8") as f:
            schema = json.load(f)
        props = schema.get("properties", {}).get("variables", {}).get("properties", {})
        return list(props.keys())
    except (OSError, json.JSONDecodeError, KeyError):
        return []


def _load_schema_defaults(agent_meta_root: Path) -> dict:
    """Extract all field defaults and descriptions from project-config.schema.json.

    Returns dict of field_path -> (default_value, description).
    Walks nested properties (e.g. dod.req-traceability) recursively.
    """
    schema_path = agent_meta_root / "config/project-config.schema.json"
    if not schema_path.exists():
        return {}

    try:
        with schema_path.open(encoding="utf-8") as f:
            schema = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}

    result: dict = {}

    def walk(props: dict, prefix: str = "") -> None:
        if not isinstance(props, dict):
            return
        for key, prop in props.items():
            if not isinstance(prop, dict) or key.startswith("$"):
                continue
            full_key = f"{prefix}.{key}" if prefix else key
            if "default" in prop:
                result[full_key] = (prop["default"], prop.get("description", ""))
            # Recurse into nested properties
            if "properties" in prop:
                walk(prop["properties"], full_key)

    walk(schema.get("properties", {}))
    return result


def config_field_defaults(agent_meta_root: Path) -> dict:
    """Structural config field defaults, with the version derived from VERSION.

    ``agent-meta-version`` is intentionally not a literal in
    ``_CONFIG_FIELD_DEFAULTS`` — it is read from the ``VERSION`` file
    (single source of truth) so `--fill-defaults` can never pin a stale
    version again (issue #731).
    """
    defaults = dict(_CONFIG_FIELD_DEFAULTS)
    defaults["agent-meta-version"] = read_version(agent_meta_root)
    return defaults


def fill_defaults(
    config_path: Path,
    agent_meta_root: Path,
    log: SyncLog,
    dry_run: bool,
    silent: bool = False,
    materialize_presets: bool = True,
) -> None:
    """Write missing config fields with their default values into project.yaml.

    Structural fields (rules-preset, dod-preset, tier-preset, etc.):
      Written into the config file when absent, with explanatory YAML comments.

    Variable fields (variables.*):
      Only reported as [WARN] — no empty strings written (no sensible default).

    If silent=True, only the summary line is logged (for auto-fill during sync).

    If materialize_presets=False (plain sync auto-fill), the seven
    preset/flag defaults in ``_SYNC_SKIPPED_DEFAULT_KEYS`` and the nested
    ``dod.*`` fill are skipped; they stay virtual through the runtime
    fallbacks. ``--fill-defaults``/``--init`` keep the default True.
    """
    config = load_config(config_path)
    changed = False
    added: list[tuple[str, str]] = []  # (field_path, description)

    # --- Load schema-driven defaults ---
    schema_defaults = _load_schema_defaults(agent_meta_root)

    # Build effective defaults: schema wins, hardcoded fallbacks for missing
    effective_defaults: dict[str, tuple] = {}
    effective_defaults.update(config_field_defaults(agent_meta_root))
    effective_defaults.update({k: v[0] for k, v in schema_defaults.items()})
    effective_descriptions: dict[str, str] = {}
    effective_descriptions.update(_CONFIG_FIELD_DESCRIPTIONS)
    effective_descriptions.update({k: v[1] for k, v in schema_defaults.items() if v[1]})

    # --- Fill top-level fields ---
    for field, default in effective_defaults.items():
        if "." in field:
            continue  # nested fields handled below
        if field in _CASCADE_MANAGED_PRESET_KEYS:
            continue  # resolved via platforms: cascade at runtime -- never persist
        if not materialize_presets and field in _SYNC_SKIPPED_DEFAULT_KEYS:
            continue  # only --fill-defaults/--init may persist these
        if field not in config:
            config[field] = default
            desc = effective_descriptions.get(field, "")
            added.append((field, desc))
            changed = True

    # --- Materialize deterministic default surface profiles (#1680) ---
    # Only --init/--fill-defaults (materialize_presets=True): a plain sync
    # auto-fill keeps the surface-profile key virtual (byte-identical output
    # for existing projects). Materializes only when `provider-options` is
    # absent or a mapping; an explicit value (including null) or malformed
    # non-mapping provider-options is skipped untouched.
    if materialize_presets:
        from .providers import load_providers_config
        from .surface_view import declared_surface_profiles, default_surface_profile

        active_providers = config.get("ai-providers", [])
        if isinstance(active_providers, list):
            registry = load_providers_config(agent_meta_root)
            options_by_provider: dict | None = None
            # Materialize only when the key is absent or is a mapping. A key
            # present with a non-dict value (including explicit null) is
            # skipped untouched, never overwritten with a fresh map.
            if "provider-options" in config:
                raw_options = config.get("provider-options")
                usable_options = isinstance(raw_options, dict)
                if usable_options:
                    options_by_provider = raw_options
            else:
                usable_options = True
            if usable_options:
                for provider in active_providers:
                    if not isinstance(provider, str) or not isinstance(registry, dict):
                        continue
                    entry = registry.get(provider)
                    if not isinstance(entry, dict) or not declared_surface_profiles(entry):
                        continue
                    if options_by_provider is not None and provider in options_by_provider:
                        provider_entry = options_by_provider[provider]
                        if not isinstance(provider_entry, dict):
                            continue  # malformed entry -> skip, do not clobber
                        if "surface-profile" in provider_entry:
                            continue  # explicit value stays authoritative
                    else:
                        provider_entry = None
                    default_profile = default_surface_profile(entry)
                    if default_profile is None:
                        continue
                    if options_by_provider is None:
                        options_by_provider = {}
                        config["provider-options"] = options_by_provider
                    if provider_entry is None:
                        provider_entry = {}
                        options_by_provider[provider] = provider_entry
                    provider_entry["surface-profile"] = default_profile
                    added.append((
                        f"provider-options.{provider}.surface-profile",
                        f"Default surface profile for {provider} (#1680)",
                    ))
                    changed = True

    # --- Fill schema-required project.short (issue #737) ---
    # project.short is marked `required` in project-config.schema.json but has
    # no schema `default`, so --fill-defaults could never clear the permanent
    # "'short' is a required property" warning. It is a display name with an
    # obvious derivation, so fall back to project.name, then project.prefix.
    project_block = config.get("project")
    if isinstance(project_block, dict) and not project_block.get("short"):
        derived_short = project_block.get("name") or project_block.get("prefix")
        if derived_short:
            project_block["short"] = derived_short
            added.append(
                ("project.short", "Anzeigename / Display name (derived from project.name)")
            )
            changed = True

    # --- Fill nested dod.* fields (schema-driven, only when the user EXPLICITLY
    # picked a rigorous preset). An absent dod-preset now means "let the
    # platforms: cascade / runtime fallback decide" -- materializing the "full"
    # dod.* values then would re-freeze the resolved DoD via the `dod:` block,
    # the same failure mode finding 1 fixes for the preset key itself. ---
    active_preset = config.get("dod-preset")
    if materialize_presets and active_preset in ("full", "strict"):
        dod_block = config.get("dod", {})
        for field_path, (default, desc) in schema_defaults.items():
            if not field_path.startswith("dod."):
                continue
            sub_key = field_path[len("dod."):]
            if sub_key not in dod_block:
                dod_block[sub_key] = default
                added.append((field_path, desc))
                changed = True
        if dod_block:
            config["dod"] = dod_block

    # context_file.topology (SPEC-CONTEXT-FILE-MODES-2026-09-13, IC-12) is
    # deliberately NOT materialised into user config. Absence is the canonical
    # unified state: the JSON-schema `default: "unified"` documents it and
    # `providers.context_topology()` fails safe to "unified" for a missing key.
    # Persisting the default would rewrite every existing project.yaml on the
    # first sync (behaviour change + `--check` rc1 drift), so the safe-side
    # default stays virtual.

    # Q1 (repo-containment migration, spec §9.3): materialize an explicit block
    # once for existing projects so the default-ON behavior change and its
    # opt-out are visible in .meta-config/project.yaml. Idempotent — only when
    # the key is entirely absent; a partial user block is left untouched.
    if "repo_containment" not in config:
        config["repo_containment"] = default_repo_containment_block()
        added.append((
            "repo_containment",
            "Repo-Containment ('Gefängnis-Modus'): confines agent WRITE access "
            "to the project root (plus the tmp-sink). Opt-out: enabled: false.",
        ))
        changed = True

    # --- Write back if changed ---
    if changed and not dry_run:
        if config_path.suffix.lower() in (".yaml", ".yml"):
            _write_yaml_with_comments(config_path, config, added)
        else:
            from .io import write_atomic
            write_atomic(config_path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")

    # Enforce owner-only permissions on every non-dry run, not just when the
    # file changed: project.yaml may carry a plaintext admin token
    # (admin-ui.token) and must match the Admin-UI save path (issues #589,
    # #864). A config left world-readable by an older writer is healed here on
    # the next --init/--fill-defaults/sync. Failure is soft (see permissions).
    if not dry_run:
        from .permissions import harden_admin_config_files
        # Issue #1593: surface a hardening failure instead of dropping it (the
        # helper logs each refused path and returns them).
        harden_admin_config_files(config_path, log=log)

    for field_name, description in added:
        action = "AUTO-FILL" if not dry_run else "AUTO-FILL(dry)"
        # Resolve the actual value (supports "dod.req-traceability" nested lookups)
        val = config
        for part in field_name.split("."):
            val = val.get(part, "???") if isinstance(val, dict) else "???"
        log.action(action, str(config_path.name), f"{field_name} = {json.dumps(val)}  # {description}")

    if not changed and not silent:
        log.note("fill-defaults", "all structural fields already set — nothing to write")

    # --- Warn about missing variable keys ---
    # Respect `silent` per the docstring ("only the summary line is logged for
    # auto-fill during sync") — sync.py calls fill_defaults() twice per run
    # (once normally, once silent at the end), so without this guard every
    # warning below fired twice on every sync.
    if not silent:
        known_vars = _load_schema_variable_keys(agent_meta_root)
        set_vars = set(config.get("variables", {}).keys())
        # Skip vars auto-injected by build_variables() (see _BUILTIN_VARS) —
        # they never need to be set in project.yaml, so flagging them as
        # "missing" was a false positive caused by this check and the
        # build_variables() auto-injection list drifting out of sync.
        missing_vars = [v for v in known_vars if v not in set_vars and v not in _BUILTIN_VARS]
        for var in missing_vars:
            log.warning(f"Variable not set in config: variables.{var}")


def _write_yaml_with_comments(path: Path, data: dict, auto_filled: list[tuple[str, str]]) -> None:
    """Write YAML with auto-filled field comments.

    Prefers a top-level segment patch (``yaml_patch.patch_top_level``): only
    the segments that changed are re-rendered, so every untouched comment,
    blank line and key order in the user's project.yaml survives (issues
    #1074, #1092). If the patch refuses the document (anchors, multi-doc,
    tabs, self-check mismatch, …), the historical full-dump path runs and
    injects ``#`` comment lines before the auto-filled top-level keys.
    """
    from .io import write_atomic, yaml_dump_preserving_multiline
    from .yaml_patch import patch_top_level

    def _dump(payload: dict) -> str:
        buf = io.StringIO()
        yaml_dump_preserving_multiline(_yaml, payload, buf, allow_unicode=True,
                                       default_flow_style=False, sort_keys=False, indent=2)
        return buf.getvalue()

    # ``newline=""`` keeps CRLF byte-for-byte; ``read_text`` would normalise
    # the document to LF before the patcher ever sees it.
    with path.open("r", encoding="utf-8", newline="") as f:
        original = f.read()
    descriptions = {name: desc for name, desc in auto_filled if "." not in name}
    patched = patch_top_level(original, data, _dump, comments=descriptions)
    if patched is not None:
        # Bytes keep CRLF verbatim (write_atomic's text mode is LF-only).
        write_atomic(path, patched.encode("utf-8"), mode="wb")
        return

    text = _dump(data)

    auto_filled_keys = {name.split(".")[0] for name, _ in auto_filled}
    descriptions = {name: desc for name, desc in auto_filled}

    lines = text.splitlines(keepends=True)
    result: list[str] = []
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        # Detect a top-level key line: no leading spaces, contains ":" with no indentation
        if stripped and line[0] != " " and ":" in stripped:
            colon_pos = stripped.index(":")
            key = stripped[:colon_pos].strip()
            if key and not key.startswith("#"):
                if key in auto_filled_keys and key in descriptions and descriptions[key]:
                    result.append(f"# {descriptions[key]}\n")
        result.append(line)

    write_atomic(path, "".join(result))


def read_version(agent_meta_root: Path) -> str:
    version_file = agent_meta_root / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "unknown"


def read_git_version(agent_meta_root: Path) -> str:
    """Return the actual git tag version of agent-meta via git describe --tags.

    Falls back to 'unknown' if git is unavailable or no tags exist.
    """
    try:
        result = subprocess.run(  # noqa: PLW1510
            ["git", "describe", "--tags", "--exact-match"],
            cwd=str(agent_meta_root),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip().lstrip("v")
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def _resolve_agent_meta_date(agent_meta_root: Path) -> str:
    """Return a reproducible generation date for ``AGENT_META_DATE``.

    ``AGENT_META_DATE`` is rendered into committed context managed blocks, so a
    non-deterministic value (``datetime.now()``) makes any drift/``--check``
    fail on every day after the last sync (#752). Resolution order:

    1. ``SOURCE_DATE_EPOCH`` env var (integer seconds since the Unix epoch) →
       UTC ``YYYY-MM-DD`` — the reproducible-builds standard.
    2. Release date of the current version from ``CHANGELOG.md``: heading
       ``## [<version>] — YYYY-MM-DD`` (em-dash, en-dash or hyphen, with an
       optional markdown link after the version). If that exact heading is
       missing — e.g. VERSION was bumped before the CHANGELOG entry landed —
       the most recent dated release heading is used instead, so the value
       stays stable across that window.
    3. Fallback: today's local date — preserves the previous behaviour when no
       dated heading exists at all.

    ``--check`` contract: validate a committed baseline WITHOUT
    ``SOURCE_DATE_EPOCH`` set. The env var is for reproducible *builds*; setting
    it during a check changes the generated date relative to the committed
    hashes and reports false drift.

    Any parse/lookup error falls through to the next option and never raises;
    a generation date must not be able to break a sync run.
    """
    try:
        epoch = os.environ.get("SOURCE_DATE_EPOCH")
        if epoch is not None:
            try:
                return datetime.fromtimestamp(
                    int(epoch), tz=timezone.utc
                ).strftime("%Y-%m-%d")
            except (TypeError, ValueError, OverflowError, OSError):
                pass

        changelog = agent_meta_root / "CHANGELOG.md"
        if changelog.exists():
            text = changelog.read_text(encoding="utf-8")
            version = read_version(agent_meta_root).lstrip("v")
            if version and version != "unknown":
                exact = re.compile(
                    rf"^##\s*\[{re.escape(version)}\](?:\([^)]*\))?"
                    r"\s*[—–-]\s*(\d{4}-\d{2}-\d{2})",
                    re.MULTILINE,
                )
                match = exact.search(text)
                if match:
                    return match.group(1)
            # No exact heading: use the most recent dated release heading.
            release = re.compile(
                r"^##\s*\[[^\]]+\](?:\([^)]*\))?\s*[—–-]\s*(\d{4}-\d{2}-\d{2})",
                re.MULTILINE,
            )
            match = release.search(text)
            if match:
                return match.group(1)
    except (OSError, UnicodeError):
        pass

    return datetime.now().strftime("%Y-%m-%d")  # noqa: DTZ005



def _load_se_variable_defaults(agent_meta_root: Path, warnings: list[str] | None = None) -> dict:
    """Load SE cascade variable defaults from config/role-defaults.yaml se_variables block.

    Returns a dict of {TEMPLATE_VAR_NAME: default_value} for variables not set
    in the project config. Template var names are the same as the YAML keys (uppercase).
    Load errors resolve to an empty dict either way; if `warnings` is passed, the
    error is also recorded there instead of failing silently (audit #402).
    """
    defaults_path = agent_meta_root / "config" / "role-defaults.yaml"
    if not defaults_path.exists():
        return {}
    try:
        raw, _ = _load_yaml_or_json(defaults_path)
        se_vars = raw.get("se_variables", {})
        if not isinstance(se_vars, dict):
            return {}
        return {str(k): v for k, v in se_vars.items()}
    except Exception as e:  # noqa: BLE001
        if warnings is not None:
            warnings.append(f"se-variables: {e}")
        return {}


def _normalize_variable_scalar(value: object, *, default: str = "") -> str:
    """Coerce one YAML value into the string form templates interpolate.

    The single coercion used for ``variables:`` entries and the ``git:``
    section (issue #1594-T1). Templates inline these values
    (``{{GIT_MAIN_BRANCH}}``), so a Python repr must never reach generated
    output: booleans become the ``"true"``/``"false"`` spelling the ``{{#if}}``
    blocks compare against, numbers their plain decimal form. ``None`` and
    containers (list/dict) carry no usable inline value and fall back to
    *default* — a null/empty YAML entry means "not configured".

    Args:
        value: Raw YAML value from project.yaml.
        default: Replacement for unrenderable values (the caller's documented
            fallback, e.g. ``"main"`` for a main branch).

    Returns:
        A string safe for placeholder substitution.
    """
    if value is None:
        return default
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    return default


def _build_core_variables(
    variables: dict, config: dict, agent_meta_root: Path, project_root: Path | None,
    active_set: ActiveSet | None = None,
) -> list[str]:
    """Populate project-identity, agent-table, user-config and REQ/context variables.

    Parameter contract:
        variables: mutated in place — receives PREFIX/PROJECT_*/AGENT_META_*,
            AGENT_TABLE/AGENT_HINTS, all user-defined `variables:` entries from
            project.yaml (coerced to string), the `<VAR>_SET` optional-variable
            flags, REQ_CATEGORIES(_LIST), PROJECT_GOAL/PROJECT_CONTEXT,
            ARCHITECTURE/DEV_COMMANDS, MAX_PARALLEL_AGENTS and COMPACT_MODE.
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for AGENT_TABLE/version lookups).
        project_root: consuming project's root, or None when self-hosting.
        active_set: the per-sync ActiveSet (IC-17) feeding AGENT_TABLE/AGENT_HINTS;
            None = resolved locally (standalone callers).

    Returns:
        The `unmapped` warnings list created by `build_agent_table()` — the
        single source of truth for role→agent mapping gaps, extended by later
        variable groups (analysis/reflection/quality-pipelines) as they run.

    Order dependency: must run before `_build_provider_variables()`, whose
    AGENTS_DIR/AI_PROVIDER auto-injection checks `"AGENTS_DIR"`/`"AI_PROVIDER"
    not in variables` — i.e. it must see the user `variables:` entries this
    function loads first.
    """
    # `agents` is imported at module top level: the historic comment claimed
    # a config↔agents cycle ("agents module uses config module"), but agents
    # has not imported config since the #561/#565 split — the lazy import was
    # vestigial (Issue #478 cleanup, guarded by tests/test_import_acyclicity.py).
    project = config.get("project", {})
    variables["PREFIX"]       = project.get("prefix", "")
    variables["PROJECT_SHORT"] = project.get("short", "")
    variables["PROJECT_NAME"]  = project.get("name", "")
    # PROJECT_DESCRIPTION (issue #1037): `project.description` is the project's
    # own one-liner and the documented source of {{PROJECT_DESCRIPTION}}; it
    # used to be reachable only through an explicit variables: entry, so a
    # project that set just `project: {name, description}` shipped the literal
    # token into CLAUDE.md/AGENTS.md. An explicit variables.PROJECT_DESCRIPTION
    # (loaded below) still wins. Issue #1683: a minimal config without either
    # source gets the explicit marker from _PROJECT_VARIABLE_FALLBACKS below
    # (applied only when the config declares a `project:` block), so it no
    # longer leaks the token or aborts at the 2.1.0 D3(a) grace deadline.
    _project_description = project.get("description")
    if _project_description:
        variables["PROJECT_DESCRIPTION"] = str(_project_description)
    variables["AGENT_META_VERSION"] = read_version(agent_meta_root)
    variables["AGENT_META_DATE"]    = _resolve_agent_meta_date(agent_meta_root)
    if project_root is not None:
        try:
            rel = agent_meta_root.resolve().relative_to(project_root.resolve())
            variables["AGENT_META_REL_PATH"] = "" if str(rel) == "." else str(rel).replace("\\", "/") + "/"
        except (ValueError, OSError):
            # agent_meta_root isn't under project_root at all (unusual setup),
            # or one of the paths cannot be resolved (permission/symlink loop) —
            # fall back to the historically-hardcoded embedded-submodule form
            # rather than emitting a broken relative path.
            variables["AGENT_META_REL_PATH"] = ".agent-meta/"
    else:
        variables["AGENT_META_REL_PATH"] = ".agent-meta/"
    agent_table_sink: list[str] = []
    agent_table, unmapped = build_agent_table(
        config, agent_meta_root, warn_sink=agent_table_sink, active_set=active_set,
        project_root=project_root,
    )
    variables["AGENT_TABLE"] = agent_table
    variables["AGENT_HINTS"] = build_agent_hints(
        config, agent_meta_root, warn_sink=agent_table_sink, active_set=active_set
    )
    for warning in agent_table_sink:
        if warning not in unmapped:
            unmapped.append(warning)

    # User variables may be YAML scalars (true, 20) — coerce to the string form
    # templates expect ("true"/"false" for {{#if}} blocks, str() otherwise).
    # Same normalizer as the GIT_* fallbacks below (issue #1594-T1): a null or
    # container entry renders as the caller default instead of the Python repr
    # ("None", "['a']") it would otherwise paste into every referencing template.
    for key, value in (config.get("variables") or {}).items():
        variables[key] = _normalize_variable_scalar(value)
    # Issue #1683: TEST_COMMAND (context metadata + release) and TEST_COMMANDS
    # (tester/documenter/e2e-tester/test-executor) are two names for the same
    # project setting. If the project set only one, mirror it to the other
    # before the fallback pass so the generated output is consistent; an
    # explicitly present empty value still counts as set (no overwrite).
    # Scoped to configs with a schema-required `project:` block: partial/legacy
    # configs keep the two names independent so active-set/optimizer scans see
    # only the template references that actually exist (no alias echo).
    _has_project_block = isinstance(config.get("project"), dict)
    if _has_project_block:
        if "TEST_COMMAND" not in variables and "TEST_COMMANDS" in variables:
            variables["TEST_COMMAND"] = variables["TEST_COMMANDS"]
        if "TEST_COMMANDS" not in variables and "TEST_COMMAND" in variables:
            variables["TEST_COMMANDS"] = variables["TEST_COMMAND"]
    # Guarantee placeholder resolution for the minimal-project variable set
    # (issue #733): an explicit `variables:` entry above wins; otherwise the
    # framework fallback is used. Placed before the PROJECT_GOAL-from-description
    # refinement below, which still upgrades an empty PROJECT_GOAL when a
    # PROJECT_DESCRIPTION exists.
    for _fallback_var, _fallback_value in _VARIABLE_FALLBACKS.items():
        variables.setdefault(_fallback_var, _fallback_value)
    # Issue #1683 render defaults: only a config with a `project:` section (the
    # schema-required block of a real project.yaml) receives the standard
    # project-variable markers. Partial/legacy configs without it keep those
    # names undefined so unresolved-placeholder diagnostics still fire.
    if _has_project_block:
        for _fallback_var, _fallback_value in _PROJECT_VARIABLE_FALLBACKS.items():
            variables.setdefault(_fallback_var, _fallback_value)
    # GIT_* fallbacks from the top-level `git` repo-settings section (Feature B).
    # Precedence: an explicit `variables.GIT_*` entry (loaded above) wins over
    # the `git` section, which wins over the historic hardcoded default — hence
    # setdefault. `git.branch-prefixes` is deliberately NOT translated into
    # BRANCH_PREFIX_* variables (Q3: data/UI-only this iteration).
    # Every value goes through _normalize_variable_scalar (issue #1594-T1): the
    # section is read from raw, not necessarily schema-validated config, and a
    # `main-branch: 2` / `remote-url: [...]` / `platform:` (empty) would
    # otherwise inline a Python repr — or a bare "None" — into the templates.
    _git_cfg = config.get("git")
    if not isinstance(_git_cfg, dict):
        _git_cfg = {}
    variables.setdefault(
        "GIT_PLATFORM", _normalize_variable_scalar(_git_cfg.get("platform"), default="GitHub")
    )
    variables.setdefault(
        "GIT_REMOTE_URL", _normalize_variable_scalar(_git_cfg.get("remote-url"))
    )
    variables.setdefault(
        "GIT_MAIN_BRANCH", _normalize_variable_scalar(_git_cfg.get("main-branch"), default="main")
    )
    # AGENT_META_REPO (issue #1037): the upstream owner/repo is derivable from
    # the embedded submodule URL (.gitmodules) or from the agent-meta checkout's
    # own git remote, so a project that never ran `--setup` resolves
    # {{AGENT_META_REPO}} instead of shipping the literal token (27x in a
    # 9-provider sync). An explicit variables.AGENT_META_REPO entry (loaded
    # above) always wins. D2: a missing key is a WARN — when neither source
    # yields a slug the key stays unset and the miss is reported here; there is
    # deliberately no "assume upstream" default, which would be wrong for forks.
    if not variables.get("AGENT_META_REPO"):
        _derived_repo = derive_agent_meta_repo(
            agent_meta_root, project_root,
            variables.get("AGENT_META_REL_PATH", ""))
        if _derived_repo:
            variables["AGENT_META_REPO"] = _derived_repo
        else:
            unmapped.append(
                "variables.agent-meta-repo-unresolved: AGENT_META_REPO could not "
                "be derived from .gitmodules or the agent-meta git remote — set "
                "it under variables: in .meta-config/project.yaml"
            )
    # Optional, project-specific string variables (#425): unlike ARCHITECTURE/
    # DEV_COMMANDS below, an empty-string fallback is wrong here because the
    # referencing templates interpolate the value inline (e.g.
    # "{{SNIPPETS_DIR}}/{{DEVELOPER_SNIPPETS_PATH}}") — substituting "" would
    # render a misleading trailing-slash path instead of omitting the clause.
    # A derived <VAR>_SET boolean lets templates wrap the whole clause in
    # {{#if <VAR>_SET}}...{{/if}} (see strip_inactive_conditional_blocks).
    for _optional_var in (
        "DEVELOPER_SNIPPETS_PATH", "TESTER_SNIPPETS_PATH", "DEV_STACK_START",
        "GIT_REMOTE_URL",
    ):
        _optional_value = variables.get(_optional_var)
        if _optional_var == "GIT_REMOTE_URL":
            # Issue #1093 residual: the git agent interpolates the URL inside
            # literal parentheses, so a non-string YAML value (list/dict) or a
            # whitespace-only string must count as absent — otherwise it
            # renders a Python repr or ``(   )``. Scoped to GIT_REMOTE_URL on
            # purpose: the sibling paths are never wrapped, so their plain
            # truthiness semantics stay unchanged.
            _is_set = isinstance(_optional_value, str) and bool(_optional_value.strip())
        else:
            _is_set = bool(_optional_value)
        variables[f"{_optional_var}_SET"] = "true" if _is_set else "false"
        variables.setdefault(_optional_var, "")
    # REQ category placeholders: guarantee substitution so generated context
    # files never keep a literal {{REQ_CATEGORIES_LIST}} / {{REQ_CATEGORIES}}.
    # User-set values (loaded above) take precedence; otherwise derive the long
    # form from the short form (and vice versa), falling back to generic defaults.
    if not variables.get("REQ_CATEGORIES_LIST"):
        variables["REQ_CATEGORIES_LIST"] = variables.get("REQ_CATEGORIES") or (
            "- **Kernfunktionalität** — Kernfeatures des Projekts\n"
            "- **Lifecycle** — Startup, Shutdown, Fehlerbehandlung\n"
            "- **Nichtfunktionale Anforderungen** — Performance, Sicherheit, Wartbarkeit"
        )
    if not variables.get("REQ_CATEGORIES"):
        variables["REQ_CATEGORIES"] = variables.get("REQ_CATEGORIES_LIST") or (
            "- Kernfunktionalität\n- Lifecycle\n- Nichtfunktionale Anforderungen"
        )
    # README structure standard (issue #682 §3): comma-joined strings for
    # inline use in documenter.md prose (not a {{#if}}-gated block, so no
    # standalone.py _ORCHESTRATION_FALLBACKS entry needed -- these three go
    # into _IDENTITY_FALLBACKS/_CONDITIONAL_FALSE_FLAGS instead, see there).
    _readme_cfg = config.get("readme", {})
    variables["README_BADGES"] = ", ".join(
        _readme_cfg.get("badges", ["version", "stack", "license"])
    )
    variables["README_WARNINGS_ENABLED"] = (
        "true" if _readme_cfg.get("warnings", False) else "false"
    )
    variables["README_SECTIONS"] = ", ".join(
        _readme_cfg.get("sections", ["description", "badges", "setup", "structure"])
    )
    # Auto-commit tiers (issue #694): AUTO_COMMIT_ENABLED gates the
    # {{#if}} block in every write-capable role's template;
    # AUTO_COMMIT_BLOCK is the mode-aware rendered prose. Only Task 2's
    # active-role list is available here as `config["roles"]` -- role
    # eligibility itself is resolved again, per-provider, by Task 6's
    # sync-pipeline stage (this variable only needs mode-level content,
    # not the per-role allowlist).
    from .auto_commit import (
        INVALID_CONFIG_MARKER,
        authority_override_violations,
        auto_commit_violations,
        normalize_authority_overrides,
        render_auto_commit_block,
    )
    from .secret_scan import normalized_mode, repo_scope, resolve_secret_scan_mode
    from .commit_trailers import commit_violations, render_commit_trailers

    # commit.trailers (E-19): an invalid block yields no trailers (sync stays
    # rc=0; `--validate` reports the violations).
    _commit_trailers = "" if commit_violations(config) else render_commit_trailers(config)
    # Not setdefault: the "" fallback above already filled the key; only a
    # non-empty explicit variables.COMMIT_TRAILERS wins.
    if not variables.get("COMMIT_TRAILERS"):
        variables["COMMIT_TRAILERS"] = _commit_trailers
    # <VAR>_SET convention: only "true" activates {{#if COMMIT_TRAILERS_SET}}.
    variables["COMMIT_TRAILERS_SET"] = "true" if variables["COMMIT_TRAILERS"] else "false"

    _auto_commit_cfg = config.get("auto_commit", {}) or {}
    # Issue #1181 (K-13/RVW2-1181-03): a semantic grant violation is as
    # disqualifying as a structural auto_commit violation — both land in the
    # same fail-safe with an empty grant map and INVALID_CONFIG_MARKER.
    if auto_commit_violations(config) or authority_override_violations(config, agent_meta_root):
        # Issue #1091 (PR #1118 blocking finding): the same fail-safe as
        # resolve_auto_commit_config -- an invalid block is treated as
        # ``mode: off`` with an empty effective block. The marker makes
        # render_auto_commit_block emit an explicit "off" notice instead of
        # an empty section: on hookless providers (has_hooks: false) no guard
        # hook enforces the allowlist, so the rendered prose is the only
        # place the fail-safe can reach the agent.
        _auto_commit_resolved = {
            "mode": "off",
            "triggers": [],
            "file_count_threshold": 5,
            "custom_script": None,
            "secret_scan_mode": "off",
            "secret_scan": False,
            INVALID_CONFIG_MARKER: True,
            "commit_trailers": [],
            "authority_overrides": {},
        }
    else:
        _threshold = _auto_commit_cfg.get("file_count_threshold", 5)
        if isinstance(_threshold, float) and _threshold.is_integer():
            # schema type: integer -- 5.0 is valid, render it as 5.
            _threshold = int(_threshold)
        _secret_mode = normalized_mode(resolve_secret_scan_mode(config)[0])
        # No hook gets installed outside the repo root, so do not claim one.
        if (_secret_mode == "commit" and project_root is not None
                and repo_scope(project_root) != "root"):
            _secret_mode = "manual"
        _auto_commit_resolved = {
            "mode": _auto_commit_cfg.get("mode", "off"),
            "triggers": _auto_commit_cfg.get("triggers", []),
            "file_count_threshold": _threshold,
            "custom_script": _auto_commit_cfg.get("custom_script"),
            "secret_scan_mode": _secret_mode,
            "secret_scan": _secret_mode == "commit",
            "commit_trailers": _commit_trailers.split("\n") if _commit_trailers else [],
            # D17: only normalized `direct` grants; no filtering against the
            # active roles here (T8/T9 own that step; config.py sees the block).
            "authority_overrides": normalize_authority_overrides(
                _auto_commit_cfg.get("authority_overrides")),
        }
    # ``AUTO_COMMIT_ENABLED`` gates the {{#if}} block. The fail-safe notice
    # must render, so the gate stays "true" even though the effective mode is
    # "off" -- the notice itself tells the agent not to commit.
    variables["AUTO_COMMIT_ENABLED"] = (
        "true"
        if _auto_commit_resolved["mode"] != "off"
        or _auto_commit_resolved.get(INVALID_CONFIG_MARKER)
        else "false"
    )
    # Global fallback rendered at the default "direct" authority, for paths
    # outside the per-role overlay (e.g. standalone/skill rendering). The
    # role-aware values are resolved later in agent_sync.sync_agents_for_provider
    # from `_AUTO_COMMIT_RESOLVED` (issue #767).
    from .secret_scan import scan_command as _scan_command
    variables["AUTO_COMMIT_BLOCK"] = render_auto_commit_block(
        _auto_commit_resolved, command=_scan_command(agent_meta_root, project_root))

    variables["_AUTO_COMMIT_RESOLVED"] = _auto_commit_resolved
    # PROJECT_GOAL: fall back to the project description when not set explicitly
    if not variables.get("PROJECT_GOAL") and variables.get("PROJECT_DESCRIPTION"):
        variables["PROJECT_GOAL"] = variables["PROJECT_DESCRIPTION"]
    # PROJECT_CONTEXT / ARCHITECTURE / DEV_COMMANDS: only ever set by the
    # interactive `sync.py --setup` wizard (scripts/lib/setup.py), with no
    # fallback anywhere else — any project whose .meta-config/project.yaml
    # was hand-written or predates these variables gets a literal
    # unsubstituted {{VAR}} in every template that references them (e.g.
    # openscad-developer.md's "Dev environment:" line). Fall back the same
    # way PROJECT_GOAL does above, to the closest existing value, or to an
    # empty string rather than leaking the placeholder.
    if not variables.get("PROJECT_CONTEXT"):
        variables["PROJECT_CONTEXT"] = variables.get("PROJECT_DESCRIPTION", "")
    variables.setdefault("ARCHITECTURE", "")
    variables.setdefault("DEV_COMMANDS", "")
    # TECH_STACK (issue #983): project variable of the sharkord platform layer
    # (the "Tech Stack" block of the generated release notes, documented in
    # agents/2-platform/sharkord-release.md). It had no filler, so the token
    # shipped literally; the declared language set is the closest existing value
    # and serves as the derived fallback. An explicit variables.TECH_STACK wins;
    # with no PROJECT_LANGUAGES either the key stays undefined so the D3(a)
    # grace WARN reports it rather than substituting a blank "Tech stack:" line.
    if variables.get("PROJECT_LANGUAGES"):
        variables.setdefault("TECH_STACK", variables["PROJECT_LANGUAGES"])
    # MAX_PARALLEL_AGENTS: auto-inject from top-level config field (default: 2)
    variables["MAX_PARALLEL_AGENTS"] = str(
        config.get("max-parallel-agents", DEFAULT_MAX_PARALLEL_AGENTS)
    )
    # COMPACT_MODE / CONTEXT_PROFILE (issue #540 + IC-02): derived from the
    # resolved context profile. The core builder is provider-agnostic, so the
    # global resolution (empty provider => no provider-override) is the
    # fallback here; the per-provider values are injected by
    # agent_sync._build_provider_vars via variables["_PROVIDER_CONTEXT_PROFILE_VARS"]
    # (AC-30). Placed AFTER the user-variables loop so this derived value always
    # wins over a stale variables.COMPACT_MODE / variables.CONTEXT_PROFILE entry
    # in project.yaml (context_file.mode / context-profile are the canonical
    # sources). Consumed by generated context templates via {{#if COMPACT_MODE}}
    # / {{CONTEXT_PROFILE}}, resolved against the variables dict by
    # TemplateBuilder.resolve_conditionals(). With no opt-in key every value is
    # the full/false fallback, so renders stay byte-identical to the Phase-1
    # goldens (AC-01/AC-23).
    try:
        _global_profile = resolve_context_profile(config, "")
    except ValueError as exc:
        # IC-01: an out-of-enum context-profile is a hard config error. Wrapped
        # as SyncError so _build_context aborts with a clean rc 1
        # (context-profile.invalid) instead of a raw traceback.
        raise SyncError(f"context-profile.invalid: {exc}") from exc
    variables["COMPACT_MODE"] = (
        "true" if _global_profile.context_file_mode == "compact" else "false"
    )
    variables["CONTEXT_PROFILE"] = _global_profile.profile
    variables["CONTEXT_PROFILE_COMPACT"] = (
        "true" if _global_profile.profile == "compact" else "false"
    )
    return unmapped


def _build_merge_policy_variables(
    variables: dict, config: dict, agent_meta_root: Path,
) -> None:
    """Populate the five merge-policy render variables (issue #783, IC-5).

    Resolves ``git.merge-policy``/``git.merge-enforcement`` for the first
    active provider (so ``git.provider-overrides.<provider>`` applies) and
    renders block, fail-safe notice and machine-readable mode/enforcement.

    Gate invariant (AC-7): ``MERGE_GATE_ENABLED`` is ``"true"`` iff the
    rendered block or the fail-safe notice is non-empty. One assignment keeps
    block and gate from drifting apart; invalid/unreadable/incompatible
    configs always produce a non-empty notice, so the fail-safe renders.
    """
    from .merge_policy import (
        render_merge_policy_block,
        render_merge_policy_notice,
        resolve_merge_policy,
    )

    active_providers = resolve_providers(
        config, load_providers_config(agent_meta_root))
    provider = active_providers[0] if active_providers else ""
    resolution = resolve_merge_policy(config, provider)
    block = render_merge_policy_block(resolution)
    notice = render_merge_policy_notice(resolution)
    variables["MERGE_POLICY_BLOCK"] = block
    variables["MERGE_POLICY_NOTICE"] = notice
    variables["MERGE_POLICY_MODE"] = resolution.policy
    variables["MERGE_ENFORCEMENT"] = resolution.enforcement
    variables["MERGE_GATE_ENABLED"] = "true" if (block or notice) else "false"


def _build_provider_variables(
    variables: dict,
    config: dict,
    agent_meta_root: Path,
    *,
    warn_sink: list[str] | None = None,
    active_set: ActiveSet | None = None,
) -> None:
    """Populate AI-provider routing/location variables.

    Parameter contract:
        variables: mutated in place — receives PROVIDER_ROUTING, AGENT_LOCATIONS,
            AGENT_HINTS_CLAUDE, AGENTS_DIR and AI_PROVIDER.
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for provider config lookup).
        warn_sink: optional list sink forwarded to `build_agent_hints()` so
            activation warnings surface instead of being dropped.

    Order dependency: must run after `_build_core_variables()` — the
    AGENTS_DIR/AI_PROVIDER auto-injection below only fires when the user
    hasn't already set them via project.yaml's `variables:` block (loaded by
    the core-variables step).
    """
    # Build dynamic provider routing string
    provider_config = load_providers_config(agent_meta_root)
    providers = resolve_providers(config, provider_config)

    agent_locations = []

    for p in providers:
        if p in provider_config:
            pc = provider_config[p]
            cfile = pc.get("context_file")
            # Collect agent locations for AGENTS.md
            agents_dir = pc.get("agents_dir")
            if agents_dir and cfile == "AGENTS.md":
                display_name = pc.get("display-name", p)
                agent_locations.append(f"- **{display_name}:** Agent files in `{agents_dir}/`. Invoke by name.")

    variables["PROVIDER_ROUTING"] = build_provider_routing(
        [p for p in providers if p in provider_config], provider_config)
    variables["AGENT_LOCATIONS"] = "\n".join(agent_locations) if agent_locations else "Agent files in provider-specific directories."
    # AGENT_HINTS_CLAUDE: entry-point hint without the per-agent table.
    # Claude Code injects agent descriptions natively into the system prompt,
    # so the table in CLAUDE.md would be a duplication — dropped for Claude only.
    variables["AGENT_HINTS_CLAUDE"] = build_agent_hints(
        config, agent_meta_root, include_table=False, warn_sink=warn_sink,
        active_set=active_set,
    )
    # AGENTS_DIR: generated agents directory of the first active provider.
    # Derived from provider config so multi-provider setups (Gemini, Opencode, …)
    # don't inherit a Claude-specific path. Falls back to ".claude/agents" only
    # when no provider resolves (e.g. all deactivated).
    if "AGENTS_DIR" not in variables:
        _pc_for_dir = load_providers_config(agent_meta_root)
        _active_providers = resolve_providers(config, _pc_for_dir)
        _first_provider = _active_providers[0] if _active_providers else None
        variables["AGENTS_DIR"] = (
            _pc_for_dir.get(_first_provider, {}).get("agents_dir", ".claude/agents")
            if _first_provider else ".claude/agents"
        )
    # AI_PROVIDER: auto-inject from top-level config field (not nested in variables)
    if "AI_PROVIDER" not in variables:
        provider_config = load_providers_config(agent_meta_root)
        variables["AI_PROVIDER"] = config.get("ai-provider", "") or ", ".join(
            resolve_providers(config, provider_config)
        )


def _build_orch_variables(
    variables: dict, unmapped: list[str], config: dict, agent_meta_root: Path,
    active_set: ActiveSet | None = None, project_root: Path | None = None,
    model: RoutingModel | None = None,
) -> None:
    """Populate orchestrator/A2A/native-extensions/analysis flag variables.

    Parameter contract:
        variables: mutated in place — receives ORCHESTRATOR_*, ORCH_MODE_*,
            ORCH_TOPOLOGY_*, ORCH_MAX_INSTANCES, ORCH_SINGLETON_DECLARED,
            REPO_CONTAINMENT_*, A2A_*, DIRECT_DISPATCH_*,
            DELEGATION_FIRST_ENABLED,
            ORCHESTRATOR_OUTCOME_CACHING/CACHE_*,
            CHECKPOINTING_ENABLED, NATIVE_EXTENSIONS_*, ANALYSIS_ENABLED,
            FILE_AFFINITY_HINT, UNKNOWN_FALLBACK_*, A2A_HANDOFF_BLOCK and
            ANTI_RECURSION_BLOCK.
        unmapped: mutated in place — receives an `"analysis: <error>"` entry
            when the optional AST-affinity analyzer raises unexpectedly.
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for the direct-dispatch
            template and the analysis module).
        active_set: the per-sync ActiveSet (computed when omitted); filters
            ANTI_RECURSION_BLOCK and DIRECT_DISPATCH_SECTION (IC-18 no. 6/7).
        project_root: the consuming project's root (where ``.meta-config/``
            lives); needed to resolve the tmp-sink paths. Falls back to
            ``agent_meta_root`` for self-hosting/test callers.
        model: the per-sync RoutingModel (DIRECT_DISPATCH_SECTION,
            ROUTING_DETAILS_ENABLED); framework defaults when omitted.
    """
    active_set = _resolve_active_set(active_set, config, agent_meta_root)
    orch_config = config.get("orchestrator", {})
    variables["ORCHESTRATOR_ENABLED"] = "true" if orch_config.get("enabled", True) else "false"
    variables["ORCHESTRATOR_STRICT"] = "true" if orch_config.get("strict", True) else "false"
    variables["DIRECT_DISPATCH_ENABLED"] = "true" if orch_config.get("direct-dispatch-enabled", True) else "false"
    variables["DELEGATION_FIRST_ENABLED"] = "true" if orch_config.get("delegation-first", True) else "false"
    # ORCH_MODE_*: mutually-exclusive, flat mode flags for the use-orchestrator rule.
    # Exactly one is "true". These replace nested {{#if}}/{{else}} in the rule
    # template so the conditional stripper can never render two modes at once.
    # Resolution (mode precedence + legacy fallback) lives in _resolve_orch_mode()
    # so per-provider overrides (orchestrator.provider-overrides.<Provider>.mode)
    # can reuse the same logic in scripts/sync.py.
    _orch_mode = _resolve_orch_mode(orch_config)
    variables.update(_orch_mode_flags(_orch_mode))
    # AC-24 (G8): in ``main-chat`` mode the orchestrator agent is deliberately
    # not emitted (``active_set.role_emitted_for_provider``), so the render-facing
    # role flag must not claim a spawnable orchestrator. The ActiveSet keeps the
    # role in ``roles`` (permission scans, routability questions) — this is the
    # prose flag only, and it is global-mode scoped exactly like ROLE_* itself.
    if _orch_mode == "main-chat":
        variables["ROLE_ORCHESTRATOR_ACTIVE"] = "false"

    # ORCH_TOPOLOGY_*: provider-LESS (global) block, wired exactly like the
    # ORCH_MODE_* flags above. IC-4 pins its value to the PROJECT declaration:
    # ``orchestrator.topology`` or "" — never a provider-derived resolution and
    # never a provider override (``ORCH_TOPOLOGY_EXPLICIT`` is "true" only for
    # the project scope). With the key unset all four boolean gates stay
    # "false", so every consumer project renders its historic branch
    # byte-identically (AC-6/AC-18). The provider-scoped render paths
    # (context.py::_build_managed_block, rules.py::_merged_rule_vars) re-resolve
    # the *declared* value with provider=... and overwrite these.
    _project_topology = orch_config.get("topology")
    variables.update(_topology_flags(
        "" if _project_topology is None else str(_project_topology).strip(),
        explicit=_project_topology is not None,
        source="project" if _project_topology is not None else "derived",
    ))

    # ORCH_TOPOLOGY_EFFECTIVE*: provider-LESS start value, i.e. the
    # non-authoritative basis (G2, RVW2-1190-09). It is built from the PROJECT
    # declaration only — no provider loop, no capability cells, no active set:
    # a provider override must never leak into the global dict.
    # * declared  := orchestrator.topology (None when unset)
    # * effective := declared when it is a valid topology, else the fail-safe
    #                "subagent" (the hard enum error stays in
    #                _validate_orchestrator_topology)
    # * source    := "project" when declared, else "derived"
    # Every provider-scoped render seam (context.py, rules.py, … from Task 4
    # onward) MUST overwrite all seven flags via
    # variables._provider_topology_flags(); this dict is never authoritative.
    # Kept as a literal marker: tests/test_orchestrator_topology_effective_
    # flags.py::test_global_block_is_documented_as_non_authoritative pins it.
    from .topology import VALID_TOPOLOGIES, TopologyResolution

    _declared_topology = (
        None if _project_topology is None else str(_project_topology).strip()
    )
    _global_resolution = TopologyResolution(
        declared=_declared_topology,
        effective=(
            _declared_topology
            if _declared_topology in VALID_TOPOLOGIES
            else "subagent"
        ),
        source="project" if _declared_topology is not None else "derived",
        derived_from=None,
        degraded_from=None,
        degradation_reason=None,
        verification_state=None,
    )
    variables.update(_effective_topology_flags(_global_resolution, mode=_orch_mode))

    # ORCH_MAX_INSTANCES / ORCH_SINGLETON_DECLARED: provider-LESS (global)
    # project-scope block (P3, AC-8). The unset count is the single-instance
    # default "1"; ``ORCH_SINGLETON_DECLARED`` answers presence, never
    # truthiness. Provider-scoped effective counts are re-resolved in
    # rules.py (Task 7) and reported by the consistency check (Task 6).
    variables.update(_instance_flags(
        orch_config.get("max-instances"),
        singleton_declared="singleton" in orch_config,
    ))

    # REPO_CONTAINMENT_*: base (provider-independent) flags, wired exactly like
    # the ORCH_MODE_* flags above. The per-provider render paths
    # (context.py::_build_context_vars, rules.py::_merged_rule_vars) re-resolve
    # with provider=... and overwrite these, so a provider override wins.
    variables.update(repo_containment_variables(config))
    # TMP_SINK_PATH (IC-34, D1) is fed from the resolved artifact matrix in
    # build_variables — after _build_artifact_variables — so the scratch sink
    # has exactly one source. Do not re-derive it from REPO_CONTAINMENT_TMP_PATH.
    # IC-05/ADR-01: every other tmp-sink form comes from the single resolver.
    # TMP_SINK_ABS_PATH/TMP_SINK_ENV_PIN_BLOCK are omitted for a disabled sink
    # (AC-25); PYTEST_BASETEMP is always available and shell-quoted into the
    # configured suite commands (AC-13/AC-34). A leftover token is a hard
    # failure (AC-14) — the sync CLI maps SyncError to rc 1.
    from .repo_containment import TmpSinkError
    from .tmp_paths import resolve_tmp_paths, tmp_sink_env_pin_block

    _tmp_root = (
        Path(project_root) if project_root is not None else Path(agent_meta_root)
    )
    try:
        _tmp_paths = resolve_tmp_paths(_tmp_root, config)
    except TmpSinkError as exc:
        raise SyncError(str(exc)) from exc
    if _tmp_paths.enabled and _tmp_paths.absolute is not None:
        variables["TMP_SINK_ABS_PATH"] = str(_tmp_paths.absolute)
        variables["TMP_SINK_ENV_PIN_BLOCK"] = tmp_sink_env_pin_block(_tmp_paths)
    variables["PYTEST_BASETEMP"] = _tmp_paths.pytest_basetemp
    for _token_key in ("TEST_COMMANDS", "CODE_QUALITY_RULES"):
        _token_value = variables.get(_token_key)
        if isinstance(_token_value, str):
            variables[_token_key] = _replace_pytest_basetemp_token(
                _token_value, _tmp_paths.pytest_basetemp
            )
    if any(
        isinstance(variables.get(_token_key), str)
        and PYTEST_BASETEMP_TOKEN in variables[_token_key]
        for _token_key in ("TEST_COMMANDS", "CODE_QUALITY_RULES")
    ):
        raise SyncError(
            "tmp-sink.pytest-token: '{{PYTEST_BASETEMP}}' was not resolved in "
            "TEST_COMMANDS/CODE_QUALITY_RULES."
        )
    # A2A_PROTOCOL_ENABLED: structured agent-to-agent handoff envelope.
    # Active when orchestrator.handoff.protocol is set (default "a2a-v1").
    # Disable via handoff.protocol: none/false to drop the ~90-line A2A section.
    _handoff_cfg = orch_config.get("handoff", {})
    _handoff_protocol = _handoff_cfg.get("protocol", "a2a-v1") if isinstance(_handoff_cfg, dict) else _handoff_cfg
    variables["A2A_PROTOCOL_ENABLED"] = (
        "false" if str(_handoff_protocol).lower() in ("none", "false", "off", "") else "true"
    )
    # DIRECT_DISPATCH_SECTION (PR 4.1 / P26, AC-R7): generated from the
    # framework routing model instead of the static config copy. Only active
    # roles carrying `routing.direct_dispatch: true` become rows; the generator
    # emits the exact legacy template format (golden text-identical).
    from .intent_routing import build_direct_dispatch_section

    _dd_enabled = orch_config.get("direct-dispatch-enabled", True)
    if _dd_enabled:
        _active_role_names = set(active_set.roles) if active_set is not None else set()
        variables["DIRECT_DISPATCH_SECTION"] = build_direct_dispatch_section(
            agent_meta_root, _active_role_names, model=model
        )
    else:
        variables["DIRECT_DISPATCH_SECTION"] = ""
    # PR 4.1: lazy routing detail file switch (routing-overrides.detail-file).
    variables["ROUTING_DETAILS_ENABLED"] = (
        "true" if model is None or model.detail_file else "false"
    )
    # ORCHESTRATOR_OUTCOME_CACHING: auto-inject from outcome-caching block in project.yaml
    oc_config = config.get("outcome-caching", {})
    variables["ORCHESTRATOR_OUTCOME_CACHING"] = "true" if oc_config.get("enabled", False) else "false"
    variables["ORCHESTRATOR_CACHE_TTL"] = str(oc_config.get("ttl_seconds", 3600))
    variables["ORCHESTRATOR_CACHE_MAX_ENTRIES"] = str(oc_config.get("max_entries", 100))
    # CHECKPOINTING_ENABLED: persistent session checkpoints for long orchestrations.
    # Default on; disable via orchestrator.checkpointing: false for lightweight projects.
    variables["CHECKPOINTING_ENABLED"] = (
        "false" if orch_config.get("checkpointing", True) is False else "true"
    )
    # WORKER_CONTROL_ENABLED / PROGRESS_CHAT_PUSH_ENABLED
    # (SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19, IC-2 / O4). Both derive from
    # the declared `worker_control_tools` capability — the provider's
    # messaging/worker-control tool surface — never from a provider name and
    # never from hook support. Missing/empty key resolves fail-safe to false.
    _wcc_provider_config = load_providers_config(agent_meta_root)
    _wcc_active = resolve_providers(config, _wcc_provider_config)
    _wcc_caps = load_provider_capabilities(agent_meta_root)

    def _declared_worker_tools(provider: str) -> list:
        declared = (_wcc_caps.get(provider) or {}).get("worker_control_tools")
        return (
            [t for t in declared if isinstance(t, str) and t]
            if isinstance(declared, list) else []
        )

    variables["WORKER_CONTROL_ENABLED"] = (
        "true" if any(_declared_worker_tools(p) for p in _wcc_active) else "false"
    )
    # IC-3: the provider-less basis for the prose tool list. Union of all
    # active providers' declared tools, order-preserving + deduplicated; the
    # per-provider override in agent_sync._build_provider_vars is authoritative
    # at render time, so no mixed-provider render can leak a foreign literal.
    _wcc_global_tools: list[str] = []
    for _wcc_provider in _wcc_active:
        for _wcc_tool in _declared_worker_tools(_wcc_provider):
            if _wcc_tool not in _wcc_global_tools:
                _wcc_global_tools.append(_wcc_tool)
    variables["WORKER_CONTROL_TOOLS"] = render_worker_control_tools(_wcc_global_tools)
    # O4: the progress-chat push gate is the messaging-tool capability, not
    # hooks. Keep the "all active providers" structure so a mixed set stays
    # conservative in the global value; agent_sync refines it per provider at
    # render time (same seam, no hook / provider-name branch).
    variables["PROGRESS_CHAT_PUSH_ENABLED"] = (
        "true"
        if _wcc_active and all(_declared_worker_tools(p) for p in _wcc_active)
        else "false"
    )
    # NATIVE_EXTENSIONS_ENABLED: exempt platform-native extension mechanisms
    # (Skills, Plugins, Lifecycle-Hooks) from the STRICT-mode orchestrator gate.
    # Default on; disable via orchestrator.native-extensions.enabled: false.
    _native_ext_cfg = orch_config.get("native-extensions", {})
    _native_ext_enabled = _native_ext_cfg.get("enabled", True) if isinstance(_native_ext_cfg, dict) else bool(_native_ext_cfg)
    variables["NATIVE_EXTENSIONS_ENABLED"] = "true" if _native_ext_enabled else "false"
    _native_ext_whitelist = _native_ext_cfg.get("whitelist", []) if isinstance(_native_ext_cfg, dict) else []
    variables["NATIVE_EXTENSIONS_WHITELIST_ACTIVE"] = "true" if _native_ext_whitelist else "false"
    variables["NATIVE_EXTENSIONS_WHITELIST_TABLE"] = (
        "\n".join(f"- `{s}`" for s in _native_ext_whitelist) if _native_ext_whitelist else ""
    )
    # ANALYSIS_ENABLED: AST-based file affinity analysis for parallelization hints.
    # Activate via: analysis: enabled: true in project.yaml (default: false).
    # When enabled, FILE_AFFINITY_HINT is populated with a Markdown dependency table.
    _analysis_cfg = config.get("analysis", {})
    _analysis_enabled = bool(_analysis_cfg.get("enabled", False)) if isinstance(_analysis_cfg, dict) else False
    variables["ANALYSIS_ENABLED"] = "true" if _analysis_enabled else "false"
    if _analysis_enabled:
        try:
            _deps = analyze_project(agent_meta_root)
            _analyzer = FileAffinityAnalyzer(agent_meta_root)
            variables["FILE_AFFINITY_HINT"] = _analyzer.format_hint(_deps)
        except (ImportError, ModuleNotFoundError):
            variables["FILE_AFFINITY_HINT"] = ""  # optional feature, module not available
        except Exception as e:  # noqa: BLE001
            unmapped.append(f"analysis: {e}")
            variables["FILE_AFFINITY_HINT"] = ""
    else:
        variables["FILE_AFFINITY_HINT"] = ""
    # UNKNOWN_FALLBACK: granular flags (new object format) or legacy string
    # Nested explicit null (`unknown-fallback:` with no value) == unset (SR-A-28);
    # _normalize_null_blocks only covers top-level keys.
    unknown_fallback = orch_config.get("unknown-fallback") or {}
    if isinstance(unknown_fallback, str):
        # Legacy string format: backward compatibility
        variables["UNKNOWN_FALLBACK_META_FEEDBACK"] = "true" if unknown_fallback == "meta-feedback" else "false"
        variables["UNKNOWN_FALLBACK_MAIN_CHAT"] = "true" if unknown_fallback == "main-chat" else "false"
        variables["UNKNOWN_FALLBACK_ASK_USER"] = "true" if unknown_fallback == "ask-user" else "false"
    else:
        # New object format: individual boolean flags. A list/number (invalid
        # shape) degrades to the defaults instead of raising AttributeError.
        if not isinstance(unknown_fallback, dict):
            unknown_fallback = {}
        variables["UNKNOWN_FALLBACK_META_FEEDBACK"] = "true" if unknown_fallback.get("meta-feedback", True) else "false"
        variables["UNKNOWN_FALLBACK_MAIN_CHAT"] = "true" if unknown_fallback.get("main-chat", True) else "false"
        variables["UNKNOWN_FALLBACK_ASK_USER"] = "true" if unknown_fallback.get("ask-user", False) else "false"
    # A2A_T_SIZE_LIMIT / A2A_T_SIZE_LIMIT_TOKENS: hard gate for payload.t inline length.
    t_limit = resolve_a2a_t_size_limit(config)
    variables["A2A_T_SIZE_LIMIT"] = str(t_limit)
    variables["A2A_T_SIZE_LIMIT_TOKENS"] = str(max(1, t_limit // 4))
    # A2A_MAX_DEPTH: configurable delegation depth, rendered as a documented
    # soft gate (no hard reject since validate_envelope() dropped the check).
    # Read from orchestrator.delegation.max_depth (default: 10, range: 1-50).
    _delegation_cfg = orch_config.get("delegation", {})
    _max_depth = _delegation_cfg.get("max_depth", 10) if isinstance(_delegation_cfg, dict) else 10
    if not isinstance(_max_depth, int) or isinstance(_max_depth, bool):
        _max_depth = 10
    _max_depth = max(1, min(50, _max_depth))  # clamp to valid range
    variables["A2A_MAX_DEPTH"] = str(_max_depth)
    # Delegation granularity limits and D9/D10 base variables (IC-5). These are
    # provider-less defaults; provider-effective _model_routing_flags values
    # overwrite them when the project is model-routing driven.
    _delegation_limits = resolve_delegation_limits(config)
    _task_sizes = _delegation_limits["task-sizes"]
    _ts_s = _task_sizes["S"]
    _ts_m = _task_sizes["M"]
    _ts_l = _task_sizes["L"]
    _ts_xl = _task_sizes["XL"]
    variables["TASK_SIZE_S_MAX"] = str(_ts_s)
    variables["TASK_SIZE_M_MIN"] = str(_ts_s + 1)
    variables["TASK_SIZE_M_MAX"] = str(_ts_m)
    variables["TASK_SIZE_L_MIN"] = str(_ts_m + 1)
    variables["TASK_SIZE_L_MAX"] = str(_ts_l)
    variables["TASK_SIZE_XL_RANGE"] = (
        ">" + str(_ts_l) if _ts_xl is None else f"{_ts_l + 1}\u2013{_ts_xl}"
    )
    _max_files = _delegation_limits["max-files-per-dispatch"]
    variables["MAX_FILES_PER_DISPATCH"] = "" if _max_files is None else str(_max_files)
    variables["MAX_FILES_PER_DISPATCH_SET"] = "false" if _max_files is None else "true"
    variables["LOCAL_MAX_FILES"] = str(_delegation_limits["local-max-files"])
    variables["ORCH_LOCAL_MINI_TASK_ACTIVE"] = "false"
    variables["ORCH_LOCAL_MINI_TASK_BLOCK"] = ""
    variables["ORCH_LOCAL_ZERO_WRITE_RULE"] = ""
    variables["ORCH_LOCAL_ON_ZERO_WRITE"] = _resolve_global_on_zero_write(orch_config)
    variables["ORCH_DELEGATION_CAP_ACTIVE"] = (
        "true"
        if _max_files is not None
        or variables["ORCH_LOCAL_MINI_TASK_ACTIVE"] == "true"
        else "false"
    )
    variables["ORCH_LOCAL_DELEGATION_CONFIGURED"] = (
        "true" if _local_delegation_configured(config) else "false"
    )
    # D10 default-ON base value; provider-effective flags overwrite per provider.
    variables["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] = (
        "true" if DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS else "false"
    )
    # D11 spawn limits are global project config (no provider scope), so they
    # add no _model_routing_flags key and no provider merge: base values only.
    variables["ORCH_SPAWN_LIMITS_BLOCK"] = _render_spawn_limits_block(config)
    variables["ORCH_SPAWN_LIMITS_CONFIGURED"] = (
        "true" if _spawn_limits_configured(config) else "false"
    )
    # Pre-resolved block variables for Modern Mode templates (no {{#if}} needed).
    # Each block is either the real content or an empty string when the flag is off.
    variables["A2A_HANDOFF_BLOCK"] = (
        "A2A-Envelopes nur für Routen mit schema-gebundenem Contract (role-defaults.yaml handoff.input_schema/output_schema zeigt auf eine echte Datei) — sonst normales Klartext-Delegationsformat: "
        "IPayload (t, ctx, con, refs, pri, dep), "
        "IEnvelope (protocol_version, handoff_id, source_agent, target_agent, schema_ref, payload). "
        f"payload.t ≤ {variables.get('A2A_T_SIZE_LIMIT', '300')} Zeichen."
        if variables.get("A2A_PROTOCOL_ENABLED") == "true" else ""
    )
    variables["ANTI_RECURSION_BLOCK"] = _anti_recursion_block(agent_meta_root, active_set)


def _anti_recursion_block(agent_meta_root: Path, active_set: ActiveSet) -> str:
    """ANTI_RECURSION_BLOCK (IC-18 no. 6): reference roles from data ∩ ActiveSet.

    The candidate list is ``role-defaults.yaml: anti_recursion.reference_roles``
    (order kept); only roles in ``active_set.roles`` are named. Without any
    active reference role the second sentence is dropped.
    """
    raw = (load_roles_config(agent_meta_root).get("anti_recursion") or {}).get("reference_roles")
    candidates = [str(r) for r in raw] if isinstance(raw, list) else []
    named = [role for role in candidates if active_set.has(role)]
    block = "Anti-Recursion: NIEMALS zurück an orchestrator delegieren."
    if named:
        block += " Nur " + "/".join(named) + " aus Kontext verweisen."
    return block


def _build_subagent_permission_variables(variables: dict, config: dict) -> None:
    """Populate the global subagent-permission policy variables (Feature A).

    Mirrors ``_build_orch_variables``: the flat boolean flags plus the
    pre-rendered ``SUBAGENT_PERMISSIONS_BLOCK`` prose. The global mode is
    resolved through the same non-exiting resolver as the per-provider bundle;
    the hard fail lives in ``_validate_subagent_permissions`` (already run by
    ``load_config`` before this function).
    """
    mode = resolve_effective_subagent_permission_mode(config)
    variables.update(_subagent_permission_flags(mode))
    variables["SUBAGENT_PERMISSIONS_BLOCK"] = render_subagent_permission_block(mode)


def _resolve_active_set(
    active_set: ActiveSet | None, config: dict, agent_meta_root: Path,
    project_root: Path | None = None,
) -> ActiveSet:
    """Return the per-sync ActiveSet, computing it only for standalone callers.

    ``_validate_subagent_permissions`` runs inside ``load_config`` (before any
    sync context exists) and computes its own ActiveSet in strict mode only.

    The sync pipeline computes the ActiveSet once and passes it in (IC-17);
    direct callers (tests, tooling) get a locally computed one. Warnings are
    swallowed here -- the pipeline logs them from its own computation.
    """
    if active_set is not None:
        return active_set
    return compute_active_set(
        config, agent_meta_root, project_root or agent_meta_root, warn_sink=[])


def _build_project_specific_agents(
    config: dict, agent_meta_root: Path, project_root: Path | None
) -> str:
    """Render ``PROJECT_SPECIFIC_AGENTS`` (#958, IC-6/AC-11 d).

    Empty string without project roles -- the placeholder stays byte-identical
    to the historic value, so the golden corpus hash is untouched (AC-1).
    Rows come from the resolved override map with the project root as the
    second source: a declared but non-rendered role (collision, deprecation)
    never appears. The short description is the ``project-roles:`` declaration.
    """
    if project_root is None:
        return ""
    overrides, _ = collect_sources(
        agent_meta_root, config.get("platforms", []), project_root=project_root)
    declared = config.get("project-roles")
    declared = declared if isinstance(declared, dict) else {}
    rows = []
    for role, source_path in sorted(overrides.items()):
        if _source_layer(source_path, agent_meta_root) != "project":
            continue
        entry = declared.get(role)
        entry = entry if isinstance(entry, dict) else {}
        short_desc = entry.get("short_desc") or entry.get("description") or ""
        rows.append(f"| `{role}` | {short_desc} | `{source_path.name}` |")
    if not rows:
        return ""
    return (
        "| Rolle | Kurzbeschreibung | Datei |\n"
        "|-------|------------------|-------|\n"
        + "\n".join(rows)
    )


def _build_platform_variables(
    variables: dict, unmapped: list[str], config: dict, agent_meta_root: Path,
    active_set: ActiveSet | None = None,
    *, project_root: Path | None = None,
) -> None:
    """Populate SE/Knowledge-Engine/role-toggle variables and the delegation table.

    Parameter contract:
        variables: mutated in place — receives SE_*, the SE cascade variables
            (role-defaults.yaml `se_variables` defaults), KNOWLEDGE_*,
            VALIDATOR_ENABLED, DEVELOPER_TIERS_ENABLED, EFFORT_ESTIMATOR_ENABLED,
            WEB_PROJECT_ENABLED, `active_agents`, `active_agents_table`,
            AGENT_DELEGATION_TABLE and PROJECT_SPECIFIC_AGENTS.
        unmapped: mutated in place — forwarded to `_load_se_variable_defaults()`
            as its warnings sink (SE-variable load errors, audit #402).
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for role-defaults.yaml and the
            agents-table template partial).
        project_root: consumer project root (#958) -- the second role source
            for PROJECT_SPECIFIC_AGENTS; ``None`` keeps the placeholder empty.

    Order dependency: must run after the orchestrator/A2A variables (the
    delegation table conditions on ORCH_MODE_*/ORCHESTRATOR_ENABLED) and
    before `_build_dod_variables()`/quality-pipelines (the table only reflects
    role/orchestrator flags known at this point, matching pre-#566 behavior).
    """
    gates = resolve_activation_gates(agent_meta_root, config)

    def _mirror(group: str) -> str:
        return "true" if (gates.get(group) or {}).get("enabled", False) else "false"

    # SYSTEMS_ENGINEERING_ENABLED (activation mirror)
    variables["SE_ENABLED"] = _mirror("se")
    # SE_BASE_DIR: configurable output directory for SE artifacts.
    # Read from se_output.base_dir (default: "SE").
    se_output = config.get("se_output", {})
    variables["SE_BASE_DIR"] = se_output.get("base_dir", "SE") if isinstance(se_output, dict) else "SE"
    # SE cascade variables — fall back to role-defaults.yaml defaults if not set in project config.
    _se_vars_defaults = _load_se_variable_defaults(agent_meta_root, unmapped)
    for _sv_key, _sv_val in _se_vars_defaults.items():
        if _sv_key not in variables:
            variables[_sv_key] = str(_sv_val)
    # KNOWLEDGE_ENGINE_ENABLED / KNOWLEDGE_DOMAIN / KNOWLEDGE_BUNDLE_PATH —
    # Mirrors the SE block above; consumed by the knowledge-* agent templates
    # and the intent-routing table generator (delegation_table.py).
    ke_config = config.get("knowledge-engine", {})
    variables["KNOWLEDGE_ENGINE_ENABLED"] = _mirror("knowledge")
    variables["KNOWLEDGE_DOMAIN"] = ke_config.get("domain", "research")
    variables["KNOWLEDGE_BUNDLE_PATH"] = ke_config.get("bundle-path", "knowledge")
    variables["KNOWLEDGE_SCHEMA_PATH"] = f"{variables['KNOWLEDGE_BUNDLE_PATH']}/schema.md"
    variables["KNOWLEDGE_WIKI_DIR"] = f"{variables['KNOWLEDGE_BUNDLE_PATH']}/wiki"
    variables["KNOWLEDGE_SOURCES_DIR"] = f"{variables['KNOWLEDGE_BUNDLE_PATH']}/sources"
    # VALIDATOR_ENABLED: activation mirror of the `validator` group (the group's
    # own config_predicate decides the default — roles_membership by default).
    variables["VALIDATOR_ENABLED"] = _mirror("validator")

    active_set = _resolve_active_set(active_set, config, agent_meta_root)
    # WEB_PROJECT_ENABLED: the sanctioned raw allowlist (``ActiveSet.raw_roles``,
    # IC-17 addendum/D1) stays the condition (default render unchanged:
    # e2e-tester is active by default but not 'listed') and the ActiveSet
    # intersects it, so a gate-dropped e2e-tester never enables it.
    # DEVELOPER_TIERS_ENABLED: activation mirror of the `developer_tiers` group.
    # One flag for the whole junior/senior/principal tier set — the group keeps
    # them addressable as a unit instead of gating each tier separately.
    variables["DEVELOPER_TIERS_ENABLED"] = _mirror("developer_tiers")
    # EFFORT_ESTIMATOR_ENABLED: derived from the ActiveSet (IC-18 no. 18) --
    # orchestrator gates effort-estimator routes behind this flag to avoid dead routes
    variables["EFFORT_ESTIMATOR_ENABLED"] = "true" if active_set.has("effort-estimator") else "false"
    # WEB_PROJECT_ENABLED: auto-detect web-oriented projects from the roles list.
    # — derived purely from role activation (e2e-tester present), no separate
    #   config flag. Gates browser-verification and web-vitals blocks in the
    #   developer/senior-developer/performance-optimizer templates.
    variables["WEB_PROJECT_ENABLED"] = (
        "true" if active_set.raw_roles and "e2e-tester" in active_set.raw_roles
        and active_set.has("e2e-tester") else "false"
    )
    # AGENT_DELEGATION_TABLE: generate after SE_ENABLED and VALIDATOR_ENABLED are set
    variables["active_agents"] = get_active_agents_data(
        agent_meta_root, config, variables, warn_sink=unmapped, active_set=active_set
    )
    # The rendered table (`agents-table.md` loops `active_agents_table`) lists
    # keyword-addressable roles only: name_only roles are name-dispatchable
    # (they stay in the routing name_index/target_agents) but their rows only
    # add bytes to capped context files. `active_agents` keeps the full catalog
    # for the F15 audit contract and the compact roster.
    variables["active_agents_table"] = exclude_name_only(variables["active_agents"])

    # INTENT_ROUTING_TABLE is finalized after `effective` quality-pipelines are
    # resolved below (see QUALITY_PIPELINES_ENABLED block), so pipeline
    # signal_keywords can appear as rows alongside role intent_keywords.

    _tb = TemplateBuilder(agent_meta_root / "templates" / "context")
    _table_tpl = _tb.resolve_partials("{{> agents-table }}")
    # Conditionals must be resolved HERE (issue #540 B1): AGENT_DELEGATION_TABLE
    # is injected into agent templates where only strip_inactive_conditional_blocks
    # runs — its final cleanup deletes leftover {{#if}}/{{else}} markers verbatim,
    # which would concatenate both table variants instead of picking one.
    _table_rendered = _tb.resolve_conditionals(_tb.resolve_loops(_table_tpl, variables), variables)
    variables["AGENT_DELEGATION_TABLE"] = _table_rendered.strip()

    # PROJECT_SPECIFIC_AGENTS (#958, IC-6): project-local roles as their own
    # table. Empty string without project roles keeps the historic corpus
    # byte-identical (AC-1); the placeholder is shared by all providers.
    variables["PROJECT_SPECIFIC_AGENTS"] = _build_project_specific_agents(
        config, agent_meta_root, project_root)


# --- Artifact-location variables (Issue #1186, T6) ------------------------
#: Closed project-docs file-set mapping (key -> variable stem, framework
#: default). Iterating this map keeps the core 54-name set stable even when a
#: project overrides ``classes.project-docs.files``.
_ARTIFACT_FILE_KEYS: tuple[tuple[str, str, str], ...] = (
    ("architecture", "ARCHITECTURE", "docs/ARCHITECTURE.md"),
    ("codebase-overview", "CODEBASE_OVERVIEW", "docs/CODEBASE_OVERVIEW.md"),
    ("requirements", "REQUIREMENTS", "docs/REQUIREMENTS.md"),
    ("issue-labels", "ISSUE_LABELS", "docs/issue-labels.md"),
)

#: SE-global projections derived from ARTIFACT_SE_ROOT (D-7), not config fields.
_ARTIFACT_SE_PROJECTIONS: tuple[tuple[str, str], ...] = (
    ("SE_REVIEWS", "se-reviews"),
    ("SE_REPORTS", "se-reports"),
    ("SE_ADR", "se-adr"),
    ("SE_TRACEABILITY", "se-traceability"),
)


def _build_artifact_variables(
    variables: dict, config: dict, agent_meta_root: Path,
    project_root: Path | None = None,
) -> None:
    """Export the ``ARTIFACT_*`` names from the resolved matrix (Spec §3.4).

    The core #1186 set is 54 names; #1209 adds two template-gate flags per
    class (``_MODE_FILES`` / ``_MODE_INLINE``), derived from the resolved mode.

    Parameter contract:
        variables: mutated in place — receives 22 ``_DIR`` (13 non-SE + 9 SE
            cell classes), 4 derived SE projection ``_DIR``, ``ARTIFACT_SE_ROOT``,
            4 file-set ``_FILE``, 23 ``_MODE`` values and 46 derived ``_MODE_*``
            gate flags. ``SE_BASE_DIR`` is overwritten with the resolved SE root
            so the legacy alias and the matrix variable share exactly one source.
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for the preset file).
        project_root: consuming project's root; may be ``None`` because
            ``derive_builder_vars`` (placeholders.py:312-319) calls builders
            with no project root. The resolver is total on ``{}``.

    No provider branch: the matrix is resolved once and exported into the
    single provider-agnostic variable dict.
    """
    matrix = resolve_artifact_locations(config, agent_meta_root, project_root)
    classes = matrix.classes

    # 22 _DIR variables: every class except the file-set project-docs.
    for class_name, spec in CLASS_REGISTRY.items():
        if spec.form == "file-set":
            continue
        stem = class_name.upper().replace("-", "_")
        variables[f"ARTIFACT_{stem}_DIR"] = classes[class_name].path

    # SE root + four derived projections (D-7). The root is the se-requirements
    # class path — the same source resolve_se_projection uses — so SE_BASE_DIR
    # becomes an alias of it instead of a second se_output.base_dir read.
    variables["ARTIFACT_SE_ROOT"] = classes["se-requirements"].path
    for stem, projection in _ARTIFACT_SE_PROJECTIONS:
        variables[f"ARTIFACT_{stem}_DIR"] = resolve_se_projection(
            projection, matrix=matrix,
        )
    variables["SE_BASE_DIR"] = variables["ARTIFACT_SE_ROOT"]

    # Four file-set variables from project-docs.files with framework defaults,
    # so the core 54-name set stays stable under project overrides.
    resolved_files = classes["project-docs"].files
    for key, stem, default in _ARTIFACT_FILE_KEYS:
        variables[f"ARTIFACT_{stem}_FILE"] = resolved_files.get(key, default)

    # 23 _MODE variables, one per class. Scratch/state have no schema mode
    # field, so their resolver value stays the constant "files" (K-1).
    # #1209: derive the two template-gate flags from each resolved mode
    # (SPEC-artifact-mode-gating-2026-11-20 §3.1, Entscheidung 56). Absent
    # config resolves to "files", so the FILES flag stays "true" and today's
    # output is reproduced byte-identically (Issue-AC 1).
    for class_name in CLASS_REGISTRY:
        stem = class_name.upper().replace("-", "_")
        mode = classes[class_name].mode
        variables[f"ARTIFACT_{stem}_MODE"] = mode
        mode_files, mode_inline = artifact_mode_flags(mode)
        variables[f"ARTIFACT_{stem}_MODE_FILES"] = mode_files
        variables[f"ARTIFACT_{stem}_MODE_INLINE"] = mode_inline


def _artifact_deprecation_warnings(
    config: dict, agent_meta_root: Path, project_root: Path | None = None,
) -> list[Finding]:
    """Collect one-time deprecation warnings for legacy alias keys (Spec §3.6, T9).

    Once ``artifact-locations.enabled`` is true the matrix is the single source;
    the old keys are read as aliases. A legacy key that diverges from the
    resolved matrix (and the scratch migration alias, which is always
    deprecated) yields exactly one WARNING Finding per alias. With the master
    switch off the old keys stay the sole source and nothing is reported.

    Hard errors (scratch value divergence) belong to the T5 validator — this
    function never calls ``sys.exit`` and never mutates ``config``.
    """
    section = config.get("artifact-locations") or {}
    if not isinstance(section, dict):
        section = {}
    if section.get("enabled", True) is False:
        return []

    findings: list[Finding] = []

    def _warn(message: str) -> None:
        findings.append(Finding(
            severity=Severity.WARNING,
            check="artifact-locations.deprecated-alias",
            file=".meta-config/project.yaml",
            message=message,
        ))

    matrix = resolve_artifact_locations(config, agent_meta_root, project_root)
    matrix_classes = section.get("classes") or {}
    if not isinstance(matrix_classes, dict):
        matrix_classes = {}

    # 1. spec-plan-workflow.paths.{specs,plans,spikes} -> classes.*.path.
    spw = config.get("spec-plan-workflow") or {}
    spw_paths = (spw.get("paths") or {}) if isinstance(spw, dict) else {}
    if not isinstance(spw_paths, dict):
        spw_paths = {}
    for key in ("specs", "plans", "spikes"):
        alias = spw_paths.get(key)
        if alias is None:
            continue
        target_key = f"artifact-locations.classes.{key}.path"
        target = matrix.classes[key].path
        if alias != target:
            _warn(
                f"deprecated alias 'spec-plan-workflow.paths.{key}' ({alias}) "
                f"diverges from '{target_key}' ({target}); the matrix value wins"
            )

    # 2. se_output.base_dir -> classes.se-*.path (ARTIFACT_SE_ROOT / SE_BASE_DIR).
    se_output = config.get("se_output") or {}
    se_alias = se_output.get("base_dir") if isinstance(se_output, dict) else None
    if se_alias is not None:
        target_key = "artifact-locations.classes.se-*.path"
        target = matrix.classes["se-requirements"].path
        if se_alias != target:
            _warn(
                f"deprecated alias 'se_output.base_dir' ({se_alias}) diverges "
                f"from '{target_key}' ({target}); the matrix value wins"
            )

    # 3. repo_containment.tmp-sink.path -> classes.scratch.path (D1). The alias
    #    is always deprecated: one warning for the migration case (class
    #    absent) and one for the removal case (both present and equal).
    containment = config.get("repo_containment") or {}
    tmp_sink = (
        (containment.get("tmp-sink") or {}) if isinstance(containment, dict) else {}
    )
    if not isinstance(tmp_sink, dict):
        tmp_sink = {}
    alias_path = tmp_sink.get("path")
    if alias_path is not None:
        scratch_entry = matrix_classes.get("scratch") or {}
        class_path = (
            scratch_entry.get("path") if isinstance(scratch_entry, dict) else None
        )
        if class_path is not None:
            _warn(
                "deprecated alias 'repo_containment.tmp-sink.path' duplicates "
                "'artifact-locations.classes.scratch.path'; remove the deprecated "
                "alias key to keep one source"
            )
        else:
            _warn(
                "deprecated alias 'repo_containment.tmp-sink.path': migrate to "
                "'artifact-locations.classes.scratch.path' with "
                "'sync.py --migrate-artifact-aliases --write'"
            )

    # 4. progress.* / viz.event_log -> classes.state.subdirs.* / event-log.
    state_entry = matrix_classes.get("state") or {}
    if not isinstance(state_entry, dict):
        state_entry = {}
    state_subdirs = state_entry.get("subdirs") or {}
    if not isinstance(state_subdirs, dict):
        state_subdirs = {}
    progress = config.get("progress") or {}
    if not isinstance(progress, dict):
        progress = {}
    for config_key, target_key in (
        ("dir", "progress"),
        ("checkpoint-dir", "checkpoints"),
        ("handoffs-dir", "handoffs"),
    ):
        alias = progress.get(config_key)
        if alias is None or target_key not in state_subdirs:
            continue
        if alias != state_subdirs[target_key]:
            _warn(
                f"deprecated alias 'progress.{config_key}' ({alias}) diverges "
                f"from 'artifact-locations.classes.state.subdirs.{target_key}' "
                f"({state_subdirs[target_key]}); the matrix value wins"
            )
    viz = config.get("viz") or {}
    viz_alias = viz.get("event_log") if isinstance(viz, dict) else None
    state_log = state_entry.get("event-log")
    if viz_alias is not None and state_log is not None and viz_alias != state_log:
        _warn(
            f"deprecated alias 'viz.event_log' ({viz_alias}) diverges from "
            f"'artifact-locations.classes.state.event-log' ({state_log}); "
            "the matrix value wins"
        )

    return findings


def _build_dod_variables(variables: dict, config: dict, agent_meta_root: Path) -> dict:
    """Populate Definition-of-Done variables and return the resolved DoD dict.

    Parameter contract:
        variables: mutated in place — receives DOD_REQ_TRACEABILITY,
            DOD_TESTS_REQUIRED, DOD_CODEBASE_OVERVIEW, DOD_SECURITY_AUDIT,
            DOD_AI_SECURITY_REVIEW, DOD_PROMPT_GOVERNANCE,
            DOD_LIFECYCLE_OWNERSHIP, DOD_PRESET,
            DOD_SE_REQUIRED/OPTIONAL/RECOMMENDED/STRICT,
            DOD_REQ_BLOCK, DOD_TESTS_BLOCK and DOD_CHECKLIST_BLOCK, plus
            SPEC_PLAN_{SPECS,PLANS}_DIR (aliases of the already resolved
            ARTIFACT_* matrix values), SPEC_PLAN_WORKFLOW_ENABLED and
            SPEC_PLAN_APPROVAL_DELEGATED.
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for dod-presets.yaml).

    Precondition: `_build_artifact_variables()` has already run in this
    `build_variables()` call, so the SPEC_PLAN path aliases can copy the
    resolved matrix values.

    Returns:
        The resolved DoD dict (`resolve_dod(config, agent_meta_root)`) —
        reused by `_build_pipeline_variables()` for `build_pipeline_variables()`,
        so DoD-preset resolution happens exactly once per `build_variables()` call.
    """
    # DOD_*: resolve from dod-preset (base) + dod (overrides).
    # Precedence: dod (project override) > dod-preset > "full" (implicit default).
    dod_resolved = resolve_dod(config, agent_meta_root)

    # D1 (#1510): the SPEC_PLAN path names are pure aliases of the resolved
    # artifact-locations matrix -- never of the deprecated
    # `spec-plan-workflow.paths` block (the matrix value wins, see
    # _artifact_deprecation_warnings). _build_artifact_variables() has already
    # run (build_variables ordering), so both names share one source.
    variables["SPEC_PLAN_SPECS_DIR"] = variables["ARTIFACT_SPECS_DIR"]
    variables["SPEC_PLAN_PLANS_DIR"] = variables["ARTIFACT_PLANS_DIR"]
    sp_block = config.get("spec-plan-workflow") or {}
    variables["SPEC_PLAN_WORKFLOW_ENABLED"] = (
        "true" if resolve_spec_plan_bundle(
            config, agent_meta_root, dod=dod_resolved,
        )["template-conditional"] else "false"
    )
    variables["SPEC_PLAN_APPROVAL_DELEGATED"] = (
        "true" if resolve_approval_mode(sp_block) == "delegated" else "false"
    )

    # .get() defaults mirror resolve_dod()'s "full" fallback; standalone mode
    # deliberately renders these false (no DoD config there, #1158 K-13).
    variables["DOD_REQ_TRACEABILITY"] = "true" if dod_resolved.get("req-traceability", True) else "false"
    variables["DOD_TESTS_REQUIRED"]   = "true" if dod_resolved.get("tests-required", True) else "false"
    variables["DOD_CODEBASE_OVERVIEW"] = "true" if dod_resolved.get("codebase-overview", True) else "false"
    variables["DOD_SECURITY_AUDIT"]   = "true" if dod_resolved.get("security-audit", False) else "false"
    variables["DOD_AI_SECURITY_REVIEW"] = "true" if dod_resolved.get("ai-security-review", False) else "false"
    variables["DOD_PROMPT_GOVERNANCE"] = "true" if dod_resolved.get("prompt-governance", False) else "false"
    variables["DOD_LIFECYCLE_OWNERSHIP"] = "true" if dod_resolved.get("lifecycle-ownership", False) else "false"
    variables["DOD_PRESET"]           = resolve_dod_preset_name(config, agent_meta_root)
    # SE-Required mode: derive boolean flags from the se-required string field
    se_required = str(dod_resolved.get("se-required", "false")).lower()
    variables["DOD_SE_REQUIRED"]    = se_required  # "false" | "recommended" | "true"
    variables["DOD_SE_OPTIONAL"]    = "true" if se_required == "false" else "false"
    variables["DOD_SE_RECOMMENDED"] = "true" if se_required == "recommended" else "false"
    variables["DOD_SE_STRICT"]      = "true" if se_required == "true" else "false"
    # Pre-resolved block variables for Modern Mode templates (no {{#if}} needed).
    # Each block is either the real content or an empty string when the flag is off.
    _dod_req = dod_resolved.get("req-traceability", True)
    variables["DOD_REQ_BLOCK"] = (
        "REQ-ID aus `REQUIREMENTS.md` prüfen — kein Commit ohne REQ-ID." if _dod_req else ""
    )
    _dod_tests = dod_resolved.get("tests-required", True)
    variables["DOD_TESTS_BLOCK"] = (
        "Tests schreiben/aktualisieren — Pflicht vor Commit." if _dod_tests else ""
    )
    # PR templates (IC-04): checkbox list of the active DoD gates, built from
    # the same resolved dict (no second resolve) in preset order. Non-bool keys
    # (e.g. se-required) are skipped; the label is the key in Title Case.
    checklist_lines = [
        f"- [ ] {key.replace('-', ' ').title()}"
        for key, value in dod_resolved.items()
        if isinstance(value, bool) and value
    ]
    variables["DOD_CHECKLIST_BLOCK"] = "\n".join(checklist_lines)
    return dod_resolved


def _select_main_reflection_pair(pairs: list[dict]) -> dict | None:
    """Pick the reflection pair that drives the global ``MAX_ITERATIONS`` variable.

    Pinned to ``dev-review-loop`` (the developer workflow's main loop) so a newly
    added pair never silently becomes the main pair; falls back to the first pair
    when ``dev-review-loop`` is absent. Returns ``None`` for an empty list.
    """
    if not pairs:
        return None
    return next((pair for pair in pairs if pair.get("id") == "dev-review-loop"), pairs[0])


def _one_log_line(message: str) -> str:
    """Escape control characters: a config value must not forge or repaint log lines."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]", lambda m: repr(m[0])[1:-1], message)


_SAFE_LOG_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")


def _log_id_field(value: object, *, quoted: bool = False) -> str:
    """Log-safe id interpolation: valid ids stay verbatim, anything else via _shown."""
    if isinstance(value, str) and _SAFE_LOG_ID.fullmatch(value):
        return f"{value!r}" if quoted else value
    return _shown(value)


def _inactive_security_selection_warnings(effective: dict, routing_model) -> list[str]:
    """IC-12 fallback: an inactive security role named by a used selection warns.

    Only active pipelines count. The WARNING replaces the INFO fallback line for
    the affected role when a stage selects such a selection.
    """
    if routing_model is None:
        return []
    targets = set(getattr(routing_model, "targets", ()) or ())
    security = set(getattr(routing_model, "security_roles", ()) or ())
    selections = getattr(routing_model, "selections", None) or {}
    users: dict[str, list[str]] = {}
    for name in sorted(effective, key=str):
        pipeline = effective[name]
        if not isinstance(pipeline, dict) or not pipeline.get("enabled", True):
            continue
        stages = pipeline.get("stages")
        if not isinstance(stages, list):
            continue
        for stage in stages:
            if isinstance(stage, dict) and isinstance(stage.get("select"), str):
                users.setdefault(stage["select"], []).append(
                    f"quality-pipelines.{name}.stages.{stage.get('id', '?')}")
    warnings = []
    for selection in sorted(users):
        entry = selections.get(selection)
        if not isinstance(entry, dict) or not isinstance(entry.get("rules"), list):
            continue
        inactive: list[str] = []
        for rule in entry["rules"]:
            if not isinstance(rule, dict):
                continue
            for role in rule.get("roles") or ():
                if (isinstance(role, str) and role in security
                        and role not in targets and role not in inactive):
                    inactive.append(role)
        for role in sorted(inactive):
            warnings.append(
                f"routing.security-role-inactive: selection: "
                f"selections.{_log_id_field(selection)}: "
                f"security role {_log_id_field(role)} is not active; "
                f"selection {_log_id_field(selection, quoted=True)} is used by "
                f"{', '.join(_log_id_field(user) for user in sorted(set(users[selection])))} "
                f"and falls back to the stage role"
            )
    return warnings


def _build_pipeline_variables(
    variables: dict, unmapped: list[str], config: dict, agent_meta_root: Path, dod_resolved: dict,
    active_set: ActiveSet | None = None,
) -> dict:
    """Populate reflection-loop and quality-pipeline variables.

    Parameter contract:
        variables: mutated in place — receives REFLECTION_PAIRS_ENABLED,
            MAX_ITERATIONS, QUALITY_PIPELINES_ENABLED, the per-pipeline
            variables from `build_pipeline_variables()`, PIPELINE_MATCH_TABLE
            and default `PIPELINE_<NAME>_BLOCK`/`_ENABLED` fallbacks.
        unmapped: mutated in place — receives `"reflection-pairs (fallback):
            <error>"` / `"quality-pipelines: <error>"` entries on failure.
        config: the loaded project.yaml dict (read-only).
        agent_meta_root: agent-meta source root (for config/reflection-pairs.yaml
            and config/quality-pipelines.yaml).
        dod_resolved: the dict returned by `_build_dod_variables()` — reused
            here so `build_pipeline_variables()` sees the same resolved DoD
            preset without re-resolving it.
        active_set: the per-sync ActiveSet (IC-17); pipeline agent references are
            validated against ``ActiveSet.roles`` (IC-18 no. 12, IC-15 no. 18).
            None = resolved locally (standalone callers).

    Returns:
        The `effective` quality-pipelines dict (post-override, post-validation,
        post-se-focus-filter) — reused by the INTENT_ROUTING_TABLE builder that
        runs immediately after this function in `build_variables()`.
    """
    # REFLECTION_PAIRS_ENABLED: auto-detect from role-defaults.yaml + project overrides
    variables["REFLECTION_PAIRS_ENABLED"] = "false"
    variables["MAX_ITERATIONS"] = "3"
    _effective_pairs = []
    try:
        _refl_pairs = load_reflection_pairs(str(agent_meta_root / "config"))
        # IC-15 Nr. 17 / AC-51: overrides come from the CONSUMER config handed
        # to build_variables — not agent-meta's own tracked project.yaml, whose
        # MAX_ITERATIONS=5 leaked into projects without `reflection-pairs`.
        _refl_overrides = load_project_overrides(config)
        _effective_pairs = apply_project_overrides(_refl_pairs, _refl_overrides)
        if _effective_pairs:
            variables["REFLECTION_PAIRS_ENABLED"] = "true"
            _main_pair = _select_main_reflection_pair(_effective_pairs)
            variables["MAX_ITERATIONS"] = str(_main_pair.get("max_iterations", 3))
    except Exception:  # noqa: BLE001
        # Fallback: keep existing behavior (check role-defaults.yaml directly).
        # Canonical single-file loader (Issue #479), fail-soft: absent file,
        # malformed YAML or missing PyYAML all yield {} — mirroring the former
        # exists()+_YAML_AVAILABLE guards around the manual safe_load.
        try:
            roles_defaults_path = agent_meta_root / "config" / "role-defaults.yaml"
            roles_defaults = load_yaml_file(
                roles_defaults_path, on_error="default", default={},
            )
            if roles_defaults.get("reflection_pairs"):
                variables["REFLECTION_PAIRS_ENABLED"] = "true"
        except Exception as e:  # noqa: BLE001
            unmapped.append(f"reflection-pairs (fallback): {e}")
    # QUALITY_PIPELINES_ENABLED: auto-detect from role-defaults.yaml + project overrides
    variables["QUALITY_PIPELINES_ENABLED"] = "false"
    effective = {}
    pipelines: dict = {}
    try:
        pipelines = load_quality_pipelines(str(agent_meta_root))
        overrides = config.get("quality-pipelines", {})
        # Transition period: a badly named pipeline is rendered nowhere. Filtered
        # first, the code below expects string names.
        effective = {name: pl for name, pl in apply_overrides(
            pipelines, overrides, reflection_pairs=_effective_pairs).items()
            if is_valid_pipeline_name(name)}
        # Filter SE pipelines when se-focus is off
        se_focus = bool(config.get("se-focus", False))
        if not se_focus:
            effective = {k: v for k, v in effective.items()
                         if not k.startswith("se-")}
        # Validate pipeline agent references against the ActiveSet (IC-18 no. 12):
        # a gate-dropped role (e.g. senior-developer without junior-developer)
        # is not available, and stages whose dod_flag is inactive are not
        # validated (they are not rendered either).
        all_roles = list(build_role_map(agent_meta_root).keys())
        available_roles = set(
            _resolve_active_set(active_set, config, agent_meta_root).roles)
        # Same check as a save (IC-16), but only a warning during the grace period.
        # ``pipeline.invalid`` findings come from validate_pipelines(), which runs
        # below against the active roles and reports them itself. The double loop
        # source does not depend on roles and keeps the IC-16 message format.
        routing_model = variables.get(ROUTING_MODEL_KEY)
        findings = [
            finding for finding in check_pipeline_config(
                pipelines, overrides, known_roles=set(all_roles),
                reflection_pairs=_effective_pairs,
                selections=getattr(routing_model, "selections", None))
            if not finding.startswith("pipeline.invalid: ")
            or "both 'loop' and 'loop_ref'" in finding]
        # Selection errors abort the sync without a grace period (AC-39).
        fatal = [finding for finding in findings
                 if finding.startswith("pipeline.invalid-selection: ")]
        if fatal:
            raise SyncError("\n".join(fatal))
        unmapped.extend(
            _one_log_line(finding) + " (tolerated for now, will become an error)"
            for finding in findings)
        unmapped.extend(map(_one_log_line, pipeline_config_notices(pipelines, overrides)))
        roles_cfg_for_coupling = load_roles_config(agent_meta_root)
        pipeline_errors = validate_pipelines(
            effective, list(available_roles), roles_config=roles_cfg_for_coupling,
            known_roles=set(all_roles), reflection_pairs=_effective_pairs,
            active_dod=dod_resolved,
        )
        # #1692: a missing active-set role is reported once per dropped
        # pipeline as ``active-set.pipeline-dropped`` below (with the gate and
        # the way to enable it). Suppress validate_pipelines' per-stage
        # duplicates and its role summary so a minimal config does not emit
        # 20+ identical warnings for the same missing roles.
        pipeline_errors = [
            err for err in pipeline_errors
            if "not found in available roles" not in err
            and not str(err).startswith("Summary: ")
            and not any(finding.endswith(f": {err}") for finding in findings)
        ]
        for err in pipeline_errors:
            unmapped.append(_one_log_line(f"quality-pipelines: {err}"))
        # Drop structurally malformed pipelines (e.g. 'stages' left as a dict
        # by a stale per-stage override, see audit #402/#403) before they
        # reach rendering — validate_pipelines() already reported them above,
        # rendering them would only re-crash the functions it protects.
        effective = {
            name: pl for name, pl in effective.items()
            if isinstance(pl.get("stages", []), list)
        }
        # IC-18 no. 2 / ADR-10: drop pipelines whose required stage roles are not
        # in the ActiveSet (also narrows plan-driven allowed_agents) and warn --
        # the warning reaches the console and sync.log via the pre-warnings.
        _active = _resolve_active_set(active_set, config, agent_meta_root)
        effective, _drops = filter_pipelines_by_active_set(
            effective, _active, variables, active_dod=dod_resolved,
            reflection_pairs=_effective_pairs,
        )
        for _drop in _drops:
            unmapped.append(_one_log_line(format_pipeline_drop(_drop, _active, agent_meta_root)))
        if "security-auditor" in _active.roles:
            unmapped.extend(
                _one_log_line(warning)
                for warning in lost_security_selections(pipelines, effective, routing_model))
        else:
            unmapped.extend(
                _one_log_line(warning)
                for warning in _inactive_security_selection_warnings(effective, routing_model))
        if effective:
            variables["QUALITY_PIPELINES_ENABLED"] = "true"
        # Build variables for active pipelines; also set BLOCK="" for disabled
        # base pipelines so substitute() never warns about missing placeholders.
        active_vars = build_pipeline_variables(effective, dod_resolved, _effective_pairs)
        variables.update(active_vars)
        variables["PIPELINE_MATCH_TABLE"] = generate_pipeline_match_table(effective)
    except SyncError:
        # AC-11 fail-loud. This catch is deliberately broad across the whole
        # quality-pipelines block: *any* SyncError raised here is a fatal config
        # error and must abort the sync (rc != 0), never be downgraded to an
        # `unmapped` warning by the handler below. In practice that is the
        # AC-11 case — a *declared* provider with a missing/incomplete
        # `pipeline_notation` block, or an unreadable delegation-syntax.yaml.
        # Providers not declared in delegation-syntax.yaml are skipped before
        # reaching it (see pipelines.build_pipeline_variables); non-SyncError
        # failures still downgrade to warnings below.
        raise
    except Exception as e:  # noqa: BLE001
        unmapped.append(f"quality-pipelines: {e}")
        # A partially applied block must not claim pipelines are enabled:
        # reset the master flag so the empty defaults below stay consistent.
        variables["QUALITY_PIPELINES_ENABLED"] = "false"
        effective = {}
    # Always provide empty defaults for every known pipeline, also after a
    # downgraded failure: substitute() must never warn about a missing
    # PIPELINE_<NAME>_BLOCK/_ENABLED placeholder.
    for name in pipelines:
        var_name = pipeline_var_stem(name)
        variables.setdefault(f"PIPELINE_{var_name}_BLOCK", "")
        variables.setdefault(f"PIPELINE_{var_name}_ENABLED", "false")
    # Issue #1683: orchestrator.md references {{PIPELINE_DETAIL_BLOCKS}}
    # unconditionally. With no effective pipelines (minimal config, e.g. only
    # developer/tester roles) agent_sync skips inject_pipeline_blocks(), so the
    # marker used to survive to substitute() and leak/abort at 2.1.0. An empty
    # default keeps the render clean; the non-empty case is still replaced by
    # inject_pipeline_blocks() before substitution.
    variables.setdefault("PIPELINE_DETAIL_BLOCKS", "")
    return effective


def _load_block_snippet(path: Path) -> str:
    """Load a block snippet and apply the canonical inlining transform.

    Transform contract (SPEC §3.7, O-D): a leading YAML frontmatter block
    (``---`` … first ``\\n---``) is stripped, line endings are normalised to
    ``\\n`` and the result is reduced with ``strip("\\n")``. A missing file
    yields ``""`` (fail-soft, matching the existing snippet loaders).
    """
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            text = text[end + 4:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.strip("\n")


# snippets/agents/<name>.md -> <STEM>_BLOCK variable. Single source for the sync
# pipeline (below), standalone.py and resolve_block_snippets().
AGENT_BLOCK_SNIPPETS: tuple[tuple[str, str], ...] = (
    ("output-guard", "OUTPUT_GUARD"),
    ("background-process-guard", "BACKGROUND_PROCESS_GUARD"),
    ("parse-input", "PARSE_INPUT"),
    ("escalate-card", "ESCALATE_CARD"),
    ("closing-summary", "CLOSING_SUMMARY"),
    ("report-shape", "REPORT_SHAPE"),
    ("user-proxy", "USER_PROXY"),
    ("worker-role", "WORKER_ROLE"),
    # Wording variants that are verbatim shared across roles but differ from the
    # canonical blocks above (byte-identical render is the AC-01 constraint, so
    # they cannot be normalised onto the canonical text). See
    # tests/test_template_line_duplication.py.
    ("user-proxy-caller", "USER_PROXY_CALLER"),
    ("worker-role-router", "WORKER_ROLE_ROUTER"),
    ("worker-role-bullet", "WORKER_ROLE_BULLET"),
)


def _build_snippet_variables(variables: dict, agent_meta_root: Path) -> None:
    """Populate variable blocks loaded from snippets/ files.

    Parameter contract:
        variables: mutated in place — receives SE_MODE_BLOCK, A2A_PROTOCOL_BLOCK,
            CHECKPOINTING_BLOCK, QUALITY_PIPELINES_BLOCK, STATUS_TABLE_BLOCK (all
            from snippets/orchestrator/), BROWSER_VERIFICATION_BLOCK and
            LANGUAGE_BEST_PRACTICES_BLOCK (from snippets/developer/, with
            `{{LANGUAGE}}` pre-resolved against `variables["LANGUAGE"]`),
            PROMPT_INJECTION_DEFENSE_BLOCK (from snippets/security/) and the
            block-inlining variables OUTPUT_GUARD_BLOCK,
            BACKGROUND_PROCESS_GUARD_BLOCK, PARSE_INPUT_BLOCK,
            ESCALATE_CARD_BLOCK, CLOSING_SUMMARY_BLOCK, REPORT_SHAPE_BLOCK,
            USER_PROXY_BLOCK, WORKER_ROLE_BLOCK, USER_PROXY_CALLER_BLOCK,
            WORKER_ROLE_ROUTER_BLOCK and WORKER_ROLE_BULLET_BLOCK (from
            snippets/agents/, run through
            `_load_block_snippet`).
        agent_meta_root: agent-meta source root (snippet file location).
    """

    _snippets_dir = agent_meta_root / "snippets" / "orchestrator"
    for _snippet_name, _var_stem in (
        ("se-mode", "SE_MODE"),
        ("a2a-protocol", "A2A_PROTOCOL"),
        ("checkpointing", "CHECKPOINTING"),
        ("quality-pipelines", "QUALITY_PIPELINES"),
        ("status-table", "STATUS_TABLE"),
    ):
        _snippet_path = _snippets_dir / f"{_snippet_name}.md"
        _var_name = f"{_var_stem}_BLOCK"
        variables[_var_name] = _snippet_path.read_text(encoding="utf-8") if _snippet_path.exists() else ""

    # Developer-tier shared blocks (senior/principal-developer.md): these were
    # byte-identical duplicated text across both files until this was added --
    # a shared snippet is the actual fix, not just a note to keep them in sync
    # by hand. Same loading pattern as the orchestrator blocks above, with one
    # difference: unlike the orchestrator snippets (which only use {{#if}}
    # conditionals, resolved by a later whole-document pass), language-best-
    # practices.md also references the plain {{LANGUAGE}} placeholder.
    # substitute() runs once over the parent template and does not re-scan
    # text it just inserted, so a {{VAR}} left inside a loaded block leaks
    # through unresolved into the final output -- pre-resolve it here against
    # the variables already built above, the same way A2A_HANDOFF_BLOCK
    # inlines A2A_T_SIZE_LIMIT. Deliberately NOT extending this to
    # {{SNIPPETS_DIR}}/{{DEVELOPER_SNIPPETS_PATH}}: those are per-provider
    # values injected later in sync_agents_for_provider, not available here
    # at all (confirmed: absent from this function's own `variables`) -- a
    # sentence using them has to stay inline in each template, not in a
    # shared block resolved at this stage.
    _dev_snippets_dir = agent_meta_root / "snippets" / "developer"
    for _snippet_name, _var_stem in (
        ("browser-verification", "BROWSER_VERIFICATION"),
        ("language-best-practices", "LANGUAGE_BEST_PRACTICES"),
    ):
        _snippet_path = _dev_snippets_dir / f"{_snippet_name}.md"
        _snippet_text = _snippet_path.read_text(encoding="utf-8") if _snippet_path.exists() else ""
        _snippet_text = _snippet_text.replace("{{LANGUAGE}}", str(variables.get("LANGUAGE", "")))
        variables[f"{_var_stem}_BLOCK"] = _snippet_text

    # PROMPT_INJECTION_DEFENSE_BLOCK (issue #562): single canonical instruction,
    # injected into every role that either fetches external content itself
    # (WebFetch/WebSearch in the tools frontmatter) or consumes third-party
    # content by persona (e.g. knowledge-ingestor reading knowledge/sources/,
    # feedback reading existing issues). Same load-from-snippet-file pattern as
    # the developer-tier blocks above; unlike those, this text is static and
    # needs no per-project substitution before being embedded.
    _security_snippets_dir = agent_meta_root / "snippets" / "security"
    _pid_path = _security_snippets_dir / "prompt-injection-defense.md"
    variables["PROMPT_INJECTION_DEFENSE_BLOCK"] = (
        _pid_path.read_text(encoding="utf-8").rstrip("\n") if _pid_path.exists() else ""
    )

    # Block-inlining variables (spec §3.7). `_load_block_snippet` strips the
    # frontmatter, normalizes line endings and strip("\n")-trims the result, so
    # the stored value carries no leading indentation. `substitute()` re-indents
    # a multi-line value to the indentation of the placeholder's line, so a
    # reference nested in a YAML literal `content: |` patch block keeps that
    # indentation on every line instead of falling back to column 0.
    _block_snippets_dir = agent_meta_root / "snippets" / "agents"
    # ANTI_RECURSION_BLOCK (DE, datengetrieben, Task 1.14) vs WORKER_ROLE_BLOCK
    # (EN, statisch): bewusst getrennt (AC-72 byte-identisch).
    for _snippet_name, _var_stem in AGENT_BLOCK_SNIPPETS:
        variables[f"{_var_stem}_BLOCK"] = _load_block_snippet(
            _block_snippets_dir / f"{_snippet_name}.md"
        )


def _build_family_variables(
    variables: dict, config: dict, project_root: Path | None,
) -> list[str]:
    """Populate FAMILY_<STEM>_BLOCK and FAMILY_SOURCE from family snippets (IC-5).

    Parameter contract:
        variables: mutated in place — receives ``FAMILY_<STEM>_BLOCK`` for
            every ``<canon>/snippets/<name>.md`` with
            ``<STEM> = re.sub(r"[^A-Za-z0-9]+", "_", stem).upper()`` and the
            value ``render_family_snippet_block(raw_body, provenance)``, plus
            ``FAMILY_SOURCE`` = provenance. Only set with a ``family:`` key
            and the ``snippets`` class enabled.
        config: the loaded project.yaml dict (read-only; reads ``family``).
        project_root: the consuming project's root, or None.

    Returns the resolver's warnings as an ``unmapped``-compatible list (raw
    messages, no display prefix). Absent ``family:`` key, disabled
    ``snippets`` class or ``project_root=None``: no variables and no
    filesystem/git access (invariant 1, byte-identical output). The dynamic
    namespace deliberately does not extend ``AGENT_BLOCK_SNIPPETS`` or
    ``_build_snippet_variables``. A :class:`FamilyError` is re-raised as
    :class:`SyncError` (fail-closed, clean rc 1 instead of a traceback).
    """
    if project_root is None or not isinstance(config, dict):
        return []
    from .family import (
        FAMILY_CANON_SNIPPETS_DIR,
        FamilyError,
        parse_family_declaration,
        render_family_snippet_block,
        resolve_family_sources,
    )

    declaration = parse_family_declaration(config)
    if declaration is None or FAMILY_CANON_SNIPPETS_DIR not in declaration.classes:
        return []

    family_log = SyncLog()
    try:
        sources = resolve_family_sources(config, project_root, family_log)
    except FamilyError as exc:
        raise SyncError(str(exc)) from exc
    for source in sources:
        for path in source.snippets:
            stem = re.sub(r"[^A-Za-z0-9]+", "_", path.stem).upper()
            variables[f"FAMILY_{stem}_BLOCK"] = render_family_snippet_block(
                path.read_text(encoding="utf-8"), source.provenance,
            )
        variables["FAMILY_SOURCE"] = source.provenance
    # SyncLog.warn stores display lines ("[WARN]   <message>"); the unmapped
    # contract carries the raw message so callers can log.warn() it again.
    return [warning.removeprefix("[WARN]   ") for warning in family_log.warnings]


def _build_convention_variables(
    variables: dict, config: dict, agent_meta_root: Path,
    active_set: ActiveSet | None = None,
) -> None:
    """Populate release/issue convention-block variables.

    Parameter contract:
        variables: mutated in place — receives ISSUE_LANGUAGE (always set,
            see below) plus whichever RELEASE_VERSIONING_BLOCK/
            RELEASE_CHANGELOG_BLOCK/RELEASE_CUTOFF_BLOCK/GIT_ISSUE_NAMING_BLOCK-
            style keys `render_convention_block()` returns for the "release"/"issues"
            domains. A role-inactive domain sets NO block variable at all
            (not even an empty string) — its template is not generated
            anyway (Konzept Abschnitt C).
        config: the loaded project.yaml dict (read-only; reads `roles`).
        agent_meta_root: agent-meta source root (for conventions-presets.yaml).

    Convention blocks (RELEASE_VERSIONING_BLOCK, RELEASE_CHANGELOG_BLOCK,
    GIT_ISSUE_NAMING_BLOCK): rendered from config/conventions-presets.yaml the
    same way the developer snippets become {{VARIABLE}}s. build_variables() has
    no SyncLog param, so a local one is used for the log.skip()/log.warning()
    calls here (log.warning still prints to stderr, so a malformed preset is
    visible). The same local log emits one warning when a project override
    still declares a legacy `conventions.issues.labels.namespace` containing
    `": "` — that value is ignored (issue-conventions owns label names, #1201).

    ISSUE_LANGUAGE (issue #579): the "issues" domain's `language` field, read
    unconditionally (not role-gated like the block variables above) — see the
    inline comment at its assignment for why.
    """
    _conv_log = SyncLog()
    # Semantics change (IC-18 no. 18): `applies_to_roles` gating used the raw
    # allowlist (None = all roles without `roles:`); it now uses the ActiveSet.
    _active_roles = set(_resolve_active_set(active_set, config, agent_meta_root).roles)
    try:
        _resolved_conventions = resolve_conventions(config, agent_meta_root)
    except ValueError as _conv_exc:
        _conv_log.warning(f"conventions: {_conv_exc} — Konventions-Injektion übersprungen")
        _resolved_conventions = {}

    # Legacy project override warning (#1201, IC-1201-3): projects may still
    # declare `conventions.issues.labels.namespace` with a `": "` separator, a
    # shape the framework no longer renders (label names come from the
    # platform-projected issue-conventions taxonomy). The override is ignored
    # silently by the renderer, so surface it once per build_variables() call
    # via the local SyncLog — read-only: no raise, no mutation of `variables`.
    _issues_spec = _resolved_conventions.get("issues")
    _labels = _issues_spec.get("labels") if isinstance(_issues_spec, dict) else None
    _namespace = ((_labels.get("namespace") if isinstance(_labels, dict) else "") or "")
    if isinstance(_namespace, str) and ": " in _namespace:
        _conv_log.warning(
            f"conventions.issues.labels.namespace='{_namespace}': legacy label "
            "namespace is ignored — label names come from issue-conventions (#1201)"
        )

    # ISSUE_LANGUAGE (issue #579): language for GitHub issues the `feedback`
    # agent creates for THIS project (meta-feedback stays hardcoded English —
    # external community docs, out of scope). The taxonomy resolver keeps the
    # pre-taxonomy semantics as its fallback chain: project
    # `issue-conventions.defaults.language` > `conventions.issues.language` >
    # "english" (unchanged behavior; see resolve_issue_conventions docstring).
    # Always computed — consumed by feedback.md, not gated to the 'git' role.
    #
    # The six issue-taxonomy variables are ALWAYS set (T9): in disabled mode to
    # neutral empty values (#1211) so check_placeholders never sees an unknown
    # variable. The resolved model travels to agent_sync through the hidden
    # `_ISSUE_CONVENTIONS_RESOLVED` key (leading underscore: filtered from the
    # builder-known-set check, same precedent as `_AUTO_COMMIT_RESOLVED`).
    from .issue_conventions import render_issue_variables, resolve_issue_conventions

    _resolved_issue = resolve_issue_conventions(config, agent_meta_root)
    variables["ISSUE_LANGUAGE"] = _resolved_issue.language or "english"
    variables.update(render_issue_variables(_resolved_issue))
    variables["_ISSUE_CONVENTIONS_RESOLVED"] = _resolved_issue

    for _domain in RENDERED_CONVENTIONS_DOMAINS:
        _domain_spec = _resolved_conventions.get(_domain)
        if not isinstance(_domain_spec, dict):
            continue
        _blocks = render_convention_block(
            _domain, _domain_spec, _active_roles, _conv_log,
            req_traceability=variables.get("DOD_REQ_TRACEABILITY") == "true",
        )
        if _blocks:
            variables.update(_blocks)

    from .release_checklist import build_release_checklist_variables

    variables.update(build_release_checklist_variables(config))


def _build_pr_template_variables(variables: dict, config: dict) -> None:
    """Populate the PR-template variables from the ``pr-templates`` section (IC-04).

    Parameter contract:
        variables: mutated in place — receives ``PR_TEMPLATE_NAME`` (always
            set; the renderer overrides it per template) and ``PR_VARS.<key>``
            for every key in ``config["pr-templates"]["variables"]`` with a
            scalar value (strings verbatim, other scalars via ``str(...)``;
            dict/list/None entries are skipped).
        config: the loaded project.yaml dict (read-only).
    """
    variables["PR_TEMPLATE_NAME"] = ""
    section = config.get("pr-templates")
    if not isinstance(section, dict):
        section = {}
    raw_vars = section.get("variables")
    if not isinstance(raw_vars, dict):
        raw_vars = {}
    for key, value in raw_vars.items():
        if value is None or isinstance(value, (dict, list)):
            continue
        variables[f"PR_VARS.{key}"] = value if isinstance(value, str) else str(value)

def build_variables(
    config: dict, agent_meta_root: Path, project_root: Path | None = None,
    active_set: ActiveSet | None = None,
) -> tuple[dict, list[str]]:
    """Returns (variables_dict, pre_warnings).

    ``active_set`` is the per-sync ActiveSet (computed here when omitted).

    project_root is the consuming project's root (where .meta-config/ lives).
    It differs from agent_meta_root whenever agent-meta is embedded as a
    submodule (project_root/.agent-meta) rather than self-hosting (they're
    the same directory, as in the agent-meta repo's own project.yaml).
    Templates need this distinction — a hardcoded ".agent-meta/scripts/..."
    prefix is only correct in the embedded case; see AGENT_META_REL_PATH.

    Pure orchestration (Issue #566): each variable group is built by its own
    `_build_*_variables()` sub-function (see their docstrings for the exact
    parameter/mutation contract and any inter-group ordering constraints).
    """
    # T9: deprecation warnings are Sync-Warnungen — emitted only when a caller
    # supplies the sync ActiveSet. Static variable derivation (derive_builder_vars)
    # and snapshot tests call build_variables without one and stay silent.
    emit_deprecation_warnings = active_set is not None
    # IC-17/IC-18: one ActiveSet per build; the sync pipeline passes its own.
    active_set = _resolve_active_set(active_set, config, agent_meta_root, project_root)
    # One routing model per build; findings abort before anything is written.
    routing_model = resolve_routing_model(
        agent_meta_root, project_root or agent_meta_root, config, active_set)
    if routing_model.violations:
        raise SyncError("\n".join(routing_model.violations))
    from .routing_selection import developer_variables
    variables: dict = {ROUTING_MODEL_KEY: routing_model, **developer_variables(routing_model)}
    unmapped = _build_core_variables(
        variables, config, agent_meta_root, project_root, active_set=active_set)
    unmapped.extend(routing_model.warnings)
    # IC-17/IC-18: ACTIVE_ROLES and ROLE_<ROLE>_ACTIVE come from the ActiveSet.
    variables.update(active_set_variables(active_set))
    _build_merge_policy_variables(variables, config, agent_meta_root)
    _build_provider_variables(
        variables, config, agent_meta_root, warn_sink=unmapped, active_set=active_set)
    _build_orch_variables(
        variables, unmapped, config, agent_meta_root,
        active_set=active_set, project_root=project_root, model=routing_model,
    )
    _build_subagent_permission_variables(variables, config)
    _build_platform_variables(
        variables, unmapped, config, agent_meta_root, active_set,
        project_root=project_root)
    _build_artifact_variables(variables, config, agent_meta_root, project_root)
    # D1 (T9): the runtime scratch alias has exactly one source — the resolved
    # matrix. Must run after the artifact builder so both names share one result.
    variables["TMP_SINK_PATH"] = variables["ARTIFACT_SCRATCH_DIR"]
    if emit_deprecation_warnings:
        for finding in _artifact_deprecation_warnings(
            config, agent_meta_root, project_root,
        ):
            unmapped.append(f"{finding.check}: {finding.message}")
    dod_resolved = _build_dod_variables(variables, config, agent_meta_root)
    _build_pr_template_variables(variables, config)
    # #1180: generated docs may point at docs/REQUIREMENTS.md only if it exists.
    variables["REQUIREMENTS_DOC_REF"] = (
        " (`docs/REQUIREMENTS.md`)"
        if ((project_root or agent_meta_root) / "docs" / "REQUIREMENTS.md").is_file() else ""
    )
    effective = _build_pipeline_variables(
        variables, unmapped, config, agent_meta_root, dod_resolved, active_set)
    # IC-18 no. 12: the one `effective` pipelines dict; the agent renderer
    # (agent_sync._apply_content_pipeline) consumes it instead of re-deriving.
    variables[PIPELINES_EFFECTIVE_KEY] = effective
    # INTENT_ROUTING_TABLE: role rows plus pipeline signal_keywords rows,
    # using the same `effective` quality-pipelines dict resolved above.
    variables["INTENT_ROUTING_TABLE"] = get_intent_routing_table(
        agent_meta_root, config, variables, pipelines=effective, warn_sink=unmapped,
        active_set=active_set,
    )
    # INTENT_ROUTING_TOOLS (issue #264): the structured route_intent tool
    # definition, rendered once per provider via its handoff_format
    # capability key (config/provider-capabilities.yaml). Two-phase by
    # design: build_variables is provider-agnostic (one shared dict), so the
    # provider-mapped prerender is stored under _INTENT_ROUTING_TOOL_DEFS and
    # resolved to the actual placeholder value in
    # agent_sync._build_provider_vars — the only place where the provider
    # name being synced is known. Providers without a handoff_format render
    # "" (fail-soft, same semantics as the PAL missing-definition handling).
    # Active providers only: resolve_providers applies the project's
    # ai-providers list and deactivation filter, matching the per-provider
    # sync loop's provider set.
    routing_info: list[str] = []
    routing_providers = resolve_providers(config, load_providers_config(agent_meta_root))
    variables["_INTENT_ROUTING_TOOL_DEFS"] = build_routing_tool_definitions_for_providers(
        agent_meta_root,
        config,
        variables,
        providers=routing_providers,
        pipelines=effective,
        warn_sink=unmapped,
        info_sink=routing_info,
        active_set=active_set,
        model=routing_model,
    )
    # IC-10/AC-28: report an exceeded routing line budget per provider that
    # renders the compact line block. JSON has no lines to measure; nothing is
    # truncated. Duplicate messages collapse into one warning.
    from .delegation_syntax import DelegationSyntaxEngine
    from .intent_routing import resolve_routing_format, routing_budget_warning
    _routing_engine = DelegationSyntaxEngine()
    budget_warnings: set[str] = set()
    for _provider in routing_providers:
        if resolve_routing_format(
            config, _provider,
            route_intent_tool=_routing_engine.has_route_intent_tool(_provider),
        ) != "compact":
            continue
        _warning = routing_budget_warning(
            variables["_INTENT_ROUTING_TOOL_DEFS"].get(_provider, ""))
        if _warning:
            budget_warnings.add(_warning)
    unmapped.extend(sorted(budget_warnings))
    # PR 4.1: the routing model rules are the single source for the lazy detail
    # file (rendered per provider in sync_pipeline). Same resolver call, same
    # activation/language filtering as the inline block — no second source.
    from .agents import build_routing_tool_definition
    variables["_ROUTING_MODEL_RULES"] = build_routing_tool_definition(
        agent_meta_root,
        config,
        variables,
        pipelines=effective,
        warn_sink=unmapped,
        info_sink=routing_info,
        active_set=active_set,
        model=routing_model,
    )["routing"]["rules"]
    # IC-29: INFO lines (e.g. routing.examples-language-fallback) collected during
    # the build; drained into sync.log by _sync_stage_context_checks (no render effect).
    variables["_ROUTING_INFO"] = routing_info

    # IC-02/IC-03 (AC-30): per-provider context-profile values, resolved once
    # and merged into each provider's variable set in
    # agent_sync._build_provider_vars (the only place the synced provider name
    # is known). The INFO summary lines (AC-29) ride the _ROUTING_INFO-style
    # drain.
    _profile_providers = resolve_providers(
        config, load_providers_config(agent_meta_root))
    try:
        variables["_PROVIDER_CONTEXT_PROFILE_VARS"] = {
            provider: context_profile_provider_variables(config, provider)
            for provider in _profile_providers
        }
        variables["_CONTEXT_PROFILE_INFO"] = context_profile_log_lines(
            config, _profile_providers)
    except ValueError as exc:
        # IC-01: out-of-enum provider-overrides.<P>.context-profile values for
        # active providers abort as SyncError (clean rc 1, no traceback).
        raise SyncError(f"context-profile.invalid: {exc}") from exc

    # IC-09 / C2 (SPEC-CONTEXT-PROFILES-2026-10-11): the per-provider
    # ``roster_in_harness`` capability drives the compact agent-table gate. It
    # travels through the SAME provider-variable seam as the context-profile
    # values (merged in agent_sync._build_provider_vars) so context_profile.py
    # stays pure data and no render path branches on a provider name.
    _roster_caps = load_provider_capabilities(agent_meta_root)
    variables["_PROVIDER_ROSTER_VARS"] = {
        provider: {
            "ROSTER_IN_HARNESS": (
                "true"
                if (_roster_caps.get(provider) or {}).get("roster_in_harness") is True
                else "false"
            )
        }
        for provider in _profile_providers
    }

    _build_snippet_variables(variables, agent_meta_root)
    unmapped.extend(_build_family_variables(variables, config, project_root))
    _build_convention_variables(variables, config, agent_meta_root, active_set)
    # Test-environment block + gate flag (SPEC-TEST-ENVIRONMENTS-2026-10-31).
    # project_root is needed for the project-layer platform URL fallback.
    variables.update(build_test_environment_variables(config, project_root))
    apply_platform_variable_cascade(variables, config, config.get("platforms", []), agent_meta_root)

    # #1187: resolve the project-wide injection scope once (provider-agnostic).
    # Warnings are collected into `unmapped` and emitted once per run by the
    # pre-warning drain in cli_commands.py.
    variables["_PROJECT_CONTEXT_SCOPE"] = resolve_project_context_scope(
        config, agent_meta_root,
        communication_language=variables.get("COMMUNICATION_LANGUAGE"),
        warn_sink=unmapped,
    )
    variables["PROJECT_CONTEXT_MODE"] = variables["_PROJECT_CONTEXT_SCOPE"]["mode"]

    return variables, unmapped
