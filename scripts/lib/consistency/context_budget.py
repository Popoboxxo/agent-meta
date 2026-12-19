"""Context budget and reachability checks (IC-10, SPEC-CONTEXT-PROFILES-2026-10-11).

Pure functions over the files of a synced project -- the sync end, the doctor
and tests call the same functions (ADR-6). Every check has the signature::

    check_<name>(project_root, active_providers, capabilities, active_set)
        -> list[Finding]

``capabilities[provider]`` is the merged provider mapping (ai-providers.yaml
path keys plus provider-capabilities.yaml cap/channel keys, see
``context_report.merge_provider_mappings``). All provider differences are
expressed through those keys (``context_file``, ``rules_dir``, ``skills_dir``,
``rules_read_channels``, ``skills_discovery_dirs``, ``context_*_cap_*``) --
never through provider names.

The severity policy (``SPEC_SEVERITY`` & co.) and the entry-file cap checks
(over-hard/over-soft/near-hard) live in :mod:`lib.consistency.context_caps` --
split out to respect this module's 600-line ceiling -- and are re-exported here
so call sites keep using ``context_budget.<name>``. Sync end stays report-only
(ERROR lands in the sync.log error list, exit code unchanged); ``--doctor``
exits 1 on an effective ERROR.

Not part of this module: ``context.token-report`` (0a report). Known gap, Phase 1:
the Copilot soft cap is per instruction file (checked here only against the entry file).

``active_set`` is part of the shared signature; none of the checks here
depends on the role set (rules and skills are not roles), so it is unused.
"""
from __future__ import annotations

import fnmatch
import re
from collections import Counter
from pathlib import Path
from typing import Mapping, Optional, Sequence

from .context_caps import (  # noqa: F401 - re-exported for call sites and tests
    EMITTED_SEVERITY, NEAR_HARD_CAP_RATIO, PHASE0_SEVERITY, PHASE1_PROMOTED,
    SPEC_SEVERITY, _read_text, _warn, check_near_hard_cap, check_over_hard_cap,
    check_over_soft_cap,
)
from .surface_content import content_expected

_ANCHORS_YAML = "config/context-anchors.yaml"
# scripts/lib/consistency/context_budget.py -> framework root (repo or .agent-meta)
_FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]

CHANNEL_NATIVE = "native-rules-dir"
CHANNEL_PATH_SCOPED = "path-scoped"
CHANNEL_SKILLS = "skills"
_FILE_CHANNELS = (CHANNEL_NATIVE, CHANNEL_PATH_SCOPED)

COMPACT_MARKER = "CONTEXT_PROFILE_COMPACT"
#: Render-side markers that must never appear in a native rule source (IC-03 /
#: IC-09): the profile AND roster gates belong to agents/context templates
#: (variables.py force-adds both for the render path), so a stray marker in a
#: rule would be silently resolved instead of flagged.
RULE_FORBIDDEN_MARKERS = (COMPACT_MARKER, "ROSTER_IN_HARNESS")
# Row of a lazy-skill table: "| skill-name | description |" below a "| Skill |" header.
_TABLE_HEADER_RE = re.compile(r"^\|\s*Skill\s*\|", re.IGNORECASE)
_TABLE_ROW_RE = re.compile(r"^\|\s*([A-Za-z0-9][A-Za-z0-9_.-]*)\s*\|")
_TABLE_SEPARATOR_RE = re.compile(r"^\|[\s:|-]+\|?\s*$")
_LAZY_POINTER_MARKER = "Übrige Regeln (Lazy-Load)"
_FRONTMATTER_RE = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _load_anchor_list(key: str) -> list:
    """Return ``context-anchors.yaml: <key>`` (a list), ``[]`` if absent/unreadable.

    Only *environment* failures stay fail-soft: a missing/unreadable file,
    undecodable bytes or a PyYAML-less runtime yield ``[]`` (no exemptions).
    A malformed anchors document is **not** swallowed -- the parse error (and
    any other unexpected exception) propagates, because a blanket ``except``
    silently turned every anchors defect into "no exemptions at all" and the
    suppression stayed invisible (issue #1594).
    """
    try:
        text = (_FRAMEWORK_ROOT / _ANCHORS_YAML).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    from ..errors import SyncError
    from ..io import yaml_safe_load

    try:
        data = yaml_safe_load(text)
    except SyncError:  # PyYAML not installed -> no exemptions
        return []
    value = data.get(key) if isinstance(data, dict) else None
    return list(value) if isinstance(value, list) else []


