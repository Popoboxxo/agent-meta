"""Routing fragments: collect sources and validate their envelope (IC-3, IC-4, IC-7).

Fragments live in ``config/skills-registry.yaml``, ``config/plugin-catalog.yaml``
or in the project config (``project-roles.<r>.routing``, ``routing-extensions``).
External skill repositories are never read (OE-6 A); the register description is
the only skill source. This module also owns the entry schema because
``routing_manifest`` re-exports ``validate_routing_entry`` at its documented
location and would otherwise exceed the line limit.
"""
from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .delegation_table import _normalize_language
from .discovery import PROJECT_ROLE_KEY_RE
from .io import _normalize_enabled_config
from .path_glob import glob_error
from .pipelines import pipeline_delegate_targets
from .registry_query import (
    load_plugin_catalog,
    resolve_active_external_tools,
    resolve_active_mcp_servers,
)
from .role_config import _DEFAULT_SECURITY_CRITICAL_ROLES, load_roles_config
from .routing_complexity import build_scale, complexity_findings
from .routing_scale import known_rule_levels, merge_scale
from .routing_selection import selection_findings
from .routing_source import load_routed_roles, load_routing_manifest
from .routing_text import (
    _bounded_text_problem, _clean_key, _join, _message, _not_for_problem, _shown,
    match_triggers, not_for_delegate_findings,
)
from .skills import _skill_is_active, load_external_skills_config

SCHEMA_VERSION = 1

_INVALID = "routing.invalid-entry"
_NOT_ALLOWED = "routing.field-not-allowed"
_UNKNOWN_INTENT = "routing.unknown-intent"
_DEPRECATED = "routing.deprecated-key"
_NO_EFFECT = "routing.no-effect"

_OVERRIDE_FIELDS = frozenset({
    "triggers", "examples", "not_for", "priority", "addressability",
    "name_only_reason", "orchestrator_only", "intents", "size_class",
    "direct_dispatch",
})
# Fields each kind of entry may carry (IC-4).
_FIELDS = {
    "framework": _OVERRIDE_FIELDS | {
        "direct_dispatch_order", "direct_dispatch_operation",
        "direct_dispatch_condition", "parallel",
    },
    "override": _OVERRIDE_FIELDS,
    "project-role": _OVERRIDE_FIELDS | {
        "direct_dispatch_order", "direct_dispatch_operation",
        "direct_dispatch_condition", "parallel",
    },
    "skill": frozenset({"triggers", "examples", "not_for", "priority", "intents"}),
    "contribution": frozenset({"triggers"}),
}
_BOOLEAN_FIELDS = ("orchestrator_only", "direct_dispatch", "parallel")
# Routing fields that only a keyword-addressable role may carry.
_DISPATCH_FIELDS = ("triggers", "examples", "not_for")
# complexity is allowed in the routing-extensions envelope only.
_ENVELOPE = frozenset({"schema", "roles", "selections", "path-groups", "complexity"})
_SKILL_MAX_PRIORITY = 50
_PLUGIN_MAX_TRIGGERS = 4
_MAX_FRAGMENT_PATTERNS = 10
_MAX_GROUP_PATTERNS = 25
_INFO_KEYS = ("short_desc", "description", "workflow_tier", "handoff")


def _examples_problem(value: object) -> str | None:
    if isinstance(value, Mapping):
        for language in value:
            if _normalize_language(language) not in ("deutsch", "english"):
                return f"unknown language {_shown(language)}, expected 'de' or 'en'"
        variants = list(value.values())
    else:
        variants = [value]
    for variant in variants:
        if not isinstance(variant, list):
            return f"expected a list or a mapping de/en of lists, got {_shown(variant)}"
        if len(variant) > 3:
            return f"has {len(variant)} examples, at most 3 per language"
        for example in variant:
            problem = _bounded_text_problem(example, 1, 160)
            if problem:
                return problem
    return None


