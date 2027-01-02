"""Routing model: validate and merge framework routing with project overrides.

Single place for the merge and validation rules of intent routing (spec
``docs/specs/2026-12-31-intent-routing-manifest-spec.md``, IC-2 and IC-4 to
IC-7). Stage 1a covers framework roles (``config/role-defaults.yaml``) and
``routing-overrides`` from the project config.

The resolver never raises and never mutates its inputs. It reports in three
severities; every message reads ``"<code>: <source>: <path>: <text>"``:

- ``violations``: abort the sync, HTTP 400;
- ``warnings``: the affected value is ignored during a grace period, or the
  value is legal but noteworthy. :func:`routing_write_errors` tells them apart;
- ``notes``: information only.
"""
from __future__ import annotations

import copy
import difflib
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .active_set import ActiveSet, role_emitted_for_provider
from .delegation_table import _derive_addressability
from .intent_routing import _VALID_FORMATS, resolve_routing_format
from .io import SyncError
from .pipelines import load_quality_pipelines, pipeline_delegate_targets, signal_problems
from .providers import load_providers_config, resolve_providers
from .role_config import _DEFAULT_SECURITY_CRITICAL_ROLES, load_roles_config
from .routing_fragments import (  # noqa: F401 - entries and codes live in the fragment module
    SCHEMA_VERSION, _BOOLEAN_FIELDS, _DEPRECATED, _DISPATCH_FIELDS, _FIELDS,
    _INVALID, _NO_EFFECT, _NOT_ALLOWED, _OVERRIDE_FIELDS, _UNKNOWN_INTENT,
    _entry_findings, _has_dispatch_texts, collect_sources, validate_routing_entry,
)
from .routing_complexity import build_scale, complexity_findings
from .routing_fragments import RoutingSource as _RoutingSource
from .routing_scale import known_rule_levels, merge_scale
from .routing_selection import (
    IMPLEMENT, matrix_clamp_warnings, model_path_groups, model_selections, selection_findings,
)
from .routing_source import (
    load_routed_roles,
    load_routing_manifest,
    manifest_location_findings,
)
from .routing_text import (
    _bounded_text_problem, _join, _message, _shown, _yaml_list, deprecated_config_keys,
    match_triggers, not_for_cycle_messages,
)
from .routing_text import find_not_for_cycles  # noqa: F401 - re-exported
from .skills import load_external_skills_config
from .tier_mapping import task_size_limits

# Hidden build variable that carries the per-sync model to the render stages.
ROUTING_MODEL_KEY = "_ROUTING_MODEL"

# Warnings a sync tolerates for now but a new save must not introduce.
_GRACE_CODES = frozenset({_INVALID, _UNKNOWN_INTENT, _DEPRECATED, _NO_EFFECT, "routing.scale-drift"})
_GRACE_HINT = " (ignored for now, will become an error)"

# Project entries of the collision lint (IC-9): reason is required for accepted.
_COLLISION_FIELDS = ("pair", "resolved_by", "reason")
_COLLISION_REASONS = ("accepted", "not_for", "priority")


@dataclass(frozen=True)
class RoutingModel:
    """Effective routing of one project.

    ``roles`` maps every framework role to its role-defaults entry with the
    overrides merged into ``routing``, so consumers of the routed role register
    can read it unchanged.
    """

    roles: Mapping[str, Mapping[str, Any]]
    targets: tuple[str, ...]     # active roles without the orchestrator, sorted
    sources: Mapping[str, str]   # "e2e-tester.triggers" -> "framework, plugin:playwright"
    violations: tuple[str, ...]
    warnings: tuple[str, ...]
    notes: tuple[str, ...]
    detail_file: bool = True     # routing-overrides.detail-file, default when invalid
    skill_targets: tuple[str, ...] = ()  # active approved skill roles, sorted
    selections: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    path_groups: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    security_roles: tuple[str, ...] = ()  # tier-override-policy.security-critical-roles
    complexity: Mapping[str, Any] = field(default_factory=dict)
    size_limits: Mapping[str, int | None] = field(default_factory=dict)


# Entry validation lives in routing_fragments.py (re-exported above).


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------

def _mapping(value: object) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _flat_entry(role_info: Mapping[str, Any]) -> Any:
    """The role's routing block, the entry's fields (IC-4 field names)."""
    return role_info.get("routing") or {}


