"""Consistency checks for the PR template family (issue #957, spec IC-09).

One module, seven check IDs, active only while ``pr-templates.enabled`` is
truthy (an absent section or ``enabled: false`` yields no finding):

* ``pr-templates.missing-required-section`` (ERROR) — a template source is
  missing a Markdown heading listed in its ``required-sections`` frontmatter.
* ``pr-templates.unknown-placeholder`` (ERROR) — a template body carries a
  ``{{TOKEN}}`` that is not a known variable family.
* ``pr-templates.unknown-host`` (WARNING) — the configured ``git.platform`` /
  adapter cannot resolve a PR template host (IC-03/AC-14).
* ``pr-templates.foreign-file`` (WARNING) — a target file exists without the
  PR ownership marker in ``mode: manage`` (IC-06/AC-05).
* ``pr-templates.diverged`` (WARNING) — a target file differs from its sidecar
  index hash (IC-12/AC-06).
* ``pr-templates.frontmatter`` (ERROR) — a template source frontmatter misses
  ``name``, ``version`` or ``required-sections`` (IC-01/IC-09).
* ``pr-templates.index-missing`` (WARNING) — a generated (marked) target file
  has no entry in ``.meta-config/pr-template-index.json`` (IC-12/AC-21).

Fail-soft by contract: unreadable files, malformed config or an unresolvable
template name never raise; the check reports what it can and stays quiet on
everything it could not inspect.
"""
from __future__ import annotations

import re
from pathlib import Path

from .report import Finding, Severity

_SECTION = "pr-templates"
_PROJECT_CONFIG = ".meta-config/project.yaml"

_CHECK_MISSING_SECTION = f"{_SECTION}.missing-required-section"
_CHECK_UNKNOWN_PLACEHOLDER = f"{_SECTION}.unknown-placeholder"
_CHECK_UNKNOWN_HOST = f"{_SECTION}.unknown-host"
_CHECK_FOREIGN = f"{_SECTION}.foreign-file"
_CHECK_DIVERGED = f"{_SECTION}.diverged"
_CHECK_FRONTMATTER = f"{_SECTION}.frontmatter"
_CHECK_INDEX_MISSING = f"{_SECTION}.index-missing"

#: Every check ID this module may emit (IC-09 severity matrix).
CHECK_IDS = (
    _CHECK_MISSING_SECTION,
    _CHECK_UNKNOWN_PLACEHOLDER,
    _CHECK_UNKNOWN_HOST,
    _CHECK_FOREIGN,
    _CHECK_DIVERGED,
    _CHECK_FRONTMATTER,
    _CHECK_INDEX_MISSING,
)

_HEADING_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_UPPER_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_DOTTED_PLACEHOLDER_RE = re.compile(r"\{\{([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z0-9_.]+)\}\}")


class _CaptureLog:
    """Minimal log sink collecting ``warn`` calls without printing."""

    def __init__(self) -> None:
        self.warnings: list[str] = []

    def warn(self, message: str, p0: bool = False) -> None:
        self.warnings.append(str(message))

    def warning(self, message: str, p0: bool = False) -> None:
        """Alias for ``warn`` (matches the ``SyncLog`` logging contract)."""
        self.warn(message, p0=p0)

    def skip(self, target: str, reason: str) -> None:
        return None

    def note(self, target: str, reason: str) -> None:
        return None


def _load_config(root: Path) -> dict:
    """Load the project config leniently (missing/unparseable file -> {})."""
    from ..io import _load_yaml_or_json

    config, _ = _load_yaml_or_json(Path(root) / _PROJECT_CONFIG)
    return config if isinstance(config, dict) else {}


