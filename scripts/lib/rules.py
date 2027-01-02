"""Rules layer: collect, sync, speech-mode, create."""
from __future__ import annotations

import hashlib
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .errors import SyncError
from .family import (
    FamilyError,
    apply_family_provenance,
    qualify_rule_name,
    resolve_family_sources,
)
from .frontmatter import _split_frontmatter
from .io import (
    _load_yaml_or_json,
    record_pending,
    safe_path,
    write_atomic,
    write_checked,
)
from .log import SyncLog
from .providers import provider_has_capability
from .registry_query import (
    build_mcp_guardrails_list,
    load_external_tools_registry,
    load_mcp_registry,
    resolve_active_external_tools,
    resolve_active_mcp_servers,
)
from .rule_index import (
    MANAGED_INDEX_FILENAME,
    cleanup_stale_managed_files,
    read_managed_index,
    write_managed_index,
)
from .skill_channel import (
    cleanup_stale_skill_channel_rules,
    provider_supports_skill_channel,
    resolve_skill_description,
    skill_discovery_fields,
    write_skill_channel_managed_index,
    write_skill_channel_rule,
    write_skill_channel_text,
)
from .skill_channel import yaml_quote as _yaml_quote
from .subagent_permissions import resolve_subagent_permission_provider_vars
from .variables import (
    _orch_mode_flags,
    _resolve_orch_mode,
    _topology_flags,
    repo_containment_variables,
    strip_inactive_conditional_blocks,
    substitute,
)

RULES_DIR = "rules"
CLAUDE_RULES_DIR = ".claude/rules"
# Project-owned rule layer (3-project): the ONE path constant (#1349, F-16).
# gitignore.py imports it -- never duplicate the string.
PROJECT_RULES_DIR = ".claude/3-project/rules"
SPEECH_RULE_FILENAME = "speech-mode.md"
SPEECH_DIR = "speech"

_logger = logging.getLogger(__name__)

#: ``(rule name, project root)`` pairs whose BOM strip was already warned about
#: in this process (m5): resolution runs once per provider/channel, the
#: warning only once.
_BOM_WARNED: set[tuple[str, str]] = set()

RULES_PRESETS_CONFIG_YAML = "config/rules-presets.yaml"

#: Opt-in capability (config/provider-capabilities.yaml): emit ``paths:``
#: frontmatter into native rule files (issue #1532). Default off -- an
#: un-opted provider keeps the pre-#1532 rule file byte-identical.
RULE_PATHS_CAPABILITY = "rule-paths-frontmatter"


def load_rules_presets(agent_meta_root: Path) -> dict:
    """Load config/rules-presets.yaml."""
    data, _ = _load_yaml_or_json(agent_meta_root / RULES_PRESETS_CONFIG_YAML)
    if not data:
        return {}
    presets = data.get("presets", {})
    return {k: v for k, v in presets.items() if not k.startswith("_")}


def load_rule_gates(agent_meta_root: Path) -> dict:
    """Load the preset-independent top-level `rule-gates` section."""
    data, _ = _load_yaml_or_json(agent_meta_root / RULES_PRESETS_CONFIG_YAML)
    if not data:
        return {}
    gates = data.get("rule-gates", {})
    return {k: v for k, v in gates.items() if not k.startswith("_")}


def _rule_gate_satisfied(requires: str, config: dict | None,
                         agent_meta_root: Path) -> bool:
    """Fail-closed evaluation of one rule-gate requirement.

    Unknown requirements never activate a rule; config=None never does."""
    if config is None:
        return False
    if requires == "spec-plan-workflow.enabled":
        from .dod import resolve_spec_plan_bundle
        return resolve_spec_plan_bundle(config, agent_meta_root)["rules-channel"]
    if requires == "dod.root-cause-required":
        from .dod import resolve_dod
        return bool(
            resolve_dod(config, agent_meta_root).get("root-cause-required", False)
        )
    if requires == "pr-templates.enabled":
        # Issue #957 (IC-07, AC-01): the rule is active only when the PR
        # template family is switched on *and* its effective mode is not
        # "off". The block is opt-in (schema default enabled: false, mode:
        # off), so the default matrix stays byte-identical. Must stay
        # decoupled from issue-conventions.enabled.
        from .issue_conventions import ISSUE_TEMPLATE_MODES

        pr_block = config.get("pr-templates")
        if not isinstance(pr_block, dict) or pr_block.get("enabled") is not True:
            return False
        mode = pr_block.get("mode", "off")
        return (
            isinstance(mode, str)
            and mode in ISSUE_TEMPLATE_MODES
            and mode != "off"
        )
    return False


def resolve_rules(config: dict, agent_meta_root: Path) -> dict:
    """Resolve effective rule options from preset + project overrides.

    Returns dict of rule_stem -> options, e.g.:
      {"lifecycle-tasks": {"alwaysApply": False, "gemini": "skip"}}

    Precedence (highest to lowest):
      1. config["rules"][rule]        — project override
      2. rules-preset[rule]           — preset default
      3. {}                           — no options (always load, all providers)
    """
    presets = load_rules_presets(agent_meta_root)
    preset_name = config.get("rules-preset", "default") or "default"

    if preset_name not in presets and preset_name != "default":
        print(f"  !  Unknown rules-preset '{preset_name}' — falling back to 'default'",
              file=sys.stderr)
        preset_name = "default"

    preset_values = presets.get(preset_name, {})

    project_overrides = config.get("rules") or {}
    if not isinstance(project_overrides, dict):
        # A malformed `rules:` block is ignored: the preset stays in charge
        # instead of the whole sync dying with an opaque AttributeError.
        project_overrides = {}

    # Merge: collect all known rule names from both preset and overrides
    all_rules = set(preset_values.keys()) | set(project_overrides.keys())

    resolved = {}
    for rule in all_rules:
        # Project override wins over preset
        if rule in project_overrides:
            resolved[rule] = dict(project_overrides[rule] or {})
        elif rule in preset_values:
            resolved[rule] = dict(preset_values[rule] or {})

    return resolved


def load_rule_paths(agent_meta_root: Path) -> dict:
    """Load the top-level ``rule-paths`` section of config/rules-presets.yaml.

    Maps a rule stem to its file-bound glob list (issue #1532). Values are
    returned as declared -- :func:`resolve_rule_paths` filters them and
    :func:`rule_paths_violations` reports a malformed declaration.
    """
    data, _ = _load_yaml_or_json(agent_meta_root / RULES_PRESETS_CONFIG_YAML)
    if not data:
        return {}
    paths = data.get("rule-paths", {})
    if not isinstance(paths, dict):
        return {}
    return {
        key: value for key, value in paths.items()
        if isinstance(key, str) and not key.startswith("_")
    }


def rule_paths_enabled(caps: dict | None) -> bool:
    """Strict opt-in for ``paths:`` frontmatter (issue #1532).

    Only a real bool ``true`` enables it -- an absent key, ``null`` or a quoted
    ``"true"`` never does (same fail-safe reading as the hook event flags).
    """
    return (caps or {}).get(RULE_PATHS_CAPABILITY) is True


def _valid_rule_paths(value) -> list[str]:
    """The usable globs of one ``paths`` value (list of non-empty strings)."""
    if not isinstance(value, (list, tuple)):
        return []
    return [p for p in value if isinstance(p, str) and p.strip()]


def resolve_rule_paths(agent_meta_root: Path, config: dict) -> dict[str, list[str]]:
    """Effective ``rule stem -> globs`` map (issue #1532).

    Precedence: project override ``config['rules'][<stem>]['paths']`` >
    ``rule-paths`` section of config/rules-presets.yaml. An entry that is not
    a list of non-empty strings is ignored here (never guessed) --
    :func:`rule_paths_violations` reports it instead.
    """
    merged = dict(load_rule_paths(agent_meta_root))
    overrides = config.get("rules") or {}
    if isinstance(overrides, dict):
        for stem, opts in overrides.items():
            if isinstance(opts, dict) and "paths" in opts:
                merged[stem] = opts["paths"]
    resolved: dict[str, list[str]] = {}
    for stem, value in merged.items():
        globs = _valid_rule_paths(value)
        if globs:
            resolved[stem] = globs
    return resolved


def rule_paths_violations(agent_meta_root: Path, config: dict) -> list[str]:
    """Hard-error messages for ``rule-paths`` declarations (empty = valid).

    Structural validation of the ``rule-paths`` section and the per-rule
    ``paths`` option (issue #1532): a malformed entry would silently emit no
    ``paths:`` frontmatter, so it is reported instead. Unknown stems are not
    an error here -- a rule gated out of the active matrix is still a valid
    declaration target.
    """
    errors: list[str] = []
    data, _ = _load_yaml_or_json(agent_meta_root / RULES_PRESETS_CONFIG_YAML)
    section = (data or {}).get("rule-paths")
    if section is not None and not isinstance(section, dict):
        errors.append(
            "rules-presets.yaml: 'rule-paths' must be a mapping of rule stem "
            "to a glob list"
        )
        section = None
    declared: dict = dict(section or {})
    overrides = config.get("rules") or {}
    if isinstance(overrides, dict):
        for stem, opts in overrides.items():
            if isinstance(opts, dict) and "paths" in opts:
                declared[stem] = opts["paths"]

    for stem in sorted(declared, key=str):
        value = declared[stem]
        if not isinstance(value, list):
            errors.append(
                f"rule-paths '{stem}': expected a list of glob strings, "
                f"got {type(value).__name__}"
            )
            continue
        if not value:
            errors.append(f"rule-paths '{stem}': empty glob list")
            continue
        for index, glob in enumerate(value):
            if not isinstance(glob, str):
                errors.append(
                    f"rule-paths '{stem}'[{index}]: expected a string, "
                    f"got {type(glob).__name__}"
                )
            elif not glob.strip():
                errors.append(f"rule-paths '{stem}'[{index}]: empty glob")
            elif glob.startswith("/"):
                errors.append(
                    f"rule-paths '{stem}'[{index}]: '{glob}' is absolute -- "
                    "paths are project-relative globs"
                )
    return errors


def _build_always_apply_frontmatter(content: str, description: str = "") -> str:
    """Prepend alwaysApply: false (+ description) frontmatter to a rule file.

    Continue needs both alwaysApply: false AND a description to actually lazy-
    load a rule — alwaysApply: false alone is not sufficient for it to decide
    relevance. description is only added when non-empty and not already present.

    If the file already has frontmatter, inject the missing keys into it.
    Otherwise prepend a minimal frontmatter block.
    """
    if content.startswith("---"):
        # Already has frontmatter — inject missing keys after opening ---
        fm_block, body = _split_frontmatter(content)
        if not fm_block:
            return content
        inner = _frontmatter_inner(fm_block)  # strip surrounding '---'/'\n---' fences
        addition = ""
        if "alwaysApply" not in inner:
            addition += "\nalwaysApply: false"
        if description and "description" not in inner:
            addition += f"\ndescription: {_yaml_quote(description)}"
        if addition:
            return "---" + inner + addition + "\n---" + body
        return content
    # No frontmatter — prepend minimal block
    fm_lines = ["alwaysApply: false"]
    if description:
        fm_lines.append(f"description: {_yaml_quote(description)}")
    return "---\n" + "\n".join(fm_lines) + "\n---\n" + content

def _frontmatter_inner(fm_block: str) -> str:
    """Frontmatter body without its surrounding ``'---'`` fences."""
    return fm_block[3:-4]


def _frontmatter_declares_key(inner: str, key: str) -> bool:
    """True when the raw frontmatter body *inner* declares top-level *key*.

    Exact ``key:`` match at a line start (YAML-key-precise, F6) — the previous
    ``key not in inner`` substring test treated a value or a longer key
    (``xapplyTo``) as present and skipped a required key (IC-15 Nr. 3 / AC-14).
    """
    return re.search(rf"^{re.escape(key)}\s*:", inner, re.MULTILINE) is not None


def _build_rule_frontmatter(content: str, keys: dict[str, str]) -> str:
    """Prepend (or inject into an existing block) YAML frontmatter keys a
    provider requires for its native rule-file format.

    IC-15 Nr. 3 / AC-14: Copilot path-scoped instruction files
    (``.github/instructions/<name>.instructions.md``) are only read with
    ``applyTo``/``description`` frontmatter. ``keys`` holds already-rendered
    ``key: <yaml-scalar>`` values supplied by the caller; a key already present
    in the source frontmatter is never overwritten.
    """
    if content.startswith("---"):
        fm_block, body = _split_frontmatter(content)
        if not fm_block:
            return content
        inner = _frontmatter_inner(fm_block)
        addition = "".join(
            f"\n{key}: {value}" for key, value in keys.items()
            if not _frontmatter_declares_key(inner, key)
        )
        if addition:
            return "---" + inner + addition + "\n---" + body
        return content
    if not keys:
        return content
    return "---\n" + "\n".join(f"{k}: {v}" for k, v in keys.items()) + "\n---\n" + content


