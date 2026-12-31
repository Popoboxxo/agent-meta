"""Frontmatter parsing, field injection, and agent-source discovery.

Neutral, cycle-free bottom layer of the agent pipeline (Issue #561 split of the
former agents.py). Contains only pure YAML-frontmatter parsing/manipulation, the
agent-directory layer constants, and filesystem discovery of agent source files
(collect_sources). Depends solely on the stdlib + optional PyYAML — it must
never import config/agents/provider_transform/agent_sync/mcp/rules/skills/viz,
which is what keeps the scripts/lib dependency graph acyclic (Issue #565).
"""
from __future__ import annotations

import re
import sys
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
from functools import lru_cache
from pathlib import Path

from .io import yaml_safe_load

# Role discovery lives in its own leaf module (#820, IC-1) so every consumer
# shares one implementation; it imports nothing from this package.
from .discovery import (
    MAX_DEPTH,
    ProjectRoleError,
    iter_project_role_templates,
    iter_role_templates,
)
from .project_roles import load_project_roles

if TYPE_CHECKING:
    from .log import SyncLog

try:
    import yaml as _yaml
    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False

AGENTS_DIR = "agents"

GENERIC_DIR = "1-generic"

PLATFORM_DIR = "2-platform"

PROJECT_DIR = "3-project"

EXTERNAL_DIR = "0-external"

SKILL_WRAPPER = "_skill-wrapper.md"

EXT_SUFFIX = "-ext"

# Neutral field name for the optional `reference_standards` agent-frontmatter
# field (SPEC-REFERENCE-STANDARDS-2026-09-15, IC-01). Single source of truth
# for the accessor, the quiet-strip set and the consistency check.
REFERENCE_STANDARDS_FIELD: str = "reference_standards"

# Fields that are stripped quietly: they never appear in the
# `agent-meta-provenance` comment either (SPEC-REFERENCE-STANDARDS-2026-09-15,
# IC-04). The values stay findable in the template source, so no consumer in a
# generated file needs them.
FRONTMATTER_QUIET_STRIP_FIELDS: frozenset[str] = frozenset({REFERENCE_STANDARDS_FIELD})

# Generic templates that are real files but are intentionally never
# instantiated as a standalone role -- they exist only as an `extends:`/
# `based-on:` base for other roles (e.g. the five 2-platform *-expert
# overrides extend provider-expert.md). Excluded from collect_sources() so
# they never appear in AGENT_TABLE/AGENT_HINTS, get synced, or raise the
# misleading "Role 'provider-expert' ... not in ROLE_MAP" warning on every
# sync (issue #736). Lives here (the cycle-free discovery layer) so every
# consumer -- and config_audit -- shares one definition.
WRAPPER_TEMPLATES: frozenset[str] = frozenset({"provider-expert"})

PROVIDER_TOOLS_CONFIG = "config/provider-tools.yaml"

# Cache keyed by resolved agent-meta root; ``None`` means "reset" (tests).
_provider_tools_cache: dict[str, dict] | None = None

def load_provider_tools_config(agent_meta_root: Path) -> dict:
    """Load config/provider-tools.yaml. Returns empty dict if unavailable.

    Results are cached per resolved root, so a (possibly empty) result for one
    root never leaks into a lookup for another.
    """
    global _provider_tools_cache
    if _provider_tools_cache is None:
        _provider_tools_cache = {}
    try:
        key = str(Path(agent_meta_root).resolve())
    except Exception:  # noqa: BLE001
        key = str(agent_meta_root)
    if key in _provider_tools_cache:
        return _provider_tools_cache[key]
    result: dict = {}
    try:
        config_path = Path(agent_meta_root) / PROVIDER_TOOLS_CONFIG
        if config_path.exists() and _YAML_AVAILABLE:
            with open(config_path, encoding="utf-8") as f:
                result = yaml_safe_load(f) or {}
    except Exception:  # noqa: BLE001
        result = {}
    _provider_tools_cache[key] = result
    return result

