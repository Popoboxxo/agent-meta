"""Managed .gitignore entry computation (issue #557).

Pure helper functions that compute the entries for the agent-meta managed
.gitignore block. Extracted from sync.py so the derivation is unit-testable
without running a full sync.

Provider differences are expressed exclusively through config keys in
config/ai-providers.yaml (`provider_root_dirs`, `agents_dir`,
`gitignore_entries`) — never through `if provider == "Name"` branches in this
module (provider-agnostic policy).

Toggle semantics (`gitignore.ignore-provider-dirs: true` in project.yaml):
the managed block receives root-anchored whole provider-root directory entries
(`/<root>/`) instead of the provider-internal sub-path allowlist. Entries inside an
ignored provider root are redundant and filtered out. Repo-root files
(sync.log, CLAUDE.personal.md, .mcp.json, opencode.json, top-level context
files, ...) keep their per-category behavior.

Note on additivity: `ensure_gitignore_entries()` rewrites the managed block
exactly only on the Claude-gated path; other paths are additive. Existing
projects may therefore keep previously written sub-path entries after
enabling the toggle — they are harmless (redundant) until the block is
rewritten in exact mode.
"""
from __future__ import annotations

from pathlib import Path

from .io import run_git_check_ignore
from .providers import resolve_providers
from .rules import PROJECT_RULES_DIR
from .tmp_paths import TmpPaths, resolve_tmp_paths

# Markers of the agent-meta managed .gitignore block. Defined here (not in
# context.py) so the shadowing detector can tell rules it wrote itself from
# pre-existing project rules (#1072). context.py imports them.
GITIGNORE_BLOCK_BEGIN = "# --- agent-meta managed (do not edit) ---"
GITIGNORE_BLOCK_END = "# --- end agent-meta managed ---"

# Framework-generated artifacts that are pure snapshots without a CI contract
# and therefore always ignored by the managed block (#1073). Kept in sync with
# ``generated_file_drift.PLATFORM_DEFAULTS_RESOLVED_REL`` via a pin test
# (importing it here would couple the writer to the drift scanner).
FRAMEWORK_GENERATED_ENTRIES: tuple[str, ...] = (
    ".meta-config/platform-defaults.resolved.yaml",
    # Stage 14c snapshot (Issue #1186); pinned to
    # lib.artifact_status.RESOLVED_RELPATH by test_gitignore_platform_defaults.
    ".meta-config/artifact-locations.resolved.json",
)

#: Machine-local files. Config overlays (issue #832): `load_effective_config()` merges
#: `<config>.local` over the shared config, so the overlay must never be
#: committed. Exactly the two standard YAML config names are listed (a JSON
#: config has no overlay); an explicitly passed `foo.yml` base produces
#: `foo.yml.local`, which is NOT auto-ignored -- use one of the standard names
#: or add your own .gitignore entry.
FRAMEWORK_LOCAL_ENTRIES: tuple[str, ...] = (
    ".meta-config/project.yaml.local",
    "agent-meta.config.yaml.local",
    # Backups of user originals (#1742); may contain secrets.
    "*.user-backup-*",
)


def framework_baseline_entries() -> list[str]:
    """Return the framework-wide baseline entries for the additive path (#1073).

    Used when no provider with a dedicated context file is active, so the
    exact managed-block computation is skipped entirely. Includes the
    machine-local config overlays (issue #832) unconditionally.
    """
    return ["sync.log", "*.sync-backup-*", *FRAMEWORK_GENERATED_ENTRIES,
            *FRAMEWORK_LOCAL_ENTRIES]

# Category fallback for Claude's gitignore_entries when the provider config
# carries none (mirrors the historical inline default in sync.py).
_CLAUDE_LOCAL_ENTRIES_FALLBACK: list[str] = [
    ".claude/settings.local.json",
    ".claude/agent-memory-local/",
    "CLAUDE.local.md",
    "CLAUDE.personal.md",
    "sync.log",
]


def _ensure_trailing_slash(path: str) -> str:
    """Return `path` with a guaranteed trailing slash (directory pattern)."""
    return path if path.endswith("/") else path + "/"


