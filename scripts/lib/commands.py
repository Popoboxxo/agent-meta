"""Commands layer: collect, sync, create — analog to rules.py."""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from .frontmatter import _fm_inner, _split_frontmatter
from .generated_file_drift import write_sync_backup
from .io import SyncError, safe_path, write_checked, yaml_safe_load
from .log import SyncLog
from .rule_index import (
    cleanup_stale_managed_files,
    read_managed_index,
    write_managed_index,
)

COMMANDS_DIR = "commands"
CLAUDE_COMMANDS_DIR = ".claude/commands"

# IC-18 no. 9: generator directive in a command source's frontmatter. Never
# rendered into the provider command (it is not a provider frontmatter key).
REQUIRES_ROLES_KEY = "requires_roles"
# The key line plus, for block style, its indented list items. Only this entry
# is parsed, so a command whose remaining frontmatter is not strict YAML
# (external commands) never aborts the sync.
_REQUIRES_ROLES_ENTRY_RE = re.compile(
    r"^requires_roles:[^\n]*\n(?:[ \t]+-[^\n]*\n)*", re.MULTILINE)


def _requires_roles_entry(fm_block: str):
    """The ``requires_roles`` entry (match object) of a frontmatter block, or ``None``."""
    if REQUIRES_ROLES_KEY not in fm_block:
        return None
    return _REQUIRES_ROLES_ENTRY_RE.search(_fm_inner(fm_block) + "\n")


def command_required_roles(content: str) -> list[str]:
    """Roles a command source requires (``requires_roles``), ``[]`` when absent.

    Flow (``[a, b]``) and block style (``- a``) are accepted. Raises
    ``SyncError`` for a present but malformed value (not a list of strings),
    so a typo never silently generates or drops a command.
    """
    import yaml

    fm_block, _ = _split_frontmatter(content)
    entry = _requires_roles_entry(fm_block) if fm_block else None
    if entry is None:
        return []
    try:
        value = (yaml_safe_load(entry.group(0)) or {}).get(REQUIRES_ROLES_KEY)
    except yaml.YAMLError as exc:
        raise SyncError(f"commands: unreadable '{REQUIRES_ROLES_KEY}' ({exc})") from exc
    if not isinstance(value, list) or not all(isinstance(r, str) for r in value):
        raise SyncError(
            f"commands: '{REQUIRES_ROLES_KEY}' must be a list of role names, got {value!r}")
    return list(value)


def _strip_requires_roles(content: str) -> str:
    """Remove the ``requires_roles`` entry (flow or block style) from a command source."""
    fm_block, body = _split_frontmatter(content)
    if not fm_block or _requires_roles_entry(fm_block) is None:
        return content
    return _REQUIRES_ROLES_ENTRY_RE.sub("", fm_block, count=1) + body


def collect_command_sources(agent_meta_root: Path, platforms: list[str]) -> list[tuple[Path, str]]:
    """Collect command files from 0-external, 1-generic and 2-platform layers.

    Returns list of (source_path, output_filename) tuples.
    Later entries override earlier ones with the same output filename —
    platform commands override generic commands of the same name.
    """
    seen: dict[str, Path] = {}

    # 0-external: commands from external skill repos
    ext_dir = agent_meta_root / COMMANDS_DIR / "0-external"
    if ext_dir.exists():
        for f in sorted(ext_dir.glob("*.md")):
            seen[f.name] = f

    # 1-generic
    generic_dir = agent_meta_root / COMMANDS_DIR / "1-generic"
    if generic_dir.exists():
        for f in sorted(generic_dir.glob("*.md")):
            seen[f.name] = f

    # 2-platform (platform-prefixed, e.g. sharkord-deploy.md → deploy.md)
    platform_dir = agent_meta_root / COMMANDS_DIR / "2-platform"
    if platform_dir.exists():
        for platform in platforms:
            for f in sorted(platform_dir.glob(f"{platform}-*.md")):
                output_name = f.name[len(platform) + 1:]
                seen[output_name] = f

    return [(src, name) for name, src in seen.items()]


def _add_frontmatter_field(content: str, field: str, value: str) -> str:
    """Add a frontmatter field if the frontmatter block exists and the field is absent."""
    fm_block, body = _split_frontmatter(content)
    if not fm_block:
        return content
    inner = fm_block[3:-4]  # strip surrounding '---'/'\n---' fences
    keys = {
        line.split(":", 1)[0].strip()
        for line in inner.splitlines()
        if ":" in line
    }
    if field in keys:
        return content
    insertion = f"\n{field}: {value}"
    return "---" + inner + insertion + "\n---" + body