def _fm_inner(fm_block: str) -> str:
    """Strip the surrounding ``---`` delimiters from a frontmatter block.

    Shared by every consumer of :func:`_split_frontmatter` output that needs
    the raw inner YAML text for ``yaml.safe_load`` — previously duplicated
    verbatim in `_update_frontmatter_dict` and `_parse_frontmatter_yaml`
    (Issue #473 dedup).
    """
    inner = re.sub(r"^---\n?", "", fm_block)
    return re.sub(r"\n?---\s*$", "", inner)


def _update_frontmatter_dict(content: str, updates: dict, removes: list | None = None) -> str:
    """Update YAML frontmatter fields in content using PyYAML.

    If PyYAML is available, splits content into frontmatter and body,
    parses frontmatter, updates fields, removes specified fields,
    serializes back to YAML and rejoins the body.
    """
    if not _YAML_AVAILABLE:
        return content

    fm_block, body = _split_frontmatter(content)
    if fm_block:
        inner = _fm_inner(fm_block)
        try:
            fm_dict = yaml_safe_load(inner)
        except _yaml.YAMLError as exc:
            # Rewriting would drop every existing field (#1155): keep it as is.
            print(f"  !  frontmatter is not valid YAML, left unchanged ({type(exc).__name__})",
                  file=sys.stderr)
            return content
        if fm_dict is None:
            fm_dict = {}
        elif not isinstance(fm_dict, dict):
            print(f"  !  frontmatter not a valid YAML mapping, left unchanged ({type(fm_dict).__name__})",
                  file=sys.stderr)
            return content
    else:
        fm_dict = {}
        body = content

    # Apply updates
    for k, v in updates.items():
        if v is not None:
            fm_dict[k] = v
        else:
            fm_dict.pop(k, None)

    # Apply removes
    if removes:
        for k in removes:
            fm_dict.pop(k, None)

    try:
        new_fm_inner = _yaml.dump(fm_dict, allow_unicode=True, default_flow_style=False,
                                  sort_keys=False).rstrip("\n")
        new_fm_block = f"---\n{new_fm_inner}\n---"
        if body.startswith("\n"):
            return new_fm_block + body
        return new_fm_block + "\n" + body
    except _yaml.YAMLError:
        return content

def _insert_after_frontmatter(content: str, comment: str) -> str:
    """Insert `comment` as the first line of the body, right after the
    closing frontmatter '---'. No-op (returns content unchanged) if no
    frontmatter block is found."""
    fm_block, body = _split_frontmatter(content)
    if not fm_block:
        return content
    return f"{fm_block}\n{comment}{body}"

def extract_frontmatter_field(content: str, field: str) -> str | None:
    """Extract a YAML frontmatter field value.

    Uses PyYAML if available; falls back to regex.
    """
    if _YAML_AVAILABLE:
        fm = _parse_frontmatter_yaml(content)
        val = fm.get(field)
        if val is not None:
            if isinstance(val, (str, type(None))):
                return val
            return str(val)

    # Scan only the frontmatter block: a body line that merely looks like the
    # field (e.g. a fenced example) must never be read as metadata. Content
    # without any frontmatter has no fields to return.
    fm_block, _body = _split_frontmatter(content)
    if not fm_block:
        return None
    search_text = fm_block

    # First try: quoted value that may span multiple lines (YAML block scalar after yaml.dump)
    # Matches: field: "...\n  ..." collecting continuation lines indented with 2+ spaces
    multi = re.search(
        rf'^{re.escape(field)}:\s+"((?:[^"\\]|\\.|\n  )*)"',
        search_text, flags=re.MULTILINE,
    )
    if multi:
        val = multi.group(1).replace('\n  ', ' ').strip()
        return val if val else None

    # Second try: single-line (quoted or unquoted)
    single = re.search(
        rf"^{re.escape(field)}:\s*['\"]?([^'\"\n]+)['\"]?\s*$",
        search_text, flags=re.MULTILINE,
    )
    return single.group(1).strip() if single else None

