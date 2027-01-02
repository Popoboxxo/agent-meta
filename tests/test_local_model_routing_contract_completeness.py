"""Contract completeness and final verification (PLAN task-19).

Covers AC 5, AC 19, AC 21, AC 34, AC 46, AC 50, AC 51, AC 53, AC 63, AC 66
and AC 67-96 of SPEC-local-model-routing (IC-1..IC-8, D1-D11):

* every new public config key has a schema entry, a resolver/validator/
  consistency/admin anchor and a test exercising it (matrices + helper);
* every IC-3/IC-4 error, warning and check ID is implemented and exercised;
* OMR freeze, provider-agnostic scans, capability baseline, tier_override
  rejection, dependency budget and ``_resolve_max_parallel`` stay unchanged;
* D11 defaults matrix, soft Convention boundary, D10 no-persistence/no-config-
  write/no-envelope-field invariants, the three documented BC-exception golden
  scope (AC 64/77/88), AC 63 default-1 propagation and out-of-scope guards.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import inspect
import json
import re
import sys
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parent.parent
for _path in (_REPO_ROOT, _REPO_ROOT / "scripts"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from lib import config as config_lib  # noqa: E402
from lib import standalone as standalone_mod  # noqa: E402
from lib import variables as variables_mod  # noqa: E402
from lib.consistency import model_routing as mr  # noqa: E402
from lib.consistency import placeholders as placeholders_mod  # noqa: E402
from lib.consistency.spec_plan import _resolve_max_parallel  # noqa: E402
from lib.delegation_syntax import DelegationSyntaxEngine  # noqa: E402
from lib.model_resolution import (  # noqa: E402
    _model_range_clamp_applies,
    _SPAWN_SOURCE_CLASSES,
    _SPAWN_TIER_ALIASES,
    _SPAWN_TIER_CLASSES,
    UNCLASSIFIED_SPAWN_CLASS,
    classify_spawn_class,
    resolve_local_delegation,
    resolve_local_workers,
)
from lib.tier_mapping import _KNOWN_TIERS, _TIER_SEQUENCE  # noqa: E402

_PROJECT_SCHEMA = "config/project-config.schema.json"
_PROVIDER_SCHEMA = "schemas/provider-entry.schema.json"
_A2A_SCHEMA = "schemas/a2a-handoff.schema.json"

_ORCH = ("properties", "orchestrator", "properties")
_PROVIDER = _ORCH + ("provider-overrides", "additionalProperties", "properties")
_LOCAL_DELEGATION = _ORCH + ("local-delegation", "properties")
_PROVIDER_LOCAL_DELEGATION = _PROVIDER + ("local-delegation", "properties")
_DELEGATION = _ORCH + ("delegation", "properties")
_SPAWN_LIMITS = _DELEGATION + ("spawn-limits", "properties")

_SPAWN_CLASSES = (
    "local", "free", "preferred",
    "nano", "fast", "balanced", "powerful", "max", "ultra",
)
_SPAWN_DEFAULTS = {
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

_CHANGED_PY_MODULES = (
    "scripts/lib/model_resolution.py",
    "scripts/lib/roles.py",
    "scripts/lib/config.py",
    "scripts/lib/variables.py",
    "scripts/lib/consistency/placeholders.py",
    "scripts/lib/standalone.py",
    "scripts/lib/agent_sync.py",
    "scripts/lib/consistency/model_routing.py",
    "scripts/lib/delegation_syntax.py",
    "scripts/admin-server.py",
)

# ---------------------------------------------------------------------------
# Key contract matrix (schema entry + implementation anchors + test anchor)
# ---------------------------------------------------------------------------

_KEY_CONTRACT_MATRIX = (
    {
        "key": "orchestrator.ignore-local",
        "schema": [
            ("project", _ORCH + ("ignore-local",)),
            ("project", _PROVIDER + ("ignore-local",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", "ignore-local"),
            ("scripts/lib/config.py", "ignore-local"),
            ("scripts/lib/consistency/model_routing.py", "ignore-local"),
            ("docs/ui/admin-ui.html", "ignore-local"),
        ],
        "tests": [
            ("tests/test_local_model_routing_resolver.py", "ignore-local"),
            ("tests/test_local_model_routing_validation.py", "ignore-local"),
            ("tests/test_local_model_routing_admin_ui.py", "ignore-local"),
        ],
    },
    {
        "key": "orchestrator.allow-local-for-security",
        "schema": [
            ("project", _ORCH + ("allow-local-for-security",)),
            ("project", _PROVIDER + ("allow-local-for-security",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", "allow-local-for-security"),
            ("scripts/lib/config.py", "allow-local-for-security"),
            ("scripts/lib/consistency/model_routing.py", "allow-local-for-security"),
            ("docs/ui/admin-ui.html", "allow-local-for-security"),
        ],
        "tests": [
            ("tests/test_local_model_routing_resolver.py", "allow-local-for-security"),
            ("tests/test_local_model_routing_validation.py", "allow-local-for-security"),
            ("tests/test_local_model_routing_admin_ui.py", "allow-local-for-security"),
        ],
    },
    {
        "key": "orchestrator.local-delegation",
        "schema": [
            ("project", _ORCH + ("local-delegation",)),
            ("project", _PROVIDER + ("local-delegation",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", "local-delegation"),
            ("scripts/lib/config.py", "local-delegation"),
            ("scripts/lib/consistency/model_routing.py", "local-delegation"),
            ("docs/ui/admin-ui.html", "local-delegation"),
        ],
        "tests": [
            ("tests/test_local_model_routing_local_policy.py", "local-delegation"),
            ("tests/test_local_model_routing_validation.py", "local-delegation"),
            ("tests/test_local_model_routing_admin_ui.py", "local-delegation"),
        ],
    },
    {
        "key": "orchestrator.local-delegation.mode",
        "schema": [
            ("project", _LOCAL_DELEGATION + ("mode",)),
            ("project", _PROVIDER_LOCAL_DELEGATION + ("mode",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", "_LOCAL_DELEGATION_MODES"),
            ("scripts/lib/config.py", "_LOCAL_DELEGATION_MODES"),
            ("scripts/lib/consistency/model_routing.py", 'local_policy.get("mode"'),
            ("docs/ui/admin-ui.html", 'update("mode", v)'),
        ],
        "tests": [
            ("tests/test_local_model_routing_schema.py", 'props["mode"]["enum"]'),
            ("tests/test_local_model_routing_local_policy.py", 'effective["mode"] == "off"'),
            ("tests/test_local_model_routing_validation.py", '"mode": bad_mode'),
            ("tests/test_local_model_routing_admin_ui.py", '{"mode": "all-workers"'),
        ],
    },
    {
        "key": "orchestrator.local-delegation.allowed-roles",
        "schema": [
            ("project", _LOCAL_DELEGATION + ("allowed-roles",)),
            ("project", _PROVIDER_LOCAL_DELEGATION + ("allowed-roles",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", 'pick("allowed-roles")'),
            ("scripts/lib/config.py", 'block["allowed-roles"]'),
            ("scripts/lib/consistency/model_routing.py", 'get("allowed-roles")'),
            ("scripts/lib/variables.py", 'local_policy.get("allowed-roles")'),
            ("docs/ui/admin-ui.html", 'update("allowed-roles"'),
        ],
        "tests": [
            (
                "tests/test_local_model_routing_schema.py",
                'props["allowed-roles"]["uniqueItems"]',
            ),
            (
                "tests/test_local_model_routing_local_policy.py",
                'effective["allowed-roles"] == []',
            ),
            (
                "tests/test_local_model_routing_validation.py",
                '{"allowed-roles": bad_roles}',
            ),
            (
                "tests/test_local_model_routing_admin_ui.py",
                '"allowed-roles": ["developer"]',
            ),
        ],
    },
    {
        "key": "orchestrator.local-delegation.max-task-size",
        "schema": [
            ("project", _LOCAL_DELEGATION + ("max-task-size",)),
            ("project", _PROVIDER_LOCAL_DELEGATION + ("max-task-size",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", 'pick("max-task-size")'),
            ("scripts/lib/config.py", 'block["max-task-size"]'),
            ("scripts/lib/variables.py", "max-task-size="),
            ("docs/ui/admin-ui.html", 'update("max-task-size"'),
        ],
        "tests": [
            (
                "tests/test_local_model_routing_schema.py",
                'props["max-task-size"]["enum"]',
            ),
            (
                "tests/test_local_model_routing_local_policy.py",
                'effective["max-task-size"] is None',
            ),
            (
                "tests/test_local_model_routing_validation.py",
                '"max-task-size": bad_size',
            ),
            ("tests/test_local_model_routing_render.py", '"max-task-size": "M"'),
        ],
    },
    {
        "key": "orchestrator.local-delegation.on-zero-write",
        "schema": [
            ("project", _LOCAL_DELEGATION + ("on-zero-write",)),
            ("project", _PROVIDER_LOCAL_DELEGATION + ("on-zero-write",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", 'pick("on-zero-write")'),
            ("scripts/lib/config.py", 'block["on-zero-write"]'),
            ("scripts/lib/consistency/model_routing.py", 'get("on-zero-write")'),
            ("scripts/lib/variables.py", 'local_policy.get("on-zero-write"'),
            ("docs/ui/admin-ui.html", 'update("on-zero-write"'),
        ],
        "tests": [
            (
                "tests/test_local_model_routing_schema.py",
                'props["on-zero-write"]["enum"]',
            ),
            (
                "tests/test_local_model_routing_local_policy.py",
                'effective["on-zero-write"] == "block"',
            ),
            (
                "tests/test_local_model_routing_validation.py",
                '"local-delegation.on-zero-write-invalid"',
            ),
            (
                "tests/test_local_model_routing_consistency.py",
                '"on-zero-write": "escalate"',
            ),
            (
                "tests/test_local_model_routing_admin_guard.py",
                '"local-delegation.on-zero-write-invalid"',
            ),
            (
                "tests/test_local_model_routing_admin_ui.py",
                '\'"on-zero-write"\' in html',
            ),
        ],
    },
    {
        "key": "orchestrator.local-delegation.runtime-instructions",
        "schema": [
            ("project", _LOCAL_DELEGATION + ("runtime-instructions",)),
            ("project", _PROVIDER_LOCAL_DELEGATION + ("runtime-instructions",)),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", "runtime-instructions"),
            ("scripts/lib/config.py", "runtime-instructions"),
            ("scripts/lib/variables.py", "runtime-instructions"),
            ("scripts/lib/consistency/model_routing.py", "runtime-instructions"),
            ("docs/ui/admin-ui.html", "runtime-instructions"),
            ("scripts/admin-server.py", "runtime-instructions-invalid"),
        ],
        "tests": [
            ("tests/test_local_model_routing_local_policy.py", "runtime-instructions"),
            ("tests/test_local_model_routing_validation.py", "runtime-instructions"),
            ("tests/test_local_model_routing_render.py", "runtime-instructions"),
            ("tests/test_local_model_routing_admin_ui.py", "runtime-instructions"),
            ("tests/test_local_model_routing_consistency.py", "runtime-instructions"),
        ],
    },
    {
        "key": "orchestrator.provider-overrides.<P>.local-models",
        "schema": [
            ("project", _PROVIDER + ("local-models",)),
            ("provider-entry", ("definitions", "providerEntry", "properties", "local-models")),
        ],
        "anchors": [
            ("scripts/lib/model_resolution.py", "local-models"),
            ("scripts/lib/config.py", "local-models"),
            ("scripts/lib/consistency/model_routing.py", "local-models"),
            ("docs/ui/admin-ui.html", "local-models"),
        ],
        "tests": [
            ("tests/test_local_model_routing_resolver.py", "local-models"),
            ("tests/test_local_model_routing_schema.py", "local-models"),
            ("tests/test_local_model_routing_validation.py", "local-models"),
            ("tests/test_local_model_routing_admin_ui.py", "local-models"),
        ],
    },
    {
        "key": "orchestrator.provider-overrides.<P>.local-workers",
        "schema": [("project", _PROVIDER + ("local-workers",))],
        "anchors": [
            ("scripts/lib/model_resolution.py", "local-workers"),
            ("scripts/lib/config.py", "local-workers"),
            ("scripts/lib/consistency/model_routing.py", "local-workers"),
            ("docs/ui/admin-ui.html", "local-workers"),
        ],
        "tests": [
            ("tests/test_local_model_routing_resolver.py", "local-workers"),
            ("tests/test_local_model_routing_validation.py", "local-workers"),
            ("tests/test_local_model_routing_schema.py", "local-workers"),
            ("tests/test_local_model_routing_admin_ui.py", "local-workers"),
        ],
    },
    {
        "key": "orchestrator.provider-overrides.<P>.local-delegation",
        "schema": [("project", _PROVIDER + ("local-delegation",))],
        "anchors": [
            ("scripts/lib/model_resolution.py", "local-delegation"),
            ("scripts/lib/config.py", "local-delegation"),
            ("scripts/lib/consistency/model_routing.py", "local-delegation"),
            ("docs/ui/admin-ui.html", "local-delegation"),
        ],
        "tests": [
            ("tests/test_local_model_routing_local_policy.py", "local-delegation"),
            ("tests/test_local_model_routing_validation.py", "local-delegation"),
            ("tests/test_local_model_routing_admin_ui.py", "local-delegation"),
        ],
    },
    {
        "key": "orchestrator.delegation.task-sizes",
        "schema": [("project", _DELEGATION + ("task-sizes",))],
        "anchors": [
            ("scripts/lib/config.py", "task-sizes"),
            ("scripts/lib/config.py", "TASK_SIZE_S_MAX"),
            ("scripts/lib/consistency/model_routing.py", "task-sizes"),
            ("docs/ui/admin-ui.html", "task-sizes"),
        ],
        "tests": [
            ("tests/test_local_model_routing_delegation_config.py", "task-sizes"),
            ("tests/test_local_model_routing_schema.py", "task-sizes"),
            ("tests/test_local_model_routing_threshold_templates.py", "task-sizes"),
            ("tests/test_local_model_routing_admin_ui.py", "task-sizes"),
        ],
    },
    {
        "key": "orchestrator.delegation.max-files-per-dispatch",
        "schema": [("project", _DELEGATION + ("max-files-per-dispatch",))],
        "anchors": [
            ("scripts/lib/config.py", "max-files-per-dispatch"),
            ("scripts/lib/variables.py", "max-files-per-dispatch"),
            ("scripts/lib/consistency/model_routing.py", "max-files-per-dispatch"),
            ("docs/ui/admin-ui.html", "max-files-per-dispatch"),
        ],
        "tests": [
            ("tests/test_local_model_routing_delegation_config.py", "max-files-per-dispatch"),
            ("tests/test_local_model_routing_schema.py", "max-files-per-dispatch"),
            ("tests/test_local_model_routing_render.py", "max-files-per-dispatch"),
            ("tests/test_local_model_routing_admin_ui.py", "max-files-per-dispatch"),
        ],
    },
    {
        "key": "orchestrator.delegation.local-max-files",
        "schema": [("project", _DELEGATION + ("local-max-files",))],
        "anchors": [
            ("scripts/lib/config.py", "local-max-files"),
            ("scripts/lib/variables.py", "local-max-files"),
            ("scripts/lib/consistency/model_routing.py", "local-max-files"),
            ("docs/ui/admin-ui.html", "local-max-files"),
        ],
        "tests": [
            ("tests/test_local_model_routing_delegation_config.py", "local-max-files"),
            ("tests/test_local_model_routing_schema.py", "local-max-files"),
            ("tests/test_local_model_routing_orchestrator_template.py", "local-max-files"),
            ("tests/test_local_model_routing_admin_ui.py", "local-max-files"),
        ],
    },
    {
        "key": "orchestrator.delegation.spawn-limits",
        "schema": [("project", _DELEGATION + ("spawn-limits",))],
        "anchors": [
            ("scripts/lib/config.py", "spawn-limits"),
            ("scripts/lib/consistency/model_routing.py", "spawn-limits"),
            ("docs/ui/admin-ui.html", "spawn-limits"),
            ("scripts/admin-server.py", "_validate_max_parallel_agents"),
        ],
        "tests": [
            ("tests/test_local_model_routing_schema.py", "spawn-limits"),
            ("tests/test_local_model_routing_spawn_limits_config.py", "spawn-limits"),
            ("tests/test_local_model_routing_consistency.py", "spawn-limits"),
            ("tests/test_local_model_routing_admin_ui.py", "spawn-limits"),
            ("tests/test_local_model_routing_admin_guard.py", "spawn-limits"),
        ],
    },
    {
        "key": "orchestrator.delegation.spawn-limits.<class>.max-parallel",
        "schema": [
            ("project", _SPAWN_LIMITS + (cls, "properties", "max-parallel"))
            for cls in _SPAWN_CLASSES
        ],
        "anchors": [
            ("scripts/lib/config.py", "max-parallel"),
            ("scripts/lib/consistency/model_routing.py", "max-parallel"),
            ("docs/ui/admin-ui.html", "max-parallel"),
            ("scripts/admin-server.py", "_validate_delegation"),
        ],
        "tests": [
            ("tests/test_local_model_routing_schema.py", "max-parallel"),
            ("tests/test_local_model_routing_spawn_limits_config.py", "max-parallel"),
            ("tests/test_local_model_routing_consistency.py", "max-parallel"),
            ("tests/test_local_model_routing_admin_ui.py", "max-parallel"),
            ("tests/test_local_model_routing_admin_guard.py", "max-parallel"),
        ],
    },
    {
        "key": "orchestrator.delegation.spawn-limits.<class>.max-total",
        "schema": [
            ("project", _SPAWN_LIMITS + (cls, "properties", "max-total"))
            for cls in _SPAWN_CLASSES
        ],
        "anchors": [
            ("scripts/lib/config.py", "max-total"),
            ("scripts/lib/consistency/model_routing.py", "max-total"),
            ("docs/ui/admin-ui.html", "max-total"),
            ("scripts/admin-server.py", "_validate_delegation"),
        ],
        "tests": [
            ("tests/test_local_model_routing_schema.py", "max-total"),
            ("tests/test_local_model_routing_spawn_limits_config.py", "max-total"),
            ("tests/test_local_model_routing_consistency.py", "max-total"),
            ("tests/test_local_model_routing_admin_ui.py", "max-total"),
            ("tests/test_local_model_routing_admin_guard.py", "max-total"),
        ],
    },
    {
        "key": "max-parallel-agents (D11 hard validator, Audit N-26)",
        "schema": [("project", ("properties", "max-parallel-agents"))],
        "anchors": [
            ("scripts/lib/config.py", "_validate_max_parallel_agents"),
            ("scripts/lib/config.py", "max-parallel-agents.invalid"),
            ("scripts/admin-server.py", "_validate_max_parallel_agents"),
            ("scripts/lib/consistency/model_routing.py", "max-parallel-agents"),
        ],
        "tests": [
            ("tests/test_local_model_routing_spawn_limits_config.py", "max-parallel-agents.invalid"),
            ("tests/test_local_model_routing_admin_guard.py", "max-parallel-agents.invalid"),
        ],
    },
)

# ---------------------------------------------------------------------------
# Code ID coverage matrix (IC-3 / IC-4)
# ---------------------------------------------------------------------------

_CONFIG_CODES = (
    "local-workers.scope-invalid",
    "local-workers.override-all-conflict",
    "local-workers.inherit-conflict",
    "local-workers.ignored-local",
    "local-workers.unresolved",
    "local-workers.security-blocked",
    "model-routing.flag-type",
    "model-routing.local-workers-type",
    "model-routing.security-local-only",
    "model-routing.security-local-override",
    "local-delegation.invalid",
    "local-delegation.unknown-role",
    "local-delegation.security-role-blocked",
    "local-delegation.unresolved",
    "local-delegation.on-zero-write-invalid",
    "delegation.task-sizes.invalid",
    "delegation.task-sizes.non-monotone",
    "delegation.max-files-per-dispatch.invalid",
    "delegation.local-max-files.invalid",
    "model-routing.security-free-only",
    "model-routing.empty-pool",
    "model-collector.duplicate",
    "model-routing.ignore-type",
    "model-collector.empty-model",
    "model-collector.best-for-invalid",
    "model-collector.invalid-model",
    "orchestrator-model.global-nonportable",
    "orchestrator-model.ignored-source",
    "orchestrator-model.unresolved",
    "local-delegation.runtime-instructions-invalid",
    "delegation.spawn-limits.invalid",
    "delegation.spawn-limits.max-parallel-invalid",
    "delegation.spawn-limits.max-total-invalid",
    "max-parallel-agents.invalid",
)
_CONSISTENCY_CODES = (
    "model-routing.mixed-security-pool",
    "local-delegation.security-excluded",
    "local-delegation.zero-write-escalate",
    "model-routing.local-degraded",
    "model-routing.local-delegation-inert",
    "model-routing.local-delegation-empty-allowlist",
    "local-workers.security-optin",
    "model-routing.security-local-optin",
    "delegation.summary",
    "model-routing.ignore-dead",
    "model-routing.summary",
    "model-collector.inherit-shadow",
    "model-routing.prompt-budget",
    "model-routing.ignore-static",
    "model-routing.security-free-optin",
    "delegation.spawn-limits.clamped",
)
_SYNTAX_CODES = (
    "model-override.local-delegation-denied",
    "model-override.outside-pool",
)
_RESOLVER_CODES = (
    "model-routing.security-local-blocked",
)
_PLAN_CODE_IDS = (
    "local-workers.scope-invalid",
    "local-workers.override-all-conflict",
    "local-workers.inherit-conflict",
    "local-workers.ignored-local",
    "local-workers.unresolved",
    "local-workers.security-blocked",
    "model-routing.flag-type",
    "model-routing.local-workers-type",
    "model-routing.security-local-only",
    "model-routing.security-local-override",
    "model-routing.security-local-blocked",
    "model-routing.mixed-security-pool",
    "local-delegation.invalid",
    "local-delegation.unknown-role",
    "local-delegation.security-role-blocked",
    "local-delegation.unresolved",
    "local-delegation.on-zero-write-invalid",
    "local-delegation.security-excluded",
    "local-delegation.zero-write-escalate",
    "model-routing.local-degraded",
    "model-routing.local-delegation-inert",
    "model-routing.local-delegation-empty-allowlist",
    "local-workers.security-optin",
    "model-routing.security-local-optin",
    "delegation.task-sizes.invalid",
    "delegation.task-sizes.non-monotone",
    "delegation.max-files-per-dispatch.invalid",
    "delegation.local-max-files.invalid",
    "delegation.summary",
    "model-override.local-delegation-denied",
    "model-override.outside-pool",
    "model-routing.ignore-dead",
    "model-routing.summary",
    "model-routing.security-free-only",
    "model-routing.empty-pool",
    "model-collector.duplicate",
    "model-routing.ignore-type",
    "model-collector.empty-model",
    "model-collector.best-for-invalid",
    "model-collector.invalid-model",
    "orchestrator-model.global-nonportable",
    "orchestrator-model.ignored-source",
    "orchestrator-model.unresolved",
    "model-collector.inherit-shadow",
    "model-routing.prompt-budget",
    "model-routing.ignore-static",
    "model-routing.security-free-optin",
    "local-delegation.runtime-instructions-invalid",
    "delegation.spawn-limits.invalid",
    "delegation.spawn-limits.max-parallel-invalid",
    "delegation.spawn-limits.max-total-invalid",
    "max-parallel-agents.invalid",
    "delegation.spawn-limits.clamped",
)


def _build_code_id_matrix() -> tuple:
    rows = []
    for code in _CONFIG_CODES:
        anchors = [("scripts/lib/config.py", code)]
        if code in (
            "local-workers.unresolved",
            "orchestrator-model.ignored-source",
            "orchestrator-model.unresolved",
        ):
            anchors.append(("scripts/lib/model_resolution.py", code))
        if code in (
            "local-delegation.runtime-instructions-invalid",
            "max-parallel-agents.invalid",
        ):
            anchors.append(("scripts/admin-server.py", code))
        rows.append({"id": code, "anchors": anchors})
    for code in _CONSISTENCY_CODES:
        rows.append(
            {
                "id": code,
                "anchors": [("scripts/lib/consistency/model_routing.py", code)],
            }
        )
    for code in _SYNTAX_CODES:
        rows.append(
            {
                "id": code,
                "anchors": [("scripts/lib/delegation_syntax.py", code)],
            }
        )
    for code in _RESOLVER_CODES:
        rows.append(
            {
                "id": code,
                "anchors": [
                    ("scripts/lib/model_resolution.py", code),
                    ("scripts/lib/delegation_syntax.py", code),
                ],
            }
        )
    return tuple(rows)


_CODE_ID_MATRIX = _build_code_id_matrix()

# ---------------------------------------------------------------------------
# Matrix-check helpers
# ---------------------------------------------------------------------------


def _read(rel_path: str) -> str:
    return (_REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _schema_path_exists(document: object, path: tuple) -> bool:
    node = document
    for part in path:
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def _contract_gaps(
    matrix,
    *,
    require_schema: bool = True,
    require_tests: bool = True,
):
    """Return missing-contract gap descriptions for a key/code matrix."""
    gaps = []
    schema_docs = {
        "project": json.loads(_read(_PROJECT_SCHEMA)),
        "provider-entry": json.loads(_read(_PROVIDER_SCHEMA)),
    }
    for row in matrix:
        label = row.get("key") or row.get("id") or "<unnamed>"
        if require_schema:
            schema_refs = row.get("schema") or []
            if not schema_refs:
                gaps.append(f"{label}: missing schema entry")
            for doc_name, path in schema_refs:
                if not _schema_path_exists(schema_docs[doc_name], path):
                    joined = "/".join(str(part) for part in path)
                    gaps.append(
                        f"{label}: missing schema entry at {doc_name}:{joined}"
                    )
        anchors = row.get("anchors") or []
        if not anchors:
            gaps.append(f"{label}: missing implementation anchor")
        for rel_path, needle in anchors:
            path = _REPO_ROOT / rel_path
            if not path.is_file() or needle not in path.read_text(encoding="utf-8"):
                gaps.append(
                    f"{label}: missing implementation anchor in {rel_path}: {needle!r}"
                )
        if require_tests:
            tests = row.get("tests") or []
            if not tests:
                gaps.append(f"{label}: missing test exercising it")
            for rel_path, needle in tests:
                path = _REPO_ROOT / rel_path
                if not path.is_file() or needle not in path.read_text(encoding="utf-8"):
                    gaps.append(
                        f"{label}: missing test anchor in {rel_path}: {needle!r}"
                    )
    return gaps


def _exercised_string_literals(path: Path) -> set[str]:
    """String literals inside a test function body or an assert statement.

    Docstrings and module-level constants (e.g. a bare ID list) do not count
    as exercising a code ID.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                docstrings.add(id(body[0].value))

    literals: set[str] = set()

    def _collect(node: ast.AST) -> None:
        for child in ast.walk(node):
            if (
                isinstance(child, ast.Constant)
                and isinstance(child.value, str)
                and id(child) not in docstrings
            ):
                literals.add(child.value)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            _collect(node)
        elif (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name.startswith("test_")
        ):
            _collect(node)
    return literals


