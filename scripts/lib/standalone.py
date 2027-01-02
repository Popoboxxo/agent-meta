"""Render 1-generic agent templates as self-contained standalone personas.

Produces plain-English, fully-resolved copies of every generic agent
template under ``standalone/agents/`` — no ``{{PLACEHOLDER}}`` left over,
no Python/sync.py required to use them. Intended to be pasted directly as
a system prompt / custom instructions into any chat AI.

This is deliberately NOT the same pipeline as ``sync_agents_for_provider()``
in ``agents.py``: that pipeline assumes a real ``project.yaml`` (providers,
active roles, DoD config, composition). Standalone rendering has no such
config to draw on, so it substitutes a small, hand-picked set of English
fallback values instead — instructions to the LLM ("ask the user...")
rather than invented facts.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from .artifact_locations import artifact_mode_flags
from .config import (
    AGENT_BLOCK_SNIPPETS,
    _load_block_snippet,
    _orch_mode_flags,
    _resolve_agent_meta_date,
    _resolve_orch_mode,
    build_variables,
    read_version,
    strip_inactive_conditional_blocks,
    substitute,
)
from .conventions import render_convention_block, resolve_conventions
from .discovery import iter_role_templates, role_path
from .frontmatter import (
    _YAML_AVAILABLE,
    _parse_frontmatter_yaml,
    is_deprecated_template,
)
from .io import write_atomic
from .log import SyncLog
from .pipelines import load_quality_pipelines, pipeline_var_stem
from .roles import load_roles_config

REPO_URL = "https://github.com/Popoboxxo/agent-meta"


def discover_standalone_roles(agent_meta_root: Path) -> tuple[str, ...]:
    """Every 1-generic role eligible for standalone rendering — by default, all
    of them. Mirrors the same skip rules as the main sync pipeline (see
    ``agents.py::resolve_agent_overrides``): files starting with ``_`` are
    reserved resources/templates, not roles; templates marked
    ``deprecated: true`` are excluded.

    Discovery delegates to :func:`scripts.lib.discovery.iter_role_templates`
    (#820, IC-6): flat templates and role templates one domain folder deep are
    both roles. The returned role ids stay bare stems — a domain is an
    addressing detail, never part of the rendered file name (D8).
    """
    return tuple(
        template.role
        for template in iter_role_templates(agent_meta_root)
        if not is_deprecated_template(template.path.read_text(encoding="utf-8"))
    )

# Identity/config placeholders that need real project.yaml data to resolve
# meaningfully. Fallback values read as instructions to the LLM, not
# invented facts about a project that doesn't exist for this render.
_DEV_COMMANDS_FALLBACK = "(not provided — ask the user how to build/run/test this project)"
_TEST_COMMAND_FALLBACK = "(not provided — ask the user how to run tests)"
_IDENTITY_FALLBACKS: dict[str, str] = {
    "PROJECT_NAME": "your project",
    "PROJECT_SHORT": "your project",
    "PREFIX": "proj",
    "PROJECT_DESCRIPTION": "(not provided — ask the user for a short project description if you need it)",
    "PROJECT_CONTEXT": "(not provided — ask the user for a short project description if you need it)",
    "PROJECT_GOAL": "(not provided — ask the user what they're trying to achieve)",
    "PROJECT_LANGUAGES": "(not provided — ask the user, or infer from the code you're shown)",
    "ARCHITECTURE": "(not provided — ask the user, or infer from the code you're shown)",
    "CODE_CONVENTIONS": "(not provided — follow the conventions already visible in the code you're shown)",
    "DEV_COMMANDS": _DEV_COMMANDS_FALLBACK,
    "BUILD_COMMANDS": _DEV_COMMANDS_FALLBACK,
    "TEST_COMMAND": _TEST_COMMAND_FALLBACK,
    "TEST_COMMANDS": _TEST_COMMAND_FALLBACK,
    "REQ_CATEGORIES": "(not provided — ask the user how they categorize requirements, or propose your own)",
    "CODE_LANGUAGE": "ask the user, default to English if unspecified",
    "LANGUAGE": "the project's primary language",
    "COMMUNICATION_LANGUAGE": "the language the user writes in",
    "DOCS_LANGUAGE": "the language the user writes in, default to English if unspecified",
    "INTERNAL_DOCS_LANGUAGE": "the language the user writes in, default to English if unspecified",
    "EXTRA_DONTS": "",
    "README_BADGES": "version, stack, license",
    "README_SECTIONS": "description, badges, setup, structure",
}

# Provider/config-scoped values that only the sync pipeline normally fills.
# Standalone has no provider or project config, so these neutral defaults keep
# the shared standard variable set resolvable without inventing project facts
# (issue #1683: render_standalone_agent must not emit "Variable ... not in
# config" notices for standard variables).
_STANDALONE_CONTEXT_FALLBACKS: dict[str, str] = {
    "CONTEXT_FILE": "AGENTS.md",
    "EXTENSION_DIR": "extensions",
    "SKILLS_DIR": "skills",
    "SNIPPETS_DIR": "snippets",
    "DOCKER_STACKS_OVERVIEW": "(not provided — ask the user for their Docker stack)",
    "PIPELINE_DETAILS_DIR": "pipeline-details",
    "PIPELINE_DETAIL_BLOCKS": "",
    "INTENT_ROUTING_TOOLS": "",
    "ROUTING_DETAILS_PATH": "routing-details.md",
    "SELECTIONS_PATH": "pipeline-details/_selections.md",
    "SELECTIONS_ENABLED": "false",
    "RATING_PATH": "pipeline-details/_rating.md",
    "DEVELOPER_MATRIX": (
        "no developer tier manifest is available in standalone mode; keep changes small "
        "and clearly bounded and escalate anything beyond that"
    ),
    "COMPLEXITY_DEFAULT": "stay with the current role",
    "COMPLEXITY_FLOOR": "escalate to the strongest role available",
    "COMPLEXITY_SHORT": (
        "In standalone mode there is no project manifest or complexity scale; keep "
        "changes small and clearly bounded and escalate anything beyond that"
    ),
    "STRONGER_CRITERIA": (
        "- In standalone mode no complexity scale is available; treat any change beyond "
        "a small, clearly bounded scope as exceeding the limit "
        "(metric `scope-exceeded`)."
    ),
    "SUBAGENT_SHELL_ENABLED": "false",
    "GIT_SENTINEL_SCOPE_BLOCK": "",
    "GIT_SENTINEL_BASH_RULE": (
        "always prefixed with `#agent-meta:agent=git` as the first line "
        "(see workflow step 0)"
    ),
}

# Project/framework-derived values from the empty-config build_variables()
# baseline (issue #1683 review finding m2). The baseline supplies the full key
# set so substitute() emits no "Variable ... not in config" warnings, but its
# values describe a concrete agent-meta project (GitHub/main, Popoboxxo repo,
# active-role roster, concurrency/depth defaults, issue-label taxonomy,
# knowledge bundle). A standalone persona is project-agnostic, so overlay
# honest neutral values here instead of leaking those defaults.
_NEUTRAL_PROJECT_FALLBACKS: dict[str, str] = {
    "GIT_PLATFORM": (
        "(not provided — ask the user which git hosting platform this project uses)"
    ),
    "GIT_MAIN_BRANCH": "<main-branch>",
    "AGENT_META_REPO": "<agent-meta-repo>",
    "AGENT_DELEGATION_TABLE": "_(no agent roster in standalone mode)_",
    "ACTIVE_ROLES": "_(no agent roster in standalone mode)_",
    "PLATFORM": "(not provided — ask the user which platform this project targets)",
    "MAX_PARALLEL_AGENTS": "(not specified — ask the user)",
    # D11 spawn limits: standalone has no project config, so the rendered
    # spawn-limit block gets the same neutral ask-the-user fallback as
    # MAX_PARALLEL_AGENTS (precedent).
    "ORCH_SPAWN_LIMITS_BLOCK": "(not specified — ask the user)",
    # Local delegation values (D3): standalone has no project config -> the
    # honest default policy (`off`, no roles, no max-size).
    "ORCH_LOCAL_DELEGATION_MODE": "off",
    "ORCH_LOCAL_DELEGATION_ROLES": "",
    "ORCH_LOCAL_DELEGATION_MAX_SIZE": "",
    "A2A_MAX_DEPTH": "(not specified — ask the user)",
    "A2A_T_SIZE_LIMIT": "(not specified — ask the user)",
    "MAX_ITERATIONS": "(not specified — ask the user)",
    "SE_MIN_DEPTH": "(not specified — ask the user)",
    "SE_MAX_DEPTH": "(not specified — ask the user)",
    "SE_MAX_PARALLEL_CELLS": "(not specified — ask the user)",
    "ISSUE_LANGUAGE": (
        "the language the user writes in, default to English if unspecified"
    ),
    "ISSUE_TAXONOMY_TABLE": (
        "(not provided — ask the user for the project's issue labels)"
    ),
    "ISSUE_LABEL_MAP": (
        "(not provided — ask the user how commit types map to issue labels)"
    ),
    "ISSUE_TITLE_FORMAT": "(not provided — ask the user for the issue title format)",
    "ISSUE_CLOSING_KEYWORDS": (
        "(not provided — ask the user which keywords close issues)"
    ),
    "ISSUE_TRIAGE_LABELS": (
        "(not provided — ask the user for the project's triage labels)"
    ),
    "PIPELINE_MATCH_TABLE": (
        "(not provided — no quality pipelines are configured in standalone mode)"
    ),
    "KNOWLEDGE_BUNDLE_PATH": "(not provided — ask the user for the knowledge bundle path)",
    "KNOWLEDGE_DOMAIN": "(not provided — ask the user for the knowledge domain)",
    "KNOWLEDGE_SCHEMA_PATH": (
        "(not provided — ask the user for the knowledge schema path)"
    ),
    "KNOWLEDGE_SOURCES_DIR": (
        "(not provided — ask the user for the knowledge sources directory)"
    ),
    "KNOWLEDGE_WIKI_DIR": (
        "(not provided — ask the user for the knowledge wiki directory)"
    ),
    "UNKNOWN_FALLBACK_META_FEEDBACK": "(not configured)",
    "UNKNOWN_FALLBACK_MAIN_CHAT": "(not configured)",
    "UNKNOWN_FALLBACK_ASK_USER": "(not configured)",
}

_STATUS_TABLE_SNIPPET = (
    Path(__file__).resolve().parents[2] / "snippets" / "orchestrator" / "status-table.md"
)


def _load_status_table_block(snippet_path: Path | None = None) -> str:
    """Read STATUS_TABLE_BLOCK lazily; missing/unreadable snippet -> empty."""
    path = _STATUS_TABLE_SNIPPET if snippet_path is None else snippet_path
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# Multi-agent / orchestration blocks: no delegation infrastructure exists
# outside a full agent-meta install, so these render empty — matching how
# they already behave in a real project with A2A/DoD disabled.
_ORCHESTRATION_FALLBACKS: dict[str, str] = {
    "A2A_HANDOFF_BLOCK": "",
    "ANTI_RECURSION_BLOCK": "",
    "DOD_REQ_BLOCK": "",
    "DOD_TESTS_BLOCK": "",
    # STATUS_TABLE_BLOCK is loaded lazily in _standalone_variables() via
    # _load_status_table_block(): a missing snippet must never crash import.
    # AUTO_COMMIT_BLOCK (issue #694): like SE_MODE_BLOCK/CHECKPOINTING_BLOCK/
    # QUALITY_PIPELINES_BLOCK above -- never referenced unconditionally by
    # any template, only inside {{#if AUTO_COMMIT_ENABLED}} -- so an empty
    # string is the correct, harmless standalone fallback.
    "AUTO_COMMIT_BLOCK": "",
    # CHECKPOINTING_BLOCK (issue #743): now referenced unconditionally in
    # orchestrator.md §9, but its text is only meaningful with a project
    # config (checkpointing toggle, live-progress tier). Standalone has no
    # config, so an empty string avoids leaking the raw placeholder without
    # inventing a checkpointing policy.
    "CHECKPOINTING_BLOCK": "",
    # SUBAGENT_PERMISSIONS_BLOCK (Feature A): like AUTO_COMMIT_BLOCK, only ever
    # referenced inside {{#if SUBAGENT_PERMISSIONS_ENABLED}} — an empty string
    # is the correct standalone fallback (no policy outside a project install).
    "SUBAGENT_PERMISSIONS_BLOCK": "",
    # RELEASE_CHECKLIST_BLOCK: the structured release checklist is project
    # config only — the {{#if RELEASE_CHECKLIST_ENABLED}} gate stays closed
    # standalone, so an empty string is the correct fallback.
    "RELEASE_CHECKLIST_BLOCK": "",
    # TEST_ENVIRONMENT_BLOCK: only ever referenced inside
    # {{#if TEST_ENVIRONMENTS_SET}} — an empty string is the correct standalone
    # fallback (no test-environment targets outside a project install).
    "TEST_ENVIRONMENT_BLOCK": "",
    # Local delegation summary block: only meaningful with a project config;
    # standalone overlays the empty fallback (no local delegation policy).
    "ORCH_LOCAL_DELEGATION_BLOCK": "",
}

# Conditional flags gating {{#if VAR}}/{{#unless VAR}} blocks tied to
# extension/snippet mechanisms, DoD gates, and other project-specific
# infrastructure — all inert in standalone mode. Every flag referenced by a
# {{#if}} in agents/1-generic/*.md must have an entry here (regardless of
# true/false): strip_inactive_conditional_blocks() only recognizes a
# variable as conditional if it's a literal key in the variables dict — an
# omitted flag falls through to that function's orphaned-marker cleanup,
# which keeps the block unconditionally. For mutually exclusive flag groups
# (ORCH_MODE_*, DOD_SE_*) omitting even one member means every branch
# renders at once (e.g. "Mode: strictadvisorydisabled.") instead of picking
# the single intended branch — see git history for the concrete case that
# prompted this comment.
_CONDITIONAL_FALSE_FLAGS: dict[str, str] = {
    "DOD_REQ_TRACEABILITY": "false",
    "DOD_TESTS_REQUIRED": "false",
    "DOD_CODEBASE_OVERVIEW": "false",
    "DOD_SECURITY_AUDIT": "false",
    # Governance DoD gates (ai-security-review, prompt-governance,
    # lifecycle-ownership): standalone mode has no governance agents —
    # inert here exactly like DOD_SECURITY_AUDIT above.
    "DOD_AI_SECURITY_REVIEW": "false",
    "DOD_PROMPT_GOVERNANCE": "false",
    "DOD_LIFECYCLE_OWNERSHIP": "false",
    "WEB_PROJECT_ENABLED": "false",
    "DEVELOPER_SNIPPETS_PATH_SET": "false",
    "TESTER_SNIPPETS_PATH_SET": "false",
    # No project config in standalone mode, so there is no remote URL either —
    # the parenthesised "(<url>)" clause in git.md stays closed.
    "GIT_REMOTE_URL_SET": "false",
    # Issue #1683: git.md gates its payload-attribution branches on this flag;
    # standalone has no harness payload, so the fail-safe branch must be
    # registered here (an absent key would keep the branch unconditionally).
    "GIT_PAYLOAD_ATTRIBUTION": "false",
    "COMMIT_TRAILERS": "",
    "COMMIT_TRAILERS_SET": "false",
    # Test-environment targets are project config only: standalone has none,
    # so the gate stays closed and TEST_ENVIRONMENT_BLOCK is empty in
    # _ORCHESTRATION_FALLBACKS.
    "TEST_ENVIRONMENTS_SET": "false",
    "README_WARNINGS_ENABLED": "false",
    "AUTO_COMMIT_ENABLED": "false",
    "DEV_STACK_START_SET": "false",
    # Feature A: the subagent-permission policy is project config only —
    # standalone has none, so every mode flag is inert (the {{#if}} gate stays
    # closed and SUBAGENT_PERMISSIONS_BLOCK is empty in _ORCHESTRATION_FALLBACKS).
    "SUBAGENT_PERMISSIONS_STRICT": "false",
    "SUBAGENT_PERMISSIONS_WARN": "false",
    "SUBAGENT_PERMISSIONS_OFF": "false",
    "SUBAGENT_PERMISSIONS_ENABLED": "false",
    # Release checklist is project config only: standalone has none, so the
    # gate stays closed and RELEASE_CHECKLIST_BLOCK is empty in
    # _ORCHESTRATION_FALLBACKS.
    "RELEASE_CHECKLIST_ENABLED": "false",
    # No A2A infrastructure or knowledge-engine bundle exists standalone —
    # matches the scope note in the rendered header ("no A2A protocol, no
    # project-specific config").
    "A2A_PROTOCOL_ENABLED": "false",
    "KNOWLEDGE_ENGINE_ENABLED": "false",
    "SPEC_PLAN_WORKFLOW_ENABLED": "false",
    # No project config in standalone mode: approval delegation is never active
    # there, so the delegated convention text is stripped (#1337).
    "SPEC_PLAN_APPROVAL_DELEGATED": "false",
    # The context-profile axis is opt-in: standalone always renders the `full`
    # branch, so the compact branch never leaks into the exported persona.
    "CONTEXT_PROFILE_COMPACT": "false",
    # The roster gate is opt-in too: standalone has no harness roster, so the
    # compact agent table keeps its names list (the gate stays closed).
    "ROSTER_IN_HARNESS": "false",
    # Orchestrator topology axis (IC-4): standalone has no project config, so
    # the position is undeclared — the four boolean gates stay closed and the
    # string fallback is empty (AC-18 fail-closed; no new branch may leak into
    # the exported persona).
    "ORCH_TOPOLOGY": "",
    "ORCH_TOPOLOGY_EXPLICIT": "false",
    "ORCH_TOPOLOGY_PRIMARY": "false",
    "ORCH_TOPOLOGY_SUBAGENT": "false",
    "ORCH_TOPOLOGY_HYBRID": "false",
    # Effective-topology axis (G2, issue #1190): standalone has no project
    # config, so the effective position is the fail-safe branch — the five
    # boolean gates stay closed and no new branch may leak into the exported
    # persona (AC-15 fail-closed).
    "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT": "false",
    "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY": "false",
    "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT": "false",
    "ORCH_TOPOLOGY_EFFECTIVE_HYBRID": "false",
    "ORCH_TOPOLOGY_INERT": "false",
    # Orchestrator multiplicity axis (P3, AC-8): standalone has no project
    # config, so the instance count is the single-instance default and the
    # presence-only alias is undeclared. Registered so an absent/conditional
    # reference resolves to the historic branch instead of leaking markers.
    "ORCH_MAX_INSTANCES": "1",
    "ORCH_SINGLETON_DECLARED": "false",
    # route_intent is a harness-registered callable tool with no standalone
    # counterpart — keep the §3 routing-rules fallback (issue #264).
    "ROUTE_INTENT_CALLABLE": "false",
    # #1414/#1723: no provider capability surface standalone -> foreground wording.
    "SUBAGENT_BACKGROUND_ALWAYS": "false",
    "SUBAGENT_BACKGROUND_DISPATCH": "false",
    "SUBAGENT_BACKGROUND_SINGLE_SHOT": "false",
    # Ask-user surface (issue #1113): standalone has no provider capability
    # surface and no relay channel -- all four flags are inactive and the
    # persona stays byte-identical.
    "ASK_USER_TOOL_ENABLED": "false",
    "ASK_USER_TOOL_NAME": "",
    "ASK_USER_MAX_OPTIONS": "4",
    "ASK_USER_RELAY_ENABLED": "false",
    "ASK_USER_DEFAULT_BLOCK": "",
    # Progress-report variant of the checkpointing snippet (#1279): standalone
    # has no provider surface, so it renders the baseline variant.
    "PAL_PROGRESS_REPORT": "false",
    "PAL_PROGRESS_REPORT_BASELINE": "true",
    # Worker-control gate + tool list (SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19):
    # standalone has no provider capability surface, so the gate stays closed
    # and the prose tool list falls back to an empty string (IC-3 fail-safe).
    "WORKER_CONTROL_ENABLED": "false",
    "WORKER_CONTROL_TOOLS": "",
    # Status-command probe gate + tool list (SPEC-status-command Rev. 7,
    # IC-8): standalone has no provider capability surface, so the gate stays
    # closed and the prose tool list falls back to an empty string.
    "STATUS_PROBE_ENABLED": "false",
    "STATUS_PROBE_TOOLS": "",
    # DIRECT_DISPATCH_SECTION is a large partial loaded from
    # templates/direct-dispatch-section.md — unavailable standalone, so
    # disable the flag rather than leak a "[...not available...]" note
    # mid-document.
    "DIRECT_DISPATCH_ENABLED": "false",
    # SE-cascade requirement level: standalone has no SE infrastructure to
    # enforce, so it's "optional" (the only one of the three that's true)
    # rather than "recommended"/"strict".
    "DOD_SE_OPTIONAL": "true",
    "DOD_SE_RECOMMENDED": "false",
    "DOD_SE_STRICT": "false",
    # #1187: standalone has no project config/scope, so it renders the historic
    # `all` injection branch: the role-specific gate stays active and the mode
    # is the conservative default (matches _build_provider_vars' fallback).
    "PROJECT_CONTEXT_INJECTED": "true",
    "PROJECT_CONTEXT_MODE": "all",
    # Local model routing / delegation gates (SPEC-local-model-routing IC-5):
    # standalone has no project config -> every false-default boolean gate is
    # closed (no orphan markers). D10 is the documented exception: runtime
    # local instructions are default-ON ("true"), matching a project without
    # config (precedent PROJECT_CONTEXT_INJECTED). D11 spawn-limits note gate
    # is false-default like the other non-D10 gates.
    "ORCH_DYNAMIC_LOCAL": "false",
    "ORCH_LOCAL_WORKERS": "false",
    "ORCH_LOCAL_DELEGATION_ACTIVE": "false",
    "ORCH_LOCAL_DELEGATION_DEGRADED": "false",
    "ORCH_LOCAL_RUNTIME_INSTRUCTIONS": "true",
    "ORCH_LOCAL_MINI_TASK_ACTIVE": "false",
    "ORCH_DELEGATION_CAP_ACTIVE": "false",
    "ORCH_LOCAL_DELEGATION_CONFIGURED": "false",
    "MAX_FILES_PER_DISPATCH_SET": "false",
    "ORCH_SPAWN_LIMITS_CONFIGURED": "false",
}
# Orchestrator mode flags (mutually exclusive) — reuse the real resolver so
# standalone matches the schema's own default (orchestrator.enabled=true,
# strict=true → "strict") instead of hand-duplicating it.
_CONDITIONAL_FALSE_FLAGS.update(_orch_mode_flags(_resolve_orch_mode({})))

_FRONTMATTER_RE = re.compile(r"^---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
# The boilerplate pointer line every 1-generic template opens with — always
# its own full line, safe to delete outright.
_EXTENSION_BOILERPLATE_RE = re.compile(r"^> \*\*Extension:\*\*.*\n?", re.MULTILINE)
# The extension-file-path token wherever else it's referenced (numbered
# workflow steps, inline prose). Replaced in place rather than deleting the
# whole line, so surrounding sentence/step content survives.
_EXTENSION_PATH_RE = re.compile(r"`\{\{EXTENSION_DIR\}\}/\{\{PREFIX\}\}-[a-z0-9-]+-ext\.md`")
_EXTENSION_PATH_FALLBACK = "a project-specific extension file (not available in standalone mode)"
_LEFTOVER_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_EMPTY_BULLET_RE = re.compile(r"^- *\n", re.MULTILINE)
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")


# IC-31 block snippets that standalone resolves to their real text; the
# name -> variable mapping comes from config.AGENT_BLOCK_SNIPPETS.
_STANDALONE_BLOCK_NAMES = frozenset({
    "closing-summary",
    "report-shape",
    "user-proxy",
    "worker-role",
    "user-proxy-caller",
    "worker-role-router",
    "worker-role-bullet",
})
_STANDALONE_BLOCK_SNIPPETS: tuple[tuple[str, str], ...] = tuple(
    (name, f"{stem}_BLOCK")
    for name, stem in AGENT_BLOCK_SNIPPETS
    if name in _STANDALONE_BLOCK_NAMES
)


@lru_cache(maxsize=8)
def _block_vars_cached(agent_meta_root: Path, fingerprint: tuple) -> dict:
    """Block variables for one root; ``fingerprint`` (mtimes) invalidates edits."""
    return {
        f"{stem}_BLOCK": _load_block_snippet(
            agent_meta_root / "snippets" / "agents" / f"{name}.md"
        )
        for name, stem in AGENT_BLOCK_SNIPPETS
    }


def resolve_block_snippets(text: str, agent_meta_root: Path) -> str:
    """Inline every ``snippets/agents/*.md`` ``{{<NAME>_BLOCK}}`` reference.

    Same resolution as the sync pipeline (``AGENT_BLOCK_SNIPPETS`` +
    ``_load_block_snippet`` + ``substitute``); all other placeholders stay
    untouched. Lets tests and tools inspect a template with its block snippets
    resolved (IC-31, #552). Block variables are cached per root and
    invalidated by snippet file mtimes.
    """
    snippets_dir = agent_meta_root / "snippets" / "agents"
    fingerprint = tuple(
        (snippets_dir / f"{name}.md").stat().st_mtime_ns
        if (snippets_dir / f"{name}.md").exists() else None
        for name, _stem in AGENT_BLOCK_SNIPPETS
    )
    block_vars = _block_vars_cached(agent_meta_root, fingerprint)
    return substitute(text, block_vars, "block-snippet resolution", None)


def _standalone_active_set_flags(agent_meta_root: Path) -> dict:
    """Active-set conditionals (IC-18 no. 5-11) for the standalone export.

    The standalone export ships every role, so every role counts as active
    (``ROLE_<ROLE>_ACTIVE`` = ``"true"``), the developer tier chain is complete
    (``DEVELOPER_TIERS_ENABLED``) and every pipeline is named. Without these
    keys ``strip_inactive_conditional_blocks`` would keep BOTH branches of an
    ``{{#if}}...{{else}}`` (orphaned-marker cleanup).
    """
    flags = {
        f"ROLE_{role.upper().replace('-', '_')}_ACTIVE": "true"
        for role in (load_roles_config(agent_meta_root).get("roles") or {})
    }
    flags["DEVELOPER_TIERS_ENABLED"] = "true"
    for name in load_quality_pipelines(str(agent_meta_root)):
        flags[f"PIPELINE_{pipeline_var_stem(name)}_ENABLED"] = "true"
    return flags


# Issue #1186 (T6): a standalone persona has no project config to resolve the
# artifact-location matrix from, so it ships the 100 ARTIFACT_* names (core 54
# + 46 #1209 gate flags) with framework defaults (Spec §3.4). Without this
# block the 26 matrix-driven templates would render "[ARTIFACT_* — not
# available]" notes (D2/D9).
_ARTIFACT_MODE_STEMS: tuple[str, ...] = (
    # 14 non-SE classes: 13 _DIR entries + PROJECT_DOCS (file set)
    "SPECS", "PLANS", "CONCEPTS", "SPIKES", "REVIEWS", "AUDITS", "ANALYSIS",
    "REPORTS", "ADR", "TRACEABILITY", "RUNBOOKS", "SCRATCH", "STATE",
    "PROJECT_DOCS",
    # 9 SE cell classes
    "SE_REQUIREMENTS", "SE_ARCHITECTURE", "SE_DECOMPOSITION", "SE_INTERFACES",
    "SE_IMPLEMENTATION", "SE_TESTPLAN", "SE_VALIDATION", "SE_VERIFICATION",
    "SE_DECISIONS",
)

_ARTIFACT_FALLBACKS: dict[str, str] = {
    # 13 non-SE _DIR variables
    "ARTIFACT_SPECS_DIR": "docs/specs",
    "ARTIFACT_PLANS_DIR": "docs/plans",
    "ARTIFACT_CONCEPTS_DIR": "docs/concepts",
    "ARTIFACT_SPIKES_DIR": "docs/spikes",
    "ARTIFACT_REVIEWS_DIR": "docs/reviews",
    "ARTIFACT_AUDITS_DIR": "docs/audits",
    "ARTIFACT_ANALYSIS_DIR": "docs/analysis",
    "ARTIFACT_REPORTS_DIR": "docs/reports",
    "ARTIFACT_ADR_DIR": "docs/adr",
    "ARTIFACT_TRACEABILITY_DIR": "docs/traceability",
    "ARTIFACT_RUNBOOKS_DIR": "docs/runbooks",
    "ARTIFACT_SCRATCH_DIR": ".tmp",
    "ARTIFACT_STATE_DIR": ".meta-viz",
    # 9 SE cell _DIR variables (path is the SE root; cell hierarchy stays in templates)
    "ARTIFACT_SE_REQUIREMENTS_DIR": "SE",
    "ARTIFACT_SE_ARCHITECTURE_DIR": "SE",
    "ARTIFACT_SE_DECOMPOSITION_DIR": "SE",
    "ARTIFACT_SE_INTERFACES_DIR": "SE",
    "ARTIFACT_SE_IMPLEMENTATION_DIR": "SE",
    "ARTIFACT_SE_TESTPLAN_DIR": "SE",
    "ARTIFACT_SE_VALIDATION_DIR": "SE",
    "ARTIFACT_SE_VERIFICATION_DIR": "SE",
    "ARTIFACT_SE_DECISIONS_DIR": "SE",
    # 4 derived SE projections (D-7) + the SE root
    "ARTIFACT_SE_REVIEWS_DIR": "SE/reviews",
    "ARTIFACT_SE_REPORTS_DIR": "SE/reports",
    "ARTIFACT_SE_ADR_DIR": "SE/ADR",
    "ARTIFACT_SE_TRACEABILITY_DIR": "SE/traceability",
    "ARTIFACT_SE_ROOT": "SE",
    # 4 project-docs file-set entries
    "ARTIFACT_ARCHITECTURE_FILE": "docs/ARCHITECTURE.md",
    "ARTIFACT_CODEBASE_OVERVIEW_FILE": "docs/CODEBASE_OVERVIEW.md",
    "ARTIFACT_REQUIREMENTS_FILE": "docs/REQUIREMENTS.md",
    "ARTIFACT_ISSUE_LABELS_FILE": "docs/issue-labels.md",
    # 23 _MODE values (no project config => never inline/off)
    **{f"ARTIFACT_{_stem}_MODE": "files" for _stem in _ARTIFACT_MODE_STEMS},
    # #1209: a standalone persona has no config either, so the derived gate
    # flags use the same framework default (files -> FILES true / INLINE false).
    **{
        f"ARTIFACT_{_stem}_MODE_{_suffix}": _value
        for _stem in _ARTIFACT_MODE_STEMS
        for _suffix, _value in zip(
            ("FILES", "INLINE"), artifact_mode_flags("files")
        )
    },
}


@lru_cache(maxsize=8)
def _empty_config_variables(agent_meta_root: Path) -> dict:
    """Cached standard variable set for an empty config (issue #1683).

    ``_standalone_variables`` runs once per rendered role; caching this shared
    baseline keeps ``render_all`` fast without duplicating the variable table.
    """
    try:
        baseline, _ = build_variables({}, agent_meta_root)
        return dict(baseline)
    except Exception:  # noqa: BLE001 - fixture roots may lack config/ assets
        return {}


def _standalone_variables(agent_meta_root: Path) -> dict:
    # Issue #1683: start from the full standard variable set build_variables()
    # produces for an empty config, then layer the standalone-specific honest
    # fallbacks on top. This keeps block snippets / shared render variables in
    # sync with the normal pipeline instead of maintaining a partial copy that
    # emits "Variable ... not in config" for standard placeholders.
    variables: dict = dict(_empty_config_variables(agent_meta_root))
    variables.update(_IDENTITY_FALLBACKS)
    variables.update(_NEUTRAL_PROJECT_FALLBACKS)
    variables.update(_STANDALONE_CONTEXT_FALLBACKS)
    variables.update(_ORCHESTRATION_FALLBACKS)
    variables["STATUS_TABLE_BLOCK"] = _load_status_table_block()
    variables.update(_ARTIFACT_FALLBACKS)
    variables.update(_CONDITIONAL_FALSE_FLAGS)
    # OQ-8: standalone has no project config, so the delegation-first option
    # renders its default-true guidance rather than the legacy branch.
    variables["DELEGATION_FIRST_ENABLED"] = "true"
    # Render-neutral source de-dup blocks (IC-31): plain English boilerplate
    # that read identically inline before the snippet extraction, so they
    # resolve to their real text standalone (unlike the other *_BLOCK
    # variables, which have no standalone fallback).
    for _snippet_name, _var_name in _STANDALONE_BLOCK_SNIPPETS:
        variables[_var_name] = _load_block_snippet(
            agent_meta_root / "snippets" / "agents" / f"{_snippet_name}.md"
        )
    # The shared baseline pre-resolved {{LANGUAGE}} in this snippet against the
    # empty config's LANGUAGE (absent -> ""); re-render it against the
    # standalone LANGUAGE fallback set above so the persona reads sensibly.
    _practices_path = (
        agent_meta_root / "snippets" / "developer" / "language-best-practices.md"
    )
    if _practices_path.exists():
        variables["LANGUAGE_BEST_PRACTICES_BLOCK"] = _load_block_snippet(
            _practices_path
        ).replace("{{LANGUAGE}}", str(variables.get("LANGUAGE", "")))
    variables.update(_standalone_active_set_flags(agent_meta_root))
    variables["AGENT_META_VERSION"] = read_version(agent_meta_root)
    variables["AGENT_META_DATE"] = _resolve_agent_meta_date(agent_meta_root)
    # A standalone persona has no agent-meta tree on disk, so the
    # docs/RELEASE_GATES.md references in the release template must stay
    # project-relative: emit the empty prefix instead of the safety-net
    # "[AGENT_META_REL_PATH — not available ...]" note (issue #1431, ADR-1).
    variables["AGENT_META_REL_PATH"] = ""
    # Tmp-sink defaults (IC-15, AC-27): a standalone persona has no project
    # config to resolve ``repo_containment.tmp-sink.path`` from, so it names the
    # framework default ``.tmp`` — the same relative, validated form a fresh
    # install uses — instead of leaving a raw placeholder that the safety net
    # below would turn into a "[... not available outside a full agent-meta
    # install]" note. ``TMP_SINK_ENV_PIN_BLOCK`` stays empty because an env pin
    # carries an absolute machine path, which must never ship in a persona
    # (IC-13/IC-15). ``TMP_SINK_ABS_PATH``/``PYTEST_BASETEMP`` are deliberately
    # absent for the same reason: no 1-generic template references them — only
    # project-configured DEV_COMMANDS/TEST_COMMANDS do, and standalone replaces
    # those with neutral "ask the user" fallbacks.
    variables["TMP_SINK_PATH"] = ".tmp"
    variables["TMP_SINK_ENV_PIN_BLOCK"] = ""
    # Convention blocks: render the 'default' preset so a standalone release/git
    # persona keeps its versioning table / issue-naming block instead of degrading
    # to a "not available" safety-net note. active_roles=None => all roles active.
    _conv_log = SyncLog()
    try:
        _resolved = resolve_conventions({}, agent_meta_root)
    except ValueError as _conv_exc:
        _conv_log.warning(f"conventions: {_conv_exc} — Konventions-Injektion übersprungen")
        _resolved = {}
    for _domain in ("release", "issues"):
        _spec = _resolved.get(_domain)
        if isinstance(_spec, dict):
            _blocks = render_convention_block(_domain, _spec, None, _conv_log)
            if _blocks:
                variables.update(_blocks)
    return variables


def _role_title(role: str) -> str:
    return role.replace("-", " ").title()


def _role_source_path(role: str, agent_meta_root: Path) -> Path:
    """Resolve a role stem to its template file (flat first, then domain).

    Raises:
        FileNotFoundError: no template exists for ``role`` — the same error the
            earlier direct ``agents/1-generic/<role>.md`` read produced.
    """
    path = role_path(agent_meta_root, role)
    if path is None:
        raise FileNotFoundError(
            f"no 1-generic template for role {role!r} under "
            f"{agent_meta_root / 'agents' / '1-generic'}"
        )
    return path


def render_standalone_agent(role: str, agent_meta_root: Path) -> str:
    """Render one ``agents/1-generic/<role>.md`` (or
    ``agents/1-generic/<domain>/<role>.md``) template as a fully-resolved,
    English-only standalone persona. Raises FileNotFoundError if the source
    template doesn't exist."""
    source_path = _role_source_path(role, agent_meta_root)
    content = source_path.read_text(encoding="utf-8")

    # Drop the YAML frontmatter — its `tools:` list names Claude-Code-specific
    # tools that don't map onto arbitrary chat AIs, and prompt_mode/name are
    # meaningless outside the generation pipeline.
    content = _FRONTMATTER_RE.sub("", content, count=1)

    # Drop the boilerplate extension-pointer line entirely, then replace any
    # remaining extension-file-path references in place (preserving the
    # surrounding step/sentence) rather than deleting whole lines — some of
    # those lines carry real content beyond the path reference.
    content = _EXTENSION_BOILERPLATE_RE.sub("", content)
    content = _EXTENSION_PATH_RE.sub(_EXTENSION_PATH_FALLBACK, content)

    variables = _standalone_variables(agent_meta_root)
    log = SyncLog()
    content = substitute(content, variables, f"1-generic/{role}.md (standalone)", log)
    content = strip_inactive_conditional_blocks(content, variables, log=log)

    # Safety net: any placeholder this pilot batch's fallback dicts didn't
    # anticipate becomes an explicit, honest note instead of a raw,
    # confusing {{TOKEN}} leaking into the persona.
    content = _LEFTOVER_PLACEHOLDER_RE.sub(
        lambda m: f"[{m.group(1)} — not available outside a full agent-meta install]",
        content,
    )

    # Cosmetic cleanup: dangling empty bullets (e.g. "- {{EXTRA_DONTS}}" with
    # EXTRA_DONTS resolved to "") and blank-line buildup left behind by the
    # removals above.
    content = _EMPTY_BULLET_RE.sub("", content)
    content = _EXCESS_BLANK_LINES_RE.sub("\n\n", content)

    header = (
        f"# {_role_title(role)} — Standalone Persona\n\n"
        f"> Generated from [agent-meta]({REPO_URL}) v{variables['AGENT_META_VERSION']} "
        f"(role: `{role}`) for use without a Python install — paste this whole file "
        "as your system prompt / custom instructions in any chat AI.\n"
        ">\n"
        "> **Scope note:** this is a solo snapshot of the persona. No multi-agent "
        "delegation, no DoD gate, no A2A protocol, no project-specific config or "
        f"extensions — for the full pipeline, see [{REPO_URL}]({REPO_URL}).\n\n"
    )
    return header + content.strip() + "\n"


def render_all(agent_meta_root: Path, roles: tuple[str, ...] | None = None) -> dict[str, str]:
    """Return {role: rendered_content} for every discovered standalone role."""
    if roles is None:
        roles = discover_standalone_roles(agent_meta_root)
    return {role: render_standalone_agent(role, agent_meta_root) for role in roles}


# First-sentence boundary for index summaries: a period only ends the sentence
# when whitespace follows and the next word starts uppercase. A plain
# ``split(". ")`` also cuts on abbreviations ("vs. explicit"), decimals and
# mid-thought dots, leaving a dangling fragment in the README table.
_SENTENCE_END_RE = re.compile(r"\.\s+(?=[A-Z])")


def _first_sentence(desc: str) -> str:
    """Return ``desc`` up to (and including) its first real sentence end."""
    text = desc.strip()
    if not text:
        return ""
    return _SENTENCE_END_RE.split(text, maxsplit=1)[0].rstrip(".") + "."


def _table_cell(value: str) -> str:
    """Escape a value for one Markdown table cell (pipes, line breaks)."""
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _role_summary(role: str, agent_meta_root: Path) -> str:
    """One-line description pulled from the source template's frontmatter.

    Uses the real YAML frontmatter parser (agents.py::_parse_frontmatter_yaml)
    rather than a hand-rolled regex — several SE-cascade templates fold their
    `description:` across multiple lines (quoted or not), which a single-line
    regex silently truncates or misses.
    """
    source_path = _role_source_path(role, agent_meta_root)
    content = source_path.read_text(encoding="utf-8")
    if _YAML_AVAILABLE:
        desc = _parse_frontmatter_yaml(content).get("description", "")
    else:
        match = re.search(r'^description:\s*"(.+?)"\s*$', content, re.MULTILINE)
        desc = match.group(1) if match else ""
    if not desc:
        return ""
    # First sentence only — the index is a scan list, not the full description.
    return _first_sentence(desc)


# German descriptions for 1-generic roles that role-defaults.yaml doesn't
# cover — currently just `provider-expert`, whose role-defaults.yaml entries
# only exist as concrete 2-platform variants (claude-expert, gemini-expert,
# ...), not the abstract generic base this standalone render targets.
_ROLE_SUMMARY_DE_FALLBACKS: dict[str, str] = {
    "provider-expert": "Absoluter Analyse-Experte für eine KI-Plattform: Funktionsweise, "
    "Konfiguration, Best Practices zur optimalen Anpassung von agent-meta.",
}


def _role_summary_de(role: str, roles_cfg: dict) -> str:
    """German one-line description, sourced from config/role-defaults.yaml
    (already German-language for internal routing tables like
    use-orchestrator.md) rather than the frontmatter `description:` field,
    which is inconsistently English/German across templates."""
    desc = roles_cfg.get(role, {}).get("description") or _ROLE_SUMMARY_DE_FALLBACKS.get(role, "")
    if not desc:
        return ""
    return _first_sentence(desc)


def render_index(agent_meta_root: Path, roles: tuple[str, ...] | None = None) -> str:
    """Render standalone/README.md — the discovery index for chat AIs browsing the repo.

    Bilingual layout: every English block is immediately followed by its
    German translation (not two separate top/bottom sections), and the role
    table carries both an English and a German description column."""
    if roles is None:
        roles = discover_standalone_roles(agent_meta_root)
    version = read_version(agent_meta_root)
    roles_cfg = load_roles_config(agent_meta_root).get("roles") or {}
    lines = [
        "# Standalone Agent Personas",
        "",
        f"Pre-rendered, fully self-contained copies of [agent-meta]({REPO_URL})'s "
        "generic agent personas — no Python, no `sync.py`, no repo clone required.",
        "",
        f"*Fertig gerenderte, vollständig eigenständige Kopien der generischen "
        f"Agenten-Personas von [agent-meta]({REPO_URL}) — kein Python, kein `sync.py`, "
        "kein Repo-Klon nötig.*",
        "",
        "## How to use / Verwendung",
        "",
        "1. Pick the role below that matches what you need help with.",
        "   *Passende Rolle in der Tabelle unten auswählen.*",
        "2. Open its file (or ask a browsing-capable chat AI to fetch it from this "
        "repo directly).",
        "   *Zugehörige Datei öffnen (oder eine browsing-fähige Chat-KI bitten, sie "
        "direkt aus diesem Repo zu holen).*",
        "3. Paste the whole file as your system prompt / custom instructions.",
        "   *Die gesamte Datei als System-Prompt / Custom Instructions einfügen.*",
        "",
        "**Scope note:** each persona is a solo snapshot. No multi-agent delegation, "
        "no DoD gate, no A2A protocol, no project-specific config — for the full "
        f"pipeline (multi-agent orchestration, project-aware context, quality gates), "
        f"see the [main repo]({REPO_URL}).",
        "",
        "**Hinweis zum Umfang:** Jede Persona ist eine isolierte Momentaufnahme — "
        "ohne Multi-Agenten-Delegation, ohne DoD-Gate, ohne A2A-Protokoll, ohne "
        "projektspezifische Konfiguration. Für die volle Pipeline (Multi-Agenten-"
        f"Orchestrierung, projektbewusster Kontext, Quality Gates) siehe das "
        f"[Haupt-Repo]({REPO_URL}).",
        "",
        "## Available roles / Verfügbare Rollen",
        "",
        "| Role | Description | Beschreibung (DE) | File |",
        "|------|-------------|--------------------|------|",
    ]
    for role in roles:
        summary_en = _table_cell(_role_summary(role, agent_meta_root) or "—")
        summary_de = _table_cell(_role_summary_de(role, roles_cfg) or "—")
        lines.append(
            f"| `{role}` | {summary_en} | {summary_de} | [`agents/{role}.md`](agents/{role}.md) |"
        )
    lines += [
        "",
        "---",
        f"Generated from agent-meta v{version}. Regenerate via "
        "`python scripts/sync.py --render-standalone` (or the Admin UI's Sync page).",
        "",
    ]
    return "\n".join(lines)


_STANDALONE_PROVENANCE_MARKER = "Generated from [agent-meta]("


def _is_generated_standalone(path: Path) -> bool:
    """True only when ``path`` carries agent-meta standalone provenance."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return _STANDALONE_PROVENANCE_MARKER in text


def write_standalone_files(agent_meta_root: Path, *, dry_run: bool = False) -> dict:
    """Render every discovered standalone role + the index, write them to
    standalone/agents/, return a summary dict of what changed. Removes
    previously-rendered files for roles no longer eligible (e.g. deprecated
    since the last render). Does not write when dry_run=True."""
    out_dir = agent_meta_root / "standalone" / "agents"
    written: list[str] = []
    unchanged: list[str] = []
    removed: list[str] = []

    roles = discover_standalone_roles(agent_meta_root)
    rendered = render_all(agent_meta_root, roles=roles)
    for role, content in rendered.items():
        target = out_dir / f"{role}.md"
        existing = target.read_text(encoding="utf-8") if target.exists() else None
        if existing == content:
            unchanged.append(str(target.relative_to(agent_meta_root)))
            continue
        written.append(str(target.relative_to(agent_meta_root)))
        if not dry_run:
            write_atomic(target, content)

    if out_dir.exists():
        for stale in sorted(out_dir.glob("*.md")):
            if stale.stem not in rendered:
                # Only delete files this exporter generated; project-owned
                # markdown in the directory is never touched.
                if not _is_generated_standalone(stale):
                    continue
                removed.append(str(stale.relative_to(agent_meta_root)))
                if not dry_run:
                    stale.unlink()

    index_content = render_index(agent_meta_root, roles=roles)
    index_target = agent_meta_root / "standalone" / "README.md"
    index_existing = index_target.read_text(encoding="utf-8") if index_target.exists() else None
    if index_existing != index_content:
        written.append(str(index_target.relative_to(agent_meta_root)))
        if not dry_run:
            write_atomic(index_target, index_content)
    else:
        unchanged.append(str(index_target.relative_to(agent_meta_root)))

    return {
        "written": written,
        "unchanged": unchanged,
        "removed": removed,
        "roles": list(rendered.keys()),
    }


def check_standalone_drift(agent_meta_root: Path) -> list[str]:
    """Return the list of standalone files that would change (written or
    removed) on a real render (empty list = up to date). Used by
    `sync.py --render-standalone --check`."""
    result = write_standalone_files(agent_meta_root, dry_run=True)
    return result["written"] + result["removed"]
