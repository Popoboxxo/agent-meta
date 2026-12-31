"""Context file management: CLAUDE.md managed block, provider context, gitignore, settings."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .agents import build_agent_hints, build_knowledge_engine_hints
from .context_templates.builder import TemplateBuilder
from .frontmatter import _strip_frontmatter
from .gitignore import GITIGNORE_BLOCK_BEGIN, GITIGNORE_BLOCK_END
from .io import (
    SyncError,
    content_hash,
    dry_run_pending_json,
    invalidate_yaml_cache,
    is_absent_gitignored_target,
    load_json_file,
    safe_path,
    strip_jsonc_comments,
    write_checked,
)
from .json_persistence import save_json_document
from .log import SyncLog
from .managed_block import (
    MANAGED_BLOCK_RE,
    ManagedBlockError,
    replace_line_block,
)
from .plugins import resolve_plugin_compact
from .rule_index import (
    bootstrap_previously_managed,
    cleanup_stale_managed_files,
    write_managed_index,
)
from .rules import load_speech_rule_text
from .variables import (
    _orch_mode_flags,
    _resolve_orch_mode,
    _topology_flags,
    repo_containment_variables,
    strip_inactive_conditional_blocks,
    substitute,
)

SNIPPETS_DIR = "snippets"

# Sidecar store recording the hash of each generated static header, so a later
# sync can tell its own staleness apart from manual user edits.
_CONTEXT_HASHES_FILE = "context-hashes.json"
_CONTEXT_HASHES_DIR = ".meta-config"

# Marker that separates the static header from the managed block in context files.
_MANAGED_BLOCK_RE = MANAGED_BLOCK_RE


def _has_duplicate_managed_block(text: str) -> bool:
    """Return True when *text* contains more than one managed-begin/end pair.

    ``_update_managed_html_block`` only ever replaces the first match
    (``count=1``). A second pair therefore stays behind untouched; surfacing it
    as a duplicate lets the caller warn instead of silently half-updating the
    file (AC-17 / OQ-6).
    """
    return len(_MANAGED_BLOCK_RE.findall(text)) > 1


def _context_hashes_path(project_root: Path) -> Path:
    return project_root / _CONTEXT_HASHES_DIR / _CONTEXT_HASHES_FILE


def _load_context_hashes(project_root: Path) -> dict:
    """Read .meta-config/context-hashes.json; return {} if absent or invalid.

    Canonical JSON loader (Issue #479), fail-soft: absent or malformed file
    yields {} — same contract as the former hand-rolled loader.

    Overlay-aware (#1475): while a :func:`lib.io.dry_run_overlay` is open the
    sidecar the run *would* have written wins over the on-disk one, so a
    sequential read-modify-write loop chains exactly like real writes. Without
    an overlay (every non-dry-run caller) this is the plain disk read.
    """
    path = _context_hashes_path(project_root)
    data = dry_run_pending_json(path)
    if data is None:
        data = load_json_file(path, on_error="default", default={})
    hashes = data.get("hashes") if isinstance(data, dict) else None
    return hashes if isinstance(hashes, dict) else {}


def _save_context_hashes(project_root: Path, hashes: dict, dry_run: bool) -> None:
    """Write the sidecar hash store (no-op in dry_run).

    In ``dry_run`` the payload that *would* be written is recorded in the
    :func:`lib.io.dry_run_overlay` (#1475) so a measuring caller can diff it.
    """
    path = _context_hashes_path(project_root)
    payload = {"version": 1, "hashes": hashes}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if dry_run:
        from .io import record_pending  # noqa: PLC0415 - avoids an import cycle
        record_pending(path, text)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _record_static_hash(
    project_root: Path, rel_label: str, header_text: str, dry_run: bool
) -> None:
    """Store hash(header_text) for rel_label in the sidecar store."""
    hashes = _load_context_hashes(project_root)
    hashes[rel_label] = content_hash(header_text)
    _save_context_hashes(project_root, hashes, dry_run)


def _split_context_file(text: str) -> tuple[str, str | None, str]:
    """Split a context file into (header, managed_block, footer).

    - header: everything above the managed-begin marker.
    - managed_block: the full begin..end block (None if the file has none).
    - footer: everything after the managed-end marker.

    Concatenating header + managed_block + footer reproduces the original text
    exactly, so it is safe to regenerate only the header and keep the rest.
    """
    match = _MANAGED_BLOCK_RE.search(text)
    if not match:
        return text, None, ""
    return text[:match.start()], match.group(0), text[match.end():]


def _split_injected_footer_tail(footer: str) -> tuple[str, str]:
    """Split a footer into (template_part, injected_tail).

    The injected tail is any trailing block appended below the template footer by
    a separate step or external tool — e.g. agent-meta's own scoped bootstrap
    block (``<!-- agent-meta:bootstrap-begin:{marker_id} -->``) or a third-party
    wrapper block. All
    of these are delimited by HTML comments, and the context template footers are
    plain markdown with no HTML comments below the managed block, so the first
    ``<!--`` in the footer reliably marks the boundary. Returning the tail
    separately lets us regenerate the template part of the footer while preserving
    every injected trailing block byte-for-byte, exactly like the managed block.
    """
    idx = footer.find("<!--")
    if idx == -1:
        return footer, ""
    return footer[:idx], footer[idx:]


def _normalize_static_sig(s: str) -> str:
    """Normalize a static-part signature: drop dates, collapse whitespace."""
    s = re.sub(r"\d{4}-\d{2}-\d{2}", "", s)
    return re.sub(r"\s+", " ", s).strip()


USER_NOTES_HEADING = "## Eigene Notizen"


def _user_notes_span(header: str) -> tuple[int, int] | None:
    """Locate the user-owned notes section inside a context-file header.

    The section starts at the ``## Eigene Notizen`` heading and ends at the next
    top-level boundary (``## `` heading or a ``---`` rule). Returns character
    offsets into ``header``, or None when the header has no such section.
    """
    lines = header.splitlines(keepends=True)
    start_line = next(
        (i for i, line in enumerate(lines) if line.strip() == USER_NOTES_HEADING), None
    )
    if start_line is None:
        return None
    end_line = len(lines)
    for j in range(start_line + 1, len(lines)):
        stripped = lines[j].strip()
        if stripped.startswith("## ") or stripped == "---":
            end_line = j
            break
    start = sum(len(x) for x in lines[:start_line])
    end = start + sum(len(x) for x in lines[start_line:end_line])
    return start, end


def _strip_user_notes(header: str) -> str:
    """Return the header without its user-owned notes section."""
    span = _user_notes_span(header)
    if span is None:
        return header
    return header[: span[0]] + header[span[1] :]


def _preserve_user_notes(new_header: str, existing_header: str) -> str:
    """Splice the project's own notes section into a freshly rendered header.

    The header is regenerated from the template on every sync, which used to
    delete everything a user had written under ``## Eigene Notizen`` — the one
    section the template explicitly promises never to overwrite (issue #515).
    """
    new_span = _user_notes_span(new_header)
    old_span = _user_notes_span(existing_header)
    if new_span is None or old_span is None:
        return new_header
    return (
        new_header[: new_span[0]]
        + existing_header[old_span[0] : old_span[1]]
        + new_header[new_span[1] :]
    )


# Upper bound for the collision scan in ``_backup_context_file``. Every
# existing ``.sync-backup-<stamp>`` sibling for the same file advances the
# stamp by one second; 3600 attempts cannot realistically be exhausted.
_BACKUP_COLLISION_ATTEMPTS = 3600


def _free_backup_stamp(target_path: Path, existing_content: str) -> tuple[str, bool]:
    """Return a ``YYYYmmdd-HHMMSS`` stamp whose backup name is free (#1594-30).

    Two syncs within the same second would otherwise overwrite the earlier
    backup, silently losing the pre-overwrite content. Mirrors
    ``generated_file_drift.backup_user_original``: the stamp is advanced second by
    second until a name is free; a sibling holding exactly the same bytes also
    stops the scan (rewriting identical bytes is a harmless no-op). Advancing
    the stamp keeps the suffix a valid ``YYYYmmdd-HHMMSS`` stamp, which the
    backup prune/drift regexes rely on — an added numeric counter would look
    like a foreign file there.

    Returns ``(stamp, exhausted)``.
    """
    from datetime import datetime, timedelta

    base = datetime.now()  # noqa: DTZ005
    stamp = base.strftime("%Y%m%d-%H%M%S")
    for offset in range(_BACKUP_COLLISION_ATTEMPTS):
        stamp = (base + timedelta(seconds=offset)).strftime("%Y%m%d-%H%M%S")
        candidate = target_path.with_name(f"{target_path.name}.sync-backup-{stamp}")
        if not candidate.exists():
            return stamp, False
        try:
            if candidate.read_text(encoding="utf-8", errors="replace") == existing_content:
                return stamp, False
        except OSError:
            return stamp, False
    return stamp, True


def _backup_context_file(
    target_path: Path, existing_content: str, rel_label: str, log: SyncLog, dry_run: bool
) -> None:
    """Write a timestamped backup before overwriting a user-modified static part."""
    ts, exhausted = _free_backup_stamp(target_path, existing_content)
    backup = target_path.with_name(f"{target_path.name}.sync-backup-{ts}")
    if exhausted:
        log.warning(
            f"{rel_label}: no free backup name after {_BACKUP_COLLISION_ATTEMPTS} "
            f"attempts — overwriting the existing sibling '{backup.name}' with "
            f"the current content"
        )
    log.warning(
        f"{rel_label}: static part differs from the last generated version "
        f"(manual edit or first-time migration). Backup written to {backup.name} — "
        f"review and merge any wanted changes."
    )
    print(f"  !  {rel_label}: static part changed -> backup {backup.name}")
    if not dry_run:
        backup.write_text(existing_content, encoding="utf-8")


def _regenerate_static_context(
    project_root: Path,
    target_path: Path,
    template_path: Path | None,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    rel_label: str,
    source_label: str,
    rebuild_footer: bool = False,
    platform_vars: dict | None = None,
    *,
    config: dict | None = None,
    provider_config: dict | None = None,
    agent_meta_root: Path | None = None,
) -> None:
    """Regenerate the static part of an existing managed context file.

    Distinguishes agent-meta's own staleness (hash matches the last generated
    static part → silent overwrite) from manual user edits (hash mismatch or no
    record → timestamped backup, then overwrite; drift is worse than a
    recoverable overwrite). The managed block is always preserved verbatim.

    The footer (everything below the managed block) is preserved verbatim by
    default (CLAUDE.md behaviour). When ``rebuild_footer`` is set — the AGENTS.md
    family, whose footer holds the dynamic ``## Agents`` provider list — the
    footer template part is regenerated from the template too, while any
    agent-injected trailing block (e.g. the bootstrap block) is preserved
    verbatim, exactly like the managed block. The static signature used for
    drift detection then covers header + template footer instead of header only.

    The user-owned ``## Eigene Notizen`` section is preserved in the footer
    template part as well (for the AGENTS.md family it lives there, not in the
    header), and it is excluded from the drift signature on both sides — editing
    only those notes neither loses content nor triggers a spurious backup.
    """

    if not target_path.exists():
        return
    if not template_path or not template_path.exists():
        log.note(rel_label, "no static template — skipping static regeneration")
        return

    fallback_partials = template_path.parent.parent / "context" / "partials"
    builder = TemplateBuilder(template_path.parent, fallback_partials_dir=fallback_partials)
    rendered = builder.build(template_path.stem, variables)
    rendered = _apply_platform_context_substitution(
        rendered, platform_vars, source_label, log
    )
    new_header, _tmpl_managed, new_footer = _split_context_file(rendered)

    existing = target_path.read_text(encoding="utf-8")
    existing_header, existing_managed, existing_footer = _split_context_file(existing)
    if existing_managed is None:
        # File exists but has no managed block yet (e.g. a third-party tool
        # created it first without the agent-meta marker). Header/footer
        # regeneration needs a marker to split around, so it is deferred here;
        # the managed-block step later in this same sync run inserts the
        # marker (preserving this content verbatim), and the next sync will
        # then regenerate the static header/footer normally.
        log.note(rel_label, "no managed block yet — static regeneration deferred until marker exists")
        return

    # The notes section is user-owned: carry it over verbatim and keep it out of
    # the drift signature, so editing it neither loses content nor triggers a
    # spurious "static part differs" backup.
    new_header = _preserve_user_notes(new_header, existing_header)
    new_static, existing_static = _strip_user_notes(new_header), _strip_user_notes(existing_header)

    if rebuild_footer:
        existing_footer_tmpl, injected_tail = _split_injected_footer_tail(existing_footer)
        # The AGENTS.md family carries the user-owned notes section in its footer,
        # so the header promise applies here too: carry it over verbatim instead
        # of letting the template rebuild drop it (#1027).
        new_footer_tmpl, _ = _split_injected_footer_tail(new_footer)
        new_footer_tmpl = _preserve_user_notes(new_footer_tmpl, existing_footer_tmpl)
        if injected_tail:
            # Re-attach the agent-injected tail below the fresh template footer,
            # reproducing the exact spacing the agents step uses when appending.
            target_footer = new_footer_tmpl.rstrip("\n") + "\n\n" + injected_tail
        else:
            target_footer = new_footer_tmpl
        # Signature covers header + template footer (ignoring the injected tail,
        # which is owned by the agents step and changes independently). The
        # user-owned notes are stripped from both sides so editing them is not
        # reported as static-part drift.
        new_sig = new_static + "\x00" + _strip_user_notes(new_footer_tmpl).rstrip("\n")
        existing_sig = existing_static + "\x00" + _strip_user_notes(existing_footer_tmpl).rstrip("\n")
    else:
        target_footer = existing_footer
        new_sig = new_static
        existing_sig = existing_static

    norm_new = _normalize_static_sig(new_sig)
    norm_existing = _normalize_static_sig(existing_sig)

    if norm_existing == norm_new:
        log.note_unchanged(rel_label)
        _record_static_hash(project_root, rel_label, norm_new, dry_run)
        return

    stored = _load_context_hashes(project_root).get(rel_label)
    user_modified = stored is None or content_hash(norm_existing) != stored
    if user_modified:
        _backup_context_file(target_path, existing, rel_label, log, dry_run)

    new_content = new_header + existing_managed + target_footer
    log.action("UPDATE", rel_label, "static part regenerated from template")
    _write_reader_context(
        target_path, new_content,
        agent_meta_root=agent_meta_root, project_root=project_root,
        config=config, provider_config=provider_config, dry_run=dry_run,
    )
    _record_static_hash(project_root, rel_label, norm_new, dry_run)
# sync_claude_md_managed was removed because it is dead code.


def _has_capability(pc: dict, capability: str) -> bool:
    """Return True if provider config lists the given capability."""
    return capability in pc.get("capabilities", [])


def _apply_platform_context_substitution(
    content: str,
    platform_vars: dict | None,
    source_label: str,
    log: SyncLog,
) -> str:
    """Apply ``{{platform.*}}`` substitution to rendered context content (#834).

    Single source of truth: delegates to :func:`platform.substitute_platform`,
    the exact function the rule/template path already uses, so context files
    (AGENTS.md, GEMINI.md, …) resolve the same namespace identically.

    ``platform_vars is None`` means no platform context was loaded (no active
    platform / PyYAML missing); content is returned unchanged, mirroring the
    guard on the rule path (``rules.py`` / ``agent_sync.py``). An empty dict is
    a real "loaded, nothing configured" state and still runs the scan so a
    genuinely missing key is diagnosed. After substitution, any placeholder
    whose key IS configured is reported as "substitution not applied" (the
    #834 failure mode) instead of being silently left behind.
    """
    if platform_vars is None:
        return content
    from .platform import substitute_platform, warn_unresolved_platform_vars

    content = substitute_platform(content, platform_vars, source_label, log)
    warn_unresolved_platform_vars(
        content, platform_vars, source_label, log, report_missing=False
    )
    return content


def _ensure_context_file(
    project_root: Path,
    agent_meta_root: Path,
    target_path: Path,
    template_path: Path | None,
    variables: dict,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    fallback_agent_dir: str,
    platform_vars: dict | None = None,
    provider_config: dict | None = None,
) -> None:
    """Create a provider context file from template or minimal fallback."""

    if target_path.exists():
        return

    if template_path and template_path.exists():
        fallback_partials = template_path.parent.parent / "context" / "partials"
        builder = TemplateBuilder(template_path.parent, fallback_partials_dir=fallback_partials)
        content = builder.build(template_path.stem, variables)
        source_label = str(template_path.relative_to(agent_meta_root))
    else:
        project_name = _project_name(config, variables)
        content = (
            f"# {project_name}\n\n"
            "<!-- agent-meta:managed-begin -->\n"
            "<!-- agent-meta:managed-end -->\n\n"
            f"## Agents\n\n"
            f"Agent files are in {fallback_agent_dir} (invoke by name).\n"
        )
        source_label = f"minimal fallback ({template_path.name if template_path else 'no template'})"
    content = _apply_platform_context_substitution(content, platform_vars, source_label, log)
    log.action("INIT", str(target_path.relative_to(project_root)), source_label)
    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
    _write_reader_context(
        target_path, content,
        agent_meta_root=agent_meta_root, project_root=project_root,
        config=config, provider_config=provider_config, dry_run=dry_run,
    )


def _core_context_filename(config: dict) -> str:
    """Resolve the canonical core context file (``context_file.core_file``).

    Config-driven with the spec default ``AGENTS.md``; a missing/non-mapping
    ``context_file`` block or a blank/non-string value degrades to the default
    without raising (IC-09).
    """
    block = config.get("context_file") if isinstance(config, dict) else None
    if isinstance(block, dict):
        core = block.get("core_file")
        if isinstance(core, str) and core.strip():
            return core
    return "AGENTS.md"


def _adapter_reference_line(config: dict, pc: dict) -> str | None:
    """Return the provider-native core reference line for an adapter file.

    Returns ``None`` when the provider is not adapter-capable. An explicit
    ``context_adapter_import_supported: true`` with a non-blank
    ``context_adapter_import`` renders that syntax with ``{core}`` substituted
    by ``context_file.core_file`` (e.g. ``@AGENTS.md``); any other combination
    (unsupported, absent, blank) falls back to a pointer line. Purely
    key-driven — no provider-name literal.
    """
    if pc.get("context_adapter") is not True:
        return None
    core_file = _core_context_filename(config)
    syntax = pc.get("context_adapter_import")
    if (
        pc.get("context_adapter_import_supported") is True
        and isinstance(syntax, str)
        and syntax.strip()
    ):
        line = syntax.replace("{core}", core_file).strip()
        if line:
            return line
    return f"Read `{core_file}` for the shared project context."


def _inject_adapter_line(managed_block: str, adapter_line: str) -> str:
    """Insert the provider-native core reference line into a managed block.

    Placed directly after the managed-begin marker — i.e. inside the
    regenerated block, never the static header — so the static-part hash stays
    stable across syncs (no backup oscillation) and the render is idempotent.
    A block without the marker is returned unchanged.
    """
    marker = "<!-- agent-meta:managed-begin -->"
    line = adapter_line.strip()
    if not line or marker not in managed_block:
        return managed_block
    return managed_block.replace(marker, f"{marker}\n{line}", 1)


def _context_hard_cap_readers(
    project_root: Path, config: dict, provider_config: dict, target_path: Path
) -> list:
    """Active providers whose ``context_file`` resolves to *target_path*.

    Read-only reader discovery: only providers registered in
    ``provider_config`` and marked active by the project config can be readers.
    A name in ``ai-providers`` absent from the registry (synthetic, test or
    custom provider) is *filtered out* rather than aborting the discovery —
    ``resolve_providers``' strict catalog validation (issue #732) belongs to
    config-load time (``config._validate_providers``), and dropping the whole
    set would silently disable the cap for every real, registered reader. The
    remaining registered readers are still measured.
    """
    from .providers import resolve_providers

    active = resolve_providers(config, provider_config, tolerate_unknown=True)

    readers = []
    for name in active:
        context_file = (provider_config.get(name) or {}).get("context_file")
        if not context_file:
            continue
        try:
            candidate = safe_path(project_root, context_file)
        except SyncError:
            continue
        if candidate == target_path:
            readers.append(name)
    return readers


def enforce_context_hard_cap(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider_config: dict,
    target_path: Path,
    content: str,
) -> None:
    """Raise ``context.over-hard-cap`` before writing a reader-truncated file.

    Every active provider that reads this physical file is a reader (IC-10); a
    file at or above the smallest reader ``context_hard_cap_bytes`` is silently
    truncated at runtime, so the sync aborts instead of writing it. The
    decision reuses ``context_budget.check_over_hard_cap`` with an in-memory
    (pre-write) report, keeping a single source of truth.
    """
    from .consistency import context_budget
    from .context_report import merge_provider_mappings
    from .providers import load_provider_capabilities

    readers = _context_hard_cap_readers(
        project_root, config, provider_config, target_path
    )
    if not readers:
        return
    merged = merge_provider_mappings(
        provider_config, load_provider_capabilities(agent_meta_root)
    )
    # ``Path.write_text`` translates "\n" to ``os.linesep`` on write (newline=None),
    # so measure the artifact exactly as it lands on disk (CRLF on Windows).
    written = content.replace("\r\n", "\n").replace("\n", os.linesep)
    data = written.encode("utf-8")
    report = {}
    for name in readers:
        cap = (merged.get(name) or {}).get("context_hard_cap_bytes")
        if not (isinstance(cap, int) and not isinstance(cap, bool)):
            cap = None
        report[name] = {
            "entry-file": {
                "bytes": len(data),
                "lines": len(content.splitlines()),
                "tokens_est": len(data) // 4,
                "cap": cap,
                "cap_kind": "hard-bytes" if cap is not None else None,
            }
        }
    findings = context_budget.check_over_hard_cap(
        project_root, readers, merged, None, report=report
    )
    if findings:
        rel = target_path.relative_to(project_root).as_posix()
        raise SyncError(
            f"context.over-hard-cap: {rel} — {findings[0].message}; "
            "refusing to write a context file a reader truncates"
        )


def _write_reader_context(
    target_path: Path,
    content: str,
    *,
    agent_meta_root: Path | None,
    project_root: Path,
    config: dict | None,
    provider_config: dict | None,
    dry_run: bool,
) -> None:
    """The single write chokepoint for reader-measured context files (IC-10).

    Every physical context file read by one or more active providers must be
    measured against each reader's ``context_hard_cap_bytes`` before it lands on
    disk: a file at or above the smallest reader cap is silently truncated by
    the runtime, so the sync aborts instead of writing it
    (:func:`enforce_context_hard_cap`). Routing every such write through this one
    helper keeps the guard from being bypassed by a newly added write path.
    When the reader set cannot be resolved (``config`` / ``provider_config`` /
    ``agent_meta_root`` absent on auxiliary back-compat paths) the write
    proceeds unchanged — exactly as before this guard existed.
    """
    if (
        config is not None
        and provider_config is not None
        and agent_meta_root is not None
    ):
        enforce_context_hard_cap(
            agent_meta_root, project_root, config, provider_config,
            target_path, content,
        )
    if not dry_run:
        target_path.write_text(content, encoding="utf-8")


def _write_dispatch_depth(
    agent_meta_root: Path,
    project_root: Path,
    provider: str,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Write the capability-gated ``[agents] max_depth`` config for a provider."""
    from .dispatch_depth import write_dispatch_depth_config
    from .providers import load_provider_capabilities

    pc = provider_config.get(provider) or {}
    capabilities = load_provider_capabilities(agent_meta_root).get(provider, {})
    for rel in write_dispatch_depth_config(project_root, pc, capabilities, dry_run):
        log.action("WRITE", rel, "[agents] max_depth >= required depth")


def _managed_notes_as_html_comment(
    agent_meta_root: Path,
    config: dict | None,
    provider: str,
    provider_config: dict | None,
) -> bool:
    """Whether the managed-block maintainer notes may become an HTML comment.

    IC-08 (C6): only a context file whose *sole* reader strips HTML comments
    before injection (capability ``strips_html_comments``) may hide its
    maintainer/provenance notes in a ``<!-- … -->`` block; a shared file (more
    than one reader) never does. Capability-driven via ``merged_caps`` — no
    provider-name branch. Without the ``compact`` opt-in every render keeps the
    notes visible, so the output stays byte-identical (AC-23).
    """
    from .context_profile import context_profile_variables
    from .providers import load_provider_capabilities
    from .rule_channels import merged_caps

    config = config or {}
    shared_users = _shared_context_users(
        provider, provider_config, config, tolerate_unknown=True
    )
    if len(shared_users) != 1:
        return False
    compact = (
        context_profile_variables(config, provider, shared_users).get(
            "CONTEXT_PROFILE_COMPACT"
        )
        == "true"
    )
    if not compact:
        return False
    caps = merged_caps(
        provider, provider_config or {}, load_provider_capabilities(agent_meta_root)
    )
    return bool(caps.get("strips_html_comments"))


def render_managed_html_block(
    target_path: Path,
    project_root: Path,
    variables: dict,
    log: SyncLog,
    agent_meta_root: Path,
    provider: str,
    pc: dict | None = None,
    adapter_line: str | None = None,
    platform_vars: dict | None = None,
    config: dict | None = None,
    provider_config: dict | None = None,
) -> str:
    """Render the HTML-style managed block for *target_path* (no writes).

    Shared by the full-sync writer (:func:`_update_managed_html_block`) and the
    narrow ``--regenerate-managed-blocks`` path (issue #1695), so both produce
    byte-identical blocks from the same source-derived variables/templates.

    For providers with ``has_dedicated_context_file`` the per-agent table is
    dropped (the harness injects agent descriptions natively); other providers
    keep the full table via ``{{AGENT_HINTS}}``.
    """
    rel = str(target_path.relative_to(project_root))
    render_vars = variables
    _has_dedicated = (pc or {}).get("has_dedicated_context_file", False)
    if _has_dedicated and "AGENT_HINTS_CLAUDE" in variables:
        render_vars = {**variables, "AGENT_HINTS": variables["AGENT_HINTS_CLAUDE"]}
    render_vars = {
        **render_vars,
        "CONTEXT_MANAGED_NOTES_AS_COMMENT": (
            "true"
            if _managed_notes_as_html_comment(
                agent_meta_root, config, provider, provider_config
            )
            else "false"
        ),
    }

    builder = TemplateBuilder(agent_meta_root / "templates" / "context")
    try:
        new_managed = builder.build("claude-managed", render_vars)
    except FileNotFoundError:
        log.warning(f"claude-managed template missing — using minimal inline fallback for {rel}.")
        new_managed = (
            "<!-- agent-meta:managed-begin -->\n"
            "<!-- Dieser Block wird von sync.py bei jedem sync automatisch aktualisiert. -->\n"
            "{{PROVIDER_ROUTING}}\n"
            "Generiert von agent-meta v{{AGENT_META_VERSION}} — `{{AGENT_META_DATE}}`\n"
            "{{AGENT_HINTS}}\n"
            "<!-- agent-meta:managed-end -->"
        )
        new_managed = substitute(new_managed, render_vars, "inline fallback", log)

    # For AGENTS.md, also inject dynamic content into the managed block:
    # 1. Provider agent locations (stays in sync with deactivations)
    # 2. Rules pointer (all providers share AGENTS.md, so all must produce
    #    the same managed block content to avoid ping-pong updates).
    if target_path.name == "AGENTS.md":
        agent_locations = variables.get("AGENT_LOCATIONS", "")
        if agent_locations:
            new_managed = new_managed.replace(
                '<!-- agent-meta:managed-end -->',
                f'\n## Agents\n\n{agent_locations}\n\n<!-- agent-meta:managed-end -->',
            )
        new_managed = new_managed.replace(
            '<!-- agent-meta:managed-end -->',
            '\n## Regeln\n\n> **Regeln:** Alle Regeln werden nativ über den Provider-Rules-Mechanismus geladen.\n\n<!-- agent-meta:managed-end -->',
        )

    if adapter_line:
        new_managed = _inject_adapter_line(new_managed, adapter_line)

    new_managed = _apply_platform_context_substitution(
        new_managed, platform_vars, rel, log
    )
    return new_managed


def render_managed_block_for_provider(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    provider: str,
    provider_config: dict,
    target_name: str | None = None,
    adapter_line: str | None = None,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> str | None:
    """Render ONLY the managed block for one provider context file.

    Capability-driven dispatch mirrors :func:`_dispatch_context_strategy` so the
    narrow ``--regenerate-managed-blocks`` path (issue #1695) produces the same
    source-derived block as a full sync without touching the static header,
    footer, settings, agents, rules or any other file. Returns ``None`` when the
    provider has no managed-block context strategy.

    ``active_set`` is the per-sync ActiveSet, forwarded unchanged to the shared
    renderers (never resolved here).
    """
    pc = (provider_config or {}).get(provider, {})
    if _has_capability(pc, "context-embedded-rules") or _shares_context_with_embedded_rules(
        provider, pc, provider_config or {}
    ):
        block = _build_managed_block(
            agent_meta_root, config, variables, log,
            provider=provider, provider_config=provider_config,
            project_root=project_root, target_name=target_name,
            platform_vars=platform_vars, active_set=active_set,
        )
        return block.rstrip("\n")
    if _has_capability(pc, "context-config-comment"):
        context_file = pc.get("context_file")
        if not context_file:
            return None
        from .extensions import render_managed_block

        local_vars = dict(variables)
        hints = _position_aware_agent_hints(
            config, provider, provider_config, agent_meta_root, context_file,
            active_set=active_set,
            position=local_vars.get("ORCH_TOPOLOGY_EFFECTIVE", "neutral"),
        )
        local_vars["AGENT_HINTS"] = hints["AGENT_HINTS"]
        block = render_managed_block(local_vars, context_file, log, agent_meta_root)
        block = _apply_platform_context_substitution(
            block, platform_vars, context_file, log
        )
        block = omit_unresolved_placeholder_lines(block, log, context_file)
        return block.rstrip("\n")
    if _has_capability(pc, "context-managed-block"):
        context_file = target_name or pc.get("context_file")
        if not context_file:
            return None
        target_path = safe_path(project_root, context_file)
        local_vars = dict(variables)
        hints = _position_aware_agent_hints(
            config, provider, provider_config, agent_meta_root, context_file,
            active_set=active_set,
            position=local_vars.get("ORCH_TOPOLOGY_EFFECTIVE", "neutral"),
        )
        if pc.get("has_dedicated_context_file", False):
            local_vars["AGENT_HINTS_CLAUDE"] = hints["AGENT_HINTS_CLAUDE"]
        else:
            local_vars["AGENT_HINTS"] = hints["AGENT_HINTS"]
        block = render_managed_html_block(
            target_path, project_root, local_vars, log, agent_meta_root,
            provider, pc, adapter_line=adapter_line, platform_vars=platform_vars,
            config=config, provider_config=provider_config,
        )
        return block.rstrip("\n")
    return None


def _update_managed_html_block(
    target_path: Path,
    project_root: Path,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    agent_meta_root: Path,
    provider: str = "Claude",
    pc: dict | None = None,
    adapter_line: str | None = None,
    platform_vars: dict | None = None,
    config: dict | None = None,
    provider_config: dict | None = None,
) -> None:
    """Update the HTML-style managed block in a context file.

    For Claude, the per-agent table is dropped from the managed block:
    Claude Code injects agent descriptions natively, so the table would be a
    duplication. Other providers keep the full table via {{AGENT_HINTS}}.

    If the file already exists but has no agent-meta marker at all — e.g. a
    third-party tool (Headroom/RTK and similar wrapper proxies) created it
    first without ever running sync.py — the foreign content is never
    discarded. The managed block is inserted above it instead, so agent-meta
    initializes itself alongside the pre-existing content rather than never
    initializing at all.
    """

    existing = target_path.read_text(encoding="utf-8")
    managed_pattern = MANAGED_BLOCK_RE
    rel = str(target_path.relative_to(project_root))
    if _has_duplicate_managed_block(existing):
        log.warning(
            f"{rel}: contains more than one agent-meta managed block — only the "
            "first block is replaced; remove the duplicate marker pair to keep "
            "the file consistent."
        )
    new_managed = render_managed_html_block(
        target_path, project_root, variables, log, agent_meta_root,
        provider=provider, pc=pc, adapter_line=adapter_line,
        platform_vars=platform_vars, config=config, provider_config=provider_config,
    )

    if not managed_pattern.search(existing):
        if not new_managed.strip():
            log.warning(
                f"{rel}: exists but has no agent-meta marker, and the managed "
                "block could not be rendered — leaving the file untouched. "
                "Add the following block manually at the desired location:\n"
                "  <!-- agent-meta:managed-begin -->\n"
                "  <!-- agent-meta:managed-end -->"
            )
            return
        new_content = _insert_managed_block_above_foreign_content(existing, new_managed)
        if config is not None and provider_config is not None:
            enforce_context_hard_cap(
                agent_meta_root, project_root, config, provider_config,
                target_path, new_content,
            )
        log.action(
            "INIT", rel,
            "managed block inserted — file existed without an agent-meta "
            "marker (foreign content preserved below)",
        )
        if not dry_run:
            target_path.write_text(new_content, encoding="utf-8")
        return

    # Function replacement: new_managed is rendered template content and
    # must be inserted verbatim (#674 escape-safety).
    new_content = managed_pattern.sub(lambda _m: new_managed, existing, count=1)
    if new_content != existing:
        if config is not None and provider_config is not None:
            enforce_context_hard_cap(
                agent_meta_root, project_root, config, provider_config,
                target_path, new_content,
            )
        log.action("UPDATE", rel, "managed block")
        if not dry_run:
            target_path.write_text(new_content, encoding="utf-8")
    else:
        log.note_unchanged(rel)


def _insert_managed_block_above_foreign_content(existing: str, new_managed: str) -> str:
    """Prepend a freshly rendered managed block above pre-existing foreign content.

    Used when a context file already exists but was never initialized by
    agent-meta (no ``agent-meta:managed-begin/-end`` marker) — e.g. created by
    a third-party tool such as Headroom/RTK. The foreign content is kept
    byte-for-byte as a trailing block, mirroring how ``_split_injected_footer_tail``
    already treats agent-injected trailing blocks below agent-meta's own
    managed block.
    """
    stripped = existing.strip()
    if not stripped:
        return new_managed.rstrip("\n") + "\n"
    return new_managed.rstrip("\n") + "\n\n" + existing


def _position_aware_agent_hints(
    config: dict,
    provider: str,
    provider_config: dict,
    agent_meta_root: Path,
    target_name: str | None,
    *,
    active_set,
    position: str,
) -> dict[str, str]:
    """Render ``AGENT_HINTS``/``AGENT_HINTS_CLAUDE`` for the physical target file.

    The entry hint is a position statement, so it must be true for EVERY reader
    of the file this render writes (SPEC orchestrator topology §5-G5/AC-20):

    * provider-own file -> the provider's own ``position`` (Stage 4 resolved it
      once and put it into ``variables``; this helper never re-resolves it);
    * shared file -> the positions of ALL active sharers, resolved with the ONE
      shared resolver (:func:`lib.topology.resolve_topology`, same ``config``
      and per-sync ``active_set``). All agree -> that position; they disagree
      -> ``"neutral"`` (no statement that would be false for one of them).

    Sharers are iterated sorted so the result can never depend on the
    ``provider_config`` insertion order (no sync-order oscillation).
    """
    from .providers import load_provider_capabilities, resolve_providers
    from .topology import resolve_topology

    orch_config = config.get("orchestrator", {})
    orch_config = orch_config if isinstance(orch_config, dict) else {}
    overrides = orch_config.get("provider-overrides", {})
    overrides = overrides if isinstance(overrides, dict) else {}

    shared_users = _shared_context_users(
        provider, provider_config, config, target_name=target_name,
        # Defensive for synthetic provider catalogs (unit tests/adapters): the
        # real sync validates the catalog at config-load time, so this only
        # affects callers that pass a provider_config the project never names.
        tolerate_unknown=True,
    )
    # Legacy callers (unit tests, ``_build_managed_block``) pass a plain role
    # set where the sync pipeline passes the per-sync ActiveSet. ``build_agent_hints``
    # expects the object form; the historical behaviour for the plain form is
    # "resolve locally", so normalise instead of crashing.
    hint_active_set = active_set if hasattr(active_set, "roles") else None
    active_providers = set(
        resolve_providers(config, provider_config or {}, tolerate_unknown=True)
    )
    capabilities = load_provider_capabilities(agent_meta_root)

    positions: dict[str, str] = {}
    for sharer in sorted(shared_users):
        if sharer == provider:
            # Authoritative for the renderer's own provider: Stage 4 already
            # resolved it (never a fourth resolution).
            positions[sharer] = position
            continue
        if sharer not in active_providers:
            # An inactive sharer never writes the file, so its position cannot
            # be contradicted (IC-15 no. 1: only active sharers count).
            continue
        override = overrides.get(sharer)
        positions[sharer] = resolve_topology(
            config,
            sharer,
            provider_config=provider_config,
            capabilities=capabilities.get(sharer, {}),
            mode=_resolve_orch_mode(
                orch_config, override if isinstance(override, dict) else None
            ),
            active_set=active_set,
        ).effective

    distinct = set(positions.values())
    chosen = positions.get(provider, position) if len(distinct) <= 1 else "neutral"

    # build_agent_hints owns the main-chat branch; give it the CURRENT
    # provider's mode (provider override first) instead of the project-global
    # one, so a provider-scoped main-chat renders the main-chat wording.
    provider_override = overrides.get(provider)
    provider_mode = _resolve_orch_mode(
        orch_config, provider_override if isinstance(provider_override, dict) else None
    )
    render_config = dict(config)
    render_orch = dict(orch_config)
    render_orch["mode"] = provider_mode
    render_config["orchestrator"] = render_orch

    return {
        "AGENT_HINTS": build_agent_hints(
            render_config, agent_meta_root, include_table=True,
            active_set=hint_active_set, position=chosen,
        ),
        "AGENT_HINTS_CLAUDE": build_agent_hints(
            render_config, agent_meta_root, include_table=False,
            active_set=hint_active_set, position=chosen,
        ),
    }


def _sync_managed_block_context(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    target_name: str | None = None,
    adapter_line: str | None = None,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> None:
    """Strategy for providers with a context file using HTML managed blocks.

    ``target_name`` overrides the physical filename chosen by the
    ``per-provider`` dispatch (IC-09); ``adapter_line`` is the provider-native
    core reference injected into the managed block when the provider reads an
    adapter file. Both default to the legacy single-file behaviour.

    ``active_set`` is the per-sync ActiveSet (IC-17/AC-30), required keyword and
    never resolved here. The provider-scoped ``ORCH_TOPOLOGY_EFFECTIVE_*`` flags
    are read from the passed ``variables`` dict (Stage 4 owns the resolution);
    this strategy never re-resolves the position.
    """

    pc = provider_config[provider]
    context_file = target_name or pc.get("context_file")
    if not context_file:
        return
    target_path = safe_path(project_root, context_file)
    template_name = pc.get("context_template")
    template_path = agent_meta_root / template_name if template_name else None

    # build_agent_hints is imported at module top level — agents does not import
    # context, so the helper below can call it directly (Issue #478 cleanup,
    # guarded by tests/test_import_acyclicity.py).
    # Driven by the `has_dedicated_context_file` capability flag (issue #631)
    # instead of a literal `provider == "Claude"` check -- Claude is the only
    # provider with dedicated context-file handling today (own static-header
    # builder, own settings.json init path in sync.py), but a future provider
    # can opt into the same treatment via config/ai-providers.yaml alone.
    has_dedicated = pc.get("has_dedicated_context_file", False)

    variables = variables.copy()
    # G5/AC-20: the entry hint is a position statement. The decision (own file
    # vs. shared file, mixed sharer positions) lives here, where provider,
    # target file and sharer set are known; ``build_agent_hints`` only selects
    # the text block. The provider's own position comes from the Stage-4 flags
    # already present in ``variables`` (never re-resolved here).
    position = variables.get("ORCH_TOPOLOGY_EFFECTIVE", "neutral")
    hints = _position_aware_agent_hints(
        config, provider, provider_config, agent_meta_root, context_file,
        active_set=active_set, position=position,
    )
    if has_dedicated:
        variables["AGENT_HINTS_CLAUDE"] = hints["AGENT_HINTS_CLAUDE"]
    else:
        variables["AGENT_HINTS"] = hints["AGENT_HINTS"]

    # Claude's CLAUDE.md static part is handled by sync_claude_md_static() in the
    # main sync loop; this strategy only refreshes the managed block for Claude.
    # For every other managed-block provider we also regenerate the static header
    # here (same hash-drift detection), when a static template is configured.
    if not has_dedicated:
        _ensure_context_file(
            project_root, agent_meta_root, target_path, template_path, variables, config,
            log, dry_run,
            fallback_agent_dir=pc.get("agents_dir", f".{provider.lower()}/agents"),
            platform_vars=platform_vars,
            provider_config=provider_config,
        )
        if target_path.exists():
            _regenerate_static_context(
                project_root, target_path, template_path, variables, log, dry_run,
                rel_label=context_file, source_label=template_name or context_file,
                rebuild_footer=True,
                platform_vars=platform_vars,
                config=config, provider_config=provider_config,
                agent_meta_root=agent_meta_root,
            )
    if target_path.exists():
        _update_managed_html_block(
            target_path, project_root, variables, log, dry_run, agent_meta_root,
            provider, pc, adapter_line=adapter_line, platform_vars=platform_vars,
            config=config, provider_config=provider_config,
        )

    # Claude settings files are initialized by the dedicated helpers in sync.py.
    if not has_dedicated:
        _init_provider_settings_json(
            project_root, pc, agent_meta_root, variables, log, dry_run,
            provider=provider, config=config,
        )


def _sync_opencode_context(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    target_name: str | None = None,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> None:
    """Strategy for Opencode: rules embedded into AGENTS.md managed block.

    ``target_name`` overrides the physical filename chosen by the
    ``per-provider`` dispatch (IC-09); it defaults to the provider's
    ``context_file``.

    ``active_set`` is the per-sync ActiveSet (IC-17/AC-30), required keyword
    and never resolved here: the effective-topology position arrives already
    resolved in ``variables`` (Stage 4). The set is forwarded to the
    managed-block render, which uses it to keep the position axis of a
    *shared* physical file deterministic (G5/AC-20).
    """

    pc = provider_config[provider]
    context_file = target_name or pc.get("context_file")  # AGENTS.md
    if not context_file:
        raise SyncError(
            f"Provider '{provider}' has no 'context_file' configured"
            " and no target name was given"
        )
    target_path = safe_path(project_root, context_file)
    template_name = pc.get("context_template")
    template_path = agent_meta_root / template_name if template_name else None

    if not target_path.exists():
        if template_path and template_path.exists():
            fallback_partials = template_path.parent.parent / "context" / "partials"
            builder = TemplateBuilder(template_path.parent, fallback_partials_dir=fallback_partials)
            ocontent = builder.build(template_path.stem, variables)
        else:
            project_name = _project_name(config, variables)
            ocontent = (
                f"# {project_name}\n\n"
                "<!-- agent-meta:managed-begin -->\n"
                "<!-- agent-meta:managed-end -->\n"
            )
        ocontent = _apply_platform_context_substitution(
            ocontent, platform_vars, context_file, log
        )
        log.action("INIT", context_file, template_name or "minimal fallback")
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
        _write_reader_context(
            target_path, ocontent,
            agent_meta_root=agent_meta_root, project_root=project_root,
            config=config, provider_config=provider_config, dry_run=dry_run,
        )

    # Refresh the static header AND footer from the template on every sync so the
    # dynamic `## Agents` provider list never freezes at INIT (same header+footer
    # regeneration the managed-block providers get). The managed block and any
    # agent-injected trailing block are preserved verbatim.
    if target_path.exists():
        _regenerate_static_context(
            project_root, target_path, template_path, variables, log, dry_run,
            rel_label=context_file, source_label=template_name or context_file,
            rebuild_footer=True,
            platform_vars=platform_vars,
            config=config, provider_config=provider_config,
            agent_meta_root=agent_meta_root,
        )

    managed_pattern = MANAGED_BLOCK_RE
    if dry_run and not target_path.exists():
        log.action("UPDATE", context_file, "managed block (agent hints + rules)")
    else:
        existing = target_path.read_text(encoding="utf-8")
        new_managed = _build_managed_block(
            agent_meta_root, config, variables, log,
            provider=provider, provider_config=provider_config, project_root=project_root,
            target_name=target_name,
            platform_vars=platform_vars,
            active_set=active_set,
        )
        # The "agents-managed" template ends with a trailing newline after its
        # own closing marker, but managed_pattern's match never consumes any
        # whitespace after "-->" (only \s* before it) — so the old matched
        # span always ends exactly at "-->". Replacing that span with text
        # that ends in "-->\n" inserts one extra newline into the untouched
        # footer every single sync run, compounding forever (#434). Strip it
        # so match and replacement share the same boundary.
        new_managed = new_managed.rstrip("\n")
        if managed_pattern.search(existing):
            # Function replacement keeps the rendered block verbatim (#674).
            new_content = managed_pattern.sub(lambda _m: new_managed, existing, count=1)
            if new_content != existing:
                enforce_context_hard_cap(
                    agent_meta_root, project_root, config, provider_config,
                    target_path, new_content,
                )
                log.action("UPDATE", context_file, "managed block (agent hints + rules)")
                if not dry_run:
                    target_path.write_text(new_content, encoding="utf-8")
            else:
                log.note_unchanged(context_file)
        elif not new_managed.strip():
            log.warning(
                f"{context_file}: exists but has no agent-meta marker, and the "
                "managed block could not be rendered — leaving the file untouched. "
                "Add the following block manually at the desired location:\n"
                "  <!-- agent-meta:managed-begin -->\n"
                "  <!-- agent-meta:managed-end -->"
            )
        else:
            # File already existed but was never initialized by agent-meta —
            # e.g. created by a third-party tool (Headroom/RTK and similar
            # wrapper proxies) without our marker. Insert the managed block
            # above the foreign content instead of leaving it uninitialized
            # forever or discarding what is already there.
            new_content = _insert_managed_block_above_foreign_content(existing, new_managed)
            enforce_context_hard_cap(
                agent_meta_root, project_root, config, provider_config,
                target_path, new_content,
            )
            log.action(
                "INIT", context_file,
                "managed block inserted — file existed without an agent-meta "
                "marker (foreign content preserved below)",
            )
            if not dry_run:
                target_path.write_text(new_content, encoding="utf-8")

    # Bootstrap block cleanup: registry-keyed, provider-scoped markers.
    _cleanup_bootstrap_block(target_path, config, provider_config, log, dry_run,
                              project_root=project_root, agent_meta_root=agent_meta_root)

    # IC-15 Nr. 9 / F-07: only harnesses that read AGENTS.personal.md get the
    # file (data key, no provider-name branch).
    if pc.get("personal_agents_file", True):
        init_opencode_personal(agent_meta_root, project_root, log, dry_run)
    _init_provider_settings_json(
        project_root, pc, agent_meta_root, variables, log, dry_run,
        provider=provider, config=config,
    )


def _cleanup_bootstrap_block(
    target_path: Path,
    config: dict,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    project_root: Path | None = None,
    agent_meta_root: Path | None = None,
) -> None:
    """Registry-keyed cleanup of provider-scoped bootstrap markers.

    Iterates the bootstrap registry (``inject-bootstrap-instructions``
    providers): a provider's ``:{marker_id}`` sub-block is kept iff the
    provider is active, otherwise removed. The legacy id-less pair
    (``<!-- agent-meta:bootstrap-begin -->`` … ``end``) is discarded once
    without attribution — two providers may have overwritten the same block,
    so no author can be reconstructed (M-6, design §3.5). User notes outside
    the managed markers are never touched.
    """
    from .bootstrap import BootstrapEngine
    from .providers import resolve_providers

    if not target_path.exists():
        return

    active = set(resolve_providers(config, provider_config))
    root = agent_meta_root or Path(__file__).resolve().parents[2]
    engine = BootstrapEngine(config_dir=root / "config")

    content = target_path.read_text(encoding="utf-8")
    original = content

    # 1. Legacy id-less pair: discard once (M-6). The ``\s*`` before ``-->``
    #    never matches a scoped ``:{marker_id}`` marker.
    legacy_pattern = re.compile(
        r"<!--\s*agent-meta:bootstrap-begin\s*-->.*?<!--\s*agent-meta:bootstrap-end\s*-->",
        re.DOTALL,
    )
    has_legacy = legacy_pattern.search(content) is not None
    content = legacy_pattern.sub("", content)

    # 2. Provider-scoped sub-blocks: keep active, drop inactive — registry-keyed,
    #    never a provider-name literal (provider-agnostic policy).
    removed: list[str] = []
    for provider in engine.injecting_providers():
        if provider in active:
            continue
        marker_id = engine.marker_id_for(provider)
        scoped_pattern = re.compile(
            rf"<!--\s*agent-meta:bootstrap-begin:{re.escape(marker_id)}\s*-->"
            rf".*?<!--\s*agent-meta:bootstrap-end:{re.escape(marker_id)}\s*-->",
            re.DOTALL,
        )
        content, n_removed = scoped_pattern.subn("", content)
        if n_removed:
            removed.append(marker_id)

    if content == original:
        return

    # Normalise blank runs only below the managed block: bootstrap markers live
    # in the injected footer tail, and a whole-file `\n{3,}` collapse would
    # rewrite the managed block (breaking shared-AGENTS.md convergence, AC-05).
    managed_end = re.search(r"<!--\s*agent-meta:managed-end\s*-->", content)
    if managed_end:
        head, tail = content[: managed_end.end()], content[managed_end.end():]
        content = head + re.sub(r"\n{3,}", "\n\n", tail)
    else:
        content = re.sub(r"\n{3,}", "\n\n", content)

    rel_label = (str(target_path.relative_to(project_root))
                 if project_root else target_path.name)
    details: list[str] = []
    if has_legacy:
        details.append("removed legacy bootstrap block")
    if removed:
        details.append(f"removed inactive marker(s): {', '.join(removed)}")
    log.action("CLEANUP", rel_label, "; ".join(details) or "bootstrap markers normalised")
    _write_reader_context(
        target_path, content,
        agent_meta_root=agent_meta_root, project_root=project_root,
        config=config, provider_config=provider_config, dry_run=dry_run,
    )


# IC-15 Nr. 10 / AC-10 (F-14): the Continue context file must never ship an
# unresolved `{{UPPER_SNAKE}}` placeholder (study 3.8 measured `{{PLATFORM}}` /
# `{{BUILD_COMMAND}}` in `.continue/rules/project-context.md`). Same policy as
# IC-15 Nr. 19 for `--create-ext`: a line whose project variable is unset is
# omitted instead of written literally. A line without placeholders survives
# byte-for-byte, so a fully configured project renders unchanged.
_UNRESOLVED_PLACEHOLDER_RE = re.compile(r"\{\{[A-Z][A-Z0-9_]*\}\}")


def omit_unresolved_placeholder_lines(
    text: str, log: SyncLog | None = None, label: str = ""
) -> str:
    """Drop whole lines still carrying an unresolved ``{{VAR}}`` placeholder.

    Provider-agnostic helper (no provider literal); consumed by the Continue
    context writer and the run1-convergence pass so both agree on the exact
    emitted bytes (AC-4 fixpoint). Every discarded line is recorded at debug
    level (F13) so a silently dropped directive stays diagnosable instead of
    vanishing without a trace.
    """
    kept: list[str] = []
    for line in text.splitlines(keepends=True):
        if _UNRESOLVED_PLACEHOLDER_RE.search(line):
            if log is not None:
                log.debug(label or "context",
                          f"omitted unresolved placeholder line: {line.strip()}")
        else:
            kept.append(line)
    return "".join(kept)


def _sync_continue_context(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> None:
    """Strategy for Continue: project-context.md + config.yaml comment block."""
    from .extensions import render_managed_block, update_managed_block

    pc = provider_config[provider]
    context_file = pc.get("context_file")
    if context_file:
        # G5/AC-20 + AC-16: the Continue context file is provider-own, so its
        # entry hint must keep the position text (this repo: the historic
        # ``subagent`` wording). The provider-less global ``AGENT_HINTS`` from
        # ``config.build_variables`` is neutral, so overwrite it here for this
        # provider's dict. The dict is the same per-provider object handed to
        # ``sync_pipeline.converge_managed_block_context`` right after this
        # strategy, so the run-1 fixpoint renders the SAME bytes (AC-4) instead
        # of falling back to the neutral global value.
        hints = _position_aware_agent_hints(
            config, provider, provider_config, agent_meta_root, context_file,
            active_set=active_set,
            position=variables.get("ORCH_TOPOLOGY_EFFECTIVE", "neutral"),
        )
        variables["AGENT_HINTS"] = hints["AGENT_HINTS"]
        ctx_path = safe_path(project_root, context_file)
        template_path = agent_meta_root / pc["context_template"]
        rel_ctx = str(ctx_path.relative_to(project_root.resolve()))
        if is_absent_gitignored_target(ctx_path, dry_run):
            log.skip(rel_ctx, "absent (target root gitignored)")
        elif not ctx_path.exists():
            if template_path.exists():
                fallback_partials = template_path.parent.parent / "context" / "partials"
                builder = TemplateBuilder(template_path.parent, fallback_partials_dir=fallback_partials)
                ccontent = builder.build(template_path.stem, variables)
                source_label = pc["context_template"]
            else:
                ccontent = (
                    f"# {variables.get('PROJECT_NAME', 'Project Context')}\n\n"
                    f"{variables.get('PROJECT_CONTEXT', '')}\n\n"
                    "<!-- agent-meta:managed-begin -->\n"
                    "<!-- agent-meta:managed-end -->\n\n"
                    "## Agent Rules\n\n"
                    "Agent context files are in `.continue/rules/`.\n"
                    "Continue loads all Markdown files in this directory automatically as context.\n"
                )
                source_label = "minimal fallback (CONTINUE.project-template.md not found)"
            ccontent = _apply_platform_context_substitution(
                ccontent, platform_vars, rel_ctx, log
            )
            # IC-15 Nr. 10 (F-14): never scaffold unresolved placeholders.
            ccontent = omit_unresolved_placeholder_lines(ccontent, log, rel_ctx)
            log.action("INIT", rel_ctx, source_label)
            if not dry_run:
                ctx_path.parent.mkdir(parents=True, exist_ok=True)
                ctx_path.write_text(ccontent, encoding="utf-8")
        else:
            existing = ctx_path.read_text(encoding="utf-8")
            new_managed = render_managed_block(variables, context_file, log, agent_meta_root)
            new_managed = _apply_platform_context_substitution(
                new_managed, platform_vars, context_file, log
            )
            # IC-15 Nr. 10 (F-14): omit lines with unset project variables.
            new_managed = omit_unresolved_placeholder_lines(new_managed, log, context_file)
            managed_update_failed = False
            try:
                updated = update_managed_block(existing, new_managed)
            except ManagedBlockError as exc:
                log.warn(f"{ctx_path.relative_to(project_root.resolve())}: {exc} — skipped")
                updated = existing
                managed_update_failed = True
            if updated != existing:
                log.action("UPDATE", str(ctx_path.relative_to(project_root.resolve())),
                           "managed block refreshed")
                if not dry_run:
                    ctx_path.write_text(updated, encoding="utf-8")
            elif not managed_update_failed:
                log.note_unchanged(str(ctx_path.relative_to(project_root.resolve())))

    settings_file = pc.get("settings_file")
    if settings_file:
        settings_path = safe_path(project_root, settings_file)
        if settings_path.exists():
            _update_continue_config_managed_block(
                settings_path, variables, log, dry_run, project_root
            )
        else:
            rel_settings = str(settings_path.relative_to(project_root.resolve()))
            if is_absent_gitignored_target(settings_path, dry_run):
                log.skip(rel_settings, "absent (target root gitignored)")
            else:
                settings_template_rel = pc.get("settings_template")
                settings_template_path = (
                    agent_meta_root / settings_template_rel if settings_template_rel else None
                )
                if settings_template_path and settings_template_path.exists():
                    yaml_content = settings_template_path.read_text(encoding="utf-8")
                    source_label = settings_template_rel
                else:
                    yaml_content = (
                        "# Continue configuration\n"
                        "# See https://docs.continue.dev for full documentation\n"
                        "\n"
                        "# Agents are in .continue/agents/ - managed by agent-meta\n"
                        "# Project rules are in .continue/rules/ - managed by agent-meta\n"
                    )
                    source_label = "minimal fallback"
                    if settings_template_rel:
                        log.warning(f"{settings_template_rel} not found — using minimal fallback for {settings_file}")
                log.action("INIT", rel_settings, source_label)
                if not dry_run:
                    settings_path.parent.mkdir(parents=True, exist_ok=True)
                    settings_path.write_text(yaml_content, encoding="utf-8")
                    invalidate_yaml_cache(settings_path)


def _shares_context_with_embedded_rules(
    provider: str, pc: dict, provider_config: dict
) -> bool:
    """True if this provider's context_file is also rendered by an embedded-rules provider.

    Multiple providers can point `context_file` at the same physical file (e.g.
    Opencode/Gemini/Codex/ZCode/KimiCode all share AGENTS.md). That file can hold
    only ONE managed block, so every sharer must render byte-identical content —
    otherwise a lone `--check` reports a permanent, unfixable false "out of sync"
    (issue #638). The embedded-rules strategy is a strict superset of the plain
    managed-block strategy (it additionally inlines the rule bodies), so when any
    sharer uses `context-embedded-rules`, ALL sharers must use it too. This keeps
    the choice generic: it depends on the shared-file capability set, not on any
    hardcoded provider name, so a future provider that joins the shared file
    converges automatically.
    """
    context_file = pc.get("context_file")
    if not context_file:
        return False
    return any(
        p != provider
        and cfg.get("context_file") == context_file
        and "context-embedded-rules" in cfg.get("capabilities", [])
        for p, cfg in provider_config.items()
    )


_ADAPTER_MANAGED_INDEX = ".agent-meta-context-adapters-managed"


def _adapter_index_path(project_root: Path) -> Path:
    """Path of the managed index that authorizes generated adapter files."""
    return project_root / _ADAPTER_MANAGED_INDEX


def _record_adapter_managed(
    project_root: Path, adapter_file: str, log: SyncLog, dry_run: bool
) -> None:
    """Register a generated adapter file in the adapter managed index.

    The index is the rollback authorization (Task 6): only files listed here
    may be removed when the topology switches back to ``unified``. Existing
    entries are preserved so a multi-adapter catalog does not lose siblings
    across the per-provider calls of one sync run.
    """
    index_path = _adapter_index_path(project_root)
    previously_managed = bootstrap_previously_managed(
        project_root, index_path, glob_pattern="*",
    )
    write_managed_index(index_path, previously_managed | {adapter_file}, dry_run)


def _record_adapter_hash(project_root: Path, adapter_file: str, dry_run: bool) -> None:
    """Record the adapter's static-part hash for static-drift detection.

    Mirrors ``sync_claude_md_static``'s hash key/signature so a manual edit to
    the adapter's static header is detected the same way as the core context
    file. A missing/unreadable adapter is a silent no-op (nothing to hash).
    """
    target_path = safe_path(project_root, adapter_file)
    if not target_path.exists():
        return
    header, _managed, _footer = _split_context_file(
        target_path.read_text(encoding="utf-8")
    )
    _record_static_hash(
        project_root, adapter_file,
        _normalize_static_sig(_strip_user_notes(header)), dry_run,
    )


def _expected_adapter_files(
    config: dict, provider_config: dict, active_providers: list
) -> set[str]:
    """Adapter files still expected because ``per-provider`` is active.

    Empty in ``unified`` mode (the rollback case). Only providers opting in
    via ``context_adapter: true`` whose resolved topology is ``per-provider``
    contribute; every lookup is key-driven and fail-safe.
    """
    from .providers import context_topology

    expected: set[str] = set()
    if not isinstance(provider_config, dict):
        return expected
    for provider in active_providers:
        pc = provider_config.get(provider)
        if not isinstance(pc, dict) or pc.get("context_adapter") is not True:
            continue
        if context_topology(config, provider) != "per-provider":
            continue
        adapter_file = pc.get("context_adapter_file")
        if isinstance(adapter_file, str) and adapter_file.strip():
            expected.add(adapter_file)
    return expected


def rollback_context_adapters(
    project_root: Path,
    config: dict,
    provider_config: dict,
    active_providers: list,
    log: SyncLog,
    dry_run: bool,
) -> list[str]:
    """Tear down adapter artifacts that are no longer expected.

    The adapter managed index (``.agent-meta-context-adapters-managed``) is the
    sole authorization: only project-relative paths listed in it are ever
    deleted — a foreign/user file without an index entry is never touched. The
    switch ``per-provider`` -> ``unified`` therefore converges idempotently:
    every indexed adapter is removed backup-first via
    ``cleanup_stale_managed_files`` (its file content is preserved in a
    ``.sync-backup-<ts>`` sibling), and the index is dropped once no adapter
    remains managed. Each adapter file is re-created by the unified render if
    the provider still owns it. Returns the written backup paths.
    """
    index_path = _adapter_index_path(project_root)
    expected = _expected_adapter_files(config, provider_config, active_providers)
    tracked = bootstrap_previously_managed(project_root, index_path, glob_pattern="*")

    backups: list[str] = []
    if tracked:
        backups = cleanup_stale_managed_files(
            project_root, project_root, tracked, expected, log, dry_run,
            reason="context adapter no longer expected (topology rollback)",
            backup=True,
        )

    if expected:
        if tracked != expected:
            write_managed_index(index_path, expected, dry_run)
    elif not dry_run and index_path.exists():
        # No adapter remains: drop the now-empty index entirely so `unified`
        # stays byte-identical to a project that never opted in.
        try:
            index_path.unlink()
        except OSError as exc:
            log.warning(
                f"context adapter index '{index_path.name}': could not remove: "
                f"{type(exc).__name__}: {exc} — file left in place"
            )
    return backups


def _dispatch_context_strategy(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    target_name: str | None = None,
    adapter_line: str | None = None,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> None:
    """Capability-driven render dispatch shared by both topology modes.

    ``active_set`` is the per-sync ActiveSet (IC-17/AC-30), required keyword:
    it is forwarded unchanged to the three strategies so every context seam
    sees exactly the set the emission/rules seams used (AC-30). It is never
    resolved here and never defaulted.
    """
    pc = provider_config.get(provider, {})
    _write_dispatch_depth(
        agent_meta_root, project_root, provider, provider_config, log, dry_run
    )
    if _has_capability(pc, "context-embedded-rules") or _shares_context_with_embedded_rules(
        provider, pc, provider_config
    ):
        _sync_opencode_context(
            agent_meta_root, project_root, config, variables, log, dry_run,
            provider, provider_config, target_name=target_name,
            platform_vars=platform_vars, active_set=active_set,
        )
    elif _has_capability(pc, "context-config-comment"):
        _sync_continue_context(
            agent_meta_root, project_root, config, variables, log, dry_run,
            provider, provider_config, platform_vars=platform_vars,
            active_set=active_set,
        )
    elif _has_capability(pc, "context-managed-block"):
        _sync_managed_block_context(
            agent_meta_root, project_root, config, variables, log, dry_run,
            provider, provider_config, target_name=target_name,
            adapter_line=adapter_line, platform_vars=platform_vars,
            active_set=active_set,
        )


def _adapter_settings_activation(pc: dict) -> dict | None:
    """Resolve the provider-native settings key that names a context file.

    Two key-driven opt-ins share this resolver:

    * **Adapter activation** (``context_adapter_settings: true``): the native
      ``context_adapter_file`` is only read once a provider-native settings key
      names it (``context_adapter_settings_key``; worked example
      ``context.fileName`` in ``.gemini/settings.json``).
    * **Core filename settings** (``context_filename_settings_key``): a direct
      reader of the shared core (Gemini CLI reads ``GEMINI.md`` by default)
      gets its native settings key set to the resolved ``context_file`` so the
      runtime actually reads the generated core file (IC-15 Nr. 8 / AC-18).

    Both require a native ``settings_file`` and a non-blank provider-native
    dotted key; a missing piece degrades to ``None`` instead of guessing
    (never writes an unspecified key). Purely key-driven — no provider-name
    literal in any branch.
    """
    settings_file = pc.get("settings_file")
    if not (isinstance(settings_file, str) and settings_file.strip()):
        return None
    if pc.get("context_adapter_settings") is True:
        settings_key = pc.get("context_adapter_settings_key")
        target_file = pc.get("context_adapter_file")
    else:
        settings_key = pc.get("context_filename_settings_key")
        target_file = pc.get("context_file")
    if not (isinstance(settings_key, str) and settings_key.strip()):
        return None
    if not (isinstance(target_file, str) and target_file.strip()):
        return None
    return {
        "settings_file": settings_file,
        "settings_key": settings_key.strip(),
        "adapter_file": target_file,
    }


def _write_adapter_settings_activation(
    project_root: Path, activation: dict, log: SyncLog, dry_run: bool
) -> None:
    """Merge the provider-native settings key that names a context file.

    Only reached through ``_adapter_settings_activation`` (an explicit provider
    opt-in, adapter file or core filename). The dotted native key is set on the
    existing settings document, preserving sibling keys. A missing or
    non-mapping settings file is a ``log.warning`` — never a silent no-op and
    never a create-and-guess. Idempotent: once the key already names the file,
    the settings document is left untouched (no write, no action), so a second
    sync stays net-zero (AC-28).
    """
    settings_file = activation["settings_file"]
    settings_key = activation["settings_key"]
    adapter_file = activation["adapter_file"]
    settings_path = safe_path(project_root, settings_file)
    if not settings_path.exists():
        log.warning(
            f"context settings for '{adapter_file}' requires '{settings_file}' "
            "— settings file missing, activation skipped"
        )
        return
    document = load_json_file(settings_path, on_error="warn", default=None, log=log)
    if not isinstance(document, dict):
        log.warning(f"{settings_file}: not a JSON object — context settings skipped")
        return
    cursor = document
    parts = [part for part in settings_key.split(".") if part]
    if not parts:
        log.warning(f"{settings_file}: invalid settings key '{settings_key}' — activation skipped")
        return
    for part in parts[:-1]:
        branch = cursor.get(part)
        if not isinstance(branch, dict):
            branch = {}
            cursor[part] = branch
        cursor = branch
    if cursor.get(parts[-1]) == adapter_file:
        log.skip(settings_file, f"{settings_key} already set")
        return
    cursor[parts[-1]] = adapter_file
    if not dry_run:
        save_json_document(settings_path, document)
    log.action(
        "UPDATE", settings_file,
        f"native context settings: {settings_key}={adapter_file}",
    )


def sync_context_adapters_for_provider(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> None:
    """Write the adapter file of an adapter-capable provider (``per-provider``).

    The physical filename is selected here (IC-09, the render switch): an
    adapter-capable provider renders its ``context_adapter_file`` with the
    provider-native core reference line; a provider without the capability is
    never routed here. ``resolve_context_filename`` (IC-08) is not consulted —
    it feeds legacy cleanup only. A missing/blank adapter file is a
    ``log.warning`` + return (never silent); ``dry_run`` never writes.

    ``active_set`` is the per-sync ActiveSet (IC-17/AC-30), required keyword,
    forwarded to the dispatch unchanged.
    """
    pc = provider_config.get(provider, {})
    if pc.get("context_adapter") is not True:
        return
    adapter_file = pc.get("context_adapter_file")
    if not (isinstance(adapter_file, str) and adapter_file.strip()):
        log.warning(
            f"context_adapter enabled for provider '{provider}' but "
            "context_adapter_file is missing/empty — adapter render skipped"
        )
        return
    _dispatch_context_strategy(
        agent_meta_root, project_root, config, variables, log, dry_run,
        provider, provider_config,
        target_name=adapter_file,
        adapter_line=_adapter_reference_line(config, pc),
        platform_vars=platform_vars,
        active_set=active_set,
    )
    if safe_path(project_root, adapter_file).exists():
        _record_adapter_managed(project_root, adapter_file, log, dry_run)
        _record_adapter_hash(project_root, adapter_file, dry_run)
        activation = _adapter_settings_activation(pc)
        if activation is not None:
            _write_adapter_settings_activation(project_root, activation, log, dry_run)


def _apply_context_filename_settings(
    project_root: Path, pc: dict, log: SyncLog, dry_run: bool
) -> None:
    """Write the provider-native context-filename key for a direct core reader.

    AC-18 / IC-15 Nr. 8: Gemini CLI reads ``GEMINI.md`` by default, so the
    generated core (``AGENTS.md``) is only read once the native settings key
    names it (``context.fileName``). Key-driven via
    ``_adapter_settings_activation`` (``context_filename_settings_key``); the
    write is skipped when the named file does not exist, so a provider whose
    context render was skipped never gets a dangling settings pointer.
    """
    activation = _adapter_settings_activation(pc)
    if activation is None:
        return
    if not safe_path(project_root, activation["adapter_file"]).exists():
        return
    _write_adapter_settings_activation(project_root, activation, log, dry_run)


def _project_name(config: dict, variables: dict) -> str:
    """Project name from ``project.name``, else the PROJECT_NAME variable.

    A config without a ``project`` block only produces a schema warning at
    load time, so context generation must not crash on it.
    """
    return (config.get("project") or {}).get("name") or variables.get("PROJECT_NAME") or "project"


def resolve_context_target(
    config: dict, provider: str, provider_config: dict
) -> tuple[str, str | None] | None:
    """Resolve the effective context target ``(rel_path, adapter_line)``.

    Single source of truth for the full-sync writer (:func:`sync_context_for_provider`)
    and the narrow managed-block regeneration path (issue #1695). Mirrors the
    capability dispatch order of :func:`_dispatch_context_strategy`:
    embedded-rules (or shared with an embedded-rules provider), then
    config-comment, then managed-block. A ``context-config-comment`` provider
    ignores the per-provider ``target_name`` and always writes its own
    ``context_file``. Returns ``None`` when no managed-block context strategy
    applies.
    """
    from .providers import context_topology

    pc = (provider_config or {}).get(provider)
    if not isinstance(pc, dict) or not pc:
        return None
    embedded = _has_capability(pc, "context-embedded-rules") or (
        _shares_context_with_embedded_rules(provider, pc, provider_config or {})
    )
    config_comment = _has_capability(pc, "context-config-comment")
    managed = _has_capability(pc, "context-managed-block")
    if not (embedded or config_comment or managed):
        return None
    adapter_line: str | None = None
    if config_comment and not embedded:
        target = pc.get("context_file")
    elif context_topology(config, provider) == "per-provider":
        if pc.get("context_adapter") is True:
            target = pc.get("context_adapter_file")
            adapter_line = _adapter_reference_line(config, pc)
        else:
            target = _core_context_filename(config)
    else:
        target = pc.get("context_file")
    if not isinstance(target, str) or not target.strip():
        return None
    return target.strip(), adapter_line


def sync_context_for_provider(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
    platform_vars: dict | None = None,
    *,
    active_set,
):
    """Create or update the context file for a given provider.

    Dispatch is capability-driven:
      - context-embedded-rules → Opencode strategy
      - shares a context_file with an embedded-rules provider → Opencode strategy
        (the shared physical file must converge to one managed block, #638)
      - context-config-comment → Continue strategy (managed block + config.yaml comment)
      - context-managed-block  → generic HTML managed-block strategy

    In ``context_file.topology: per-provider`` the render target is selected
    per provider (IC-09): adapter-capable providers render their
    ``context_adapter_file`` via ``sync_context_adapters_for_provider``, every
    other provider renders the canonical core (``context_file.core_file``).
    The default ``unified`` topology keeps the exact legacy path.

    ``active_set`` is the per-sync ActiveSet (IC-17/AC-30), required keyword
    (no default — a ``None`` default would neuter the shared-set contract) and
    forwarded unchanged to every strategy. The provider-scoped
    ``ORCH_TOPOLOGY_EFFECTIVE_*`` flags are resolved once by
    ``sync_pipeline._sync_stage_contexts`` and arrive in ``variables``.
    """
    pc = provider_config.get(provider)
    if not pc:
        return

    from .providers import context_topology

    if context_topology(config, provider) == "per-provider":
        if pc.get("context_adapter") is True:
            # The adapter write owns its own provider-native settings activation.
            sync_context_adapters_for_provider(
                agent_meta_root, project_root, config, variables, log, dry_run,
                provider, provider_config,
                platform_vars=platform_vars,
                active_set=active_set,
            )
            return
        resolved = resolve_context_target(config, provider, provider_config)
        target_name = (
            resolved[0] if resolved is not None else _core_context_filename(config)
        )
        _dispatch_context_strategy(
            agent_meta_root, project_root, config, variables, log, dry_run,
            provider, provider_config,
            target_name=target_name,
            platform_vars=platform_vars,
            active_set=active_set,
        )
    else:
        _dispatch_context_strategy(
            agent_meta_root, project_root, config, variables, log, dry_run,
            provider, provider_config,
            platform_vars=platform_vars,
            active_set=active_set,
        )

    # IC-07 (Task 2b.4): the compact profile's rule REFERENCE sections reach
    # providers with a skills channel as <skills_dir>/<rule>/SKILL.md.
    sync_compact_reference_skills(
        agent_meta_root, project_root, config, variables, log, dry_run,
        provider, provider_config,
    )
    _apply_context_filename_settings(project_root, pc, log, dry_run)


def apply_settings_surface_shape(
    content: str,
    pc: dict,
    capabilities: dict | None = None,
    *,
    emit_default_agent: bool = True,
) -> str:
    """Apply the resolved settings-surface shape to a settings template body.

    Provider-neutral dispatch on the resolved ``mcp-config.format`` value ONLY
    (never on a provider name or ``surface-version``; the loader resolves the
    format, the writer consumes it). For the ``opencode-json-v2`` surface the
    dead top-level ``subagent_depth`` key is REMOVED (IC-15 Nr. 16 as amended by
    SPEC-OPENCODE-V2-SUPPORT-2026-10-22: the v2 parser discards a top-level
    ``subagent_depth``) and ``default_agent`` is emitted from the
    ``primary-role`` data key (OQ-4/AC-5). Every other format returns
    ``content`` byte-for-byte, so the shipped v1 surface stays frozen.

    ``emit_default_agent=False`` (#1090/D16) suppresses that one key: the init
    writer sets it when the primary role is not emitted for the provider
    (``orchestrator.mode: main-chat``), so a fresh project never gets a
    dangling entry point. Default ``True`` keeps the historical call sites
    unchanged.

    **Single ownership (spec Amendment B2):** this initial-template transform
    does NOT write ``experimental.subagent_depth``. That path is owned solely by
    ``opencode_v2_config.sync_opencode_v2_managed_keys`` (``build_managed_keys``:
    project option, else the capability ``required_depth``), so the managed-merge
    decision table — not the init writer — owns the state entry, a project
    override wins, and a v2→v1 rollback removes the key again. Writing it here
    first made a fresh project's value look untracked: a differing override was
    kept as a "user value" with a permanent warning (row 3), and an equal value
    was adopted with ``prior = value`` (row 3a) — so rollback left the key
    behind either way.

    The settings template is JSONC (``//`` comments); the transform parses it
    leniently and re-emits clean JSON. A template that cannot be parsed is
    returned unchanged (fail-soft — the settings init still writes it).
    ``capabilities`` is accepted for signature compatibility and deliberately
    unused: the depth is resolved by the managed-merge writer, not here.
    """
    mcp_config = pc.get("mcp-config") or {}
    if mcp_config.get("format") != "opencode-json-v2":
        return content
    stripped = strip_jsonc_comments(content)
    stripped = re.sub(r",\s*([}\]])", r"\1", stripped)
    try:
        document = json.loads(stripped)
    except (json.JSONDecodeError, ValueError):
        return content
    if not isinstance(document, dict):
        return content
    # Only the dead v1 key is removed; the depth itself belongs to the
    # managed-merge writer (Amendment B2, single ownership).
    document.pop("subagent_depth", None)
    primary_role = pc.get("primary-role")
    if emit_default_agent and isinstance(primary_role, str) and primary_role:
        document["default_agent"] = primary_role
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _project_config_for_init(project_root: Path) -> dict:
    """Re-read the canonical project config for the settings-init stage (#1090).

    ``sync_pipeline`` calls :func:`init_settings_json` without the already
    resolved config, so the per-provider orchestrator mode (needed to decide
    whether the primary role is emitted) would otherwise be unavailable and the
    init stage would fall back to the global variable. Fail-soft: a missing or
    unreadable project file yields ``{}`` (historical behaviour).
    """
    from .config import load_config

    for name in ("project.yaml", "project.json"):
        path = project_root / ".meta-config" / name
        if not path.exists():
            continue
        try:
            loaded = load_config(path)
        except (SystemExit, OSError, ValueError, SyncError):
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def _init_provider_settings_json(
    project_root: Path,
    pc: dict,
    agent_meta_root: Path,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str | None = None,
    config: dict | None = None,
    active_set=None,
) -> None:
    """Create provider settings skeleton once if it does not exist yet.

    ``config``/``active_set`` feed the #1090/D16 entry-point invariant: the
    init surface must omit ``default_agent`` exactly when
    ``active_set.role_emitted_for_provider`` says the primary role is not
    emitted for *this* provider (active-set allowlist or a provider-scoped
    ``orchestrator.mode: main-chat``). ``config=None`` re-reads the canonical
    project config; ``active_set=None`` is fail-open only for the allowlist
    (the provider mode is still resolved).
    """

    settings_file = pc.get("settings_file")
    if not settings_file:
        return
    settings_path = safe_path(project_root, settings_file)
    if settings_path.exists():
        log.skip(str(settings_path.relative_to(project_root)),
                 "already exists — not overwritten")
        return
    if is_absent_gitignored_target(settings_path, dry_run):
        log.skip(str(settings_path.relative_to(project_root)),
                 "absent (target root gitignored)")
        return

    settings_template_rel = pc.get("settings_template")
    settings_template_path = (
        agent_meta_root / settings_template_rel if settings_template_rel else None
    )
    if settings_template_path and settings_template_path.exists():
        content = substitute(
            settings_template_path.read_text(encoding="utf-8"),
            variables, settings_template_rel, log,
        )
        source_label = settings_template_rel
    else:
        # Minimal provider-agnostic JSON skeleton
        content = '{\n}\n'
        source_label = "minimal fallback"
        if settings_template_rel:
            log.warning(f"{settings_template_rel} not found — using minimal fallback for {settings_file}")
    capabilities = None
    if provider:
        try:
            from . import providers as _providers
            capabilities = (
                _providers.load_provider_capabilities(agent_meta_root) or {}
            ).get(provider)
        except Exception:
            capabilities = None
    # #1090/D16: a fresh project must not get an entry point that this sync
    # will not emit. Single source: ``active_set.role_emitted_for_provider``
    # resolves the active-set allowlist AND the effective orchestrator mode for
    # this provider (provider override first) — never a global variable, which
    # ignores provider-scoped modes and is passed before they exist.
    primary_role = pc.get("primary-role")
    emit_default_agent = True
    if isinstance(primary_role, str) and primary_role:
        if config is None:
            config = _project_config_for_init(project_root)
        if active_set is None and config:
            # Function-local import: ``active_set`` -> ``roles``/``variables``
            # and must not become a top-level context import.
            from .active_set import compute_active_set

            try:
                active_set = compute_active_set(
                    config, agent_meta_root, project_root, warn_sink=[]
                )
            except Exception:  # noqa: BLE001 - settings init is fail-soft
                active_set = None
        from .active_set import role_emitted_for_provider

        emit_default_agent = role_emitted_for_provider(
            primary_role, active_set, config, provider
        )
        # IC-7: fold the resolved topology into the SAME bool — no second
        # control parameter on ``apply_settings_surface_shape``. The role may be
        # emitted (as a subagent) while the position withholds the entry point.
        if emit_default_agent and provider and config is not None:
            from .providers import load_providers_config
            from .topology import resolve_topology, topology_explicit

            orch_config = config.get("orchestrator", {})
            if not isinstance(orch_config, dict):
                orch_config = {}
            provider_override = orch_config.get("provider-overrides", {})
            provider_override = (
                provider_override.get(provider)
                if isinstance(provider_override, dict) else None
            )
            if not isinstance(provider_override, dict):
                provider_override = None
            try:
                registry = load_providers_config(agent_meta_root) or {}
            except Exception:  # noqa: BLE001 - init is fail-soft
                registry = {}
            resolution = resolve_topology(
                config,
                provider,
                provider_config=registry,
                capabilities=capabilities or {},
                mode=_resolve_orch_mode(
                    orch_config, provider_override, validate=False
                ),
                active_set=active_set,
            )
            emit_default_agent = resolution.effective == "primary"
            if not topology_explicit(config, provider) and active_set is None:
                # No active-set information and no declared position: the
                # resolver cannot derive anything but its fail-safe. Keep the
                # historic emission instead of demoting on missing information.
                emit_default_agent = True
    content = apply_settings_surface_shape(
        content, pc, capabilities, emit_default_agent=emit_default_agent
    )
    log.action("INIT", str(settings_path.relative_to(project_root)), source_label)
    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        settings_path.write_text(content, encoding="utf-8")
        invalidate_yaml_cache(settings_path)


_CONTINUE_MANAGED_BEGIN = "# agent-meta:managed-begin"
_CONTINUE_MANAGED_END   = "# agent-meta:managed-end"


def _update_continue_config_managed_block(
    settings_path: Path,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    project_root: Path,
) -> None:
    """Insert or update the agent-meta metadata comment block in config.yaml.

    Operates on the provider settings file (for Continue: ``.continue/config.yaml``).
    The managed block is replaced wholesale, so manual edits inside it are lost.
    When the markers are absent the block is prepended to the existing content.
    ``dry_run`` is honoured (nothing is written), and the YAML cache is invalidated
    after every write.
    """
    from datetime import date
    version = variables.get("AGENT_META_VERSION", "?")
    # Same reproducible source as the managed blocks (#752) — a raw date.today()
    # would make the committed managed comment block drift daily.
    today = variables.get("AGENT_META_DATE") or date.today().isoformat()  # noqa: DTZ011
    new_block = (
        f"{_CONTINUE_MANAGED_BEGIN}\n"
        f"# Managed by agent-meta v{version} — {today}\n"
        f"# Agents : .continue/agents/  (cn review only — NOT a chat auto-discovery surface)\n"
        f"# Rules  : .continue/rules/   (auto-discovered by Continue)\n"
        f"{_CONTINUE_MANAGED_END}"
    )

    existing = settings_path.read_text(encoding="utf-8")
    rel = str(settings_path.relative_to(project_root))

    updated = replace_line_block(
        existing, _CONTINUE_MANAGED_BEGIN, _CONTINUE_MANAGED_END, new_block
    )
    if updated is not None:
        if updated != existing:
            log.action("UPDATE", rel, "managed comment block")
            if not dry_run:
                settings_path.write_text(updated, encoding="utf-8")
                invalidate_yaml_cache(settings_path)
        else:
            log.note_unchanged(rel)
    else:
        # Prepend block before the existing content
        updated = new_block + "\n" + existing
        log.action("UPDATE", rel, "inject managed comment block")
        if not dry_run:
            settings_path.write_text(updated, encoding="utf-8")
            invalidate_yaml_cache(settings_path)


def _extract_rule_compact_from_content(content: str, output_name: str, rel_source: str,
                                        provider: str, has_native_rules: bool = True) -> str:
    """Extract title + 1-sentence summary from already-substituted rule content.

    Reduces a 50-100 line rule to a single 3-line block:
      - Title
      - First non-empty paragraph (≤200 chars)
      - Pointer to full rule (provider-aware)
    """
    body = _strip_frontmatter(content).strip()
    if not body:
        return f"- **{output_name}** — siehe `{rel_source}`"

    lines = body.splitlines()
    title = output_name.replace('-', ' ').replace('.md', '').title()
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('# '):
            title = stripped[2:].strip()
            break

    summary = ""
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith(('#', '```')):
            continue
        summary = stripped
        if len(summary) > 200:
            summary = summary[:197] + "..."
        break

    rule_stem = Path(output_name).stem
    if has_native_rules:
        details = f"Details: `rules/.../{rule_stem}.md`"
    else:
        details = f"Details: embedded in `{provider}` context (Regeln-Abschnitt)"
    return f"### {title}\n{summary}\n{details}"


# Compact-mode section filter for the three agent-meta platform rules whose
# OVERVIEW-classified sections (layer model, composition syntax, changelog-style
# feature docs, reference checklists) are discoverable elsewhere. This pulls the
# #192-Phase-2 territory into #540's density work on an explicit user decision:
# only OVERVIEW density is reduced, INSTRUCTION sections stay embedded verbatim
# in BOTH modes (#540 non-goal: density only, no semantic change). Keyed by the
# *output* stem (2-platform prefix stripped by collect_rule_sources), because the
# embedded loop reads the raw source file (agent-meta-<name>.md) but preset/keep
# logic is expressed against the output name (<name>.md).
_COMPACT_PLATFORM_RULES = {
    "sync-interface": {
        "keep": ("## Branch-Guard-Erweiterung für agent-meta", "## Warum"),
        "pointer": (
            "Details (Smart Context Regeneration, `--check`, `context-hashes.json`, "
            "Provider-Context-Lifecycle): `<skills_dir>/sync-interface/SKILL.md`."
        ),
    },
    "architecture": {
        "keep": ("## Abhängigkeitsprinzip",),
        "pointer": (
            "Details (Schichten-Modell, Composition-Syntax, Platzhalter-Escape): "
            "`docs/architecture/01-layer-model.md`."
        ),
    },
    "conventions": {
        "keep": ("## Hard Invariants",),
        "pointer": (
            "Details (Naming-Konvention, Instruction-Bleed-Checkliste, "
            "Adding-New-Role/Placeholder, Change-Checklist): "
            "`<skills_dir>/conventions/SKILL.md`."
        ),
    },
    "admin-ui": {
        "keep": ("## Host-Bindung + Token-Regeln", "## Token-Distribution"),
        "pointer": (
            "Details (Zwei Modi, Server-Lifecycle, Flags, Port-Matrix, "
            "Token-Persistenz, Diagnose-Folge, Known Issues, Troubleshooting): "
            "`<skills_dir>/admin-ui/SKILL.md`."
        ),
    },
    "branch-guard": {
        "keep": (),
        "pointer": (
            "Details (Guard-Terminologie: Convention vs. Security Boundary, "
            "bekannte technische Grenzen): `rules/1-generic/branch-guard.md`."
        ),
        "reference_skill": True,
    },
    # IC-07 (Task 2b.4): generic rules with a REFERENCE portion next to their
    # INSTRUCTION core, classified after docs/guides/context-block-inventory.md
    # (INSTRUCTION stays embedded, the "Bekannte Grenzen"/detail prose is
    # reference). `reference_skill` marks the rules whose removed sections are
    # written as `<skills_dir>/<rule>/SKILL.md` for every sharer with a skills
    # read channel (sync_compact_reference_skills); without that channel the
    # full text stays embedded (invariant §4.3). `profile_only` keeps these
    # entries out of the #540 COMPACT_MODE render: they are opt-in
    # (`context-profile: compact`) only, so every render without that key stays
    # byte-identical and no pointer promises a skill nobody wrote.
    "a2a-delegation-gates": {
        "keep": (
            "## Enforced Gates (aktiv prüfen — HARD REJECT)",
            "## Per-Task-Tier: `payload.tier_override` (optional — Issue #346)",
            "## Subagent Permission Policy (strict)",
            "## Subagent Permission Policy (warn)",
        ),
        "pointer": (
            "Details (Degradierte Checks, Schema-erzwungenes `payload.t`-Limit, "
            "Runtime-Enforcement-Tier, Bekannte Grenzen): "
            "`<skills_dir>/a2a-delegation-gates/SKILL.md`."
        ),
        "reference_skill": True,
        "profile_only": True,
    },
    "submodule-protection": {
        # No H2 section: the whole rule body is the INSTRUCTION core, so there
        # is no reference portion to move (entry kept for the IC-07
        # classification and any future reference section).
        "keep": (),
        "pointer": (
            "Details (Submodul-Lifecycle, `.gitmodules`-Schutz): "
            "`<skills_dir>/submodule-protection/SKILL.md`."
        ),
        "reference_skill": True,
        "profile_only": True,
    },
    "security-paved-roads": {
        "keep": ("## Enforcement",),
        "pointer": (
            "Details (Block-Katalog mit Abdeckung und Eigentümer-Rollen): "
            "`<skills_dir>/security-paved-roads/SKILL.md`."
        ),
        "reference_skill": True,
        "profile_only": True,
    },
}


def _split_compact_rule(output_stem: str, content: str) -> tuple[str, str]:
    """Split a classified rule into ``(INSTRUCTION core, REFERENCE text)``.

    The classification comes from ``_COMPACT_PLATFORM_RULES``: the preamble
    (rule title plus its leading directive) and every H2 section named in
    ``keep`` are the INSTRUCTION core, every other line the REFERENCE portion
    (IC-07). Both parts together still carry every line of *content* — the
    split only decides which part is embedded and which one the skills channel
    has to deliver.
    """
    keep_set = set(_COMPACT_PLATFORM_RULES[output_stem]["keep"])
    core: list[str] = []
    reference: list[str] = []
    keep_current = True  # preamble before the first H2 is always instruction/title
    for line in content.splitlines():
        if line.startswith("## "):
            keep_current = line.strip() in keep_set
        (core if keep_current else reference).append(line)
    return "\n".join(core).rstrip(), "\n".join(reference).strip()


def compact_embedded_rule(output_stem: str, content: str, *,
                          profile_compact: bool = False,
                          skills_channel: bool = True) -> str:
    """Collapse the REFERENCE sections of a known rule to a pointer (compact mode).

    The preamble (content before the first ``## `` heading, including the rule's
    ``# `` title) and every H2 section named in the rule's ``keep`` list survive
    verbatim — these are the INSTRUCTION parts that must stay identical in both
    modes (issue #540 non-goal: density only, no semantic change). All other H2
    sections are dropped and replaced by a single pointer line to the full
    reference. Rules not in the table — and rules without a removable section —
    pass through unchanged, so full mode (which never calls this) and every
    other embedded rule are unaffected.

    ``profile_compact`` marks the ``context-profile: compact`` render of a rule
    whose ``reference_skill`` sections leave the block: those sections are only
    removable when at least one read channel delivers them, which the caller
    reports as ``skills_channel``. Without it the full text stays embedded
    (invariant §4.3 — never drop content a provider cannot load). Entries
    flagged ``profile_only`` are not compacted at all without the profile
    opt-in, so the #540 render keeps its bytes.
    """
    spec = _COMPACT_PLATFORM_RULES.get(output_stem)
    if not spec:
        return content
    if spec.get("profile_only") and not profile_compact:
        return content
    body, reference = _split_compact_rule(output_stem, content)
    if not reference:
        return content
    if profile_compact and spec.get("reference_skill") and not skills_channel:
        return content
    return f"{body}\n\n{spec['pointer']}"


_GATE_CARD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


def _load_gate_card_sections(agent_meta_root: Path) -> list[str]:
    """Section specs (``<rule-stem>#<heading>``) the compact gate-card extracts.

    Source of truth (IC-12): ``config/context-anchors.yaml::gate_card_sections``.
    An absent or empty list is a configuration error, not an empty gate card.
    """
    from .io import load_yaml_file

    registry = load_yaml_file(
        agent_meta_root / "config" / "context-anchors.yaml",
        on_error="raise", default={},
    ) or {}
    sections = registry.get("gate_card_sections")
    if not isinstance(sections, list) or not sections:
        raise SyncError(
            "context.gate-card: 'gate_card_sections' missing or empty in "
            "config/context-anchors.yaml"
        )
    return [str(section) for section in sections]


def _load_gate_card_mode_sections(agent_meta_root: Path, mode: str) -> dict[str, str]:
    """Mode-specific heading substitutes (``{spec: heading}``) for the gate card.

    Optional registry key ``gate_card_mode_sections`` (#1758): a mode whose
    orchestrator rule has no base heading (e.g. advisory has ``# Orchestrator``
    instead of ``# CRITICAL GATE``) substitutes the declared heading instead of
    warning. Absent or malformed entries yield an empty mapping.
    """
    from .io import load_yaml_file

    registry = load_yaml_file(
        agent_meta_root / "config" / "context-anchors.yaml",
        on_error="raise", default={},
    ) or {}
    mode_sections = registry.get("gate_card_mode_sections")
    if not isinstance(mode_sections, dict):
        return {}
    entries = mode_sections.get(mode)
    if not isinstance(entries, dict):
        return {}
    return {str(key): str(value) for key, value in entries.items()}


def _extract_rule_section(rule_text: str, heading: str) -> str | None:
    """Return the ``#<heading>`` section of *rule_text* (heading line included).

    The section runs from the matching heading line to the next markdown heading
    (any level) or the end of the rule. *heading* matches a heading whose text is
    equal or starts with ``<heading> `` so a conditioned suffix
    (``# CRITICAL GATE (runtime-partially enforced)``) is still found. Returns
    ``None`` when no heading matches.
    """
    lines = rule_text.splitlines()
    start = None
    for index, line in enumerate(lines):
        match = _GATE_CARD_HEADING_RE.match(line)
        if not match:
            continue
        text = match.group(2).strip()
        if text == heading or text.startswith(f"{heading} "):
            start = index
            break
    if start is None:
        return None
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if _GATE_CARD_HEADING_RE.match(lines[index]):
            end = index
            break
    return "\n".join(lines[start:end]).strip()


def _gate_card_mode(variables: dict) -> str:
    """Orchestrator mode derived from the ORCH_MODE_* flag strings."""
    for key, mode in (
        ("ORCH_MODE_STRICT", "strict"),
        ("ORCH_MODE_ADVISORY", "advisory"),
        ("ORCH_MODE_MAIN_CHAT", "main-chat"),
    ):
        if variables.get(key) == "true":
            return mode
    return "unknown"


def build_gate_card(
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    *,
    project_root: Path | None = None,
) -> str:
    """Render the compact gate card: rule sections extracted verbatim (IC-06).

    The section names come from ``config/context-anchors.yaml::gate_card_sections``;
    every section is read from its source rule and substituted like the embedded
    rules are, so the card is never a hand-maintained copy. A section whose rule
    is missing aborts the sync with ``SyncError``; a missing heading (mode
    without that section) is warned about and the section is omitted.

    ``project_root`` stays optional (m1): direct/test callers omit it and
    ``agent_meta_root`` stands in; production passes the real root. The
    fallback is sound only for provider-agnostic inputs (see
    ``consistency.shared_skills._render_or_skip_unreadable``).
    """
    from .rules import collect_rule_sources

    sources = {
        Path(source.output_name).stem: source
        for source in collect_rule_sources(
            agent_meta_root, config.get("platforms", []), config=config,
            project_root=project_root or agent_meta_root,
        )
    }
    mode = _gate_card_mode(variables)
    mode_headings = _load_gate_card_mode_sections(agent_meta_root, mode)
    sections: list[str] = []
    for spec in _load_gate_card_sections(agent_meta_root):
        stem, _sep, heading = spec.partition("#")
        source = sources.get(stem)
        if source is None:
            raise SyncError(
                f"context.gate-card: rule '{stem}' for section '{spec}' "
                "(gate_card_sections) not found"
            )
        rel_source = f"rules/{source.layer}/{source.output_name}"
        content = substitute(
            source.read_text(encoding="utf-8"), variables, rel_source, log
        )
        content = strip_inactive_conditional_blocks(content, variables, log=log)
        section = _extract_rule_section(content, heading)
        expected_heading = heading
        if section is None:
            # #1758: a mode may replace the base heading (e.g. advisory has
            # ``# Orchestrator`` instead of ``# CRITICAL GATE``); use the
            # declared substitute silently when present.
            substitute_heading = mode_headings.get(spec)
            if substitute_heading:
                expected_heading = substitute_heading
                section = _extract_rule_section(content, substitute_heading)
        if section is None:
            # Entscheidung 41: the heading only exists in some orchestrator
            # modes; warn and omit the section instead of aborting.
            log.warn(
                f"context.gate-card: section '{expected_heading}' not rendered for "
                f"orchestrator.mode={mode} ({rel_source})"
            )
            continue
        sections.append(section)
    if not sections:
        return ""
    return "\n\n".join(sections) + "\n"


def _warn_compacted_away_rules(
    agent_meta_root, project_root, config, variables, log, provider,
    shared_users, sharer_caps, native_rules, rule_stems,
) -> None:
    """#1183: warn per unreachable rule; append a skill pointer line to GATE_CARD."""
    from .rule_channels import lazy_skill_channel
    from .rules import lazy_skill_stems

    skill_stems: frozenset = frozenset()
    has_channel = all(lazy_skill_channel(c) for c in sharer_caps.values())
    if has_channel:
        lazy = set.intersection(*[
            lazy_skill_stems(agent_meta_root, project_root, config, p, c)
            for p, c in sharer_caps.items()
        ])
        refs = {
            stem for stem, *_ in compact_reference_skill_rules(
                agent_meta_root, config, variables, log, shared_users,
                project_root=project_root,
            )
        }
        skill_stems = frozenset(lazy | refs)
    gate_stems = frozenset(
        spec.partition("#")[0] for spec in _load_gate_card_sections(agent_meta_root)
    )
    pointed = set()
    for stem in rule_stems:
        if stem in skill_stems:
            pointed.add(stem)
        if not rule_reachable_in_compact(
            stem, gate_stems=gate_stems, native_rules=native_rules,
            skill_stems=skill_stems,
        ):
            # Cause differs: no channel at all vs channel without a skill for this rule.
            cause = "without a skills channel" if not has_channel else "and no skill exists for it"
            log.warn(
                f"context.rule-compacted-away: rule '{stem}' removed for "
                f"provider '{provider}' {cause}"
            )
    if pointed:
        pointer = "\nWeitere Regeln als Skills: " + ", ".join(sorted(pointed)) + "\n"
        gate_card = variables.get("GATE_CARD", "")
        # The render dict is reused: append once, never duplicate the pointer.
        if pointer not in gate_card:
            variables["GATE_CARD"] = gate_card + pointer


def _enforce_compact_hard_cap(
    agent_meta_root: Path,
    config: dict,
    provider_config: dict | None,
    project_root: Path | None,
    pc: dict,
    target_name: str | None,
    block: str,
) -> None:
    """Abort a compact render whose entry file would reach a reader hard cap.

    Reuses the write-path guard on the rendered managed block so an over-cap
    ``compact`` entry file never lands on disk (IC-06 ``context.over-hard-cap``,
    "never silently write"). A no-op when the reader set or target is unknown.
    """
    if project_root is None or not provider_config:
        return
    name = target_name or pc.get("context_file")
    if not name:
        return
    try:
        target_path = safe_path(project_root, name)
    except (SyncError, ValueError) as exc:
        # safe_path raises ValueError for an escaping path; either way the
        # guard must report the bad target instead of silently doing nothing.
        raise SyncError(
            f"context hard-cap check: cannot resolve context file '{name}': {exc}"
        ) from exc
    enforce_context_hard_cap(
        agent_meta_root, project_root, config, provider_config, target_path, block
    )


def _shared_context_users(
    provider: str,
    provider_config: dict | None,
    config: dict,
    target_name: str | None = None,
    tolerate_unknown: bool = False,
) -> list[str]:
    """Providers that render into the *same physical* context_file as *provider*.

    IC-15 Nr. 1 (F-05): only the sharers the project ACTIVATES count. A
    catalog-wide set listed the directories of providers the project never uses
    and let an inactive sharer veto the lazy channel. The rendering provider
    itself always belongs to the set. A non-shared context file yields
    ``[provider]``.

    ``tolerate_unknown`` forwards to :func:`resolve_providers` so callers that
    pass a synthetic ``provider_config`` (for which the project's ``ai-providers``
    names are unknown) get the conservative "not shared" answer instead of a
    raised ``ValueError``; the default keeps the strict historical behavior.
    """
    pc = (provider_config or {}).get(provider, {})
    shared_name = target_name or pc.get("context_file")
    if not (provider_config and shared_name):
        return [provider]
    from .providers import resolve_providers

    active = set(
        resolve_providers(config, provider_config, tolerate_unknown=tolerate_unknown)
    )
    return [
        p for p, cfg in provider_config.items()
        if cfg.get("context_file") == shared_name and (p in active or p == provider)
    ] or [provider]


def compact_reference_skill_rules(
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    shared_users: list,
    *,
    project_root: Path | None = None,
) -> list:
    """(stem, reference, opts, rel_source) of rules whose REFERENCE becomes a skill.

    Single source for ``sync_compact_reference_skills`` (writer) and the block
    render (pointer line), so every written skill is named and none is missing.

    ``project_root`` is optional for direct/test callers (m1) and falls back to
    ``agent_meta_root``; production passes the real root. The fallback is only
    sound for provider-agnostic inputs (see
    ``consistency.shared_skills._render_or_skip_unreadable``).
    """
    from .rules import collect_rule_sources, provider_opts_skip, resolve_rules

    rule_options = resolve_rules(config, agent_meta_root)
    found = []
    for source in collect_rule_sources(
        agent_meta_root, config.get("platforms", []), config=config,
        project_root=project_root or agent_meta_root,
    ):
        rule_stem = Path(source.output_name).stem
        if not _COMPACT_PLATFORM_RULES.get(rule_stem, {}).get("reference_skill"):
            continue
        opts = rule_options.get(rule_stem, {})
        if all(provider_opts_skip(opts, user) for user in shared_users):
            continue
        rel_source = f"rules/{source.layer}/{source.output_name}"
        content = substitute(
            source.read_text(encoding="utf-8"), variables, rel_source, log
        )
        content = strip_inactive_conditional_blocks(content, variables, log=log)
        _core, reference = _split_compact_rule(rule_stem, content)
        if reference:
            found.append((rule_stem, reference, opts, rel_source))
    return found


def rule_reachable_in_compact(
    rule_stem: str, *, gate_stems: frozenset, native_rules: bool, skill_stems: frozenset
) -> bool:
    """True if the compact profile still delivers *rule_stem* (gate card, native rules or skill)."""
    return rule_stem in gate_stems or native_rules or rule_stem in skill_stems


def sync_compact_reference_skills(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict | None = None,
) -> None:
    """Write the REFERENCE sections of compact-profile rules as skills (IC-07).

    A rule with a REFERENCE portion keeps only its INSTRUCTION core embedded
    (``compact_embedded_rule``); the removed sections stay reachable because
    they are written as ``<skills_dir>/<rule>/SKILL.md`` — the Phase-1 writer
    (:func:`lib.skill_channel.write_skill_channel_rule`) is reused, so the
    artifact has the same format as every other generated skill.

    The stem is deliberately NOT registered in the lazy skills index: that
    index's ``universe`` is the set of all rule stems, so the Phase-1 writer's
    stale cleanup (``rules.sync_embedded_rule_files``) would delete the
    reference skill of an embedded rule in the same sync — it owns only the
    rules routed to the channel by ``embed: false`` / ``channel: skill``.

    Only reached with the ``compact`` opt-in and only for a context file whose
    sharers all read rules as skills (``lazy_skill_channel``): without that
    channel the render keeps the full text embedded (invariant §4.3) and this
    writer writes nothing. Rules the Phase-1 writer already owns
    (``lazy_skill_stems``: ``embed: false`` / ``channel: skill``) are skipped so
    no stem is written twice; a rule without a removable reference section
    writes nothing.
    """
    from .context_profile import context_profile_variables
    from .rule_channels import lazy_skill_channel, provider_channel_caps
    from .rules import lazy_skill_stems
    from .skill_channel import (
        cleanup_stale_skill_channel_rules,
        skill_discovery_fields,
        write_skill_channel_managed_index,
        write_skill_channel_rule,
    )

    pc = (provider_config or {}).get(provider, {})
    skills_dir_rel = pc.get("skills_dir")
    if not skills_dir_rel:
        return
    # Issue #1534: capability-gated SKILL.md discovery fields, resolved once.
    skill_metadata, skill_disable_model_invocation = skill_discovery_fields(
        agent_meta_root, config, provider, log,
    )
    shared_users = _shared_context_users(provider, provider_config, config)
    if context_profile_variables(config, provider, shared_users)[
        "CONTEXT_PROFILE_COMPACT"
    ] != "true":
        return
    sharer_caps = provider_channel_caps(agent_meta_root, provider_config or {}, shared_users)
    if not all(lazy_skill_channel(caps) for caps in sharer_caps.values()):
        return

    already_written = lazy_skill_stems(
        agent_meta_root, project_root, config, provider, sharer_caps.get(provider, {})
    )
    skills_target_dir = project_root / skills_dir_rel
    now_managed: set[str] = set()
    for rule_stem, reference, opts, rel_source in compact_reference_skill_rules(
        agent_meta_root, config, variables, log, shared_users,
        project_root=project_root,
    ):
        if rule_stem in already_written:
            continue
        write_skill_channel_rule(
            rule_stem, reference, opts, skills_target_dir, project_root, log,
            dry_run, rel_source,
            metadata=skill_metadata,
            disable_model_invocation=skill_disable_model_invocation,
        )
        now_managed.add(rule_stem)

    universe = {
        stem for stem, cfg in _COMPACT_PLATFORM_RULES.items() if cfg.get("reference_skill")
    } - already_written
    cleanup_stale_skill_channel_rules(
        skills_target_dir,
        project_root,
        universe,
        now_managed,
        log,
        dry_run,
        "compact reference skill no longer managed",
    )
    write_skill_channel_managed_index(skills_target_dir, now_managed, dry_run, universe=universe)


def _shared_topology_flags(
    active_shared_users: list[str],
    config: dict,
    provider_config: dict,
    agent_meta_root: Path,
    active_set,
) -> dict[str, str]:
    """Return the ONE deterministic effective-position flags for a shared file.

    A physical context file that more than one active provider renders is
    written by each sharer in turn, so it must render identically every time
    (issue #638/#794 oscillation guard). A position-specific statement violates
    that as soon as the sharers resolve to different positions — the file would
    flip on every sync and ``--check`` never converges (spec §5-G5/AC-20).

    Rule: resolve every active sharer's effective state with the ONE resolver
    (:func:`lib.topology.resolve_topology`, same inputs, same per-sync
    ``active_set``) and

    * all sharers agree -> write exactly that state (byte-identical to the
      single-sharer render, so the pure ``subagent`` case stays untouched);
    * the sharers disagree -> neutralise all position flags and the explicit
      flag, so the consumers fall back to their historic else branch (a
      directive, not a position claim).

    The state is the pair ``(effective, source != "derived")`` — two sharers
    that resolve the same position but differ in explicitness would also render
    different text (``_EFFECTIVE_EXPLICIT`` gates a second wording).

    Provider differences come from the capability data and the provider
    registry only — never from a provider-name branch. The audit strings
    ``ORCH_TOPOLOGY_EFFECTIVE``/``_EFFECTIVE_SOURCE`` are deliberately not
    touched: they are not consumed by this render.
    """
    from .providers import load_provider_capabilities
    from .topology import resolve_topology

    orch_config = config.get("orchestrator")
    orch_config = orch_config if isinstance(orch_config, dict) else {}
    provider_overrides = orch_config.get("provider-overrides")
    provider_overrides = provider_overrides if isinstance(provider_overrides, dict) else {}
    capabilities = load_provider_capabilities(agent_meta_root)

    states: set[tuple[str, bool]] = set()
    for sharer in active_shared_users:
        resolution = resolve_topology(
            config,
            sharer,
            provider_config=provider_config,
            capabilities=capabilities.get(sharer, {}),
            mode=_resolve_orch_mode(orch_config, provider_overrides.get(sharer)),
            active_set=active_set,
        )
        states.add((resolution.effective, resolution.source != "derived"))

    if len(states) != 1:
        # Mixed positions (or mixed explicitness): no position-specific claim.
        return {
            "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT": "false",
            "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY": "false",
            "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT": "false",
            "ORCH_TOPOLOGY_EFFECTIVE_HYBRID": "false",
        }

    effective, explicit = next(iter(states))
    return {
        "ORCH_TOPOLOGY_EFFECTIVE_EXPLICIT": "true" if explicit else "false",
        "ORCH_TOPOLOGY_EFFECTIVE_PRIMARY": (
            "true" if effective == "primary" else "false"
        ),
        "ORCH_TOPOLOGY_EFFECTIVE_SUBAGENT": (
            "true" if effective == "subagent" else "false"
        ),
        "ORCH_TOPOLOGY_EFFECTIVE_HYBRID": (
            "true" if effective == "hybrid" else "false"
        ),
    }


def _build_managed_block(
    agent_meta_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    provider: str,
    provider_config: dict | None = None,
    project_root: Path | None = None,
    target_name: str | None = None,
    platform_vars: dict | None = None,
    *,
    active_set,
) -> str:
    from .delegation_table import exclude_name_only, get_active_agents_data

    # build_knowledge_engine_hints is imported at module top level — the
    # lazy import was vestigial (agents does not import context; Issue #478
    # cleanup, guarded by tests/test_import_acyclicity.py).
    from .rule_channels import (
        provider_channel_caps,
        reads_native_rules,
        reads_rule_skills,
    )
    from .rules import (
        collect_rule_sources,
        filter_skill_tables,
        has_skill_table,
        lazy_skill_stems,
        resolve_rules,
        rule_opts_lazy_channel,
    )

    pc = (provider_config or {}).get(provider, {})

    # Providers that render into the *same physical* context_file (the
    # AGENTS.md group). Every value below that is derived from a single
    # provider's config (pc) must instead be derived from the union of
    # shared_users -- otherwise the rendered managed block differs depending
    # on which shared provider happens to sync last, and each sync overwrites
    # the other's version forever (issue #638: infinite oscillation, permanent
    # false "out of sync" on --check).
    shared_users = _shared_context_users(
        provider, provider_config, config, target_name=target_name
    )
    shared_name = target_name or pc.get("context_file")

    # Native rules (pointer instead of embedding) only when EVERY sharer reads
    # its generated rules directory (rules_read_channels, spec §4.3) -- a
    # written but unread rules_dir must never replace the embedded rules.
    if provider_config:
        _sharer_caps = provider_channel_caps(agent_meta_root, provider_config, shared_users)
    else:
        _sharer_caps = {provider: pc}
    has_native_rules = all(reads_native_rules(c) for c in _sharer_caps.values())

    def _shared(dir_key: str, default_fmt: str) -> str:
        """Join a per-provider path field across all shared_users, deduped.

        Falls back to the single current-provider value when the context file
        is not shared (shared_users == [provider]) -- identical to the old
        per-provider-only behaviour in that case.
        """
        values = [
            # Null-valued keys (skills_dir: null in ai-providers.yaml) fall
            # back to the same default an absent key gets — a None would
            # crash the join below (found via the #192 weak-sharer test).
            provider_config[p].get(dir_key) or default_fmt.format(p.lower())
            for p in shared_users
        ] if provider_config else [
            pc.get(dir_key) or default_fmt.format(provider.lower())
        ]
        return " bzw. ".join(dict.fromkeys(values))

    local_vars = dict(variables)
    # Ask-user default (#1767): provider-scoped render values + directive block
    # for embedded rules. A shared physical context file (e.g. the AGENTS.md
    # group) must stay deterministic across its sharers, so it renders the
    # neutral fallback-only directive instead of one provider's tool name.
    from .ask_user_render import ask_user_render_vars, neutral_ask_user_vars

    if len(shared_users) > 1:
        local_vars.update(neutral_ask_user_vars(agent_meta_root))
    else:
        local_vars.update(ask_user_render_vars(agent_meta_root, provider))
    local_vars["AGENTS_DIR"] = _shared("agents_dir", ".{}/agents")
    # IC-15 Nr. 12 (F-16): the header banner lists the ACTIVE providers by
    # context file (same data as the project templates' PROVIDER_ROUTING),
    # never a hard-wired provider list.
    if provider_config:
        from .providers import build_provider_routing, resolve_providers

        local_vars["PROVIDER_ROUTING"] = build_provider_routing(
            resolve_providers(config, provider_config), provider_config)

    # Shared-file gate tier (SPEC-CONTEXT-FILE-MODES-2026-09-13, IC-03): a
    # physical context_file shared by more than one ACTIVE provider must render
    # exactly one deterministic GATE_* bundle. Otherwise each active sharer
    # overwrites the other's managed block forever and --check never converges
    # (issue #794). Resolve the tier from the weakest active sharer once, so the
    # first write lands and every later sharer is a byte-identical no-op skip.
    # A single active sharer keeps the per-provider runtime_gate_vars injected
    # by sync_pipeline (IC-04). Only the GATE_* family is neutralised -- the
    # remaining rendered provider-scoped inputs (ORCH_MODE_*, REPO_CONTAINMENT_*)
    # stay per-provider by design (determinism scope AC-25 / R7).
    from .providers import load_provider_capabilities

    # Active sharers of this physical file, hoisted: the gate tier (below) and
    # the orchestrator topology axis (G5) both need the same set.
    active_shared_users: list[str] = [provider]
    if provider_config:
        from .providers import (
            resolve_providers,
            shared_runtime_gate_vars,
        )

        active = set(resolve_providers(config, provider_config))
        active_shared_users = [p for p in shared_users if p in active]
        if len(active_shared_users) > 1:
            # IC-1428-3: an advisory surface declaration of any active sharer
            # caps the folded tier (IC-1428-2). Without a profile the
            # declaration can only cap via ``advisory``, so the fold is
            # unchanged.
            from .surface_view import resolve_runtime_gate

            capabilities_doc = load_provider_capabilities(agent_meta_root)
            declared_by_user = {
                p: resolve_runtime_gate(p, config, provider_config, capabilities_doc)
                for p in active_shared_users
            }
            local_vars.update(
                shared_runtime_gate_vars(
                    active_shared_users,
                    provider_config,
                    capabilities_doc,
                    config,
                    declared_by_user=declared_by_user,
                )
            )
            # G5/AC-20 (same determinism contract, independent of the gate
            # tier above): the position axis must not carry a provider-specific
            # claim either. A single active sharer keeps the provider-scoped
            # Stage-4 flags already present in ``variables`` -- re-resolving
            # there would be the fourth resolution of the run.
            local_vars.update(
                _shared_topology_flags(
                    active_shared_users,
                    config,
                    provider_config,
                    agent_meta_root,
                    active_set,
                )
            )

    if len(shared_users) > 1:
        for p in shared_users:
            local_vars[f"PLATFORM_{p.upper()}"] = True

    # IC-02/AC-30 (2a.6): one context profile per physical context file. A file
    # shared by several ACTIVE providers renders 'full' as soon as one sharer
    # resolves to 'full' (ADR-5); a requested 'compact' is downgraded with a
    # single WARN per file. resolve_shared_file_profile decides over ALL active
    # sharers, so provider-overrides.<P>=compact only survives while P is the
    # sole active sharer. The wrapper also covers the single-provider case
    # (shared_users == [provider]), where its result equals the per-provider
    # value injected by agent_sync._build_provider_vars.
    from .context_profile import (
        context_profile_variables,
        resolve_context_profile,
        resolve_shared_emit_roster,
        resolve_shared_file_profile,
    )

    local_vars.update(context_profile_variables(config, provider, shared_users))
    _profile_users = sorted(set(shared_users) | {provider})
    if len(_profile_users) > 1:
        _profiles = [resolve_context_profile(config, p) for p in _profile_users]
        if resolve_shared_file_profile(_profiles) == "full":
            _compact = sorted(p.provider for p in _profiles if p.profile == "compact")
            if _compact:
                # Identical for every rendering sharer -> log.warn dedups it to
                # exactly one message per physical file.
                log.warn(
                    "context-profile.shared-file-downgrade: shared context file "
                    f"'{shared_name}' renders profile 'full'; 'compact' requested "
                    "by: " + ", ".join(_compact)
                )

    # IC-09 / C2-C3 (SPEC-CONTEXT-PROFILES-2026-10-11): the compact agent roster
    # in this physical file is gated on the sharers' ``roster_in_harness``
    # capability. The file renders once for every active sharer, so the decision
    # is resolved over ``shared_users`` with the safe-side rule (emit as soon as
    # one sharer lacks the harness roster; C2/C3 "entfällt, wenn alle Teiler
    # roster_in_harness: true haben"). Read from config/provider-capabilities.yaml
    # — no provider-name branch.
    #
    # ``EMIT_AGENT_ROSTER`` is the *emit* predicate in this context file ("true"
    # keeps the roster list, "false" omits it — the harness owns the roster). It is
    # deliberately NOT the orchestrator's ``ROSTER_IN_HARNESS`` capability literal:
    # that one has the inverted meaning ("true" means omit) and is consumed only by
    # the agent template (orchestrator.md, ``_PROVIDER_ROSTER_VARS``).
    _roster_caps = load_provider_capabilities(agent_meta_root)
    _roster_users = shared_users if provider_config else [provider]
    local_vars["EMIT_AGENT_ROSTER"] = (
        "true"
        if resolve_shared_emit_roster(
            {
                user: (_roster_caps.get(user) or {}).get("roster_in_harness") is True
                for user in _roster_users
            }
        )
        else "false"
    )

    from .providers import context_topology

    # ``per-provider``: the canonical core is read by several providers, so it
    # must not carry a provider-specific runtime promise. Render the neutral
    # ``GATE_NEUTRAL`` state instead — each provider states its own tier in its
    # dedicated channel (adapter file / native rules file, AC-23). ``unified``
    # keeps the shared weakest-tier bundle set above, byte-identical to the
    # legacy render. Keyed on the topology + the physical core target only,
    # never on a provider name.
    if (
        context_topology(config, provider) == "per-provider"
        and target_name == _core_context_filename(config)
    ):
        local_vars.update({
            "GATE_NEUTRAL": "true",
            "GATE_ENFORCED": "false",
            "GATE_PARTIAL": "false",
            "GATE_ADVISORY": "false",
        })

    local_vars["HAS_NATIVE_RULES"] = has_native_rules
    local_vars[f"PLATFORM_{provider.upper()}"] = True
    local_vars["PENDING_TASKS_FILE"] = _shared("pending_tasks_file", ".{}/pending-tasks.md")
    local_vars["EXTENSION_DIR"] = _shared("extension_dir", ".{}/3-project")
    local_vars["SNIPPETS_DIR"] = _shared("snippets_dir", ".{}/snippets")
    local_vars["SKILLS_DIR"] = _shared("skills_dir", ".{}/skills")
    # #1682: embedded rules (use-orchestrator.md in main-chat mode) reference
    # these provider-scoped lazy-detail paths. Resolve them over the active
    # sharers with the same deterministic join as the other path fields.
    from .rules import provider_detail_path_vars

    _path_vars_by_user = [
        provider_detail_path_vars(
            provider_config[p] if provider_config else pc, p, variables,
        )
        for p in shared_users
    ]
    for _key in ("PIPELINE_DETAILS_DIR", "ROUTING_DETAILS_PATH"):
        local_vars[_key] = " bzw. ".join(dict.fromkeys(
            v for v in (entry[_key] for entry in _path_vars_by_user) if v
        ))
    local_vars["ORCHESTRATOR_INVOCATION_HINT"] = pc.get("orchestrator_hint", "")
    
    orch_config = config.get("orchestrator", {})
    provider_override = orch_config.get("provider-overrides", {}).get(provider, {})
    _orch_mode = _resolve_orch_mode(orch_config, provider_override)
    local_vars.update(_orch_mode_flags(_orch_mode))

    # Orchestrator topology axis (IC-4): same provider-scoped re-resolution as
    # the ORCH_MODE_* flags above (provider-override > project). Only the
    # DECLARED position is rendered; an unset key stays "" => all position flags
    # "false" (fail-closed, AC-18), never a derived provider value.
    from .topology import resolve_topology, topology_explicit

    _topology_resolution = resolve_topology(
        config,
        provider,
        provider_config=provider_config or {},
        capabilities=load_provider_capabilities(agent_meta_root).get(provider, {}),
        mode=_orch_mode,
    )
    local_vars.update(_topology_flags(
        _topology_resolution.declared or "",
        explicit=topology_explicit(config, provider),
        source=_topology_resolution.source,
    ))

    # Repo-containment ("prison mode") flags for THIS provider — same
    # provider-scoped wiring as the ORCH_MODE_* flags above (provider-override
    # > project > framework default, spec §2.3/§4.5).
    local_vars.update(repo_containment_variables(config, provider))

    # Entry-file agent directory. `active_agents` is the full catalog: the
    # compact roster must stay reachable by name (incl. name_only roles).
    # `active_agents_table` is the table projection — keyword-addressable roles
    # only, because a name_only row adds bytes to the capped context file
    # without adding a keyword. Name-only roles keep their routing entry.
    local_vars["active_agents"] = get_active_agents_data(agent_meta_root, config, local_vars)
    local_vars["active_agents_table"] = exclude_name_only(local_vars["active_agents"])
    embedded_rules: list[dict] = []
    # Non-embedded (lazy) rule counter — only populated in the embedded-rules
    # branch below (has_rules providers never embed, so there is nothing to
    # count); initialized here so the flag assignment after the branch is
    # always well-defined.
    lazy_rule_count = 0
    compact_rule_stems: list[str] = []

    if not has_native_rules:
        rule_options = resolve_rules(config, agent_meta_root)
        platforms = config.get("platforms", [])
        rule_sources = collect_rule_sources(
            agent_meta_root, platforms, config=config,
            # Optional default for direct/test callers (m1); production passes
            # the real root. See consistency.shared_skills._render_or_skip_unreadable.
            project_root=project_root or agent_meta_root,
        )

        # Compact mode (issue #540): embedded MCP/external-tool sections and
        # knowledge hints render in the compressed, pointer-based variant.
        # Native rule artifacts (.claude/rules/*, skills) stay full — they are
        # lazy-loaded and not part of the always-on context footprint.
        _global_compact = local_vars.get("COMPACT_MODE") == "true"
        # IC-07 (Task 2b.4): the profile render moves the REFERENCE sections of
        # the classified rules into the skills channel, so their removability
        # is bound to that channel (below). Effective, shared-file-downgraded
        # value (see context_profile_variables above).
        _profile_compact = local_vars.get("CONTEXT_PROFILE_COMPACT") == "true"
        # shared_users holds only the active sharers (IC-15 Nr. 1), so the
        # plugin compact decision is scoped to providers that can actually
        # render (and thus lose content into) this physical file.
        if provider_config:
            _compact_pcs = [provider_config[p] for p in shared_users] or [pc]
        else:
            _compact_pcs = [pc]
        _compact = resolve_plugin_compact(_global_compact, _compact_pcs)

        # Loaded before the plain-rules loop (not with the per-server embedding
        # below) so MCP_GUARDRAILS_LIST is available for mcp-guardrails.md's
        # {{MCP_GUARDRAILS_LIST}} placeholder — mirrors sync_rules()'s
        # provider_vars wiring for providers with a native rules_dir.
        from .mcp import (
            build_mcp_guardrails_list,
            load_mcp_registry,
            resolve_active_mcp_servers,
        )
        mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
        mcp_active = resolve_active_mcp_servers(config, agent_meta_root, project_root, registry=mcp_registry)
        local_vars["MCP_GUARDRAILS_LIST"] = build_mcp_guardrails_list(mcp_registry, mcp_active)

        def _opts_skip(opts: dict, p: str) -> bool:
            prov_opt = opts.get(p.lower())
            return prov_opt == "skip" or prov_opt is False

        # Issue #192 Phase 2 (selective rule embedding): a rule flagged
        # `embed: false` (or routed to `channel: skill`) leaves the managed
        # block when every active sharer reads rules as skills
        # (`rules_read_channels` contains `skills`, IC-15 Nr. 2 / IC-33, see
        # lib/rule_channels.py). The block then renders a pointer to
        # <SKILLS_DIR>/<rule-stem>/SKILL.md instead of the rule body;
        # sync_embedded_rule_files() writes those files. Without the skills
        # channel the rule EMBEDS (never drops): a preset opt-out must not
        # delete content for a provider with no way to load it (spec §4.3).
        rules_file_channel = all(reads_rule_skills(c) for c in _sharer_caps.values())
        _available_cache: set | None = None

        for src in rule_sources:
            # Key options by the OUTPUT stem ("admin-ui"), not the raw source
            # stem ("agent-meta-admin-ui"): rules-presets.yaml keys are output
            # names (2-platform prefix stripped by collect_rule_sources), and
            # sync_rules()/compact_embedded_rule() already resolve against the
            # output stem. The embed loop previously used the path stem, which
            # silently dropped every preset option (channel: skill, embed,
            # per-provider skip) for 2-platform rules (#192 Phase 2 fix).
            rule_stem = Path(src.output_name).stem
            opts = rule_options.get(rule_stem, {})
            # For a shared context_file, a rule is dropped only when EVERY
            # shared user opts out -- one provider's per-provider "skip" must
            # not remove content another shared provider still needs from the
            # same physical file (issue #638: union, not current-provider-only).
            if all(_opts_skip(opts, p) for p in shared_users):
                continue
            compact_rule_stems.append(rule_stem)
            if rules_file_channel and rule_opts_lazy_channel(opts):
                # Progressive disclosure (issues #192 Phase 2 + #540 Fix 1):
                # the rule lives as a separate file; the block gets a pointer
                # via the rules-lazy partial (HAS_LAZY_RULES below).
                lazy_rule_count += 1
                continue
            # No file channel for the group (or an always-embed rule): fall
            # through to the embed path — a preset opt-out must NEVER delete
            # content for a provider with no way to load it (issue #192 risk
            # note: weak providers keep embedding; the former behaviour of
            # dropping embed:false rules here was silent content loss).

            rel_source = f"rules/{src.layer}/{src.output_name}"
            rule_content = src.read_text(encoding="utf-8")
            rule_content = substitute(rule_content, local_vars, rel_source, log)
            rule_content = strip_inactive_conditional_blocks(rule_content, local_vars, log=log)
            if _global_compact:
                # Density-only compaction of the agent-meta platform rules whose
                # OVERVIEW sections are discoverable elsewhere (#540 + #192 P2).
                # Deliberately on the global flag, not the provider-aware
                # `_compact` below -- this is agent-meta's own always-on rule
                # density, not the plugin lazy-channel-loss bug (#638-adjacent).
                if _profile_compact and not rules_file_channel:
                    spec = _COMPACT_PLATFORM_RULES.get(rule_stem, {})
                    if spec.get("reference_skill") and _split_compact_rule(
                        rule_stem, rule_content
                    )[1]:
                        # IC-07 (Task 2b.4): a REFERENCE portion that no read
                        # channel can deliver stays embedded in full instead of
                        # pointing at a skill nobody writes (invariant §4.3).
                        log.warn(
                            "context.rule-reference-fallback: rule "
                            f"'{rule_stem}' keeps its full text embedded — no read "
                            "skills channel for its REFERENCE sections (spec 4.3)"
                        )
                rule_content = compact_embedded_rule(
                    rule_stem, rule_content,
                    profile_compact=_profile_compact,
                    skills_channel=rules_file_channel,
                )
            # IC-15 Nr. 12: a lazy-skill table lists only skills that exist for
            # EVERY active sharer; a table without any such skill is not embedded.
            # A PROJECT rule is never dropped (#1349, AC-23): its content is
            # user-owned, so the original stays embedded and a warning names the
            # unresolvable table -- mirrors sync_rules().
            if has_skill_table(rule_content):
                if _available_cache is None:
                    _available_cache = set.intersection(*[
                        lazy_skill_stems(agent_meta_root, project_root, config, p, c)
                        for p, c in _sharer_caps.items()
                    ])
                filtered = filter_skill_tables(rule_content, _available_cache)
                if filtered is None:
                    if src.layer == "3-project":
                        log.warning(
                            f"project-rule '{rule_stem}': lazy-skill table names no "
                            f"existing skill for {provider} -- keeping the original "
                            f"content"
                        )
                    else:
                        continue
                else:
                    rule_content = filtered
            embedded_rules.append({"content": rule_content})
        
        try:
            from .mcp import MCP_RULE_PREFIX, _generate_rule_content
            if mcp_registry:
                for server_name in mcp_active:
                    server_def = mcp_registry.get(server_name)
                    if not server_def:
                        continue
                    # Same selective-embedding contract as the rules loop
                    # above (issue #192 Phase 2 + #540 Fix 1): when the whole
                    # shared-file group can load rules from separate files,
                    # per-server MCP sections flagged channel: skill /
                    # embed: false (rules-presets.yaml) leave the block; the
                    # embedded mcp-guardrails rule keeps the hard-prohibition
                    # one-liners always-on. generate_mcp_artifacts() writes
                    # the full section as <skills_dir>/mcp-<server>/SKILL.md.
                    mcp_opts = rule_options.get(f"{MCP_RULE_PREFIX}{server_name}", {})
                    if all(_opts_skip(mcp_opts, p) for p in shared_users):
                        continue
                    if rules_file_channel and rule_opts_lazy_channel(mcp_opts):
                        lazy_rule_count += 1
                        continue
                    mcp_content = _generate_rule_content(
                        server_name, server_def, compact=_compact
                    )
                    embedded_rules.append({"content": mcp_content})
        except ImportError:
            pass

        try:
            from .external_tools import (
                TOOL_RULE_PREFIX,
                _generate_tool_rule_content,
                load_external_tools_registry,
                resolve_active_external_tools,
            )
            tool_registry = load_external_tools_registry(agent_meta_root, config, project_root)
            if tool_registry:
                active_tools = resolve_active_external_tools(
                    config, agent_meta_root, project_root, registry=tool_registry,
                )
                shared_pcs = (
                    [provider_config[p] for p in shared_users]
                    if provider_config and len(shared_users) > 1 else None
                )
                for tool_name in active_tools:
                    tool_def = tool_registry.get(tool_name)
                    skip_list = tool_def.get("provider-skip", []) if tool_def else []
                    # Same union rule as above: only drop the tool for a shared
                    # context_file when every shared user opts out of it.
                    if not (tool_def and not all(p in skip_list for p in shared_users)):
                        continue
                    # Selective embedding (issue #192 Phase 2): the tool
                    # section leaves the block on the file channel, exactly
                    # like MCP sections and rules sources; the file is
                    # written by generate_external_tool_artifacts().
                    tool_opts = rule_options.get(f"{TOOL_RULE_PREFIX}{tool_name}", {})
                    if rules_file_channel and rule_opts_lazy_channel(tool_opts):
                        lazy_rule_count += 1
                        continue
                    embedded_rules.append(
                        {"content": _generate_tool_rule_content(
                            tool_name, tool_def, pc, project_root, compact=_compact,
                            shared_pcs=shared_pcs,
                        )}
                    )
        except ImportError:
            pass

    if not has_native_rules:
        # #1300: no native rules channel -> speech rule rides in the block, after
        # the regular rules (None for mode full -> block stays byte-identical).
        _speech = load_speech_rule_text(agent_meta_root, config, log)
        if _speech is not None:
            embedded_rules.append({"content": "## Speech-Mode\n\n" + _speech.strip("\n")})

    local_vars["embedded_rules"] = embedded_rules
    # Composition flags for agents-managed.md: embedded core rules render via
    # the rules-embedded partial, non-embedded (lazy) rules via the one-line
    # rules-lazy pointer. Both flags are plain Python bools — truthiness is
    # resolved by TemplateBuilder.resolve_conditionals().
    local_vars["HAS_EMBEDDED_RULES"] = bool(embedded_rules)
    local_vars["HAS_LAZY_RULES"] = bool(lazy_rule_count)

    local_vars["KNOWLEDGE_ENGINE_HINTS"] = build_knowledge_engine_hints(
        config, compact=local_vars.get("COMPACT_MODE") == "true"
    )

    if local_vars.get("CONTEXT_PROFILE_COMPACT") == "true":
        if "MCP_GUARDRAILS_LIST" not in local_vars:
            from .mcp import (
                build_mcp_guardrails_list,
                load_mcp_registry,
                resolve_active_mcp_servers,
            )

            _mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)
            local_vars["MCP_GUARDRAILS_LIST"] = build_mcp_guardrails_list(
                _mcp_registry,
                resolve_active_mcp_servers(
                    config, agent_meta_root, project_root, registry=_mcp_registry
                ),
            )
        local_vars["GATE_CARD"] = build_gate_card(
            agent_meta_root, config, local_vars, log, project_root=project_root,
        )
        _warn_compacted_away_rules(
            agent_meta_root, project_root, config, local_vars, log, provider,
            shared_users, _sharer_caps, has_native_rules, compact_rule_stems,
        )

    builder = TemplateBuilder(agent_meta_root / "templates" / "context")
    rendered = builder.build("agents-managed", local_vars)
    if local_vars.get("CONTEXT_PROFILE_COMPACT") == "true":
        _enforce_compact_hard_cap(
            agent_meta_root, config, provider_config, project_root, pc,
            target_name, rendered,
        )
    return _apply_platform_context_substitution(
        rendered, platform_vars,
        target_name or pc.get("context_file") or "context managed block", log,
    )

# IC-15 Nr. 9 (F-07): Claude Code loads CLAUDE.local.md next to CLAUDE.md
# (docs: "Local instructions"); CLAUDE.personal.md was never read.
CLAUDE_LOCAL_FILE = "CLAUDE.local.md"
CLAUDE_PERSONAL_LEGACY_FILE = "CLAUDE.personal.md"


def init_claude_personal(
    agent_meta_root: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
):
    """Create the personal Claude context file ``CLAUDE.local.md`` once.

    Copies ``CLAUDE.personal-template.md`` to ``CLAUDE.local.md`` -- the file
    Claude Code actually loads (IC-15 Nr. 9). A legacy ``CLAUDE.personal.md``
    holds the user's own notes and is never touched; while it exists no
    ``CLAUDE.local.md`` is created and the sync warns to rename it (the legacy
    file was never loaded by Claude Code).
    """
    template_path = agent_meta_root / "templates" / "configs" / "CLAUDE.personal-template.md"
    target_path = project_root / CLAUDE_LOCAL_FILE
    legacy_path = project_root / CLAUDE_PERSONAL_LEGACY_FILE

    if target_path.exists():
        log.skip(CLAUDE_LOCAL_FILE, "already exists")
        return
    if legacy_path.exists():
        log.warning(
            f"{CLAUDE_PERSONAL_LEGACY_FILE} is not loaded by Claude Code — rename it to "
            f"{CLAUDE_LOCAL_FILE} to keep your personal notes in context (IC-15 Nr. 9); "
            f"{CLAUDE_LOCAL_FILE} is not created while the legacy file exists"
        )
        return
    if is_absent_gitignored_target(target_path, dry_run):
        log.skip(CLAUDE_LOCAL_FILE, "absent (target root gitignored)")
        return

    if not template_path.exists():
        log.warning(f"CLAUDE.personal-template.md not found — skipping {CLAUDE_LOCAL_FILE} creation")
        return

    content = template_path.read_text(encoding="utf-8")
    log.action("INIT", CLAUDE_LOCAL_FILE, "templates/configs/CLAUDE.personal-template.md")
    if not dry_run:
        target_path.write_text(content, encoding="utf-8")


def init_opencode_personal(
    agent_meta_root: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
):
    """Copy AGENTS.personal-template.md to AGENTS.personal.md if not present yet.

    Gitignored, never committed, loaded via the `instructions` field in
    opencode.json. Callers gate on the provider key ``personal_agents_file``
    (IC-15 Nr. 9): harnesses that do not read the file never get it.
    """
    template_path = agent_meta_root / "templates" / "configs" / "AGENTS.personal-template.md"
    target_path = project_root / "AGENTS.personal.md"

    if target_path.exists():
        log.skip("AGENTS.personal.md", "already exists")
        return
    if is_absent_gitignored_target(target_path, dry_run):
        log.skip("AGENTS.personal.md", "absent (target root gitignored)")
        return

    if not template_path.exists():
        log.warning("AGENTS.personal-template.md not found — skipping AGENTS.personal.md creation")
        return

    content = template_path.read_text(encoding="utf-8")
    log.action("INIT", "AGENTS.personal.md", "templates/configs/AGENTS.personal-template.md")
    if not dry_run:
        target_path.write_text(content, encoding="utf-8")


def init_settings_json(
    agent_meta_root: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
    providers: list[str] | None = None,
    provider_config: dict | None = None,
    variables: dict | None = None,
    config: dict | None = None,
    active_set=None,
):
    """Create provider settings files if they do not exist yet.

    Iterates over all active providers (or every configured provider if no
    explicit list is given) and initializes the committed settings file once.
    The hooks section for Claude is managed separately by sync_hooks().

    ``config``/``active_set`` feed the #1090/D16 entry-point invariant. The
    sync stage passes neither, so the canonical project config is re-read once
    here; that keeps provider-scoped ``orchestrator.mode: main-chat`` visible
    instead of falling back to the global mode variable.
    """
    pc = provider_config or {}
    requested = providers if providers is not None else list(pc.keys())
    # Validate the provider list once: an unknown provider id or an unsafe
    # settings path is a configuration error that is reported and skipped,
    # never an index/traversal exception halfway through the init.
    active: list[str] = []
    for provider in requested:
        prov_cfg = pc.get(provider)
        if prov_cfg is None:
            log.warn(
                f"settings init: provider '{provider}' is not configured in "
                "provider_config — skipped"
            )
            continue
        settings_file = prov_cfg.get("settings_file")
        if settings_file:
            try:
                safe_path(project_root, settings_file)
            except (SyncError, ValueError) as exc:
                log.warn(f"settings init: provider '{provider}': {exc} — skipped")
                continue
        active.append(provider)
    # The active set is only needed while a settings file is still to be
    # created and could carry an entry point; do not pay for it on every sync.
    needs_entry_point_check = any(
        pc[provider].get("settings_file")
        and pc[provider].get("primary-role")
        and not safe_path(project_root, pc[provider]["settings_file"]).exists()
        for provider in active
    )
    if config is None and needs_entry_point_check:
        config = _project_config_for_init(project_root)
    if active_set is None and config and needs_entry_point_check:
        from .active_set import compute_active_set

        try:
            active_set = compute_active_set(
                config, agent_meta_root, project_root, warn_sink=[]
            )
        except Exception:  # noqa: BLE001 - settings init is fail-soft
            active_set = None
    for provider in active:
        _init_provider_settings_json(
            project_root,
            pc[provider],
            agent_meta_root,
            variables or {},
            log,
            dry_run,
            provider=provider,
            config=config,
            active_set=active_set,
        )


def init_settings_local_json(
    agent_meta_root: Path,
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
    providers: list[str] | None = None,
    provider_config: dict | None = None,
    variables: dict | None = None,
) -> None:
    """Create provider-local settings files if they do not exist yet.

    These files are gitignored and intended for personal / machine-local
    overrides. Created once on --init or first sync — never overwritten.
    """

    pc = provider_config or {}
    active = providers if providers is not None else list(pc.keys())
    for provider in active:
        prov_cfg = pc[provider]
        local_file = prov_cfg.get("settings_local_file")
        if not local_file:
            continue
        target_path = safe_path(project_root, local_file)
        if target_path.exists():
            log.skip(str(target_path.relative_to(project_root)), "already exists")
            continue
        if is_absent_gitignored_target(target_path, dry_run):
            log.skip(str(target_path.relative_to(project_root)),
                     "absent (target root gitignored)")
            continue

        template_rel = prov_cfg.get("settings_local_template")
        template_path = agent_meta_root / template_rel if template_rel else None
        if template_path and template_path.exists():
            content = substitute(
                template_path.read_text(encoding="utf-8"),
                variables or {}, template_rel, log,
            )
            source_label = template_rel
        else:
            content = _settings_local_fallback(local_file)
            source_label = "personal/local skeleton (gitignored)"

        log.action("INIT", str(target_path.relative_to(project_root)), source_label)
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(content, encoding="utf-8")


def _settings_local_fallback(local_file: str) -> str:
    """Return a minimal, extension-aware skeleton for a local settings file."""
    lower = local_file.lower()
    if lower.endswith((".yaml", ".yml")):
        return "# Local overrides — managed by agent-meta, never committed\n"
    return '{\n}\n'


def ensure_gitignore_entries(
    project_root: Path,
    log: SyncLog,
    dry_run: bool,
    gitignore_entries: list[str] | None = None,
    exact_entries: list[str] | None = None,
):
    """Ensure required entries exist in a managed block in .gitignore.

    Writes a clearly marked block so users know the entries are managed by
    agent-meta and should not be removed manually.

    gitignore_entries: entries to add (additive — never removes existing block entries).
    exact_entries: if provided, the managed block is set to exactly these entries
                   (entries no longer needed are removed from the block).
    """
    if exact_entries is not None:
        required = list(exact_entries)
    elif gitignore_entries is not None:
        required = list(gitignore_entries)
    else:
        required = []

    gitignore_path = project_root / ".gitignore"
    existing = gitignore_path.read_text(encoding="utf-8") if gitignore_path.exists() else ""

    # Extract current block content if present
    block_pattern = re.compile(
        re.escape(GITIGNORE_BLOCK_BEGIN) + r"(.*?)" + re.escape(GITIGNORE_BLOCK_END),
        re.DOTALL,
    )
    block_match = block_pattern.search(existing)
    block_entries: set[str] = set()
    if block_match:
        block_entries = {
            line.strip() for line in block_match.group(1).splitlines() if line.strip()
        }

    required_set = set(required)
    if exact_entries is not None:
        # Exact mode: block must contain exactly required_set.
        # ponytail: a plain sorted() is WRONG here — git uses last-match-wins, so
        # a re-include negation (`!/.claude/3-project/`, issue #746) must appear
        # AFTER its exclude (`/.claude/*`). But '!' (0x21) sorts before '/'
        # (0x2F), so sorted() would emit the negation first, making it a no-op
        # and silently breaking the kept path. Split into non-negated-first /
        # negated-after groups (each sorted) so excludes always precede their
        # negations. The `changed`/added/removed comparisons below stay pure set
        # ops (order-independent) — only the written OUTPUT order changes.
        new_block_entries = (
            sorted(e for e in required_set if not e.startswith("!"))
            + sorted(e for e in required_set if e.startswith("!"))
        )
        changed = block_entries != required_set
        added = sorted(required_set - block_entries)
        removed = sorted(block_entries - required_set)
    else:
        # Additive mode: add missing entries, never remove
        missing = [e for e in required if e not in block_entries]
        if not missing:
            log.skip(".gitignore", "all required entries already present")
            return
        # Same exclude-before-negate ordering as the exact path (see above).
        merged = block_entries | required_set
        new_block_entries = (
            sorted(e for e in merged if not e.startswith("!"))
            + sorted(e for e in merged if e.startswith("!"))
        )
        changed = True
        added = missing
        removed = []

    if not changed:
        log.skip(".gitignore", "all required entries already present")
        return

    new_block = (
        GITIGNORE_BLOCK_BEGIN + "\n"
        + "\n".join(new_block_entries) + "\n"
        + GITIGNORE_BLOCK_END
    )

    if block_match:
        # Function replacement keeps generated path entries verbatim (#674).
        new_content = block_pattern.sub(lambda _m: new_block, existing)
    else:
        new_content = existing.rstrip("\n") + "\n\n" + new_block + "\n"

    parts = []
    if added:
        parts.append(f"added: {', '.join(added)}")
    if removed:
        parts.append(f"removed: {', '.join(removed)}")
    log.action("UPDATE", ".gitignore", f"managed block — {'; '.join(parts)}")
    if not dry_run:
        gitignore_path.write_text(new_content, encoding="utf-8")


def sync_claude_md_static(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider_config: dict | None = None,
):
    """Create or regenerate the STATIC part of CLAUDE.md (above the managed block).

    Supersedes the old write-once init_claude_md(): the static header (project
    name, tech stack, architecture — all derived from project.yaml) is now
    refreshed on every sync so it never drifts. The managed block itself stays
    owned by _update_managed_html_block() and is
    preserved verbatim here. User edits to the static part are detected via the
    sidecar hash store and backed up before overwrite.
    """


    template_path = agent_meta_root / "templates" / "configs" / "CLAUDE.project-template.md"
    target_path = project_root / "CLAUDE.md"
    rel = "CLAUDE.md"

    if not template_path.exists():
        log.warning(f"CLAUDE.project-template.md not found at {template_path}")
        return

    if not target_path.exists():
        fallback_partials = agent_meta_root / "templates" / "context" / "partials"
        builder = TemplateBuilder(template_path.parent, fallback_partials_dir=fallback_partials)
        rendered = builder.build(template_path.stem, variables)
        new_header, _managed, _footer = _split_context_file(rendered)
        log.action("INIT", rel, "templates/configs/CLAUDE.project-template.md")
        _write_reader_context(
            target_path, rendered,
            agent_meta_root=agent_meta_root, project_root=project_root,
            config=config, provider_config=provider_config, dry_run=dry_run,
        )
        _record_static_hash(
            project_root, rel, _normalize_static_sig(_strip_user_notes(new_header)), dry_run
        )
        return

    _regenerate_static_context(
        project_root, target_path, template_path, variables, log, dry_run,
        rel_label=rel, source_label="CLAUDE.project-template.md",
        config=config, provider_config=provider_config,
        agent_meta_root=agent_meta_root,
    )


def only_variables(
    project_root: Path,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    providers: list[str] | None = None,
    provider_config: dict | None = None,
    config: dict | None = None,
    agent_meta_root: Path | None = None,
) -> bool:
    """Re-apply the configured variables to existing provider context files.

    The generated context files (CLAUDE.md, AGENTS.md, …) do not keep the
    ``{{VARIABLE}}`` placeholders around: a full sync already substituted every
    variable to its literal value. So substituting only *open* placeholders —
    the historic behaviour — can never propagate a changed variable value to an
    already-rendered file (issue #806).

    The fix re-renders the **static part** (header + template footer) from the
    provider's ``context_template`` using the current ``variables``, exactly as
    the full-sync path does via :func:`_regenerate_static_context`, while

    * the ``agent-meta:managed-begin … managed-end`` block is preserved verbatim
      (S3 / AC-18 — refreshing the agent hints + rules table remains a full-sync
      job), and
    * the user-notes section is preserved (``_preserve_user_notes``).

    After the static refresh, any still-open ``{{VAR}}`` outside the managed
    block is substituted directly (back-compat with the historic behaviour and a
    safety net when no template exists or the file has no managed block yet).

    ``config`` / ``agent_meta_root`` are optional for back-compat; when either is
    absent the static refresh is skipped and only open placeholders are
    substituted. The provider context file is never regenerated from scratch
    (``--init`` owns creation) and agents are never touched.

    Returns ``True`` when at least one configured context file was found, else
    ``False``. The library never prints or exits (issue #1593): the CLI handler
    owns the message and the exit code.
    """
    pc = provider_config or {}
    active = providers if providers is not None else list(pc.keys())
    found_any = False
    regenerated: set[str] = set()
    for provider in active:
        provider_pc = pc.get(provider, {})
        context_file = provider_pc.get("context_file")
        if not context_file:
            continue
        target_path = safe_path(project_root, context_file)
        if not target_path.exists():
            continue
        found_any = True
        content = target_path.read_text(encoding="utf-8")

        if _MANAGED_BLOCK_RE.search(content):
            log.warning(
                f"{context_file}: --only-variables refreshes the static part from "
                "the template and substitutes placeholders — the agent-meta managed "
                "block is not re-rendered (S3); run a full sync to refresh it."
            )

        # Re-render the static part once per physical file (AGENTS.md is shared
        # by several providers — e.g. Gemini + Opencode — so a per-provider loop
        # would process it more than once; the first template wins).
        if config is not None and agent_meta_root is not None and context_file not in regenerated:
            template_name = provider_pc.get("context_template")
            template_path = agent_meta_root / template_name if template_name else None
            # Footer semantics mirror the full-sync path: a dedicated context
            # file (e.g. CLAUDE.md, has_dedicated_context_file) keeps its footer
            # verbatim, while the shared AGENTS.md family rebuilds the template
            # footer. Key-driven — no provider-name branch.
            rebuild_footer = not provider_pc.get("has_dedicated_context_file", False)
            _regenerate_static_context(
                project_root, target_path, template_path, variables, log, dry_run,
                rel_label=context_file,
                source_label=template_name or context_file,
                rebuild_footer=rebuild_footer,
                config=config, provider_config=provider_config,
                agent_meta_root=agent_meta_root,
            )
            regenerated.add(context_file)

        # Re-read: the static refresh above may have rewritten the file.
        content = target_path.read_text(encoding="utf-8")
        new_content = substitute(content, variables, context_file, log)

        if new_content == content:
            log.skip(context_file, "no open placeholders")
        else:
            log.action("WRITE", context_file, "variables from config")
            _write_reader_context(
                target_path, new_content,
                agent_meta_root=agent_meta_root, project_root=project_root,
                config=config, provider_config=provider_config, dry_run=dry_run,
            )

    if not found_any:
        # No print/sys.exit here: a library function must not terminate the
        # process (issue #1593). The CLI handler reports and sets the exit code.
        return False
    return True


def sync_prompts_for_continue(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    variables: dict,
    log: SyncLog,
    dry_run: bool,
    provider_config: dict | None = None,
    *,
    provider: str,
    active_set,
):
    """Generate <commands_dir>/<role>.md as invokable slash-commands.

    IC-18 no. 15: prompts are generated only for ``active_set.roles`` (gates
    and the roles allowlist already applied), never from the raw allowlist.

    ``provider`` is the registry key of a provider with ``has_prompt_commands``;
    the output directory and extension/snippet paths come from its registry
    entry (no provider literal here, SR-A-06).

    Controlled by provider-options.<provider> (today: Continue):
        generate-prompts: true          # enable (default: false)
        prompt-mode: "full" | "slim"    # full = complete agent body (default)
                                        # slim = compact role + core rules only

    Works with any local LLM — no tool calling required.
    Slash-commands: /developer, /git, /orchestrator, ...
    """
    from .agent_sync import _source_label, compose_agent
    from .frontmatter import (
        AGENTS_DIR,
        _strip_frontmatter,
        collect_sources,
        extract_frontmatter_field,
        target_filename,
    )
    from .provider_transform import (
        _make_slim_body,
        _strip_extension_hook_lines,
        should_strip_extension_hook,
    )
    from .providers import resolve_provider_options
    from .roles import build_role_map

    opts = resolve_provider_options(config, provider)
    if not opts.get("generate-prompts", False):
        return

    pc = (provider_config or {}).get(provider, {})
    provider_vars = {
        'EXTENSION_DIR': pc.get('extension_dir', '.continue/3-project'),
        'SNIPPETS_DIR': pc.get('snippets_dir', '.continue/snippets'),
        'PENDING_TASKS_FILE': pc.get('pending_tasks_file', '.continue/pending-tasks.md'),
        'SKILLS_DIR': pc.get('skills_dir', '.continue/skills'),
    }
    from .ask_user_render import ask_user_render_vars

    provider_vars.update(ask_user_render_vars(agent_meta_root, provider))
    merged_vars = {**variables, **provider_vars}

    role_map = build_role_map(agent_meta_root)
    prompt_mode = opts.get("prompt-mode", "full")
    platforms = config.get("platforms", [])
    overrides, _ = collect_sources(agent_meta_root, platforms)
    allowed_roles = active_set.roles

    prompts_dir = project_root / pc.get("commands_dir", ".continue/prompts")
    if not dry_run:
        prompts_dir.mkdir(parents=True, exist_ok=True)

    expected: set[str] = set()

    for role, source_path in overrides.items():
        filename = target_filename(role, role_map)
        if not filename:
            continue
        if role not in allowed_roles:
            continue

        expected.add(filename)
        target_path = safe_path(prompts_dir, filename)
        content = source_path.read_text(encoding="utf-8")

        # Composition
        extends_base = extract_frontmatter_field(content, "extends")
        if extends_base:
            base_path = agent_meta_root / AGENTS_DIR / extends_base
            content = compose_agent(base_path, content, log)

        rel_source = str(source_path.relative_to(agent_meta_root))
        content = substitute(content, merged_vars, rel_source, log)
        content = strip_inactive_conditional_blocks(content, merged_vars, log=log)

        # Apply PAL delegation syntax for Continue prompts
        from .delegation_syntax import DelegationSyntaxEngine
        pal_engine = DelegationSyntaxEngine(config_dir=agent_meta_root / "config")
        content = pal_engine.apply(content, provider)

        template_description = extract_frontmatter_field(content, "description") or f"Agent for {role}."
        template_description = template_description.replace("{{PROJECT_NAME}}", _project_name(config, variables))

        # Strip original frontmatter, optionally slim the body
        body = _strip_frontmatter(content)
        if should_strip_extension_hook((provider_config or {}).get(provider)):
            body = _strip_extension_hook_lines(body)
        if prompt_mode == "slim":
            body = _make_slim_body(body)

        # Build Continue prompt frontmatter. The description is serialized as a
        # JSON string (a double-quoted YAML scalar): quotes, backslashes and
        # newlines from a folded frontmatter description can never break the
        # generated YAML (issue #1593).
        fm = (
            f"---\n"
            f"name: {role}\n"
            f"description: {json.dumps(template_description, ensure_ascii=False)}\n"
            f"invokable: true\n"
            f"---\n"
        )
        final = fm + body

        # Provenance label for the log only (no rendered artifact carries it).
        # The shared derivation keeps a domain role at its layer
        # (``1-generic/<domain>/<role>.md``) instead of reporting the domain
        # folder as the layer (#820 D12).
        source_label = _source_label(source_path, agent_meta_root)
        rel_out = str(target_path.relative_to(project_root))
        # Route through write_checked so an unchanged prompt is a no-op
        # (log.skip) instead of an unconditional WRITE action. Without this,
        # `sync.py --check` reported drift forever on a converged tree
        # (issue #802): the byte-identical content was still logged as pending.
        if write_checked(target_path, final, log, source_label,
                         dry_run=dry_run):
            log.action("WRITE", rel_out, f"{source_label} [prompt/{prompt_mode}]")
        else:
            log.note_unchanged(rel_out)

    # Stale cleanup
    managed_index = prompts_dir / ".agent-meta-managed"
    # IC-08/OQ-9: prompt files carry no agent-meta provenance marker, so the
    # fail-closed bootstrap (no marker/predicate) adopts nothing when the
    # index is absent — an unmanaged prompt is never swept by a fail-open
    # "delete everything unexpected" fallback.
    previously_managed = bootstrap_previously_managed(
        prompts_dir, managed_index, "*.md"
    )

    cleanup_stale_managed_files(
        prompts_dir,
        project_root,
        previously_managed,
        expected,
        log,
        dry_run,
        "role removed from config",
    )

    write_managed_index(managed_index, expected, dry_run)


def sync_snippets_for_provider(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
    provider_config: dict,
):
    """Copy snippet files from agent-meta/snippets/ to the provider-specific snippets dir.

    Only copies snippets referenced via TESTER_SNIPPETS_PATH (or similar *_SNIPPETS_PATH
    variables) in the project config. Unknown snippet files are skipped.
    All referenced paths are resolved relative to agent-meta/snippets/.
    """
    from .frontmatter import extract_frontmatter_field

    pc = provider_config.get(provider, {})
    snippets_dir_rel = pc.get('snippets_dir')
    if not snippets_dir_rel:
        log.note("snippets", f"skipped for {provider} — no snippets_dir configured")
        return

    variables = config.get("variables", {})
    snippets_root = agent_meta_root / SNIPPETS_DIR
    try:
        # The configured snippets_dir is project-relative; containment is
        # checked against the project root, not the (possibly escaping) join.
        target_root = safe_path(project_root, snippets_dir_rel)
    except ValueError as exc:
        log.warning(f"snippets_dir '{snippets_dir_rel}' rejected: {exc}")
        return

    if not snippets_root.exists():
        return

    # Collect all *_SNIPPETS_PATH values from config variables
    snippet_paths: list[str] = [
        v for k, v in variables.items()
        if k.endswith("_SNIPPETS_PATH") and v
    ]

    # Remove stale snippet files no longer referenced in config. Fail-closed:
    # only files recorded in the managed index are deleted; a missing index
    # adopts nothing (per the shared managed-index contract).
    expected_rel_paths: set[str] = set(snippet_paths)
    if target_root.exists() or expected_rel_paths:
        managed_index = target_root / ".agent-meta-managed"
        previously_managed = bootstrap_previously_managed(
            target_root, managed_index, "*.md"
        )
        for stale_name in sorted(previously_managed - expected_rel_paths):
            try:
                stale_path = safe_path(target_root, stale_name)
            except ValueError as exc:
                log.warning(f"snippet stale cleanup skipped '{stale_name}': {exc}")
                continue
            if not stale_path.is_file():
                continue
            log.action(
                "DELETE", str(stale_path.relative_to(project_root)), "stale snippet",
            )
            if dry_run:
                from .io import record_pending_removal
                record_pending_removal(stale_path)
                continue
            try:
                stale_path.unlink()
            except OSError as exc:
                log.warning(
                    f"snippet stale cleanup could not delete '{stale_name}': "
                    f"{type(exc).__name__}: {exc}"
                )
        write_managed_index(managed_index, expected_rel_paths, dry_run)

    if not snippet_paths:
        return

    for rel_path in snippet_paths:
        # Both ends are config-derived strings: resolve them with containment
        # (symlink/`..` escape) instead of a bare join (issue #1593).
        try:
            source_path = safe_path(snippets_root, rel_path)
        except ValueError as exc:
            log.warning(f"Snippet path rejected: {rel_path!r}: {exc}")
            continue
        if not source_path.exists():
            log.warning(f"Snippet not found: snippets/{rel_path}")
            continue

        try:
            target_path = safe_path(target_root, rel_path)
        except ValueError as exc:
            log.warning(f"Snippet target rejected: {rel_path!r}: {exc}")
            continue
        source_content = source_path.read_text(encoding="utf-8")
        snippet_version = extract_frontmatter_field(source_content, "version")
        version_label = f"@{snippet_version}" if snippet_version else ""

        log.action(
            "COPY",
            str(target_path.relative_to(project_root)),
            f"snippets/{rel_path}{version_label}",
        )
        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(source_content, encoding="utf-8")