def append_frontmatter_tools(content: str, extra_tools: list[str]) -> str:
    """Append extra_tools to the frontmatter `tools` list, preserving order.

    No-op when there is nothing to add or when the template grants `*`
    (a wildcard already covers every tool).
    """
    if not extra_tools:
        return content
    fm = _parse_frontmatter_yaml(content)
    current = fm.get("tools")
    if current is None:
        return content
    if isinstance(current, str):
        if current.strip() == "*":
            return content
        current = [t for t in re.split(r"[,\s]+", current) if t]
    elif isinstance(current, (list, tuple)):
        if "*" in current:
            return content
        current = list(current)
    else:
        return content
    merged = list(current) + [t for t in extra_tools if t not in current]
    if merged == list(current):
        return content
    return _update_frontmatter_dict(content, {"tools": merged})

def is_deprecated_template(content: str) -> bool:
    """Return True if the template frontmatter declares `deprecated: true`.

    A template is deprecated only when the field is explicitly truthy. Absent
    field or any other value (False, missing) means the template is active
    (backward-compatible default: not deprecated).
    """
    if _YAML_AVAILABLE:
        fm = _parse_frontmatter_yaml(content)
        return fm.get("deprecated") is True

    # Regex fallback when PyYAML is unavailable: match `deprecated: true`
    # (case-insensitive value), allowing optional surrounding quotes.
    match = re.search(
        r"^deprecated:\s*['\"]?(true)['\"]?\s*$",
        content, flags=re.MULTILINE | re.IGNORECASE,
    )
    return match is not None

def _quiet_field_set(quiet_fields: frozenset[str] | None) -> frozenset[str]:
    """Normalise the quiet-strip parameter (fail-safe, never raises).

    ``None`` -> ``FRONTMATTER_QUIET_STRIP_FIELDS``; a real set/frozenset is
    used as-is; any other type (e.g. a list) falls back to an empty set, i.e.
    the regular loud provenance path (AC-07).
    """
    if quiet_fields is None:
        return FRONTMATTER_QUIET_STRIP_FIELDS
    if isinstance(quiet_fields, frozenset):
        return quiet_fields
    if isinstance(quiet_fields, set):
        return frozenset(quiet_fields)
    return frozenset()

def build_frontmatter(content: str, name: str, description: str,
                      generated_from: str | None = None,
                      strip_fields: list[str] | None = None,
                      quiet_fields: frozenset[str] | None = None) -> str:
    """Replace name and description in YAML frontmatter.

    Preserves existing version/based-on fields.
    Emits generated-from field for template traceability.

    strip_fields: frontmatter keys to omit for providers with strict schema
    validation that reject fields outside their own agent-definition schema
    (issue #505 — e.g. a strict validation layer in front of an Opencode-
    shaped agent format rejecting agent-meta's own `version`/`prompt_mode`/
    `generated-from` bookkeeping fields). Their pre-strip values (including
    the `generated_from` this call would otherwise have written) are
    preserved in an `agent-meta-provenance` HTML comment right after the
    frontmatter, so traceability and version-bump enforcement (Hard
    Invariant #2) survive the strip. A field absent from the source is
    silently skipped, not fabricated into the comment.

    quiet_fields: keys that are stripped but must NOT be named in the
    provenance comment (IC-04). ``None`` uses the default
    ``FRONTMATTER_QUIET_STRIP_FIELDS``; a non-set value falls back to the
    regular loud path. Without this parameter the output is byte-identical to
    before.
    """
    provenance_comment = None
    if strip_fields:
        quiet = _quiet_field_set(quiet_fields)
        existing_fm = _parse_frontmatter_yaml(content)
        preserved = {
            k: existing_fm[k]
            for k in strip_fields
            if k in existing_fm and k not in quiet
        }
        if (
            generated_from
            and "generated-from" in strip_fields
            and "generated-from" not in quiet
        ):
            preserved["generated-from"] = generated_from
        if preserved:
            pairs = " ".join(f"{k}={v}" for k, v in preserved.items())
            provenance_comment = f"<!-- agent-meta-provenance: {pairs} -->"

    if _YAML_AVAILABLE:
        removes = []
        updates = {"name": name, "description": description}
        if generated_from:
            updates["generated-from"] = generated_from
        else:
            removes.extend(["generated-from", "generated_from"])
        # D15: drop a redundant `hint` when it is identical to the description.
        # `hint` and `description` come from different template fields but often
        # carry the same text, wasting tokens in every generated agent file. The
        # AGENT_HINTS table is built from the source templates (build_agent_hints),
        # not from generated files, so dropping the duplicate here loses nothing.
        existing_hint = _parse_frontmatter_yaml(content).get("hint")
        if isinstance(existing_hint, str) and existing_hint.strip() == (description or "").strip():
            removes.append("hint")
        if strip_fields:
            removes.extend(strip_fields)
        result = _update_frontmatter_dict(
            content,
            updates=updates,
            removes=removes,
        )
        if provenance_comment:
            result = _insert_after_frontmatter(result, provenance_comment)
        return result

    content = re.sub(
        r"(^---\n.*?^name:\s*)(.+?)(\n)",
        lambda m: f"{m.group(1)}{name}{m.group(3)}",
        content, count=1, flags=re.MULTILINE | re.DOTALL,
    )
    content = re.sub(
        r"(^description:\s*\")(.+?)(\"\n)",
        lambda m: f'{m.group(1)}{description}{m.group(3)}',
        content, count=1, flags=re.MULTILINE,
    )
    # Update or remove generated-from field
    if generated_from:
        if re.search(r'^generated-from:', content, flags=re.MULTILINE):
            content = re.sub(
                r'^generated-from:.*$',
                # Function replacement: dynamic values must never be passed
                # as a raw re.sub replacement string (#674 escape-safety).
                lambda m: f'generated-from: {generated_from}',
                content, count=1, flags=re.MULTILINE,
            )
        else:
            content = re.sub(
                r'(^name:.*\n)',
                lambda m: f'{m.group(1)}generated-from: {generated_from}\n',
                content, count=1, flags=re.MULTILINE,
            )
    else:
        content = re.sub(
            r'^generated-from:.*\n',
            '',
            content, flags=re.MULTILINE,
        )
    return content