def _intentional_unread() -> list:
    """Globs of ``intentional_unread``; entries are ``str`` or ``{glob, reason}``."""
    globs = []
    for entry in _load_anchor_list("intentional_unread"):
        glob = entry.get("glob") if isinstance(entry, dict) else entry
        if isinstance(glob, str) and glob:
            globs.append(glob)
    return globs


def _rel(path: Path, project_root: Path) -> str:
    try:
        return path.relative_to(project_root).as_posix()
    except ValueError:
        return path.as_posix()


def _rule_files(project_root: Path, caps: Mapping) -> list:
    """Generated rule files of a provider (``rules_dir/*.md``), sorted."""
    rules_dir = caps.get("rules_dir")
    if not caps.get("has_rules") or not rules_dir:
        return []
    directory = project_root / rules_dir
    return (sorted(p for p in directory.iterdir() if p.is_file() and p.suffix == ".md")
            if directory.is_dir() else [])


def _skill_dirs(caps: Mapping) -> list:
    """Directories where a provider discovers skills: ``skills_dir`` + discovery dirs."""
    own = caps.get("skills_dir")
    dirs = [own] if isinstance(own, str) and own else []
    for extra in caps.get("skills_discovery_dirs") or []:
        if isinstance(extra, str) and extra and extra not in dirs:
            dirs.append(extra)
    return dirs


def _has_any_skill(project_root: Path, directory: str) -> bool:
    base = project_root / directory
    return base.is_dir() and any((child / "SKILL.md").is_file() for child in base.iterdir())


def _normalize_heading(line: str) -> str:
    return line.strip().lstrip("#").strip()


def _body_lines(text: str) -> list:
    """Non-empty, stripped body lines of a rule (frontmatter stripped)."""
    body = _FRONTMATTER_RE.sub("", text, count=1)
    return [ln.strip() for ln in body.splitlines() if ln.strip()]


def _first_heading(text: str) -> str:
    """First markdown heading line of a rule body (frontmatter stripped), else first line."""
    lines = _body_lines(text)
    return next((ln for ln in lines if ln.startswith("#")), lines[0] if lines else "")


def _body_probe(text: str) -> str:
    """Second non-empty body line (frontmatter stripped); ``""`` for one-line rules."""
    lines = _body_lines(text)
    return lines[1] if len(lines) > 1 else ""


def _pointer_artifacts(project_root: Path, caps: Mapping) -> list:
    """Generated artifacts that may carry skill pointers: entry file + rule files."""
    context_file = caps.get("context_file")
    artifacts = [project_root / context_file] if context_file else []
    artifacts.extend(_rule_files(project_root, caps))
    return [p for p in artifacts if p.is_file()]


def _lazy_table_skills(text: str) -> list:
    """Skill names listed in lazy-skill tables (``| Skill | Wann |``) of *text*."""
    skills: list = []
    in_table = False
    for line in text.splitlines():
        if _TABLE_HEADER_RE.match(line):
            in_table = True
            continue
        if not in_table or _TABLE_SEPARATOR_RE.match(line):
            continue
        row = _TABLE_ROW_RE.match(line)
        if row:
            skills.append(row.group(1))
        else:
            in_table = False
    return skills


# ---------------------------------------------------------------------------
# context.dangling-pointer
# ---------------------------------------------------------------------------

