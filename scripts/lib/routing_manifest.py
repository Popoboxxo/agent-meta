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
import re
import unicodedata
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .active_set import ActiveSet, role_emitted_for_provider
from .delegation_table import (
    _derive_addressability,
    _has_routing_patterns,
    _normalize_language,
)
from .intent_routing import _VALID_FORMATS, resolve_routing_format
from .io import load_yaml_file
from .pipelines import load_quality_pipelines
from .providers import load_providers_config, resolve_providers
from .role_config import _DEFAULT_SECURITY_CRITICAL_ROLES, load_roles_config
from .skills import load_external_skills_config

INTENTS_FILE = "config/routing/intents.yaml"
SCHEMA_VERSION = 1

_INVALID = "routing.invalid-entry"
_NOT_ALLOWED = "routing.field-not-allowed"
_UNKNOWN_INTENT = "routing.unknown-intent"
_DEPRECATED = "routing.deprecated-key"
_NO_EFFECT = "routing.no-effect"

# Warnings a sync tolerates for now but a new save must not introduce.
_GRACE_CODES = frozenset({_INVALID, _UNKNOWN_INTENT, _DEPRECATED, _NO_EFFECT})
_GRACE_HINT = " (ignored for now, will become an error)"

_OVERRIDE_FIELDS = frozenset({
    "triggers", "examples", "priority", "addressability", "name_only_reason",
    "orchestrator_only", "intents", "size_class", "direct_dispatch",
})
# Fields each kind of entry may carry (IC-4).
_FIELDS = {
    "framework": _OVERRIDE_FIELDS | {
        "direct_dispatch_order", "direct_dispatch_operation",
        "direct_dispatch_condition", "parallel",
    },
    "override": _OVERRIDE_FIELDS,
}
_BOOLEAN_FIELDS = ("orchestrator_only", "direct_dispatch", "parallel")
# Entry field -> key under ``routing_patterns``; all others live in ``routing``.
_PATTERN_KEYS = {"triggers": "keywords", "examples": "examples"}

_FORBIDDEN_CATEGORIES = ("Cc", "Cf", "Zl", "Zp")
_FORBIDDEN_CHARACTERS = "|`<>{}"


@dataclass(frozen=True)
class RoutingModel:
    """Effective routing of one project.

    ``roles`` maps every framework role to its role-defaults entry with the
    overrides merged into ``routing`` and ``routing_patterns``, so consumers of
    ``load_roles_config(...)["roles"]`` can read it unchanged.
    """

    roles: Mapping[str, Mapping[str, Any]]
    targets: tuple[str, ...]     # active roles without the orchestrator, sorted
    sources: Mapping[str, str]   # "developer.triggers" -> "framework" | "override"
    violations: tuple[str, ...]
    warnings: tuple[str, ...]
    notes: tuple[str, ...]


# ---------------------------------------------------------------------------
# Entry validation
# ---------------------------------------------------------------------------

def _shown(value: object) -> str:
    """Escaped, shortened form of a value for messages."""
    return f"{value!r:.80}"


def text_problem(text: str, *, allow_semicolon: bool = False) -> str | None:
    """Return why ``text`` must not reach a routing line (IC-7), else ``None``."""
    if not text.strip():
        return "must not be empty"
    if text != text.strip():
        return f"{_shown(text)} has leading or trailing whitespace"
    forbidden = _FORBIDDEN_CHARACTERS + ("" if allow_semicolon else ";")
    for char in text:
        if char in forbidden or unicodedata.category(char) in _FORBIDDEN_CATEGORIES:
            return f"{_shown(text)} contains the forbidden character {char!r}"
    return None


def _bounded_text_problem(
    value: object, low: int, high: int, *, allow_semicolon: bool = False
) -> str | None:
    if not isinstance(value, str):
        return f"expected text, got {_shown(value)}"
    problem = text_problem(value, allow_semicolon=allow_semicolon)
    if problem is None and not low <= len(value) <= high:
        return f"{_shown(value)} must have {low}-{high} characters"
    return problem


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


