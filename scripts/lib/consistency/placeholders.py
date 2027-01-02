"""Placeholder validation: {{VAR}} usage in agent templates."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable, Optional

from .report import Finding, Severity
from ..io import load_yaml_file

# Known built-in variables injected by sync.py / build_variables()
_BUILTIN_VARS: frozenset[str] = frozenset({
    # Core project identifiers
    "PREFIX", "PROJECT_SHORT", "PROJECT_NAME", "PROJECT_DESCRIPTION",
    "PROJECT_CONTEXT", "PROJECT_GOAL", "PROJECT_LANGUAGES", "PROJECT_STRUCTURE",
    # #1187: project-wide context injection flags, derived from the resolved
    # injection scope. MODE comes from config.build_variables; INJECTED is set
    # per role by agent_sync.apply_project_context_scope (see _PROJECT_CONTEXT_SCOPE).
    "PROJECT_CONTEXT_MODE", "PROJECT_CONTEXT_INJECTED",
    "ENTRY_POINT_PATTERN", "KEY_PATTERNS", "PLATFORM", "RUNTIME", "LANGUAGE",
    # Agent-meta metadata
    "AGENT_META_VERSION", "AGENT_META_DATE", "AGENT_META_REPO", "AGENT_META_REL_PATH",
    "AGENT_TABLE", "AGENT_HINTS",
    # README structure standard (issue #682 §3)
    "README_BADGES", "README_WARNINGS_ENABLED", "README_SECTIONS",
    # Provider / AI
    "AI_PROVIDER", "MAX_PARALLEL_AGENTS", "PARALLEL_PATTERN", "FILE_AFFINITY_HINT", "ANALYSIS_ENABLED",
    # DoD flags
    "DOD_REQ_TRACEABILITY", "DOD_TESTS_REQUIRED", "DOD_CODEBASE_OVERVIEW",
    "DOD_SECURITY_AUDIT", "DOD_PRESET",
    "DOD_AI_SECURITY_REVIEW", "DOD_PROMPT_GOVERNANCE", "DOD_LIFECYCLE_OWNERSHIP",
    "DOD_SE_REQUIRED", "DOD_SE_OPTIONAL", "DOD_SE_RECOMMENDED", "DOD_SE_STRICT",
    # Language
    "DOCS_LANGUAGE", "INTERNAL_DOCS_LANGUAGE", "COMMUNICATION_LANGUAGE",
    "USER_INPUT_LANGUAGE", "CODE_LANGUAGE",
    # Dev environment
    "DEV_COMMANDS", "BUILD_COMMAND", "BUILD_COMMANDS",
    "TEST_COMMAND", "TEST_COMMANDS", "DEV_STACK_START", "DEV_STACK_RELOAD",
    # Extensions
    "EXTENSION_DIR",
    # Provider-specific paths/files (injected per provider in sync_agents_for_provider)
    "CONTEXT_FILE", "SKILLS_DIR", "PENDING_TASKS_FILE", "FILE_BASED_AGENTS",
    # Git / platform
    "GIT_PLATFORM", "GIT_REMOTE_URL", "GIT_REMOTE_URL_SET", "COMMIT_TRAILERS", "COMMIT_TRAILERS_SET", "GIT_MAIN_BRANCH",
    # Merge policy (issue #783, IC-5/IC-10): rendered block/notice/mode/
    # enforcement/gate from build_variables, claim from agent_sync
    # _build_provider_vars (capability-gated).
    "MERGE_POLICY_BLOCK", "MERGE_POLICY_NOTICE", "MERGE_POLICY_MODE",
    "MERGE_ENFORCEMENT", "MERGE_GATE_ENABLED", "MERGE_GATE_CLAIM",
    # Requirements
    "REQ_CATEGORIES", "REQ_CATEGORIES_LIST", "REQUIREMENTS_DOC_REF",
    # Knowledge Domain
    "KNOWLEDGE_DOMAIN",
    # Code quality
    # CODE_QUALITY_RULES is deprecated/unreferenced (#1766, see _UNREFERENCED_STD_VARS)
    "CODE_CONVENTIONS", "ARCHITECTURE", "EXTRA_DONTS", "CODE_QUALITY_RULES",
    # Tester / developer snippets
    "TESTER_SNIPPETS_PATH", "DEVELOPER_SNIPPETS_PATH", "SNIPPETS_DIR",
    # Docker / deployment
    "SERVICE_NAME", "CONTAINER_NAME", "PRIMARY_PORT", "EXTRA_PORTS",
    # PORT, APP_URL, APP_USER, BASE_IMAGE, APT_PACKAGES, TEST_BASE_IMAGE,
    # TEST_APT_PACKAGES, TEST_BINARY_INSTALL, BINARY_NAME, BINARY_URL,
    # INSTALL_COMMAND, LOCKFILE, DEFAULT_TEST_COMMAND, SMOKE_TEST_COMMAND,
    # E2E_TEST_COMMAND, E2E_ENV_VARS, VOLUME_NAME, STARTUP_CREDENTIALS are
    # registered but unreferenced (deprecated, #1766 -> _UNREFERENCED_STD_VARS)
    "PORT",
    "DOCKER_STACKS_OVERVIEW", "EXTRA_VOLUMES", "EXTRA_VOLUME_DEFINITIONS",
    "EXTRA_ENV_VARS", "EXTRA_STARTUP_INFO", "HOST_LAN_IP",
    "APP_URL", "APP_USER", "BASE_IMAGE", "APT_PACKAGES",
    "TEST_BASE_IMAGE", "TEST_APT_PACKAGES", "TEST_BINARY_INSTALL",
    "BINARY_NAME", "BINARY_URL", "INSTALL_COMMAND", "LOCKFILE",
    "DEFAULT_TEST_COMMAND", "SMOKE_TEST_COMMAND", "E2E_TEST_COMMAND", "E2E_ENV_VARS",
    "VOLUME_NAME", "STARTUP_CREDENTIALS",
    # Release
    "BUILD_OUTPUT", "ARTIFACT_ZIP_CMD", "ARTIFACT_TAR_CMD", "GH_ASSETS",
    "REQUIRED_BINARIES_SECTION", "BINARY_INSTALL_STEPS", "REQUIRED_BINARY_NAMES",
    "BUILD_SYSTEM_NOTES", "VERSION_DIST_BEHAVIOUR",
    # TECH_STACK: sharkord-platform project variable (release-notes tech stack),
    # derived from PROJECT_LANGUAGES by build_variables when unset (issue #983)
    "TECH_STACK",
    # Misc
    "SYSTEM_DEPENDENCIES", "SYSTEM_URLS",
    # Orchestrator (injected by build_variables)
    # Worker-control gate + tool list (SPEC-WORKER-CONTROL-CAPABILITY-2026-11-19,
    # IC-2/IC-3): emitted by config.build_variables / agent_sync; register both
    # so the gate and its {{WORKER_CONTROL_TOOLS}} placeholder resolve.
    "WORKER_CONTROL_ENABLED", "WORKER_CONTROL_TOOLS",
    # Status-command probe gate + tool list (SPEC-status-command Rev. 7,
    # IC-8): resolved per provider in the command layer, not by build_variables.
    # Register both so the gate and its {{STATUS_PROBE_TOOLS}} placeholder resolve.
    "STATUS_PROBE_ENABLED", "STATUS_PROBE_TOOLS",
    "ORCHESTRATOR_ENABLED", "ORCHESTRATOR_STRICT", "DIRECT_DISPATCH_ENABLED", "DIRECT_DISPATCH_SECTION", "ORCHESTRATOR_OUTCOME_CACHING",
    # Delegation-first orchestrator mode (default true): emitted by
    # config._build_orch_variables from orchestrator.delegation-first and held
    # at "true" in standalone renders.
    "DELEGATION_FIRST_ENABLED",
    "ORCHESTRATOR_CACHE_TTL", "ORCHESTRATOR_CACHE_MAX_ENTRIES",
    # Orchestrator topology axis (IC-4): emitted by config.build_variables via
    # variables._topology_flags. Register here — the builder ratchet is
    # shrink-only and must not take new entries.
    "ORCH_TOPOLOGY", "ORCH_TOPOLOGY_EXPLICIT", "ORCH_TOPOLOGY_PRIMARY",
    "ORCH_TOPOLOGY_SUBAGENT", "ORCH_TOPOLOGY_HYBRID", "ORCH_TOPOLOGY_SOURCE",
    # Effective-topology axis (G2, issue #1190, AC-15): the five boolean flags
    # are emitted by variables._effective_topology_flags and must be
    # fail-closed registrations; the two string names
    # (ORCH_TOPOLOGY_EFFECTIVE, ORCH_TOPOLOGY_EFFECTIVE_SOURCE) are audit-only
    # and never conditionals.
    "ORCH_TOPOLOGY_EFFECTIVE", "ORCH_TOPOLOGY_EFFECTIVE_SOURCE",
    "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT", "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY",
    "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT", "ORCH_TOPOLOGY_EFFECTIVE_HYBRID",
    "ORCH_TOPOLOGY_INERT",
    # Orchestrator multiplicity axis (P3, AC-8): emitted by
    # variables._instance_flags via config.build_variables. Register here — the
    # builder ratchet is shrink-only and must not take new entries.
    "ORCH_MAX_INSTANCES", "ORCH_SINGLETON_DECLARED",
    # Orchestrator model-routing render values (IC-6, OMR-08): emitted by
    # variables._model_routing_flags from agent_sync (provider-scoped), not by
    # config.build_variables. The boolean gates already live in
    # variables._FALSE_DEFAULT_CONDITIONALS. They are values, never gates
    # (RVW-OMR-08).
    "ORCH_MODEL_FIXED", "ORCH_MODEL_POOL_BLOCK",
    # Local model routing + delegation granularity (SPEC-local-model-routing,
    # IC-5): emitted by config._build_orch_variables and/or
    # variables._model_routing_flags. Register here — the builder ratchet is
    # shrink-only and must not take new entries.
    "ORCH_DYNAMIC_LOCAL", "ORCH_LOCAL_WORKERS",
    "ORCH_LOCAL_DELEGATION_ACTIVE", "ORCH_LOCAL_DELEGATION_DEGRADED",
    "ORCH_LOCAL_DELEGATION_MODE", "ORCH_LOCAL_DELEGATION_ROLES",
    "ORCH_LOCAL_DELEGATION_MAX_SIZE", "ORCH_LOCAL_DELEGATION_BLOCK",
    "ORCH_LOCAL_DELEGATION_CONFIGURED", "ORCH_LOCAL_RUNTIME_INSTRUCTIONS",
    "ORCH_LOCAL_MINI_TASK_ACTIVE", "ORCH_LOCAL_MINI_TASK_BLOCK",
    "ORCH_LOCAL_ON_ZERO_WRITE", "ORCH_LOCAL_ZERO_WRITE_RULE",
    "ORCH_DELEGATION_CAP_ACTIVE",
    "TASK_SIZE_S_MAX", "TASK_SIZE_M_MIN", "TASK_SIZE_M_MAX",
    "TASK_SIZE_L_MIN", "TASK_SIZE_L_MAX", "TASK_SIZE_XL_RANGE",
    "MAX_FILES_PER_DISPATCH", "MAX_FILES_PER_DISPATCH_SET", "LOCAL_MAX_FILES",
    # D11 spawn limits (global project scope, base variables).
    "ORCH_SPAWN_LIMITS_BLOCK", "ORCH_SPAWN_LIMITS_CONFIGURED",
    "A2A_PROTOCOL_ENABLED", "CHECKPOINTING_ENABLED", "AUTO_COMMIT_ENABLED",
    # Issue-label taxonomy (SPEC-issue-label-taxonomy-2026-11-09, T9): rendered
    # by config._build_convention_variables, always set (neutral legacy block in
    # disabled mode). Register here — the builder ratchet is shrink-only.
    "ISSUE_TAXONOMY_TABLE", "ISSUE_LABEL_MAP", "ISSUE_TITLE_FORMAT",
    "ISSUE_CLOSING_KEYWORDS", "ISSUE_TRIAGE_LABELS", "ISSUE_TAXONOMY_ENABLED",
    "A2A_HANDOFF_BLOCK", "ANTI_RECURSION_BLOCK", "DOD_REQ_BLOCK", "DOD_TESTS_BLOCK",
    # PR template family (issue #957, IC-04): PR_TEMPLATE_NAME, the rendered
    # DoD checkbox block, and the dynamic PR_VARS.<key> family.
    "PR_TEMPLATE_NAME", "DOD_CHECKLIST_BLOCK",
    "UNKNOWN_FALLBACK_META_FEEDBACK", "UNKNOWN_FALLBACK_MAIN_CHAT",
    "UNKNOWN_FALLBACK_ASK_USER",

    # Repo-containment ("prison mode") — spec §4.5
    "REPO_CONTAINMENT_ENABLED", "REPO_CONTAINMENT_BLOCK",
    "REPO_CONTAINMENT_TMP_SINK_ENABLED", "REPO_CONTAINMENT_TMP_PATH",

    # Feature flags (injected by build_variables)
    "SE_ENABLED", "SE_BASE_DIR", "VALIDATOR_ENABLED", "REFLECTION_PAIRS_ENABLED",
    "QUALITY_PIPELINES_ENABLED", "MAX_ITERATIONS", "DEVELOPER_TIERS_ENABLED",
    "A2A_T_SIZE_LIMIT", "A2A_T_SIZE_LIMIT_TOKENS", "A2A_MAX_DEPTH",
    # Context density flag (derived from context_file.mode by build_variables, issue #540)
    "COMPACT_MODE",
    # Context-profile axis (IC-02/IC-03): resolved per provider, opt-in.
    "CONTEXT_PROFILE", "CONTEXT_PROFILE_COMPACT",

    "SPEC_PLAN_WORKFLOW_ENABLED", "SPEC_PLAN_APPROVAL_DELEGATED",
    "SPEC_PLAN_SPECS_DIR", "SPEC_PLAN_PLANS_DIR",

    "ENFORCEMENT_TIER", "GATE_ENFORCED", "GATE_PARTIAL", "GATE_ADVISORY",
    "GATE_NEUTRAL",
    "RUNTIME_GATE_PLUGIN_MODE",
    # Orchestrator snippet blocks (loaded from snippets/orchestrator/*.md by build_variables)
    "SE_MODE_BLOCK", "A2A_PROTOCOL_BLOCK", "CHECKPOINTING_BLOCK", "QUALITY_PIPELINES_BLOCK",
    "STATUS_TABLE_BLOCK", "AUTO_COMMIT_BLOCK",
    # Subagent permission policy (Feature A, injected by build_variables / the
    # per-provider bundle in subagent_permissions.py)
    "SUBAGENT_PERMISSIONS_MODE", "SUBAGENT_PERMISSIONS_STRICT",
    "SUBAGENT_PERMISSIONS_WARN", "SUBAGENT_PERMISSIONS_OFF",
    "SUBAGENT_PERMISSIONS_ENABLED", "SUBAGENT_PERMISSIONS_BLOCK",
    # Developer-tier shared blocks (loaded from snippets/developer/*.md by build_variables)
    "BROWSER_VERIFICATION_BLOCK", "LANGUAGE_BEST_PRACTICES_BLOCK",
    # Security shared blocks (loaded from snippets/security/*.md by build_variables)
    "PROMPT_INJECTION_DEFENSE_BLOCK",
    # Convention blocks (rendered from config/conventions-presets.yaml by build_variables)
    "RELEASE_VERSIONING_BLOCK", "RELEASE_CHANGELOG_BLOCK", "GIT_ISSUE_NAMING_BLOCK",
    "RELEASE_CUSTOM_CHECKLIST_BLOCK", "RELEASE_CUTOFF_BLOCK",
    # Test environments (build_test_environment_variables): the rendered block
    # and its {{#if}} gate flag
    "TEST_ENVIRONMENT_BLOCK", "TEST_ENVIRONMENTS_SET",
    # Structured release checklist (opt-in, release-checklist block)
    "RELEASE_CHECKLIST_MODE", "RELEASE_CHECKLIST_ENABLED", "RELEASE_CHECKLIST_BLOCK",
    # Issue language for feedback-created GitHub issues (issue #579)
    "ISSUE_LANGUAGE",
    # SE cascade variables (from role-defaults.yaml se_variables)
    "SE_MIN_DEPTH", "SE_MAX_DEPTH", "SE_MAX_CRITIC_ITERATIONS", "SE_MAX_PARALLEL_CELLS",
    "SE_MAX_CELLS", "cost_limit_eur",
    # SE pipeline extension (REQ-SE-01..REQ-SE-22)
    "output_persistence", "resume_pointer_path", "se_pipeline_classifier",
    "se_persistence_schema_dir",
    # Generated tables (injected by build_variables)
    "AGENT_DELEGATION_TABLE", "PROJECT_SPECIFIC_AGENTS",
    # Active-set contract (IC-17, active_set_variables); ROLE_*_ACTIVE is a
    # dynamic family (see _DYNAMIC_PREFIXES)
    "ACTIVE_ROLES",
    "PIPELINE_MATCH_TABLE", "INTENT_ROUTING_TABLE", "PIPELINE_DETAIL_BLOCKS",
    "PIPELINE_DETAILS_DIR",
    # Structured intent-routing tool definition, resolved per provider in
    # agent_sync._build_provider_vars from build_variables' provider-mapped
    # prerender (issue #264)
    "INTENT_ROUTING_TOOLS",
    # PR 4.1 / P26 (E-23): lazy routing detail-file pointer + switch. The path
    # is provider data (agents_dir sibling), resolved in agent_sync; no provider
    # literal lives in the template.
    "ROUTING_DETAILS_PATH", "ROUTING_DETAILS_ENABLED",
    # Intent-routing stage 6a: provider-relative selection file pointer and
    # the two provider gates (availability, subagent shell grant).
    "SELECTIONS_PATH", "SELECTIONS_ENABLED", "SUBAGENT_SHELL_ENABLED",
    # Intent-routing stage 6b: developer tier matrix, complexity shortcuts and
    # the provider-relative rating file pointer (IC-17).
    "DEVELOPER_MATRIX", "COMPLEXITY_DEFAULT", "COMPLEXITY_FLOOR",
    "COMPLEXITY_SHORT", "STRONGER_CRITERIA", "RATING_PATH",
    # Git-sentinel scope (issue #1307/#1335): injected per provider by
    # agent_sync._build_provider_vars from the hook-* capabilities.
    # GIT_PAYLOAD_ATTRIBUTION is a pure render flag (variant C gate), not a
    # new attribution mechanism. Registered here so --validate sees no
    # unknown/unused placeholder.
    "GIT_SENTINEL_SCOPE_BLOCK", "GIT_SENTINEL_BASH_RULE",
    "GIT_PAYLOAD_ATTRIBUTION",

    "ROUTE_INTENT_CALLABLE",
    # #1414/#1723: per-provider render flags from capability `subagent-background`.
    "SUBAGENT_BACKGROUND_ALWAYS",
    "SUBAGENT_BACKGROUND_DISPATCH",
    "SUBAGENT_BACKGROUND_SINGLE_SHOT",
    # Ask-user surface (issue #1113, IC-2): provider-scoped render flags from
    # agent_sync._build_provider_vars. Registered so --validate sees no
    # unknown/unused placeholder; the tool name/limit are provider data.
    "ASK_USER_TOOL_ENABLED", "ASK_USER_TOOL_NAME", "ASK_USER_MAX_OPTIONS",
    "ASK_USER_RELAY_ENABLED", "ASK_USER_DEFAULT_BLOCK",
    # Block-inlining variables loaded from snippets/agents/ by
    # config._load_block_snippet_variables (resolved in every sync)
    "OUTPUT_GUARD_BLOCK", "BACKGROUND_PROCESS_GUARD_BLOCK", "PARSE_INPUT_BLOCK",
    "ESCALATE_CARD_BLOCK", "CLOSING_SUMMARY_BLOCK", "REPORT_SHAPE_BLOCK",
    "USER_PROXY_BLOCK", "WORKER_ROLE_BLOCK", "USER_PROXY_CALLER_BLOCK",
    "WORKER_ROLE_ROUTER_BLOCK", "WORKER_ROLE_BULLET_BLOCK",
    # Paths
    "AGENTS_DIR",
    # Release / plugin packaging
    "PLUGIN_DIR_NAME",
    # Tmp-sink paths/env pin (injected by build_variables; was a builder
    # ratchet entry). Absolute forms are omitted for a disabled sink (AC-25).
    "TMP_SINK_PATH", "TMP_SINK_ABS_PATH", "TMP_SINK_ENV_PIN_BLOCK",
    "PYTEST_BASETEMP",

    # Artifact-locations matrix (issue #1186, T7): the core 54 ARTIFACT_* names
    # exported by config._build_artifact_variables (Spec §3.4 / plan §3.3),
    # plus the 46 #1209 gate flags listed below.
    # The two release vars ARTIFACT_ZIP_CMD / ARTIFACT_TAR_CMD are registered
    # in the Release block above and are intentionally not repeated here.
    # Register here — the builder ratchet is shrink-only and must not take
    # new entries. 13 non-SE _DIR
    "ARTIFACT_SPECS_DIR", "ARTIFACT_PLANS_DIR", "ARTIFACT_CONCEPTS_DIR",
    "ARTIFACT_SPIKES_DIR", "ARTIFACT_REVIEWS_DIR", "ARTIFACT_AUDITS_DIR",
    "ARTIFACT_ANALYSIS_DIR", "ARTIFACT_REPORTS_DIR", "ARTIFACT_ADR_DIR",
    "ARTIFACT_TRACEABILITY_DIR", "ARTIFACT_RUNBOOKS_DIR",
    "ARTIFACT_SCRATCH_DIR", "ARTIFACT_STATE_DIR",
    # 9 SE cell-class _DIR
    "ARTIFACT_SE_REQUIREMENTS_DIR", "ARTIFACT_SE_ARCHITECTURE_DIR",
    "ARTIFACT_SE_DECOMPOSITION_DIR", "ARTIFACT_SE_INTERFACES_DIR",
    "ARTIFACT_SE_IMPLEMENTATION_DIR", "ARTIFACT_SE_TESTPLAN_DIR",
    "ARTIFACT_SE_VALIDATION_DIR", "ARTIFACT_SE_VERIFICATION_DIR",
    "ARTIFACT_SE_DECISIONS_DIR",
    # 4 derived SE projection _DIR + 1 root (alias SE_BASE_DIR)
    "ARTIFACT_SE_REVIEWS_DIR", "ARTIFACT_SE_REPORTS_DIR",
    "ARTIFACT_SE_ADR_DIR", "ARTIFACT_SE_TRACEABILITY_DIR",
    "ARTIFACT_SE_ROOT",
    # 4 project-docs _FILE
    "ARTIFACT_ARCHITECTURE_FILE", "ARTIFACT_CODEBASE_OVERVIEW_FILE",
    "ARTIFACT_REQUIREMENTS_FILE", "ARTIFACT_ISSUE_LABELS_FILE",
    # 23 _MODE (one per class)
    "ARTIFACT_SPECS_MODE", "ARTIFACT_PLANS_MODE", "ARTIFACT_CONCEPTS_MODE",
    "ARTIFACT_SPIKES_MODE", "ARTIFACT_REVIEWS_MODE", "ARTIFACT_AUDITS_MODE",
    "ARTIFACT_ANALYSIS_MODE", "ARTIFACT_REPORTS_MODE", "ARTIFACT_ADR_MODE",
    "ARTIFACT_TRACEABILITY_MODE", "ARTIFACT_RUNBOOKS_MODE",
    "ARTIFACT_SCRATCH_MODE", "ARTIFACT_STATE_MODE",
    "ARTIFACT_PROJECT_DOCS_MODE", "ARTIFACT_SE_REQUIREMENTS_MODE",
    "ARTIFACT_SE_ARCHITECTURE_MODE", "ARTIFACT_SE_DECOMPOSITION_MODE",
    "ARTIFACT_SE_INTERFACES_MODE", "ARTIFACT_SE_IMPLEMENTATION_MODE",
    "ARTIFACT_SE_TESTPLAN_MODE", "ARTIFACT_SE_VALIDATION_MODE",
    "ARTIFACT_SE_VERIFICATION_MODE", "ARTIFACT_SE_DECISIONS_MODE",
    # #1209 / SPEC-artifact-mode-gating-2026-11-20 §3.4 (Entscheidung 56):
    # 46 derived template-gate flags (2 per class), produced by
    # config._build_artifact_variables from the resolved class mode. They must
    # be registered here — the shrink-only ratchet must not absorb them.
    "ARTIFACT_SPECS_MODE_FILES", "ARTIFACT_SPECS_MODE_INLINE",
    "ARTIFACT_PLANS_MODE_FILES", "ARTIFACT_PLANS_MODE_INLINE",
    "ARTIFACT_CONCEPTS_MODE_FILES", "ARTIFACT_CONCEPTS_MODE_INLINE",
    "ARTIFACT_SPIKES_MODE_FILES", "ARTIFACT_SPIKES_MODE_INLINE",
    "ARTIFACT_REVIEWS_MODE_FILES", "ARTIFACT_REVIEWS_MODE_INLINE",
    "ARTIFACT_AUDITS_MODE_FILES", "ARTIFACT_AUDITS_MODE_INLINE",
    "ARTIFACT_ANALYSIS_MODE_FILES", "ARTIFACT_ANALYSIS_MODE_INLINE",
    "ARTIFACT_REPORTS_MODE_FILES", "ARTIFACT_REPORTS_MODE_INLINE",
    "ARTIFACT_ADR_MODE_FILES", "ARTIFACT_ADR_MODE_INLINE",
    "ARTIFACT_TRACEABILITY_MODE_FILES", "ARTIFACT_TRACEABILITY_MODE_INLINE",
    "ARTIFACT_RUNBOOKS_MODE_FILES", "ARTIFACT_RUNBOOKS_MODE_INLINE",
    "ARTIFACT_SCRATCH_MODE_FILES", "ARTIFACT_SCRATCH_MODE_INLINE",
    "ARTIFACT_STATE_MODE_FILES", "ARTIFACT_STATE_MODE_INLINE",
    "ARTIFACT_PROJECT_DOCS_MODE_FILES", "ARTIFACT_PROJECT_DOCS_MODE_INLINE",
    "ARTIFACT_SE_REQUIREMENTS_MODE_FILES",
    "ARTIFACT_SE_REQUIREMENTS_MODE_INLINE",
    "ARTIFACT_SE_ARCHITECTURE_MODE_FILES",
    "ARTIFACT_SE_ARCHITECTURE_MODE_INLINE",
    "ARTIFACT_SE_DECOMPOSITION_MODE_FILES",
    "ARTIFACT_SE_DECOMPOSITION_MODE_INLINE",
    "ARTIFACT_SE_INTERFACES_MODE_FILES",
    "ARTIFACT_SE_INTERFACES_MODE_INLINE",
    "ARTIFACT_SE_IMPLEMENTATION_MODE_FILES",
    "ARTIFACT_SE_IMPLEMENTATION_MODE_INLINE",
    "ARTIFACT_SE_TESTPLAN_MODE_FILES", "ARTIFACT_SE_TESTPLAN_MODE_INLINE",
    "ARTIFACT_SE_VALIDATION_MODE_FILES", "ARTIFACT_SE_VALIDATION_MODE_INLINE",
    "ARTIFACT_SE_VERIFICATION_MODE_FILES",
    "ARTIFACT_SE_VERIFICATION_MODE_INLINE",
    "ARTIFACT_SE_DECISIONS_MODE_FILES", "ARTIFACT_SE_DECISIONS_MODE_INLINE",
})

# ---------------------------------------------------------------------------
# Consumer-only variables (#1476)
# ---------------------------------------------------------------------------
# Variables that ARE produced (a builder/provider bundle assigns them) but are
# deliberately rendered by **no** template. They stay in ``_BUILTIN_VARS`` so
# the builder-side check and ``check_placeholders`` keep accepting the producer,
# but they must never become a template *consumer*: that would silently push a
# provider-scoped value into a shared artifact -- exactly what #1427 removed
# from the shared ``lifecycle-tasks`` rule.
#
# The mapping records the producers (repo-relative source of the assignment) so
# ``--validate`` can fail when one disappears: a variable with no consumer AND
# no producer is dead weight, not a contract. Shrink-only, like the two
# ``*_RATCHET`` sets below -- new entries need an explicit decision.
_CONSUMER_ONLY_VARS: dict[str, frozenset[str]] = {
    "PENDING_TASKS_FILE": frozenset({
        # Context render: the shared per-provider bundle (and its join for a
        # physically shared context file).
        "scripts/lib/context.py",
        # Per-provider agent bundle (same mapping that carries EXTENSION_DIR).
        "scripts/lib/agent_sync.py",
        # Rule render seam (`_merged_rule_vars`).
        "scripts/lib/rules.py",
    }),
}

#: Roots scanned for a consumer of a consumer-only variable.
_CONSUMER_SCAN_GLOBS: tuple[str, ...] = (
    "agents/*/*.md",
    "rules/*/*.md",
    "snippets/*/*.md",
    "commands/*/*.md",
    "templates/**/*.md",
    "standalone/**/*.md",
)

# ---------------------------------------------------------------------------
# Unreferenced standard variables (#1766)
# ---------------------------------------------------------------------------
# Framework-standard variables that are registered/documented as project
# variables but have **no** template consumer and no builder or runtime reader.
# Setting one in project.yaml is a silent no-op: the value reaches no
# generated artifact. They stay in ``_BUILTIN_VARS`` for backward compatibility
# (existing consumer configs keep resolving without ``placeholders.unknown``);
# this mapping is the explicit "deprecated / unreferenced" mark.
#
# ``--validate`` / ``consistency-check.py`` emit ``placeholders.unreferenced``
# (WARNING) when one is set in a project config. The registry is shrink-only:
# wiring a variable into a template must remove it here, or
# ``check_unreferenced_std_vars`` fails with an ERROR.
_UNREFERENCED_STD_VARS: dict[str, str] = {
    "APP_URL": "Docker/deployment variable without a template consumer",
    "APP_USER": "Docker/deployment variable without a template consumer",
    "APT_PACKAGES": "Docker/test-environment variable without a template consumer",
    "BASE_IMAGE": "Docker variable without a template consumer",
    "BINARY_NAME": "Release/test variable without a template consumer",
    "BINARY_URL": "Release/test variable without a template consumer",
    "CODE_QUALITY_RULES": (
        "no template renders it (content is lost; use CODE_CONVENTIONS or "
        "EXTRA_DONTS instead)"
    ),
    "DEFAULT_TEST_COMMAND": "test-environment variable without a template consumer",
    "E2E_ENV_VARS": "E2E/test variable without a template consumer",
    "E2E_TEST_COMMAND": "E2E/test variable without a template consumer",
    "INSTALL_COMMAND": "test-environment variable without a template consumer",
    "LOCKFILE": "test-environment variable without a template consumer",
    "PORT": "Docker variable without a template consumer (use PRIMARY_PORT)",
    "SMOKE_TEST_COMMAND": "test-environment variable without a template consumer",
    "STARTUP_CREDENTIALS": "Docker variable without a template consumer",
    "TEST_APT_PACKAGES": "test-environment variable without a template consumer",
    "TEST_BASE_IMAGE": "test-environment variable without a template consumer",
    "TEST_BINARY_INSTALL": "test-environment variable without a template consumer",
    "VOLUME_NAME": "Docker variable without a template consumer",
}

#: Files scanned when deciding whether a variable has a real consumer.
_REFERENCE_SCAN_GLOBS: tuple[str, ...] = (
    "agents/**/*.md",
    "rules/**/*.md",
    "snippets/**/*.md",
    "commands/**/*.md",
    "templates/**/*",
    "hooks/**/*",
    "standalone/**/*.md",
)

#: ``{{VAR}}`` and conditionals ``{{#if VAR}}`` / ``{{#unless VAR}}``. Escaped
#: examples (``{{%VAR%}}``) are not consumers: sync.py renders them literally.
_VARIABLE_REF_RE = re.compile(
    r"\{\{(?!%)\s*(?:#(?:if|unless)\s+)?([A-Za-z0-9_.]+)"
)

#: Fallback provider roots when ``config/ai-providers.yaml`` is unreadable
#: (partial fixture roots). The live set is derived from the registry
#: (:func:`_provider_roots`) so a newly registered provider is covered; this
#: tuple only keeps a config-absent checkout checked against today's providers.
_PROVIDER_ROOT_FALLBACK: tuple[str, ...] = (
    ".claude", ".gemini", ".opencode", ".agents", ".continue", ".github",
    ".mammouth", ".codex", ".zcode", ".kimi-code",
)

_CONSUMER_ONLY_CHECK = "placeholders.consumer-only"

# Placeholder families resolved downstream, not by build_variables():
# PAL_* by the DelegationSyntaxEngine, PIPELINE_*_BLOCK by inject_pipeline_blocks(),
# SKILL_* by the skills layer (scripts/lib/skills.py:502-509, wrapper variables),
# MCP_GUARDRAILS_LIST at runtime (scripts/lib/rules.py:248 and
# scripts/lib/context.py:1761).
_DYNAMIC_PREFIXES: tuple[re.Pattern, ...] = (
    re.compile(r'^PAL_[A-Z0-9_]+$'),
    re.compile(r'^SKILL_[A-Z0-9_]+$'),
    re.compile(r'^MCP_GUARDRAILS_LIST$'),
    re.compile(r'^ROLE_[A-Z0-9_]+_ACTIVE$'),
    re.compile(r'^PIPELINE_[A-Z0-9_]+_(BLOCK|PROVIDER_BLOCKS)$'),
    re.compile(r'^PR_VARS\.[A-Za-z0-9_]+$'),
)

# Known common typos: wrong_name → correct_name
_KNOWN_TYPOS: dict[str, str] = {
    "DOCS_LANGAUGE": "DOCS_LANGUAGE",
    "INTERNAL_DOCS_LANGAUGE": "INTERNAL_DOCS_LANGUAGE",
    "COMUNICATON_LANGUAGE": "COMMUNICATION_LANGUAGE",
    "PROJECT_CONTEX": "PROJECT_CONTEXT",
    "AGENT_META_VESION": "AGENT_META_VERSION",
    "DOD_REQ_TRACEABILTY": "DOD_REQ_TRACEABILITY",
    "EXTENTION_DIR": "EXTENSION_DIR",
    "PREFX": "PREFIX",
}

_PLACEHOLDER_RE = re.compile(r'\{\{([A-Z0-9_]+)\}\}')


def check_placeholders(path: Path, content: str, agent_meta_root: Path,
                        extra_vars: set[str] | None = None) -> list[Finding]:
    """Check {{VAR}} placeholders in an agent template."""
    findings = []
    rel = _rel(path, agent_meta_root)
    known = _BUILTIN_VARS | (extra_vars or set())

    # Strip frontmatter before scanning
    body = re.sub(r'^---.*?---\s*\n', '', content, count=1, flags=re.DOTALL)

    # Strip fenced code blocks (``` ... ```) to avoid false positives on documented examples
    body = re.sub(r'```.*?```', '', body, flags=re.DOTALL)
    # Strip inline code (`...`) as well
    body = re.sub(r'`[^`\n]+`', '', body)

    seen: set[str] = set()
    for match in _PLACEHOLDER_RE.finditer(body):
        var = match.group(1)
        if var in seen:
            continue
        seen.add(var)

        # Check for known typos first
        if var in _KNOWN_TYPOS:
            findings.append(Finding(
                Severity.ERROR, "placeholders.typo", rel,
                f"Placeholder '{{{{{var}}}}}' looks like a typo.",
                f"Did you mean '{{{{{_KNOWN_TYPOS[var]}}}}}' ?",
            ))
        elif var not in known and not any(p.match(var) for p in _DYNAMIC_PREFIXES):
            findings.append(Finding(
                Severity.WARNING, "placeholders.unknown", rel,
                f"Placeholder '{{{{{var}}}}}' is not a known built-in variable.",
                "Add it to project.yaml variables: section, or check for a typo.",
            ))
    return findings


def load_project_vars(agent_meta_root: Path) -> set[str]:
    """Load variable names from .meta-config/project.yaml variables section.

    Canonical single-file loader (Issue #479), fail-soft: absent/malformed
    file or missing PyYAML yields no variables (former broad-except behavior).
    """
    config_path = agent_meta_root / ".meta-config" / "project.yaml"
    data = load_yaml_file(config_path, on_error="default", default={})
    return set((data.get("variables") or {}).keys())


def _rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return str(path)


def _read_template(
    path: Path, root: Path, check: str, findings: list[Finding],
) -> Optional[str]:
    """Read one template file; an unreadable file is skipped with a WARNING.

    The template scans themselves are ERROR-only, but one file that cannot be
    read at all (permissions, broken encoding, a directory named ``*.md``)
    must not abort the whole consistency run: it becomes one WARNING and the
    remaining templates stay checked.
    """
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        findings.append(Finding(
            Severity.WARNING, check, _rel(path, root),
            f"unreadable template skipped: {exc}",
            "Fix the file encoding/permissions; its placeholders stay unchecked.",
        ))
        return None


# --- IC-32 placeholders.builder-known-set (AC-66) -------------------------
# A builder maps (config, agent_meta_root, project_root) -> {VAR: value}.
# Extension point: 0b.1 appends ``active_set_variables``, Phase 2 appends
# ``resolve_context_profile``; the derived set follows this list automatically.
Builder = Callable[[dict, Path, Optional[Path]], dict]


def _build_variables_builder(config: dict, agent_meta_root: Path,
                             project_root: Optional[Path] = None) -> dict:
    from ..config import build_variables
    return build_variables(config, agent_meta_root, project_root)[0]


def active_set_variables_builder(config: dict, agent_meta_root: Path,
                                 project_root: Optional[Path] = None) -> dict:
    """Wrap IC-17 ``active_set_variables`` in the builder signature."""
    from ..active_set import active_set_variables, compute_active_set
    return active_set_variables(compute_active_set(
        config, agent_meta_root, project_root or agent_meta_root, warn_sink=[]))


BUILDERS: list[Builder] = [_build_variables_builder, active_set_variables_builder]

# Builder variables resolved per pipeline name (config-dependent family).
# Boundary: any PIPELINE_<NAME>_(ENABLED|DESCRIPTION|STAGES) matches, whether
# or not <NAME> is a configured pipeline; a typo in <NAME> is not detected.
_BUILDER_FAMILIES: tuple[re.Pattern, ...] = (
    re.compile(r'^PIPELINE_[A-Z0-9_]+_(ENABLED|DESCRIPTION|STAGES)$'),
)

# Ratchet (shrink only): builder variables that predate this check and are not
# in _BUILTIN_VARS. New builder variables must be registered, not added here.
_UNREGISTERED_BUILDER_RATCHET: frozenset[str] = frozenset({
    "AGENT_HINTS_CLAUDE", "AGENT_LOCATIONS", "DEVELOPER_SNIPPETS_PATH_SET",
    "DEV_STACK_START_SET", "EFFORT_ESTIMATOR_ENABLED", "KNOWLEDGE_BUNDLE_PATH",
    "KNOWLEDGE_ENGINE_ENABLED", "KNOWLEDGE_SCHEMA_PATH", "KNOWLEDGE_SOURCES_DIR",
    "KNOWLEDGE_WIKI_DIR", "NATIVE_EXTENSIONS_ENABLED",
    "NATIVE_EXTENSIONS_WHITELIST_ACTIVE", "NATIVE_EXTENSIONS_WHITELIST_TABLE",
    "ORCH_MODE_ADVISORY", "ORCH_MODE_DISABLED", "ORCH_MODE_MAIN_CHAT",
    "ORCH_MODE_STRICT", "PROGRESS_CHAT_PUSH_ENABLED", "PROVIDER_ROUTING",
    "TESTER_SNIPPETS_PATH_SET", "WEB_PROJECT_ENABLED",
})

# Builder-internal keys (raw data, not template placeholders), filtered from
# the builder output in addition to every key with a leading underscore.
_BUILDER_INTERNAL_KEYS: frozenset[str] = frozenset({"active_agents", "active_agents_table"})

# Ratchet (shrink only): template placeholders neither builder-derived nor
# registered. SKILL_* and MCP_GUARDRAILS_LIST are covered by _DYNAMIC_PREFIXES.
# Emptied by issue #983: TECH_STACK is a builder-derived project variable (see
# _BUILTIN_VARS), AGENT_RULES / EXTERNAL_DOCS_LANGUAGE were reference examples
# in the non-deployable agents/1-generic/_reference-agent.md and are escaped
# there ({{%VAR%}} renders literally). Nothing may be added back.
_UNKNOWN_TEMPLATE_RATCHET: frozenset[str] = frozenset()


def derive_builder_vars(agent_meta_root: Path) -> set[str]:
    """Run all BUILDERS on an empty config and return the produced keys,
    minus builder internals (leading underscore, _BUILDER_INTERNAL_KEYS)."""
    keys: set[str] = set()
    for builder in BUILDERS:
        keys |= set(builder({}, agent_meta_root, None))
    return {k for k in keys
            if not k.startswith("_") and k not in _BUILDER_INTERNAL_KEYS}


def _is_family(var: str) -> bool:
    return (any(p.match(var) for p in _DYNAMIC_PREFIXES)
            or any(p.match(var) for p in _BUILDER_FAMILIES))


def check_builder_known_set(agent_meta_root: Path) -> list[Finding]:
    """ERROR for builder variables missing from the registered set and for
    template placeholders not supplied by any builder (source repo only).

    Reading: the builder output is compared against _BUILTIN_VARS, the
    project variables and the ratchet (otherwise the check would be
    tautological: the builder validated against itself). Template
    placeholders must be in the builder output or the registered set.
    Scope: agents/*/*.md, rules/*/*.md, snippets/*/*.md."""
    findings: list[Finding] = []
    check = "placeholders.builder-known-set"
    derived = derive_builder_vars(agent_meta_root)
    registered = (_BUILTIN_VARS | _UNREGISTERED_BUILDER_RATCHET
                  | load_project_vars(agent_meta_root))
    for var in sorted(derived):
        if var in registered or _is_family(var):
            continue
        findings.append(Finding(
            Severity.ERROR, check, "scripts/lib/consistency/placeholders.py",
            f"Builder variable '{var}' is not in the known placeholder set.",
            "Add it to _BUILTIN_VARS (and the CLAUDE.md variables table).",
        ))
    known = derived | registered
    for pattern in ("agents/*/*.md", "rules/*/*.md", "snippets/*/*.md"):
        for path in sorted(agent_meta_root.glob(pattern)):
            body = _read_template(path, agent_meta_root, check, findings)
            if body is None:
                continue
            body = re.sub(r'```.*?```', '', body, flags=re.DOTALL)
            body = re.sub(r'`[^`\n]+`', '', body)
            for var in sorted(set(_PLACEHOLDER_RE.findall(body))):
                if (var in known or var in _UNKNOWN_TEMPLATE_RATCHET
                        or var in _KNOWN_TYPOS or _is_family(var)):
                    continue
                findings.append(Finding(
                    Severity.ERROR, check, _rel(path, agent_meta_root),
                    f"Placeholder '{{{{{var}}}}}' is not supplied by any variable builder.",
                    "Provide it from a builder in BUILDERS or fix the name.",
                ))
    return findings


# #1198: single-brace form of a known variable (e.g. ``{SE_BASE_DIR}``) is never
# substituted by sync.py; it silently ships literally. Runtime placeholders
# (``{parent_path}``, ``{FolderName}``) are not in the known set and stay silent.
_SINGLE_BRACE_RE = re.compile(r'(?<![{$])\{([A-Z][A-Z0-9_]*)\}(?!\})')


def check_single_brace_known_vars(agent_meta_root: Path) -> list[Finding]:
    """ERROR for ``{KNOWN_VAR}`` (single brace) in template roots.

    Scope: agents/*/*.md, rules/*/*.md, templates/**/*.md; code spans and
    fenced blocks are ignored (documented examples)."""
    findings: list[Finding] = []
    known = _BUILTIN_VARS | load_project_vars(agent_meta_root)
    check = "placeholders.single-brace"
    paths = [p for pat in ("agents/*/*.md", "rules/*/*.md")
             for p in agent_meta_root.glob(pat)]
    paths += agent_meta_root.glob("templates/**/*.md")
    for path in sorted(set(paths)):
        body = _read_template(path, agent_meta_root, check, findings)
        if body is None:
            continue
        body = re.sub(r'```.*?```', '', body, flags=re.DOTALL)
        body = re.sub(r'`[^`\n]+`', '', body)
        for var in sorted(set(_SINGLE_BRACE_RE.findall(body)) & known):
            findings.append(Finding(
                Severity.ERROR, check, _rel(path, agent_meta_root),
                f"Known variable '{{{var}}}' uses single braces and is never substituted.",
                f"Write '{{{{{var}}}}}'.",
            ))
    return findings


# --- #1476 consumer-only guard (bidirectional, shrink-only) ------------------
def _provider_roots(agent_meta_root: Path) -> tuple[str, ...]:
    """First path segments of every root ``config/ai-providers.yaml`` declares.

    Derived from the registry (the same loader the other consistency modules
    use) so a newly registered provider is covered without touching this file;
    a checkout without the registry -- e.g. a partial fixture root -- falls back
    to the static tuple. The first segment is what the render can be scanned
    for: ``.github/copilot/`` and Copilot's ``.github/skills`` both live below
    ``.github``.
    """
    data = load_yaml_file(agent_meta_root / "config" / "ai-providers.yaml",
                          on_error="default", default={}) or {}
    providers = data.get("providers") if isinstance(data.get("providers"), dict) else {}
    roots: set[str] = set()
    for provider in providers.values():
        if not isinstance(provider, dict):
            continue
        values: list[str] = []
        for key in ("provider_root_dirs", "agents_dir", "skills_dir"):
            raw = provider.get(key)
            values.extend(v for v in (raw if isinstance(raw, list) else [raw])
                          if isinstance(v, str))
        for value in values:
            first = value.replace("\\", "/").strip().strip("/").split("/")[0]
            if first and first not in (".", ".."):
                roots.add(first)
    return tuple(sorted(roots)) if roots else _PROVIDER_ROOT_FALLBACK


def _provider_root_globs(agent_meta_root: Path) -> tuple[str, ...]:
    """Render-scan patterns for the provider roots of one checkout."""
    return tuple("{}/**/*.md".format(root) for root in _provider_roots(agent_meta_root))


def _consuming_files(agent_meta_root: Path, var: str) -> list[Path]:
    """Files below the template and provider roots that *render* ``var``.

    Code spans and fenced blocks are deliberately NOT skipped here (unlike
    ``check_placeholders``): the substitution engine is textual, so a token
    inside backticks is rendered exactly like any other. An escaped
    ``{{%VAR%}}`` example does not match the token and stays inert by itself.
    """
    token = "{{" + var + "}}"
    roots = _CONSUMER_SCAN_GLOBS + _provider_root_globs(agent_meta_root)
    matches: list[Path] = []
    for pattern in roots:
        for path in sorted(agent_meta_root.glob(pattern)):
            if not path.is_file():
                continue
            try:
                body = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if token in body:
                matches.append(path)
    return matches


def check_consumer_only_vars(agent_meta_root: Path) -> list[Finding]:
    """ERROR for consumer-only variables without their contract (#1476).

    Two directions, both fail-closed:

    * a template (or rendered provider artifact) that starts consuming a
      consumer-only variable -- it would silently render a provider-scoped
      value into a possibly shared artifact, undoing #1427;
    * a consumer-only variable whose producers all disappeared -- it is then
      neither produced nor consumed, so the entry is stale and must be removed
      explicitly rather than kept as an unproven capability.

    Shrink-only in the same sense as ``_UNREGISTERED_BUILDER_RATCHET`` and
    ``_UNKNOWN_TEMPLATE_RATCHET``: nothing new may be absorbed silently.
    """
    findings: list[Finding] = []
    for var, producers in sorted(_CONSUMER_ONLY_VARS.items()):
        consumers = _consuming_files(agent_meta_root, var)
        for path in consumers:
            findings.append(Finding(
                Severity.ERROR, _CONSUMER_ONLY_CHECK, _rel(path, agent_meta_root),
                f"Consumer-only variable '{{{{{var}}}}}' is rendered here.",
                "No template may render it (it carries a provider-scoped path). "
                "Point at the per-provider extension file instead, or remove the "
                "variable from _CONSUMER_ONLY_VARS if the render is intended.",
            ))
        # The producer side is only decidable on a full checkout: a partial
        # fixture root legitimately carries no scripts/lib. Scanning it there
        # would report every entry as orphaned.
        if consumers or not (agent_meta_root / "scripts" / "lib").is_dir():
            continue
        live = [rel for rel in producers if (agent_meta_root / rel).is_file()
                and var in (agent_meta_root / rel).read_text(encoding="utf-8")]
        if not live:
            findings.append(Finding(
                Severity.ERROR, _CONSUMER_ONLY_CHECK,
                "scripts/lib/consistency/placeholders.py",
                f"Consumer-only variable '{{{{{var}}}}}' has no live producer "
                f"left (expected one of: {', '.join(sorted(producers))}).",
                "Restore the producer, or delete the _CONSUMER_ONLY_VARS entry.",
            ))
    return findings


# --- #1766 unreferenced standard variables -----------------------------------
_UNREFERENCED_CHECK = "placeholders.unreferenced"
_UNREFERENCED_REGISTRY_CHECK = "placeholders.unreferenced-registry"


def _runtime_reader_keys(agent_meta_root: Path) -> set[str]:
    """Reader keys from the runtime config-reader registry (fail-soft)."""
    path = agent_meta_root / "config" / "runtime-config-readers.yaml"
    data = load_yaml_file(path, on_error="default", default={})
    if not isinstance(data, dict):
        return set()
    keys: set[str] = set()
    for entry in data.get("readers") or []:
        if isinstance(entry, dict):
            key = entry.get("key")
            if isinstance(key, str) and key:
                keys.add(key)
    return keys


def _runtime_reader_covers(reader_keys: set[str], key: str) -> bool:
    """True when a registered runtime reader consumes ``key`` (prefix-aware)."""
    for reader_key in reader_keys:
        if reader_key in (key, "variables." + key):
            return True
        if reader_key.startswith(key + ".") or reader_key.startswith(
                "variables." + key + "."):
            return True
    return False


def referenced_variables(agent_meta_root: Path,
                         project_root: Path | None = None) -> set[str]:
    """Variable names referenced by a template, rule, command, snippet or hook.

    Scans the framework render sources plus project role templates
    (``.meta-config/agents``). Escaped ``{{%VAR%}}`` examples do not count.
    """
    roots = [agent_meta_root]
    if project_root is not None and Path(project_root) != agent_meta_root:
        roots.append(Path(project_root))
    names: set[str] = set()
    for root in roots:
        paths: list[Path] = []
        for pattern in _REFERENCE_SCAN_GLOBS:
            paths.extend(sorted(root.glob(pattern)))
        paths.extend(sorted((root / ".meta-config" / "agents").glob("**/*.md")))
        for path in paths:
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            names.update(_VARIABLE_REF_RE.findall(text))
    return names


def check_unreferenced_std_vars(agent_meta_root: Path) -> list[Finding]:
    """ERROR when the unreferenced-variable registry drifts (#1766).

    Every entry must still be a registered builtin and must not have gained a
    consumer or a runtime reader. Shrink-only: wiring a variable into a
    template requires deleting its registry entry in the same change.
    """
    findings: list[Finding] = []
    refs = referenced_variables(agent_meta_root)
    readers = _runtime_reader_keys(agent_meta_root)
    where = "scripts/lib/consistency/placeholders.py"
    for var in sorted(_UNREFERENCED_STD_VARS):
        if var not in _BUILTIN_VARS:
            findings.append(Finding(
                Severity.ERROR, _UNREFERENCED_REGISTRY_CHECK, where,
                f"Unreferenced-variable entry '{var}' is not in _BUILTIN_VARS.",
                "Add it to _BUILTIN_VARS or remove the stale registry entry.",
            ))
        if var in refs or _runtime_reader_covers(readers, var):
            findings.append(Finding(
                Severity.ERROR, _UNREFERENCED_REGISTRY_CHECK, where,
                f"Variable '{var}' is now consumed but still marked unreferenced.",
                "Remove it from _UNREFERENCED_STD_VARS; the mark must stay shrink-only.",
            ))
    return findings


def check_unreferenced_variables(agent_meta_root: Path,
                                 config: dict | None = None,
                                 project_root: Path | None = None) -> list[Finding]:
    """WARNING for every configured variable that no template/reader consumes.

    A variable set under ``variables:`` in project.yaml that appears in no
    template (agents, rules, templates, snippets, commands, hooks, standalone,
    project role templates) and is read by no runtime reader has no effect on
    generated output. The warning names the key and value length, never the
    value (it may be a credential).
    """
    base = Path(project_root) if project_root is not None else agent_meta_root
    if config is None:
        config = load_yaml_file(
            base / ".meta-config" / "project.yaml",
            on_error="default", default={},
        )
    variables = config.get("variables") if isinstance(config, dict) else None
    if not isinstance(variables, dict):
        return []
    refs = referenced_variables(agent_meta_root, project_root=project_root)
    readers = _runtime_reader_keys(agent_meta_root)
    findings: list[Finding] = []
    for key in sorted(variables, key=str):
        value = variables[key]
        if value is None:
            continue
        key_str = str(key)
        if key_str in refs or _runtime_reader_covers(readers, key_str):
            continue
        reason = _UNREFERENCED_STD_VARS.get(key_str)
        message = (
            f"Variable 'variables.{key_str}' is referenced by no template or "
            f"runtime reader -- setting it has no effect on generated output "
            f"(value length {len(str(value))})."
        )
        if reason:
            message += f" Known unreferenced standard variable: {reason}."
            suggestion = (
                f"Remove variables.{key_str} from project.yaml; it is a "
                "deprecated/unreferenced standard variable and no template "
                "renders it."
            )
        else:
            suggestion = (
                f"Remove variables.{key_str} from project.yaml, or reference "
                f"{{{{{key_str}}}}} from a template."
            )
        findings.append(Finding(
            Severity.WARNING, _UNREFERENCED_CHECK,
            ".meta-config/project.yaml", message, suggestion,
        ))
    return findings
