"""``--validate`` check ``foreign-frontmatter-key`` (#1418, ADR-A).

A provider whose agent loader is strict about frontmatter keys declares a
check-only allow-list ``agent-transform.validate-allowed-keys`` in
``config/ai-providers.yaml`` (today: Gemini, from the Gemini CLI
``agentLoader.ts``). The render strips agent-meta's bookkeeping keys through the
provenance-preserving ``frontmatter_strip_fields`` channel (a blacklist); this
check is the whitelist guarantee on top of it:

* every rendered agent of an active provider with the allow-list may carry only
  allowed frontmatter keys -- a new template key that slips through the strip
  list, or a stale pre-#1418 render, is a ``Severity.ERROR`` finding;
* a keep list (project ``provider-options.<P>.frontmatter-keep-fields`` or
  registry ``frontmatter_keep_fields``) naming a non-allowed key would re-emit
  it on the next sync, so it is an ERROR finding on the config as well.

The allow-list never drives emission. A project may replace it via
``provider-options.<P>.validate-allowed-keys`` (loader drift, R-8).
Provider-agnostic: only declared config values are read; a provider without the
key is never scanned (AC-1418-5). Never raises on malformed input.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Iterator

from ..frontmatter import parse_frontmatter_text
from ..providers import load_providers_config, resolve_providers
from .report import Finding, Severity

#: Stable finding label (spec IC-1418); CI greps for it.
CHECK_FOREIGN_FRONTMATTER_KEY = "foreign-frontmatter-key"

#: ``agent-transform`` key (registry) and ``provider-options`` key (project).
VALIDATE_ALLOWED_KEYS = "validate-allowed-keys"

_KEEP_CHANNELS = (
    ("project", "frontmatter-keep-fields"),
    ("registry", "frontmatter_keep_fields"),
)


def _str_list(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    return [item for item in value if isinstance(item, str)]


def _project_options(config: dict, provider: str) -> dict:
    options = config.get("provider-options") if isinstance(config, dict) else None
    entry = options.get(provider) if isinstance(options, dict) else None
    return entry if isinstance(entry, dict) else {}


def resolve_validate_allowed_keys(entry: dict, project_options: dict) -> frozenset[str] | None:
    """Effective allow-list for one provider, or ``None`` (check disabled).

    A list in ``project_options`` replaces the registry list; otherwise the
    registry ``agent-transform.validate-allowed-keys`` applies.
    """
    project_value = _str_list((project_options or {}).get(VALIDATE_ALLOWED_KEYS))
    if project_value is not None:
        return frozenset(project_value)
    transform = (entry or {}).get("agent-transform") if isinstance(entry, dict) else None
    if not isinstance(transform, dict):
        return None
    registry_value = _str_list(transform.get(VALIDATE_ALLOWED_KEYS))
    return frozenset(registry_value) if registry_value is not None else None


def foreign_frontmatter_keys(text: str, allowed: Iterable[str]) -> list[str]:
    """Sorted frontmatter keys of *text* outside *allowed* (``[]`` without frontmatter)."""
    try:
        parsed = parse_frontmatter_text(text)
    except Exception:  # noqa: BLE001 - fail-soft: unparseable is another check's job
        return []
    if not isinstance(parsed, dict):
        return []
    allowed_set = set(allowed)
    return sorted(str(key) for key in parsed if str(key) not in allowed_set)


def _agents_dir(entry: dict) -> str | None:
    """Agents directory the sync writes for this entry (discovery-aware)."""
    from ..sync_pipeline import resolve_discovery_paths

    resolved = resolve_discovery_paths(entry)
    agents_dir = resolved.get("agents_dir") if isinstance(resolved, dict) else None
    return agents_dir if isinstance(agents_dir, str) and agents_dir else None


def _iter_agents(directory: Path, ext: str) -> Iterator[Path]:
    if not directory.is_dir():
        return
    for path in sorted(directory.iterdir()):
        if path.is_file() and path.name.endswith(ext) and ".sync-backup-" not in path.name:
            yield path


def _active_providers(config: dict, registry: dict) -> list[str]:
    try:
        return list(resolve_providers(config if isinstance(config, dict) else {},
                                      registry, tolerate_unknown=True))
    except (TypeError, ValueError):
        return []


def _file_findings(provider: str, entry: dict, allowed: frozenset[str],
                   project_root: Path) -> list[Finding]:
    agents_dir = _agents_dir(entry)
    if agents_dir is None:
        return []
    ext = str(entry.get("agent_ext", ".md"))
    findings: list[Finding] = []
    for path in _iter_agents(project_root / agents_dir, ext):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        try:
            rel = path.relative_to(project_root).as_posix()
        except ValueError:
            rel = str(path)
        for key in foreign_frontmatter_keys(text, allowed):
            findings.append(Finding(
                Severity.ERROR, CHECK_FOREIGN_FRONTMATTER_KEY, rel,
                f"{CHECK_FOREIGN_FRONTMATTER_KEY}: '{key}' is not accepted by the "
                f"{provider} agent loader ({VALIDATE_ALLOWED_KEYS})",
                f"Re-run sync.py; if '{key}' persists, add it to "
                f"{provider} frontmatter_strip_fields and drop it from any keep list.",
            ))
    return findings


def _keep_findings(provider: str, entry: dict, project_options: dict,
                   allowed: frozenset[str], config_label: str) -> list[Finding]:
    findings: list[Finding] = []
    for origin, key in _KEEP_CHANNELS:
        source = project_options if origin == "project" else entry
        label = config_label if origin == "project" else "config/ai-providers.yaml"
        for field in _str_list(source.get(key)) or []:
            if field in allowed:
                continue
            findings.append(Finding(
                Severity.ERROR, CHECK_FOREIGN_FRONTMATTER_KEY, label,
                f"{CHECK_FOREIGN_FRONTMATTER_KEY}: {provider} {key} keeps '{field}', "
                f"which the {provider} agent loader does not accept ({VALIDATE_ALLOWED_KEYS})",
                f"Remove '{field}' from {provider} {key}.",
            ))
    return findings


def check_foreign_frontmatter_keys(
    project_root: Path,
    config: dict,
    agent_meta_root: Path,
    config_label: str = "project.yaml",
) -> list[Finding]:
    """Findings for every active provider that declares ``validate-allowed-keys``.

    The registry is loaded with *config* so project surface overrides
    (``agent-discovery``) select the same agents directory the sync wrote.
    """
    config = config if isinstance(config, dict) else {}
    try:
        registry = load_providers_config(agent_meta_root, config)
    except Exception:  # noqa: BLE001 - registry errors are reported elsewhere
        return []
    if not isinstance(registry, dict):
        return []
    findings: list[Finding] = []
    for provider in _active_providers(config, registry):
        entry = registry.get(provider)
        if not isinstance(entry, dict):
            continue
        options = _project_options(config, provider)
        allowed = resolve_validate_allowed_keys(entry, options)
        if allowed is None:
            continue
        findings += _keep_findings(provider, entry, options, allowed, config_label)
        findings += _file_findings(provider, entry, allowed, Path(project_root))
    return findings