def _md_to_toml(content: str, stem: str) -> str:
    """Convert a Claude-style .md command to a TOML command.

    Extracts description from frontmatter and the body as prompt.
    Replaces $ARGUMENTS with double-brace args syntax.

    TOML escaping: basic multiline strings cannot contain 3+ consecutive
    quotes. We escape the third quote so the sequence no longer terminates
    the string (e.g., \"\"\" becomes \"\"\\\").
    """
    description = stem.replace("-", " ").replace("_", " ").title()
    body = content

    if content.startswith("---"):
        end = content.find("\n---", 3)
        if end != -1:
            fm = content[3:end]
            m = re.search(r"^description:\s*(.+)$", fm, re.MULTILINE)
            if m:
                description = m.group(1).strip().strip('"').strip("'")
            body = content[end + 4:].lstrip("\n")

    body = body.replace("$ARGUMENTS", "{{args}}")
    body = body.strip()

    # TOML basic multiline strings process backslash escapes — double them
    # first so regex/Windows-path content (\s, C:\dir) survives parsing.
    escaped = body.replace("\\", "\\\\")
    # They also cannot contain 3+ consecutive quotes — escape the third quote
    # so the sequence no longer terminates the string.
    escaped = escaped.replace('"""', '""\\"')

    desc_escaped = description.replace("\\", "\\\\").replace('"', '\\"')
    return f'description = "{desc_escaped}"\nprompt = """\n{escaped}\n"""\n'


#: Content transform for one ``commands_format`` value: ``(content, stem) -> str``.
CommandTransform = Callable[[str, str], str]


def _markdown_command_transform(content: str, stem: str) -> str:
    """``commands_format: markdown`` — the source is copied unchanged."""
    return content


def _invokable_command_transform(content: str, stem: str) -> str:
    """``commands_format: continue`` — inject ``invokable: true`` into frontmatter."""
    return _add_frontmatter_field(content, "invokable", "true")


#: Format key (declared as ``commands_format`` in config/ai-providers.yaml) to
#: content transform. Dispatch is this table lookup only — the key is a config
#: value, never a provider name (REQ-PROV-01). A new output format is one table
#: entry, no branch in ``sync_commands_for_provider``.
COMMAND_FORMAT_TRANSFORMS: dict[str, CommandTransform] = {
    "markdown": _markdown_command_transform,
    "continue": _invokable_command_transform,
    "toml": _md_to_toml,
}


def _command_transform(commands_format: str, provider: str) -> CommandTransform:
    """Resolve the content transform for a declared ``commands_format`` value.

    An unknown key fails loudly with the list of valid keys, so a typo in
    ``config/ai-providers.yaml`` never silently falls through to a wrong format.
    """
    try:
        return COMMAND_FORMAT_TRANSFORMS[commands_format]
    except KeyError:
        valid = ", ".join(COMMAND_FORMAT_TRANSFORMS)
        raise SyncError(
            f"Provider '{provider}': unknown commands_format "
            f"{commands_format!r} — supported: {valid} (issue #735)."
        ) from None


# Upper bound for the collision scan in _backup_project_owned_command. Every
# existing ``.sync-backup-<stamp>`` sibling for the same file advances the
# stamp by one second; 3600 attempts cannot realistically be exhausted.
_BACKUP_COLLISION_ATTEMPTS = 3600