def _merge_entry(role_info: Mapping[str, Any], entry: Mapping[str, Any]) -> dict:
    """Return a copy of ``role_info`` with the entry's fields replaced."""
    routing = {**_mapping(role_info.get("routing")), **copy.deepcopy(dict(entry))}
    merged = {**role_info, "routing": routing}
    if _derive_addressability(merged)[0] == "name_only":
        for field in _DISPATCH_FIELDS:
            routing.pop(field, None)
    return merged


def _is_unreachable_keyword_role(role_info: dict) -> bool:
    if _derive_addressability(role_info)[0] != "keyword":
        return False
    routing = _mapping(role_info.get("routing"))
    examples = routing.get("examples")
    if isinstance(examples, Mapping) and not any(examples.values()):
        routing = {**routing, "examples": None}
    return not (routing.get("triggers") or routing.get("examples"))


def _triggers(role_info: Mapping[str, Any]) -> list[str]:
    triggers = _mapping(role_info.get("routing")).get("triggers")
    return [t for t in triggers if isinstance(t, str)] if isinstance(triggers, list) else []


class _Resolver:
    """Collects findings while one model is built."""

    def __init__(self, root: Path, project_root: Path, config: Mapping[str, Any],
                 active_set: ActiveSet, *, everything: bool = False) -> None:
        self.root = root
        self.project_root = Path(project_root)
        self.config = _mapping(config)
        self.active_set = active_set
        self.violations: set[str] = set()
        self.warnings: set[str] = set()
        self.notes: set[str] = set()
        self.sources: dict[str, str] = {}
        self.detail_file = True
        self.selections: dict[str, Mapping[str, Any]] = {}
        self.path_groups: dict[str, tuple[str, ...]] = {}
        self.security_roles: tuple[str, ...] = ()
        self.complexity: Mapping[str, Any] = {}
        self.size_limits = task_size_limits(self.config)
        if not isinstance(config, Mapping):
            self._violation(_INVALID, "config", f"expected a mapping, got {_shown(config)}")
        self.framework, self.protected = self._load_framework()
        self.intents = self._load_intents()
        self.roles: dict[str, Mapping[str, Any]] = dict(self.framework)
        self.collected = collect_sources(
            self.root, self.project_root, self.config,
            framework_roles=tuple(self.framework), everything=everything)
        self.skill_roles: set[str] = set()
        self.known_skill_roles: frozenset[str] = self.collected.known_roles
        self.owner_paths: dict[str, tuple[str, str]] = {}
        self.declared_project_roles = frozenset(
            role for role in _mapping(self.config.get("project-roles")) if isinstance(role, str))

    # -- framework data ----------------------------------------------------

    def _load_framework(self) -> tuple[dict, dict[str, list[str]]]:
        """Return the framework roles and the triggers of the protected roles."""
        self.location_findings: list[tuple[str, str, str]] = []
        try:
            raw = load_roles_config(self.root)
        except Exception as error:  # noqa: BLE001 - reported, the resolver never raises
            self.violations.add(_message(
                "routing.missing-entry", "framework", "config/role-defaults.yaml",
                str(error)))
            return {}, {}
        try:
            manifest = load_routing_manifest(self.root)
        except SyncError as error:
            # load_routing_manifest messages already carry code, source and path.
            self.violations.add(str(error))
            return {}, {}
        raw_complexity = manifest.get("complexity")
        if raw_complexity is not None:
            scale_problems = complexity_findings(raw_complexity)
            self.violations.update(scale_problems)
            if not scale_problems:
                self.complexity = build_scale(raw_complexity)
        try:
            roles = load_routed_roles(self.root)
        except SyncError as error:
            self.violations.add(str(error))
            return {}, {}
        if not roles:
            self.violations.add(_message(
                "routing.missing-entry", "framework", "config/role-defaults.yaml",
                "no roles found"))
        self.location_findings = manifest_location_findings(
            raw.get("roles") or {}, manifest)
        roles = {role: info for role, info in roles.items() if isinstance(info, Mapping)}
        critical = _mapping(raw.get("tier-override-policy")).get("security-critical-roles")
        if not isinstance(critical, list):
            critical = _DEFAULT_SECURITY_CRITICAL_ROLES
        self.security_roles = tuple(
            r for r in critical if isinstance(r, str) and r in roles)
        raw_selections = manifest.get("selections")
        raw_groups = manifest.get("path-groups")
        selections = raw_selections if isinstance(raw_selections, Mapping) else {}
        groups = raw_groups if isinstance(raw_groups, Mapping) else {}
        levels = tuple(self.complexity.get("order", ()))
        selections = self._known_rule_levels(selections, "framework", levels)
        self.selections = model_selections(selections)
        self.path_groups = model_path_groups(groups)
        for finding in selection_findings(
                selections, groups, known_roles=frozenset(roles),
                source="framework", path="selections", levels=levels):
            self.violations.add(finding)
        return roles, {r: _triggers(roles[r]) for r in critical if isinstance(r, str) and r in roles}

    def _known_rule_levels(self, selections: Mapping, source: str,
                           levels: tuple[str, ...]) -> dict:
        """Drop lost classes from selection rules; a rule without classes rests (OE-25)."""
        result = {}
        for name, entry in selections.items():
            if isinstance(entry, Mapping) and isinstance(entry.get("rules"), list):
                rules = []
                for index, rule in enumerate(entry["rules"]):
                    if not isinstance(rule, Mapping):
                        rules.append(rule)
                        continue
                    kept, lost = known_rule_levels(rule, levels)
                    if lost:
                        path = f"selections.{name}.rules[{index}].complexity"
                        self.warnings.add(_message(
                            "routing.scale-drift", source, path,
                            f"class(es) {', '.join(str(item) for item in lost)} are not in "
                            "the scale (any more), the rule skips them"))
                    if kept is None:
                        continue
                    rules.append(kept)
                entry = {**entry, "rules": rules}
            result[name] = entry
        return result

    def _load_intents(self) -> Mapping:
        try:
            intents = load_routing_manifest(self.root)["intents"]
        except SyncError as error:
            # The manifest error already carries code, source and path.
            self.violations.add(str(error))
            return {}
        return _mapping(intents)

    def check_framework(self) -> None:
        for path, code, text in self.location_findings:
            self.violations.add(_message(code, "framework", path, text))
        for role, info in self.framework.items():
            entry = _flat_entry(info)
            self.violations.update(validate_routing_entry(
                entry, path=f"roles.{role}", kind="framework",
                known_targets=self._known_targets(role), intents=self.intents))
            for field in _mapping(entry):
                self.sources[f"{role}.{field}"] = "framework"

    def _known_targets(self, role: str) -> frozenset[str]:
        roles = (set(self.framework) | set(self.active_set.known_roles)
                 | set(self.known_skill_roles) | set(self.declared_project_roles))
        try:
            skills = load_external_skills_config(self.root)["skills"].values()
            roles |= {_mapping(skill).get("role") for skill in skills} - {None}
        except Exception:  # noqa: BLE001 - only costs the better message
            pass
        roles |= pipeline_delegate_targets(self.root, self.config)
        return frozenset(roles - {role, "orchestrator"})

    def check_pipeline_signals(self) -> None:
        project = _mapping(self.config.get("quality-pipelines"))
        try:
            framework = load_quality_pipelines(str(self.root))
        except Exception as error:  # noqa: BLE001 - reported, the resolver never raises
            framework = {}
            self.violations.add(_message(
                "routing.missing-entry", "framework", "config/role-defaults.yaml", str(error)))
        for section, name, problem in signal_problems(framework, project):
            source = "project" if section else "framework"
            prefix = f"quality-pipelines.{section}" if section else "quality_pipelines"
            self.violations.add(_message(
                _INVALID, source, f"{prefix}.{name}.signal_keywords", problem))

    # -- fragments: owners, plugins, extension -----------------------------

    def apply_sources(self) -> None:
        """Merge owners, then plugin and extension contributions (IC-5)."""
        self.violations.update(self.collected.errors)
        self.warnings.update(self.collected.warnings)
        self._add_project_role_bases()
        for source in self.collected.sources:
            if source.kind == "skill":
                self.skill_roles.add(source.role)
            if source.kind in ("skill", "project-role"):
                self._set_owner(source)
        for source in self.collected.sources:
            if source.kind in ("plugin", "extension"):
                self._apply_contribution(source)
        for contribution in self.collected.selection_contributions:
            self._apply_selection_contribution(contribution)
        for group in self.collected.path_group_contributions:
            self.path_groups[group.name] = (
                self.path_groups.get(group.name, ()) + group.patterns)

    def _apply_selection_contribution(self, contribution: Any) -> None:
        rules = self._prefixed_rules(contribution, contribution.entry.get("rules", []))
        current = self.selections.get(contribution.name)
        if current is None:
            entry = copy.deepcopy(dict(contribution.entry))
            entry["rules"] = rules
            self.selections[contribution.name] = entry
            return
        existing = [r for r in current.get("rules", []) if isinstance(r, Mapping)]
        self.selections[contribution.name] = {**current, "rules": [*existing, *rules]}

    @staticmethod
    def _prefixed_rules(contribution: Any, rules: object) -> list[dict]:
        if not isinstance(rules, list):
            return []
        prepared = []
        for rule in rules:
            if not isinstance(rule, Mapping):
                continue
            copied = copy.deepcopy(dict(rule))
            copied["id"] = f"{contribution.source}:{copied.get('id')}"
            copied["source"] = contribution.source
            prepared.append(copied)
        return prepared

    def _add_project_role_bases(self) -> None:
        """Declared project roles without a routing block still take overrides."""
        for role, raw in _mapping(self.config.get("project-roles")).items():
            if (not isinstance(role, str) or role in self.roles
                    or not isinstance(raw, Mapping)
                    or any(str(key).startswith("routing") for key in raw)):
                continue
            info = {key: raw[key] for key in
                    ("short_desc", "description", "workflow_tier", "handoff") if key in raw}
            self.roles[role] = {**info, "routing": {}}

    def _set_owner(self, source: _RoutingSource) -> None:
        info = dict(source.info) if isinstance(source.info, Mapping) else {}
        entry = copy.deepcopy(dict(source.entry))
        merged = _merge_entry(info, entry)
        self.roles[source.role] = merged
        for field in merged["routing"]:
            self.sources[f"{source.role}.{field}"] = source.name
        self.owner_paths[source.role] = (source.name, source.path)

    def _is_active_role(self, role: str) -> bool:
        return role in self.active_set.roles or role in self.skill_roles

    def _apply_contribution(self, source: _RoutingSource) -> None:
        if source.role not in self.roles or not self._is_active_role(source.role):
            message = _message(
                "routing.inactive-role", source.name, source.path,
                "role is not active in this project, the contribution has no effect")
            if source.kind == "plugin":
                self.notes.add(message)
            else:
                self.warnings.add(message)
            return
        self._append_triggers(source)

    def _append_triggers(self, source: _RoutingSource) -> None:
        routing = dict(self.roles[source.role].get("routing") or {})
        present = list(routing.get("triggers") or [])
        known = {trigger.casefold() for trigger in present}
        added = [t for t in source.entry["triggers"]
                 if not (t.casefold() in known or known.add(t.casefold()))]
        if not added or _derive_addressability(self.roles[source.role])[0] != "keyword":
            return
        self.roles[source.role] = {
            **self.roles[source.role], "routing": {**routing, "triggers": present + added}}
        key = f"{source.role}.triggers"
        self.sources[key] = (f"{self.sources[key]}, {source.name}"
                             if key in self.sources else source.name)

    def check_unreachable_keyword_roles(self) -> None:
        """A keyword role needs a trigger or example on the merged result (IC-4)."""
        for role, info in self.roles.items():
            if role in self.framework or not _is_unreachable_keyword_role(dict(info)):
                continue
            source, path = self.owner_paths.get(
                role, ("project", f"project-roles.{role}.routing"))
            self.violations.add(_message(
                _INVALID, source, path, "a keyword role needs at least one trigger or example"))

    # -- routing-overrides -------------------------------------------------

    def _violation(self, code: str, path: str, text: str) -> None:
        self.violations.add(_message(code, "override", path, text))

    def _warning(self, code: str, path: str, text: str) -> None:
        self.warnings.add(_message(code, "override", path, text))

    def _check_format(self, path: str, value: object) -> None:
        if isinstance(value, str) and value in _VALID_FORMATS:
            return
        hint = '; YAML reads an unquoted off as false, write format: "off"' if value is False else ""
        self._violation(_INVALID, path, f"expected one of {', '.join(sorted(_VALID_FORMATS))}, "
                        f"got {_shown(value)}{hint}")

    def check_deprecated_keys(self) -> None:
        # No routing.* code: a legacy key must never reject a routing save.
        for path, text in deprecated_config_keys(self.config, _GRACE_HINT):
            self.warnings.add(_message("config.deprecated-key", "project", path, text))

    def check_provider_overrides(self) -> None:
        for provider, block in _mapping(self.config.get("provider-overrides")).items():
            sub = _mapping(block).get("routing-overrides")
            path = f"provider-overrides.{provider}.routing-overrides"
            if sub is not None and not isinstance(sub, Mapping):
                self._violation(_INVALID, path, f"expected a mapping, got {_shown(sub)}")
            for key, value in _mapping(sub).items():
                if key == "format":
                    self._check_format(f"{path}.format", value)
                else:
                    self._violation(_NOT_ALLOWED, f"{path}.{key}", "only 'format' is allowed here")

    def apply_overrides(self) -> None:
        overrides = self.config.get("routing-overrides")
        if overrides is None:
            return
        if not isinstance(overrides, Mapping):
            self._violation(_INVALID, "routing-overrides",
                            f"expected a mapping, got {_shown(overrides)}")
            return
        for key, value in overrides.items():
            path = f"routing-overrides.{key}"
            if key == "schema":
                if type(value) is not int or value != SCHEMA_VERSION:
                    self._violation("routing.unsupported-schema", path,
                                    f"unsupported version {_shown(value)}, supported: {SCHEMA_VERSION}")
            elif key == "format":
                self._check_format(path, value)
            elif key == "detail-file":
                if isinstance(value, bool):
                    self.detail_file = value
                else:
                    self._warning(_INVALID, path,
                                  f"expected true or false, got {_shown(value)}{_GRACE_HINT}")
            elif key == "table-in-orchestrator":
                self._warning(_DEPRECATED, path, f"has no effect, remove it{_GRACE_HINT}")
            elif key == "pipelines":
                self._warning(_DEPRECATED, path, self._pipelines_replacement(value) + _GRACE_HINT)
            elif key == "resolved-collisions":
                self._check_resolved_collisions(value)
            elif key == "selections":
                self._apply_selection_overrides(value)
            elif key == "complexity":
                self._apply_complexity_override(value)
            elif key != "roles":
                self._violation(_NOT_ALLOWED, path, "key is unknown or not allowed here")
        if overrides.get("roles") is not None:
            self._apply_role_overrides(overrides["roles"])

    def _apply_complexity_override(self, value: object) -> None:
        base = "routing-overrides.complexity"
        if not isinstance(value, Mapping):
            self._violation(_INVALID, base, f"expected a mapping, got {_shown(value)}")
            return
        for field in sorted(value, key=str):
            if field != "default":
                self._violation(_NOT_ALLOWED, _join(base, str(field)),
                                "only 'default' is allowed here")

    def _apply_selection_overrides(self, entries: object) -> None:
        base = "routing-overrides.selections"
        if not isinstance(entries, Mapping):
            self._violation(_INVALID, base, f"expected a mapping, got {_shown(entries)}")
            return
        for name in sorted(entries, key=str):
            path = f"{base}.{name}"
            entry = entries[name]
            if not isinstance(name, str) or name not in self.selections:
                self._violation(_INVALID, path, f"unknown selection {_shown(name)}")
                continue
            if not isinstance(entry, Mapping):
                self._violation(_INVALID, path, f"expected a mapping, got {_shown(entry)}")
                continue
            current = self.selections.get(name)
            has_matrix = isinstance(current, Mapping) and "matrix" in current
            allowed = {"disable-rules"} | ({"cells"} if has_matrix else set())
            for field in sorted(entry, key=str):
                if field not in allowed:
                    self._violation(_NOT_ALLOWED, _join(path, str(field)),
                                    "only 'disable-rules' is allowed here" if field != "cells"
                                    else "only allowed for a selection with a matrix")
            if "cells" in entry and "cells" in allowed and not isinstance(entry["cells"], list):
                self._violation(_INVALID, _join(path, "cells"),
                                f"expected a list, got {_shown(entry['cells'])}")
            if "disable-rules" not in entry:
                if not entry:
                    self._violation(_INVALID, path, "expected disable-rules or cells")
                continue
            disabled = entry.get("disable-rules")
            if not isinstance(disabled, list) or not all(isinstance(x, str) for x in disabled):
                self._violation(_INVALID, _join(path, "disable-rules"),
                                f"expected a list of rule ids, got {_shown(disabled)}")
                continue
            self._disable_selection_rules(name, disabled, _join(path, "disable-rules"))

    def _disable_selection_rules(self, name: str, disabled: list, path: str) -> None:
        current = self.selections.get(name)
        if not isinstance(current, Mapping):
            return
        rules = [r for r in current.get("rules", []) if isinstance(r, Mapping)]
        by_id = {r.get("id"): r for r in rules}
        removed = set()
        for rule_id in dict.fromkeys(disabled):
            rule = by_id.get(rule_id)
            if rule is None:
                self._violation(_INVALID, path,
                                f"unknown rule id {_shown(rule_id)} in selection "
                                f"{_shown(name)}")
                continue
            removed.add(rule_id)
            security = sorted({role for role in rule.get("roles", [])
                               if isinstance(role, str) and role in self.security_roles})
            if security:
                self.warnings.add(_message(
                    "routing.security-rule-disabled", "override", path,
                    f"disables rule {_shown(rule_id)} of selection {_shown(name)} "
                    f"that names security role(s) {', '.join(security)}"))
        if removed:
            self.selections[name] = {
                **current, "rules": [r for r in rules if r.get("id") not in removed]}

    def merge_scale(self) -> None:
        """Project classes, default and cells (IC-17); the floor stays with the framework."""
        entry = self.selections.get(IMPLEMENT)
        if not self.complexity or not entry or "matrix" not in entry:
            return                                      # a broken framework scale is reported already
        overrides = _mapping(self.config.get("routing-overrides"))
        selection = _mapping(_mapping(overrides.get("selections")).get(IMPLEMENT))
        cells = selection.get("cells")
        cells_valid = "cells" not in selection or isinstance(cells, list)
        if not cells_valid:
            cells = None          # already reported by _apply_selection_overrides
        result = merge_scale(
            self.complexity, entry["matrix"],
            extension=_mapping(self.config.get("routing-extensions")).get("complexity"),
            default=_mapping(overrides.get("complexity")).get("default"),
            cells=cells,
            known_roles=self.active_set.known_roles)
        self.violations.update(result.errors)
        self.warnings.update(result.warnings)
        if not cells_valid:
            return                # no partial effect: the framework scale stays in force
        self.complexity = result.scale
        self.selections[IMPLEMENT] = {**entry, "matrix": result.matrix}
        self.sources.update(dict.fromkeys(result.effective, "override"))

    def check_selections(self) -> None:
        active = (set(self.active_set.roles) | self.skill_roles) - {"orchestrator"}
        for name in sorted(self.selections, key=str):
            entry = self.selections[name]
            if not isinstance(entry, Mapping):
                continue
            rules = [r for r in entry.get("rules", []) if isinstance(r, Mapping)]
            named: list[str] = []
            for rule in rules:
                for role in rule.get("roles", []):
                    if isinstance(role, str) and role not in named:
                        named.append(role)
            active_named = [role for role in named if role in active]
            for role in named:
                if role not in active:
                    self.notes.add(_message(
                        "routing.inactive-role", "selection", f"selections.{name}",
                        f"role {_shown(role)} is not active in this project, the stage "
                        "role takes over"))
            if entry.get("pick") == "all" and len(active_named) > 8:
                self.warnings.add(_message(
                    "routing.selection-size", "selection", f"selections.{name}",
                    f"names {len(active_named)} different active roles, at most 8 "
                    "are recommended"))

    def _check_resolved_collisions(self, value: object) -> None:
        """Validate the project collision entries (IC-9, AC-26)."""
        base = "routing-overrides.resolved-collisions"
        if not isinstance(value, list):
            self._violation(_INVALID, base, f"expected a list, got {_shown(value)}")
            return
        for index, entry in enumerate(value):
            path = f"{base}[{index}]"
            if not isinstance(entry, Mapping):
                self._violation(_INVALID, path, f"expected a mapping, got {_shown(entry)}")
                continue
            for field in sorted(entry, key=str):
                if field not in _COLLISION_FIELDS:
                    self._violation(
                        _INVALID, _join(path, str(field)),
                        "field is unknown; allowed: pair, resolved_by, reason")
            pair = entry.get("pair")
            if not isinstance(pair, str) or not pair.strip():
                self._violation(_INVALID, f"{path}.pair",
                                f"expected the pair text, got {_shown(pair)}")
            kind = entry.get("resolved_by")
            if kind not in _COLLISION_REASONS:
                self._violation(
                    _INVALID, f"{path}.resolved_by",
                    f"expected one of {', '.join(_COLLISION_REASONS)}, got {_shown(kind)}")
            if "reason" in entry or kind == "accepted":
                problem = _bounded_text_problem(entry.get("reason"), 1, 250,
                                                allow_semicolon=True)
                if problem:
                    self._violation(_INVALID, f"{path}.reason", problem)

    @staticmethod
    def _pipelines_replacement(value: object) -> str:
        moved = [
            f"quality-pipelines.overrides.{name}.signal_keywords: "
            f"{_yaml_list(pipeline['signal_keywords'])}"
            for name, pipeline in _mapping(value).items()
            if isinstance(_mapping(pipeline).get("signal_keywords"), list)
        ]
        return "has no effect, " + (f"replace it with {'; '.join(moved)}" if moved else "remove it")

    def _apply_role_overrides(self, entries: object) -> None:
        if not isinstance(entries, Mapping):
            self._warning(_INVALID, "routing-overrides.roles",
                          f"expected a mapping of role names, got {_shown(entries)}{_GRACE_HINT}")
            return
        applied = False
        for role in sorted(entries, key=str):
            if role in self.roles:
                applied |= self._apply_role_override(role, entries[role])
            else:
                self._report_foreign_role(role)
        if applied and not self._has_surface():
            self._warning("routing.no-surface", "routing-overrides.roles",
                          "no provider gets a routing block (format off or main-chat mode)")

    def _report_foreign_role(self, role: object) -> None:
        path = f"routing-overrides.roles.{role}"
        if (role in self.known_skill_roles or role in self.declared_project_roles
                or role in self.active_set.known_roles):
            self._warning("routing.inactive-role", path,
                          "role is not active in this project, the override has no effect")
            return
        nearest = difflib.get_close_matches(str(role), sorted(self.framework), n=1, cutoff=0.6)
        hint = f", did you mean '{nearest[0]}'?" if nearest else ""
        self._violation("routing.unknown-role", path, f"unknown role{hint}")

    def _apply_role_override(self, role: str, entry: object) -> bool:
        """Merge one override; return whether any field became effective."""
        path = f"routing-overrides.roles.{role}"
        base = self.roles[role]
        findings = _entry_findings(entry, "override", self.intents, self._known_targets(role))
        fields = _mapping(entry)
        if fields.get("direct_dispatch") is True and not _has_dispatch_texts(
                _mapping(base.get("routing"))):
            findings.append(("direct_dispatch", _INVALID,
                             "no operation and condition exist for this role, remove the field"))
        if role == "orchestrator":  # only its size_class has a consumer (model bracket)
            reported = {field for field, _code, _text in findings}
            findings += [(field, _INVALID,
                          "the orchestrator is never a dispatch target, remove the field")
                         for field in fields if field not in reported | {"size_class"}]
        rejected = {field for field, _code, _text in findings}
        for field, code, text in findings:
            if code in (_NOT_ALLOWED, "routing.unknown-delegate"):
                self._violation(code, _join(path, field), text)
            else:
                self._warning(code, _join(path, field), text + _GRACE_HINT)

        if fields and not self._is_active_role(role):
            self._warning("routing.inactive-role", path, "role is not active in this project, "
                          "the override has no effect")
            return False
        accepted = {field: value for field, value in fields.items() if str(field) not in rejected}
        if ("direct_dispatch" in accepted
                and not _mapping(self.config.get("orchestrator")).get(
                    "direct-dispatch-enabled", True)):
            accepted.pop("direct_dispatch")
            self.notes.add(_message(
                _NO_EFFECT, "override", f"{path}.direct_dispatch",
                "has no effect while direct dispatch is disabled"))
        merged = _merge_entry(base, accepted)
        if accepted and _is_unreachable_keyword_role(merged):
            text = "a keyword role needs at least one trigger or example"
            if not rejected & set(_DISPATCH_FIELDS):
                self._violation(_INVALID, path, text)
                return False
            # Its own triggers are in the grace period, so the consequence is too.
            self._warning(_INVALID, f"{path}.addressability", text + _GRACE_HINT)
            accepted.pop("addressability", None)
            merged = _merge_entry(base, accepted)
        if not accepted:
            return False

        if _derive_addressability(merged)[0] == "name_only":
            for field in _DISPATCH_FIELDS:
                self.sources.pop(f"{role}.{field}", None)
                if accepted.pop(field, None):
                    self.notes.add(_message(_NO_EFFECT, "override", f"{path}.{field}",
                                            "has no effect while the role is name_only"))
        self.roles[role] = merged
        self.sources.update({f"{role}.{field}": "override" for field in accepted})
        self._check_protected(role, path, _triggers(base), _triggers(merged))
        return bool(accepted)

    def _check_protected(self, role: str, path: str, before: list[str], after: list[str]) -> None:
        """Make diverted requests of security-critical roles visible (IC-7)."""
        known = {trigger.casefold() for trigger in before}
        for trigger in after:
            if trigger.casefold() in known:
                continue
            hit = sorted(
                other for other, triggers in self.protected.items()
                if other != role
                and any(match_triggers(trigger, t) in ("exact", "token") for t in triggers))
            if hit:
                self._warning("routing.protected-trigger", f"{path}.triggers",
                              f"{_shown(trigger)} can divert requests from {', '.join(hit)}")
        if role in self.protected:
            kept = {trigger.casefold() for trigger in after}
            lost = [trigger for trigger in before if trigger.casefold() not in kept]
            if lost:
                self._warning("routing.protected-trigger", path,
                              f"removes {_shown(lost)} from a security-critical role")

    def check_not_for_cycles(self) -> None:
        entries = {role: cases for role, info in self.roles.items()
                   if isinstance(cases := _mapping(info.get("routing")).get("not_for"), list)}
        self.violations.update(not_for_cycle_messages(entries, self.sources))

    def _has_surface(self) -> bool:
        """Whether at least one active provider renders a routing block."""
        config = dict(self.config)
        try:
            return any(
                role_emitted_for_provider("orchestrator", None, config, provider)
                and resolve_routing_format(config, provider) != "off"
                for provider in resolve_providers(config, load_providers_config(self.root)))
        except Exception:  # noqa: BLE001 - invalid format or provider is reported elsewhere
            return True