def _first_dot_prefixed_segment(path: str) -> str | None:
    """Return the first dot-prefixed segment of a relative path, or None.

    Example: ".claude/agents" -> ".claude"; "agents" -> None.
    """
    for segment in path.split("/"):
        if segment.startswith("."):
            return segment
    return None


def provider_root_dirs_for(provider_cfg: dict) -> list[str]:
    """Resolve the provider-root directory patterns for one provider.

    The explicit config key `provider_root_dirs` (list of directory paths)
    wins. Fallback derivation when the key is missing: the first
    dot-prefixed path segment of `agents_dir` (e.g. `.claude/agents` ->
    `.claude/`). Providers whose generated files do NOT live under a
    dot-directory — or under a dot-directory that is too broad for this
    purpose, e.g. Copilot's `.github/copilot/` inside `.github/` — must
    declare `provider_root_dirs` explicitly.
    """
    explicit = provider_cfg.get("provider_root_dirs")
    if isinstance(explicit, list) and explicit:
        return [_ensure_trailing_slash(str(d)) for d in explicit]
    agents_dir = provider_cfg.get("agents_dir")
    if not agents_dir:
        return []
    segment = _first_dot_prefixed_segment(str(agents_dir))
    return [_ensure_trailing_slash(segment)] if segment else []


def collect_provider_roots(
    providers: list[str],
    provider_config: dict,
) -> list[str]:
    """Ordered, de-duplicated provider-root patterns of the active providers."""
    roots: list[str] = []
    seen: set[str] = set()
    for prov in providers:
        for root in provider_root_dirs_for(provider_config.get(prov, {})):
            if root not in seen:
                seen.add(root)
                roots.append(root)
    return roots


def is_inside_provider_root(path: str, roots: list[str]) -> bool:
    """True when `path` is a provider root itself or lives inside one.

    Both arguments are gitignore-style relative paths; trailing slashes are
    insignificant (gitignore dir patterns end with `/`, file entries do not).
    """
    normalized = path.rstrip("/")
    for root in roots:
        root_dir = root.rstrip("/")
        if normalized == root_dir or normalized.startswith(root_dir + "/"):
            return True
    return False


def filter_redundant_provider_entries(
    entries: list[str],
    roots: list[str],
) -> list[str]:
    """Drop entries that sit inside an ignored provider root (redundant).

    A `.gitignore` entry like `.claude/agents/` has no effect of its own once
    the whole `.claude/` directory is ignored, so toggle mode removes it from
    the computed entry set. Entries outside every provider root pass through
    unchanged (order-preserving). With empty `roots` the input is returned
    unchanged.
    """
    if not roots:
        return list(entries)
    return [entry for entry in entries if not is_inside_provider_root(entry, roots)]


def _keep_reinclude_entries(root: str, keep_path: str) -> list[str]:
    """Return the gitignore patterns that re-include one `keep_path` under an
    ignored provider `root` (issue #746).

    Git cannot re-include a file whose parent directory is excluded, so a
    whole-dir exclude (`.claude/`) makes any `!`-entry a no-op. The caller
    emits the root as a CONTENT-exclude (`/.claude/*`) instead; this function
    adds the re-include chain for one kept path. Each intermediate directory on
    the way to the target is re-included and its contents re-excluded, so only
    the kept path survives — siblings stay ignored. Example:

        root=".claude/", keep_path=".claude/3-project/"
            -> ["!/.claude/3-project/"]
        root=".gemini/", keep_path=".gemini/rules/test-scope.md"
            -> ["!/.gemini/rules/", "/.gemini/rules/*",
                "!/.gemini/rules/test-scope.md"]

    Final ordering (exclude-before-negate) is NOT guaranteed here — the caller's
    managed block is sorted by ensure_gitignore_entries() into non-negated-first
    / negated-after groups, which yields git-correct last-match-wins semantics.
    """
    root_dir = root.rstrip("/")
    is_dir = keep_path.endswith("/")
    rel = keep_path[len(root_dir) + 1:].rstrip("/")
    if not rel:
        return []
    segments = rel.split("/")
    out: list[str] = []
    prefix = root_dir
    for i, seg in enumerate(segments):
        prefix = f"{prefix}/{seg}"
        is_last = i == len(segments) - 1
        if is_last:
            out.append(f"!/{prefix}/" if is_dir else f"!/{prefix}")
        else:
            # Intermediate directory: re-include it (so git recurses), then
            # re-exclude its direct contents so only the kept path survives.
            out.append(f"!/{prefix}/")
            out.append(f"/{prefix}/*")
    return out