def _field_problem(field: str, value: object, kind: str) -> str | None:
    """Return the correction for one allowed field, or ``None`` when valid."""
    if field == "triggers":
        if not isinstance(value, list) or not 1 <= len(value) <= 12:
            return (f"expected a list of 1-12 triggers, got {_shown(value)}; use "
                    "addressability: name_only to take a role out of keyword routing")
        return next(filter(None, (_bounded_text_problem(t, 2, 60) for t in value)), None)
    if field == "examples":
        return _examples_problem(value)
    if field == "not_for":
        return _not_for_problem(value)
    if field in ("priority", "direct_dispatch_order"):
        if type(value) is int and (field != "priority" or 1 <= value <= 100):
            return None  # type() on purpose: bool is a subclass of int
        limits = " 1-100" if field == "priority" else ""
        return f"expected a whole number{limits}, got {_shown(value)}"
    if field in _BOOLEAN_FIELDS:
        return None if isinstance(value, bool) else f"expected true or false, got {_shown(value)}"
    if field == "intents":
        if isinstance(value, list) and all(isinstance(intent, str) for intent in value):
            return None
        return f"expected a list of intent names, got {_shown(value)}"
    choices = {
        "size_class": ("S", "M", "L", "XL"),
        "addressability": ("keyword", "name_only")
        + (("excluded",) if kind == "framework" else ()),
    }.get(field)
    if choices:
        return None if value in choices else (
            f"expected one of {', '.join(choices)}, got {_shown(value)}")
    return _bounded_text_problem(value, 1, 250, allow_semicolon=True)


def _example_count(value: object) -> int:
    if isinstance(value, Mapping):
        return sum(len(variant) for variant in value.values() if isinstance(variant, list))
    return len(value) if isinstance(value, list) else 0


def _entry_findings(
    entry: object, kind: str, intents: Collection[str],
    known_targets: Collection[str] = (),
) -> list[tuple[str, str, str]]:
    """Return ``(field, code, text)`` findings; field ``""`` is the entry itself."""
    if not isinstance(entry, Mapping):
        return [("", _INVALID, f"expected a mapping of routing fields, got {_shown(entry)}")]
    findings = []
    for field in sorted(entry, key=str):
        value = entry[field]
        if field not in _FIELDS[kind]:
            allowed = ", ".join(sorted(_FIELDS[kind]))
            findings.append((str(field), _NOT_ALLOWED,
                             f"field is unknown or not allowed here; allowed: {allowed}"))
            continue
        problem = _field_problem(field, value, kind)
        if problem:
            findings.append((field, _INVALID, problem))
        elif field == "intents":
            unknown = [intent for intent in value if intent not in intents]
            if unknown:
                findings.append((field, _UNKNOWN_INTENT, f"unknown intent(s) {_shown(unknown)}; "
                                 f"known: {', '.join(sorted(intents))}"))
        elif field == "not_for":
            findings.extend(not_for_delegate_findings(value, known_targets))
    if kind == "framework":
        if entry.get("direct_dispatch") is True and not _has_dispatch_texts(entry):
            findings.append(("direct_dispatch", _INVALID,
                             "needs direct_dispatch_operation and direct_dispatch_condition"))
        if entry.get("addressability") == "name_only" and "name_only_reason" not in entry:
            findings.append(("name_only_reason", _INVALID, "is mandatory for name_only roles"))
        if entry.get("addressability") == "keyword" and not (
                entry.get("triggers") or entry.get("examples")):
            findings.append(("triggers", _INVALID,
                             "a keyword role needs at least one trigger or example"))
    if kind == "skill":
        reported = {field for field, _code, _text in findings}
        if "triggers" not in entry and "triggers" not in reported:
            findings.append(("triggers", _INVALID, "a skill needs at least one trigger"))
        if "examples" not in reported and (
                "examples" not in entry or _example_count(entry["examples"]) == 0):
            findings.append(("examples", _INVALID, "a skill needs at least one example"))
        priority = entry.get("priority")
        if (type(priority) is int and priority > _SKILL_MAX_PRIORITY
                and "priority" not in reported):
            findings.append(("priority", _INVALID, f"a skill may set priority at most {_SKILL_MAX_PRIORITY}"))
    if kind == "contribution" and "triggers" not in entry:
        findings.append(("triggers", _INVALID, "a contribution needs triggers"))
    return findings


def _has_dispatch_texts(routing: Mapping[str, Any]) -> bool:
    return bool(routing.get("direct_dispatch_operation")
                and routing.get("direct_dispatch_condition"))


def validate_routing_entry(
    entry: Any,
    *,
    path: str,
    kind: str,
    known_targets: Collection[str],
    intents: Collection[str],
) -> list[str]:
    """Validate one routing entry and return its findings (empty = valid).

    ``kind`` is one of ``framework``, ``override``, ``project-role``, ``skill``
    or ``contribution`` (IC-4); the caller decides whether a finding aborts.
    """
    return [_message(code, kind, _join(path, field), text)
            for field, code, text in _entry_findings(entry, kind, intents, known_targets)]