def _code_exercise_gaps(tests_dir: Path | None = None):
    """Every IC-3/IC-4 ID must be exercised by another routing test file.

    This file is excluded so the matrix cannot satisfy its own coverage
    check; only code IDs referenced inside a test function or assertion count.
    """
    directory = tests_dir or (_REPO_ROOT / "tests")
    self_name = Path(__file__).name
    literals_by_file = {}
    for path in sorted(directory.glob("test_local_model_routing_*.py")):
        if path.name == self_name:
            continue
        literals_by_file[path.name] = _exercised_string_literals(path)
    gaps = []
    for row in _CODE_ID_MATRIX:
        code = row["id"]
        if not any(code in literals for literals in literals_by_file.values()):
            gaps.append(f"{code}: not exercised by a test assertion")
    return gaps


def _top_level_imports(rel_path: str) -> set[str]:
    tree = ast.parse(_read(rel_path))
    modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def _stdlib_top_level_names() -> set[str]:
    """Return top-level stdlib module names allowed by the import contract.

    Python 3.10+ provides the authoritative ``sys.stdlib_module_names``
    frozenset; return an exact copy of it on those interpreters so the
    result is unchanged. On Python 3.9 that attribute does not exist, so
    derive a conservative superset from the compiled-in modules, the
    stdlib directory and the extension directory -- without importing
    every module -- so a legitimate stdlib/built-in/extension import is
    never falsely rejected.
    """
    names = getattr(sys, "stdlib_module_names", None)
    if names is not None:
        return set(names)

    # Python 3.9 fallback: sys.stdlib_module_names is unavailable.
    import sysconfig

    result: set[str] = set(getattr(sys, "builtin_module_names", ()))

    stdlib_dir = sysconfig.get_paths().get("stdlib")
    stdlib_path = Path(stdlib_dir) if stdlib_dir else None
    if stdlib_path is not None and stdlib_path.is_dir():
        for entry in stdlib_path.iterdir():
            name = entry.name
            if entry.is_file():
                if not name.endswith(".py"):
                    continue
                stem = name[: -len(".py")]
                if stem.isidentifier():
                    result.add(stem)
            elif entry.is_dir():
                # Explicitly skip __pycache__ (it IS a valid identifier);
                # isidentifier() excludes hyphenated non-importable dirs
                # such as lib-dynload, site-packages and dist-packages.
                if name == "__pycache__" or not name.isidentifier():
                    continue
                result.add(name)

    ext_dir = sysconfig.get_config_var("DESTSHARED")
    if not ext_dir and stdlib_path is not None:
        ext_dir = str(stdlib_path / "lib-dynload")
    if ext_dir:
        ext_path = Path(ext_dir)
        if ext_path.is_dir():
            for entry in ext_path.iterdir():
                if not entry.is_file() or not entry.name.endswith(".so"):
                    continue
                # Strip ".so", then the platform/ABI tag up to the first dot:
                #   _socket.cpython-39-x86_64-linux-gnu.so -> _socket
                #   _ssl.abi3.so                          -> _ssl
                #   math.so                               -> math
                stem = entry.name[: -len(".so")].split(".", 1)[0]
                if stem.isidentifier():
                    result.add(stem)

    return result