def _rel(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def _parse_frontmatter(text: str):
    """Return ``(data, body, error)`` for a template source text."""
    from ..frontmatter import split_frontmatter
    from ..io import yaml_safe_load

    fm_block, body = split_frontmatter(text)
    if not fm_block:
        return None, body, "no YAML frontmatter"
    inner = re.sub(r"^---\n?", "", fm_block)
    inner = re.sub(r"\n?---\s*$", "", inner)
    try:
        data = yaml_safe_load(inner)
    except Exception as exc:  # noqa: BLE001 - PyYAML error is implementation detail
        return None, body, f"invalid YAML frontmatter ({type(exc).__name__})"
    if not isinstance(data, dict):
        return None, body, "frontmatter is not a mapping"
    return data, body, None


def _has_section_heading(body: str, section: str) -> bool:
    pattern = re.compile(
        rf"^\s{{0,3}}#{{1,6}}\s+{re.escape(section.strip())}\s*#*\s*$",
        re.MULTILINE | re.IGNORECASE,
    )
    return bool(pattern.search(_HEADING_FENCE_RE.sub("", body)))


def _active_body(body: str, root: Path, config: dict,
                 *, project_root: Path | None = None) -> str:
    """Strip inactive conditional blocks when the variable map is available."""
    try:
        from ..config import build_variables
        from ..variables import strip_inactive_conditional_blocks

        variables, _warnings = build_variables(
            config, root, project_root or root)
        if isinstance(variables, dict) and variables:
            return strip_inactive_conditional_blocks(body, variables)
    except (Exception, SystemExit):  # noqa: BLE001 - fail-soft, keep body as-is
        pass
    return body


def _unknown_placeholders(body: str, known_extra: set) -> list[str]:
    """Return unknown placeholder tokens in *body* (ordered, deduplicated)."""
    from .placeholders import _BUILTIN_VARS, _DYNAMIC_PREFIXES

    stripped = _HEADING_FENCE_RE.sub("", body)
    stripped = _INLINE_CODE_RE.sub("", stripped)
    known = set(_BUILTIN_VARS) | set(known_extra)
    unknown: list[str] = []
    for match in _UPPER_PLACEHOLDER_RE.finditer(stripped):
        token = match.group(1)
        if token in known or any(p.match(token) for p in _DYNAMIC_PREFIXES):
            continue
        if token not in unknown:
            unknown.append(token)
    for match in _DOTTED_PLACEHOLDER_RE.finditer(stripped):
        token = match.group(1)
        if token.startswith(("PR_VARS.", "platform.")):
            continue
        if token not in unknown:
            unknown.append(token)
    return unknown


def _source_files(framework_root: Path, project_root: Path) -> list[tuple[Path, Path]]:
    """Framework and project-layer PR template source files with base root."""
    from ..issue_conventions import PR_TEMPLATE_SOURCE_ROOT

    entries: list[tuple[Path, Path]] = []
    for rel_dir in (
        f"{PR_TEMPLATE_SOURCE_ROOT}/1-generic",
        f"{PR_TEMPLATE_SOURCE_ROOT}/2-platform",
    ):
        directory = framework_root / rel_dir
        if directory.is_dir():
            entries.extend(
                (path, framework_root) for path in sorted(directory.glob("*.md")))
    project_dir = project_root / ".meta-config" / "pr-templates"
    if project_dir.is_dir():
        entries.extend(
            (path, project_root) for path in sorted(project_dir.glob("*.md")))
    return entries


def _check_source_file(path: Path, root: Path, config: dict, *,
                       framework_root: Path,
                       project_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    rel = _rel(path, root)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return findings

    data, body, error = _parse_frontmatter(text)
    if error is not None:
        findings.append(Finding(
            Severity.ERROR, _CHECK_FRONTMATTER, rel,
            f"PR template '{rel}' frontmatter invalid: {error}.",
            "Add YAML frontmatter with name, version, description and "
            "required-sections (IC-01).",
        ))
    else:
        missing = [
            key for key in ("name", "version", "description", "required-sections")
            if key not in data or data.get(key) in (None, "", [])
        ]
        if missing:
            findings.append(Finding(
                Severity.ERROR, _CHECK_FRONTMATTER, rel,
                f"PR template '{rel}' frontmatter is missing: "
                f"{', '.join(missing)}.",
                "Add the mandatory frontmatter fields (IC-01).",
            ))
        sections = data.get("required-sections")
        if sections is not None and not isinstance(sections, (list, tuple)):
            findings.append(Finding(
                Severity.ERROR, _CHECK_FRONTMATTER, rel,
                f"PR template '{rel}' required-sections must be a list.",
                "Declare required-sections as a YAML list of headings.",
            ))
        elif isinstance(sections, (list, tuple)):
            name = str(data.get("name") or path.stem)
            for section in sections:
                if not isinstance(section, str) or not section.strip():
                    continue
                if not _has_section_heading(body, section):
                    findings.append(Finding(
                        Severity.ERROR, _CHECK_MISSING_SECTION, rel,
                        f"PR template '{name}' is missing required section "
                        f"'{section}' (heading '## {section}').",
                        f"Add the heading '## {section}' to '{rel}' or remove "
                        "it from required-sections.",
                    ))

    variables = config.get("variables")
    known_extra = set(variables.keys()) if isinstance(variables, dict) else set()
    active = _active_body(
        body, framework_root, config, project_root=project_root)
    for token in _unknown_placeholders(active, known_extra):
        findings.append(Finding(
            Severity.ERROR, _CHECK_UNKNOWN_PLACEHOLDER, rel,
            f"PR template '{rel}' uses unknown placeholder "
            f"'{{{{{token}}}}}'.",
            "Use a known built-in variable, a PR_VARS.<key> variable or "
            "declare the key in project.yaml variables:.",
        ))
    return findings


def _target_checks(framework_root: Path, project_root: Path, section: dict,
                   config: dict) -> list[Finding]:
    findings: list[Finding] = []
    from ..errors import SyncError
    from ..io import content_hash
    from ..issue_conventions import (
        carries_pr_template_marker,
        load_pr_template_index,
        pr_template_targets,
        resolve_pr_templates,
    )

    platforms = [
        str(platform).strip()
        for platform in (config.get("platforms") or [])
        if str(platform).strip()
    ]
    try:
        resolved = resolve_pr_templates(
            framework_root, project_root, config, platforms=platforms, log=None)
    except SyncError:
        resolved = {}

    default_name = str(section.get("default") or "default").strip() or "default"
    templates = section.get("templates") or []
    if isinstance(templates, str):
        templates = [templates]
    named_names = []
    for entry in templates:
        name = str(entry).strip()
        if name and name not in named_names:
            named_names.append(name)

    capture = _CaptureLog()
    targets = pr_template_targets(
        framework_root, config, names=named_names,
        default_name=default_name if default_name in resolved else "",
        log=capture,
    )
    seen_host: set[str] = set()
    for warning in capture.warnings:
        if not str(warning).startswith(_CHECK_UNKNOWN_HOST):
            continue
        if warning in seen_host:
            continue
        seen_host.add(warning)
        findings.append(Finding(
            Severity.WARNING, _CHECK_UNKNOWN_HOST, _PROJECT_CONFIG,
            str(warning),
            "Set git.platform to a tracker adapter that declares the PR "
            "template capability (IC-03).",
        ))

    index = load_pr_template_index(project_root, log=capture)
    mode = section.get("mode", "off")
    for target in targets:
        if target["name"] not in resolved:
            continue
        rel_path = target["rel_path"]
        path = project_root / rel_path
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        entry = index.get(rel_path)
        carries = carries_pr_template_marker(text)
        if not carries and mode == "manage":
            findings.append(Finding(
                Severity.WARNING, _CHECK_FOREIGN, rel_path,
                f"'{rel_path}' exists without the PR template marker in mode "
                "'manage' — the sync leaves it untouched.",
                "Delete the file or set pr-templates.force to let the sync "
                "overwrite it.",
            ))
        if entry is None and carries:
            findings.append(Finding(
                Severity.WARNING, _CHECK_INDEX_MISSING, rel_path,
                f"'{rel_path}' looks generated but has no entry in "
                "'.meta-config/pr-template-index.json'.",
                "Re-run the sync in manage mode to register the sidecar index.",
            ))
        if isinstance(entry, dict) and entry.get("hash") and (
                content_hash(text) != entry.get("hash")):
            findings.append(Finding(
                Severity.WARNING, _CHECK_DIVERGED, rel_path,
                f"'{rel_path}' differs from its PR template index hash "
                "(local edit).",
                "Keep the local edit, or restore it with a sync/force run.",
            ))
    return findings


def check_pr_templates(root: Path, *, project_root: Path | None = None,
                       config: dict | None = None) -> list[Finding]:
    """Validate PR templates, targets and the sidecar index (IC-09).

    ``root`` is the framework checkout (holds ``pr-templates/`` and
    ``config/issue-adapters.yaml``); ``project_root`` is the consumer project
    owning ``.meta-config/project.yaml``, the override layer and the generated
    targets. Without a separate project root both coincide (self-hosted
    checkout, direct callers). ``config`` may carry the already-loaded consumer
    config; otherwise it is read from ``project_root``.

    Active only when the project config carries a ``pr-templates`` section
    with ``enabled: true``; an absent block or ``enabled: false`` returns
    ``[]`` so the default checkout stays at its baseline finding count.
    """
    framework_root = Path(root)
    consumer_root = (
        Path(project_root) if project_root is not None else framework_root)
    if config is None:
        config = _load_config(consumer_root)
    section = config.get("pr-templates")
    if not isinstance(section, dict) or not section.get("enabled", False):
        return []

    findings: list[Finding] = []
    for path, base_root in _source_files(framework_root, consumer_root):
        findings.extend(_check_source_file(
            path, base_root, config,
            framework_root=framework_root, project_root=consumer_root))
    findings.extend(_target_checks(
        framework_root, consumer_root, section, config))
    return findings
