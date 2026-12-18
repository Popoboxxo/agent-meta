"""Vendored MCP tool manifests and deterministic tool-domain expansion.

SPEC ``SPEC-REQOGNILOOM-ACTIVATION-2026-12-07`` (IC-3, IC-6): a server that
wants a tool *surface* instead of a hand-maintained allow-list ships a full
manifest snapshot under ``config/mcp-manifests/<server>.tool-manifest.json``.
Roles opt in with prefixes ("tool domains"); :func:`expand` turns them into
concrete tool names at render time.

Every failure mode is fail-closed: a missing or inconsistent manifest raises,
and an unknown domain raises :class:`ManifestDomainError`. "Empty" never means
"all tools". The parser is stdlib ``json`` only and never touches the network.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

#: Directory and suffix of a vendored manifest (IC-3, Q5).
MANIFEST_DIR = "config/mcp-manifests"
MANIFEST_SUFFIX = ".tool-manifest.json"

#: Snapshot header fields that must be present and non-empty (IC-3, AC-5).
REQUIRED_SNAPSHOT_FIELDS = (
    "server",
    "server_version",
    "source",
    "source_commit",
    "vendored_at",
    "tool_count",
    "prefix_count",
)


class ManifestError(Exception):
    """Base class for every fail-closed manifest problem."""


class ManifestMissingError(ManifestError):
    """The snapshot file is absent or unreadable."""


class ManifestIntegrityError(ManifestError):
    """The snapshot exists but violates the IC-3 integrity rules."""


class ManifestDomainError(ManifestError):
    """A declared tool domain has no tool in the manifest.

    Carries the offending ``domain`` and the ``known_domains`` it was checked
    against, so ``--validate`` can name both (AC-6).
    """

    def __init__(self, domain: str, known_domains: list[str] | tuple[str, ...]):
        self.domain = domain
        self.known_domains = tuple(known_domains)
        known = ", ".join(self.known_domains) or "(none)"
        super().__init__(f"unknown tool domain '{domain}' — known: {known}")


def manifest_path(agent_meta_root: Path, server: str) -> Path:
    """Return the manifest location for ``server`` (IC-3 naming scheme)."""
    return Path(agent_meta_root) / MANIFEST_DIR / f"{server}{MANIFEST_SUFFIX}"


@lru_cache(maxsize=None)
def _load_manifest_cached(agent_meta_root: Path, server: str) -> dict:
    path = manifest_path(agent_meta_root, server)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ManifestMissingError(
            f"manifest for '{server}' is missing or unreadable "
            f"({MANIFEST_DIR}/{path.name}): {exc.strerror or exc}"
        ) from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ManifestIntegrityError(
            f"manifest for '{server}' is not valid JSON: {exc}"
        ) from exc
    _check_integrity(server, data)
    return data


def load_manifest(agent_meta_root: Path, server: str) -> dict:
    """Load and integrity-check one manifest snapshot (IC-3, fail-closed).

    Results are cached per process (``agent_meta_root``, ``server``): a sync
    run parses each manifest exactly once and every role is served from the
    parsed object (IC-5, Q7). The returned mapping is shared — callers must
    treat it as read-only. Tests that rewrite a snapshot call
    ``_load_manifest_cached.cache_clear()``.
    """
    return _load_manifest_cached(Path(agent_meta_root), str(server))


def _check_integrity(server: str, data: object) -> None:
    """Raise :class:`ManifestIntegrityError` on a structurally broken snapshot."""
    if not isinstance(data, dict):
        raise ManifestIntegrityError(
            f"manifest for '{server}' is not a JSON object"
        )
    snapshot = data.get("snapshot")
    if not isinstance(snapshot, dict):
        raise ManifestIntegrityError(
            f"manifest for '{server}' has no 'snapshot' header object"
        )
    empty = [
        field for field in REQUIRED_SNAPSHOT_FIELDS
        if snapshot.get(field) in (None, "", 0)
    ]
    if empty:
        raise ManifestIntegrityError(
            f"manifest for '{server}' has empty snapshot field(s): "
            + ", ".join(empty)
        )
    tools = data.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ManifestIntegrityError(
            f"manifest for '{server}' has no 'tools' list"
        )
    declared = snapshot.get("tool_count")
    if not isinstance(declared, int) or declared != len(tools):
        raise ManifestIntegrityError(
            f"manifest for '{server}': snapshot.tool_count ({declared!r}) does "
            f"not match len(tools) ({len(tools)})"
        )
    seen: set[str] = set()
    duplicates: list[str] = []
    for tool in tools:
        if not isinstance(tool, dict):
            raise ManifestIntegrityError(
                f"manifest for '{server}' contains a non-object tool entry"
            )
        name = tool.get("name")
        if not isinstance(name, str) or not name:
            raise ManifestIntegrityError(
                f"manifest for '{server}' contains a tool without a name"
            )
        if not isinstance(tool.get("prefix"), str) or not tool.get("prefix"):
            raise ManifestIntegrityError(
                f"manifest for '{server}': tool '{name}' has no 'prefix'"
            )
        if name in seen:
            duplicates.append(name)
        seen.add(name)
    if duplicates:
        raise ManifestIntegrityError(
            f"manifest for '{server}' contains duplicate tool name(s): "
            + ", ".join(sorted(set(duplicates)))
        )


def domains(manifest: dict) -> dict[str, list[str]]:
    """Return ``prefix -> sorted tool names`` for one parsed manifest (IC-6)."""
    grouped: dict[str, list[str]] = {}
    for tool in manifest.get("tools") or []:
        grouped.setdefault(str(tool.get("prefix")), []).append(str(tool.get("name")))
    return {prefix: sorted(names) for prefix, names in sorted(grouped.items())}


def expand(
    allowed_domains: list[str] | tuple[str, ...] | None,
    blocked_tools: list[str] | tuple[str, ...] | None,
    allowed_tools: list[str] | tuple[str, ...] | None,
    allow_write: bool,
    manifest: dict,
) -> list[str]:
    """Expand tool domains to concrete tool names (IC-6, AC-6/AC-7).

    Effective set: ``((∪ domains ∪ allowed_tools) \\ blocked_tools) ∩ manifest``,
    additionally ``∩ {is_write == false}`` when ``allow_write`` is false.
    Domains match the manifest's own ``prefix`` field, never a split of the
    tool name. The result is sorted and deduplicated, so two calls with the
    same inputs are byte-identical. An unknown domain is an error — never an
    empty result that silently widens or narrows the role.
    """
    grouped = domains(manifest)
    wanted: list[str] = []
    for domain in allowed_domains or []:
        names = grouped.get(str(domain))
        if not names:
            raise ManifestDomainError(str(domain), sorted(grouped))
        wanted.extend(names)
    wanted.extend(str(name) for name in allowed_tools or [])

    blocked = {str(name) for name in blocked_tools or []}
    by_name: dict[str, dict] = {}
    for tool in manifest.get("tools") or []:
        name = tool.get("name") if isinstance(tool, dict) else None
        if not isinstance(name, str) or not name:
            raise ManifestIntegrityError(
                "manifest contains a tool entry without a name"
            )
        by_name[name] = tool
    selected: set[str] = set()
    for name in wanted:
        tool = by_name.get(name)
        if tool is None or name in blocked:
            continue
        if not allow_write and bool(tool.get("is_write")):
            continue
        selected.add(name)
    return sorted(selected)
