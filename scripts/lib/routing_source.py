"""Loads config/routing/manifest.yaml and merges it into the role register (IC-3)."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from .io import SyncError, load_yaml_file
from .role_config import load_roles_config
from .routing_complexity import plain_keys

MANIFEST_FILE = "config/routing/manifest.yaml"
SCHEMA_VERSION = 1
# These fields live in the manifest; rights and model fields stay in role-defaults.yaml.
MANIFEST_FIELDS = ("triggers", "examples", "not_for", "priority", "intents")


def _error(code: str, text: str) -> SyncError:
    return SyncError(f"{code}: framework: {MANIFEST_FILE}: {text}")


def _duplicate_key(node: yaml.Node) -> str | None:
    """First key that occurs twice in one mapping; PyYAML would keep the last one silently."""
    if isinstance(node, yaml.MappingNode):
        names = [key.value for key, _value in node.value]
        twice = next((name for name in names if names.count(name) > 1), None)
        return twice or next(filter(None, (_duplicate_key(value) for _key, value in node.value)), None)
    if isinstance(node, yaml.SequenceNode):
        return next(filter(None, map(_duplicate_key, node.value)), None)
    return None


def _manifest_duplicate_key(path: Path) -> str | None:
    """First duplicate mapping key in the manifest; unreadable YAML falls through."""
    try:
        text = path.read_text(encoding="utf-8")
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except (OSError, yaml.YAMLError):
        return None
    return _duplicate_key(node)


def load_routing_manifest(agent_meta_root: Path) -> dict:
    """Return the validated top level of the manifest; raises ``SyncError``."""
    path = Path(agent_meta_root) / MANIFEST_FILE
    duplicate = _manifest_duplicate_key(path)
    if duplicate is not None:
        raise _error("routing.invalid-entry", f"duplicate key '{duplicate}'")
    try:
        data = load_yaml_file(path, default=None, on_error="raise")
    except Exception as error:  # noqa: BLE001 - one code for every unreadable file
        raise _error("routing.missing-entry", str(error)) from error
    if data is None:
        raise _error("routing.missing-entry", "file is missing or empty")
    if not isinstance(data, Mapping):
        raise _error("routing.invalid-entry", "expected a mapping")
    if type(data.get("schema")) is not int or data["schema"] != SCHEMA_VERSION:
        raise _error("routing.unsupported-schema",
                     f"unsupported version {data.get('schema')!r}, supported: {SCHEMA_VERSION}")
    for key in ("intents", "roles"):
        if not isinstance(data.get(key), Mapping):
            raise _error("routing.invalid-entry", f"{key}: expected a mapping")
    if not all(isinstance(text, str) for text in data["intents"].values()):
        raise _error("routing.invalid-entry", "intents: every value must be a text")
    for key in ("selections", "path-groups", "complexity"):
        if key in data and data[key] is not None and not isinstance(data[key], Mapping):
            raise _error("routing.invalid-entry", f"{key}: expected a mapping")
    if data.get("complexity") is not None:
        data["complexity"] = plain_keys(data["complexity"])
    return dict(data)


def load_routed_roles(agent_meta_root: Path) -> dict[str, dict]:
    """Framework roles with their manifest fields merged into ``routing``."""
    entries = load_routing_manifest(agent_meta_root)["roles"]
    roles = load_roles_config(agent_meta_root).get("roles") or {}
    for role, info in roles.items():
        entry = entries.get(role)
        if isinstance(info, dict) and isinstance(entry, Mapping):
            info["routing"] = {**(info.get("routing") or {}), **entry}
    return roles


def manifest_location_findings(
    roles: Mapping[str, Any], manifest: Mapping[str, Any]
) -> list[tuple[str, str, str]]:
    """``(path, code, text)`` for every field or entry in the wrong file."""
    entries, findings = manifest["roles"], []
    for role, entry in entries.items():
        if not isinstance(entry, Mapping):
            findings.append((f"roles.{role}", "routing.invalid-entry",
                             f"expected a mapping, got {entry!r}"))
        elif role not in roles:
            findings.append((f"roles.{role}", "routing.unknown-role",
                             "has no entry in config/role-defaults.yaml"))
    for role, info in roles.items():
        if not isinstance(info, Mapping):
            findings.append((f"roles.{role}", "routing.invalid-entry",
                             f"expected a mapping, got {info!r}"))
            continue
        routing, entry = info.get("routing") or {}, entries.get(role)
        if not isinstance(routing, Mapping):
            routing = {}
        if "routing_patterns" in info:
            findings.append((f"roles.{role}.routing_patterns", "routing.field-not-allowed",
                             f"moved to {MANIFEST_FILE}"))
        findings += [(f"roles.{role}.routing.{field}", "routing.field-not-allowed",
                      f"belongs to {MANIFEST_FILE}")
                     for field in MANIFEST_FIELDS if field in routing]
        findings += [(f"roles.{role}.{field}", "routing.field-not-allowed",
                      "belongs to config/role-defaults.yaml")
                     for field in (entry if isinstance(entry, Mapping) else ())
                     if field not in MANIFEST_FIELDS]
        if "addressability" not in routing:
            findings.append((f"roles.{role}", "routing.missing-entry",
                             "addressability must be set in config/role-defaults.yaml"))
        elif routing["addressability"] == "keyword" and not isinstance(entry, Mapping):
            findings.append((f"roles.{role}", "routing.missing-entry",
                             f"a keyword role needs an entry in {MANIFEST_FILE}"))
    return findings