def _provider_name_branch_violations() -> list[str]:
    violations: list[str] = []
    provider_names = {"provider", "provider_name", "prov"}

    def is_provider_operand(operand: ast.AST) -> bool:
        if isinstance(operand, ast.Name):
            return operand.id in provider_names
        if isinstance(operand, ast.Attribute) and isinstance(operand.value, ast.Name):
            return operand.value.id in provider_names
        if (
            isinstance(operand, ast.Call)
            and isinstance(operand.func, ast.Attribute)
            and isinstance(operand.func.value, ast.Name)
        ):
            return operand.func.value.id in provider_names
        return False

    for rel_path in _CHANGED_PY_MODULES:
        tree = ast.parse(_read(rel_path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            operands = [node.left, *node.comparators]
            if not any(is_provider_operand(operand) for operand in operands):
                continue
            compares_to_literal = any(
                (isinstance(operand, ast.Constant) and isinstance(operand.value, str))
                or isinstance(operand, (ast.Tuple, ast.List, ast.Set))
                for operand in operands
            )
            if compares_to_literal:
                violations.append(f"{rel_path}:{node.lineno}: {ast.unparse(node)}")
    return violations


def _sha256(rel_path: str) -> str:
    return hashlib.sha256((_REPO_ROOT / rel_path).read_bytes()).hexdigest()


def _section(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    finish = text.index(end, begin)
    return text[begin:finish]


# ---------------------------------------------------------------------------
# Named tests
# ---------------------------------------------------------------------------


def test_contract_matrix_flags_missing_entry(tmp_path):
    """The matrix-check helper flags schema/anchor/test gaps."""
    incomplete = [
        {
            "key": "orchestrator.synthetic-missing-key",
            "schema": [
                (
                    "project",
                    ("properties", "orchestrator", "properties", "synthetic-missing-key"),
                )
            ],
            "anchors": [("scripts/lib/config.py", "synthetic-missing-key")],
            "tests": [
                (
                    "tests/test_local_model_routing_validation.py",
                    "synthetic-missing-key",
                )
            ],
        }
    ]
    gaps = _contract_gaps(incomplete)
    assert gaps, "helper must flag a missing key contract entry"
    joined = "\n".join(gaps)
    assert "orchestrator.synthetic-missing-key" in joined
    assert "schema" in joined and "anchor" in joined and "test" in joined

    missing_parts = [
        {
            "key": "orchestrator.synthetic-no-schema-anchor-test",
            "schema": [],
            "anchors": [],
            "tests": [],
        }
    ]
    part_gaps = _contract_gaps(missing_parts)
    assert len(part_gaps) >= 3
    assert any("schema" in gap for gap in part_gaps)
    assert any("anchor" in gap for gap in part_gaps)
    assert any("test" in gap for gap in part_gaps)

    # Code exercise check ignores this file, docstrings and bare lists.
    fake_tests = tmp_path / "tests"
    fake_tests.mkdir()
    (fake_tests / "test_local_model_routing_fake.py").write_text(
        '"""Covers model-routing.flag-type (docstring only)."""\n'
        'KNOWN = ["model-routing.empty-pool"]\n'
        "def test_fake():\n"
        '    assert "local-workers.scope-invalid" in output\n',
        encoding="utf-8",
    )
    fake_gaps = _code_exercise_gaps(fake_tests)
    assert len(fake_gaps) == len(_CODE_ID_MATRIX) - 1
    assert not any("local-workers.scope-invalid" in gap for gap in fake_gaps)
    assert any("model-routing.flag-type" in gap for gap in fake_gaps)
    assert any("model-routing.empty-pool" in gap for gap in fake_gaps)

    # A complete row passes the helper (and the real matrices stay complete).
    assert _contract_gaps(_KEY_CONTRACT_MATRIX) == []
    assert _contract_gaps(
        _CODE_ID_MATRIX, require_schema=False, require_tests=False
    ) == []


def test_task_19_contract_completeness(tmp_path):
    """AC 51 contract completeness, OMR/boundary/BC/AC 63 guards."""
    # --- 1. Contract matrices ------------------------------------------------
    assert _contract_gaps(_KEY_CONTRACT_MATRIX) == []
    assert _contract_gaps(
        _CODE_ID_MATRIX, require_schema=False, require_tests=False
    ) == []
    assert _code_exercise_gaps() == []
    assert len(_PLAN_CODE_IDS) == 53
    assert set(_PLAN_CODE_IDS) == {row["id"] for row in _CODE_ID_MATRIX}
    assert len({row["id"] for row in _CODE_ID_MATRIX}) == len(_CODE_ID_MATRIX)

    # --- 2. Schema contract for D10/D11 keys --------------------------------
    project_schema = json.loads(_read(_PROJECT_SCHEMA))
    orch = project_schema["properties"]["orchestrator"]["properties"]
    provider = orch["provider-overrides"]["additionalProperties"]["properties"]

    runtime_global = orch["local-delegation"]["properties"]["runtime-instructions"]
    runtime_provider = provider["local-delegation"]["properties"]["runtime-instructions"]
    for prop in (runtime_global, runtime_provider):
        assert prop["type"] == "boolean"
        assert prop["default"] is True

    assert "local-workers" not in orch
    assert provider["local-workers"]["type"] == "boolean"
    assert provider["local-workers"]["default"] is False

    spawn_limits = orch["delegation"]["properties"]["spawn-limits"]
    assert spawn_limits["type"] == "object"
    assert spawn_limits["additionalProperties"] is False
    assert set(spawn_limits["properties"]) == set(_SPAWN_CLASSES)
    for cls in _SPAWN_CLASSES:
        class_schema = spawn_limits["properties"][cls]
        assert class_schema["type"] == "object"
        assert class_schema["additionalProperties"] is False
        assert set(class_schema["properties"]) == {"max-parallel", "max-total"}
        for key in ("max-parallel", "max-total"):
            prop = class_schema["properties"][key]
            assert prop["type"] == ["integer", "null"], (cls, key)
            assert prop["minimum"] == 1, (cls, key)
            assert prop["default"] == _SPAWN_DEFAULTS[cls][key], (cls, key)

    # Global-only spawn limits: no provider-overrides scope/editor.
    assert "spawn-limits" not in provider
    assert "delegation" not in provider

    top_parallel = project_schema["properties"]["max-parallel-agents"]
    assert top_parallel["minimum"] == 1
    assert top_parallel["maximum"] == 5
    assert top_parallel["default"] == 2
    assert config_lib.DEFAULT_MAX_PARALLEL_AGENTS == 2
    assert config_lib.MAX_PARALLEL_AGENTS_CEILING == 5

    provider_entry_schema = json.loads(_read(_PROVIDER_SCHEMA))
    entry_props = provider_entry_schema["definitions"]["providerEntry"]["properties"]
    assert entry_props["local-models"] == {"$ref": "#/definitions/modelChoiceList"}

    # --- 3. D11 defaults matrix, resolvers and explicit null semantics ------
    assert config_lib.SPAWN_LIMIT_CLASSES == _SPAWN_CLASSES
    assert config_lib.DEFAULT_SPAWN_LIMITS == _SPAWN_DEFAULTS
    assert config_lib.resolve_spawn_limits({}) == _SPAWN_DEFAULTS
    assert config_lib.resolve_max_parallel_agents({}) == 2
    assert config_lib.resolve_max_parallel_agents({"max-parallel-agents": 5}) == 5
    assert config_lib.resolve_max_parallel_agents({"max-parallel-agents": 99}) == 5
    assert config_lib.resolve_max_parallel_agents({"max-parallel-agents": "x"}) == 2

    effective_default = config_lib.resolve_effective_spawn_limits({})
    assert effective_default == {
        "local": {"max-parallel": 1, "max-total": 1},
        "free": {"max-parallel": 2, "max-total": None},
        "preferred": {"max-parallel": 2, "max-total": 4},
        "nano": {"max-parallel": 2, "max-total": None},
        "fast": {"max-parallel": 2, "max-total": None},
        "balanced": {"max-parallel": 2, "max-total": 4},
        "powerful": {"max-parallel": 1, "max-total": 2},
        "max": {"max-parallel": 1, "max-total": 1},
        "ultra": {"max-parallel": 1, "max-total": 1},
    }
    effective_five = config_lib.resolve_effective_spawn_limits(
        {"max-parallel-agents": 5}
    )
    assert effective_five["nano"]["max-parallel"] == 4
    assert effective_five["fast"]["max-parallel"] == 4
    assert effective_five["free"]["max-parallel"] == 4
    assert effective_five["balanced"]["max-parallel"] == 3
    assert effective_five["preferred"]["max-parallel"] == 3
    for cls in ("local", "powerful", "max", "ultra"):
        assert effective_five[cls]["max-parallel"] == 1

    explicit_null = {
        "orchestrator": {
            "delegation": {
                "spawn-limits": {
                    "local": {"max-parallel": None, "max-total": None},
                    "ultra": {"max-total": 3},
                }
            }
        }
    }
    resolved_null = config_lib.resolve_spawn_limits(explicit_null)
    assert resolved_null["local"] == {"max-parallel": None, "max-total": None}
    assert resolved_null["ultra"]["max-total"] == 3
    assert config_lib.resolve_effective_spawn_limits(explicit_null)["local"] == {
        "max-parallel": 2,
        "max-total": None,
    }

    # D11 classification constants and always-one-of-nine behavior.
    assert _SPAWN_SOURCE_CLASSES == ("free", "preferred", "local")
    assert _SPAWN_TIER_CLASSES == (
        "nano", "fast", "balanced", "powerful", "max", "ultra",
    )
    assert _SPAWN_TIER_ALIASES == {
        "haiku": "fast",
        "sonnet": "balanced",
        "opus": "powerful",
    }
    assert UNCLASSIFIED_SPAWN_CLASS == "balanced"
    for kwargs in (
        {},
        {"model": "opaque-model"},
        {"role": "orchestrator"},
        {"source": "local"},
        {"tier": "opus"},
    ):
        assert classify_spawn_class(
            "Claude", {}, {}, **kwargs
        ) in set(_SPAWN_CLASSES)

    # `_resolve_max_parallel` stays defensive and unchanged (full-file hash
    # is pinned in the OMR/unchanged file block below).
    assert _resolve_max_parallel({}) == 2
    assert _resolve_max_parallel({"max-parallel-agents": 99}) == 5
    assert _resolve_max_parallel({"max-parallel-agents": "bad"}) == 2
    assert _resolve_max_parallel({"max-parallel-agents": 3}) == 3

    # --- 4. D10 resolver, render registration and payload boundaries --------
    assert config_lib.DEFAULT_LOCAL_DELEGATION_RUNTIME_INSTRUCTIONS is True
    assert (
        resolve_local_delegation({}, "Claude")["runtime-instructions"] is True
    )
    scopes = {
        "orchestrator": {
            "local-delegation": {"runtime-instructions": True},
            "provider-overrides": {
                "Claude": {
                    "local-delegation": {"runtime-instructions": False}
                }
            },
        }
    }
    snapshot = copy.deepcopy(scopes)
    assert (
        resolve_local_delegation(scopes, "Claude")["runtime-instructions"]
        is False
    )
    assert (
        resolve_local_delegation(scopes, "Opencode")["runtime-instructions"]
        is True
    )
    assert scopes == snapshot  # resolver is pure / no config write
    for bad in ("false", "true", 0, 1, None, [], {}):
        config = {
            "orchestrator": {
                "local-delegation": {"runtime-instructions": bad}
            }
        }
        assert (
            resolve_local_delegation(config, "Claude")["runtime-instructions"]
            is False
        ), bad
    assert resolve_local_workers({}, "Claude") is False

    assert variables_mod._RUNTIME_INSTRUCTION_CONDITIONAL_FLAGS == frozenset(
        {"ORCH_LOCAL_RUNTIME_INSTRUCTIONS"}
    )
    assert (
        "ORCH_LOCAL_RUNTIME_INSTRUCTIONS"
        not in variables_mod._FALSE_DEFAULT_CONDITIONALS
    )
    assert (
        "ORCH_LOCAL_RUNTIME_INSTRUCTIONS"
        not in variables_mod._MODEL_ROUTING_CONDITIONAL_FLAGS
    )
    assert (
        "ORCH_LOCAL_RUNTIME_INSTRUCTIONS"
        not in variables_mod._DELEGATION_CONDITIONAL_FLAGS
    )
    assert (
        "ORCH_SPAWN_LIMITS_CONFIGURED"
        in variables_mod._DELEGATION_CONDITIONAL_FLAGS
    )
    assert (
        "ORCH_SPAWN_LIMITS_CONFIGURED"
        in variables_mod._FALSE_DEFAULT_CONDITIONALS
    )
    assert (
        standalone_mod._CONDITIONAL_FALSE_FLAGS[
            "ORCH_LOCAL_RUNTIME_INSTRUCTIONS"
        ]
        == "true"
    )
    assert (
        standalone_mod._CONDITIONAL_FALSE_FLAGS[
            "ORCH_SPAWN_LIMITS_CONFIGURED"
        ]
        == "false"
    )
    assert (
        standalone_mod._NEUTRAL_PROJECT_FALLBACKS["ORCH_SPAWN_LIMITS_BLOCK"]
        == "(not specified — ask the user)"
    )
    new_placeholders = (
        "ORCH_DYNAMIC_LOCAL",
        "ORCH_LOCAL_WORKERS",
        "ORCH_LOCAL_DELEGATION_ACTIVE",
        "ORCH_LOCAL_DELEGATION_DEGRADED",
        "ORCH_LOCAL_DELEGATION_MODE",
        "ORCH_LOCAL_DELEGATION_ROLES",
        "ORCH_LOCAL_DELEGATION_MAX_SIZE",
        "ORCH_LOCAL_DELEGATION_BLOCK",
        "ORCH_LOCAL_DELEGATION_CONFIGURED",
        "ORCH_LOCAL_MINI_TASK_ACTIVE",
        "ORCH_LOCAL_MINI_TASK_BLOCK",
        "ORCH_LOCAL_ON_ZERO_WRITE",
        "ORCH_LOCAL_ZERO_WRITE_RULE",
        "ORCH_DELEGATION_CAP_ACTIVE",
        "TASK_SIZE_S_MAX",
        "TASK_SIZE_M_MIN",
        "TASK_SIZE_M_MAX",
        "TASK_SIZE_L_MIN",
        "TASK_SIZE_L_MAX",
        "TASK_SIZE_XL_RANGE",
        "MAX_FILES_PER_DISPATCH",
        "MAX_FILES_PER_DISPATCH_SET",
        "LOCAL_MAX_FILES",
        "ORCH_LOCAL_RUNTIME_INSTRUCTIONS",
        "ORCH_SPAWN_LIMITS_BLOCK",
        "ORCH_SPAWN_LIMITS_CONFIGURED",
    )
    for var in new_placeholders:
        assert var in placeholders_mod._BUILTIN_VARS, var

    base_config = {
        "project": {"prefix": "tp", "short": "Test", "name": "Test Project"},
        "roles": ["developer", "validator"],
    }
    base_vars: dict = {}
    config_lib._build_orch_variables(base_vars, [], base_config, _REPO_ROOT)
    assert base_vars["ORCH_LOCAL_RUNTIME_INSTRUCTIONS"] == "true"
    assert base_vars["LOCAL_MAX_FILES"] == "1"
    assert base_vars["ORCH_SPAWN_LIMITS_CONFIGURED"] == "false"
    spawn_block = base_vars["ORCH_SPAWN_LIMITS_BLOCK"]
    assert "{{" not in spawn_block
    for token in (
        "Convention boundary",
        "no runtime interception",
        "no hard quota",
        "no config write",
        "Tracker/checkpoint counters",
        "SPAWN_COUNTS",
        "SPAWN_INFLIGHT",
        "worker dispatches only",
        "main_chat -> orchestrator",
        "NOT a SPAWN_COUNTS entry",
        "stop and tell",
        "new assignment",
        "no auto-increase",
        "no loop",
    ):
        assert token in spawn_block, token

    # D11 adds no provider routing flag: global project scope only.
    routing_flags = variables_mod._model_routing_flags(
        base_config, "Claude", {}
    )
    assert not any("SPAWN_LIMITS" in key for key in routing_flags)

    # --- 5. Template, rule and envelope boundaries --------------------------
    orchestrator_template = _read("agents/1-generic/orchestrator.md")
    assert "{{ORCH_SPAWN_LIMITS_BLOCK}}" in orchestrator_template
    assert "{{#if ORCH_SPAWN_LIMITS_BLOCK}}" not in orchestrator_template
    assert "main_chat → orchestrator" in orchestrator_template
    assert "NOT a `SPAWN_COUNTS` entry and is never limit-checked" in (
        orchestrator_template
    )
    assert "worker dispatches only" in orchestrator_template.lower()
    assert "tracker/checkpoint" in orchestrator_template

    section_4b = _section(
        orchestrator_template,
        "## 4b. Runtime local-delegation instructions",
        "## 5.",
    )
    assert set(re.findall(r"\{\{[^}]+\}\}", section_4b)) == {
        "{{#if ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}",
        "{{LOCAL_MAX_FILES}}",
        "{{ORCH_LOCAL_ON_ZERO_WRITE}}",
        "{{else}}",
        "{{/if}}",
    }
    default_branch, else_branch = section_4b.split("{{else}}", 1)
    assert "no config write, no agent-file edit, no persistence" in default_branch
    assert (
        'local-instruction: "<quote|paraphrase>" scope=<roles|all-workers>'
        in default_branch
    )
    for token in (
        "security-role-blocked",
        "no-local-model",
        "ignored-local",
        "runtime-capability-unverified",
        "not-in-local-pool",
    ):
        assert token in default_branch, token
    assert "runtime-instructions-disabled" not in default_branch
    assert "runtime-instructions-disabled" in else_branch

    rule_text = _read("rules/1-generic/a2a-delegation-gates.md")
    assert "{{ORCH_LOCAL_ON_ZERO_WRITE}}" not in rule_text
    assert "{{ORCH_LOCAL_RUNTIME_INSTRUCTIONS}}" not in rule_text
    assert "{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}" in rule_text
    spawn_rule_block = rule_text.split(
        "{{#if ORCH_SPAWN_LIMITS_CONFIGURED}}", 1
    )[1].split("{{/if}}", 1)[0]
    assert "orchestrator.delegation.spawn-limits" in spawn_rule_block
    assert "kein neues A2A-Envelope-/Schema-Feld" in spawn_rule_block

    a2a_schema = json.loads(_read(_A2A_SCHEMA))
    assert set(a2a_schema["properties"]["payload"]["properties"]) == {
        "t",
        "tier_override",
        "model_override",
    }

    def _property_names(node):
        names: set[str] = set()
        if isinstance(node, dict):
            if isinstance(node.get("properties"), dict):
                names.update(node["properties"].keys())
            for value in node.values():
                names.update(_property_names(value))
        elif isinstance(node, list):
            for value in node:
                names.update(_property_names(value))
        return names

    envelope_property_names = _property_names(a2a_schema)
    for forbidden in (
        "runtime_instructions",
        "runtime-instructions",
        "local_instruction",
        "local-instruction",
        "spawn_limits",
        "spawn-limits",
        "spawn_counts",
        "spawn-inflight",
        "max_total",
        "max_parallel",
    ):
        assert forbidden not in envelope_property_names

    assert list(
        inspect.signature(DelegationSyntaxEngine.resolve_model_override).parameters
    ) == ["self", "envelope", "provider", "role", "project_config", "provider_config"]
    assert list(
        inspect.signature(DelegationSyntaxEngine.resolve_tier_override).parameters
    ) == ["self", "envelope", "role", "active_preset", "provider"]
    assert list(
        inspect.signature(DelegationSyntaxEngine.validate_envelope).parameters
    ) == ["self", "envelope", "schema_name", "agent_meta_root", "t_size_limit"]

    delegation_syntax_text = _read("scripts/lib/delegation_syntax.py")
    for forbidden in (
        "resolve_spawn_limits",
        "resolve_effective_spawn_limits",
        "DEFAULT_SPAWN_LIMITS",
    ):
        assert forbidden not in delegation_syntax_text

    # D10 introduces no new consistency check ID.
    consistency_text = _read("scripts/lib/consistency/model_routing.py")
    assert "runtime-instructions-invalid" not in consistency_text
    assert "max-parallel-agents.invalid" not in consistency_text
    check_ids = {
        getattr(mr, name)
        for name in dir(mr)
        if name.startswith("CHECK_") and isinstance(getattr(mr, name), str)
    }
    assert not any("runtime-instructions" in check_id for check_id in check_ids)
    assert mr.CHECK_SPAWN_LIMITS_CLAMPED == "delegation.spawn-limits.clamped"
    assert mr.CHECK_DELEGATION_SUMMARY == "delegation.summary"

    admin_server_text = _read("scripts/admin-server.py")
    for validator_name in (
        "_validate_model_routing",
        "_validate_delegation",
        "_validate_max_parallel_agents",
    ):
        assert validator_name in admin_server_text

    # --- 6. OMR freeze, provider-agnostic, dependency and unchanged files ---
    assert _TIER_SEQUENCE == [
        "nano", "fast", "balanced", "powerful", "max", "ultra",
    ]
    assert _KNOWN_TIERS == set(_TIER_SEQUENCE)
    assert "local" not in _TIER_SEQUENCE
    assert "local" not in _KNOWN_TIERS
    assert _model_range_clamp_applies("developer", "local", {}, False, False) is False
    assert _model_range_clamp_applies(
        "developer", "balanced", {}, False, False
    ) is True

    tier_config = tmp_path / "agent-meta" / "config"
    tier_config.mkdir(parents=True)
    (tier_config / "role-defaults.yaml").write_text(
        "roles:\n  developer:\n    model: balanced\n", encoding="utf-8"
    )
    engine = DelegationSyntaxEngine(config_dir=tier_config)
    tier_result = engine.resolve_tier_override(
        {"target_agent": "developer", "payload": {"tier_override": "local"}},
        role="developer",
    )
    assert tier_result["applied"] is False
    assert tier_result["effective"] is None
    assert any("Unknown tier" in error for error in tier_result["errors"])

    assert _provider_name_branch_violations() == []

    allowed_top_level = _stdlib_top_level_names() | {"__future__", "yaml"}
    for rel_path in _CHANGED_PY_MODULES:
        imports = _top_level_imports(rel_path)
        unexpected = imports - allowed_top_level
        if rel_path == "scripts/admin-server.py":
            unexpected -= {"lib"}
        assert unexpected == set(), (rel_path, unexpected)
    assert _read("requirements.txt").strip() == "PyYAML>=6.0.3"

    unchanged_hashes = {
        "config/tier-presets.yaml": (
            "2ca25ee50fc9bb40ffc387783a287fd73b1416b42669575268725737b811ff28"
        ),
        "scripts/lib/consistency/spec_plan.py": (
            "b451aac8b37f11c6eec270f1ccaa333516d247558476dccc4fe3594b4fb729ae"
        ),
        "config/provider-capabilities.yaml": (
            "f231df66056d1ce9b8272daf2804a01026e765b26c9cb50e25142c4fe18267c4"
        ),
        # Re-pinned 2027-01-02 (intent-routing stage 6a, c2ab4115): the file
        # intentionally gained the stage `select`/`rework_from` keys and the
        # feature-lifecycle description update; no other pinned file moved.
        # Re-pinned 2027-01-02 (intent-routing stage 6b Task 5, 95ece484):
        # four implementation stages gain `select: implement`, the
        # feature-lifecycle `allowed_agents` list and the concept-driven-dev
        # tier prose drop, bugfix/root-cause names affected files.
        "config/role-defaults.yaml": (
            "55ccb3f011cf4b1776d36d4cb2b52475915e67acd8d36172d689f800e607cafc"
        ),
        "config/ai-providers.yaml": (
            "ac337b008b7446edc1e87ea379805436168633583c57abd56f462f8698bbb182"
        ),
        "config/rules-presets.yaml": (
            "6ee30326adab0e5906899f0845857171fb71235691ded8d844fd3a40ee1b35a1"
        ),
        "scripts/lib/hermes_plugin.py": (
            "79f9b8f53f78f02e220520f0baa87152479edf1f3d10a920048eff73acb384e7"
        ),
        _A2A_SCHEMA: (
            "d3f85f9437cb956036f341b36ef866ae5d51e08b7660ad747ac33b6c76d161b5"
        ),
    }
    for rel_path, expected_hash in unchanged_hashes.items():
        assert _sha256(rel_path) == expected_hash, rel_path

    capabilities = yaml.safe_load(_read("config/provider-capabilities.yaml"))
    for provider_name, declaration in capabilities["capabilities"].items():
        override = declaration.get("runtime_model_override")
        assert isinstance(override, dict), provider_name
        assert override.get("supported") is False, provider_name
        assert override.get("verified_state") == "UNVERIFIED", provider_name

    # Out-of-scope guards: no registry seed, no overlay-protection change.
    assert "local-models" not in _read("config/ai-providers.yaml")
    assert "orchestrator" in config_lib._EXPLICITLY_BLOCKED
    assert "provider-overrides" in config_lib._EXPLICITLY_BLOCKED

    # --- 7. AC 63: local-max-files default 1 propagation --------------------
    assert config_lib.DEFAULT_LOCAL_MAX_FILES == 1
    assert (
        orch["delegation"]["properties"]["local-max-files"]["default"] == 1
    )
    assert config_lib.resolve_delegation_limits({})["local-max-files"] == 1
    explicit_two = {
        "orchestrator": {"delegation": {"local-max-files": 2}}
    }
    assert (
        config_lib.resolve_delegation_limits(explicit_two)["local-max-files"]
        == 2
    )
    two_vars: dict = {}
    config_lib._build_orch_variables(two_vars, [], explicit_two, _REPO_ROOT)
    assert two_vars["LOCAL_MAX_FILES"] == "2"

    admin_html = _read("docs/ui/admin-ui.html")
    lmf_marker = '"data-delegation-key": "local-max-files"'
    lmf_index = admin_html.index(lmf_marker)
    lmf_window = admin_html[max(0, lmf_index - 400):lmf_index + 120]
    assert 'placeholder: "1"' in lmf_window

    # No current-default `local-max-files: 2` in spec/design; historical notes
    # (draft/vorher/Entwurf/arrow/verworfen) are allowed.
    historical_markers = (
        "draft", "entwurf", "vorher", "was 2", "→", "verworfen",
        "früher", "histor", "stand im",
    )
    default_two_re = re.compile(r"(?<!current-)(?:default|standard)\s*`?2`?")
    stale_defaults = []
    for rel_path in (
        "docs/specs/2026-12-26-local-model-routing-spec.md",
        "docs/specs/2026-12-26-local-model-routing-design.md",
    ):
        for lineno, line in enumerate(_read(rel_path).splitlines(), 1):
            lowered = line.lower()
            if "local-max-files" not in lowered:
                continue
            has_default_two = False
            for match in re.finditer("local-max-files", lowered):
                window = lowered[match.start():match.start() + 90]
                if default_two_re.search(window):
                    has_default_two = True
                    break
            if (
                has_default_two
                or re.search(
                    r"`?orchestrator\.delegation\.local-max-files`?\s*\|\s*"
                    r"integer\s*\|\s*`?2`?",
                    lowered,
                )
            ) and not any(marker in lowered for marker in historical_markers):
                stale_defaults.append(f"{rel_path}:{lineno}: {line}")
    assert stale_defaults == []

    design_text = _read("docs/specs/2026-12-26-local-model-routing-design.md")
    spec_text = _read("docs/specs/2026-12-26-local-model-routing-spec.md")
    assert any(
        line.startswith("| D5 |")
        and "local-max-files" in line
        and "Default 1" in line
        for line in design_text.splitlines()
    )
    assert any(
        line.startswith("| OQ-3 |") and "**1**" in line
        for line in design_text.splitlines()
    )
    assert any(
        line.startswith("| OQ-A10 |") and "**1**" in line
        for line in spec_text.splitlines()
    )

    # --- 8. Three-BC-exception golden scope (AC 64/77/88) -------------------
    rebaseline_lines = [
        line
        for line in _read(".meta-config/rebaseline-log.jsonl").splitlines()
        if line.strip()
    ]
    rebaseline_entries = [json.loads(line) for line in rebaseline_lines]
    rebaseline_entry = next(
        (
            entry
            for entry in reversed(rebaseline_entries)
            if "AC 64/77/88" in entry.get("reason", "")
        ),
        None,
    )
    assert rebaseline_entry is not None
    for token in ("D9", "D10", "D11", "AC 64/77/88"):
        assert token in rebaseline_entry["reason"]
    changed_keys = rebaseline_entry.get("changed_keys") or []
    assert changed_keys
    assert all(
        re.search(
            r"agents/(orchestrator|ideation|concept-specifier|concept-architect)\."
            r"(agent\.md|md|toml)$",
            key,
        )
        for key in changed_keys
    ), changed_keys
    changed_files = rebaseline_entry.get("changed_files") or []
    assert changed_files
    assert set(changed_files) == {
        ".meta-config/generated-file-hashes.json",
        "standalone/agents/orchestrator.md",
        "tests/fixtures/ac01-baseline/hashes.json",
        "tests/test_opencode_v2_surface.py",
    }

    ac01_test_text = _read("tests/test_ac01_render_identity.py")
    assert "Local model routing (D9/D10/D11" in ac01_test_text
    assert "AC 64/77/88" in ac01_test_text
    assert "8.22.0" in ac01_test_text

    assert "Rebaseline (local model routing D9/D10/D11" in _read(
        "tests/fixtures/topology-golden/README.md"
    )
    slimming_readme = _read("tests/fixtures/slimming-golden/README.md")
    assert "Diff manifest — local model routing (D9/D10/D11 rebaseline" in (
        slimming_readme
    )

    for golden in (
        "tests/fixtures/compact-golden/orchestrator.md",
        "tests/fixtures/slimming-golden/orchestrator.md",
        "tests/fixtures/topology-golden/orchestrator.declared-primary.md",
    ):
        golden_text = _read(golden)
        assert "Runtime local-delegation instructions" in golden_text, golden
        assert "Write verification (D9" in golden_text, golden
        assert "SPAWN_COUNTS" in golden_text, golden

    non_orchestrator_golden = _read("tests/fixtures/slimming-golden/developer.md")
    assert "Runtime local-delegation instructions" not in non_orchestrator_golden
    assert "SPAWN_COUNTS" not in non_orchestrator_golden

    generated_hashes_text = _read(".meta-config/generated-file-hashes.json")
    assert "_wf-orchestrator-reference" not in generated_hashes_text

    for template, version in (
        ("agents/1-generic/orchestrator.md", "8.28.0"),
        ("agents/1-generic/ideation.md", "1.17.0"),
        ("agents/1-generic/concept-specifier.md", "1.7.0"),
        ("agents/1-generic/concept-architect.md", "1.5.0"),
    ):
        assert f'version: "{version}"' in _read(template), template

    # --- 9. Docs index / trace anchor (IC-8) --------------------------------
    index_text = _read("docs/INDEX.md")
    assert "| Local Model Routing — Spec | Entwurf | 2026-12-26 |" in index_text
    assert "| Local Model Routing — Design | Entwurf | 2026-12-26 |" in index_text
    assert "plans/2026-12-26-local-model-routing-plan.md" in index_text
    assert "spec-id: SPEC-local-model-routing" in design_text

    # BC model-resolution coverage exists (AC 46).
    assert "def test_bc_matrix_without_new_keys_unchanged" in _read(
        "tests/test_local_model_routing_resolver.py"
    )