def _envelope_problem(fragment: object, *, allow_complexity: bool = False) -> tuple[str, str, str] | None:
    """``(field, code, text)`` of the first problem of a fragment, else ``None``."""
    if not isinstance(fragment, Mapping):
        return "", _INVALID, f"expected a mapping, got {_shown(fragment)}"
    extra = sorted(str(key) for key in fragment
                   if key not in _ENVELOPE or (key == "complexity" and not allow_complexity))
    if extra:
        return extra[0], _NOT_ALLOWED, "key is unknown or not allowed here"
    if type(fragment.get("schema")) is not int or fragment["schema"] != SCHEMA_VERSION:
        return ("schema", "routing.unsupported-schema",
                f"unsupported version {_shown(fragment.get('schema'))}, supported: {SCHEMA_VERSION}")
    keys = ("roles", "selections", "path-groups") + (("complexity",) if allow_complexity else ())
    for key in keys:
        if key in fragment and not isinstance(fragment[key], Mapping):
            return key, _INVALID, f"expected a mapping, got {_shown(fragment[key])}"
    parts = [fragment.get(key) for key in keys]
    if not any(isinstance(part, Mapping) and part for part in parts):
        names = ", ".join(keys[:-1]) + f" or {keys[-1]}"
        return "", _INVALID, f"expected at least one of {names}"
    return None


def protected_hits(
    texts: Iterable[str], protected: Mapping[str, Sequence[str]]
) -> list[tuple[str, str]]:
    """``(text, role)`` for every text that contains a protected trigger (IC-7)."""
    return [(text, role) for text in texts for role, triggers in sorted(protected.items())
            if any(match_triggers(text, trigger) in ("exact", "token") for trigger in triggers)]


@dataclass(frozen=True)
class RoutingSource:
    name: str                 # "skill:<id>" | "plugin:<id>" | "project" | "extension"
    kind: str                 # "skill" | "plugin" | "project-role" | "extension"
    path: str                 # location of the entry, e.g. "plugins.playwright.routing.roles.x"
    role: str
    entry: Mapping[str, Any]
    info: Mapping[str, Any]   # owners only: short_desc, description, workflow_tier, handoff


@dataclass(frozen=True)
class SelectionContribution:
    source: str
    kind: str                 # "skill" | "plugin" | "extension"
    path: str
    name: str
    entry: Mapping[str, Any]


@dataclass(frozen=True)
class PathGroupContribution:
    source: str
    path: str
    name: str
    patterns: tuple[str, ...]


@dataclass(frozen=True)
class CollectedSources:
    sources: tuple[RoutingSource, ...]   # owners, then plugins by id, then extension
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    known_roles: frozenset[str]          # all skill roles of the register, inactive too
    selection_contributions: tuple[SelectionContribution, ...] = ()
    path_group_contributions: tuple[PathGroupContribution, ...] = ()


def _mapping(value: object) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _role_triggers(info: Mapping[str, Any]) -> list[str]:
    triggers = _mapping(info.get("routing")).get("triggers")
    return [t for t in triggers if isinstance(t, str)] if isinstance(triggers, list) else []


def _role_info(raw: Mapping[str, Any]) -> dict[str, Any]:
    return {key: raw[key] for key in _INFO_KEYS if key in raw}


def _entry_texts(entry: object) -> list[str]:
    if not isinstance(entry, Mapping):
        return []
    triggers, examples = entry.get("triggers"), entry.get("examples")
    texts = [t for t in triggers if isinstance(t, str)] if isinstance(triggers, list) else []
    if isinstance(examples, Mapping):
        examples = [item for variant in examples.values() if isinstance(variant, list)
                    for item in variant]
    if isinstance(examples, list):
        texts += [item for item in examples if isinstance(item, str)]
    return texts


def _entry_messages(findings: Iterable[tuple[str, str, str]], source: str,
                    path: str) -> list[str]:
    return [_message(code, source, _join(path, field), text)
            for field, code, text in findings]


