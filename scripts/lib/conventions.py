"""Conventions layer: naming/versioning convention presets rendered into blocks.

Generic foundation (preset resolution + role-gating) plus per-domain renderers
that turn structured preset data into the exact markdown used in the release/git
agent templates. Mirrors the rules.py preset+override pattern (resolve_rules).

The rendered output of the 'default' preset is pinned in
tests/test_conventions_migration_invariant.py; change both deliberately.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

from .io import _deep_merge, _load_yaml_or_json
from .log import SyncLog
from .platform import PLATFORM_CONFIGS_DIR, resolve_platform_defaults, resolve_preset_name

CONVENTIONS_PRESETS_CONFIG_YAML = "config/conventions-presets.yaml"

#: Domains the renderer consumes (and therefore role-gates). Other domains in
#: the free-form `conventions` block (e.g. `ci.workflow_naming`, issue #1562)
#: are read by their own consumers and need no `applies_to_roles`.
RENDERED_CONVENTIONS_DOMAINS = ("release", "issues")

# Valid changelog.format / changelog.cutoff_method values — enforced by
# resolve_conventions() (Finding 2, PR #742 review) so a typo in project.yaml's
# `conventions:` override or a hand-edited preset fails loudly instead of
# silently falling back to the default. Also the single source of truth for
# the admin-ui.html <select> options and for the renderer defaults below.
CHANGELOG_FORMATS = ("keep-a-changelog", "angular")
CHANGELOG_CUTOFF_METHODS = ("exact-timestamp", "calendar-day")

#: The one version heading used by every changelog format.
_CHANGELOG_HEADING = "## [x.y.z] - YYYY-MM-DD"

#: entry_prefix used when no layer sets one and REQ traceability is active.
_REQ_ENTRY_PREFIX = "REQ-xxx: "

# Per keep-a-changelog section: the example bullet. Unknown sections fall back
# to a generic placeholder.
_KEEP_A_CHANGELOG_EXAMPLES = {
    "Added": "[feature description]",
    "Fixed": "[bugfix description]",
    "Changed": "[change]",
    "Deprecated": "[what will be removed, and its replacement]",
    "Removed": "[what was removed]",
    "Security": "[vulnerability fix]",
}


def load_conventions_presets(agent_meta_root: Path) -> dict:
    """Load config/conventions-presets.yaml. Same loader pattern as resolve_rules()."""
    data, _ = _load_yaml_or_json(agent_meta_root / CONVENTIONS_PRESETS_CONFIG_YAML)
    if not data:
        return {}
    presets = data.get("presets")
    if not isinstance(presets, dict):
        return {}
    return {
        k: v for k, v in presets.items()
        if isinstance(k, str) and not k.startswith("_")
    }


def resolve_conventions(config: dict, agent_meta_root: Path,
                        log: SyncLog | None = None) -> dict:
    """Resolve effective conventions from preset + project overrides.

    Precedence (highest to lowest):
      1. config["conventions"][domain][field]  — project override
      2. conventions-preset[domain][field]     — preset default, itself
         resolved as: project.yaml explicit `conventions-preset` >
         platforms: cascade default > 'default'
      3. 'default' preset

    Deep-merges the project 'conventions' block over the selected preset,
    per-domain and per-field (same merge semantics as resolve_rules()).

    v1 constraint: for each domain, 'applies_to_roles' must resolve to a list of
    length exactly 1. Raises ValueError (naming the offending domain) if a preset
    or override declares more than one role for a domain — the caller catches
    this, surfaces it via log.warning, and continues with conventions skipped.
    """
    presets = load_conventions_presets(agent_meta_root)
    platforms = config.get("platforms", [])
    platform_defaults = resolve_platform_defaults(
        platforms, agent_meta_root / PLATFORM_CONFIGS_DIR,
    )
    # Shared precedence with dod.py::resolve_dod_preset_name (explicit >
    # platform cascade > fallback); honors an explicit `conventions-preset: ""`
    # opt-out instead of the old `or` chain swallowing it.
    preset_name = resolve_preset_name(
        "conventions-preset", config, platform_defaults, "default",
    )

    if preset_name not in presets and preset_name != "default":
        message = (
            f"Unknown conventions-preset '{preset_name}' — falling back to 'default'"
        )
        if log is not None:
            log.warning(message)
        else:
            print(f"  !  {message}", file=sys.stderr)
        preset_name = "default"

    resolved = copy.deepcopy(presets.get(preset_name, {}))
    project_overrides = config.get("conventions", {}) or {}
    _deep_merge(resolved, copy.deepcopy(project_overrides))

    for domain, spec in resolved.items():
        if not isinstance(spec, dict):
            continue
        if domain not in RENDERED_CONVENTIONS_DOMAINS:
            continue
        declared_roles = spec.get("applies_to_roles", [])
        if len(declared_roles) != 1:
            raise ValueError(
                f"conventions domain '{domain}': applies_to_roles must declare "
                f"exactly one role in v1, got {declared_roles!r}"
            )
        if domain == "release":
            changelog = spec.get("changelog", {})
            changelog = changelog if isinstance(changelog, dict) else {}
            fmt = changelog.get("format", CHANGELOG_FORMATS[0])
            if fmt not in CHANGELOG_FORMATS:
                raise ValueError(
                    f"conventions domain '{domain}': changelog.format must be one "
                    f"of {CHANGELOG_FORMATS}, got {fmt!r}"
                )
            cutoff_method = changelog.get("cutoff_method", CHANGELOG_CUTOFF_METHODS[0])
            if cutoff_method not in CHANGELOG_CUTOFF_METHODS:
                raise ValueError(
                    f"conventions domain '{domain}': changelog.cutoff_method must be "
                    f"one of {CHANGELOG_CUTOFF_METHODS}, got {cutoff_method!r}"
                )

    return resolved


def render_convention_block(
    domain: str, spec: dict, active_roles: set | None, log: SyncLog,
    req_traceability: bool = False,
) -> dict | None:
    """Generic layer: role-gate a domain against active_roles, then dispatch.

    Role-gate uses spec['applies_to_roles'][0] (v1: exactly one role, enforced by
    resolve_conventions). active_roles None = all roles active (delegation_table
    pattern). If the role is not active, log.skip and return None — no variable is
    computed at all (not even an empty string), per Konzept Abschnitt C: the
    role's template is not generated when the role is inactive, so its placeholder
    is irrelevant.

    Otherwise dispatch to the domain-specific renderer(s) and return a dict of
    {variable_name: markdown}. The 'release' domain produces four variables
    (versioning table, changelog code block, custom checklist rows, release-
    cutoff recipe) from separate renderers; the concept declares this dict
    return (Abschnitt 4B signature).

    req_traceability: effective DoD flag; decides the changelog entry prefix
    when no layer sets `changelog.entry_prefix`.
    """
    declared_roles = spec.get("applies_to_roles", [])
    role = declared_roles[0] if declared_roles else None

    if active_roles is not None and role not in active_roles:
        log.skip(
            f"conventions.{domain}",
            f"Rolle '{role}' nicht in project.yaml roles: — Konvention "
            f"'{domain}' wird nicht injiziert (kein Platzhalter berechnet)",
        )
        return None

    if domain == "release":
        return {
            "RELEASE_VERSIONING_BLOCK": _render_release_versioning(spec),
            "RELEASE_CHANGELOG_BLOCK": _render_release_changelog(spec, req_traceability),
            "RELEASE_CUSTOM_CHECKLIST_BLOCK": _render_release_custom_checklist(spec),
            "RELEASE_CUTOFF_BLOCK": _render_release_cutoff(spec),
        }
    if domain == "issues":
        return {"GIT_ISSUE_NAMING_BLOCK": _render_git_issue_naming(spec)}

    return None


def _bump_label(bump: str) -> str:
    """Uppercase a bump kind for the versioning table's Bump column.

    Generic .upper() so new bump kinds (e.g. calver's 'month') render as MONTH
    without a hardcoded map. 'suffix' is the single documented exception: today's
    release.md renders the pre-release bump as title-case 'Suffix', not 'SUFFIX'
    — preserved to keep the default preset byte-identical.
    """
    if bump == "suffix":
        return "Suffix"
    return bump.upper()


def _format_bump_example(bump: str, example: str) -> str:
    """Format a bump rule's Example cell.

    Suffix examples list pre-release identifiers; today's release.md wraps each
    dash-bearing token in backticks (`-alpha.x` / `-beta.x`). Only applied to
    suffix bumps so ordinary examples that merely contain '-' stay plain.
    """
    if bump == "suffix":
        parts = [f"`{p}`" if "-" in p else p for p in example.split(" / ")]
        return " / ".join(parts)
    return example


def _render_release_versioning(spec: dict) -> str:
    """Render spec['versioning'] into the bump table plus the scheme rule."""
    versioning = spec.get("versioning", {})
    lines = ["| Change | Bump | Example |", "|--------|------|---------|"]
    for rule in versioning.get("bump_rules", []):
        bump = rule.get("bump", "")
        lines.append(
            f"| {rule.get('trigger', '')} | {_bump_label(bump)} | "
            f"{_format_bump_example(bump, rule.get('example', ''))} |"
        )
    return "\n".join([*lines, "", _version_scheme_rule(versioning)])


def _version_scheme_rule(versioning: dict) -> str:
    """Mandatory rule for the configured scheme; SemVer text only for semver."""
    scheme = versioning.get("scheme", "semver")
    if scheme == "semver":
        return (
            "**SemVer (mandatory):** `MAJOR` = backward-incompatible, `MINOR` = new "
            "backward-compatible feature, `PATCH` = backward-compatible fix; `0.y.z` = "
            "unstable, anything may change. Mark an API `Deprecated` in a MINOR release; "
            "remove it only in the next MAJOR. Build metadata (`+metadata`) never affects "
            "precedence."
        )
    return (
        f"**Scheme `{scheme}` (mandatory):** versions follow "
        f"`{versioning.get('tag_format', '')}`. They carry no SemVer compatibility "
        "promise: mark every breaking change and removal explicitly in the CHANGELOG."
    )


def _render_release_custom_checklist(spec: dict) -> str:
    """Render spec['custom_checklist'] into extra rows for release.md's checklist.

    Each entry is a {task, verification} pair, appended as additional
    '| <task> | <verification> |' rows in the same format as the hardcoded
    '## 1. Pre-release checklist' table. Returns "" (empty string, no header,
    no dangling table) when the list is empty or absent — this keeps the
    generated release.md byte-identical for projects without a custom_checklist
    (migration invariant, see tests/test_conventions_migration_invariant.py).
    Entries missing a 'verification' render an empty second cell.
    """
    entries = spec.get("custom_checklist", []) or []
    rows = [
        f"| {e.get('task', '')} | {e.get('verification', '')} |"
        for e in entries
        if isinstance(e, dict) and e.get("task")
    ]
    return "\n".join(rows)


def _as_mapping(value) -> dict:
    """Normalize an optional preset field to a mapping (``null``/scalar -> ``{}``)."""
    return value if isinstance(value, dict) else {}


def _render_release_changelog(spec: dict, req_traceability: bool = False) -> str:
    """Render spec['changelog'] into a markdown code block.

    keep-a-changelog: one '### <Section>' per section with an example bullet.
    entry_prefix: a string from any layer (preset or project) is used verbatim;
    unset/null derives it from REQ traceability. 'Removed' never carries it.
    angular renders a compact Angular-style example.
    """
    changelog = _as_mapping(spec.get("changelog"))
    fmt = changelog.get("format", CHANGELOG_FORMATS[0])
    sections = changelog.get("sections", [])

    if fmt == "angular":
        return _render_changelog_angular(sections)
    entry_prefix = changelog.get("entry_prefix")
    if entry_prefix is None:
        entry_prefix = _REQ_ENTRY_PREFIX if req_traceability else ""
    return _render_changelog_keep_a_changelog(sections, entry_prefix)


def _render_release_cutoff(spec: dict) -> str:
    """Render the 'since last release' PR/commit cutoff recipe (issue #726).

    spec['changelog']['cutoff_method'] selects the boundary method:
      - exact-timestamp (default): tag-push timestamp as strict lower bound,
        the only method immune to duplicate changelog entries when multiple
        releases happen on the same calendar day.
      - calendar-day (deprecated): kept as an explicit opt-out for projects
        that already reviewed and accept the duplicate-entry risk; renders a
        loud warning instead of silently doing the wrong thing.
    """
    cutoff_method = _as_mapping(spec.get("changelog")).get(
        "cutoff_method", CHANGELOG_CUTOFF_METHODS[0]
    )
    if cutoff_method == "calendar-day":
        return (
            "> ⚠️ **`cutoff_method: calendar-day`** (deprecated) — filtert PRs/Commits "
            "per Kalendertag. Bei mehreren Releases am selben Tag entstehen doppelte "
            "CHANGELOG-Einträge (siehe Issue #726). Empfehlung: auf `exact-timestamp` "
            "umstellen.\n"
            "```bash\n"
            "gh pr list --base main --search \"merged:>=YYYY-MM-DD\" "
            "--json number,title,mergedAt\n"
            "```"
        )
    return (
        "Exakter Timestamp des letzten Release-Tags als Untergrenze — Kalendertag-Filter "
        "(`merged:>=YYYY-MM-DD`) vermeiden, sonst entstehen doppelte Einträge bei mehreren "
        "Releases am selben Tag (Issue #726).\n"
        "```bash\n"
        "# Exakten Timestamp des letzten Release-Tags ermitteln\n"
        "git log --format=\"%ai\" -1 <last-tag>\n\n"
        "# Nur PRs, die STRIKT NACH diesem Zeitpunkt gemerged wurden\n"
        "gh pr list --base main --search \"merged:>YYYY-MM-DDTHH:MM:SSZ\" "
        "--json number,title,mergedAt\n"
        "```"
    )


def _render_changelog_keep_a_changelog(sections: list, entry_prefix: str) -> str:
    lines = ["```markdown", _CHANGELOG_HEADING, ""]
    for i, section in enumerate(sections):
        lines.append(f"### {section}")
        # 'Removed' never carries the entry prefix, even when one is set.
        prefix = "" if section == "Removed" else entry_prefix
        example = _KEEP_A_CHANGELOG_EXAMPLES.get(section, "[...]")
        lines.append(f"- {prefix}{example}")
        if i < len(sections) - 1:
            lines.append("")
    lines.append("```")
    return "\n".join(lines)


def _render_changelog_angular(sections: list) -> str:
    lines = ["```markdown", _CHANGELOG_HEADING, ""]
    for i, section in enumerate(sections):
        lines.append(f"### {section}")
        lines.append("- <scope>: <description> (<commit-hash>)")
        if i < len(sections) - 1:
            lines.append("")
    lines.append("```")
    return "\n".join(lines)


#: Neutral labels line (#1201, IC-1201-1). The framework never emits a
#: ``<axis>: <value>`` label literal: real label names come from the
#: platform-projected taxonomy (``ISSUE_TAXONOMY_TABLE`` / ``project_label``).
#: Single source for the neutral line (the legacy constant was removed in #1211).
_NEUTRAL_GIT_LABEL_LINE = (
    "**Labels:** exactly one label per issue type from the project's label "
    "taxonomy."
)


def _render_git_issue_naming(spec: dict) -> str:
    """Render issue-naming fields into the git.md GIT_ISSUE_NAMING_BLOCK.

    Format per Konzept Abschnitt 5. title_format/labels.namespace use {field}
    templating in the preset; rendered here as <field> angle-bracket placeholders.
    A namespace that still carries ``": "`` is a legacy project override: it is
    ignored and the neutral labels line is emitted instead (#1201, IC-1201-1/-4).
    ``labels: null`` renders the neutral line as well (no ``AttributeError``).
    """
    title = spec.get("title_format", "").replace("{", "<").replace("}", ">")
    types = ", ".join(f"`{t}`" for t in spec.get("types", []))
    labels = spec.get("labels")
    raw = (labels.get("namespace") if isinstance(labels, dict) else "") or ""
    namespace = raw.replace("{", "<").replace("}", ">")
    labels_line = (
        f"**Labels:** `{namespace}` (Namespace-Label je Issue-Type)."
        if namespace and ": " not in namespace
        else _NEUTRAL_GIT_LABEL_LINE
    )
    keywords = ", ".join(f"`{kw} #123`" for kw in spec.get("closing_keywords", []))
    return (
        f"**Issue-Titel-Format:** `{title}` — Types: {types} "
        f"(identisch zum Commit-Type-Vokabular, siehe `commit-conventions.md`).\n"
        f"{labels_line}\n"
        f"**Closing-Keywords:** {keywords} im PR/Commit."
    )