def _group_keep_paths_by_root(keep_paths: list[str], roots: list[str]) -> dict[str, list[str]]:
    """Map each provider root to the keep paths that live inside it (issue #746).

    Keep paths outside every provider root are dropped (nothing to re-include —
    they are not ignored by the toggle in the first place). Keep paths already
    covered by an ancestor keep path are dropped first (#1349, F-04): a derived
    ``.claude/3-project/rules/`` next to a kept ``.claude/3-project/`` would
    otherwise emit a ``/.claude/3-project/*`` exclusion that re-ignores kept
    siblings.
    """
    by_root: dict[str, list[str]] = {}
    for kp in _drop_covered_keep_paths(keep_paths):
        for root in roots:
            if is_inside_provider_root(kp, [root]):
                by_root.setdefault(root, []).append(kp)
                break
    return by_root


def _drop_covered_keep_paths(paths: list[str]) -> list[str]:
    """Drop keep paths covered by an ancestor keep path (#1349, F-04).

    ``.claude/3-project/rules/`` is covered by ``.claude/3-project/`` (and by
    ``.claude/`` itself). Duplicates collapse to their first occurrence; the
    original spelling (trailing slash) of the surviving path is preserved and
    the input is never mutated.
    """
    by_norm: dict[str, str] = {}
    for path in paths:
        by_norm.setdefault(path.rstrip("/"), path)
    return [
        original
        for norm, original in by_norm.items()
        if not any(
            norm != other and norm.startswith(other + "/")
            for other in by_norm
        )
    ]


#: Project-scope agent memory (``memory: project``) lives here and is meant to
#: be committed; it is re-included automatically via ``gitignore.keep``
#: (issue #1420 13b). ``agent-memory-local/`` stays ignored.
AGENT_MEMORY_KEEP_PATH = ".claude/agent-memory/"


def project_memory_in_use(agent_meta_root: Path, config: dict) -> bool:
    """True if any active role resolves to ``memory: project`` (#1420 13b)."""
    from .roles import resolve_active_roles, resolve_memory

    return any(
        resolve_memory(role, config, agent_meta_root) == "project"
        for role in resolve_active_roles(agent_meta_root, config, require_template=True)
    )


def with_agent_memory_keep(gitignore_cfg: dict, uses_project_memory: bool) -> dict:
    """Return `gitignore_cfg` with the agent-memory keep path added if needed.

    Without project memory the config is returned unchanged (block stays
    byte-identical, AC-1420-4); otherwise a copy is returned and the input is
    never mutated. Idempotent when the user already lists the path."""
    if not uses_project_memory:
        return gitignore_cfg
    keep = list(gitignore_cfg.get("keep", []) or [])
    if AGENT_MEMORY_KEEP_PATH not in keep:
        keep.append(AGENT_MEMORY_KEEP_PATH)
    return {**gitignore_cfg, "keep": keep}


#: Managed project-rule directory re-included via ``gitignore.keep`` as soon as
#: one project rule is declared (#1349, D4). Derived from the ONE path constant
#: in rules.py (F-16) -- never a second literal.
PROJECT_RULES_KEEP_PATH = f"{PROJECT_RULES_DIR}/"


