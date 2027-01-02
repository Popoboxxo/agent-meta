"""External-tool injection drift scanning + artifact rendering.

Split out of ``external_tools.py`` (module size limit — see CLAUDE.md
"Python (scripts/lib/)" conventions, <= 600 lines per module) to keep the
registry/activation/rule-generation concerns in that module separate from the
drift-detection concern here. Public API (``scan_injection_drift``,
``render_injection_drift_artifacts``) stays importable from
``scripts.lib.external_tools`` via thin re-export wrappers there — this
module is the only thing that actually imports from ``external_tools`` (not
the other way around), so there is no import cycle.
"""
from __future__ import annotations

import warnings
from pathlib import Path

from .deactivation import get_active_providers
from .external_tools import (
    DEFAULT_RULES_DIR,
    TOOL_RULE_PREFIX,
    resolve_injection_path,
)
from .generated_file_drift import is_backup_name, is_managed_artifact
from .io import write_checked
from .log import SyncLog
from .registry_query import (
    load_external_tools_registry,
    load_mcp_registry,
    resolve_active_external_tools,
    resolve_active_mcp_servers,
)
from .rule_index import read_managed_index

DRIFT_FILENAME = "external-tools-drift.md"
_DRIFT_CAP = 10

# Runtime output written by agent-meta's own hooks (not by a sync writer):
# orchestrator-guard-impl.sh appends its audit trail to
# `<hooks_dir>/.guard-audit.log`. It carries no managed marker/index entry, so
# the generic managed-artifact check cannot excuse it -- without this constant
# it reads as a foreign hook on every sync (issue #1084).
_AGENT_META_RUNTIME_ARTIFACTS = frozenset({".guard-audit.log"})


def _read_managed_index(dir_path: Path) -> set[str]:
    """Read the shared rules.py-owned '.agent-meta-managed' index from dir_path."""
    return read_managed_index(dir_path / ".agent-meta-managed")


# ---------------------------------------------------------------------------
# Drift artifact rendering
# ---------------------------------------------------------------------------