def _backup_project_owned_command(
    target_path: Path, rel_out: str, log: SyncLog, dry_run: bool
) -> None:
    """Back up a project-owned command before the sync overwrites it (#1351).

    Ownership is the commands managed index: a same-named target the index does
    not list was authored by the project (e.g. via ``--create-command``) and
    would otherwise be replaced without a trace. The sibling follows the
    repo-wide ``<file>.sync-backup-<YYYYmmdd-HHMMSS>`` convention
    (``generated_file_drift.write_sync_backup``) and holds the byte-exact
    pre-overwrite content.

    Collision handling: two syncs within the same second would otherwise
    overwrite the earlier backup. The stamp is advanced second by second until
    a name is free. A sibling that already holds exactly the same bytes also
    stops the scan — the write then targets that name and rewrites identical
    bytes (harmless no-op on content, mirrors #1195); it is not skipped.
    Advancing the stamp keeps the suffix a valid ``YYYYmmdd-HHMMSS`` stamp,
    which the backup prune/drift regexes rely on; an added numeric counter
    would look like a foreign file there. If every candidate name is taken by a
    sibling with differing content, a warning is logged and the last one is
    overwritten.

    Fail-soft: an unreadable target is logged and left to be overwritten (no
    backup is possible), a failed backup write is logged only — the sync never
    aborts because of it.
    """
    try:
        existing = target_path.read_bytes()
    except OSError as exc:
        log.warning(
            f"commands: '{rel_out}' is project-owned (not in the managed "
            f"index) and could not be read for a backup ({type(exc).__name__}: "
            f"{exc}) — it is overwritten WITHOUT a backup"
        )
        return

    base = datetime.now()  # noqa: DTZ005
    for offset in range(_BACKUP_COLLISION_ATTEMPTS):
        stamp = (base + timedelta(seconds=offset)).strftime("%Y%m%d-%H%M%S")
        candidate = target_path.with_name(f"{target_path.name}.sync-backup-{stamp}")
        if not candidate.exists():
            break
        try:
            if candidate.read_bytes() == existing:
                break  # identical backup already holds the pre-overwrite bytes
        except OSError:
            break  # unreadable sibling: overwrite it with the current content
    else:
        log.warning(
            f"commands: no free backup name for '{rel_out}' after "
            f"{_BACKUP_COLLISION_ATTEMPTS} attempts — overwriting the existing "
            f"sibling '{target_path.name}.sync-backup-{stamp}' with the "
            f"current content"
        )

    backup_name = f"{target_path.name}.sync-backup-{stamp}"
    note = (
        f"commands: '{rel_out}' exists but is not managed by agent-meta "
        f"(project-owned, e.g. created with --create-command)."
    )
    if dry_run:
        log.warning(
            f"{note} It would be backed up to {backup_name} before overwriting "
            f"— review and merge any wanted changes."
        )
        return
    if write_sync_backup(target_path, stamp) is None:
        log.warning(
            f"commands: could not write backup '{backup_name}' — "
            f"'{rel_out}' is overwritten without a backup"
        )
        return
    log.warning(
        f"{note} Backup written to {backup_name} before overwriting — review "
        f"and merge any wanted changes."
    )


#: Command frontmatter option -> its capability flag (issue #1534). Data only:
#: each documented command mechanic is gated by its own flag, never by a
#: provider name.
_COMMAND_OPTION_FLAGS = {
    "subagent": "opencode-command-subagent",
    "model": "opencode-command-model-variant",
}


def _set_frontmatter_field(content: str, field: str, value: str) -> str:
    """Set ``field: value`` in an existing frontmatter block (add or replace).

    A document without frontmatter is returned unchanged: injecting a block
    would change the command's body/prompt split, so the caller warns instead.
    The closing fence always starts on its own line -- a replacement must not
    glue the value to ``---`` (``model: p/m2---``).
    """
    fm_block, body = _split_frontmatter(content)
    if not fm_block:
        return content
    inner = fm_block[3:-4]  # strip surrounding '---'/'\n---' fences
    pattern = re.compile(rf"^{re.escape(field)}:.*$", re.MULTILINE)
    line = f"{field}: {value}"
    if pattern.search(inner):
        inner = pattern.sub(line, inner, count=1)
    else:
        inner = inner.rstrip("\n") + f"\n{line}\n"
    return "---" + inner + ("" if inner.endswith("\n") else "\n") + "---" + body