def inject_permission_mode_field(content: str, permission_mode: str) -> str:
    """Insert or update the permissionMode: field in YAML frontmatter.

    If permission_mode is empty, removes any existing permissionMode: field.
    If set, inserts/updates after the memory: line (or model: or name: as fallback).
    """
    if _YAML_AVAILABLE:
        if not permission_mode:
            return _update_frontmatter_dict(content, {}, removes=["permissionMode"])
        return _update_frontmatter_dict(content, {"permissionMode": permission_mode})

    if not permission_mode:
        content = re.sub(r"^permissionMode:.*\n", "", content, count=1, flags=re.MULTILINE)
        return content

    if re.search(r"^permissionMode:", content, flags=re.MULTILINE):
        return re.sub(
            r"^permissionMode:.*$",
            # Function replacement keeps dynamic values verbatim (#674).
            lambda m: f"permissionMode: {permission_mode}",
            content, count=1, flags=re.MULTILINE,
        )

    # Insert after memory: if present, else after model:, else after name:
    if re.search(r"^memory:", content, flags=re.MULTILINE):
        anchor = r"^memory:.*$"
    elif re.search(r"^model:", content, flags=re.MULTILINE):
        anchor = r"^model:.*$"
    else:
        anchor = r"^name:.*$"

    return re.sub(
        rf"({anchor}\n)",
        lambda m: f"{m.group(1)}permissionMode: {permission_mode}\n",
        content, count=1, flags=re.MULTILINE,
    )

def inject_memory_field(content: str, memory: str) -> str:
    """Insert or update the memory: field in YAML frontmatter.

    If memory is empty, removes any existing memory: field.
    If memory is set, inserts/updates after the model: line (or name: if no model:).
    """
    if _YAML_AVAILABLE:
        if not memory:
            return _update_frontmatter_dict(content, {}, removes=["memory"])
        return _update_frontmatter_dict(content, {"memory": memory})

    if not memory:
        content = re.sub(r"^memory:.*\n", "", content, count=1, flags=re.MULTILINE)
        return content

    # Update existing memory: field
    if re.search(r"^memory:", content, flags=re.MULTILINE):
        return re.sub(
            r"^memory:.*$",
            # Function replacement keeps dynamic values verbatim (#674).
            lambda m: f"memory: {memory}",
            content, count=1, flags=re.MULTILINE,
        )

    # Insert after model: if present, else after name:
    anchor = r"^model:.*$" if re.search(r"^model:", content, flags=re.MULTILINE) else r"^name:.*$"
    return re.sub(
        rf"({anchor}\n)",
        lambda m: f"{m.group(1)}memory: {memory}\n",
        content, count=1, flags=re.MULTILINE,
    )