def _generate_drift_content(findings: list[dict]) -> str:
    """Generate Markdown content for external-tools-drift.md from findings."""
    lines = [
        "# External-Tool Injection Drift", "",
        "> Automatisch erkannt von `check_injection_drift` — Fremd-Artefakte, die keinem "
        "aktiven Tool in `config/plugin-catalog.yaml` als `permitted-injections` "
        "deklariert sind. Nur Warnung, kein automatisches Eingreifen.",
        "", "---", "",
    ]
    shown = findings[:_DRIFT_CAP]
    for f in shown:
        tool_label = f["tool"] or "keinem registrierten Tool zugeordnet"
        provider_tag = f" [{f['provider']}]" if f.get("provider") else ""
        lines.append(f"- `{f['path']}` ({f['kind']}){provider_tag} — {tool_label}")
    remaining = len(findings) - len(shown)
    if remaining > 0:
        lines.append(f"- … {remaining} weitere, siehe sync.log")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_injection_drift_artifacts(
    findings_by_provider: dict[str, list[dict]],
    project_root: Path,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Render sparse external-tools-drift.md files when drift is detected.

    For each provider with has_rules: True, if findings exist, write
    .claude/rules/external-tools-drift.md (capped at 10 items). If no
    findings exist, delete the file if present. Warnings are logged for all
    findings regardless of has_rules setting. Uses write_checked for
    idempotence.

    Findings of providers WITHOUT has_rules have no rules dir to be reported
    in; they are merged — tagged with their source provider — into the first
    has_rules provider's report (issue #1084). If no provider has rules at
    all, the findings stay in sync.log and a note says so.
    """
    rules_providers = [
        provider for provider in findings_by_provider
        if provider_config.get(provider, {}).get("has_rules")
    ]
    extras = [
        {**finding, "provider": provider}
        for provider, findings in findings_by_provider.items()
        if provider not in rules_providers
        for finding in findings
    ]
    if extras and not rules_providers:
        log.note(
            "external-tools-drift",
            f"{len(extras)} findings only in sync.log (no provider with has_rules)",
        )

    for provider, findings in findings_by_provider.items():
        pc = provider_config.get(provider, {})

        # Log warnings for all findings unconditionally.
        for f in findings:
            log.warning(
                f"external-tools: undeclared artifact '{f['path']}' ({f['kind']}) for provider "
                f"'{provider}' — not covered by any active tool's permitted-injections; "
                "fix: declare the path in that tool's permitted-injections or remove the artifact"
            )

        # Skip file rendering for providers without has_rules capability.
        if not pc.get("has_rules"):
            continue

        if rules_providers and provider == rules_providers[0]:
            findings = findings + extras

        rules_dir = project_root / (pc.get("rules_dir") or DEFAULT_RULES_DIR)
        target_path = rules_dir / DRIFT_FILENAME

        if not findings:
            if target_path.exists():
                log.action("DELETE", str(target_path.relative_to(project_root)), "no drift found")
                if not dry_run:
                    target_path.unlink()
            continue

        content = _generate_drift_content(findings)
        rel_out = str(target_path.relative_to(project_root))

        if not dry_run:
            target_path.parent.mkdir(parents=True, exist_ok=True)

        if write_checked(target_path, content, log, "external-tools-drift", dry_run=dry_run):
            log.action("WRITE", rel_out, "external-tools-drift")
        else:
            log.note_unchanged(rel_out)


# ---------------------------------------------------------------------------
# Injection drift scanning
# ---------------------------------------------------------------------------

# Top-level entries under a provider's infra root that agent-meta itself may
# place there, independent of the four managed subdirs. Keyed by the
# provider_config field that names each one; a field absent from `pc` is
# skipped (not every provider has every capability).
_INFRA_ROOT_KNOWN_KEYS = [
    "agents_dir", "hooks_dir", "rules_dir", "commands_dir", "skills_dir",
    "snippets_dir", "extension_dir", "artifact_dir", "checkpoint_dir",
    "settings_file", "pending_tasks_file", "pipeline_details_dir",
    "routing_detail_file",
]
# Written by sync_pipeline_detail_files() (scripts/lib/pipelines.py) for
# every active provider unconditionally — not gated by a has_X capability
# like hooks_dir/rules_dir/commands_dir, so it doesn't fit the
# capability_by_key fallback loop below. sync.py derives its path from
# agents_dir's parent when no explicit `pipeline_details_dir` is configured
# in ai-providers.yaml, but the basename is always this constant regardless
# of provider.
_PIPELINE_DETAILS_DIR_NAME = "pipeline-details"
# PR 4.1 / P26 (E-23): lazy routing detail file — a generated artifact beside
# agents_dir, not an external-tool injection. Registered as a known basename
# so scan_injection_drift does not report it as an undeclared "other" file.
_ROUTING_DETAILS_FILE_NAME = "routing-details.md"
# Written by sync_pipeline_detail_files() into the pipeline-details dir
# (intent-routing stage 6a) and tracked in that dir's managed index.
_SELECTIONS_FILE_NAME = "_selections.md"
# Per-provider hardcoded fallback dirs for capability-gated keys that some
# providers historically never stored in ai-providers.yaml, relying instead on
# a literal default in the sync code itself (dir_specs above /
# lib.commands.sync_commands_for_provider). Without this, the fallback
# directory is agent-meta's own managed dir, but scan_injection_drift has no
# key to read its name from and misreports it as a top-level foreign "other"
# finding.
#
# commands_dir is now explicit in ai-providers.yaml for Claude/Continue
# (issue #735), so those two entries are redundant-but-harmless; they are kept
# for backward compatibility with project configs that predate the change.
#
# Mammouth declares `has_commands: false` (issue #735, matched by
# provider-capabilities.yaml commands: false): it has no command writer, so
# there is nothing to misreport and no fallback dir is needed. Add its literal
# target dir here if a Mammouth commands writer ever lands.
_INFRA_ROOT_FALLBACK_DIRS = {
    "hooks_dir": {"Claude": ".claude/hooks"},
    "rules_dir": {"Claude": DEFAULT_RULES_DIR},
    "commands_dir": {"Claude": ".claude/commands", "Continue": ".continue/prompts"},
}


def _record_or_delegate_finding(
    child: Path,
    kind: str,
    project_root: Path,
    provider_findings: list[dict],
) -> None:
    """Record *child* as a finding, unless agent-meta itself fully manages it.

    Recognition of agent-meta's own artifacts is delegated to the shared
    ``is_managed_artifact`` predicate — the same managed-marker / managed-index
    signal the generated-file-drift scanner uses. A file that carries an
    ``agent-meta:managed-begin`` marker, or whose name is listed in a sibling
    ``.agent-meta-managed`` (or ``-mcp``/``-tools``) index, is agent-meta's own
    product and never a foreign injection.

    Directories are excused only when the WHOLE subtree is agent-meta's own
    (``_dir_is_fully_managed``): either the directory carries its own
    ``.agent-meta-managed`` index, or every regular file beneath it is managed
    (marker / index) and every nested directory is likewise fully managed. A
    directory that merely *contains* one managed file is NOT excused — an
    unmanaged sibling (e.g. a foreign script dropped next to a managed decoy)
    must stay visible. This fills the gap left by the per-directory INDEX
    lookups (which only see files registered in a *sibling* index for the four
    scanned subdirs): the provider infra ROOT (``.claude/``, ``.gemini/``, ...)
    and non-indexed artifacts like ``.gemini/policies`` were previously
    invisible to recognition and were misread as foreign on the first post-sync
    run (issue #802).
    """
    if child.is_dir():
        if _dir_is_fully_managed(child):
            return
    elif is_managed_artifact(child):
        return
    provider_findings.append({
        "path": str(child.relative_to(project_root)),
        "kind": kind,
        "tool": None,
    })


def _iter_children(directory: Path) -> list[Path]:
    """Sorted entries of *directory*; an unreadable container yields none.

    Mirrors ``_dir_is_fully_managed``'s OSError handling: a permission error on
    one directory must never abort the whole drift scan with a traceback.
    """
    try:
        return sorted(directory.iterdir())
    except OSError:
        return []


def _dir_is_fully_managed(directory: Path) -> bool:
    """True when *directory* and its whole subtree are agent-meta-managed.

    A directory carrying its own ``.agent-meta-managed`` index (e.g.
    ``.claude/hooks/release-gates/``) is managed outright. Otherwise it is
    managed only when every descendant regular file is managed (content marker
    or sibling index entry) AND every nested directory is itself fully managed,
    with at least one managed artifact present (an empty directory carries no
    provenance and therefore reads as foreign).

    agent-meta's own bookkeeping files (``.agent-meta-managed*`` indexes and
    ``.sync-backup-<ts>`` siblings) count as managed. Any unmanaged sibling or
    nested directory makes the WHOLE directory read as foreign, so it is
    reported as a finding (never silently excused) — one managed decoy must not
    hide an unmanaged neighbour. Unreadable containers fail closed (foreign).
    """
    if directory.is_symlink():
        # Never follow a symlinked directory: its target has no provenance in
        # this tree and a link loop would recurse without bound.
        return False
    index = directory / ".agent-meta-managed"
    if index.is_file() and not index.is_symlink():
        return True
    try:
        entries = sorted(directory.iterdir())
    except OSError:
        return False
    saw_managed = False
    saw_backup = False
    for entry in entries:
        name = entry.name
        if name == ".agent-meta-managed" or name.startswith(".agent-meta-managed-"):
            saw_managed = True
            continue
        if is_backup_name(name):
            # A directory reduced to agent-meta's own retention artifacts (all
            # roles removed) is still agent-meta's output, not a foreign
            # injection (issue #1084).
            saw_backup = True
            continue
        if entry.is_symlink():
            # symlink / socket / fifo -- provenance unknown, never assume
            # managed and never recurse through the link (is_dir follows it).
            return False
        if entry.is_dir():
            if not _dir_is_fully_managed(entry):
                return False
            saw_managed = True
        elif entry.is_file():
            if not is_managed_artifact(entry):
                return False
            saw_managed = True
        else:
            # socket / fifo — provenance unknown, never assume managed
            return False
    return saw_managed or saw_backup


def _infra_known_names(pc: dict, provider: str) -> set[str]:
    """Basenames declared under the optional ``infra_known_names`` provider key.

    Must be a list/tuple/set of non-empty strings; a scalar (e.g. a bare
    ``package.json``) would otherwise iterate character-by-character and
    excuse nonsense names. A wrong type/shape is warned about and ignored
    (fail-soft: the key is optional; an undeclared artifact stays a finding).
    """
    raw = pc.get("infra_known_names")
    if raw is None:
        return set()
    if isinstance(raw, (list, tuple, set)) and all(
        isinstance(name, str) and name.strip() for name in raw
    ):
        return {Path(name).name for name in raw}
    warnings.warn(
        f"provider '{provider}': 'infra_known_names' must be a list of "
        f"non-empty strings (got {type(raw).__name__}); ignoring it",
        UserWarning,
        stacklevel=2,
    )
    return set()


def scan_injection_drift(
    agent_meta_root: Path,
    project_root: Path,
    config: dict,
    provider_config: dict,
) -> dict[str, list[dict]]:
    """Find files/dirs under each active provider's infra root that neither
    agent-meta itself manages (per-directory .agent-meta-managed indexes) nor
    any active external tool's permitted-injections declares. Pure — no writes.

    get_active_providers and resolve_active_mcp_servers are imported at module
    top level (Issue #478): deactivation is a leaf-side module and the MCP
    activation resolution lives in lib.registry_query, which does not import
    this module (or mcp) back — the former deferred imports carried no cycle
    anymore.
    """
    registry = load_external_tools_registry(agent_meta_root, config, project_root)
    active_tools = resolve_active_external_tools(config, agent_meta_root, project_root, registry=registry)
    active_mcp = set(resolve_active_mcp_servers(config, agent_meta_root, project_root))
    mcp_registry = load_mcp_registry(agent_meta_root, config, project_root)

    findings_by_provider: dict[str, list[dict]] = {}

    # Only scan providers actually CONFIGURED for this project (resolve_providers)
    # and not deactivated -- get_active_providers() gives exactly that set.
    # is_provider_active() alone was wrong: it only tests deactivation, so every
    # provider merely DEFINED in ai-providers.yaml (Codex/ZCode/... not in the
    # project's `ai-providers` list) was scanned. Harmless for providers whose
    # infra dirs don't exist, but Codex's rules_dir is the project-root `rules/`
    # -- which in agent-meta-self-hosting IS the framework SOURCE tree -- so the
    # scan misread rules/{0-external,1-generic,2-platform} as foreign artifacts
    # and wrote a stray rules/external-tools-drift.md into the source tree.
    active_providers = set(get_active_providers(config, provider_config))

    for provider, pc in provider_config.items():
        if provider not in active_providers:
            continue

        # Permitted set, resolved to absolute paths, keyed by dir-kind.
        permitted_by_kind: dict[str, set[Path]] = {"skill": set(), "hook": set(), "rule": set()}
        permitted_root_extra: set[Path] = set()  # kind: config/other
        for tool_name in active_tools:
            for entry in registry.get(tool_name, {}).get("permitted-injections", []):
                resolved = resolve_injection_path(entry, pc, project_root)
                if entry["kind"] in permitted_by_kind:
                    permitted_by_kind[entry["kind"]].add(resolved)
                else:
                    permitted_root_extra.add(resolved)

        for server_name in active_mcp:
            for entry in mcp_registry.get(server_name, {}).get("permitted-injections", []):
                resolved = resolve_injection_path(entry, pc, project_root)
                if entry["kind"] in permitted_by_kind:
                    permitted_by_kind[entry["kind"]].add(resolved)
                else:
                    permitted_root_extra.add(resolved)

        provider_findings: list[dict] = []

        # A provider's own context_file (Continue: .continue/rules/project-context.md)
        # can live INSIDE its rules_dir -- every other provider's context-file
        # equivalent (e.g. Claude's CLAUDE.md) lives at the project root, outside
        # any scanned dir_spec, so this never mattered before Continue was
        # exercised alongside an active tool/MCP server. context.py writes this
        # file directly (no .agent-meta-managed entry for it, since it isn't a
        # rules.py-managed rule), so without this exclusion it reads as a
        # foreign injection on every sync.
        context_file_rel = pc.get("context_file")
        context_file_path = (project_root / context_file_rel).resolve() if context_file_rel else None

        # --- managed subdirs: skill / hook / rule (declarable kinds) ---
        # "skill" is unconditional (no has_skills flag exists in
        # ai-providers.yaml). "hook"/"rule" are gated on the provider's own
        # has_hooks/has_rules capability flags — without the gate, a provider
        # lacking the key (e.g. Opencode: no hooks_dir/rules_dir at all) would
        # silently fall through to Claude's ".claude/hooks"/".claude/rules"
        # defaults and misattribute Claude's own dir content to it.
        dir_specs = [("skill", pc.get("skills_dir") or ".claude/skills")]
        if pc.get("has_hooks", False):
            dir_specs.append(("hook", pc.get("hooks_dir") or ".claude/hooks"))
        if pc.get("has_rules", False):
            dir_specs.append(("rule", pc.get("rules_dir") or ".claude/rules"))
        for kind, dir_rel in dir_specs:
            dir_path = project_root / dir_rel
            if not dir_path.is_dir():
                continue
            managed = _read_managed_index(dir_path)
            if kind == "rule":
                managed |= {f"{TOOL_RULE_PREFIX}{t}.md" for t in active_tools}
                managed |= {f"mcp-{s}.md" for s in active_mcp}
                # render_injection_drift_artifacts() writes DRIFT_FILENAME
                # into this same dir when findings exist, but never adds it
                # to the dir's own .agent-meta-managed index -- without this,
                # the drift report becomes its own drift finding on the next
                # sync (found via the 2026-09-07 scenario simulation).
                managed.add(DRIFT_FILENAME)
            for child in _iter_children(dir_path):
                # ".agent-meta-managed" (rules.py) plus the per-caller
                # ".agent-meta-managed-mcp" / "-tools" sidecar indexes
                # (mcp.py / external_tools.py) are agent-meta's own
                # bookkeeping files, never a foreign injection.
                if child.name == ".agent-meta-managed" or child.name.startswith(".agent-meta-managed-"):
                    continue
                # `<file>.{sync,user}-backup-<ts>` siblings are agent-meta's own
                # ephemeral safety copies (backup_drifted_files()), never a
                # foreign injection — skipped exactly as generated_file_drift
                # skips them in its managed-file iterators.
                if is_backup_name(child.name):
                    continue
                # agent-meta's own runtime output (not sync-written) lives in
                # this directory too -- see _AGENT_META_RUNTIME_ARTIFACTS.
                if kind == "hook" and child.name in _AGENT_META_RUNTIME_ARTIFACTS:
                    continue
                if child.name in managed:
                    continue
                if context_file_path is not None and child.resolve() == context_file_path:
                    continue
                # A subdirectory is excused only when the WHOLE subtree is
                # agent-meta-managed (own '.agent-meta-managed' index, e.g.
                # hooks/release-gates/ from sync_release_gates() — issue #558 —
                # or every descendant managed). A mixed directory keeps its
                # unmanaged siblings visible. Delegated deliberately generic to
                # _record_or_delegate_finding (sentinel file, not a hardcoded
                # dir name), so any future nested-managed subdirectory is
                # covered too.
                if child.resolve() in permitted_by_kind[kind]:
                    continue
                _record_or_delegate_finding(child, kind, project_root, provider_findings)

        # --- agents_dir: no declarable permitted-injections kind exists for
        # it (per spec — agent files are never legitimately tool-installed).
        # Only an explicit kind: config/other entry (permitted_root_extra)
        # can excuse a finding here; the existing .agent-meta-managed index
        # (agents.py:1498) still excuses agent-meta's own generated roles.
        agents_dir_path = project_root / (pc.get("agents_dir") or ".claude/agents")
        if agents_dir_path.is_dir():
            managed = _read_managed_index(agents_dir_path)
            for child in _iter_children(agents_dir_path):
                if child.name == ".agent-meta-managed":
                    continue
                if is_backup_name(child.name):
                    continue
                if child.name in managed:
                    continue
                if child.resolve() in permitted_root_extra:
                    continue
                _record_or_delegate_finding(child, "other", project_root, provider_findings)

        # --- infra root: loose files/dirs beside the four managed subdirs ---
        # Determined from the provider's own infra root (parent of skills_dir,
        # e.g. ".claude" for Claude) rather than a hardcoded ".claude" literal,
        # so Gemini/.gemini, Opencode/.opencode etc. are covered the same way.
        skills_dir_rel = pc.get("skills_dir")
        if skills_dir_rel:
            infra_root = (project_root / skills_dir_rel).parent
            if infra_root.is_dir() and infra_root != project_root:
                known_names = set()
                for key in _INFRA_ROOT_KNOWN_KEYS:
                    val = pc.get(key)
                    if val:
                        known_names.add(Path(val).name)
                # MCP config files are written by the mcp writer; their
                # basenames come from provider DATA (e.g. Opencode's
                # .opencode/mcp.local.json), never a hardcoded provider map
                # (issue #1084).
                for mcp_key in ("committed-file", "secrets-file"):
                    mcp_val = (pc.get("mcp-config") or {}).get(mcp_key)
                    if mcp_val:
                        known_names.add(Path(mcp_val).name)
                # Optional provider key: runtime artifacts the provider's own
                # toolchain creates inside the infra root (e.g. Opencode's
                # package.json / node_modules). Data-driven, so no provider
                # name appears in code (issue #1084). Type-guarded: a scalar
                # must not iterate character-by-character (advisory #1123).
                known_names.update(_infra_known_names(pc, provider))
                # Capability-gated fallback: the key may be absent from
                # ai-providers.yaml (Claude's hooks_dir/rules_dir/
                # commands_dir, Continue's commands_dir) with sync code
                # falling back to a hardcoded literal instead — only excuse
                # it when the provider actually has the capability, so e.g.
                # Opencode (has_rules: False) doesn't get a same-named
                # directory excused for the wrong reason.
                capability_by_key = {
                    "hooks_dir": "has_hooks", "rules_dir": "has_rules", "commands_dir": "has_commands",
                }
                for key, fallbacks in _INFRA_ROOT_FALLBACK_DIRS.items():
                    if pc.get(capability_by_key[key], False) and provider in fallbacks:
                        known_names.add(Path(fallbacks[provider]).name)
                known_names.add(_PIPELINE_DETAILS_DIR_NAME)
                known_names.add(_ROUTING_DETAILS_FILE_NAME)
                known_names.add(_SELECTIONS_FILE_NAME)
                # settings_local_file's basename varies per provider (e.g.
                # Continue: config.local.yaml, not settings.local.json).
                settings_local_val = pc.get("settings_local_file")
                if settings_local_val:
                    known_names.add(Path(settings_local_val).name)
                known_names.add("settings.local.json")
                # agent-memory/agent-memory-local are a documented agent-meta
                # feature (docs/guides/features/agent-memory.md), not external-
                # tool injections — no dedicated provider_config key exists for
                # them (agent-memory-local only appears buried in Claude's
                # gitignore_entries), so they're excused as literals.
                known_names.add("agent-memory")
                known_names.add("agent-memory-local")
                # Claude Code harness's own session task-scheduler lock —
                # local-machine runtime state (excluded via .git/info/exclude,
                # not a shared gitignore entry), not an external-tool
                # injection or an agent-meta artifact.
                known_names.add("scheduled_tasks.lock")
                for child in _iter_children(infra_root):
                    if child.name in known_names:
                        continue
                    if is_backup_name(child.name):
                        continue
                    if child.resolve() in permitted_root_extra:
                        continue
                    _record_or_delegate_finding(child, "other", project_root, provider_findings)

        findings_by_provider[provider] = provider_findings

    return findings_by_provider