def with_project_rules_keep(gitignore_cfg: dict, has_project_rules: bool) -> dict:
    """Return `gitignore_cfg` with the project-rule keep path added if needed.

    In-memory only (#1349, D4/AC-11): returns a copy, never mutates the input
    or ``.meta-config/project.yaml``. Without a declared project rule the config
    is returned unchanged, so the managed block stays byte-identical (AC-10).
    Idempotent when the path is already kept.
    """
    if not has_project_rules:
        return gitignore_cfg
    keep = list(gitignore_cfg.get("keep", []) or [])
    if PROJECT_RULES_KEEP_PATH not in keep:
        keep.append(PROJECT_RULES_KEEP_PATH)
    return {**gitignore_cfg, "keep": keep}


def compute_base_gitignore_entries(
    providers: list[str],
    provider_config: dict,
    gitignore_cfg: dict,
    repo_containment_cfg: dict | None = None,
    *,
    tmp_paths: TmpPaths | None = None,
    project_root: Path | None = None,
) -> list[str]:
    """Compute the base entries of the agent-meta managed .gitignore block.

    Covers the local/generated/settings categories plus user `custom_entries`
    — a faithful extraction of the previously inline sync.py logic, extended
    by the `gitignore.ignore-provider-dirs` toggle (issue #557):

    - Toggle off (default): identical to the historical behavior — only the
      sub-path allowlist is emitted, and `gitignore.exceptions` entries invert
      their category default.
    - Toggle on: whole provider-root directories (`<root>/`, resolved via
      `provider_root_dirs` or the agents_dir fallback) are emitted first and
      provider-internal entries from the categories are filtered out as
      redundant. Repo-root files keep their category behavior;
      `custom_entries` are never filtered (user-explicit).

    ``repo_containment_cfg`` is the optional ``repo_containment`` config block.
    When its tmp-sink is enabled and ``tmp-sink.gitignore`` is true, the sink
    entry is appended additively (spec §5.3, default ``.tmp/``).

    The sink **path** is never interpreted here: callers that already resolved
    it pass ``tmp_paths`` (IC-16/ADR-01). The legacy keyword-less call sites
    (unit tests, historical callers) fall back to the central
    :func:`~lib.tmp_paths.resolve_tmp_paths`; ``project_root`` only feeds that
    fallback and defaults to the current working directory, which is
    sufficient because this function consumes ``TmpPaths.relative`` alone.

    Note: sync.py applies the result only when Claude is an active provider
    (the exact-managed-block path is Claude-gated) — the same guard is kept
    here so the helper mirrors the historical behavior exactly.
    """
    # Capability-driven (SR-A-12): the exact-managed-block path belongs to
    # providers that declare a dedicated context file, not to a provider name.
    dedicated = [
        p for p in providers
        if provider_config.get(p, {}).get("has_dedicated_context_file", False)
    ]
    if not dedicated:
        return []

    exceptions = gitignore_cfg.get("exceptions", [])
    ignore_provider_dirs = bool(gitignore_cfg.get("ignore-provider-dirs", False))
    roots = (
        collect_provider_roots(providers, provider_config)
        if ignore_provider_dirs
        else []
    )

    def _should_ignore(path: str, category_default: bool) -> bool:
        return not category_default if path in exceptions else category_default

    def _keep(path: str, category_default: bool) -> bool:
        if roots and is_inside_provider_root(path, roots):
            return False  # redundant: already covered by the provider-root entry
        return _should_ignore(path, category_default)

    entries: list[str] = []
    # Union of the dedicated-context providers' local entries, order-preserving.
    local_union: list[str] = []
    for _dp in dedicated:
        for _e in provider_config.get(_dp, {}).get("gitignore_entries", []):
            if _e not in local_union:
                local_union.append(_e)

    # Keep/re-include list (issue #746): project-owned paths under an ignored
    # provider root that must stay versionable. Only effective in toggle mode.
    keep_by_root = _group_keep_paths_by_root(gitignore_cfg.get("keep", []), roots)

    # Whole provider-root directories (toggle mode only; exceptions respected —
    # e.g. `exceptions: [".claude/"]` keeps Claude's dirs committed). Roots with
    # keep paths emit a content-exclude (`/.claude/*`) + re-include negations
    # instead of the whole-dir exclude (`/.claude/`), so Git honors the keeps.
    # The whole-dir exclude is root-anchored (leading `/`) just like the
    # content-exclude and negations, so a nested directory with the same name
    # (e.g. `external/vendor/.claude/`) is not matched outside the repo root.
    for root in roots:
        if not _should_ignore(root, True):
            continue
        if root in keep_by_root:
            entries.append(f"/{root.rstrip('/')}/*")
            for kp in keep_by_root[root]:
                entries.extend(_keep_reinclude_entries(root, kp))
        else:
            entries.append(f"/{root.lstrip('/')}")

    # Category "local" (default true): personal/machine-local files. Repo-root
    # files (CLAUDE.personal.md, sync.log, .mcp.json) survive toggle mode; only
    # provider-internal candidates are filtered as redundant.
    cat_local = gitignore_cfg.get("local", True)
    local_candidates = local_union or _CLAUDE_LOCAL_ENTRIES_FALLBACK
    for _p in local_candidates:
        if _keep(_p, cat_local):
            entries.append(_p)

    # Category "generated" (default false): generated directories. Repo-root
    # dirs (e.g. Codex `rules_dir: rules`) are NOT provider roots and keep
    # their category behavior — the toggle must never swallow them.
    cat_gen = gitignore_cfg.get("generated", False)
    for _prov in providers:
        _pc = provider_config.get(_prov, {})
        for _dir_key in ("agents_dir", "rules_dir", "hooks_dir"):
            _d = _pc.get(_dir_key)
            if _d and _keep(_d + "/", cat_gen):
                entries.append(_d + "/")
        if _pc.get("has_commands") and _pc.get("commands_dir"):
            _c = _pc["commands_dir"]
            if _keep(_c + "/", cat_gen):
                entries.append(_c + "/")

    # Category "settings" (default false): committed settings/context files.
    # A provider's own context_file (CLAUDE.md, AGENTS.md, MAMMOUTH.md, ...)
    # is NEVER gitignored, for any provider, regardless of the `settings`
    # toggle -- the framework's single-source-of-truth premise depends on
    # it always being tracked in git. Only settings_file follows the
    # category toggle.
    #
    # Issue #682 §4 bugfix: the exemption used to compare each provider's
    # context_file against a hardcoded/resolved "CLAUDE.md" value and only
    # protect a match, so every non-Claude provider's context file (e.g.
    # Gemini's AGENTS.md) was still gitignorable under `settings: true`.
    # That defeated the intended "context file never ignorable" protection
    # for everyone but Claude projects. Removing the comparison protects
    # every active provider's own context_file equally.
    cat_set = gitignore_cfg.get("settings", False)
    for _prov in providers:
        _pc = provider_config.get(_prov, {})
        _sf = _pc.get("settings_file")
        if _sf and _keep(_sf, cat_set):
            entries.append(_sf)

    custom_entries = gitignore_cfg.get("custom_entries", [])
    if custom_entries:
        entries.extend(custom_entries)

    # Unconditional (#1073): pure snapshot, no CI contract, independent of any
    # category toggle or custom_entries.
    for _entry in FRAMEWORK_GENERATED_ENTRIES:
        if _entry not in entries:
            entries.append(_entry)
    # Unconditional (#832): the machine-local config overlay is never shared.
    for _entry in FRAMEWORK_LOCAL_ENTRIES:
        if _entry not in entries:
            entries.append(_entry)

    if _tmp_sink_gitignore_enabled(repo_containment_cfg):
        if tmp_paths is None:
            tmp_paths = resolve_tmp_paths(
                Path(project_root) if project_root is not None else Path.cwd(),
                {"repo_containment": repo_containment_cfg}
                if isinstance(repo_containment_cfg, dict)
                else None,
            )
        sink_entry = _tmp_sink_gitignore_entry(tmp_paths)
        if sink_entry and sink_entry not in entries:
            entries.append(sink_entry)

    return entries