def _build_paths_frontmatter(content: str, paths: list[str]) -> str:
    """Prepend (or inject) block-style ``paths:`` frontmatter into a rule file.

    Issue #1532: a rule with ``paths`` is loaded by Claude Code only when a
    matching file is read/written/edited; a rule without it is loaded at
    launch (https://code.claude.com/docs/en/memory, retrieved 2026-11-30).
    A ``paths`` key already declared by the source is never duplicated or
    overwritten.
    """
    rendered = "paths:\n" + "\n".join(f"  - {_yaml_quote(p)}" for p in paths)
    if content.startswith("---"):
        fm_block, body = _split_frontmatter(content)
        if not fm_block:
            return content
        inner = _frontmatter_inner(fm_block)
        if _frontmatter_declares_key(inner, "paths"):
            return content
        return "---" + inner + "\n" + rendered + "\n---" + body
    return "---\n" + rendered + "\n---\n" + content


@dataclass(frozen=True)
class RuleSource:
    """One rule source of the layered collection (IC-5, #1349).

    ``layer`` is the authoritative layer label ("0-external", "1-generic",
    "2-platform", "3-project", "family") -- callers render
    ``rules/{layer}/{name}`` from it instead of guessing from the path.
    ``content`` carries an already resolved body (inline project rule text,
    dry-run overlay); ``read_text`` prefers it over ``path``. ``provenance``
    marks a family canon rule (IC-3/IC-4, #877): ``read_text`` stamps the body
    with :func:`apply_family_provenance` so every existing writer distributes
    the provenance without a special path.
    """

    output_name: str
    layer: str
    path: Path | None
    content: str | None
    provenance: str | None = None

    def read_text(self, encoding: str = "utf-8") -> str:
        """Return ``content`` if set, else ``path.read_text(encoding)``.

        A family source (``provenance`` set) returns the text stamped with
        the ``family-source`` frontmatter field and the ``> Family-Source:``
        header line (IC-4); every other source is returned unchanged.
        """
        if self.content is not None:
            text = self.content
        elif self.path is None:
            raise OSError(
                f"rule source '{self.output_name}' has neither content nor path"
            )
        else:
            text = self.path.read_text(encoding=encoding)
        if self.provenance is not None:
            return apply_family_provenance(text, self.provenance)
        return text


def _project_rule_source_path(rule: ProjectRule, project_root: Path) -> Path | None:
    """On-disk source of a file-based project rule (None for inline text)."""
    if rule.origin == "text":
        return None
    _kind, _sep, rel_path = rule.origin.partition(":")
    return project_root / rel_path


def collect_rule_sources(agent_meta_root: Path, platforms: list[str], *,
                         config: dict | None,
                         project_root: Path,
                         log: SyncLog | None = None) -> list[RuleSource]:
    """Collect rule sources from 0-external, 1-generic, 2-platform, 3-project and family.

    Returns a list of :class:`RuleSource` in layer order. Later entries
    override earlier ones with the same output filename — platform rules
    override generic rules of the same name. The project layer is appended
    after 2-platform, sorted by declaration name (F-14); family canon rules
    form the fifth slot after 3-project (#877, IC-3).

    ``project_root`` is required keyword-only (F-06): resolving a project-rule
    declaration needs the project tree, and a silent default would resolve
    source paths against the wrong root.

    ``log`` is optional for backwards compatibility: without it, family
    warnings/errors are collected in a local :class:`SyncLog` (fatal family
    errors still raise ``SyncError``).

    Gated rules (config/rules-presets.yaml `rule-gates` section) are only
    collected when their requirement is satisfied. Fail-closed: config=None
    or an unknown requirement leaves the rule out.
    """
    seen: dict[str, RuleSource] = {}

    # 0-external: rules from external skill repos
    _add_external_rule_sources(seen, agent_meta_root)
    # 1-generic (skip _ prefix — reserved for lazy-load knowledge files)
    _add_generic_rule_sources(seen, agent_meta_root, config)
    # 2-platform (platform-prefixed, e.g. sharkord-security.md → security.md)
    _add_platform_rule_sources(seen, agent_meta_root, platforms)
    # 3-project: resolved declarations, sorted by name, appended last.
    if config is not None:
        _add_project_rule_sources(seen, config, project_root)
        # family: pinned canon content channel, fifth slot after 3-project.
        _add_family_rule_sources(seen, config, project_root, log)

    return list(seen.values())


def _add_external_rule_sources(
    seen: dict[str, RuleSource], agent_meta_root: Path,
) -> None:
    """Collect 0-external rule files into *seen*."""
    ext_rules_dir = agent_meta_root / RULES_DIR / "0-external"
    if not ext_rules_dir.exists():
        return
    for f in sorted(ext_rules_dir.glob("*.md")):
        seen[f.name] = RuleSource(
            output_name=f.name, layer="0-external", path=f, content=None,
        )


def _add_generic_rule_sources(
    seen: dict[str, RuleSource],
    agent_meta_root: Path,
    config: dict | None,
) -> None:
    """Collect 1-generic rule files (skip _ prefix, honour rule gates)."""
    gates = load_rule_gates(agent_meta_root)
    generic_dir = agent_meta_root / RULES_DIR / "1-generic"
    if not generic_dir.exists():
        return
    for f in sorted(generic_dir.glob("*.md")):
        if f.name.startswith("_"):
            continue
        if not _generic_rule_allowed(f.stem, gates, config, agent_meta_root):
            continue
        seen[f.name] = RuleSource(
            output_name=f.name, layer="1-generic", path=f, content=None,
        )


def _generic_rule_allowed(
    stem: str, gates: dict, config: dict | None, agent_meta_root: Path,
) -> bool:
    """True unless *stem* has a gate whose requirement is unsatisfied."""
    if stem not in gates:
        return True
    gate = gates.get(stem)
    return _rule_gate_satisfied(
        (gate or {}).get("requires", ""), config, agent_meta_root,
    )


def _add_platform_rule_sources(
    seen: dict[str, RuleSource],
    agent_meta_root: Path,
    platforms: list[str],
) -> None:
    """Collect 2-platform rules (platform-prefixed; skip _ prefix files)."""
    platform_dir = agent_meta_root / RULES_DIR / "2-platform"
    if not platform_dir.exists():
        return
    for platform in platforms:
        for f in sorted(platform_dir.glob(f"{platform}-*.md")):
            if f.name.startswith("_"):
                continue
            output_name = f.name[len(platform) + 1:]
            seen[output_name] = RuleSource(
                output_name=output_name, layer="2-platform", path=f,
                content=None,
            )


def _add_project_rule_sources(
    seen: dict[str, RuleSource], config: dict, project_root: Path,
) -> None:
    """Collect resolved 3-project declarations, sorted by name."""
    for rule in resolve_project_rules(config, project_root):
        output_name = f"{rule.name}.md"
        seen[output_name] = RuleSource(
            output_name=output_name, layer="3-project",
            path=_project_rule_source_path(rule, project_root),
            content=rule.content,
        )


def _add_family_rule_sources(
    seen: dict[str, RuleSource],
    config: dict,
    project_root: Path,
    log: SyncLog | None,
) -> None:
    """Collect family canon rules as the fifth source slot (IC-3, #877).

    Family rules are namespaced ``{family}-{file}`` and appended after
    3-project. A name collision with a framework/project rule is an ERROR:
    the existing source stays and the family entry is skipped
    deterministically (no overwrite). A :class:`FamilyError` is logged and
    re-raised as :class:`SyncError` (fail-closed). Without ``family:`` the
    resolver is a no-op and no git/filesystem access happens.
    """
    effective_log = log if log is not None else SyncLog()
    try:
        sources = resolve_family_sources(config, project_root, effective_log)
    except FamilyError as exc:
        effective_log.error("family", str(exc))
        raise SyncError(str(exc)) from exc
    for source in sources:
        for path in source.rules:
            output_name = qualify_rule_name(source.family, path)
            existing = seen.get(output_name)
            if existing is not None:
                existing_origin = (
                    str(existing.path) if existing.path is not None
                    else f"inline project rule {existing.output_name}"
                )
                effective_log.error(
                    output_name,
                    "family.rule-collision: "
                    f"{output_name} from {path} collides with existing "
                    f"{existing.layer} rule {existing_origin}; family rule "
                    "skipped",
                )
                continue
            seen[output_name] = RuleSource(
                output_name=output_name, layer="family", path=path,
                content=None, provenance=source.provenance,
            )


# ---------------------------------------------------------------------------
# Project-owned rules (#1349): declaration resolution
# ---------------------------------------------------------------------------

#: Content keys of a project-rule declaration; ``source``/``path`` are aliases.
_PROJECT_RULE_CONTENT_KEYS = ("text", "source", "path")


@dataclass(frozen=True)
class ProjectRule:
    """One resolved ``project.yaml: rules:`` declaration.

    ``name`` is the declaration key and the output stem, ``content`` the
    resolved body with a guaranteed final newline, ``origin`` one of
    ``"text"``/``"source:<posix-rel>"``/``"path:<posix-rel>"`` and ``options``
    the remaining declaration keys (channel/embed/alwaysApply/description/...).
    """

    name: str
    content: str
    origin: str
    options: dict


def _declaration_content_keys(declaration: dict) -> list[str]:
    """Content keys present in *declaration* (empty = plain options override)."""
    return [key for key in _PROJECT_RULE_CONTENT_KEYS if key in declaration]


def _strip_bom(content: str, name: str, project_root: Path | None = None) -> str:
    """Strip a leading UTF-8 BOM, warning once per rule (F-15, m5).

    ``resolve_project_rules`` runs many times per sync (every provider and
    channel resolves the same declarations), so the warning is deduplicated
    by ``(name, project_root)`` instead of repeating for every resolution.
    """
    if not content.startswith("\ufeff"):
        return content
    key = (name, str(project_root) if project_root is not None else "")
    if key not in _BOM_WARNED:
        _BOM_WARNED.add(key)
        _logger.warning(
            "project-rule '%s': stripped a leading UTF-8 BOM from the content",
            name,
        )
    return content[1:]


def resolve_project_rules(config: dict, project_root: Path) -> list[ProjectRule]:
    """Resolve every project-rule declaration, sorted by name (F-14).

    A ``rules`` entry is a declaration exactly when its value is a mapping with
    at least one of ``text``/``source``/``path``; every other entry keeps its
    options-override semantics and is ignored here. ``source`` and ``path`` are
    synonyms. The returned content always ends with a newline.

    A source that cannot be read raises a ``SyncError`` naming the rule and the
    path (m6) instead of leaking a raw ``OSError``/``UnicodeDecodeError``: the
    declaration validator reports the same defect as a hard error first, so
    this is the fail-loud backstop for callers that resolve without it.
    """
    rules_config = config.get("rules") or {}
    if not isinstance(rules_config, dict):
        return []

    resolved: list[ProjectRule] = []
    for name, declaration in rules_config.items():
        if not isinstance(declaration, dict):
            continue
        content_keys = _declaration_content_keys(declaration)
        if not content_keys:
            continue

        options = {
            key: value for key, value in declaration.items()
            if key not in _PROJECT_RULE_CONTENT_KEYS
        }
        content, origin = _resolve_project_rule_content(
            name, declaration, project_root,
        )
        resolved.append(ProjectRule(
            name=str(name), content=content, origin=origin, options=options,
        ))

    return sorted(resolved, key=lambda rule: rule.name)


def _resolve_project_rule_content(
    name, declaration: dict, project_root: Path,
) -> tuple[str, str]:
    """Resolve content and origin of one project-rule declaration."""
    if "text" in declaration:
        content = str(declaration.get("text") or "")
        origin = "text"
    else:
        key = "source" if "source" in declaration else "path"
        rel_path = Path(str(declaration.get(key)))
        content = _read_project_rule_file(name, key, rel_path, project_root)
        origin = f"{key}:{rel_path.as_posix()}"

    content = _strip_bom(content, str(name), project_root)
    if not content.endswith("\n"):
        content += "\n"
    return content, origin