def _apply_command_capability_fields(
    content: str,
    stem: str,
    provider: str,
    capabilities: dict,
    config: dict,
    log: SyncLog,
) -> str:
    """Apply the opt-in command frontmatter mechanics (issue #1534).

    Source: ``provider-options.<P>.command-frontmatter.<stem>`` --
    ``{subagent: bool, model: "provider/model[#variant]"}``. Each key is written
    only when the provider sets its capability flag
    (:data:`_COMMAND_OPTION_FLAGS`); an option without its flag, an invalid
    value or a command without a frontmatter block is warned about and left
    unchanged.
    """
    from .providers import provider_capability_flag_enabled

    options = config.get("provider-options", {}) if isinstance(config, dict) else {}
    provider_options = options.get(provider) if isinstance(options, dict) else None
    entries = (
        provider_options.get("command-frontmatter")
        if isinstance(provider_options, dict) else None
    )
    entry = entries.get(stem) if isinstance(entries, dict) else None
    if not isinstance(entry, dict):
        return content

    for key, flag in _COMMAND_OPTION_FLAGS.items():
        if key not in entry:
            continue
        value = entry[key]
        if not provider_capability_flag_enabled(capabilities, flag):
            log.warning(
                f"{provider}: command-frontmatter.{key} for '{stem}' is set but "
                f"'{flag}' is off in config/provider-capabilities.yaml -- ignored"
            )
            continue
        if key == "subagent":
            if not isinstance(value, bool):
                log.warning(
                    f"{provider}: command-frontmatter.subagent for '{stem}' must "
                    f"be a boolean, got {value!r} -- ignored"
                )
                continue
            rendered = "true" if value else "false"
        else:
            if (
                not isinstance(value, str)
                or not value.strip()
                or len(value.split()) != 1
            ):
                log.warning(
                    f"{provider}: command-frontmatter.model for '{stem}' must be "
                    f"a single 'provider/model[#variant]' token, got {value!r} -- ignored"
                )
                continue
            rendered = value
        fm_block, _ = _split_frontmatter(content)
        if not fm_block:
            log.warning(
                f"{provider}: command '{stem}' has no frontmatter block -- "
                f"command-frontmatter.{key} not applied"
            )
            continue
        content = _set_frontmatter_field(content, key, rendered)
    return content