def _tmp_sink_gitignore_enabled(repo_containment_cfg: dict | None) -> bool:
    """Read the ``tmp-sink.gitignore`` toggle (default ON, IC-15 Nr. 26).

    ``TmpPaths`` intentionally carries no gitignore flag (IC-01/IC-02 field
    list), so the on/off switch stays with the gitignore consumer. This reads
    only the boolean, never the path: the path itself comes from ``TmpPaths``
    via the central resolver (ADR-01/IC-16).
    """
    if not isinstance(repo_containment_cfg, dict):
        return True
    sink = repo_containment_cfg.get("tmp-sink")
    if not isinstance(sink, dict):
        return True
    value = sink.get("gitignore", True)
    return value if isinstance(value, bool) else True


def _tmp_sink_gitignore_entry(paths: TmpPaths) -> str | None:
    """Return the tmp-sink managed-block entry, or None when not applicable.

    Additive on top of the dedicated-context managed block, derived from the
    resolver's ``paths.relative`` (IC-16). A disabled sink yields no entry.
    """
    if not paths.enabled:
        return None
    return _ensure_trailing_slash(paths.relative)


def _collect_skill_gitignore_entries(config: dict, ext_config: dict, provider_config: dict) -> list[str]:
    """Return .gitignore paths for skills with gitignore: true in project config.

    Only generates entries for skills that are approved + enabled (two-gate).
    Generates one entry per active provider so that skill files in all provider
    directories are properly gitignored when requested.
    """
    entries: list[str] = []
    project_skills = config.get("external-skills", {})
    # Reuses resolve_providers() (issue #631) instead of duplicating its
    # ai-providers/ai-provider/["Claude"]-fallback logic here — filter_deactivated=False
    # matches this function's prior behavior (it never filtered deactivated providers).
    providers = resolve_providers(config, provider_config, filter_deactivated=False)

    for skill_name, skill_project_cfg in project_skills.items():
        if not skill_project_cfg.get("gitignore", False):
            continue
        skill_meta = ext_config.get("skills", {}).get(skill_name, {})
        if not skill_meta.get("approved", False):
            continue
        if not skill_project_cfg.get("enabled", False):
            continue
        for provider in providers:
            pc = provider_config.get(provider, {})
            skills_dir = pc.get("skills_dir")
            if skills_dir:
                entries.append(f"{skills_dir}/{skill_name}/")
    return entries