def inject_model_field(content: str, model: str) -> str:
    """Insert or update the model: field in YAML frontmatter.

    If model is empty, removes any existing model: field (clean slate).
    If model is set, inserts/updates after the name: line.
    """
    if _YAML_AVAILABLE:
        if not model:
            return _update_frontmatter_dict(content, {}, removes=["model"])
        return _update_frontmatter_dict(content, {"model": model})

    if not model:
        # Remove existing model: field if present
        content = re.sub(r"^model:.*\n", "", content, count=1, flags=re.MULTILINE)
        return content

    # Update existing model: field
    if re.search(r"^model:", content, flags=re.MULTILINE):
        return re.sub(
            r"^model:.*$",
            # Function replacement keeps dynamic values verbatim (#674).
            lambda m: f"model: {model}",
            content, count=1, flags=re.MULTILINE,
        )

    # Insert after name: line
    return re.sub(
        r"(^name:.*\n)",
        lambda m: f"{m.group(1)}model: {model}\n",
        content, count=1, flags=re.MULTILINE,
    )

def target_filename(role: str, role_map: dict, ext: str = ".md") -> str | None:
    """Return the output filename for a role, or None if not in role_map.

    ext: output file extension. Callers writing a provider's agent files
    pass the provider's ``agent_ext`` config value (default ``.md``); a
    provider with a native non-Markdown agent format (Codex: ``.toml``)
    thereby gets its files named ``<name>.toml``.
    """
    name = role_map.get(role)
    return (name + ext) if name else None

def ext_target_filename(role: str, prefix: str) -> str:
    """Extension file name: <prefix>-<role>-ext.md (or <role>-ext.md if no prefix)."""
    if prefix:
        return f"{prefix}-{role}{EXT_SUFFIX}.md"
    return f"{role}{EXT_SUFFIX}.md"

def role_from_platform_file(filename: str, platforms: list[str]) -> str | None:
    """Role name from a ``<platform>-<role>.md`` source file, else None.

    The *longest* matching platform prefix wins, so the result no longer depends
    on the order of ``platforms``: with nested platforms such as ``hacs`` and
    ``hacs-ext`` the file ``hacs-ext-developer.md`` resolved to ``ext-developer``
    (first match ``hacs``) instead of ``developer`` (#1594).
    """
    stem = Path(filename).stem
    matches = [platform for platform in platforms if stem.startswith(f"{platform}-")]
    if not matches:
        return None
    platform = max(matches, key=len)
    return stem[len(platform) + 1:]

def _is_role_enabled(role: str, config: dict, agent_meta_root: Path) -> bool:
    """Check whether ``role`` passes the canonical activation gates."""
    from .roles import is_role_enabled, resolve_activation_gates

    gates = resolve_activation_gates(agent_meta_root, config)
    return is_role_enabled(role, config, gates)

def _split_frontmatter(content: str) -> tuple[str, str]:
    """Split content into (frontmatter_block, body).

    Returns ('', content) if no frontmatter found.
    frontmatter_block includes the surrounding '---' delimiters.
    """
    if not content.startswith("---"):
        return "", content
    end = content.find("\n---", 3)
    if end == -1:
        return "", content
    fm_block = content[: end + 4]   # includes closing ---
    body = content[end + 4:]        # everything after closing ---
    return fm_block, body

def split_frontmatter(content: str) -> tuple[str, str]:
    """Public canonical frontmatter splitter (Issue #473).

    Returns ``(frontmatter_block, body)`` where the block includes the
    surrounding ``---`` delimiters; ``('', content)`` when content has no
    frontmatter. Thin public alias over `_split_frontmatter` — see it for the
    exact boundary semantics (opening fence may carry any suffix, closing
    fence is the first ``\\n---`` occurrence).
    """
    return _split_frontmatter(content)