def sync_commands_for_provider(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict | None = None,
    variables: dict | None = None,
    active_set=None,
):
    """Copy command files to the provider-specific target directory.

    Dispatch is capability-driven (issue #735): the boolean ``commands`` flag in
    config/provider-capabilities.yaml gates the path, and the target directory,
    output extension and content format come from config/ai-providers.yaml
    (``commands_dir`` / ``commands_ext`` / ``commands_format`` /
    ``commands_managed_index``). No provider-name branching: the declared
    ``commands_format`` value is looked up in ``COMMAND_FORMAT_TRANSFORMS``
    (``markdown`` / ``continue`` / ``toml``); an unknown value fails loudly.

    An unsupported provider gets one explicit INFO line instead of the old
    silent ``return``; a provider that declares support without a
    ``commands_dir`` fails loudly.

    Variables substitution: {{VAR}} placeholders are substituted like rules,
    then ``{{#if ROLE_*_ACTIVE}}`` conditionals are resolved.
    Stale-tracking via the managed index in the target directory.

    IC-18 no. 9 (AC-50): a source with ``requires_roles`` is only generated when
    ``active_set.all_active(requires_roles)``; otherwise it is not managed this
    run, so a previously generated copy is removed by the managed-file cleanup.
    ``active_set`` is the per-sync ActiveSet (computed from ``config`` when
    omitted, for standalone callers).
    """
    from .active_set import compute_active_set
    from .config import substitute
    from .variables import strip_inactive_conditional_blocks
    from .providers import load_provider_capabilities, provider_commands_supported

    pc = (provider_config or {}).get(provider, {})
    capabilities = load_provider_capabilities(agent_meta_root).get(provider, {})
    if not provider_commands_supported(capabilities):
        log.note(
            "commands",
            f"{provider}: not supported "
            "(config/provider-capabilities.yaml commands: false) — no commands written",
        )
        return

    platforms = config.get("platforms", [])
    sources = collect_command_sources(agent_meta_root, platforms)
    if active_set is None:
        active_set = compute_active_set(config, agent_meta_root, project_root, warn_sink=[])

    commands_dir_rel = pc.get("commands_dir")
    if not commands_dir_rel:
        # A provider that declares commands support but has no target
        # directory fails loudly, independent of the number of sources (REQ-10).
        raise SyncError(
            f"Provider '{provider}' declares commands support "
            "(config/provider-capabilities.yaml: commands: true) but has no "
            "commands_dir in config/ai-providers.yaml — refusing to guess a "
            "target directory (issue #735)."
        )
    target_dir = project_root / commands_dir_rel
    managed_index_path = target_dir / pc.get("commands_managed_index", ".agent-meta-managed")
    output_ext = pc.get("commands_ext", ".md")
    commands_format = pc.get("commands_format", "markdown")
    # Resolved once per provider, before anything is written: an unknown key
    # fails loudly instead of falling through to a wrong format.
    transform = _command_transform(commands_format, provider)

    # IC-01/IC-08 (R-06): route the index read through the shared helper so a
    # corrupt/unreadable index is fail-closed (warn + treat as empty).
    try:
        previously_managed: set[str] = read_managed_index(managed_index_path)
    except (OSError, UnicodeDecodeError) as exc:
        log.warning(
            f"commands: managed index '{managed_index_path}' is unreadable "
            f"({type(exc).__name__}: {exc}) — treating as empty (fail-closed); "
            f"non-tracked files are left untouched"
        )
        previously_managed = set()

    now_managed: set[str] = set()

    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    for source_path, output_name in sources:
        # Rewrite extension for providers that use a different output format
        # (declared as ``commands_ext``), e.g. .md -> .toml.
        stem = Path(output_name).stem
        final_name = stem + output_ext
        target_path = safe_path(target_dir, final_name)
        try:
            content = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            # One unreadable source must not abort the whole sync (#1593):
            # warn, skip it and keep the other commands flowing.
            log.warning(
                f"commands: cannot read source '{source_path}' "
                f"({type(exc).__name__}: {exc}) — skipping"
            )
            continue
        layer = source_path.parts[-2]
        rel_source = f"commands/{layer}/{source_path.name}"

        required = command_required_roles(content)
        if not active_set.all_active(required):
            missing = ", ".join(r for r in required if not active_set.has(r))
            log.skip(str(target_path.relative_to(project_root)),
                     f"requires inactive role(s): {missing}")
            continue
        content = _strip_requires_roles(content)

        if variables is not None:
            content = substitute(content, variables, rel_source, log)
            content = strip_inactive_conditional_blocks(content, variables, log=log)

        content = transform(content, stem)
        # Issue #1534: opt-in command frontmatter mechanics (subagent,
        # model#variant), capability-gated inside the helper. Without an
        # opt-in the rendered command is byte-identical.
        content = _apply_command_capability_fields(
            content, stem, provider, capabilities, config, log,
        )

        now_managed.add(final_name)
        rel_out = str(target_path.relative_to(project_root))
        # Issue #1351: a same-named file the commands managed index does not
        # list is project-owned — back it up before it is replaced. Managed
        # files keep the plain overwrite (no backup, no warning).
        if target_path.exists() and final_name not in previously_managed:
            _backup_project_owned_command(target_path, rel_out, log, dry_run)
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
        if write_checked(target_path, content, log, rel_source, dry_run=dry_run):
            log.action("COPY", rel_out, rel_source)
        else:
            log.note_unchanged(rel_out)

    # IC-01/IC-08 (R-06): deletion routed through cleanup_stale_managed_files
    # (fail-soft per file, byte-identical DELETE log line).
    # R-04 (documented as intended): with a configured commands_dir and a
    # transiently/actually empty source set, previously-managed command files are
    # swept and the empty index is written. That is the OQ-4 "always write the
    # index" contract (a project that removed all commands must lose its stale
    # files); it is regression-tested by
    # test_managed_index_alignment.py::test_commands_write_empty_index_and_clean_stale_entry.
    cleanup_stale_managed_files(
        target_dir, project_root, previously_managed, now_managed,
        log, dry_run, "command removed from agent-meta sources",
    )

    # OQ-4/IC-08: write the managed index unconditionally (including the empty
    # set) so a removed command can no longer strand a stale index entry.
    # write_managed_index() is a no-op only for dry_run.
    write_managed_index(managed_index_path, now_managed, dry_run)


def create_command(
    project_root: Path,
    name: str,
    log: SyncLog,
    dry_run: bool,
):
    """Create .claude/commands/<name>.md as an empty template (never overwrites)."""
    if not name.endswith(".md"):
        name = f"{name}.md"
    target_path = project_root / CLAUDE_COMMANDS_DIR / name

    if target_path.exists():
        log.skip(str(target_path.relative_to(project_root)),
                 "command already exists — edit it manually")
        return

    title = Path(name).stem.replace("-", " ").replace("_", " ").title()
    content = f"""\
---
description: {title}
allowed-tools: []
---

# {title}

<!-- This file lives in .claude/commands/ and is available as a Claude slash-command. -->
<!-- Add your command logic here. Use $ARGUMENTS to receive optional user input. -->

"""
    log.action("CREATE", str(target_path.relative_to(project_root)),
               f"--create-command {name}")
    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content, encoding="utf-8")