def _managed_block_intervals(gitignore_text: str) -> list[tuple[int, int]]:
    """Return the balanced (BEGIN, END) line intervals of the managed block.

    Only properly terminated blocks count. An unterminated BEGIN (a broken or
    hand-truncated block) is discarded instead of leaving the rest of the file
    "inside" — otherwise a single missing END marker would suppress every
    following shadowing warning.
    """
    intervals: list[tuple[int, int]] = []
    pending: list[int] = []
    for index, line in enumerate(gitignore_text.splitlines(), start=1):
        stripped = line.strip()
        if stripped == GITIGNORE_BLOCK_BEGIN:
            pending.append(index)
        elif stripped == GITIGNORE_BLOCK_END and pending:
            intervals.append((pending.pop(), index))
    return intervals


def _line_in_managed_block(gitignore_text: str, lineno: int) -> bool:
    """Return True when the 1-based ``lineno`` lies inside the managed block (#1072).

    A rule between the BEGIN and END markers was written by the syncer itself;
    a match on it is expected behavior, not silent shadowing. The marker lines
    themselves are not rules and report False. Only balanced blocks count, so an
    unterminated BEGIN leaves the rest of the file outside.
    """
    if lineno < 1:
        return False
    return any(begin < lineno < end for begin, end in _managed_block_intervals(gitignore_text))