class _Collector:
    def __init__(self, agent_meta_root: Path, project_root: Path, config: object,
                 framework_roles: Collection[str], everything: bool) -> None:
        self.root = Path(agent_meta_root)
        self.project_root = Path(project_root)
        self.config = _mapping(config)
        self.framework_roles = frozenset(str(role) for role in framework_roles)
        self.everything = everything
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.selection_contributions: list[SelectionContribution] = []
        self.path_group_contributions: list[PathGroupContribution] = []
        self.protected, self.framework_triggers = self._load_framework()
        (self.intents, self.framework_selections, self.framework_path_groups,
         self.framework_levels, self.framework_scale) = self._load_manifest_parts()
        declared = self._declared_levels(self.framework_levels)
        self.complexity_levels = self._effective_levels(declared)
        self.resting_levels = frozenset(declared) - set(self.complexity_levels)
        self.skills = self._load_skills()
        self.known_roles = frozenset(
            cfg["role"] for cfg in self.skills.values()
            if isinstance(cfg, Mapping) and isinstance(cfg.get("role"), str))
        self.project_roles = _mapping(self.config.get("project-roles"))
        project_names = {k for k in self.project_roles if isinstance(k, str)}
        self.targets = self.framework_roles | project_names | self.known_roles
        self.delegate_targets = self.targets | pipeline_delegate_targets(self.root, self.config)

    def _error(self, code: str, source: str, path: str, text: str) -> None:
        self.errors.append(_message(code, source, path, text))

    def _warning(self, code: str, source: str, path: str, text: str) -> None:
        self.warnings.append(_message(code, source, path, text))

    def _load_framework(self) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
        try:
            raw = load_roles_config(self.root)
            routed = load_routed_roles(self.root)
        except Exception:  # noqa: BLE001 - the resolver reports unreadable framework files
            return {}, {}
        critical = _mapping(raw.get("tier-override-policy")).get("security-critical-roles")
        if not isinstance(critical, list):
            critical = list(_DEFAULT_SECURITY_CRITICAL_ROLES)
        protected = {role: _role_triggers(routed[role]) for role in critical
                     if isinstance(role, str) and isinstance(routed.get(role), Mapping)}
        triggers = {role: _role_triggers(info) for role, info in routed.items()
                    if isinstance(info, Mapping)}
        return protected, triggers

    def _load_manifest_parts(
            self) -> tuple[Mapping, Mapping, Mapping, tuple[str, ...], Mapping | None]:
        try:
            manifest = load_routing_manifest(self.root)
        except Exception:  # noqa: BLE001 - manifest errors are reported by the resolver
            return {}, {}, {}, (), None
        order = _mapping(manifest.get("complexity")).get("order")
        levels = tuple(str(item) for item in order) if isinstance(order, list) else ()
        raw_scale = manifest.get("complexity")
        scale = (build_scale(raw_scale)
                 if isinstance(raw_scale, Mapping) and not complexity_findings(raw_scale)
                 else None)
        return (_mapping(manifest.get("intents")), _mapping(manifest.get("selections")),
                _mapping(manifest.get("path-groups")), levels, scale)

    def _declared_levels(self, framework_levels: tuple[str, ...]) -> tuple[str, ...]:
        """Valid project classes declared under routing-extensions.complexity."""
        section = _mapping(_mapping(self.config.get("routing-extensions")).get("complexity"))
        declared = []
        for name, entry in _mapping(section.get("levels")).items():
            if (isinstance(name, str) and name not in framework_levels
                    and isinstance(entry, Mapping) and "after" in entry and "base" in entry):
                declared.append(name)
        return tuple(declared)

    def _effective_levels(self, declared: tuple[str, ...]) -> tuple[str, ...]:
        """Classes of the effective scale: a resting project class is not among them."""
        extension = _mapping(_mapping(self.config.get("routing-extensions")).get("complexity"))
        if self.framework_scale is None or not extension:
            return self.framework_levels + declared
        result = merge_scale(self.framework_scale, {}, extension=extension, known_roles=())
        if result.errors:
            return self.framework_levels + declared
        return tuple(result.scale["order"])

    def _load_skills(self) -> Mapping[str, Any]:
        try:
            return _mapping(load_external_skills_config(self.root).get("skills"))
        except Exception as error:  # noqa: BLE001 - one code for every unreadable registry
            self._error(_INVALID, "skill", "config/skills-registry.yaml", str(error))
            return {}

    def _known_targets(self, role: str) -> frozenset[str]:
        return frozenset(self.delegate_targets - {role, "orchestrator"})

    def _protected_hits(self, texts: Iterable[str], role: str, exclude_own_role: bool = False
                        ) -> list[tuple[str, str]]:
        mapping = self.protected
        if exclude_own_role:
            mapping = {other: trig for other, trig in mapping.items() if other != role}
        own = self.framework_triggers.get(role, [])
        return [(text, other) for text, other in protected_hits(texts, mapping)
                if not any(match_triggers(text, trigger) in ("exact", "token")
                           for trigger in own)]

    @staticmethod
    def _protected_text(hits: list[tuple[str, str]]) -> str:
        roles = sorted({role for _text, role in hits})
        texts = sorted({text for text, _role in hits})
        return f"{_shown(texts[0])} can divert requests from {', '.join(roles)}"

    def _warn_protected(self, entry: object, role: str, source: str, path: str) -> None:
        hits = self._protected_hits(_entry_texts(entry), role)
        if hits:
            self._warning("routing.protected-trigger", source, path, self._protected_text(hits))

    def _reject_envelope(self, fragment: object, source: str, base: str) -> bool:
        problem = _envelope_problem(fragment, allow_complexity=source == "extension")
        if problem is None:
            return False
        field, code, text = problem
        self._error(code, source, _join(base, field), text)
        return True

    def _reject_findings(self, findings: list, source: str, path: str) -> bool:
        if findings:
            self.errors.extend(_entry_messages(findings, source, path))
        return bool(findings)

    def owner_sources(self) -> list[RoutingSource]:
        groups: dict[str, list[tuple[str, RoutingSource | None]]] = {
            role: [(f"roles.{role}", None)] for role in sorted(self.framework_roles)}
        for role in sorted(self.project_roles, key=str):
            if isinstance(role, str):
                source = self._project_role_source(role, self.project_roles[role])
                if source is not None:
                    groups.setdefault(role, []).append((source.path, source))
        project_skills = _normalize_enabled_config(self.config.get("external-skills", {}))
        for sid in sorted(self.skills, key=str):
            source = self._skill_source(sid, self.skills[sid], project_skills)
            if source is not None:
                groups.setdefault(source.role, []).append((source.path, source))
        sources: list[RoutingSource] = []
        for role, members in groups.items():
            if len(members) > 1:
                locations = ", ".join(f"'{_clean_key(path)}'" for path, _source in members)
                self._error("routing.owner-conflict", "owner", f"roles.{role}", f"role {_shown(role)} has more than one owner: {locations}")
                continue
            if members[0][1] is not None:
                sources.append(members[0][1])
        return sources

    def _project_role_source(self, role: str, raw: object) -> RoutingSource | None:
        path = f"project-roles.{role}"
        if not isinstance(raw, Mapping):
            self._error(_INVALID, "project", path, f"expected a mapping, got {_shown(raw)}")
            return None
        if not PROJECT_ROLE_KEY_RE.fullmatch(role):
            self._error(_INVALID, "project", path, f"role name must match {PROJECT_ROLE_KEY_RE.pattern!r}")
            return None
        patterns, routing = raw.get("routing_patterns"), raw.get("routing")
        if patterns is not None:
            return self._legacy_project_role(role, raw, routing, patterns)
        if "routing" not in raw:
            return None
        entry_path = f"{path}.routing"
        if not isinstance(routing, Mapping):
            self._error(_INVALID, "project", entry_path, f"expected a mapping, got {_shown(routing)}")
            return None
        entry = self._strip_schema(routing, "project", entry_path)
        return self._validated_project_role(role, raw, entry, entry_path)

    def _legacy_project_role(self, role: str, raw: Mapping[str, Any], routing: object,
                             patterns: object) -> RoutingSource | None:
        path = f"project-roles.{role}"
        if routing is not None and not isinstance(routing, Mapping):
            self._error(_INVALID, "project", f"{path}.routing", f"expected a mapping, got {_shown(routing)}")
            return None
        if not isinstance(patterns, Mapping):
            self._error(_INVALID, "project", f"{path}.routing_patterns", f"expected a mapping, got {_shown(patterns)}")
            return None
        legacy = dict(routing or {})
        extra = sorted(str(key) for key in legacy if key not in ("addressability", "schema"))
        if extra:
            self._error(_INVALID, "project", f"{path}.routing", f"both routing forms at once; use only {path}.routing")
            return None
        cleaned = self._strip_schema(legacy, "project", f"{path}.routing")
        if cleaned is None:
            return None
        entry = {**cleaned, **{dest: patterns[src] for src, dest in
                               (("keywords", "triggers"), ("examples", "examples")) if src in patterns}}
        self._warning("config.deprecated-key", "project", f"{path}.routing_patterns", f"deprecated, use {path}.routing")
        return self._validated_project_role(role, raw, entry, f"{path}.routing")

    def _validated_project_role(self, role: str, raw: Mapping[str, Any],
                                entry: dict | None, entry_path: str) -> RoutingSource | None:
        if entry is None:
            return None
        findings = _entry_findings(entry, "project-role", self.intents, self._known_targets(role))
        if self._reject_findings(findings, "project", entry_path):
            return None
        self._warn_protected(entry, role, "project", entry_path)
        return RoutingSource(name="project", kind="project-role", path=entry_path,
                             role=role, entry=entry, info=_role_info(raw))

    def _strip_schema(self, value: Mapping[str, Any], source: str,
                      path: str) -> dict | None:
        if "schema" not in value:
            return dict(value)
        version = value["schema"]
        if type(version) is not int or version != SCHEMA_VERSION:
            self._error("routing.unsupported-schema", source, f"{path}.schema", f"unsupported version {_shown(version)}, supported: {SCHEMA_VERSION}")
            return None
        return {key: val for key, val in value.items() if key != "schema"}

    def _existing_selection_findings(self, name: str, entry: object, target: Mapping,
                                     source: str, base_path: str) -> list[str]:
        sel_path = _join(base_path, name)
        if not isinstance(entry, Mapping):
            return [_message(_INVALID, source, sel_path,
                             f"expected a mapping, got {_shown(entry)}")]
        findings = []
        for key in sorted(entry, key=str):
            if key != "rules":
                findings.append(_message(
                    _NOT_ALLOWED, source, _join(sel_path, str(key)),
                    "only 'rules' may be added to an existing selection"))
        pick = target.get("pick", "all")
        findings.extend(selection_findings(
            {name: {"rules": entry.get("rules")}},
            self.framework_path_groups,
            known_roles=self.targets, source=source, path=base_path,
            levels=self.complexity_levels, picks={name: pick}))
        return findings

    def _fragment_role_findings(self, name: str, entry: object, kind: str, own_role: str,
                                source: str, base_path: str) -> list[str]:
        if kind == "extension" or not isinstance(entry, Mapping):
            return []
        rules = entry.get("rules")
        if not isinstance(rules, list):
            return []
        sel_path = _join(base_path, name)
        findings: list[str] = []
        for index, rule in enumerate(rules):
            if not isinstance(rule, Mapping) or not isinstance(rule.get("roles"), list):
                continue
            rule_path = f"{sel_path}.rules[{index}].roles"
            for role in rule["roles"]:
                if not isinstance(role, str) or role not in self.targets:
                    continue
                if kind == "skill" and role != own_role:
                    findings.append(_message(
                        _NOT_ALLOWED, source, rule_path,
                        f"a skill rule may only name its own role {own_role!r}"))
                    break
                if kind == "plugin" and role not in self.framework_roles:
                    findings.append(_message(
                        _NOT_ALLOWED, source, rule_path,
                        "a plugin rule may only name a framework role"))
                    break
        return findings

    def _known_rule_levels(self, name: str, entry: object, source: str,
                           base_path: str) -> object:
        """Drop lost classes from a project rule; a rule without classes rests (OE-25)."""
        if not isinstance(entry, Mapping) or not isinstance(entry.get("rules"), list):
            return entry
        rules, changed = [], False
        for index, rule in enumerate(entry["rules"]):
            if not isinstance(rule, Mapping) or "complexity" not in rule:
                rules.append(rule)
                continue
            original = rule
            complexity = rule.get("complexity")
            resting = ([item for item in complexity
                        if isinstance(item, str) and item in self.resting_levels]
                       if isinstance(complexity, list) else [])
            if resting:
                remaining = [item for item in complexity if item not in resting]
                rule = {**rule, "complexity": remaining} if remaining else None
            if rule is None:
                kept, lost = None, resting
            else:
                kept, lost = known_rule_levels(rule, self.complexity_levels)
                lost = resting + lost
            if lost:
                changed = True
                path = f"{_join(base_path, name)}.rules[{index}].complexity"
                self._warning(
                    "routing.scale-drift", source, path,
                    f"class(es) {', '.join(str(item) for item in lost)} are not in the scale "
                    "(any more), the rule skips them")
            if kept is None:
                changed = True
                continue
            if kept != dict(original):
                changed = True
            rules.append(kept)
        return {**entry, "rules": rules} if changed else entry

    def _collect_selections(self, fragment: Mapping[str, Any], source: str, kind: str,
                            base: str, own_role: str = "") -> None:
        if "selections" not in fragment:
            return
        selections = fragment["selections"]
        base_path = f"{base}.selections"
        for name in sorted(selections, key=str):
            sel_path = _join(base_path, str(name))
            entry = selections[name]
            if kind == "extension":
                entry = self._known_rule_levels(str(name), entry, source, base_path)
            target = self.framework_selections.get(name) if isinstance(name, str) else None
            existing = isinstance(target, Mapping)
            if existing:
                findings = self._existing_selection_findings(
                    str(name), entry, target, source, base_path)
            elif kind == "extension":
                findings = selection_findings(
                    {name: entry}, self.framework_path_groups,
                    known_roles=self.targets, source=source, path=base_path,
                    levels=self.complexity_levels)
            else:
                self._error(_INVALID, source, sel_path,
                            f"unknown selection {_shown(name)}")
                continue
            findings.extend(self._fragment_role_findings(
                str(name), entry, kind, own_role, source, base_path))
            if findings:
                self.errors.extend(findings)
                continue
            if not isinstance(name, str):
                continue
            self.selection_contributions.append(SelectionContribution(
                source=source, kind=kind, path=sel_path, name=name, entry=dict(entry)))

    def _collect_path_groups(self, fragment: Mapping[str, Any], source: str,
                             base: str) -> None:
        groups = fragment["path-groups"]
        base_path = f"{base}.path-groups"
        for name in sorted(groups, key=str):
            path = _join(base_path, str(name))
            patterns = groups[name]
            if not isinstance(name, str) or name not in self.framework_path_groups:
                self._error(_INVALID, source, path,
                            f"unknown path group {_shown(name)}; new path groups "
                            "are not supported in this stage")
                continue
            if (not isinstance(patterns, list)
                    or not 1 <= len(patterns) <= _MAX_FRAGMENT_PATTERNS):
                self._error(_INVALID, source, path,
                            f"expected 1-{_MAX_FRAGMENT_PATTERNS} patterns per group, "
                            f"got {_shown(patterns)}")
                continue
            failed = False
            for index, pattern in enumerate(patterns):
                problem = glob_error(pattern, groups=True)
                if problem:
                    self._error(_INVALID, source, f"{path}[{index}]", problem)
                    failed = True
            existing = self.framework_path_groups.get(name)
            total = len(patterns) + (len(existing) if isinstance(existing, list) else 0)
            if total > _MAX_GROUP_PATTERNS:
                self._error(_INVALID, source, path,
                            f"a path group holds at most {_MAX_GROUP_PATTERNS} "
                            f"patterns, got {total}")
                failed = True
            if failed:
                continue
            self.path_group_contributions.append(PathGroupContribution(
                source=source, path=path, name=name, patterns=tuple(patterns)))

    def _skill_source(self, sid: str, cfg: object,
                      project_skills: Mapping[str, Any]) -> RoutingSource | None:
        if not isinstance(cfg, Mapping) or "routing" not in cfg:
            return None
        source = f"skill:{sid}"
        approved = cfg.get("approved") is True
        if not self.everything and not _skill_is_active(str(sid), dict(cfg), dict(project_skills)):
            return None
        if not approved:
            if not self.everything:
                self._warning("routing.skill-not-approved", source, f"skills.{sid}.approved", "skill is not approved; the wrapper is still generated, but the skill gets no routing line")
            return None
        base = f"skills.{sid}.routing"
        fragment = cfg["routing"]
        if self._reject_envelope(fragment, source, base):
            return None
        if "path-groups" in fragment:
            self._error(_NOT_ALLOWED, source, f"{base}.path-groups",
                        "a skill fragment may not carry path-groups")
            return None
        role = cfg.get("role")
        if not isinstance(role, str) or not role:
            self._error(_INVALID, source, f"skills.{sid}.role", "a skill with routing needs a role")
            return None
        source_obj = None
        roles = fragment.get("roles")
        if roles is not None:
            if len(roles) != 1 or next(iter(roles)) != role:
                bad = next((key for key in sorted(roles, key=str) if key != role), role)
                self._error(_NOT_ALLOWED, source, f"{base}.roles.{bad}",
                            f"a skill may only describe its own role {role!r}")
                return None
            path, entry = f"{base}.roles.{role}", roles[role]
            findings = _entry_findings(entry, "skill", self.intents, self._known_targets(role))
            if self._reject_findings(findings, source, path):
                return None
            hits = self._protected_hits(_entry_texts(entry), role)
            if hits:
                self._error("routing.protected-trigger", source, path, self._protected_text(hits))
                return None
            source_obj = RoutingSource(name=source, kind="skill", path=path, role=role,
                                       entry=entry, info=_role_info(cfg))
        self._collect_selections(fragment, source, "skill", base, own_role=role)
        return source_obj

    def plugin_sources(self) -> list[RoutingSource]:
        try:
            catalog = _mapping(load_plugin_catalog(self.root, dict(self.config),
                                                   self.project_root))
        except Exception as error:  # noqa: BLE001 - catalog errors are reported as fragments
            self._error(_INVALID, "plugin", "config/plugin-catalog.yaml", str(error))
            return []
        if self.everything:
            ids = sorted(str(pid) for pid in catalog)
        else:
            active = self._active_plugins(catalog)
            ids = sorted(str(pid) for pid in catalog if pid in active)
        sources: list[RoutingSource] = []
        for pid in ids:
            definition = catalog.get(pid)
            if isinstance(definition, Mapping) and "routing" in definition:
                sources.extend(self._plugin_source(pid, definition["routing"]))
        return sources

    def _active_plugins(self, catalog: Mapping[str, Any]) -> set:
        mcp = {pid: defn for pid, defn in catalog.items()
               if isinstance(defn, Mapping) and defn.get("kind") == "mcp-server"}
        tools = {pid: defn for pid, defn in catalog.items()
                 if isinstance(defn, Mapping) and defn.get("kind") == "cli-tool"}
        config, active = dict(self.config), set()
        try:
            active.update(resolve_active_mcp_servers(
                config, self.root, self.project_root, registry=mcp))
            active.update(resolve_active_external_tools(
                config, self.root, self.project_root, registry=tools))
        except Exception:  # noqa: BLE001 - activation problems are reported elsewhere
            return active
        return active

    def _plugin_source(self, pid: str, fragment: object) -> list[RoutingSource]:
        source, base = f"plugin:{pid}", f"plugins.{pid}.routing"
        if self._reject_envelope(fragment, source, base):
            return []
        if "path-groups" in fragment:
            self._error(_NOT_ALLOWED, source, f"{base}.path-groups",
                        "a plugin fragment may not carry path-groups")
            return []
        sources: list[RoutingSource] = []
        roles = fragment.get("roles") or {}
        for role in sorted(roles, key=str):
            path = f"{base}.roles.{role}"
            if not isinstance(role, str) or role not in self.targets:
                self._error("routing.unknown-role", source, path, "unknown role")
                continue
            if role not in self.framework_roles:
                self._error(_NOT_ALLOWED, source, path, "a plugin fragment may only name a framework role")
                continue
            entry = roles[role]
            findings = list(_entry_findings(entry, "contribution", self.intents,
                                            self._known_targets(role)))
            if (isinstance(entry, Mapping) and isinstance(entry.get("triggers"), list)
                    and len(entry["triggers"]) > _PLUGIN_MAX_TRIGGERS
                    and not any(field == "triggers" for field, _c, _t in findings)):
                findings.append(("triggers", _INVALID,
                                 f"a plugin adds at most {_PLUGIN_MAX_TRIGGERS} triggers per role"))
            if self._reject_findings(findings, source, path):
                continue
            triggers = [t for t in entry["triggers"] if isinstance(t, str)]
            hits = self._protected_hits(triggers, role, exclude_own_role=True)
            if hits:
                self._error("routing.protected-trigger", source, path, self._protected_text(hits))
                continue
            sources.append(RoutingSource(name=source, kind="plugin", path=path, role=role,
                                         entry=entry, info={}))
        self._collect_selections(fragment, source, "plugin", base)
        return sources

    def extension_sources(self) -> list[RoutingSource]:
        if "routing-extensions" not in self.config:
            return []
        source, base = "extension", "routing-extensions"
        fragment = self.config.get("routing-extensions")
        if self._reject_envelope(fragment, source, base):
            return []
        sources: list[RoutingSource] = []
        roles = fragment.get("roles") or {}
        for role in sorted(roles, key=str):
            path = f"{base}.roles.{role}"
            if not isinstance(role, str) or role not in self.targets:
                self._error("routing.unknown-role", source, path, "unknown role")
                continue
            entry = roles[role]
            findings = _entry_findings(entry, "contribution", self.intents,
                                       self._known_targets(role))
            if self._reject_findings(findings, source, path):
                continue
            self._warn_protected(entry, role, source, path)
            sources.append(RoutingSource(name="extension", kind="extension", path=path,
                                         role=role, entry=entry, info={}))
        self._collect_selections(fragment, source, "extension", base)
        if "path-groups" in fragment:
            self._collect_path_groups(fragment, source, base)
        return sources


def collect_sources(
    agent_meta_root: Path,
    project_root: Path,
    config: Mapping[str, Any],
    *,
    framework_roles: Collection[str],
    everything: bool = False,
) -> CollectedSources:
    """Collect every fragment of the project (IC-3), invalid entries included.

    ``everything`` adds inactive skills (approved only) and every plugin of the
    catalog; errors of non-approved skills are skipped there.
    """
    collector = _Collector(agent_meta_root, project_root, config, framework_roles, everything)
    sources = (collector.owner_sources() + collector.plugin_sources()
               + collector.extension_sources())
    return CollectedSources(tuple(sources), tuple(collector.errors),
                            tuple(collector.warnings), collector.known_roles,
                            tuple(collector.selection_contributions),
                            tuple(collector.path_group_contributions))