def parse_frontmatter_file(path: Path) -> dict:
    """Parse the YAML frontmatter block of a Markdown file directly from disk.

    Canonical file-reading wrapper around `_parse_frontmatter_yaml` (Issue #571)
    for callers that only have a `Path`, not already-loaded content (e.g.
    config_audit.py's template inspection). Returns `{}` on any I/O error,
    missing frontmatter, or YAML parse failure/unavailability — mirrors
    `_parse_frontmatter_yaml`'s fail-soft contract so callers never need their
    own try/except around this call.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    return _parse_frontmatter_yaml(text)

@lru_cache(maxsize=None)
def _parse_frontmatter_yaml(content: str) -> dict:
    """Parse YAML frontmatter into a dict. Returns {} on failure or missing yaml.

    Pure function of ``content`` (a str) — cached per distinct content value
    for the process lifetime. A full multi-provider sync/render re-reads the
    same set of agent template files once per provider; this was ~290 redundant
    YAML frontmatter parses per two-provider render before caching (#553).
    """
    if not _YAML_AVAILABLE:
        return {}
    fm_block, _ = _split_frontmatter(content)
    if not fm_block:
        return {}
    # Strip the --- delimiters for yaml.safe_load
    inner = _fm_inner(fm_block)
    try:
        result = yaml_safe_load(inner)
        return result if isinstance(result, dict) else {}
    except _yaml.YAMLError:
        return {}

def parse_frontmatter_text(content: str) -> dict:
    """Public fail-soft frontmatter parse of in-memory content (Issue #473).

    Returns the frontmatter mapping; ``{}`` when the content has no
    frontmatter block, its YAML is malformed, parses to a non-mapping value,
    or PyYAML is unavailable. Thin public alias over the cached
    `_parse_frontmatter_yaml` core — results are cached per distinct content
    value for the process lifetime (existing #553 contract; large files are
    held by the cache — intentional, see the core's docstring).
    """
    return _parse_frontmatter_yaml(content)

def parse_reference_standards(content: str) -> object | None:
    """Raw YAML value of the `reference_standards` field, or None when absent.

    No validation: structure/format checks live in
    `scripts/lib/consistency/reference_standards.py` (IC-02). Absent field ->
    None. No frontmatter, malformed YAML or unavailable PyYAML -> None too
    (PyYAML absence falls back to `extract_frontmatter_field`'s string repr).
    This accessor never raises.
    """
    if not _YAML_AVAILABLE:
        return extract_frontmatter_field(content, REFERENCE_STANDARDS_FIELD)
    fm = _parse_frontmatter_yaml(content)
    if not isinstance(fm, dict):
        return None
    return fm.get(REFERENCE_STANDARDS_FIELD)

def _merge_frontmatter(base_content: str, override_fm: dict) -> str:
    """Replace the frontmatter block in base_content with values from override_fm.

    Fields 'extends' and 'patches' are stripped (composition metadata).
    All other override fields (name, version, description, hint, tools, based-on) win.
    """
    _, body = _split_frontmatter(base_content)
    if not _YAML_AVAILABLE:
        return base_content  # Cannot merge without yaml — return base unchanged

    # Parse base frontmatter
    base_fm = _parse_frontmatter_yaml(base_content)

    # Merge honouring the override's declared field order: an override
    # redeclares the fields it cares about in a deliberate order (matching the
    # pre-composition full-replacement file), so the composed output must follow
    # that order. Base-only fields (inherited, not redeclared) are appended
    # afterwards in base order. Override values always win.
    merged = {}
    for key, value in override_fm.items():
        merged[key] = value
    for key, value in base_fm.items():
        if key not in merged:
            merged[key] = value

    # Strip composition-only keys from the output frontmatter
    for key in ("extends", "patches"):
        merged.pop(key, None)

    # Serialize back to YAML
    try:
        new_fm_inner = _yaml.dump(merged, allow_unicode=True, default_flow_style=False,
                                  sort_keys=False).rstrip("\n")
    except _yaml.YAMLError:
        return base_content

    new_fm_block = f"---\n{new_fm_inner}\n---"
    return new_fm_block + body

def _source_label(source_path: Path, agent_meta_root: Path) -> str:
    """Return ``source_path`` relative to ``agent_meta_root`` when possible."""
    try:
        return source_path.relative_to(agent_meta_root).as_posix()
    except ValueError:
        return source_path.as_posix()


def collect_sources(
    agent_meta_root: Path,
    platforms: list[str],
    log: SyncLog | None = None,
    *,
    project_root: Path | None = None,
    project_roles: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Path], set[str]]:
    """
    Returns (overrides, known_ext_roles).

    overrides: role → source_path for generated agents (.claude/agents/)
      Priority: 1-generic < 2-platform < 3-project/<role>.md (full override);
      project roles are a SECOND SOURCE, not a fourth stage (#958, IC-2):
      a project template with the same stem as a framework role is a
      conflict, never an override (D3).

    project_root: optional consumer project root. ``None`` skips the project
      block before any project path is touched, so the result is provably
      identical to the historic call (invariant Z6/AC-1). When set,
      ``.meta-config/agents/`` (or ``template:``) is the second read root.

    project_roles: optional pre-loaded ``project-roles:`` declaration (IC-3);
      ``None`` with ``project_root`` set loads it via
      ``project_roles.load_project_roles(project_root)``.

    known_ext_roles: roles that have a 3-project/<role>-ext.md in meta-repo.
      These are NOT used as templates — just signals that the role supports extensions.
      (Currently unused since 3-project/ in meta-repo has no templates by design.)

    log: optional SyncLog — when given, a same-role collision between two
      DIFFERENT active 2-platform overrides is warned (issue #703); last
      writer (platform iteration order) still wins, unchanged behavior.
      Kept optional so the module stays dependency-free for callers that
      don't have a log handy (read-only helpers, admin-server display).

    Step 1 is delegated to ``discovery.iter_role_templates`` (#820, IC-2): this
    function stays the single central gate, the helper owns the rollen glob.
    """
    overrides: dict[str, Path] = {}
    known_ext_roles: set[str] = set()
    _platform_source: dict[str, tuple[str, Path]] = {}  # role -> (platform, path)

    # 1. Generic agents — the single discovery source (#820, IC-2): the helper
    #    yields flat templates (domain is None) and one domain level,
    #    ``agents/1-generic/<domain>/<role>.md``, sorted flat-first. Files
    #    starting with _ are resources/templates, WRAPPER_TEMPLATES are
    #    base-only files, not roles. ``setdefault`` (not assignment) documents
    #    the duplicate-stem resolution: the flat file wins, reproducibly, until
    #    the consistency check reports the duplicate as ERROR (#820 IC-3).
    for tpl in sorted(
        iter_role_templates(agent_meta_root, max_depth=MAX_DEPTH, log=log),
        key=lambda t: (t.domain is not None, t.rel_source),
    ):
        if tpl.role in WRAPPER_TEMPLATES:
            continue
        overrides.setdefault(tpl.role, tpl.path)

    # 2. Platform agents
    platform_dir = agent_meta_root / AGENTS_DIR / PLATFORM_DIR
    for platform in platforms:
        for f in sorted(platform_dir.glob(f"{platform}-*.md")):
            role = role_from_platform_file(f.name, platforms)
            if role:
                prior = _platform_source.get(role)
                if log is not None and prior is not None and prior[0] != platform:
                    # Detect once per sync run, not once per provider: dedupe on
                    # a stable signature held by the (run-scoped) log, so a real
                    # conflict is reported a single time regardless of how many
                    # active providers each re-invoke collect_sources (#703).
                    signature = (role, prior[0], platform)
                    if signature not in log.seen_collisions:
                        log.seen_collisions.add(signature)
                        log.warning(
                            f"agent-override-collision: role '{role}' is overridden by "
                            f"both active platforms '{prior[0]}' ({prior[1].name}) and "
                            f"'{platform}' ({f.name}) — '{f.name}' wins (last platform "
                            "in config order)."
                        )
                _platform_source[role] = (platform, f)
                overrides[role] = f

    # 3. Project-level agents (in meta-repo 3-project/)
    project_dir = agent_meta_root / AGENTS_DIR / PROJECT_DIR
    if project_dir.exists():
        for f in sorted(project_dir.glob("*.md")):
            stem = f.stem
            if stem.endswith(EXT_SUFFIX):
                known_ext_roles.add(stem[: -len(EXT_SUFFIX)])
            else:
                overrides[stem] = f

    # 3b. Project-local role templates (#958, IC-2) — a second read SOURCE,
    #     not a fourth priority stage (D1/B1-a). project_root=None must stay a
    #     no-op before any project path is touched (Z6/AC-1). A template that
    #     is undeclared, one-sided or escaping never reaches this map: the
    #     discovery layer (IC-1) reports it as an issue instead.
    if project_root is not None:
        declared = (
            load_project_roles(project_root)
            if project_roles is None
            else dict(project_roles)
        )
        project_templates, _issues = iter_project_role_templates(
            project_root, declared=declared, log=log
        )
        for tpl in project_templates:
            try:
                content = tpl.path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise ProjectRoleError(
                    f"cannot read project role template '{tpl.path}': {exc}"
                ) from exc
            if is_deprecated_template(content):
                # The deprecated filter below removes the role anyway; skipping
                # it here keeps a colliding framework stem free of a spurious
                # collision error (message hygiene, D3).
                continue
            existing = overrides.get(tpl.role)
            if existing is not None or tpl.role in known_ext_roles:
                # D3/B2-a: role stems are globally unique. A collision drops
                # the PROJECT role (never overrides the framework role), is
                # reported with both sides, and never aborts the sync.
                if log is not None:
                    if existing is not None:
                        detail = (
                            f"conflicts with framework role '{tpl.role}' "
                            f"({_source_label(existing, agent_meta_root)})"
                        )
                    else:
                        detail = (
                            f"conflicts with the extension contract "
                            f"'{AGENTS_DIR}/{PROJECT_DIR}/{tpl.role}{EXT_SUFFIX}.md'"
                        )
                    log.error(
                        "project-role",
                        f"stem collision: project role '{tpl.role}' "
                        f"({tpl.rel_source}) {detail} — the project role is not "
                        "rendered (role stems are globally unique)",
                    )
                continue
            overrides[tpl.role] = tpl.path

    # Filter out deprecated templates. Applied after the full override chain is
    # resolved so a non-deprecated 2-platform/3-project override can still win
    # over a deprecated 1-generic base (and vice versa: a deprecated override
    # removes the role entirely). This is the single central gate — all
    # consumers (agent generation, viz, CLAUDE.md hints/table) inherit it.
    # It runs AFTER the project merge, so ``deprecated: true`` in a project
    # template removes the role again (#958, IC-2).
    for role in list(overrides):
        source_path = overrides[role]
        try:
            content = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            # The deprecation filter cannot judge an unreadable template.
            # Keep the role (dropping it silently would hide the read error)
            # and warn when a log is available.
            if log is not None:
                log.warn(
                    f"deprecated-filter: cannot read {source_path}: "
                    f"{type(exc).__name__}: {exc} — kept"
                )
            continue
        if is_deprecated_template(content):
            del overrides[role]

    return overrides, known_ext_roles

def _strip_frontmatter(content: str) -> str:
    """Remove the YAML frontmatter block from content entirely."""
    if not content.startswith('---'):
        return content
    end = content.find('\n---', 3)
    if end == -1:
        return content
    return content[end + 4:].lstrip('\n')

def strip_frontmatter(content: str) -> str:
    """Public canonical frontmatter stripper (Issue #473).

    Returns the content without its frontmatter block (leading blank lines
    right after the closing fence are removed). Content without a
    frontmatter block is returned unchanged. Thin public alias over
    `_strip_frontmatter` — see it for the exact semantics.
    """
    return _strip_frontmatter(content)

def _remove_frontmatter_fields(content: str, fields: list) -> str:
    """Remove specific fields from YAML frontmatter."""
    if _YAML_AVAILABLE:
        return _update_frontmatter_dict(content, {}, removes=fields)

    import re as _re
    for field in fields:
        content = _re.sub(
            rf'^{_re.escape(field)}:.*\n', '', content, count=1, flags=_re.MULTILINE,
        )
    return content