def resolve_routing_model(
    agent_meta_root: Path,
    project_root: Path,
    config: Mapping[str, Any],
    active_set: ActiveSet,
    *,
    everything: bool = False,
) -> RoutingModel:
    """Build the effective routing model of a project (IC-5).

    ``everything=True`` includes every approved skill and every catalog plugin
    regardless of activation (the framework view).
    """
    resolver = _Resolver(Path(agent_meta_root), Path(project_root), config, active_set,
                         everything=everything)
    resolver.check_framework()
    resolver.check_pipeline_signals()
    resolver.check_deprecated_keys()
    resolver.check_provider_overrides()
    resolver.apply_sources()
    resolver.apply_overrides()
    resolver.merge_scale()
    resolver.check_selections()
    resolver.check_not_for_cycles()
    resolver.check_unreachable_keyword_roles()
    skill_targets = tuple(sorted(resolver.skill_roles))
    model = RoutingModel(
        roles=resolver.roles,
        targets=tuple(sorted(
            (set(active_set.roles) | set(skill_targets)) - {"orchestrator"})),
        sources=resolver.sources,
        violations=tuple(sorted(resolver.violations)),
        warnings=tuple(sorted(resolver.warnings)),
        notes=tuple(sorted(resolver.notes)),
        detail_file=resolver.detail_file,
        skill_targets=skill_targets,
        selections=resolver.selections,
        path_groups=resolver.path_groups,
        security_roles=resolver.security_roles,
        complexity=resolver.complexity,
        size_limits=resolver.size_limits,
    )
    clamp = matrix_clamp_warnings(model, resolver.config)
    if clamp:
        model = replace(model, warnings=tuple(sorted({*model.warnings, *clamp})))
    return model


def framework_active_set(agent_meta_root: Path) -> ActiveSet:
    """Framework ActiveSet: every ``role-defaults`` role counts as active (project-free)."""
    roles = frozenset(load_roles_config(Path(agent_meta_root))["roles"])
    return ActiveSet(
        roles=roles,
        routable=roles,
        known_roles=roles,
        sources={role: "framework" for role in sorted(roles)},
        gates={},
        gate_dropped=(),
        missing_template=(),
        producers={},
        raw_roles=None,
    )


def framework_routing_model(agent_meta_root: Path) -> RoutingModel:
    """Model of the framework itself: every role counts as active, no project input.

    Uses :func:`framework_active_set`; the collision check builds the framework
    stock during sync, keeping the per-sync "one ActiveSet" guarantee intact.
    """
    root = Path(agent_meta_root)
    nowhere = root / ".tmp" / "no-project"
    everyone = framework_active_set(root)
    return resolve_routing_model(root, nowhere, {}, everyone, everything=True)


def routing_write_errors(model: RoutingModel) -> list[str]:
    """Findings that reject a save: violations plus values in the grace period."""
    grace = [w for w in model.warnings if w.split(": ", 1)[0] in _GRACE_CODES]
    return sorted([*model.violations, *grace])
