"""Loads config/routing/manifest.yaml and merges it into the role register (IC-3)."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from .io import SyncError, load_yaml_file
from .role_config import load_roles_config

MANIFEST_FILE = "config/routing/manifest.yaml"
SCHEMA_VERSION = 1
# These fields live in the manifest; rights and model fields stay in role-defaults.yaml.
MANIFEST_FIELDS = ("triggers", "examples", "not_for", "priority", "intents")


def _error(code: str, text: str) -> SyncError:
    return SyncError(f"{code}: framework: {MANIFEST_FILE}: {text}")


def load_routing_manifest(agent_meta_root: Path) -> dict:
    """Return the validated top level of the manifest; raises ``SyncError``."""
    try:
        data = load_yaml_file(
            Path(agent_meta_root) / MANIFEST_FILE, default=None, on_error="raise")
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
    return dict(data)


def load_routed_roles(agent_meta_root: Path) -> dict[str, dict]:
    """Framework roles with their manifest fields merged into ``routing``."""
    if not (Path(agent_meta_root) / MANIFEST_FILE).exists():
        # removed with the data move
        roles = load_roles_config(agent_meta_root).get("roles") or {}
        for info in roles.values():
            patterns = info.get("routing_patterns") or {}
            info.setdefault("routing", {}).update({
                field: patterns[key]
                for field, key in (("triggers", "keywords"), ("examples", "examples"))
                if key in patterns})
        return roles
    entries = load_routing_manifest(agent_meta_root)["roles"]
    roles = load_roles_config(agent_meta_root).get("roles") or {}
    for role, info in roles.items():
        entry = entries.get(role)
        if isinstance(info, dict) and isinstance(entry, Mapping):
            info["routing"] = {**(info.get("routing") or {}), **entry}
    return roles