def _entry_findings(
    entry: object, kind: str, intents: Collection[str]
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
                known = ", ".join(sorted(intents))
                findings.append((field, _UNKNOWN_INTENT,
                                 f"unknown intent(s) {_shown(unknown)}; known: {known}"))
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
    return findings


def _message(code: str, source: str, path: str, text: str) -> str:
    return f"{code}: {source}: {path}: {text}"


def _join(path: str, field: str) -> str:
    return f"{path}.{field}" if field else path


def validate_routing_entry(
    entry: Any,
    *,
    path: str,
    kind: str,
    known_targets: Collection[str],
    intents: Collection[str],
) -> list[str]:
    """Validate one routing entry and return its findings (empty = valid).

    ``kind`` is ``"framework"`` or ``"override"``; the other kinds of IC-2 come
    with their sources. ``known_targets`` is reserved for ``not_for`` references
    (stage 2) and unused until then. Whether a finding aborts or only warns is
    the resolver's decision.
    """
    return [_message(code, kind, _join(path, field), text)
            for field, code, text in _entry_findings(entry, kind, intents)]


# ---------------------------------------------------------------------------
# Trigger comparison (IC-9)
# ---------------------------------------------------------------------------

def _words(text: str) -> list[str]:
    words = []
    for word in re.split(r"[\s/-]+", text.casefold()):
        punctuation = "".join(c for c in word if unicodedata.category(c).startswith("P"))
        words.append(word.strip(punctuation) if punctuation else word)
    return [word for word in words if word]


def _contains_run(outer: list[str], inner: list[str]) -> bool:
    return bool(inner) and any(
        outer[start:start + len(inner)] == inner for start in range(len(outer)))


def match_triggers(left: str, right: str) -> str | None:
    """Return the strongest overlap: ``"exact"``, ``"token"``, ``"substring"``, ``None``."""
    if left.casefold() == right.casefold():
        return "exact"
    a, b = _words(left), _words(right)
    if _contains_run(a, b) or _contains_run(b, a):
        return "token"
    if any((len(x) >= 4 and x in y) or (len(y) >= 4 and y in x) for x in a for y in b):
        return "substring"
    return None


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------

def _mapping(value: object) -> Mapping:
    return value if isinstance(value, Mapping) else {}


def _flat_entry(role_info: Mapping[str, Any]) -> Any:
    """One routing entry (IC-4 field names) from today's two role-defaults blocks."""
    routing = role_info.get("routing") or {}
    patterns = role_info.get("routing_patterns") or {}
    for block in (routing, patterns):
        if not isinstance(block, Mapping):
            return block  # reported as "expected a mapping"
    names = {key: field for field, key in _PATTERN_KEYS.items()}
    return {**routing, **{names.get(key, key): value for key, value in patterns.items()}}


def _merge_entry(role_info: Mapping[str, Any], entry: Mapping[str, Any]) -> dict:
    """Return a copy of ``role_info`` with the entry's fields replaced."""
    merged = dict(role_info)
    routing = dict(_mapping(role_info.get("routing")))
    patterns = dict(_mapping(role_info.get("routing_patterns")))
    for field, value in entry.items():
        if field in _PATTERN_KEYS:
            patterns[_PATTERN_KEYS[field]] = copy.deepcopy(value)
        else:
            routing[field] = copy.deepcopy(value)
    merged["routing"], merged["routing_patterns"] = routing, patterns
    if _derive_addressability(merged)[0] == "name_only":
        merged["routing_patterns"] = {}
    return merged


def _is_unreachable_keyword_role(role_info: dict) -> bool:
    if _derive_addressability(role_info)[0] != "keyword":
        return False
    examples = role_info["routing_patterns"].get("examples")
    if isinstance(examples, Mapping) and not any(examples.values()):
        role_info = {"routing_patterns": {**role_info["routing_patterns"], "examples": None}}
    return not _has_routing_patterns(role_info)


def _has_dispatch_texts(routing: Mapping[str, Any]) -> bool:
    return bool(routing.get("direct_dispatch_operation")
                and routing.get("direct_dispatch_condition"))


def _triggers(role_info: Mapping[str, Any]) -> list[str]:
    keywords = _mapping(role_info.get("routing_patterns")).get("keywords")
    return [k for k in keywords if isinstance(k, str)] if isinstance(keywords, list) else []


class _Resolver:
    """Collects findings while one model is built."""

    def __init__(self, root: Path, config: Mapping[str, Any], active_set: ActiveSet) -> None:
        self.root = root
        self.config = config
        self.active_set = active_set
        self.violations: set[str] = set()
        self.warnings: set[str] = set()
        self.notes: set[str] = set()
        self.sources: dict[str, str] = {}
        self.framework, self.protected = self._load_framework()
        self.intents = self._load_intents()
        self.roles: dict[str, Mapping[str, Any]] = dict(self.framework)

    # -- framework data ----------------------------------------------------

    def _load_framework(self) -> tuple[dict, dict[str, list[str]]]:
        """Return the framework roles and the triggers of the protected roles."""
        try:
            data = load_roles_config(self.root)
            roles, policy = data["roles"], data["tier-override-policy"]
            problem = "" if roles else "no roles found"
        except Exception as error:  # noqa: BLE001 - reported, the resolver never raises
            roles, policy, problem = {}, {}, str(error)
        if problem:
            self.violations.add(_message(
                "routing.missing-entry", "framework", "config/role-defaults.yaml", problem))
        roles = {role: info for role, info in roles.items() if isinstance(info, Mapping)}
        critical = _mapping(policy).get("security-critical-roles")
        if not isinstance(critical, list):
            critical = _DEFAULT_SECURITY_CRITICAL_ROLES
        return roles, {role: _triggers(roles[role]) for role in critical if role in roles}

    def _load_intents(self) -> Mapping:
        try:
            data = load_yaml_file(self.root / INTENTS_FILE, default=None)
            intents = (data or {}).get("intents")
            problem = "" if isinstance(intents, Mapping) else "missing or without 'intents' mapping"
        except Exception as error:  # noqa: BLE001 - reported, the resolver never raises
            intents, problem = {}, str(error)
        if problem:
            self.violations.add(_message(
                "routing.missing-entry", "framework", INTENTS_FILE, problem))
        return _mapping(intents)

    def check_framework(self) -> None:
        for role, info in self.framework.items():
            entry = _flat_entry(info)
            self.violations.update(validate_routing_entry(
                entry, path=f"roles.{role}", kind="framework",
                known_targets=self.framework, intents=self.intents))
            for field in _mapping(entry):
                self.sources[f"{role}.{field}"] = "framework"

    def check_pipeline_signals(self) -> None:
        project = _mapping(self.config.get("quality-pipelines"))
        blocks: list[tuple[str, str, Any]] = [
            ("framework", "quality_pipelines", load_quality_pipelines(str(self.root)))]
        blocks += [("project", f"quality-pipelines.{key}", project.get(key))
                   for key in ("overrides", "custom-pipelines")]
        for source, prefix, pipelines in blocks:
            for name, pipeline in _mapping(pipelines).items():
                signals = _mapping(pipeline).get("signal_keywords")
                for signal in signals if isinstance(signals, list) else []:
                    problem = text_problem(str(signal))  # the renderer stringifies too
                    if problem:
                        self.violations.add(_message(
                            _INVALID, source, f"{prefix}.{name}.signal_keywords", problem))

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
        overrides = self.config.get("routing-overrides") or {}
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
                if not isinstance(value, bool):
                    self._warning(_INVALID, path, f"expected true or false, got {_shown(value)}")
            elif key == "table-in-orchestrator":
                self._warning(_DEPRECATED, path, f"has no effect, remove it{_GRACE_HINT}")
            elif key == "pipelines":
                self._warning(_DEPRECATED, path, self._pipelines_replacement(value) + _GRACE_HINT)
            elif key != "roles":
                self._violation(_NOT_ALLOWED, path, "key is unknown or not allowed here")
        self._apply_role_overrides(overrides.get("roles") or {})

    @staticmethod
    def _pipelines_replacement(value: object) -> str:
        moved = [
            f"quality-pipelines.overrides.{name}.signal_keywords: "
            f"[{', '.join(str(signal) for signal in pipeline['signal_keywords'])}]"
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
            if role in self.framework:
                applied |= self._apply_role_override(role, entries[role])
            else:
                self._report_foreign_role(role)
        if applied and not self._has_surface():
            self._warning("routing.no-surface", "routing-overrides.roles",
                          "no provider gets a routing block (format off or main-chat mode)")

    def _report_foreign_role(self, role: object) -> None:
        path = f"routing-overrides.roles.{role}"
        try:
            skills = load_external_skills_config(self.root)["skills"].values()
            skill_roles = {_mapping(skill).get("role") for skill in skills}
        except Exception:  # noqa: BLE001 - an unreadable registry only costs the better message
            skill_roles = set()
        known = self.active_set.known_roles | skill_roles
        if role in known:
            self._warning(_NO_EFFECT, path, "project and skill roles cannot be overridden "
                          f"yet, remove the entry{_GRACE_HINT}")
            return
        nearest = difflib.get_close_matches(str(role), sorted(self.framework), n=1, cutoff=0.6)
        hint = f", did you mean '{nearest[0]}'?" if nearest else ""
        self._violation("routing.unknown-role", path, f"unknown role{hint}")

    def _apply_role_override(self, role: str, entry: object) -> bool:
        """Merge one override; return whether any field became effective."""
        path = f"routing-overrides.roles.{role}"
        base = self.framework[role]
        findings = _entry_findings(entry, "override", self.intents)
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
            if code == _NOT_ALLOWED:
                self._violation(code, _join(path, field), text)
            else:
                self._warning(code, _join(path, field), text + _GRACE_HINT)

        if fields and role not in self.active_set.roles:
            self._warning("routing.inactive-role", path, "role is not active in this project, "
                          "the override has no effect")
            return False
        accepted = {field: value for field, value in fields.items() if str(field) not in rejected}
        merged = _merge_entry(base, accepted)
        if accepted and _is_unreachable_keyword_role(merged):
            text = "a keyword role needs at least one trigger or example"
            if not rejected & set(_PATTERN_KEYS):
                self._violation(_INVALID, path, text)
                return False
            # Its own triggers are in the grace period, so the consequence is too.
            self._warning(_INVALID, f"{path}.addressability", text + _GRACE_HINT)
            accepted.pop("addressability", None)
            merged = _merge_entry(base, accepted)
        if not accepted:
            return False

        if _derive_addressability(merged)[0] == "name_only":
            for field in _PATTERN_KEYS:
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
) -> RoutingModel:
    """Build the effective routing model of a project.

    ``project_root`` is unused until project roles become a source (stage 3).
    """
    resolver = _Resolver(Path(agent_meta_root), config, active_set)
    resolver.check_framework()
    resolver.check_pipeline_signals()
    resolver.check_provider_overrides()
    resolver.apply_overrides()
    return RoutingModel(
        roles=resolver.roles,
        targets=tuple(sorted(role for role in active_set.roles if role != "orchestrator")),
        sources=resolver.sources,
        violations=tuple(sorted(resolver.violations)),
        warnings=tuple(sorted(resolver.warnings)),
        notes=tuple(sorted(resolver.notes)),
    )


def routing_write_errors(model: RoutingModel) -> list[str]:
    """Findings that reject a save: violations plus values in the grace period."""
    grace = [w for w in model.warnings if w.split(": ", 1)[0] in _GRACE_CODES]
    return sorted([*model.violations, *grace])