def check_dangling_pointer(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context.dangling-pointer``: a skill named in a generated artifact does not exist (ERROR since Task 1.24).

    Two pointer kinds, both resolved against the provider's skill directories
    (``skills_dir`` + ``skills_discovery_dirs``):

    * every skill listed in a lazy-skill table (``| Skill | Wann |``) must have
      ``<dir>/<skill>/SKILL.md`` in one of them;
    * the "Übrige Regeln (Lazy-Load)" pointer promises rule skills; a provider
      whose skill directories hold no ``SKILL.md`` at all breaks that promise.
    """
    root = Path(project_root)
    findings = []
    for provider in active_providers:
        caps = capabilities.get(provider) or {}
        skill_dirs = _skill_dirs(caps)
        where = ", ".join(skill_dirs) if skill_dirs else "(no skills directory declared)"
        seen: set = set()
        lazy_pointer_file = None
        for artifact in _pointer_artifacts(root, caps):
            text = _read_text(artifact)
            if text is None:
                continue
            rel = _rel(artifact, root)
            if _LAZY_POINTER_MARKER in text and lazy_pointer_file is None:
                lazy_pointer_file = rel
            for skill in _lazy_table_skills(text):
                if skill in seen:
                    continue
                seen.add(skill)
                if any((root / d / skill / "SKILL.md").is_file() for d in skill_dirs):
                    continue
                findings.append(_warn(
                    "context.dangling-pointer", rel,
                    f"{provider}: lazy table names skill '{skill}' but <skill>/SKILL.md "
                    f"does not exist in {where}",
                    "generate the skill for this provider or drop the table row"))
        if lazy_pointer_file and not any(_has_any_skill(root, d) for d in skill_dirs):
            findings.append(_warn(
                "context.dangling-pointer", lazy_pointer_file,
                f"{provider}: lazy-load pointer promises rule skills but no SKILL.md exists in {where}",
                "write the lazy rules as skills for this provider or embed them"))
    return findings


# ---------------------------------------------------------------------------
# context.rule-unreachable
# ---------------------------------------------------------------------------

def _shared_headings(headings: Mapping[str, str]) -> set[str]:
    """Headings owned by more than one rule (computed once per provider).

    Precomputed instead of recounting ``headings.values()`` for every rule in
    the loop below -- that recount made the check O(rules²) (#1593).
    """
    counts = Counter(headings.values())
    return {heading for heading, count in counts.items() if count > 1}


def check_rule_unreachable(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context.rule-unreachable``: reachability invariant (spec 4.3) violated (ERROR since Task 1.24 follow-up; AC-12).

    A generated rule file is reachable for a provider when one of these holds:

    * ``rules_read_channels`` contains ``native-rules-dir`` or ``path-scoped``
      (the rules directory itself is read);
    * its heading line is embedded in the provider's entry file (the entry
      file is always loaded);
    * ``rules_read_channels`` contains ``skills`` and
      ``<skill dir>/<rule-stem>/SKILL.md`` exists.
    """
    root = Path(project_root)
    findings = []
    for provider in active_providers:
        caps = capabilities.get(provider) or {}
        channels = caps.get("rules_read_channels") or []
        if any(c in channels for c in _FILE_CHANNELS):
            continue
        context_file = caps.get("context_file")
        entry_text = (_read_text(root / context_file) or "") if context_file else ""
        entry_lines = {_normalize_heading(line) for line in entry_text.splitlines() if line.strip()}
        skill_dirs = _skill_dirs(caps) if CHANNEL_SKILLS in channels else []
        texts = {rule: _read_text(rule) for rule in _rule_files(root, caps)}
        headings = {rule: _normalize_heading(_first_heading(t)) for rule, t in texts.items() if t is not None}
        shared_headings = _shared_headings(headings)
        for rule, text in texts.items():
            if text is None:
                continue
            heading = headings[rule]
            if heading and heading in entry_lines:
                # Rules sharing a heading must not mask each other: only then also
                # require the second body line (embedded text may be re-substituted,
                # so unique headings are trusted on their own).
                shared = heading in shared_headings
                if not shared or _body_probe(text) in entry_text:
                    continue
            if any((root / d / rule.stem / "SKILL.md").is_file() for d in skill_dirs):
                continue
            findings.append(_warn(
                "context.rule-unreachable", _rel(rule, root),
                f"{provider}: rule '{rule.stem}' is neither embedded in "
                f"{context_file or 'an entry file'} nor reachable through a read channel "
                f"(rules_read_channels={list(channels)})",
                "embed the rule, route it to a skill the provider discovers, or drop it"))
    return findings


# ---------------------------------------------------------------------------
# context.unread-channel
# ---------------------------------------------------------------------------

def _non_empty_dir(directory: Path) -> bool:
    return directory.is_dir() and any(True for _ in directory.iterdir())


def check_unread_channel(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context.unread-channel``: a generated directory the provider never reads (WARN).

    * ``rules_dir`` with files while ``rules_read_channels`` has neither
      ``native-rules-dir`` nor ``path-scoped``;
    * a non-empty ``skills_dir`` that is not in ``skills_discovery_dirs``.

    Paths matching a glob of ``config/context-anchors.yaml: intentional_unread``
    are exempt.
    """
    root = Path(project_root)
    exempt = _intentional_unread()
    findings = []

    for provider in active_providers:
        caps = capabilities.get(provider) or {}
        channels = caps.get("rules_read_channels") or []
        rules_dir = caps.get("rules_dir")
        if (caps.get("has_rules") and rules_dir and not any(c in channels for c in _FILE_CHANNELS)
                and _rule_files(root, caps)
                and not any(fnmatch.fnmatch(str(rules_dir), p) for p in exempt)):
            findings.append(_warn(
                "context.unread-channel", str(rules_dir),
                f"{provider}: '{rules_dir}' is generated but not read "
                f"(rules_read_channels={list(channels)})",
                "stop generating the directory or add it to intentional_unread with a reason"))
        skills_dir = caps.get("skills_dir")
        discovery = caps.get("skills_discovery_dirs") or []
        if (isinstance(skills_dir, str) and skills_dir and skills_dir not in discovery
                and _non_empty_dir(root / skills_dir)
                and not any(fnmatch.fnmatch(skills_dir, p) for p in exempt)):
            findings.append(_warn(
                "context.unread-channel", skills_dir,
                f"{provider}: '{skills_dir}' is generated but not in skills_discovery_dirs {list(discovery)}",
                "fix skills_discovery_dirs or stop generating the directory"))
    return findings


# ---------------------------------------------------------------------------
# context-profile.marker-in-rule
# ---------------------------------------------------------------------------

def check_marker_in_rule(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context-profile.marker-in-rule``: a render marker in a rule file (IC-03; ERROR since 2a.4).

    Scans rule sources (``<project_root>/rules/**/*.md``) and the generated
    rule directories of the active providers. Native rules must stay
    byte-identical across context profiles, so neither ``CONTEXT_PROFILE_COMPACT``
    nor ``ROSTER_IN_HARNESS`` is allowed there (``RULE_FORBIDDEN_MARKERS``).
    """
    root = Path(project_root)
    candidates: set[Path] = set()
    source_dir = root / "rules"
    if source_dir.is_dir():
        for path in sorted(source_dir.rglob("*.md")):
            candidates.add(path)
    for provider in active_providers:
        for path in _rule_files(root, capabilities.get(provider) or {}):
            candidates.add(path)
    findings = []
    for path in sorted(candidates):
        text = _read_text(path)
        if text is None:
            continue
        marker = next((m for m in RULE_FORBIDDEN_MARKERS if m in text), None)
        if marker is not None:
            findings.append(_warn(
                "context-profile.marker-in-rule", _rel(path, root),
                f"rule file contains the render marker {marker} "
                "(native rules must be identical in every context profile)",
                "move profile-conditional content out of rules (IC-03)"))
    return findings


# ---------------------------------------------------------------------------
# context.declared-surface-empty / context.legacy-artifact-present (IC-33)
# ---------------------------------------------------------------------------

# surface -> target key (dotted path into the merged provider mapping). Single
# source for the doctor predicate ``surface_has_target``; surfaces without an
# entry (agents, rules, context_file, workspace_agents_autoload) never produce
# a declared-surface-empty finding.
_SURFACE_TARGET_KEYS = {
    "skills": "skills_dir",
    "commands": "commands_dir",
    "mcp": "mcp-config.committed-file",
    "settings": "settings_file",
}


def surface_target_key(surface: str) -> Optional[str]:
    """Return the ai-providers target key of a surface, ``None`` if it has none."""
    return _SURFACE_TARGET_KEYS.get(surface)


def _target_path(caps: Mapping, key: str) -> Optional[str]:
    """Resolve a dotted target key in *caps*; ``None`` unless it is a non-empty string."""
    node = caps
    for part in key.split("."):
        node = node.get(part) if isinstance(node, Mapping) else None
    return node if isinstance(node, str) and node else None


def _surface_has_artifact(project_root: Path, surface: str, rel: str) -> bool:
    if surface == "skills":
        return _has_any_skill(project_root, rel)
    if surface == "commands":
        return _non_empty_dir(project_root / rel)
    return (project_root / rel).is_file()


def _intentional_empty() -> set:
    """Surfaces of ``intentional_empty`` ``{provider_capability, reason}``; a reason is mandatory."""
    surfaces = set()
    for entry in _load_anchor_list("intentional_empty"):
        if not isinstance(entry, dict):
            continue
        surface, reason = entry.get("provider_capability"), entry.get("reason")
        if isinstance(surface, str) and surface and isinstance(reason, str) and reason.strip():
            surfaces.add(surface)
    return surfaces


def check_declared_surface_empty(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context.declared-surface-empty``: declared surface without generated artifact (WARN; spec: ERROR from Phase 1).

    A provider declares a surface when its mapping carries the surface's target
    key (``skills_dir``, ``commands_dir``, ``mcp-config.committed-file``,
    ``settings_file``). Skills count as generated when ``<dir>/*/SKILL.md``
    exists, commands when the directory is non-empty, mcp/settings when the
    file exists.

    Only surfaces whose content is expected are reported (``content_expected``):
    an empty skills directory without lazy-rule/skill demand and an MCP config
    without active servers are empty by design, not defects.
    ``config/context-anchors.yaml: intentional_empty`` remains an additional
    exemption (``provider_capability: <surface>``, ``reason`` mandatory).
    """
    root = Path(project_root)
    exempt = _intentional_empty()
    findings = []
    for provider in active_providers:
        caps = capabilities.get(provider) or {}
        for surface, key in _SURFACE_TARGET_KEYS.items():
            rel = _target_path(caps, key)
            if (rel is None or surface in exempt
                    or not content_expected(root, provider, caps, surface)
                    or _surface_has_artifact(root, surface, rel)):
                continue
            findings.append(_warn(
                "context.declared-surface-empty", rel,
                f"{provider}: surface '{surface}' is declared ({key}: {rel}) but nothing is generated there",
                "generate the surface, drop it from the provider capabilities or add it to "
                "intentional_empty with a reason"))
    return findings


def check_legacy_artifact_present(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context.legacy-artifact-present``: a path of ``legacy_artifacts`` exists in the project (WARN).

    Inert leftovers of earlier generator versions (e.g. #853); never deleted automatically.
    """
    root = Path(project_root)
    findings = []
    for provider in active_providers:
        for rel in (capabilities.get(provider) or {}).get("legacy_artifacts") or []:
            if isinstance(rel, str) and rel and (root / rel).exists():
                findings.append(_warn(
                    "context.legacy-artifact-present", rel,
                    f"{provider}: legacy artifact '{rel}' is still present and is no longer read",
                    "delete the file (it is not removed automatically)"))
    return findings


# ---------------------------------------------------------------------------
# context.agent-description-budget (#1244 Pkt 2) -- advisory, no cap
# ---------------------------------------------------------------------------

def check_agent_description_budget(
    project_root: Path,
    active_providers: Sequence[str],
    capabilities: Mapping[str, Mapping],
    active_set,
) -> list:
    """``context.agent-description-budget``: report the always-on description index (WARN).

    Agent descriptions are injected into every session; role bodies are lazy.
    The check reports each provider's description total and its largest
    offenders, so the roster stays a visible lever (#1244). By decision (user
    scope 2026-12-09) it is advisory: no hard cap, never an ERROR, never fails
    a sync.

    Measured 2026-12-13 in this repo (58 rendered roles per provider, parsed
    description scalars): 5,260 B total (was 7,895 B on 2026-12-10, #1546;
    5,288 B before the #1546 review fixes); largest offenders are at or near
    the 100 B cap: api-specialist, devops-engineer, knowledge-querier (100 B
    each), accessibility-specialist and dependency-auditor 99 B each.
    """
    from ..agent_report import description_budget, measure_description_index

    root = Path(project_root)
    findings = []
    for provider in active_providers:
        caps = capabilities.get(provider) or {}
        agents_dir = caps.get("agents_dir")
        if not agents_dir:
            continue
        index = measure_description_index(
            root / agents_dir, caps.get("agent_ext") or ".md")
        if not index:
            continue
        budget = description_budget(index)
        offenders = ", ".join(f"{role} {size} B" for role, size in budget["top"])
        findings.append(_warn(
            "context.agent-description-budget", str(agents_dir),
            f"{provider}: {budget['roles']} agent descriptions total {budget['bytes']} B; "
            f"largest: {offenders}",
            "shorten long descriptions -- they are always-on, the role body is lazy"))
    return findings