def _read_project_rule_file(
    name, key: str, rel_path: Path, project_root: Path,
) -> str:
    """Read a project-rule source file, mapping read errors to SyncError."""
    try:
        return (project_root / rel_path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise SyncError(
            f"project-rule '{name}': cannot read {key} "
            f"'{rel_path.as_posix()}' ({type(exc).__name__}: {exc})"
        ) from exc


def inline_project_rule_declarations(config: dict, project_root: Path) -> dict:
    """Return *config* with every project-rule declaration inlined as ``text:``.

    Used by the test-repo sync (m4): the test repository is a WRITE target,
    while a ``source:``/``path:`` declaration is relative to the real project
    root. Resolving the declarations once against that root and handing the
    sync self-contained declarations keeps the render identical without
    reading from -- or writing to -- the real project. Options (channel,
    embed, alwaysApply, description, ...) are preserved.

    Raises ``SyncError`` when a source cannot be read (see
    ``resolve_project_rules``); the caller reports it instead of crashing.
    """
    resolved = resolve_project_rules(config, project_root)
    if not resolved:
        return config
    rules_config = dict(config.get("rules") or {})
    for rule in resolved:
        declaration = dict(rules_config.get(rule.name) or {})
        for key in _PROJECT_RULE_CONTENT_KEYS:
            declaration.pop(key, None)
        declaration["text"] = rule.content
        rules_config[rule.name] = declaration
    return {**config, "rules": rules_config}


# ---------------------------------------------------------------------------
# Project-owned rules (#1349): semantic validation (IC-3)
# ---------------------------------------------------------------------------

#: Hard upper bound for one project rule (source file or inline text, UTF-8
#: bytes). Derived from Codex' always-on document cap (#1514): one rule must
#: not exhaust the provider's whole 32 KiB budget on its own.
MAX_PROJECT_RULE_BYTES = 32 * 1024

_PROJECT_RULE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_PROJECT_RULE_RESERVED_PREFIXES = ("mcp-", "tool-")
_PROJECT_RULE_RESERVED_NAMES = frozenset({"speech-mode"})


def _project_rule_error(name: str, detail: str) -> str:
    """One validator message; always names the rule (IC-3 contract)."""
    return f"project-rule '{name}': {detail}"


def _project_rule_namespace(
    config: dict,
    project_root: Path,
    agent_meta_root: Path,
    provider_config: dict | None,
    active_set: set[str] | None,
) -> dict[str, str]:
    """Map every existing rule/skill stem to a human-readable kind (IC-3 Nr. 2).

    The framework stems come from ``collect_rule_sources`` with the
    declarations removed, so a project rule never collides with itself.

    IC-3 Nr. 2 scopes the skills-dir part to **active external skill IDs**:
    agent-meta's own generated lazy-rule skills (tracked in the shared skills
    managed index) and the project's declared rules are materialized there on
    every sync. Counting them would make the SECOND sync of a skill-channel
    project rule fail against its own first-sync artifact (B1).
    """

    rules_config = config.get("rules") or {}
    declared_stems = _declared_project_rule_stems(rules_config)
    namespace_config = config.copy()
    namespace_config["rules"] = _non_declaration_rules_config(rules_config)

    namespace: dict[str, str] = {}
    _add_framework_rule_namespace(
        namespace, config, agent_meta_root, project_root, namespace_config,
    )
    _add_registry_rule_namespace(namespace, config, agent_meta_root, project_root)
    active_external_skills = _active_external_skill_ids(config, agent_meta_root)
    for skill_id in sorted(active_external_skills):
        namespace.setdefault(skill_id, "external skill")

    _add_skill_dir_namespace(
        namespace, config, project_root, agent_meta_root, provider_config,
        active_set, declared_stems, active_external_skills,
    )
    return namespace


def _declared_project_rule_stems(rules_config: dict) -> set[str]:
    """Names of entries that are real project-rule declarations."""
    return {
        str(name) for name, value in rules_config.items()
        if isinstance(value, dict) and _declaration_content_keys(value)
    }


def _non_declaration_rules_config(rules_config: dict) -> dict:
    """Rules config without declarations (only option overrides remain)."""
    return {
        name: value for name, value in rules_config.items()
        if not (isinstance(value, dict) and _declaration_content_keys(value))
    }


def _add_framework_rule_namespace(
    namespace: dict[str, str],
    config: dict,
    agent_meta_root: Path,
    project_root: Path,
    namespace_config: dict,
) -> None:
    """Add every framework rule stem as ``framework rule``."""
    for source in collect_rule_sources(
            agent_meta_root, config.get("platforms", []) or [],
            config=namespace_config, project_root=project_root):
        namespace.setdefault(Path(source.output_name).stem, "framework rule")


def _add_registry_rule_namespace(
    namespace: dict[str, str],
    config: dict,
    agent_meta_root: Path,
    project_root: Path,
) -> None:
    """Add active MCP servers and external tools as namespaced rules."""
    try:
        mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
        for server in resolve_active_mcp_servers(
                config, agent_meta_root, project_root, registry=mcp_registry):
            namespace[f"mcp-{server}"] = "active MCP server rule"
        tool_registry = load_external_tools_registry(agent_meta_root, config, project_root)
        for tool in resolve_active_external_tools(
                config, agent_meta_root, project_root, registry=tool_registry):
            namespace[f"tool-{tool}"] = "active external tool rule"
    except (OSError, ValueError, KeyError, TypeError):
        # Optional-registry semantics: an unreadable catalog must not turn the
        # validator into an exception; the sync's own registry load still fails.
        pass


def _active_external_skill_ids(config: dict, agent_meta_root: Path) -> set[str]:
    """IDs of external skills that are active for this project."""
    from .skills import (
        _normalize_enabled_config,
        _skill_is_active,
        load_external_skills_config,
    )

    try:
        external_skills = load_external_skills_config(agent_meta_root).get("skills") or {}
    except (OSError, ValueError):
        external_skills = {}
    project_skills = _normalize_enabled_config(config.get("external-skills", {}))
    return {
        str(skill_id) for skill_id, skill_cfg in external_skills.items()
        if _skill_is_active(str(skill_id), skill_cfg or {}, project_skills)
    }


def _add_skill_dir_namespace(
    namespace: dict[str, str],
    config: dict,
    project_root: Path,
    agent_meta_root: Path,
    provider_config: dict | None,
    active_set: set[str] | None,
    declared_stems: set[str],
    active_external_skills: set[str],
) -> None:
    """Flag active external skills already present in active skills dirs."""
    from .shared_skills import resolve_skills_targets
    from .skills import _read_skills_managed_index

    # An ACTIVE external skill already present in an active skills_dir would be
    # clobbered by a project rule of the same stem in the skill channel. Every
    # other SKILL.md there belongs to agent-meta itself (managed index) or to
    # this project's own declarations -- never a collision (B1, IC-3 Nr. 2).
    targets = resolve_skills_targets(config, provider_config or {}, agent_meta_root)
    if active_set is not None:
        targets = {
            provider: rel for provider, rel in targets.items() if provider in active_set
        }
    for rel_dir in sorted(set(targets.values())):
        _add_skill_dir_children(
            namespace, project_root / rel_dir, declared_stems,
            active_external_skills, _read_skills_managed_index,
        )


def _add_skill_dir_children(
    namespace: dict[str, str],
    skills_dir: Path,
    declared_stems: set[str],
    active_external_skills: set[str],
    read_managed_skills,
) -> None:
    """Add active external skills found as ``<dir>/SKILL.md`` children."""
    if not skills_dir.is_dir():
        return
    try:
        children = list(skills_dir.iterdir())
    except OSError:
        return
    try:
        managed_skills = read_managed_skills(skills_dir)
    except (OSError, UnicodeDecodeError):
        managed_skills = set()
    for child in children:
        if child.name in managed_skills or child.name in declared_stems:
            continue
        if child.name not in active_external_skills:
            continue
        if (child / "SKILL.md").exists():
            namespace.setdefault(child.name, "external skill")


def _validate_project_rule_path(
    name: str, key: str, raw_value: object, project_root: Path,
) -> list[str]:
    """Error messages for one ``source``/``path`` value (IC-3 Nr. 4/5)."""
    raw = str(raw_value or "")
    if not raw:
        return [_project_rule_error(name, f"{key} path is empty")]

    rel = Path(raw)
    if rel.is_absolute():
        return [_project_rule_error(
            name, f"{key} path '{raw}' must be relative to the project root",
        )]

    resolved_root = project_root.resolve()
    try:
        resolved = (project_root / rel).resolve()
    except OSError as exc:
        return [_project_rule_error(
            name, f"{key} path '{raw}' cannot be resolved ({type(exc).__name__}: {exc})",
        )]

    error = _validate_resolved_project_rule_path(name, key, raw, resolved, resolved_root)
    if error is not None:
        return [error]
    return _validate_project_rule_file(name, key, raw, resolved)


def _validate_resolved_project_rule_path(
    name: str,
    key: str,
    raw: str,
    resolved: Path,
    resolved_root: Path,
) -> str | None:
    """Validate the resolved location; return one error message or None."""
    if not resolved.is_relative_to(resolved_root):
        return _project_rule_error(
            name, f"{key} path '{raw}' escapes the project root after resolution",
        )
    if resolved.is_relative_to(resolved_root / PROJECT_RULES_DIR):
        return _project_rule_error(
            name,
            f"{key} path '{raw}' lies in the project rule directory "
            f"'{PROJECT_RULES_DIR}' -- a rule cannot source itself",
        )
    if not resolved.exists():
        return _project_rule_error(name, f"{key} path '{raw}' does not exist")
    if not resolved.is_file():
        return _project_rule_error(
            name, f"{key} path '{raw}' is not a regular file",
        )
    if resolved.suffix != ".md":
        return _project_rule_error(name, f"{key} path '{raw}' must be a .md file")
    return None


def _validate_project_rule_file(
    name: str, key: str, raw: str, resolved: Path,
) -> list[str]:
    """Validate size and UTF-8 readability of a project-rule source file."""
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        return [_project_rule_error(
            name,
            f"{key} file '{raw}' is unreadable ({type(exc).__name__}: {exc})",
        )]
    if size > MAX_PROJECT_RULE_BYTES:
        return [_project_rule_error(
            name,
            f"{key} file '{raw}' is {size} bytes, over the "
            f"{MAX_PROJECT_RULE_BYTES}-byte limit",
        )]
    try:
        resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [_project_rule_error(name, f"{key} file '{raw}' is not valid UTF-8")]
    except OSError as exc:
        return [_project_rule_error(
            name, f"{key} file '{raw}' is unreadable ({type(exc).__name__}: {exc})",
        )]
    return []


def _validate_project_rule_declaration(
    name: str,
    declaration: dict,
    project_root: Path,
    namespace: dict[str, str],
    managed: set[str],
) -> list[str]:
    """Error messages for one declaration (IC-3 Nr. 1-5)."""
    errors = _validate_project_rule_name(name)
    kind = namespace.get(name)
    if kind is not None:
        errors.append(_project_rule_error(
            name, f"collides with an existing {kind} of the same name",
        ))
    errors.extend(_validate_project_rule_target_conflict(
        name, project_root, managed,
    ))
    errors.extend(_validate_project_rule_declaration_content(
        name, declaration, project_root,
    ))
    return errors


def _validate_project_rule_name(name: str) -> list[str]:
    """Validate the rule-name grammar and reserved names/prefixes."""
    if not _PROJECT_RULE_NAME_RE.match(name):
        return [_project_rule_error(
            name, "name must match ^[a-z0-9][a-z0-9._-]{0,63}$",
        )]
    if name.startswith(_PROJECT_RULE_RESERVED_PREFIXES):
        prefix = next(
            p for p in _PROJECT_RULE_RESERVED_PREFIXES if name.startswith(p)
        )
        return [_project_rule_error(
            name, f"reserved prefix '{prefix}' -- that namespace belongs to MCP/tool rules",
        )]
    if name in _PROJECT_RULE_RESERVED_NAMES:
        return [_project_rule_error(
            name, "name is reserved by the framework's speech-mode rule",
        )]
    return []


def _validate_project_rule_target_conflict(
    name: str, project_root: Path, managed: set[str],
) -> list[str]:
    """Reject an existing unmanaged target file of the same name."""
    target_rel = f"{PROJECT_RULES_DIR}/{name}.md"
    if (project_root / PROJECT_RULES_DIR / f"{name}.md").exists() and (
            f"{name}.md" not in managed):
        return [_project_rule_error(
            name,
            f"target file '{target_rel}' already exists and is not managed -- "
            "remove it or rename the declaration",
        )]
    return []


def _validate_project_rule_declaration_content(
    name: str, declaration: dict, project_root: Path,
) -> list[str]:
    """Validate inline-text size or the source/path declaration."""
    if "text" in declaration:
        text = str(declaration.get("text") or "")
        size = len(text.encode("utf-8"))
        if size > MAX_PROJECT_RULE_BYTES:
            return [_project_rule_error(
                name,
                f"inline text is {size} bytes, over the "
                f"{MAX_PROJECT_RULE_BYTES}-byte limit",
            )]
        return []
    key = "source" if "source" in declaration else "path"
    return _validate_project_rule_path(
        name, key, declaration.get(key), project_root,
    )


def validate_project_rules(
    config: dict,
    project_root: Path,
    agent_meta_root: Path,
    *,
    active_set: set[str] | None = None,
    provider_config: dict | None = None,
) -> list[str]:
    """Return hard-error messages for project rule declarations (empty = valid).

    Checks IC-3 Nr. 1-5 as hard errors and reports IC-3 Nr. 6 (an options-only
    entry that resolves to no known rule) as a logged warning, never an error.

    ``agent_meta_root`` is explicit because it is not derivable from
    ``config``/``project_root``. ``provider_config`` is the resolved provider
    registry (``None`` loads the current stand); ``active_set`` is the set of
    active provider names (``None`` resolves them from ``config``).
    """
    rules_config = config.get("rules") or {}
    if not isinstance(rules_config, dict) or not rules_config:
        return []
    mapping_entries = {
        str(name): value for name, value in rules_config.items()
        if isinstance(value, dict)
    }
    if not mapping_entries:
        return []

    project_root = Path(project_root)
    agent_meta_root = Path(agent_meta_root)
    provider_config, active_set = _resolve_project_rule_gate_context(
        config, agent_meta_root, provider_config, active_set,
    )

    namespace = _project_rule_namespace(
        config, project_root, agent_meta_root, provider_config, active_set,
    )
    managed = _read_project_rule_validation_index(project_root)

    errors: list[str] = []
    for name in sorted(mapping_entries):
        errors.extend(_validate_project_rule_entry(
            name, mapping_entries[name], project_root, namespace, managed,
        ))
    return errors


def _resolve_project_rule_gate_context(
    config: dict,
    agent_meta_root: Path,
    provider_config: dict | None,
    active_set: set[str] | None,
) -> tuple[dict, set[str]]:
    """Load provider config and active provider set if not supplied."""
    if provider_config is None:
        try:
            from .providers import load_providers_config

            provider_config = load_providers_config(agent_meta_root, config)
        except (OSError, ValueError, TypeError):
            provider_config = {}
    if active_set is None:
        try:
            from .providers import resolve_providers

            active_set = set(resolve_providers(config, provider_config))
        except (OSError, ValueError, TypeError):
            active_set = set()
    return provider_config, active_set


def _read_project_rule_validation_index(project_root: Path) -> set[str]:
    """Read the project-rule managed index for validation, fail-closed."""
    managed_index_path = project_root / PROJECT_RULES_DIR / ".agent-meta-managed"
    try:
        return read_managed_index(managed_index_path)
    except (OSError, UnicodeDecodeError):
        return set()


def _validate_project_rule_entry(
    name: str,
    declaration: dict,
    project_root: Path,
    namespace: dict[str, str],
    managed: set[str],
) -> list[str]:
    """Validate one rules entry; warn for an options-only unknown override."""
    if not _declaration_content_keys(declaration):
        if name not in namespace:
            _logger.warning(_project_rule_error(
                name,
                "options override matches no known rule -- declare it with "
                "text/source/path or remove it",
            ))
        return []
    return _validate_project_rule_declaration(
        name, declaration, project_root, namespace, managed,
    )


def _project_rule_sha256(content: str) -> str:
    """SHA-256 of one project rule's content (UTF-8) -- the drift identity."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _materialized_sha256(path: Path) -> str | None:
    """SHA-256 of a materialized file, or None when it is missing/unreadable."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def sync_project_rules(
    project_root: Path,
    rules: list[ProjectRule],
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Materialize resolved project rules as managed artifacts (#1349, IC-4).

    Writes ``<PROJECT_RULES_DIR>/<name>.md`` for every resolved declaration and
    tracks them in the directory's ``.agent-meta-managed`` index. The
    materialization is a managed artifact/cache, never the source: the
    distribution reads the resolved declaration list (or this index), never a
    glob over the directory, and foreign files are never distributed.

    Idempotent by CONTENT: the drift decision compares SHA-256 hashes, never
    mtimes (the index is rewritten every run). In a dry run nothing is
    written; would-be writes and the would-be index go through
    ``record_pending`` (#1475) and an action line is logged, so ``--check``
    reports a declaration without a materialized file (or with a divergent
    hash) as drift. Files that were managed before but are no longer declared
    are removed; foreign files are never touched and produce a warning.
    """
    target_dir = project_root / PROJECT_RULES_DIR
    index_path = target_dir / MANAGED_INDEX_FILENAME

    # No declaration and no materialization yet: leave the tree untouched, so
    # a project without project rules keeps byte-identical output (AC-11).
    if not rules and not target_dir.exists():
        return

    previously_managed = _read_project_rule_managed_index(index_path, log)

    now_managed: set[str] = set()
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    for rule in rules:
        _materialize_project_rule(rule, target_dir, project_root, log, dry_run,
                                  now_managed)

    cleanup_stale_managed_files(
        target_dir, project_root, previously_managed, now_managed,
        log, dry_run, "project rule no longer declared",
    )

    foreign = _collect_foreign_project_rule_files(
        target_dir, now_managed, previously_managed,
    )
    if foreign:
        _warn_foreign_project_rule_files(foreign, rules, log)

    write_managed_index(index_path, now_managed, dry_run)


def _read_project_rule_managed_index(index_path: Path, log: SyncLog) -> set[str]:
    """Read the project-rule managed index, failing closed with a warning."""
    try:
        return read_managed_index(index_path)
    except (OSError, UnicodeDecodeError) as exc:
        log.warning(
            f"project-rules: managed index '{index_path}' is unreadable "
            f"({type(exc).__name__}: {exc}) -- treating as empty (fail-closed)"
        )
        return set()


def _materialize_project_rule(
    rule: ProjectRule,
    target_dir: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
    now_managed: set[str],
) -> None:
    """Write one project rule if its content hash changed; track it."""
    target_name = f"{rule.name}.md"
    target_path = safe_path(target_dir, target_name)
    rel_out = str(target_path.relative_to(project_root))
    src_label = f"project rule '{rule.name}' ({rule.origin})"
    now_managed.add(target_name)

    if _materialized_sha256(target_path) == _project_rule_sha256(rule.content):
        log.note_unchanged(rel_out)
        return
    if dry_run:
        record_pending(target_path, rule.content)
        log.action("WRITE", rel_out, src_label)
    elif write_checked(target_path, rule.content, log, src_label, dry_run=False):
        log.action("WRITE", rel_out, src_label)
    else:
        log.note_unchanged(rel_out)


def _collect_foreign_project_rule_files(
    target_dir: Path,
    now_managed: set[str],
    previously_managed: set[str],
) -> list[str]:
    """Return unmanaged ``*.md`` file names in the project rule directory."""
    # Foreign files are neither distributed nor deleted -- but staying silent
    # would hide that they are not covered by the managed index.
    foreign: list[str] = []
    if target_dir.is_dir():
        for path in sorted(target_dir.glob("*.md")):
            if path.name in now_managed or path.name in previously_managed:
                continue
            foreign.append(path.name)
    return foreign


def _warn_foreign_project_rule_files(
    foreign: list[str], rules: list[ProjectRule], log: SyncLog,
) -> None:
    """Emit the two foreign-file warnings for the project rule directory."""
    log.warning(
        f"project-rules: foreign file(s) in '{PROJECT_RULES_DIR}' are not "
        f"managed and are never distributed: {', '.join(foreign)}"
    )
    if not rules:
        log.warning(
            f"project-rules: no project rule is declared anymore -- the "
            f"gitignore keep protection for '{PROJECT_RULES_DIR}' ends; "
            f"foreign file(s) stay on disk: {', '.join(foreign)}"
        )


def provider_detail_path_vars(
    pc: dict,
    provider: str,
    variables: dict | None,
) -> dict:
    """Provider-scoped lazy-detail path placeholders (issue #1682).

    Shared supplier for the rules and embedded-context render seams. Both paths
    are derived from provider data via the existing resolvers — never a provider
    name — and ``ROUTING_DETAILS_PATH`` follows the same
    ``ROUTING_DETAILS_ENABLED`` switch as ``agent_sync._build_provider_vars``.
    """
    from .intent_routing import resolve_routing_detail_path
    from .pipelines import (
        resolve_pipeline_details_dir, resolve_rating_path, resolve_selections_path,
    )

    routing_enabled = (
        str((variables or {}).get("ROUTING_DETAILS_ENABLED", "true")).lower()
        == "true"
    )
    return {
        "PIPELINE_DETAILS_DIR": resolve_pipeline_details_dir(pc, provider),
        "ROUTING_DETAILS_PATH": (
            resolve_routing_detail_path(pc, provider) if routing_enabled else ""
        ),
        "SELECTIONS_PATH": resolve_selections_path(pc, provider),
        "RATING_PATH": resolve_rating_path(pc, provider),
    }


def _merged_rule_vars(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider: str,
    pc: dict,
    variables: dict | None,
    *,
    active_set,
    provider_config: dict | None = None,
) -> dict:
    """Build the merged variable dict used to substitute rule content.

    Shared by sync_rules() and sync_embedded_rule_files() so both channels
    substitute identical placeholders (extension/snippets paths, orchestrator
    mode flags, runtime-gate tier bundle, MCP guardrails list). `variables`
    (project variables) win over provider defaults, mirroring the historic
    merge order — the provider-scoped blocks below are recomputed and win.

    ``active_set`` is the per-sync ActiveSet (IC-17), required keyword: the
    effective-topology seam must see exactly the same set the emission side
    used (AC-30), so it is never resolved or defaulted here.

    ``provider_config`` is the *provider registry* (``ai-providers.yaml`` as
    loaded by ``providers.load_providers_config``), not a single entry. The
    tier seam is registry-shape sensitive (R15, SPEC-shared-skills-1427
    §A2.2): ``None`` means "the caller holds no registry" and the registry is
    loaded as a fallback, while an **empty mapping** means "no registry" --
    the tier then resolves capability-only and no fallback load happens.
    """
    provider_vars = {
        'EXTENSION_DIR': pc.get('extension_dir', '.claude/3-project'),
        'SNIPPETS_DIR': pc.get('snippets_dir', '.claude/snippets'),
        'PENDING_TASKS_FILE': pc.get('pending_tasks_file', '.claude/pending-tasks.md'),
        'SKILLS_DIR': pc.get('skills_dir', '.claude/skills'),
        'ORCHESTRATOR_INVOCATION_HINT': pc.get('orchestrator_hint', '- Bitte wählt den Orchestrator-Agenten aus.'),
    }
    # Ask-user default (#1767): provider-scoped render values + directive block
    # for rules (the new rule itself and any rule referencing it).
    from .ask_user_render import ask_user_render_vars

    provider_vars.update(ask_user_render_vars(agent_meta_root, provider))
    # #1682: provider-scoped lazy-detail paths must be supplied here too;
    # use-orchestrator.md (main-chat mode) references both placeholders.
    provider_vars.update(provider_detail_path_vars(pc, provider, variables))

    # Provider-specific orchestrator mode override
    orch_config = config.get("orchestrator", {})
    provider_override = orch_config.get("provider-overrides", {}).get(provider, {})
    _orch_mode = _resolve_orch_mode(orch_config, provider_override)
    provider_vars.update(_orch_mode_flags(_orch_mode))

    # Orchestrator topology axis (IC-4): re-resolve the DECLARED position for
    # THIS provider (provider-override > project) and overwrite the provider-less
    # global pair. Only ``declared`` is used: an unset key stays "" => all
    # position flags "false", so this path is fail-closed too (AC-18) and never
    # invents a derived position. Built here (not read from ``variables``) so
    # ``variables=None`` callers get the same contract (S23).
    from .providers import (
        effective_runtime_gate_tier,
        load_provider_capabilities,
        load_providers_config,
        runtime_gate_vars,
    )
    from .surface_view import UnknownSurfaceProfile
    from .topology import (
        resolve_orchestrator_instances,
        resolve_topology,
        topology_explicit,
    )
    from .variables import _instance_flags, _provider_topology_flags

    _gate_registry = load_provider_capabilities(agent_meta_root)
    _provider_capabilities = _gate_registry.get(provider, {})
    _topology_resolution = resolve_topology(
        config,
        provider,
        provider_config=load_providers_config(agent_meta_root),
        capabilities=_provider_capabilities,
        mode=_orch_mode,
    )
    provider_vars.update(_topology_flags(
        _topology_resolution.declared or "",
        explicit=topology_explicit(config, provider),
        source=_topology_resolution.source,
    ))

    # Effective-topology axis (G3/G2, issue #1190): the declared position above
    # answers "did the user write it?". This seam reports what the provider can
    # actually do — resolved once, with the per-sync ActiveSet the emission
    # side used (AC-30). The provider-less basis from config.py is never read
    # here (AC-30 ratchet).
    provider_vars.update(_provider_topology_flags(
        config,
        provider,
        agent_meta_root=agent_meta_root,
        mode=_orch_mode,
        active_set=active_set,
    ))

    # Orchestrator multiplicity axis (P3, AC-9): re-resolve the EFFECTIVE
    # provider-scoped N and overwrite the provider-less project value from
    # ``variables``. A provider that cannot run multiple instances
    # (``orchestrator_instances.multiple: false``) clamps the rendered limit
    # back to 1. ``validate=False`` never raises: config validation already
    # ran, and a render must fail closed to 1 rather than abort mid-sync.
    _instance_count, _ = resolve_orchestrator_instances(
        config,
        provider,
        _topology_resolution,
        capabilities=_provider_capabilities,
        validate=False,
    )
    _orchestrator = config.get("orchestrator")
    _orchestrator = _orchestrator if isinstance(_orchestrator, dict) else {}
    provider_vars.update(_instance_flags(
        _instance_count,
        singleton_declared="singleton" in _orchestrator,
    ))

    # Repo-containment ("prison mode") flags for THIS provider: same
    # provider-scoped wiring as the ORCH_MODE_* flags above (provider-override
    # > project > framework default, spec §2.3/§4.5).
    provider_vars.update(repo_containment_variables(config, provider))

    # Provider-specific subagent-permission override (M1: defensive chain).
    # Always re-resolved here (idempotent when `variables` already carries the
    # global bundle) so direct sync_rules/sync_embedded_rule_files callers —
    # including `variables=None` — see the provider-correct mode and block.
    provider_vars.update(resolve_subagent_permission_provider_vars(config, provider))

    # Runtime-gate tier bundle (SPEC-shared-skills-1427 §A2.2): the one
    # provider-scoped group that used to live ONLY in the caller's `variables`
    # bundle now resolves here, so `variables=None` callers (the shared-skills
    # gate reusing this renderer) see the same tier the writer saw instead of
    # literal `{{ENFORCEMENT_TIER}}` / false-default `GATE_*` branches.
    # It is a pure function of (provider, config, provider entry, capabilities)
    # and `provider_vars` wins in the final merge, so the pipeline's own bundle
    # is overwritten with the identical value — output stays byte-identical.
    # Registry shape is semantic (IC-4, R15): `None` means "the caller holds no
    # registry" -> the profile-applied registry is loaded as a fallback; an
    # EMPTY mapping means "no registry" -> the tier resolves capability-only
    # and no fallback load happens.
    _gate_caps = _gate_registry.get(provider, {})
    try:
        _gate_provider_config = (
            provider_config if provider_config is not None
            else load_providers_config(agent_meta_root, config)
        )
        _gate_tier = effective_runtime_gate_tier(
            provider, config, _gate_provider_config, _gate_registry,
        )
    except UnknownSurfaceProfile:
        # `effective_runtime_gate_tier` (and the fallback load, which applies
        # the selected profile) propagates an unknown surface profile by
        # design: `sync.py --validate` must report it. A renderer must never
        # abort a whole sync over it, so degrade to the machine-flag tier — the
        # no-``tier`` contract of ``runtime_gate_vars``, i.e. exactly the
        # pre-#1428 resolution. No SyncLog is in scope on this seam, so the
        # degradation cannot be logged; the validation path still surfaces the
        # real error through its own registry load (which keeps raising). Going
        # through ``runtime_gate_vars`` (and not a new direct
        # ``provider_runtime_gate_tier`` call) keeps the AC-1428.9 ratchet on
        # that resolver intact: this seam does not bypass the surface tier, it
        # only handles its error.
        provider_vars.update(runtime_gate_vars(pc, _gate_caps, config))
    else:
        provider_vars.update(runtime_gate_vars(
            pc, _gate_caps, config, tier=_gate_tier,
        ))

    # Override hint if main-chat mode is active
    if _orch_mode == "main-chat":
        provider_vars["ORCHESTRATOR_INVOCATION_HINT"] = "- Du bist der Orchestrator! Befolge die Regeln in use-orchestrator.md."

    # MCP registry resolution comes from lib.registry_query (Issue #478) —
    # the plugins-free resolution layer. Importing from mcp.py here would
    # recreate the mcp/mcp_provider_config/rules cycle mcp_registry.py was
    # extracted to break (#613); registry_query sits below both.
    mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
    active_mcp_servers = resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=mcp_registry)
    provider_vars['MCP_GUARDRAILS_LIST'] = build_mcp_guardrails_list(mcp_registry, active_mcp_servers)

    return {**variables, **provider_vars} if variables is not None else provider_vars


def provider_opts_skip(opts: dict, provider: str) -> bool:
    """True when a rule opts out for THIS provider via its per-provider key.

    Generalizes the per-provider skip convention of rules-presets.yaml
    (``gemini: skip``) to any provider without naming one: the lowercase
    provider key maps to "skip" or False.
    """
    prov_opt = opts.get(provider.lower())
    return prov_opt == "skip" or prov_opt is False


def rule_opts_lazy_channel(opts: dict) -> bool:
    """True when a rule's options route it to the lazy file channel instead
    of the embedded managed block (``embed: false`` or ``channel: skill``).

    Shared by every writer that must agree on which rules embed vs. which
    leave the block as a separate file (issue #192 Phase 2): the managed
    block's own embed loop (context.py), its per-server MCP/tool variants,
    and the file writer here (sync_embedded_rule_files) that must produce
    exactly the file set the block's pointer promises.
    """
    return opts.get("embed") is False or opts.get("channel") == "skill"


# Lazy-skill table rows ("| skill-name | when |" below a "| Skill |" header),
# same grammar as consistency/context_budget.py::_lazy_table_skills.
_SKILL_TABLE_HEADER_RE = re.compile(r"^\|\s*Skill\s*\|", re.IGNORECASE)
_SKILL_TABLE_ROW_RE = re.compile(r"^\|\s*([A-Za-z0-9][A-Za-z0-9_.-]*)\s*\|")
_SKILL_TABLE_SEPARATOR_RE = re.compile(r"^\|[\s:|-]+\|?\s*$")


def has_skill_table(content: str) -> bool:
    """True when *content* has a lazy-skill table (``| Skill | ... |`` header line)."""
    return any(_SKILL_TABLE_HEADER_RE.match(line) for line in content.splitlines())


def filter_skill_tables(content: str, available: set) -> str | None:
    """Keep only rows of lazy-skill tables whose skill is in *available* (IC-15 Nr. 12).

    Returns the content unchanged when it has no ``| Skill |`` table, the
    filtered content when at least one row survives, and ``None`` when the
    content carries skill tables but none of their rows names an existing
    skill -- the rule is then pure noise and is not rendered. The whole rule
    is dropped then -- non-table prose included; that is deliberate: a rule
    whose table names no existing skill carries no content once the table is
    empty.
    """
    out: list = []
    in_table = had_table = False
    kept_rows = 0
    for line in content.splitlines(keepends=True):
        if _SKILL_TABLE_HEADER_RE.match(line):
            in_table = had_table = True
            out.append(line)
            continue
        if in_table:
            if _SKILL_TABLE_SEPARATOR_RE.match(line):
                out.append(line)
                continue
            row = _SKILL_TABLE_ROW_RE.match(line)
            if row:
                if row.group(1) in available:
                    kept_rows += 1
                    out.append(line)
                continue
            in_table = False
        out.append(line)
    if not had_table:
        return content
    return "".join(out) if kept_rows else None


def lazy_skill_stems(
    agent_meta_root: Path,
    project_root: Path | None,
    config: dict,
    provider: str,
    caps: dict,
) -> set[str]:
    """Rule/MCP/tool stems this sync writes as ``<skills_dir>/<stem>/SKILL.md`` for *provider*.

    Mirrors the routing decisions of the writers (sync_rules,
    sync_embedded_rule_files, mcp.generate_mcp_artifacts,
    external_tools.generate_external_tool_artifacts) on the read-channel data
    (*caps* = merged provider mapping, lib/rule_channels.py): native-rules
    providers with the native skill channel route ``channel: skill``; providers
    with the lazy skills channel route ``embed: false`` / ``channel: skill``.
    """
    from .rule_channels import lazy_skill_channel, reads_native_rules

    if not caps.get("skills_dir"):
        return set()
    routed = _lazy_skill_router(provider, caps, reads_native_rules, lazy_skill_channel)
    if routed is None:
        return set()

    options = resolve_rules(config, agent_meta_root)
    stems: set[str] = set()
    _collect_lazy_rule_stems(
        stems, agent_meta_root, project_root, config, provider, options, routed,
    )
    _collect_lazy_mcp_stems(
        stems, agent_meta_root, project_root, config, provider, options, routed,
    )
    _collect_lazy_tool_stems(
        stems, agent_meta_root, project_root, config, provider, options, routed,
    )
    return stems


def _lazy_skill_router(provider: str, caps: dict, reads_native_rules,
                       lazy_skill_channel):
    """Return the opts->bool routing predicate, or None when nothing routes."""
    if reads_native_rules(caps):
        if not provider_supports_skill_channel(caps):
            return None

        def routed(opts: dict) -> bool:
            return opts.get("channel") == "skill"
        return routed
    if lazy_skill_channel(caps):
        return rule_opts_lazy_channel
    return None


def _collect_lazy_rule_stems(
    stems: set[str],
    agent_meta_root: Path,
    project_root: Path | None,
    config: dict,
    provider: str,
    options: dict,
    routed,
) -> None:
    """Add routed rule-source stems to *stems*."""
    for source in collect_rule_sources(
            agent_meta_root, config.get("platforms", []), config=config,
            # Optional default for direct/test callers (m1); production passes
            # the real root. See consistency.shared_skills._render_or_skip_unreadable.
            project_root=project_root or agent_meta_root):
        stem = Path(source.output_name).stem
        opts = options.get(stem, {})
        if not provider_opts_skip(opts, provider) and routed(opts):
            stems.add(stem)


def _collect_lazy_mcp_stems(
    stems: set[str],
    agent_meta_root: Path,
    project_root: Path | None,
    config: dict,
    provider: str,
    options: dict,
    routed,
) -> None:
    """Add routed active-MCP-server rule stems to *stems*."""
    from .mcp import MCP_RULE_PREFIX

    registry = load_mcp_registry(agent_meta_root, config, project_root)
    if not registry:
        return
    for server in resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=registry):
        stem = f"{MCP_RULE_PREFIX}{server}"
        opts = options.get(stem, {})
        if server in registry and not provider_opts_skip(opts, provider) and routed(opts):
            stems.add(stem)


def _collect_lazy_tool_stems(
    stems: set[str],
    agent_meta_root: Path,
    project_root: Path | None,
    config: dict,
    provider: str,
    options: dict,
    routed,
) -> None:
    """Add routed active-external-tool rule stems to *stems*."""
    from .external_tools import TOOL_RULE_PREFIX

    tools = load_external_tools_registry(agent_meta_root, config, project_root)
    if not tools:
        return
    for tool in resolve_active_external_tools(config, agent_meta_root, project_root, registry=tools):
        tool_def = tools.get(tool) or {}
        stem = f"{TOOL_RULE_PREFIX}{tool}"
        if tool_def and provider not in tool_def.get("provider-skip", []) and routed(options.get(stem, {})):
            stems.add(stem)


def _lazy_skill_target_rel(
    agent_meta_root: Path, provider: str, provider_config: dict | None,
) -> str | None:
    """Resolved ``skills_dir`` of *provider* iff it is the lazy skills channel.

    The one gate the renderer and the thin writer share (issue #1427): a
    provider WITHOUT the lazy channel (a native-rules provider -- its skill
    bodies come from ``sync_rules()``) and one without a resolved
    ``skills_dir`` both yield ``None``.

    The entry is resolved *before* the gate
    (``shared_skills._effective_entry_for_render``, IC-9) and both the channel
    test and the returned path read that resolved entry: a provider that
    declares ``skills_dir`` only on the discovery surface
    (``agent-discovery: true`` + ``discovery.skills_dir``) has a target, and
    ``shared_skills.resolve_skills_targets`` -- which resolves the same way --
    must never see it as claimed while this gate reports ``None`` (§C1.3: the
    gate renders the same effective entry the sync loop hands the writer).
    The capability half (provider-capabilities.yaml merged over the resolved
    entry) only decides the channel, never the path: the returned target is
    always the entry's resolved ``skills_dir``, so a ``None`` target can never
    reach a render or a write.
    """
    from .providers import load_provider_capabilities
    from .rule_channels import lazy_skill_channel, merged_caps
    from .shared_skills import _effective_entry_for_render

    pc = (provider_config or {}).get(provider, {})
    resolved_pc = _effective_entry_for_render(pc)
    if not isinstance(resolved_pc, dict):
        resolved_pc = pc
    resolved_registry = dict(provider_config or {})
    resolved_registry[provider] = resolved_pc

    caps = merged_caps(
        provider, resolved_registry, load_provider_capabilities(agent_meta_root),
    )
    if not lazy_skill_channel(caps):
        return None
    skills_dir_rel = resolved_pc.get("skills_dir")
    return skills_dir_rel or None


def render_skill_channel_bodies(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider: str,
    provider_config: dict | None,
    variables: dict | None,
    log: SyncLog,
    *,
    active_set,
) -> dict[str, str]:
    """Render the lazy-skill bodies this provider would write, as final text.

    IC-5 (SPEC-shared-skills-1427 §C1.2): the single render source shared by
    the writer (:func:`sync_embedded_rule_files`, which then only writes) and
    the ``--validate`` conflict gate. Returns ``{rule_stem: SKILL.md text}``
    where the value is the exact final file content -- YAML frontmatter
    included -- so a caller comparing two providers compares what lands on
    disk.

    Pure by contract: writes nothing and emits no ``action``/``skip``/
    ``note_unchanged``. ``log`` is threaded through only so ``substitute``'s
    missing-variable warnings behave exactly as in the writer.

    ``variables=None`` is legal for this writer/test signature but renders the
    literal ``{{PLACEHOLDER}}`` text; the gate must never pass it (§C1.3 --
    a byte comparison against such a body would compare placeholders).

    Returns ``{}`` for a provider without the lazy skills channel (a
    native-rules provider gets its skill bodies from :func:`sync_rules`) and
    for one without a resolved ``skills_dir``.

    The provider entry is rendered *discovery-resolved*
    (``shared_skills._effective_entry_for_render``, IC-9), i.e. exactly the
    entry the sync loop hands the writer, so ``SKILLS_DIR`` and
    ``artifact-locations`` render identically on both sides.
    """
    if not _lazy_skill_target_rel(agent_meta_root, provider, provider_config):
        return {}

    (merged_vars, options, skill_metadata,
     skill_disable_model_invocation) = _prepare_skill_channel_render(
        agent_meta_root, project_root, config, provider, provider_config,
        variables, log, active_set,
    )

    bodies: dict[str, str] = {}
    for source in collect_rule_sources(
            agent_meta_root, config.get("platforms", []), config=config,
            project_root=project_root, log=log):
        rule_stem = Path(source.output_name).stem
        opts = options.get(rule_stem, {})
        body = _render_one_skill_body(
            source, rule_stem, opts, provider, merged_vars, log,
            skill_metadata, skill_disable_model_invocation,
        )
        if body is not None:
            bodies[rule_stem] = body
    return bodies


def _resolve_render_provider_entry(
    provider: str, provider_config: dict | None,
) -> tuple[dict, dict]:
    """Return (discovery-resolved provider entry, resolved registry)."""
    from .shared_skills import _effective_entry_for_render

    pc = (provider_config or {}).get(provider, {})
    resolved_pc = _effective_entry_for_render(pc)
    if not isinstance(resolved_pc, dict):
        resolved_pc = pc
    resolved_registry = dict(provider_config or {})
    resolved_registry[provider] = resolved_pc
    return resolved_pc, resolved_registry


def _prepare_skill_channel_render(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider: str,
    provider_config: dict | None,
    variables: dict | None,
    log: SyncLog,
    active_set,
) -> tuple[dict, dict, object, object]:
    """Build vars, rule options and discovery metadata for skill bodies."""
    resolved_pc, resolved_registry = _resolve_render_provider_entry(
        provider, provider_config,
    )
    merged_vars = _merged_rule_vars(
        agent_meta_root, project_root, config, provider, resolved_pc, variables,
        active_set=active_set, provider_config=resolved_registry,
    )
    _apply_shared_skills_gate_overlay(
        merged_vars, config, provider, provider_config, agent_meta_root,
    )
    options = resolve_rules(config, agent_meta_root)
    # Issue #1534: capability-gated SKILL.md discovery fields, resolved once
    # per provider. Empty/None without an opt-in -> the file stays identical.
    skill_metadata, skill_disable_model_invocation = skill_discovery_fields(
        agent_meta_root, config, provider, log,
    )
    return merged_vars, options, skill_metadata, skill_disable_model_invocation


def _apply_shared_skills_gate_overlay(
    merged_vars: dict,
    config: dict,
    provider: str,
    provider_config: dict | None,
    agent_meta_root: Path,
) -> None:
    """Force the neutral gate branch when providers share a skills dir."""
    from .shared_skills import resolve_skills_targets, skills_dir_is_shared

    # A2.1 overlay (#1427): where two providers write the same skills directory,
    # the runtime-gate tier would otherwise leak one provider's value into the
    # shared body. Force the pre-existing neutral branch
    # (rules/1-generic/a2a-delegation-gates.md) instead. Lands *after*
    # _merged_rule_vars because that ends with ``{**variables, **provider_vars}``
    # -- the overlay must win over both. ENFORCEMENT_TIER stays in the dict; the
    # neutral branch never references it.
    if skills_dir_is_shared(
            resolve_skills_targets(config, provider_config, agent_meta_root),
            provider):
        merged_vars.update({
            "GATE_NEUTRAL": "true",
            "GATE_ENFORCED": "false",
            "GATE_PARTIAL": "false",
            "GATE_ADVISORY": "false",
        })
        # Shared physical SKILL.md target: a provider-specific native ask-user
        # tool name must not leak into a file another provider reads. Force the
        # deterministic fallback-only directive (same determinism contract as
        # the gate bundle above).
        from .ask_user_render import neutral_ask_user_vars

        merged_vars.update(neutral_ask_user_vars(agent_meta_root))


def _render_one_skill_body(
    source,
    rule_stem: str,
    opts: dict,
    provider: str,
    merged_vars: dict,
    log: SyncLog,
    skill_metadata,
    skill_disable_model_invocation,
) -> str | None:
    """Render one lazily-routed rule as SKILL.md text, or None to skip."""
    from .skill_channel import build_skill_frontmatter

    if provider_opts_skip(opts, provider):
        return None
    # Same two flags the managed block checks before rendering its pointer.
    if not rule_opts_lazy_channel(opts):
        return None
    rel_source = f"rules/{source.layer}/{source.output_name}"
    content = source.read_text(encoding="utf-8")
    content = substitute(content, merged_vars, rel_source, log)
    content = strip_inactive_conditional_blocks(content, merged_vars, log=log)
    return build_skill_frontmatter(
        rule_stem, resolve_skill_description(opts, content), content,
        metadata=skill_metadata,
        disable_model_invocation=skill_disable_model_invocation,
    )


def sync_embedded_rule_files(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    variables: dict | None = None,
    *,
    provider: str,
    provider_config: dict | None = None,
    active_set,
):
    """Write non-embedded rules as separate SKILL.md files (issue #192 Phase 2).

    For providers WITHOUT a native rules_dir (``has_rules: false``) that
    declare a ``skills_dir``: rules flagged ``embed: false`` (or routed via
    ``channel: skill``) in rules-presets.yaml / project overrides are written
    to ``<skills_dir>/<rule-stem>/SKILL.md`` instead of only being embedded in
    the shared context file's managed block. The managed block renders a
    one-line pointer instead (see context.py::_build_managed_block), so rule
    content stays reachable while the always-on context shrinks (progressive
    disclosure, issues #192 + #540).

    Provider-agnostic: gated purely on the read-channel data (IC-15 Nr. 2 /
    IC-33, ``lib/rule_channels.lazy_skill_channel``): the provider reads no
    native rules directory but reads skills. ``has_rules`` alone no longer
    decides -- a provider that writes an unread rules directory (e.g. a
    ``rules_dir`` outside its read channels) still receives its lazy rules
    here. A no-op for native-rules providers (sync_rules() covers them) and
    for providers without a skills channel (the managed block then embeds the
    rules as fallback, no content loss).

    The bodies themselves come from :func:`render_skill_channel_bodies`
    (IC-5, #1427) so the writer and the shared-skills gate compare the same
    bytes; this function only writes them (:func:`write_skill_channel_text`)
    and runs the cleanup/index tail.
    """
    skills_dir_rel = _lazy_skill_target_rel(agent_meta_root, provider, provider_config)
    # Keep the historical no-op: a native-rules provider's skill bodies come
    # from sync_rules(), and running the cleanup tail here would delete them
    # (the renderer returns {} for it, so `now_managed` would be empty).
    if not skills_dir_rel:
        return

    sources = collect_rule_sources(
        agent_meta_root, config.get("platforms", []), config=config,
        project_root=project_root, log=log,
    )
    if not sources:
        return

    bodies = render_skill_channel_bodies(
        agent_meta_root, project_root, config, provider, provider_config,
        variables, log, active_set=active_set,
    )
    all_rule_stems = {Path(source.output_name).stem for source in sources}

    skills_target_dir = project_root / skills_dir_rel
    if not dry_run:
        skills_target_dir.mkdir(parents=True, exist_ok=True)

    now_managed_skill_rules: set[str] = set()
    for source in sources:
        rule_stem = Path(source.output_name).stem
        text = bodies.get(rule_stem)
        if text is None:
            continue
        src_label = f"rules/{source.layer}/{source.output_name}"
        now_managed_skill_rules.add(rule_stem)
        write_skill_channel_text(
            rule_stem, text, skills_target_dir, project_root, log, dry_run,
            src_label,
        )

    # channel: skill stale-cleanup + shared managed-index merge in skills_dir,
    # scoped to this caller's possible name-space (mirrors sync_rules()).
    # #1756: compact reference skills (IC-07) are owned by
    # context.sync_compact_reference_skills when active; exclude them from this
    # lazy-rule universe so we don't delete/forget-index them.
    reserved: set[str] = set()
    try:
        from .context_profile import context_profile_variables
        from .context import _COMPACT_PLATFORM_RULES, _shared_context_users
        from .rule_channels import lazy_skill_channel, provider_channel_caps
        shared_users = _shared_context_users(provider, provider_config, config)
        if context_profile_variables(config, provider, shared_users).get("CONTEXT_PROFILE_COMPACT") == "true":
            sharer_caps = provider_channel_caps(agent_meta_root, provider_config or {}, shared_users)
            if all(lazy_skill_channel(caps) for caps in sharer_caps.values()):
                reserved = {s for s, c in _COMPACT_PLATFORM_RULES.items() if c.get("reference_skill")} - now_managed_skill_rules
    except Exception:
        reserved = set()
    cleanup_stale_skill_channel_rules(
        skills_target_dir, project_root, all_rule_stems - reserved, now_managed_skill_rules,
        log, dry_run, "rule no longer routed to the separate-file channel",
    )
    write_skill_channel_managed_index(
        skills_target_dir, now_managed_skill_rules, dry_run, universe=all_rule_stems - reserved
    )


def sync_rules(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    platform_vars: dict | None = None,
    variables: dict | None = None,
    *,
    rules_dir: str | None = None,
    provider: str = "Claude",
    provider_config: dict | None = None,
    active_set,
) -> int:
    """Copy rule files from agent-meta/rules/ layers to <rules_dir>/ in the project.

    Layer priority (highest wins for same output filename):
      2-platform  >  1-generic  >  0-external

    Rule options (from resolve_rules()):
      alwaysApply: false  → prepend frontmatter (Continue only)
      gemini: skip        → skip rule entirely for Gemini provider
      channel: skill       → render to <skills_dir>/<rule-stem>/SKILL.md instead
                             of <rules_dir>/<rule-stem>.md (Claude + Opencode only,
                             see _SKILL_CHANNEL_PROVIDERS); unsupported providers
                             fall back to the normal rules_dir file, unchanged,
                             and the fallback is reported as an INFO note (#1593).

    Project rules in .claude/rules/ that are NOT from agent-meta are never touched.
    Stale agent-meta-managed rules (tracked in <rules_dir>/.agent-meta-managed) are removed.
    channel: skill rules share <skills_dir>/.agent-meta-managed with the external-skill
    sync (scripts/lib/skills.py) via merge-mode writes — see skill_channel.py.

    A foreign (unmanaged) target file of the same name is never overwritten
    (F-20, #1349): the rule is skipped for THIS provider only, an ERROR is
    recorded and the other providers keep writing. Returns the number of such
    provider errors (0 = clean); the caller aggregates the values across all
    providers and exits 1 when the sum is non-zero. ``--check`` exits 1 through
    the recorded ERROR in ``log.errors``.
    """
    prepared = _prepare_rules_sync(
        agent_meta_root=agent_meta_root, project_root=project_root,
        config=config, log=log, dry_run=dry_run,
        platform_vars=platform_vars, variables=variables, rules_dir=rules_dir,
        provider=provider, provider_config=provider_config, active_set=active_set,
    )
    if prepared is None:
        return 0
    return _run_rules_sync(*prepared)


def _resolve_rule_sync_capabilities(
    agent_meta_root: Path,
    config: dict,
    provider: str,
    pc: dict,
    provider_config: dict | None,
    log: SyncLog,
):
    """Resolve capability-driven rule options and SKILL discovery fields."""
    # IC-15 Nr. 3 / AC-14 (F-13): a provider whose native rule files require a
    # mandatory suffix (Copilot `.instructions.md`) and path-scoped frontmatter
    # declares this through data — `rules_required_suffix` (capability matrix)
    # and `rules_apply_to` (provider config); no provider-name branch.
    from .providers import load_provider_capabilities
    from .rule_channels import merged_caps

    caps = merged_caps(provider, provider_config or {provider: pc},
                       load_provider_capabilities(agent_meta_root))
    rules_required_suffix = _rules_required_suffix(caps)
    rules_apply_to = pc.get("rules_apply_to")
    # Issue #1532: `paths:` frontmatter is an opt-in capability. Default off
    # means the mapping is never even resolved -- output stays byte-identical.
    paths_enabled = rule_paths_enabled(caps)
    rule_paths = resolve_rule_paths(agent_meta_root, config) if paths_enabled else {}
    # Issue #1534: same opt-in contract for the SKILL.md discovery fields.
    skill_metadata, skill_disable_model_invocation = skill_discovery_fields(
        agent_meta_root, config, provider, log,
    )
    return (
        rules_required_suffix, rules_apply_to, paths_enabled, rule_paths,
        skill_metadata, skill_disable_model_invocation,
    )


def _prepare_rules_sync(
    *,
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    platform_vars: dict | None,
    variables: dict | None,
    rules_dir: str | None,
    provider: str,
    provider_config: dict | None,
    active_set,
):
    """Collect sources and build the loop context; None when there are none."""
    pc = (provider_config or {}).get(provider, {})
    merged_vars = _merged_rule_vars(
        agent_meta_root, project_root, config, provider, pc, variables,
        active_set=active_set, provider_config=provider_config,
    )

    platforms = config.get("platforms", [])
    sources = collect_rule_sources(
        agent_meta_root, platforms, config=config, project_root=project_root,
        log=log,
    )
    if not sources:
        return None

    rule_options = resolve_rules(config, agent_meta_root)
    (rules_required_suffix, rules_apply_to, paths_enabled, rule_paths,
     skill_metadata, skill_disable_model_invocation
     ) = _resolve_rule_sync_capabilities(
        agent_meta_root, config, provider, pc, provider_config, log,
    )

    target_dir = project_root / (rules_dir or CLAUDE_RULES_DIR)
    managed_index_path = target_dir / ".agent-meta-managed"

    # IC-01/IC-08 (R-06): route the index read through the shared helper so a
    # corrupt/unreadable index is fail-closed (warn + treat as empty) instead of
    # propagating and aborting the sync.
    previously_managed = _read_rules_managed_index(managed_index_path, log)

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    # channel: skill bookkeeping — computed once, outside the loop, so the
    # post-loop stale-cleanup below is correct even on a run where nothing
    # is currently flagged (e.g. rules-preset just switched away from a
    # preset that used channel: skill).
    all_rule_stems = {Path(source.output_name).stem for source in sources}
    supports_skill_channel = provider_supports_skill_channel(pc)
    skills_dir_rel = pc.get("skills_dir")
    skills_target_dir = (project_root / skills_dir_rel) if (skills_dir_rel and supports_skill_channel) else None

    context = _RuleSyncContext(
        agent_meta_root=agent_meta_root, project_root=project_root, config=config,
        log=log, dry_run=dry_run, provider=provider, pc=pc,
        provider_config=provider_config, merged_vars=merged_vars,
        platform_vars=platform_vars, target_dir=target_dir,
        rules_required_suffix=rules_required_suffix, rules_apply_to=rules_apply_to,
        paths_enabled=paths_enabled, rule_paths=rule_paths,
        skill_metadata=skill_metadata,
        skill_disable_model_invocation=skill_disable_model_invocation,
        skills_target_dir=skills_target_dir,
        previously_managed=previously_managed, now_managed=set(),
        now_managed_skill_rules=set(),
    )
    return sources, rule_options, context, managed_index_path, all_rule_stems


def _run_rules_sync(
    sources: list[RuleSource],
    rule_options: dict,
    context: _RuleSyncContext,
    managed_index_path: Path,
    all_rule_stems: set[str],
) -> int:
    """Process every collected source and run the cleanup/index tail."""
    available_cache: list = []

    def _available_skills() -> set:
        """Lazy-skill stems of this provider (computed once, only when a table needs it)."""
        return _cached_lazy_skill_stems(
            context.agent_meta_root, context.project_root, context.config,
            context.provider, context.pc, context.provider_config,
            available_cache,
        )

    ownership_errors = 0
    for source in sources:
        ownership_errors += _sync_rule_source(
            context, source, rule_options, _available_skills,
        )

    _finalize_rules_sync(
        context, managed_index_path, all_rule_stems,
    )
    return 1 if ownership_errors else 0


def _rules_required_suffix(caps: dict) -> str | None:
    """Return the non-empty required rule suffix from capabilities, else None."""
    rules_required_suffix = caps.get("rules_required_suffix")
    if not (isinstance(rules_required_suffix, str) and rules_required_suffix):
        return None
    return rules_required_suffix


def _read_rules_managed_index(managed_index_path: Path, log: SyncLog) -> set[str]:
    """Read the rules managed index, failing closed with a warning."""
    try:
        return read_managed_index(managed_index_path)
    except (OSError, UnicodeDecodeError) as exc:
        log.warning(
            f"rules: managed index '{managed_index_path}' is unreadable "
            f"({type(exc).__name__}: {exc}) — treating as empty (fail-closed); "
            f"non-tracked files are left untouched"
        )
        return set()


def _cached_lazy_skill_stems(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider: str,
    pc: dict,
    provider_config: dict | None,
    cache: list,
) -> set:
    """Compute lazy-skill stems once per sync on first table inspection."""
    if not cache:
        from .providers import load_provider_capabilities
        from .rule_channels import merged_caps

        caps = merged_caps(provider, provider_config or {provider: pc},
                           load_provider_capabilities(agent_meta_root))
        cache.append(
            lazy_skill_stems(agent_meta_root, project_root, config, provider, caps))
    return cache[0]


@dataclass
class _RuleSyncContext:
    """Loop-invariant state shared by the sync_rules helpers."""

    agent_meta_root: Path
    project_root: Path
    config: dict
    log: SyncLog
    dry_run: bool
    provider: str
    pc: dict
    provider_config: dict | None
    merged_vars: dict
    platform_vars: dict | None
    target_dir: Path
    rules_required_suffix: str | None
    rules_apply_to: object
    paths_enabled: bool
    rule_paths: dict
    skill_metadata: object
    skill_disable_model_invocation: object
    skills_target_dir: Path | None
    previously_managed: set[str]
    now_managed: set[str]
    now_managed_skill_rules: set[str]


def _sync_rule_source(
    ctx: _RuleSyncContext,
    source: RuleSource,
    rule_options: dict,
    available_skills,
) -> int:
    """Process one rule source; return 1 on a foreign-target ownership error."""
    rule_stem = Path(source.output_name).stem
    opts = rule_options.get(rule_stem, {})
    target_name = _rule_target_name(source, ctx.rules_required_suffix)

    # Provider-aware: skip rule entirely when the rule opts out for this
    # provider (`<provider-lowercase>: skip` in rules-presets.yaml), issue #735.
    if provider_opts_skip(opts, ctx.provider):
        ctx.log.skip(str((ctx.target_dir / target_name).relative_to(ctx.project_root)),
                     f"rules-preset: {ctx.provider.lower()}: skip for '{rule_stem}'")
        return 0

    source_content, rel_source = _render_rule_source_content(source, ctx)
    src_label = rel_source

    # IC-15 Nr. 12: lazy-skill tables list only skills this sync writes for
    # the provider; a table without any existing skill drops the rule
    # (stale cleanup below removes a previously written copy). A PROJECT
    # rule is never dropped: its content is user-owned, so the original
    # stays embedded and a warning names the unresolvable table (F-15).
    if has_skill_table(source_content):
        filtered = filter_skill_tables(source_content, available_skills())
        if filtered is None:
            if source.layer == "3-project":
                ctx.log.warning(
                    f"project-rule '{rule_stem}': lazy-skill table names no "
                    f"existing skill for {ctx.provider} -- keeping the original "
                    f"content"
                )
            else:
                ctx.log.skip(str((ctx.target_dir / target_name).relative_to(ctx.project_root)),
                             "lazy-skill table names no existing skill for this provider")
                return 0
        else:
            source_content = filtered

    # channel: skill — render into skills_dir instead of rules_dir, for
    # providers with real Skill lazy-loading support. Deliberately NOT
    # added to `now_managed` (rules_dir index): if this rule previously
    # rendered as a plain rules_dir file (preset changed since), the
    # normal stale-cleanup below removes that old copy automatically.
    if opts.get("channel") == "skill" and ctx.skills_target_dir is not None:
        ctx.now_managed_skill_rules.add(rule_stem)
        write_skill_channel_rule(
            rule_stem, source_content, opts, ctx.skills_target_dir,
            ctx.project_root, ctx.log, ctx.dry_run, src_label,
            metadata=ctx.skill_metadata,
            disable_model_invocation=ctx.skill_disable_model_invocation,
        )
        return 0
    if opts.get("channel") == "skill":
        # Explicit, not silent (issue #1593): this provider has no lazy skills
        # channel, so the documented fallback writes the native rule file. The
        # note names the fallback so a preset that cannot take effect is
        # visible in the sync report.
        ctx.log.note(
            str((ctx.target_dir / target_name).relative_to(ctx.project_root)),
            f"channel: skill unsupported for {ctx.provider} — "
            f"falling back to the native rule file",
        )

    target_path = safe_path(ctx.target_dir, target_name)
    return _sync_native_rule_target(
        ctx, source, rule_stem, opts, target_name, target_path,
        source_content, rel_source, src_label,
    )


def _rule_target_name(source: RuleSource, rules_required_suffix: str | None) -> str:
    """Native target filename, honouring a required suffix in place of .md."""
    # Native rule files may require a mandatory suffix that replaces the
    # default `.md` (Copilot `.instructions.md`, IC-15 Nr. 3 / AC-14).
    target_name = source.output_name
    if rules_required_suffix and source.output_name.endswith(".md"):
        target_name = source.output_name[: -len(".md")] + rules_required_suffix
    return target_name


def _render_rule_source_content(
    source: RuleSource, ctx: _RuleSyncContext,
) -> tuple[str, str]:
    """Read and substitute one rule source; return (content, rel_source)."""
    from .platform import substitute_platform

    rel_source = f"rules/{source.layer}/{source.output_name}"
    content = source.read_text(encoding="utf-8")
    content = substitute(content, ctx.merged_vars, rel_source, ctx.log)
    content = strip_inactive_conditional_blocks(content, ctx.merged_vars, log=ctx.log)
    if ctx.platform_vars is not None:
        content = substitute_platform(content, ctx.platform_vars, rel_source, ctx.log)
    return content, rel_source


def _sync_native_rule_target(
    ctx: _RuleSyncContext,
    source: RuleSource,
    rule_stem: str,
    opts: dict,
    target_name: str,
    target_path: Path,
    source_content: str,
    rel_source: str,
    src_label: str,
) -> int:
    """Write one native rule file, honouring foreign-target ownership."""
    # F-20 (#1349): a target file this run does not own is never
    # overwritten. Ownership is the managed index read above -- a file
    # that exists but is not tracked there belongs to the project/user.
    # ERROR + skip for THIS provider only; the caller aggregates the
    # returned code across providers and exits 1 at the end.
    if target_path.exists() and target_name not in ctx.previously_managed:
        rel_out = str(target_path.relative_to(ctx.project_root))
        ctx.log.error(
            rel_out,
            f"foreign file exists and is not managed -- rule '{rule_stem}' "
            f"is skipped for {ctx.provider} and never overwritten",
        )
        ctx.log.skip(rel_out, "foreign target file in provider rules directory")
        return 1

    source_content = _apply_native_rule_frontmatter(
        ctx, opts, source_content, rule_stem, target_path,
    )
    rel_out = str(target_path.relative_to(ctx.project_root))
    ctx.now_managed.add(target_name)
    if write_checked(target_path, source_content, ctx.log, rel_source,
                     dry_run=ctx.dry_run):
        ctx.log.action("COPY", rel_out, src_label)
    else:
        ctx.log.note_unchanged(rel_out)
    return 0


def _apply_native_rule_frontmatter(
    ctx: _RuleSyncContext,
    opts: dict,
    source_content: str,
    rule_stem: str,
    target_path: Path,
) -> str:
    """Apply the optional capability-driven native rule frontmatter blocks."""
    source_content = _apply_always_apply_capability(ctx, opts, source_content, target_path)
    source_content = _apply_required_suffix_frontmatter(ctx, opts, source_content)
    return _apply_rule_paths_frontmatter(ctx, rule_stem, source_content)


def _apply_always_apply_capability(
    ctx: _RuleSyncContext, opts: dict, source_content: str, target_path: Path,
) -> str:
    # IC-15 Nr. 10 / AC-10 (F-14): a provider that declares the
    # `rules-always-apply` capability (only Continue honours the flag)
    # reads its native rule files in full unless they opt out — study
    # §3.8 measured 18,591 B always active (28 % of the local template
    # window). Capability-driven (no provider literal): every rule file
    # written to such a rules_dir gets `alwaysApply: false` + a
    # `description` so the runtime lazy-loads it (model-decision) instead
    # of pushing the whole set into every request. An explicit
    # `alwaysApply: true` preset override still forces always-on.
    if (provider_has_capability(ctx.pc, "rules-always-apply")
            and opts.get("alwaysApply") is not True):
        description = resolve_skill_description(opts, source_content)
        source_content = _build_always_apply_frontmatter(source_content, description)
        ctx.log.note(str(target_path.relative_to(ctx.project_root)),
                     "alwaysApply: false + description (rules-always-apply capability)")
    return source_content


def _apply_required_suffix_frontmatter(
    ctx: _RuleSyncContext, opts: dict, source_content: str,
) -> str:
    # IC-15 Nr. 3 / AC-14: native rule-file frontmatter a provider requires
    # to read the file (Copilot `.instructions.md`: applyTo + description).
    if not ctx.rules_required_suffix:
        return source_content
    required_keys: dict[str, str] = {}
    if isinstance(ctx.rules_apply_to, str) and ctx.rules_apply_to:
        required_keys["applyTo"] = _yaml_quote(ctx.rules_apply_to)
    description = resolve_skill_description(opts, source_content)
    if description:
        required_keys["description"] = _yaml_quote(description)
    return _build_rule_frontmatter(source_content, required_keys)


def _apply_rule_paths_frontmatter(
    ctx: _RuleSyncContext, rule_stem: str, source_content: str,
) -> str:
    # Issue #1532: path-scoped rule files. Only a provider that opted in
    # via `rule-paths-frontmatter` gets `paths:`; a rule without a
    # declared glob list stays always-loaded (no key, no behavior change).
    if not ctx.paths_enabled:
        return source_content
    rule_path_globs = ctx.rule_paths.get(rule_stem)
    if rule_path_globs:
        source_content = _build_paths_frontmatter(
            source_content, rule_path_globs)
    return source_content


def _finalize_rules_sync(
    ctx: _RuleSyncContext, managed_index_path: Path, all_rule_stems: set[str],
) -> None:
    """Run stale cleanup and managed-index writes after processing all rules."""
    target_dir = ctx.target_dir
    log = ctx.log
    dry_run = ctx.dry_run
    # Remove stale managed rules no longer in current sources.
    # speech-mode.md is owned by sync_speech_mode (speech/ layer), not the rules/
    # hierarchy — never treat it as stale here or it gets deleted and recreated
    # on every sync (infinite drift); exclude it before calling the helper.
    # IC-01/IC-08 (R-06): deletion routed through cleanup_stale_managed_files
    # (fail-soft per file, byte-identical DELETE log line).
    cleanup_stale_managed_files(
        target_dir, ctx.project_root,
        ctx.previously_managed - {SPEECH_RULE_FILENAME}, ctx.now_managed,
        log, dry_run, "rule removed from agent-meta sources",
    )

    # channel: skill stale-cleanup + shared managed-index merge in skills_dir.
    # Scoped to `all_rule_stems` (this caller's full possible name-space) so
    # entries owned by the external-skill sync (scripts/lib/skills.py) in the
    # same shared index are never touched.
    if ctx.skills_target_dir is not None:
        cleanup_stale_skill_channel_rules(
            ctx.skills_target_dir, ctx.project_root, all_rule_stems,
            ctx.now_managed_skill_rules, log, dry_run,
            "rule no longer routed to channel: skill",
        )
        write_skill_channel_managed_index(
            ctx.skills_target_dir, ctx.now_managed_skill_rules, dry_run,
            universe=all_rule_stems,
        )

    # OQ-4/IC-08: the managed index is written unconditionally after cleanup
    # (including the empty set), so a removed preset/rule can no longer strand
    # a stale index entry. write_managed_index() is a no-op only for dry_run.
    write_managed_index(managed_index_path, ctx.now_managed, dry_run)


def speech_mode_error(agent_meta_root: Path, config: dict) -> Optional[str]:
    """Return an error message if 'speech-mode' is not a known speech/<mode>.md stem (#1688)."""
    mode = config.get("speech-mode", "full")
    speech_dir = agent_meta_root / SPEECH_DIR
    known = sorted(p.stem for p in speech_dir.glob("*.md")) if speech_dir.is_dir() else []
    if isinstance(mode, str) and (mode == "full" or mode in known):
        return None
    return (f"speech-mode {mode!r} is invalid (must be a string, one of: "
            f"{', '.join(sorted(set(known) | {'full'}))}); note YAML parses off/no as false")


def load_speech_rule_text(agent_meta_root: Path, config: dict, log: SyncLog) -> Optional[str]:
    """Return speech/<mode>.md content; None for mode 'full' or a missing source (warned)."""
    mode = config.get("speech-mode", "full")
    if mode == "full":
        return None
    try:
        source_path = safe_path(agent_meta_root / SPEECH_DIR, f"{mode}.md")
    except ValueError as exc:
        log.warning(f"speech-mode '{mode}': unsafe path — skipping ({exc})")
        return None
    if not source_path.exists():
        log.warning(f"speech-mode '{mode}': source file not found at {source_path} — skipping")
        return None
    return source_path.read_text(encoding="utf-8")


def sync_speech_mode(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    rules_dir: str | None = None,
    provider_config: Optional[dict] = None,
):
    """Copy speech/<mode>.md to .claude/rules/speech-mode.md.

    - 'full' (default): removes any existing speech-mode rule (no rule = default behavior).
    - Any other mode: copies speech/<mode>.md as .claude/rules/speech-mode.md.

    The rule is tracked in .claude/rules/.agent-meta-managed so stale entries are
    cleaned up by sync_rules on the next run. We also handle it directly here for
    the 'full' -> 'full' no-op and 'full' -> remove transition.
    """
    mode = config.get("speech-mode", "full")
    # has_rules:false providers get the embed channel (context.py); never touch the
    # rules dir for them, so no CLAUDE_RULES_DIR fallback and no cleanup (#1300).
    if provider_config is not None and not provider_config.get("has_rules", False):
        return
    target_dir = project_root / (rules_dir or CLAUDE_RULES_DIR)
    target_path = target_dir / SPEECH_RULE_FILENAME
    managed_index_path = target_dir / ".agent-meta-managed"

    if mode == "full":
        if target_path.exists():
            log.action("DELETE", str(target_path.relative_to(project_root)),
                       "speech-mode is 'full' — no rule needed")
            if dry_run:
                # #1475: model the removal, so a measuring caller sees the file
                # leave the would-be state instead of it silently staying in.
                from .io import record_pending_removal  # noqa: PLC0415 - cycle

                record_pending_removal(target_path)
            else:
                target_path.unlink()
        else:
            log.skip(str(target_path.relative_to(project_root)),
                     "speech-mode is 'full' — no rule needed")
        if dry_run:
            # #1475/C5: the index the run would leave behind. Overlay-first:
            # sync_rules recorded its own would-be index earlier in this run, and
            # re-reading the on-disk index here would drop every pending entry.
            lines = _speech_index_lines(managed_index_path)
            remaining = [line for line in lines if line != SPEECH_RULE_FILENAME]
            from .io import record_pending  # noqa: PLC0415 - cycle

            record_pending(managed_index_path,
                           "\n".join(remaining) + ("\n" if remaining else ""))
        elif managed_index_path.exists():
            lines = _speech_index_lines(managed_index_path)
            remaining = [line for line in lines if line != SPEECH_RULE_FILENAME]
            _write_speech_index(
                managed_index_path,
                "\n".join(remaining) + ("\n" if remaining else ""),
                log,
            )
        return

    source_content = load_speech_rule_text(agent_meta_root, config, log)
    if source_content is None:
        # #1688: unusable mode must not leave a stale generated rule behind.
        if target_path.exists():
            log.action("DELETE", str(target_path.relative_to(project_root)),
                       f"speech-mode {mode!r} unusable — removing stale rule")
            if dry_run:
                from .io import record_pending_removal  # noqa: PLC0415 - cycle

                record_pending_removal(target_path)
            else:
                target_path.unlink()
        return
    rel_out = str(target_path.relative_to(project_root))
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
    if write_checked(target_path, source_content, log, f"speech/{mode}.md", dry_run=dry_run):
        log.action("COPY", rel_out, f"speech/{mode}.md")
    else:
        log.note_unchanged(rel_out)

    if dry_run:
        # #1475/C5: a created speech-mode rule must also be listed by the
        # would-be index -- that is what makes it visible to a measuring run in
        # a tree-less checkout, where there is no on-disk index to union with.
        currently_managed = _speech_index_lines(managed_index_path)
        if SPEECH_RULE_FILENAME not in currently_managed:
            currently_managed.append(SPEECH_RULE_FILENAME)
        from .io import record_pending  # noqa: PLC0415 - cycle

        record_pending(managed_index_path,
                       "\n".join(sorted(currently_managed)) + "\n")
    else:
        currently_managed = _speech_index_lines(managed_index_path)
        if SPEECH_RULE_FILENAME not in currently_managed:
            currently_managed.append(SPEECH_RULE_FILENAME)
            _write_speech_index(
                managed_index_path,
                "\n".join(sorted(currently_managed)) + "\n",
                log,
            )


def _write_speech_index(managed_index_path: Path, text: str, log: SyncLog) -> None:
    """Write the rules managed index atomically; fail-soft on OSError."""
    try:
        write_atomic(managed_index_path, text)
    except OSError as exc:
        log.warning(
            f"speech-mode: managed index {managed_index_path} not written: "
            f"{type(exc).__name__}: {exc}"
        )


def _speech_index_lines(managed_index_path: Path) -> list[str]:
    """Non-empty lines of a rules managed index, honouring a dry-run overlay.

    The overlay's would-be text wins over the on-disk file (#1475/C5): within
    one measuring run ``sync_rules`` records the index it would write before
    this function appends ``speech-mode.md``, and reading the unchanged on-disk
    index would drop every one of those pending entries.
    """
    from .io import dry_run_pending_text  # noqa: PLC0415 - avoids a cycle

    text = dry_run_pending_text(managed_index_path)
    if text is None:
        if not managed_index_path.exists():
            return []
        text = managed_index_path.read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def create_rule(
    project_root: Path,
    name: str,
    log: SyncLog,
    dry_run: bool,
):
    """Create .claude/rules/<name>.md as an empty template (never overwrites)."""
    if not name.endswith(".md"):
        name = f"{name}.md"
    target_path = safe_path(project_root, CLAUDE_RULES_DIR, name)

    if target_path.exists():
        log.skip(str(target_path.relative_to(project_root)),
                 "rule already exists — edit it manually")
        return

    content = f"""\
# {Path(name).stem.replace('-', ' ').replace('_', ' ').title()}

<!-- This file lives in .claude/rules/ and is automatically loaded into every agent context. -->
<!-- Add project-specific rules, policies, and conventions here. -->

"""
    log.action("CREATE", str(target_path.relative_to(project_root)),
               f"--create-rule {name}")
    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content, encoding="utf-8")