def detect_shadowed_provider_roots(
    project_root: Path,
    providers: list[str],
    provider_config: dict,
    ignore_provider_dirs: bool,
) -> list[str]:
    """Return one warning per provider whose ENTIRE generated output is
    swallowed by a pre-existing .gitignore rule outside the managed block
    (issue #713, refined by #1072).

    Only meaningful when ``ignore-provider-dirs`` is False (the default):
    in that mode the managed block never adds a whole-``agents_dir`` entry
    on its own, so any ``git check-ignore`` match on a probe path under
    ``agents_dir`` can only come from an unrelated, pre-existing rule outside
    the managed block -- exactly the silent-shadowing scenario reported
    (`git ls-files` shows nothing, no warning anywhere). Rules inside the
    managed block were written by the syncer itself and never warn; when the
    toggle is True the managed block DOES add that whole-root entry itself,
    so a match there is expected and not reported.
    """
    warnings: list[str] = []
    if ignore_provider_dirs or not (project_root / ".git").is_dir():
        return warnings
    # Read the managed-marked file once for the whole provider loop instead of
    # re-reading and re-splitting it per provider. On an unreadable/invalid
    # file fall back to the empty text: every rule then counts as outside the
    # block, which keeps the warning (the safe direction) instead of crashing.
    gitignore_text = ""
    gitignore_path = project_root / ".gitignore"
    if gitignore_path.is_file():
        try:
            gitignore_text = gitignore_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            gitignore_text = ""
    for provider in providers:
        agents_dir = provider_config.get(provider, {}).get("agents_dir")
        if not agents_dir:
            continue
        probe = f"{agents_dir}/__agent_meta_shadow_probe__.md"
        result = run_git_check_ignore(probe, str(project_root), "-v")
        if result is None:
            continue
        if result.returncode != 0 or not result.stdout.strip():
            continue  # not ignored at all -- fine
        # `git check-ignore -v` output: "<source>:<line>:<pattern>\t<path>"
        source_rule = result.stdout.strip().split("\t", 1)[0]
        src, ln, _pat = (source_rule.split(":", 2) + ["", ""])[:3]
        if src == ".gitignore" and ln.isdigit():
            if _line_in_managed_block(gitignore_text, int(ln)):
                continue  # rule written by the syncer itself -- not shadowing
        warnings.append(
            f"gitignore-shadowing: provider '{provider}' output under "
            f"'{agents_dir}/' is silently ignored by a pre-existing rule "
            f"({source_rule}) that predates the agent-meta managed block -- "
            "every generated file is untracked with no warning (`git ls-files` "
            "shows nothing). Narrow that rule, or add an exception via "
            "gitignore.exceptions in .meta-config/project.yaml. "
            "For self-hosting repos set gitignore: {ignore-provider-dirs: true} "
            "to silence this warning."
        )
    return warnings


def detect_invisible_keep_paths(
    project_root: Path,
    gitignore_cfg: dict,
) -> list[str]:
    """Return one warning per `gitignore.keep` path still ignored by git (#746).

    User-facing safety net for the ordering-bug class: a keep path is only
    useful if git actually re-includes it. For each configured keep path we
    probe a representative path (the file itself, or a probe file inside a kept
    directory) with `git check-ignore`; a positive match (exit 0) means the
    re-include negation did not take effect — e.g. because a legacy whole-dir
    rule still shadows it, or the exclude/negate ordering is wrong.
    """
    warnings: list[str] = []
    keep_paths = gitignore_cfg.get("keep", [])
    if not keep_paths or not (project_root / ".git").is_dir():
        return warnings
    for kp in keep_paths:
        probe = f"{kp.rstrip('/')}/__agent_meta_keep_probe__.md" if kp.endswith("/") else kp
        result = run_git_check_ignore(probe, str(project_root), "-v")
        if result is None or result.returncode != 0 or not result.stdout.strip():
            continue  # not ignored -> the keep path is honored
        source_rule = result.stdout.strip().split("\t", 1)[0]
        warnings.append(
            f"gitignore-keep: project-owned keep path '{kp}' is still ignored "
            f"by rule ({source_rule}) — the re-include negation is not taking "
            "effect. Check for a legacy whole-dir rule shadowing it (e.g. a "
            f"plain '{kp.split('/', 1)[0]}/' entry outside the agent-meta "
            "managed block) and remove it, or re-run sync.py to rewrite the "
            "managed block in the correct exclude-before-negate order."
        )
    return warnings
