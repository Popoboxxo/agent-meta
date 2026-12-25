"""Provider isolation: prevent AI providers from reading each other's directories.

Provider isolation is ON by default: whenever more than one provider is active
(e.g. Claude + Gemini + Opencode), sync.py generates hard-block configurations
so each provider cannot read or write files managed by other providers.
``provider-isolation: disabled`` in project.yaml is the explicit opt-out.

Mechanisms per provider:
  Claude   — permissions.deny in .claude/settings.json (Tool(glob) entries)
  Opencode — permission.read + permission.edit in opencode.json (glob patterns,
             last-match-wins) or permissions[] triples on the v2 surface; generated
             agents repeat the deny rules inside their own frontmatter because
             agent rules are appended after global rules (last match wins)
  Gemini   — TOML policy file .gemini/policies/provider-isolation.toml (regex on tool arguments)
  Continue — soft rule .continue/rules/provider-isolation.md (no native hard block available)

Analysis exceptions (``provider-isolation-exceptions``, role -> foreign dirs)
downgrade a matching foreign dir to READ-ONLY: the declared expert role may
read a foreign provider configuration, writing stays denied. The permission
surfaces are provider-wide, so the exception is enforced provider-wide (the
role map only declares the owning expert intent). Private provider paths
(``isolation-private-paths`` plus the registry's declared secrets files) keep
the FULL read+write deny even below an exempt parent dir: agent memory is
owner-only state, never an analysis subject.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import providers
from .consistency.orchestrator_strict import _resolve_effective_strict
from .io import read_json_lenient, safe_path, write_atomic, write_checked
from .log import SyncLog
from .providers import load_provider_capabilities

# Companion state files — store agent-meta tracking data outside tool JSON schemas.
# Both Claude Code and Opencode use strict schema validation (Zod .strict() /
# JSON Schema) and reject unknown root keys, making the entire config file invalid.
# Tracking data is therefore stored in separate companion files that are not
# subject to those schemas.
_CLAUDE_STATE_FILE = ".claude/agent-meta-state.json"
_OPENCODE_STATE_FILE = ".opencode/agent-meta-state.json"
#: The one tier on which Spec A writes the v1 permission map (IC-7). Compared
#: in several branches, so it lives in a single constant (ID 147).
_TIER_PERMISSION = "permission"

# Namespaced managed state (IC-09): the shared Opencode state file carries one
# record per writer, updated with read-modify-write so no writer clobbers the
# other. ``isolation-deny`` is the pre-existing namespace (list[str]);
# ``runtime-gate-deny`` is the A2 namespace (dict[str, dict]) and
# ``default-agent`` the entry-point namespace (dict).
_STATE_ISOLATION_KEY = "isolation-deny"
# Analysis exceptions (role-declared foreign dirs that stay readable): the v1
# map records the globs it allowed in ``permission.read`` here, so a rollback can
# tell them apart from a user allow. On the v2 list form the managed triples live
# in ``isolation-v2`` (same shape as the runtime-gate namespace).
_STATE_ISOLATION_READ_ALLOW_KEY = "isolation-read-allow"
_STATE_ISOLATION_V2_KEY = "isolation-v2"
# Claude managed-allow namespace (issue #1695): exact Bash entries auto-approving
# only the narrow managed-block regeneration command. Separate from the deny
# namespace (``isolation-deny``) so the two lists roll back independently.
_STATE_CLAUDE_ALLOW_KEY = "claude-allow"
_STATE_RUNTIME_GATE_KEY = "runtime-gate-deny"
# Entry-point namespace (#1006/IC-5): value ``{"value": <role>,
# "prior": <str | None>}`` where ``value`` is the ``default_agent`` the merge
# wrote and ``prior`` the user's previous value (``None`` = key was absent).
_STATE_DEFAULT_AGENT_KEY = "default-agent"
# Managed-merge namespaces for the opencode v2 surface (#1007/AC-B16), all
# dict-valued. Declared here because ``isolation`` owns the state file: every
# writer/reader (``opencode_v2_config``) imports these constants instead of
# repeating the literals, which keeps one source of truth per namespace.
_STATE_V2_KEYS = "opencode-v2-keys"
_STATE_V2_PERMISSIONS = "opencode-v2-permissions"
_STATE_V2_CLI = "opencode-v2-cli"
_STATE_V2_MCP = "opencode-v2-mcp"

# Provenance marker: recognizes the companion file as agent-meta's own product
# (the injection-drift scanner's is_managed_artifact predicate checks for the
# canonical sentinel). Free-form key read by no code — every reader looks up its
# own namespace — so it cannot collide with the managed namespaces. It is also
# the only key allowed to remain when the rollback helper prunes an emptied
# state file (#1020).
_STATE_PROVENANCE_KEY = "_agent-meta"
_STATE_PROVENANCE_VALUE = "agent-meta managed — do not edit manually"

# The document the managed runtime gate lives in (v1 ``permission`` map, v2
# ``permissions[]`` list, ``default_agent``). A provider OWNS the gate surface
# iff its resolved data declares exactly this file as ``settings_file`` or
# ``mcp-config.committed-file`` — never a provider-name literal (#1020).
_GATE_SETTINGS_FILE = "opencode.json"

# The dict-valued namespaces: ``_read_state`` returns ``{}`` (never ``[]``) for
# these, so an absent/mis-typed record degrades to an empty mapping the callers
# can use directly. Every other namespace is list-valued.
_STATE_DICT_KEYS = frozenset((
    _STATE_RUNTIME_GATE_KEY,
    _STATE_DEFAULT_AGENT_KEY,
    _STATE_ISOLATION_V2_KEY,
    _STATE_V2_KEYS,
    _STATE_V2_PERMISSIONS,
    _STATE_V2_CLI,
    _STATE_V2_MCP,
))

# Glob decision words of the v1 permission map (last match wins). Named so the
# isolation writer never compares against an inline literal.
_ALLOW = "allow"

# A2 root-deny (IC-09): the managed glob and decision written INSIDE each
# permission family mapping. The glob is disjoint from every ``_dir_to_glob``
# key the isolation writer manages (``**/file`` / ``dir/**``), so the two
# writers never collide on a JSON key.
_RUNTIME_GATE_GLOB = "**"
_RUNTIME_GATE_DECISION = "deny"
_RUNTIME_GATE_FAMILIES = ("edit", "bash")

# Entry-point key inside opencode.json (#1006/IC-6): written by the managed
# merge only for an explicit AND generated primary role, tracked in the
# ``default-agent`` state namespace so a rollback can remove/restore it.
_DEFAULT_AGENT_JSON_KEY = "default_agent"

_GEMINI_POLICIES_DIR = ".gemini/policies"
_GEMINI_ISOLATION_FILE = ".gemini/policies/provider-isolation.toml"
_CONTINUE_ISOLATION_FILE = ".continue/rules/provider-isolation.md"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def _provider_reads_dir(
    provider: str,
    provider_pc: dict,
    capabilities: dict,
    directory: str,
) -> bool:
    """Whether *provider* actively reads *directory* as its own context file.

    Provider-agnostic (IC-15 Nr. 16 / F-17): a foreign isolation-dir that is
    the target provider's declared ``context_file`` must not be denied when the
    ``agents_md_visible_to_subagents`` capability marks the provider as an
    active reader of that shared core (e.g. an ``AGENTS.md`` reader in a
    multi-provider project). Keyed on declared data only — never a provider-name
    literal.
    """
    context_file = provider_pc.get("context_file")
    if not (isinstance(context_file, str) and context_file == directory):
        return False
    caps = capabilities.get(provider) if isinstance(capabilities, dict) else None
    return isinstance(caps, dict) and caps.get("agents_md_visible_to_subagents") is True


def isolation_exceptions(config: dict | None) -> dict[str, list[str]]:
    """Role -> foreign dirs from project.yaml ``provider-isolation-exceptions``.

    An exception keeps the dir READABLE for the named expert role (analysis),
    while writes stay denied; private provider paths keep the full deny. Never
    raises: a missing key, a non-mapping block, a non-list role value and
    non-string/empty entries are skipped, so a config typo degrades to "no
    exception" instead of aborting the sync.
    """
    if not isinstance(config, dict):
        return {}
    raw = config.get("provider-isolation-exceptions")
    if not isinstance(raw, dict):
        return {}
    result: dict[str, list[str]] = {}
    for role, dirs in raw.items():
        if not isinstance(role, str) or not role or not isinstance(dirs, list):
            continue
        cleaned = [d.strip() for d in dirs if isinstance(d, str) and d.strip()]
        if cleaned:
            result[role] = cleaned
    return result


def _known_isolation_dirs(provider_config: dict) -> set[str]:
    """Normalized isolation-dirs of EVERY registry entry (active or not)."""
    known: set[str] = set()
    if not isinstance(provider_config, dict):
        return known
    for entry in provider_config.values():
        if not isinstance(entry, dict):
            continue
        for d in entry.get("isolation-dirs", []) or []:
            if isinstance(d, str) and d.strip():
                known.add(d.strip().rstrip("/"))
    return known


def _resolve_exception_dirs(
    exceptions: dict[str, list[str]] | None,
    provider_config: dict,
    log: SyncLog | None = None,
) -> set[str]:
    """Validated, normalized exception dirs (union over all roles).

    The registry is the authority: an exception that names no isolation-dir of
    ANY provider entry is a typo and is ignored with a warning. Matching is by
    normalized path (``rstrip("/")``), never by provider name. An unknown dir is
    warned about once, not once per role that names it.
    """
    known = _known_isolation_dirs(provider_config)
    resolved: set[str] = set()
    if not isinstance(exceptions, dict):
        return resolved
    warned: set[str] = set()
    for role, dirs in exceptions.items():
        if not isinstance(dirs, list):
            continue
        for d in dirs:
            if not isinstance(d, str) or not d.strip():
                continue
            normalized = d.strip().rstrip("/")
            if normalized in known:
                resolved.add(normalized)
            elif normalized not in warned:
                warned.add(normalized)
                if log is not None:
                    log.warning(
                        f"provider-isolation: exception dir '{d}' of role '{role}' "
                        "is not an isolation-dir of any provider -- ignored"
                    )
    return resolved


def _is_under(path: str, directory: str) -> bool:
    """True iff *path* equals *directory* or lies strictly below it."""
    return path == directory or path.startswith(directory + "/")


def _declared_private_paths(provider_entry: dict) -> list[str]:
    """Owner-only paths of ONE provider entry, deduped by normalized path.

    Data-driven union of the explicit ``isolation-private-paths`` with the two
    registry keys that declare a file secret-bearing by contract:
    ``settings_local_file`` (local settings) and ``mcp-config.secrets-file``
    (MCP credentials). A provider that declares neither contributes nothing;
    never a provider-name branch.
    """
    entry = provider_entry if isinstance(provider_entry, dict) else {}
    declared: list = list(entry.get("isolation-private-paths", []) or [])
    local = entry.get("settings_local_file")
    if isinstance(local, str) and local.strip():
        declared.append(local)
    mcp_config = entry.get("mcp-config")
    if isinstance(mcp_config, dict):
        secrets = mcp_config.get("secrets-file")
        if isinstance(secrets, str) and secrets.strip():
            declared.append(secrets)
    cleaned: list[str] = []
    seen: set[str] = set()
    for path in declared:
        if not isinstance(path, str) or not path.strip():
            continue
        normalized = path.strip().rstrip("/")
        if normalized in seen:
            continue
        seen.add(normalized)
        cleaned.append(path.strip())
    return cleaned


def _split_isolation_dirs(
    provider: str,
    providers: list[str],
    provider_config: dict,
    capabilities: dict,
    exception_dirs: set[str],
) -> tuple[list[str], list[str], list[str], dict[str, str]]:
    """Partition foreign isolation paths of *provider* into hard/analysis/private.

    Single source of the hard/analysis/private split for every consumer: the
    global isolation writers (``sync_provider_isolation``) and the agent-level
    append in ``provider_transform`` both call this helper. Returns
    ``(hard_dirs, analysis_dirs, private_paths, dir_owner)``; all four are empty
    when the provider has no foreign dirs.
    """
    provider_pc = provider_config.get(provider, {})
    # foreign_dirs = isolation-dirs of all OTHER active providers.
    # dir_owner tracks which provider each dir belongs to (used for
    # human-readable deny messages instead of guessing from the path).
    foreign_dirs: list[str] = []
    dir_owner: dict[str, str] = {}
    for other in providers:
        if other == provider:
            continue
        other_pc = provider_config.get(other, {})
        for d in other_pc.get("isolation-dirs", []):
            if d in foreign_dirs:
                continue
            if _provider_reads_dir(provider, provider_pc, capabilities, d):
                continue
            foreign_dirs.append(d)
            dir_owner[d] = other

    if not foreign_dirs:
        return [], [], [], {}

    hard_dirs: list[str] = []
    analysis_dirs: list[str] = []
    for d in foreign_dirs:
        if d.rstrip("/") in exception_dirs:
            analysis_dirs.append(d)
        else:
            hard_dirs.append(d)

    # Private provider paths: only relevant BELOW an analysis exception
    # (below a hard dir the full deny already covers them). Collected from
    # every OTHER active provider, deduped, owner tracked like dir_owner.
    # The set is the explicit isolation-private-paths UNION the paths the
    # registry declares secret-bearing (settings_local_file,
    # mcp-config.secrets-file) -- data-driven, see
    # _declared_private_paths.
    private_paths: list[str] = []
    seen_private: set[str] = set()
    hard_norm = [d.rstrip("/") for d in hard_dirs]
    analysis_norm = [d.rstrip("/") for d in analysis_dirs]
    for other in providers:
        if other == provider:
            continue
        other_pc = provider_config.get(other, {})
        for p in _declared_private_paths(other_pc):
            normalized = p.rstrip("/")
            if any(_is_under(normalized, h) for h in hard_norm):
                continue
            if not any(_is_under(normalized, a) for a in analysis_norm):
                continue
            if normalized in seen_private:
                continue
            seen_private.add(normalized)
            private_paths.append(p)
            dir_owner.setdefault(p, other)

    return hard_dirs, analysis_dirs, private_paths, dir_owner


def resolve_provider_isolation_paths(
    provider: str,
    provider_config: dict,
    config: dict | None,
    *,
    agent_meta_root: Path | None = None,
    capabilities: dict | None = None,
    exceptions: dict[str, list[str]] | None = None,
    log: SyncLog | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Resolve the isolation path split for *provider* from project config.

    Agent-side counterpart of :func:`sync_provider_isolation`: the transform
    cannot see the stage's ``providers`` list or its pre-resolved exception
    set, so it resolves them here through the SAME helpers
    (``resolve_providers``, ``isolation_exceptions``,
    ``_resolve_exception_dirs`` and ``_split_isolation_dirs``). Returns
    ``(hard_dirs, analysis_dirs, private_paths)``; empty when isolation is
    disabled, fewer than two providers are active, the provider is not active,
    the provider does not declare the ``opencode-permissions`` isolation
    mechanism, or the registry/config cannot be resolved (fail-safe: no deny
    appended).
    """
    if not isinstance(config, dict) or config.get("provider-isolation") == "disabled":
        return [], [], []
    try:
        active = providers.resolve_providers(config, provider_config)
    except (TypeError, ValueError, KeyError, AttributeError):
        return [], [], []
    if provider not in active or len(active) < 2:
        return [], [], []
    if not isinstance(provider_config, dict):
        return [], [], []
    if _provider_entry_of(provider_config, provider).get("isolation-mechanism") != (
        _OPENCODE_ISOLATION_MECHANISM
    ):
        return [], [], []

    caps = capabilities
    if not isinstance(caps, dict):
        caps = {}
        if agent_meta_root is not None:
            try:
                caps = load_provider_capabilities(agent_meta_root) or {}
            except Exception:  # noqa: BLE001 - unreadable registry degrades
                caps = {}
    exception_dirs = _resolve_exception_dirs(
        exceptions if exceptions is not None else isolation_exceptions(config),
        provider_config,
        log,
    )
    hard_dirs, analysis_dirs, private_paths, _owner = _split_isolation_dirs(
        provider, active, provider_config, caps, exception_dirs,
    )
    return hard_dirs, analysis_dirs, private_paths


def sync_provider_isolation(
    project_root: Path,
    providers: list[str],
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    agent_meta_root: Path | None = None,
    *,
    exceptions: dict[str, list[str]] | None = None,
) -> None:
    """Generate provider isolation blocks for all active providers.

    Does nothing when fewer than 2 providers are active (no cross-provider
    isolation needed).

    A foreign isolation-dir that the target provider reads as its own context
    file (capability ``agents_md_visible_to_subagents`` true) is skipped, so a
    shared core such as ``AGENTS.md`` is never denied to an active reader
    (IC-15 Nr. 16). ``agent_meta_root`` locates the capability registry; when it
    is omitted no capability data is available and every foreign dir is kept
    (fail-safe, byte-compatible with the previous behaviour).

    ``exceptions`` (role -> dirs, see ``isolation_exceptions``) downgrades a
    matching foreign dir from the full read+write deny to READ-ONLY: an expert
    role may analyse a foreign provider configuration without being able to
    change it. Private provider paths (``isolation-private-paths``: agent
    memory, local settings) stay fully denied even below an exempt dir.
    """
    if len(providers) < 2:
        log.skip("provider-isolation", f"only {len(providers)} provider active — skipping")
        return

    capabilities: dict = {}
    if agent_meta_root is not None:
        try:
            capabilities = load_provider_capabilities(agent_meta_root) or {}
        except Exception:
            capabilities = {}

    exception_dirs = _resolve_exception_dirs(exceptions, provider_config, log)

    log.note("provider-isolation", f"generating isolation for: {', '.join(providers)}")

    for provider in providers:
        hard_dirs, analysis_dirs, private_paths, dir_owner = _split_isolation_dirs(
            provider, providers, provider_config, capabilities, exception_dirs,
        )
        if not hard_dirs and not analysis_dirs:
            log.skip(f"provider-isolation/{provider}", "no foreign dirs found")
            continue

        # Which mechanism (if any) generates isolation for `provider` is a
        # capability flag from config/ai-providers.yaml::isolation-mechanism,
        # not a literal `if provider == "Name"` branch (issue #627) — a
        # provider without the key (e.g. Copilot, Mammouth) simply has no
        # isolation mechanism implemented yet.
        provider_entry = (
            provider_config.get(provider) if isinstance(provider_config, dict) else None
        )
        provider_entry = provider_entry if isinstance(provider_entry, dict) else {}
        mechanism = provider_entry.get("isolation-mechanism")
        handler = _ISOLATION_MECHANISM_HANDLERS.get(mechanism)
        if mechanism is not None and handler is None:
            # A declared-but-unknown key is a config typo, not "no mechanism".
            log.error(
                f"provider-isolation/{provider}",
                f"unknown isolation-mechanism '{mechanism}' — valid keys: "
                f"{', '.join(sorted(_ISOLATION_MECHANISM_HANDLERS))}",
            )
            raise SystemExit(1)
        if handler:
            handler(
                project_root, hard_dirs, analysis_dirs, private_paths,
                dir_owner, provider_config, log, dry_run, provider,
            )
        else:
            log.skip(f"provider-isolation/{provider}", "no isolation mechanism defined for this provider")


# ---------------------------------------------------------------------------
# JSON helpers (shared by Claude and Opencode)
# ---------------------------------------------------------------------------

def _read_json_safe(path: Path, log: SyncLog | None = None) -> dict | None:
    """Read a JSON file, tolerating JSONC-style // line comments.

    Returns None if the file does not exist.
    Returns None (with a warning) if the file exists but cannot be parsed —
    callers must skip their update to avoid silent data loss.
    """
    if not path.exists():
        return None
    parsed = read_json_lenient(path)
    if parsed is None and log:
        log.warning(f"{path.name}: could not parse JSON — skipping isolation update to avoid data loss")
    return parsed


def _load_state_data(state_path: Path) -> dict:
    """Load the namespaced managed-state record; an absent or unparseable file
    yields ``{}`` (optional-file semantics — it is agent-meta's own tracker)."""
    if not state_path.exists():
        return {}
    data = read_json_lenient(state_path)
    return data if isinstance(data, dict) else {}


def _read_state(state_path: Path, key: str = _STATE_ISOLATION_KEY):
    """Read ONE namespaced managed record from the shared state file.

    Returns the namespace's empty value when the file or the namespace is
    missing/unparseable: a dict for the dict-valued namespaces
    (``_STATE_DICT_KEYS``: ``runtime-gate-deny``, ``default-agent`` and the four
    ``opencode-v2-*`` namespaces), a list otherwise.
    """
    value = _load_state_data(state_path).get(key)
    if key in _STATE_DICT_KEYS:
        return value if isinstance(value, dict) else {}
    return value if isinstance(value, list) else []


def _write_state(state_path: Path, value, dry_run: bool,
                 key: str = _STATE_ISOLATION_KEY) -> None:
    """Read-modify-write the shared state file, replacing ONLY ``key``.

    Every sibling namespace is preserved verbatim, so the isolation writer and
    the runtime-gate writer never clobber each other (IC-09). An empty value
    removes the namespace again (rollback). ``dry_run`` never writes.
    """
    if dry_run:
        return
    data = _load_state_data(state_path)
    if value:
        data[key] = value
    else:
        data.pop(key, None)
    # Provenance marker: recognize this companion file as agent-meta's own
    # product (the injection-drift scanner's is_managed_artifact predicate
    # checks file content for the canonical sentinel "agent-meta managed —
    # do not edit manually"). Free-form key read by no
    # code — the state readers only look up their own namespace keys — so it
    # cannot collide with isolation-deny / runtime-gate-deny. Without it,
    # `.claude/agent-meta-state.json` / `.opencode/agent-meta-state.json` were
    # misread as foreign artifacts on the first post-sync scan (issue #802).
    data.setdefault(_STATE_PROVENANCE_KEY, _STATE_PROVENANCE_VALUE)
    write_atomic(
        state_path,
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
    )


def _prune_state_file_if_empty(state_path: Path, dry_run: bool = False) -> bool:
    """Delete the companion state file when it carries no managed record left.

    #1020: after a rollback only the provenance marker may remain — an empty
    tracker would otherwise keep the provider directory alive and keep the file
    in the repository. Conservative by construction: the file is deleted ONLY
    when the provenance marker identifies it as agent-meta's product **and** no
    namespace (isolation-deny, isolation-read-allow, isolation-v2,
    claude-allow, runtime-gate-deny, default-agent, opencode-v2-*) is left.
    An unparseable/foreign file has no marker and is never touched.
    """
    data = _load_state_data(state_path)
    if data.get(_STATE_PROVENANCE_KEY) != _STATE_PROVENANCE_VALUE:
        return False
    if any(key != _STATE_PROVENANCE_KEY for key in data):
        return False
    if dry_run or not state_path.exists():
        return False
    try:
        state_path.unlink()
    except OSError:
        return False
    return True


def _provider_entry_of(provider_config: dict, provider: str) -> dict:
    """One provider entry out of a registry or a single entry (defensive)."""
    if isinstance(provider_config, dict):
        entry = provider_config.get(provider)
        if isinstance(entry, dict):
            return entry
        return provider_config
    return {}


def owns_gate_surface(provider_config: dict, provider: str) -> bool:
    """True iff *provider*'s resolved data declares the managed gate document.

    #1020: the gate writer/rollback must never touch the shared document for a
    foreign provider, and must not key the decision on a provider name. The
    ownership marker is the resolved ``settings_file`` / ``mcp-config.
    committed-file`` value — the same data the writers already use.

    Fixtures that declare neither key (unit tests of the writer) are non-owners;
    their dispatch is driven by the runtime-gate tier alone, exactly as before.
    """
    pc = _provider_entry_of(provider_config, provider)
    mcp_config = pc.get("mcp-config")
    committed = mcp_config.get("committed-file") if isinstance(mcp_config, dict) else None
    return _GATE_SETTINGS_FILE in (
        pc.get("settings_file"), committed,
    )


def gate_state_present(project_root: Path) -> bool:
    """True iff the companion state file records a managed gate key (#1020).

    Used to decouple the ROLLBACK from the ``permission`` tier: a project whose
    tier moved away from ``permission`` still carries the recorded deny /
    entry point and needs the writer's rollback branch to run.
    """
    state_path = safe_path(Path(project_root), _OPENCODE_STATE_FILE)
    return bool(
        _read_state(state_path, _STATE_RUNTIME_GATE_KEY)
        or _read_state(state_path, _STATE_DEFAULT_AGENT_KEY)
    )


def managed_default_agent(project_root: Path) -> str | None:
    """The ``default_agent`` value this framework currently manages, or ``None``.

    Public read-only view of the ``default-agent`` state record for consumers
    that must tell a sync-managed value from a user-owned one (the topology
    consistency check). The state file name, the namespace key and the record
    shape stay private to this module.
    """
    state_path = safe_path(Path(project_root), _OPENCODE_STATE_FILE)
    record = _read_state(state_path, _STATE_DEFAULT_AGENT_KEY)
    value = record.get("value") if isinstance(record, dict) else None
    return value if isinstance(value, str) and value else None


def _dir_to_glob(directory: str) -> str:
    """Convert an isolation-dir path to a glob pattern.

    Examples:
      '.claude/'    → '.claude/**'
      'opencode.json' → '**/opencode.json'   (file, must look like a glob)
      'AGENTS.md'   → '**/AGENTS.md'

    File paths are prefixed with ``**/`` so Claude Code treats them as glob
    patterns in ``permissions.deny``. Without a glob special character,
    bare file names such as ``opencode.json`` are misinterpreted as tool
    names and rejected because they do not start with an uppercase letter.
    """
    if directory.endswith("/"):
        return directory + "**"
    return f"**/{directory}"


def _permission_mapping(value) -> dict:
    """Normalise an Opencode permission family to a glob->decision mapping.

    ``opencode.json`` historically allowed a scalar shorthand (e.g.
    ``permission.edit: "ask"``); the isolation merge path assumed a mapping and
    raised on a scalar. A dict passes through, a scalar string becomes
    ``{"**": value}`` and anything else is treated as empty (D-C4).
    """
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        return {_RUNTIME_GATE_GLOB: value}
    return {}


# ---------------------------------------------------------------------------
# Claude: permissions.deny in .claude/settings.json
# ---------------------------------------------------------------------------

#: Claude Code accepts ``Tool`` or ``Tool(specifier)`` entries in
#: ``permissions.deny``. A bare glob (e.g. ``.opencode/**``) is matched against
#: tool names and therefore matches nothing (issue #1698). MCP rules use
#: ``mcp__<server>__<tool>`` names whose server/tool parts may contain hyphens
#: and dots (e.g. ``mcp__home-assistant__HassBroadcast``,
#: ``mcp__alpha__admin.restore``), so the MCP arm allows those characters.
_CLAUDE_DENY_ENTRY_RE = re.compile(
    r"^(?:[A-Za-z_*][\w*-]*|mcp__[\w.*-]+__[\w.*-]+)(?:\(.+\))?$"
)
_CLAUDE_DENY_MECHANISM = "claude-settings-deny"
_OPENCODE_ISOLATION_MECHANISM = "opencode-permissions"
# Exact Bash commands of the sanctioned #1695 managed-block refresh. Kept
# literal and wildcard-free: each allow entry is the complete rule and can
# never match arbitrary shell commands or file edits.
_CLAUDE_SANCTIONED_REGEN_FLAG = "--regenerate-managed-blocks"
_CLAUDE_SANCTIONED_REGEN_COMMANDS = (
    f"python scripts/sync.py {_CLAUDE_SANCTIONED_REGEN_FLAG}",
    f"python3 scripts/sync.py {_CLAUDE_SANCTIONED_REGEN_FLAG}",
    f"python .agent-meta/scripts/sync.py {_CLAUDE_SANCTIONED_REGEN_FLAG}",
    f"python3 .agent-meta/scripts/sync.py {_CLAUDE_SANCTIONED_REGEN_FLAG}",
)
# Exact full-sync commands of /update-meta (issue #1735). Consumer projects use
# the .agent-meta submodule path; the self-hosted origin additionally allows
# the root scripts/sync.py full sync under explicit maintainer approval.
#
# Root reversal (ADR-0022, APPROVED 2026-12-25 via the OpenCode main-chat
# structured question, session 2026-12-24/25, approver dduchrow / Daniel
# Duchrow; Q1=B "governed root release", Q2=Claude Code Auto Mode): the root
# full sync may agent-auto-run in the origin despite the accepted
# self-modification/TOCTOU risk -- live root sync.py and its imported modules
# are editable, and an agent or injected prompt could also set
# provider-isolation: disabled, so an unreviewed full sync can run without the
# classifier or a human prompt. That risk was presented and accepted with the
# Q1=B choice; the approval is Claude-Code-only (the OpenCode permission
# topology, strict gate and opencode.json are out of scope and unchanged).
# The consumer .agent-meta/ boundary, the narrow --regenerate-managed-blocks
# path and every deny/secret-scan protection stay in place. Never add
# wildcards, shell chaining/redirects, guard/deny/secret-scan disablement,
# Edit/Read/Write on AGENTS.md, or destructive flags
# (--force, --restore, --init, ...).
_CLAUDE_SANCTIONED_SYNC_COMMANDS = tuple(
    f"{python} .agent-meta/scripts/sync.py{args}"
    for python in ("python", "python3")
    for args in ("", " --config .meta-config/project.yaml", " --only-variables")
)
# Origin/self-host root full sync (ADR-0022). These exact literals also reach
# consumer projects through the unconditional managed-allow merge, mirroring
# the pre-existing root --regenerate-managed-blocks entries above; in a
# consumer checkout the root scripts/sync.py path does not exist, so the
# entries are inert there and the functional consumer path stays .agent-meta/.
_CLAUDE_SANCTIONED_ROOT_SYNC_COMMANDS = tuple(
    f"{python} scripts/sync.py{args}"
    for python in ("python", "python3")
    for args in ("", " --config .meta-config/project.yaml", " --only-variables")
)


def validate_claude_deny_entries(entries: object) -> list[str]:
    """Return the deny entries that do not match Claude's ``Tool[(specifier)]`` grammar."""
    if not isinstance(entries, (list, tuple)):
        return []
    return [
        entry for entry in entries
        if not isinstance(entry, str) or not _CLAUDE_DENY_ENTRY_RE.match(entry)
    ]


def validate_managed_claude_deny(
    project_root: Path,
    provider: str,
    provider_config: dict,
) -> list[str]:
    """Validate the managed Claude deny entries recorded in the companion state
    and the deny list of the generated settings document.

    Provider-agnostic dispatch on the declared ``isolation-mechanism`` value:
    only providers whose settings surface uses that mechanism (and declare a
    ``settings_file``) are inspected. Every entry recorded in the companion
    state and every entry present in the actual ``permissions.deny`` list is
    checked against the ``Tool[(specifier)]`` grammar, so a drifted or missing
    state file cannot hide an invalid entry in the generated settings (#1698).
    Returns human-readable messages for every invalid entry.
    """
    entry = _provider_entry_of(provider_config, provider)
    if entry.get("isolation-mechanism") != _CLAUDE_DENY_MECHANISM:
        return []
    settings_rel = entry.get("settings_file")
    if not isinstance(settings_rel, str) or not settings_rel:
        return []
    settings_path = safe_path(Path(project_root), settings_rel)
    state_path = settings_path.parent / "agent-meta-state.json"
    managed = [e for e in _read_state(state_path) if isinstance(e, str)]
    settings_doc = _read_json_safe(settings_path)
    actual: list[str] = []
    if isinstance(settings_doc, dict):
        permissions = settings_doc.get("permissions")
        if isinstance(permissions, dict):
            deny = permissions.get("deny")
            if isinstance(deny, list):
                actual = [e for e in deny if isinstance(e, str)]
    candidates = list(dict.fromkeys(managed + actual))
    return [
        f"{provider}: invalid managed deny entry {entry!r} in {settings_rel}"
        for entry in validate_claude_deny_entries(candidates)
    ]


def claude_sanctioned_allow_entries() -> list[str]:
    """Exact Claude ``permissions.allow`` entries for sync.py (#1695, #1735, ADR-0022).

    The narrow managed-block refresh (``python``/``python3`` × ``scripts/sync.py``
    and the ``.agent-meta/scripts/sync.py`` submodule path), the plain full sync
    of consumer projects (submodule path), and -- by explicit maintainer
    approval (ADR-0022, 2026-12-25, Q1=B/Q2=Claude Code) -- the origin/self-host
    root full sync. No wildcards, no shell chaining, no destructive flags and
    no Edit/Read allow on ``AGENTS.md``.
    """
    return [
        f"Bash({command})"
        for command in (
            _CLAUDE_SANCTIONED_REGEN_COMMANDS
            + _CLAUDE_SANCTIONED_SYNC_COMMANDS
            + _CLAUDE_SANCTIONED_ROOT_SYNC_COMMANDS
        )
    ]


def _merge_claude_managed_allow(
    permissions: dict,
    state_path: Path,
    log: SyncLog,
) -> list[str] | None:
    """Merge the narrow #1695 allow entries into ``permissions.allow``.

    Previously managed entries are removed first; existing user entries keep
    their relative order and are never claimed. A desired entry that already
    exists as a user entry is therefore preserved without duplication. A
    non-list ``allow`` value is left untouched (data-loss guard) and yields
    ``None`` (no managed state update). Returns the entries to record as
    managed.
    """
    previous = [
        entry for entry in _read_state(state_path, _STATE_CLAUDE_ALLOW_KEY)
        if isinstance(entry, str)
    ]
    desired = claude_sanctioned_allow_entries()
    raw = permissions.get("allow")
    if raw is None:
        current: list = []
    elif isinstance(raw, list):
        current = raw
    else:
        log.warning(
            ".claude/settings.json: permissions.allow is not a list — "
            "leaving managed allow entries untouched"
        )
        return None
    user_entries = [
        entry for entry in current
        if not (isinstance(entry, str) and entry in previous)
    ]
    managed = [entry for entry in desired if entry not in user_entries]
    permissions["allow"] = managed + user_entries
    return managed


def _claude_isolation_deny_entries(
    hard_dirs: list[str],
    analysis_dirs: list[str],
    private_paths: list[str],
) -> list[str]:
    """Build the managed Claude ``permissions.deny`` entries for one provider.

    Hard dirs deny read + write via ``Read(<glob>)`` + ``Edit(<glob>)``; an
    analysis exception keeps read access and denies only ``Edit(<glob>)``; a
    private path adds ``Read(<glob>)`` on top of ``Edit(<glob>)``. ``Write`` is
    deliberately never emitted: Claude Code accepts the tool name but never
    matches it, and ``Edit`` already covers writes (issue #1698).
    """
    entries: list[str] = []
    for d in hard_dirs:
        glob = _dir_to_glob(d)
        entries.extend([f"Read({glob})", f"Edit({glob})"])
    for d in analysis_dirs:
        entries.append(f"Edit({_dir_to_glob(d)})")
    for p in private_paths:
        glob = _dir_to_glob(p)
        entries.extend([f"Read({glob})", f"Edit({glob})"])
    return list(dict.fromkeys(entries))


def _sync_claude_isolation(
    project_root: Path,
    hard_dirs: list[str],
    analysis_dirs: list[str],
    private_paths: list[str],
    dir_owner: dict[str, str],
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
) -> None:
    """Inject/replace provider isolation entries in .claude/settings.json.

    Tracking data (previously managed patterns) is stored in a companion file
    .claude/agent-meta-state.json to avoid polluting settings.json with unknown
    root keys — Claude Code rejects the entire file when unknown root keys are present.

    Strategy:
    - Read previously managed patterns from companion state file.
    - Read existing settings.json; skip on parse error (data-loss guard).
    - Remove old managed deny entries from permissions.deny.
    - Append new managed entries; write settings.json + state file.
    - Merge the exact narrow #1695 ``permissions.allow`` entries for the
      managed-block refresh command into ``permissions.allow`` (user entries
      preserved, tracked in the ``claude-allow`` state namespace).

    Deny forms: a hard foreign dir becomes ``Read(<glob>)`` + ``Edit(<glob>)``
    (read+write denied), an analysis-exception dir becomes ``Edit(<glob>)``
    (read stays allowed) and a private path adds ``Read(<glob>)`` on top. The
    Claude settings surface is provider-wide, so an exception cannot be scoped
    to one role here.
    """
    settings_path = safe_path(project_root, ".claude", "settings.json")
    state_path = safe_path(project_root, _CLAUDE_STATE_FILE)

    prev_managed = _read_state(state_path)
    new_managed = _claude_isolation_deny_entries(
        hard_dirs, analysis_dirs, private_paths,
    )
    invalid = validate_claude_deny_entries(new_managed)
    if invalid:
        log.error(
            ".claude/settings.json",
            f"refusing to write invalid managed deny entries: {', '.join(invalid)}",
        )
        return

    existing = _read_json_safe(settings_path, log)
    if existing is None:
        if settings_path.exists():
            return  # parse error — warning already emitted, skip to avoid data loss
        existing = {}
    elif not isinstance(existing, dict):
        return  # non-object document — not ours to rewrite (data-loss guard)

    permissions = existing.setdefault("permissions", {})
    current_deny: list[str] = permissions.get("deny", [])
    user_deny = [p for p in current_deny if p not in prev_managed]
    # The managed block LEADS the list: the mcp-deny writer (same document)
    # rebuilds its own block as "everything else, then its rules", so appending
    # here would make the two writers reorder each other on every run and
    # `--check` would never be clean. A deny list has no order semantics.
    permissions["deny"] = new_managed + user_deny
    managed_allow = _merge_claude_managed_allow(permissions, state_path, log)

    settings_content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
    rel_settings = ".claude/settings.json"

    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
    summary = (
        f"provider-isolation deny: {len(hard_dirs)} hard, "
        f"{len(analysis_dirs)} read-only, {len(private_paths)} private"
    )
    if write_checked(settings_path, settings_content, log, rel_settings, dry_run=dry_run):
        log.action("WRITE", rel_settings, summary)
    else:
        log.note_unchanged(rel_settings)
    _write_state(state_path, new_managed, dry_run)
    if managed_allow is not None:
        _write_state(state_path, managed_allow, dry_run, _STATE_CLAUDE_ALLOW_KEY)


# ---------------------------------------------------------------------------
# Opencode: permission.read + permission.edit in opencode.json
# ---------------------------------------------------------------------------

def _opencode_isolation_glob_groups(
    hard_dirs: list[str],
    analysis_dirs: list[str],
    private_paths: list[str],
) -> dict[str, list[str]]:
    """Build the glob groups shared by the global block and the agent append.

    Returns ``{"analysis": [...], "full_deny": [...], "edit": [...]}``. The
    insertion order of ``edit`` matches the global ``permission.edit`` mapping
    (analysis first, then hard + private), so the agent-level append uses the
    exact same rules.
    """
    analysis_globs = list(dict.fromkeys(_dir_to_glob(d) for d in analysis_dirs))
    full_deny_globs = list(dict.fromkeys(
        [_dir_to_glob(d) for d in hard_dirs]
        + [_dir_to_glob(p) for p in private_paths]
    ))
    edit_globs = list(dict.fromkeys(analysis_globs + full_deny_globs))
    return {
        "analysis": analysis_globs,
        "full_deny": full_deny_globs,
        "edit": edit_globs,
    }


def opencode_isolation_globs(
    provider: str,
    provider_config: dict,
    config: dict | None,
    *,
    agent_meta_root: Path | None = None,
    capabilities: dict | None = None,
    exceptions: dict[str, list[str]] | None = None,
    log: SyncLog | None = None,
) -> dict[str, list[str]]:
    """Resolve the OpenCode isolation globs for *provider* from the same source.

    Agent-side wrapper over :func:`resolve_provider_isolation_paths` and
    :func:`_opencode_isolation_glob_groups`: returns the exact glob groups the
    global ``_sync_opencode_isolation`` writer uses for this provider. Empty
    groups when the provider does not declare ``opencode-permissions`` (e.g. a
    fork without a global isolation mechanism, #1697).
    """
    if _provider_entry_of(provider_config, provider).get("isolation-mechanism") != (
        _OPENCODE_ISOLATION_MECHANISM
    ):
        return {"analysis": [], "full_deny": [], "edit": []}
    hard_dirs, analysis_dirs, private_paths = resolve_provider_isolation_paths(
        provider, provider_config, config,
        agent_meta_root=agent_meta_root,
        capabilities=capabilities,
        exceptions=exceptions,
        log=log,
    )
    return _opencode_isolation_glob_groups(hard_dirs, analysis_dirs, private_paths)


def _sync_opencode_isolation(
    project_root: Path,
    hard_dirs: list[str],
    analysis_dirs: list[str],
    private_paths: list[str],
    dir_owner: dict[str, str],
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    provider: str,
) -> None:
    """Inject/replace provider isolation entries in opencode.json.

    Tracking data is stored in .opencode/agent-meta-state.json to avoid
    polluting opencode.json with unknown root keys — Opencode uses Zod .strict()
    validation and rejects the entire config when unknown root keys are present.

    opencode uses last-match-wins glob permission rules. Two surfaces:

    * v1 (``permission.read`` / ``permission.edit`` maps): analysis-exception
      globs are ``allow`` in ``read`` BEFORE the deny globs (so a deny wins by
      last match), every foreign glob is ``deny`` in ``edit``. The read allows
      are recorded in ``isolation-read-allow``.
    * v2 (``permissions[]`` list of ``{action, resource, effect}``): hard dirs
      and private paths get ``read``+``edit`` deny triples, an analysis dir only
      an ``edit`` deny (read stays allowed). Recorded in ``isolation-v2``.

    A surface switch first rolls back the other form's recorded entries.
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    root = Path(project_root)
    # Owner resolution instead of path literals (same source as the v2 gate
    # writer): the v2 committed file when the surface declares one, else the
    # entry's own settings_file (the legacy ``opencode.json`` shape).
    committed = _v2_committed_file(provider_config)
    if committed is None:
        committed = _provider_entry_of(provider_config, provider).get("settings_file")
    if not (isinstance(committed, str) and committed):
        committed = _GATE_SETTINGS_FILE
    settings_path = safe_path(root, committed)
    try:
        state_rel = opencode_v2_config.opencode_state_path(
            root, provider_config
        ).relative_to(root)
    except ValueError:
        state_rel = Path(_OPENCODE_STATE_FILE)
    state_path = safe_path(root, state_rel)

    if opencode_v2_config.v2_active(provider_config, provider):
        # The v1 map is inert on a v2 document: take the recorded entries back
        # before the list form is written (same switch the runtime gate does).
        _rollback_opencode_isolation_deny(project_root, log, dry_run)

        wanted: list[dict] = []
        for d in hard_dirs:
            glob = _dir_to_glob(d)
            wanted.append({"action": "read", "resource": glob, "effect": _RUNTIME_GATE_DECISION})
            wanted.append({"action": "edit", "resource": glob, "effect": _RUNTIME_GATE_DECISION})
        for d in analysis_dirs:
            # Read stays allowed: only the write actions are denied.
            wanted.append(
                {"action": "edit", "resource": _dir_to_glob(d), "effect": _RUNTIME_GATE_DECISION}
            )
        for p in private_paths:
            glob = _dir_to_glob(p)
            wanted.append({"action": "read", "resource": glob, "effect": _RUNTIME_GATE_DECISION})
            wanted.append({"action": "edit", "resource": glob, "effect": _RUNTIME_GATE_DECISION})
        _merge_v2_permission_triples(
            settings_path, state_path, _STATE_ISOLATION_V2_KEY, wanted,
            log, dry_run, "provider-isolation",
        )
        return

    # v1 surface: a recorded v2 triple is ineffective here (the document has no
    # ``permissions[]``); take it back before the map merge.
    _merge_v2_permission_triples(
        settings_path, state_path, _STATE_ISOLATION_V2_KEY, [], log, dry_run,
        "provider-isolation",
    )

    prev_denied = [g for g in _read_state(state_path) if isinstance(g, str)]
    prev_allowed = [
        g for g in _read_state(state_path, _STATE_ISOLATION_READ_ALLOW_KEY)
        if isinstance(g, str)
    ]
    prev_managed = set(prev_denied) | set(prev_allowed)

    glob_groups = _opencode_isolation_glob_groups(
        hard_dirs, analysis_dirs, private_paths,
    )
    analysis_globs = glob_groups["analysis"]
    full_deny_globs = glob_groups["full_deny"]
    edit_globs = glob_groups["edit"]

    existing = _read_json_safe(settings_path, log)
    if existing is None:
        if settings_path.exists():
            return  # parse error — warning already emitted, skip to avoid data loss
        existing = {}
    elif not isinstance(existing, dict):
        return  # non-object document — not ours to rewrite (data-loss guard)

    permission = existing.setdefault("permission", {})
    # Tolerate scalar permission families (D-C4): a scalar is normalised to a
    # mapping before the managed keys are filtered/merged, so a user's
    # ``"ask"`` shorthand can never make the isolation writer raise. A2's
    # managed ``"**"`` glob is not in ``prev_managed`` and therefore survives.
    read_perms: dict[str, str] = {k: v for k, v in _permission_mapping(permission.get("read")).items()
                                   if k not in prev_managed}
    edit_perms: dict[str, str] = {k: v for k, v in _permission_mapping(permission.get("edit")).items()
                                   if k not in prev_managed}
    # Insertion order IS the evaluation order (last match wins): the analysis
    # allow must come before the deny globs, otherwise it would win over them.
    # pop() first: a pre-existing user key with the same glob would otherwise be
    # rewritten IN PLACE at its old position, so a deny sitting at position 0
    # would stay ahead of the appended allow and lose the last-match race.
    for glob in analysis_globs:
        read_perms.pop(glob, None)
        read_perms[glob] = _ALLOW
    for glob in full_deny_globs:
        read_perms.pop(glob, None)
        read_perms[glob] = _RUNTIME_GATE_DECISION
    for glob in edit_globs:
        edit_perms.pop(glob, None)
        edit_perms[glob] = _RUNTIME_GATE_DECISION
    permission["read"] = read_perms
    permission["edit"] = edit_perms

    settings_content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
    # The label follows the resolved owner document, never a provider literal
    # (ID 141).
    rel_settings = committed

    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
    summary = (
        f"provider-isolation deny: {len(edit_globs)} edit, "
        f"{len(analysis_globs)} read-only"
    )
    if write_checked(settings_path, settings_content, log, rel_settings, dry_run=dry_run):
        log.action("WRITE", rel_settings, summary)
    else:
        log.note_unchanged(rel_settings)
    _write_state(state_path, edit_globs, dry_run)
    _write_state(state_path, analysis_globs, dry_run, _STATE_ISOLATION_READ_ALLOW_KEY)


# ---------------------------------------------------------------------------
# Opencode A2: Main-Chat runtime-gate deny (permission tier)
# ---------------------------------------------------------------------------

def _opencode_runtime_gate_entries(
    config: dict,
    provider: str,
    agent_meta_root: Path,
    provider_config: dict,
) -> dict:
    """Return the Main-Chat deny entries in MAPPING form (IC-09).

    ``{'edit': {'**': 'deny'}, 'bash': {'**': 'deny'}}`` only when the
    provider's resolved gate tier is ``permission`` **and** ``orchestrator.
    strict`` is effectively active for it (three-tier precedence, shared with
    ``orchestrator_strict._resolve_effective_strict``); ``{}`` otherwise.

    ``agent_meta_root`` is handed to that resolver (M4): the D2b
    version-driven grace for the IMPLICIT strict default is part of the answer,
    so a caller of this function sees exactly what the writer writes. Before
    that it dropped the root, applied no grace and reported "wanted" while the
    writer suppressed the deny for the whole grace window.

    Provider-agnostic: the tier comes from the IC-03 resolver, never a provider
    literal and never the ``isolation-mechanism`` key (F-07).
    """
    try:
        capabilities = providers.load_provider_capabilities(agent_meta_root)
    except Exception:  # noqa: BLE001 - unreadable registry degrades to advisory
        capabilities = {}
    caps = capabilities.get(provider, {}) if isinstance(capabilities, dict) else {}

    # Accept the full provider registry (the sync dispatch path) as well as a
    # direct per-provider entry (``pc``) — both are plain dicts keyed by
    # arbitrary provider names, so detect the registry shape defensively.
    if isinstance(provider_config, dict) and isinstance(provider_config.get(provider), dict):
        pc = provider_config.get(provider, {})
    elif isinstance(provider_config, dict):
        pc = provider_config
    else:
        pc = {}

    if providers.provider_runtime_gate_tier(pc, caps) != "permission":
        return {}

    orch = config.get("orchestrator", {}) if isinstance(config, dict) else {}
    if not _resolve_effective_strict(orch, provider, agent_meta_root):
        return {}

    return {
        family: {_RUNTIME_GATE_GLOB: _RUNTIME_GATE_DECISION}
        for family in _RUNTIME_GATE_FAMILIES
    }


def opencode_runtime_gate_wanted(
    config: dict,
    provider: str,
    agent_meta_root: Path,
    provider_config: dict,
) -> bool:
    """True iff the tier-``permission`` gate is requested (IC-4).

    Exactly ``bool(_opencode_runtime_gate_entries(...))`` — one decision
    source, so the edit-lock (IC-3) and the gate writer never disagree.
    """
    return bool(
        _opencode_runtime_gate_entries(config, provider, agent_meta_root, provider_config)
    )


def _opencode_entry_point(
    provider: str,
    provider_config: dict,
    active_set,
    config: dict | None = None,
    *,
    topology=None,
) -> str | None:
    """Primary role of *provider* if explicit AND emitted AND primary, else ``None``.

    ``provider_config`` must be the resolved provider registry
    (``{provider: {...}}``), never a single provider entry — the lookup is
    keyed by ``provider`` (``providers.explicit_primary_role``).

    Explicit: ``providers.explicit_primary_role`` (IC-1 — no code default, so
    a provider without ``primary-role`` never emits an entry point). Emitted:
    ``active_set is None`` (no active-set information ⇒ fail-open) or the role
    is a member of ``active_set.roles``. With *config* the full #1090/D16
    predicate ``active_set.role_emitted_for_provider`` additionally checks the
    orchestrator mode for this provider (main-chat does not emit the role).
    ``config=None`` keeps the historical behaviour for callers without config.

    *topology* (IC-7) is the already resolved ``TopologyResolution`` for this
    provider, passed by the caller so it is resolved exactly once per run. The
    role is still EMITTED under ``subagent`` (as a subagent) — the entry point
    is what the position withholds: only ``effective == "primary"`` names a
    session default. ``topology=None`` keeps the historic behaviour for
    callers without topology information.
    """
    role = providers.explicit_primary_role(provider_config, provider)
    if role is None:
        return None
    if config is not None:
        # Function-local: keeps the module import surface unchanged (and no
        # cycle — ``active_set`` does not import ``isolation``).
        from .active_set import role_emitted_for_provider

        if not role_emitted_for_provider(role, active_set, config, provider):
            return None
    elif active_set is not None and role not in active_set.roles:
        return None
    if topology is not None and topology.effective != "primary":
        return None
    return role


def _has_valid_default_agent(existing: dict, desired: str | None, st: dict) -> bool:
    """Whether the written document will carry a usable ``default_agent``.

    D1a: the deny and the entry point are ONE invariant — no gate deny without
    a valid ``default_agent`` in the written ``opencode.json``. A non-empty
    string is valid (the user's own value included, D1c: it is respected, not
    overwritten). When the key is absent, the merge writes ``desired`` only if
    no managed state record exists; a record means the user deleted or changed
    our value, so nothing is written.
    """
    current = existing.get(_DEFAULT_AGENT_JSON_KEY)
    if isinstance(current, str) and current.strip():
        return True
    if desired is None or current is not None:
        return False
    state_value = st.get("value") if isinstance(st, dict) else None
    return not (isinstance(state_value, str) and state_value)


def _gate_invariant_warning(provider: str, desired: str | None) -> str:
    """Loud state-error text when the deny would exist without an entry point.

    D1a: a half-active gate is a programming/state error, never a silent
    condition — the gate is suspended and the user is told how to restore the
    invariant (delete our record / point the key at the entry point).
    """
    return (
        "runtime gate (permission.edit/bash deny) SUSPENDED for provider "
        f"'{provider}': default_agent is missing or was removed while the gate "
        "is wanted, so no agent would be able to act — deny and entry point are "
        "one invariant, writing the deny would lock the main chat out. Restore "
        f"default_agent to '{desired}' (or remove the "
        f"'{_STATE_DEFAULT_AGENT_KEY}' record from {_OPENCODE_STATE_FILE} "
        "so the merge writes it again)."
    )


def _merge_default_agent(
    existing: dict,
    desired: str | None,
    st: dict,
    gate_effective: bool,
    log: SyncLog,
    warn: bool = True,
) -> dict:
    """Merge the managed ``default_agent`` into *existing*; return new state.

    Mutates ``existing["default_agent"]`` in place and returns the value of the
    ``default-agent`` state namespace (``{}`` removes it). ``desired`` is the
    explicit AND generated primary role (``_opencode_entry_point``) or
    ``None``. The user's value always wins: a differing user value is never
    overwritten, only warned about — with the gate consequence appended when
    ``gate_effective`` (IC-6, AC-06…AC-09; D1c: edit/shell stay locked for the
    user's agent).

    A state record without a non-empty ``str`` ``value`` counts as "no state".
    The warning text stays provider-agnostic and names the entry point role;
    a value the user deleted (``None``) gets its own sentence instead of the
    literal ``'None'``. ``warn=False`` suppresses the warning when the caller
    already emitted the ``_gate_invariant_warning`` for the same condition.
    """
    state_value = st.get("value") if isinstance(st, dict) else None
    if not (isinstance(state_value, str) and state_value):
        st = {}
        state_value = None

    current = existing.get(_DEFAULT_AGENT_JSON_KEY)

    def _warn() -> None:
        if current is None:
            message = (
                "default_agent is missing (removed after the managed write) "
                f"but the entry point role is '{desired}'; leaving it untouched"
            )
        else:
            message = (
                f"default_agent is '{current}' but the entry point role is "
                f"'{desired}'; leaving the user value untouched"
            )
        if gate_effective:
            if current is None:
                message += (
                    " — the runtime gate is active, so no agent is "
                    f"pre-selected: set default_agent to '{desired}' or disable "
                    "strict for this provider via orchestrator.provider-overrides"
                )
            else:
                message += (
                    f" — the runtime gate is active, so edit and shell stay "
                    f"locked for '{current}': set default_agent to '{desired}' "
                    "or disable strict for this provider via "
                    "orchestrator.provider-overrides"
                )
        if warn:
            log.warning(message)

    if desired is not None and not st:
        if current is None:
            existing[_DEFAULT_AGENT_JSON_KEY] = desired
            return {"value": desired, "prior": None}
        if current == desired:
            # The user already set exactly our entry point: remember it so a
            # later rollback leaves the value alone (AC-08).
            return {"value": desired, "prior": desired}
        _warn()
        return {}

    if desired is not None:
        if current != state_value:
            # Changed or deleted by the user after the managed write: leave it.
            _warn()
            return st
        if desired != state_value:
            existing[_DEFAULT_AGENT_JSON_KEY] = desired
            return {**st, "value": desired}
        return st

    if not st:
        return {}

    # Rollback: restore only a still-managed value, then drop the namespace.
    if current == state_value:
        prior = st.get("prior")
        if isinstance(prior, str) and prior:
            existing[_DEFAULT_AGENT_JSON_KEY] = prior
        else:
            existing.pop(_DEFAULT_AGENT_JSON_KEY, None)
    return {}


def _warn_user_owned_default_agent(
    config: dict | None,
    provider: str,
    provider_config: dict,
    active_set,
    topology,
    entry: str | None,
    *,
    current,
    state_value,
    log: SyncLog,
) -> None:
    """Warn about a user-owned ``default_agent`` the resolved position cannot back.

    Two independent, warning-only conditions (the user value always wins, D1c):

    ``orchestrator-topology.default-agent-conflict``
        The value names the provider's orchestrator role while the effective
        topology is not ``primary`` (IC-7 migration).

    ``opencode.default-agent.dangling`` (#1090/D16)
        The value names a *known* role of this run that the sync does not emit
        for this provider (``orchestrator.mode: main-chat`` or an active-set
        mismatch). Known roles only, so a foreign agent name (another tool's) is
        never flagged.

    A still-managed value (``current == state_value``) is rolled back by the
    same run, so it is never reported. The stable ID of the conflict lives in
    the consistency checker (IC-5); this is the emitter-side counterpart.

    Shared by both ``default_agent`` owners — the Spec-A merge
    (``sync_runtime_gate``) and the v2 reconcile
    (``_reconcile_v2_default_agent``) — so a position cannot be reported with
    two different verdicts depending on the surface. Pure: log only.
    """
    gate_role = providers.explicit_primary_role(provider_config, provider)
    managed_current = (
        isinstance(state_value, str) and bool(state_value) and current == state_value
    )
    if (
        topology is not None
        and topology.effective != "primary"
        and isinstance(gate_role, str)
        and current == gate_role
        and not managed_current
    ):
        log.warning(
            "orchestrator-topology.default-agent-conflict: default_agent "
            f"'{current}' names the orchestrator role, but the effective "
            f"orchestrator topology for provider '{provider}' is "
            f"'{topology.effective}'. Leaving the user value untouched (no "
            "auto-delete); remove the key or set orchestrator.topology: primary."
        )

    if entry is None and active_set is not None:
        from .active_set import role_emitted_for_provider

        if (
            isinstance(current, str)
            and current != state_value
            and current in getattr(active_set, "known_roles", ())
            and not role_emitted_for_provider(current, active_set, config, provider)
        ):
            log.warning(
                f"opencode.default-agent.dangling: default_agent '{current}' "
                f"names role '{current}' which this sync does not generate "
                "(orchestrator.mode main-chat?) — remove the key or set "
                "orchestrator.mode: strict"
            )


def sync_runtime_gate(
    project_root: Path,
    config: dict,
    provider: str,
    provider_config: dict,
    agent_meta_root: Path | None,
    log: SyncLog,
    dry_run: bool,
    active_set=None,
    *,
    rollback_only: bool = False,
) -> None:
    """Merge the Main-Chat runtime-gate deny and ``default_agent`` into the
    EXISTING opencode.json.

    Uses the same managed merge path as provider isolation
    (``_read_json_safe`` / ``write_checked``) — never
    ``context._init_provider_settings_json`` (#747). The deny is exactly one
    mapping-form glob ``"**"`` inside ``permission.edit`` / ``permission.bash``
    (disjoint from isolation's ``_dir_to_glob`` keys). The prior user value at
    that key is recorded in the ``runtime-gate-deny`` state namespace, so a
    later non-strict sync removes only the managed deny and restores the prior
    value exactly (IC-09, AC-10/AC-11).

    In addition (#1006/IC-6) the explicit + generated primary role
    (``_opencode_entry_point``) is written as ``default_agent``; its prior
    value lives in the separate ``default-agent`` namespace and is
    removed/restored on rollback. A differing user value is never overwritten,
    only warned about. Both writers share the state file with read-modify-write
    per namespace. ``active_set=None`` treats the entry point as generated.
    A parse error in ``opencode.json`` returns before any write (AC-14).

    The deny is coupled to the entry point (#1006/IC-6 step 2): when the gate
    is wanted but no explicit + generated primary role exists, no deny is
    written (it would lock every agent), a warning explains why, and a managed
    deny from an earlier sync is rolled back by the regular rollback branch.

    ``provider_config`` is the resolved provider registry (``{provider: …}``),
    never a single provider entry: both the gate-tier lookup
    (``_opencode_runtime_gate_entries``) and the entry-point lookup
    (``_opencode_entry_point``) index it by ``provider``.

    ``rollback_only=True`` (#1020) ignores tier and strict mode entirely: no
    entry is computed, so the regular rollback branches run unconditionally.
    Used when the gate is no longer requested (tier change) or when the
    provider is being removed — ``config``/``agent_meta_root`` are then unused
    and may be ``None``.
    """
    settings_path = safe_path(project_root, _GATE_SETTINGS_FILE)
    state_path = safe_path(project_root, _OPENCODE_STATE_FILE)

    if rollback_only and not settings_path.exists():
        # Nothing managed can be left in the document; only stale state can
        # remain. Drop the gate namespaces instead of creating the file.
        _write_state(state_path, {}, dry_run, _STATE_RUNTIME_GATE_KEY)
        _write_state(state_path, {}, dry_run, _STATE_DEFAULT_AGENT_KEY)
        _prune_state_file_if_empty(state_path, dry_run)
        return

    existing = _read_json_safe(settings_path, log)
    if existing is None:
        if settings_path.exists():
            return  # parse error — warning already emitted, skip to avoid data loss
        existing = {}
    elif not isinstance(existing, dict):
        return  # non-object document — not ours to rewrite (data-loss guard)

    state = _read_state(state_path, _STATE_RUNTIME_GATE_KEY)
    gate_state = state.get(_RUNTIME_GATE_GLOB)
    if not isinstance(gate_state, dict):
        gate_state = {}

    entries = (
        {}
        if rollback_only
        else _opencode_runtime_gate_entries(config, provider, agent_meta_root, provider_config)
    )

    # D2b grace (M4): the version-bounded window for the IMPLICIT strict default
    # is already part of ``entries`` — the entries function receives
    # ``agent_meta_root`` and passes it to the shared resolver. No second gate
    # here: one decision, so a caller of the reader and this writer cannot
    # disagree (an explicitly configured strict is never affected, and the entry
    # point still lands — only the deny waits one minor release).

    # v2 surface (#1007/Amendment B1): Spec-A step 4 (the ``permission`` map
    # merge including its rollback branch) does NOT run here. On a v2 document
    # the tier-independent ``reconcile_surface_gate`` is the single
    # actor for ``permissions[]``; writing the v1 map next to it would produce
    # a key the v2 schema does not carry (and vice versa on rollback). Steps 1-3
    # and 5 — entry point, the coupling warning, ``default_agent`` — keep running
    # unchanged under the unchanged tier call condition (IC-7).
    #
    # The import is function-local: ``opencode_v2_config`` imports ``isolation``
    # at module level, so a top-level import here would be a cycle.
    from . import opencode_v2_config

    is_v2_surface = opencode_v2_config.v2_active(provider_config, provider)

    # Orchestrator topology (IC-7): resolved ONCE per provider/run and handed to
    # the single entry-point source. ``rollback_only`` must not re-derive it —
    # the managed value is taken back below regardless of the current position.
    topology = None
    if not rollback_only and config is not None:
        from .providers import load_provider_capabilities
        from .topology import resolve_topology, topology_explicit
        from .variables import _resolve_orch_mode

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
        capability_map: dict = {}
        if agent_meta_root is not None:
            try:
                capability_map = load_provider_capabilities(agent_meta_root) or {}
            except Exception:  # noqa: BLE001 - unreadable registry degrades
                capability_map = {}
        topology = resolve_topology(
            config,
            provider,
            provider_config=provider_config,
            capabilities=capability_map.get(provider, {})
            if isinstance(capability_map, dict) else {},
            mode=_resolve_orch_mode(
                orch_config, provider_override, validate=False
            ),
            active_set=active_set,
        )
        if not topology_explicit(config, provider) and active_set is None:
            # Unset key and no active-set information: the resolver can only
            # fall back to `subagent`, which would silently remove an entry
            # point (and suspend the gate) for callers that never had that
            # information. Keep the historic emission; AC-6 byte identity.
            topology = None

    # Entry point (#1006/IC-6): an explicit AND generated primary role. A
    # rollback must not re-derive it — the managed value is taken back below.
    entry = (
        None
        if rollback_only
        else _opencode_entry_point(
            provider, provider_config, active_set, config, topology=topology
        )
    )

    # #1090/D16: the reverse of the #1006 invariant. A USER ``default_agent``
    # naming a role this sync does not generate is only warned about — the
    # user value always wins, it is never deleted. Known roles only, so a
    # foreign agent name (another tool's) is not flagged.
    #
    # The state is read *before* the warning: a value that is still managed
    # (``current == state_value``) is rolled back by this same run, so telling
    # the user to "remove the key" would be wrong.
    da_state = _read_state(state_path, _STATE_DEFAULT_AGENT_KEY)
    state_value = da_state.get("value") if isinstance(da_state, dict) else None
    current = existing.get(_DEFAULT_AGENT_JSON_KEY)

    if not rollback_only:
        _warn_user_owned_default_agent(
            config,
            provider,
            provider_config,
            active_set,
            topology,
            entry,
            current=current,
            state_value=state_value,
            log=log,
        )

    # Still used by the coupling warning below: the role the provider declares
    # as its orchestrator (``None`` when it declares none).
    gate_role = providers.explicit_primary_role(provider_config, provider)

    # Gate-deny coupled to the entry point (#1006/IC-6 step 2): without an
    # explicit and generated primary role the deny would lock EVERY agent —
    # there would be no agent left able to edit or run a shell. In that case
    # write no deny at all; a managed deny from an earlier sync is taken back
    # by the rollback branch below (``entries`` empty), and the user is told
    # how to restore the entry point.
    if entries and entry is None:
        mode_hides = False
        topology_hides = False
        if gate_role is not None and config is not None:
            from .active_set import role_emitted_for_provider

            role_is_active = (
                active_set is None
                or gate_role in getattr(active_set, "roles", ())
            )
            role_emitted = role_is_active and role_emitted_for_provider(
                gate_role, active_set, config, provider
            )
            mode_hides = role_is_active and not role_emitted
            # R2/AC-20: the gate is wanted and the role IS emitted, but the
            # resolved position withholds the entry point. One per provider per
            # run (this writer runs once); the stable ID is deduplicated per
            # check ID in the consistency checker.
            topology_hides = (
                role_emitted
                and topology is not None
                and topology.effective != "primary"
            )
        if topology_hides:
            log.warning(
                "orchestrator-topology.gate-inactive: runtime gate "
                "(permission.edit/bash deny) NOT written for provider "
                f"'{provider}': the effective orchestrator topology is "
                f"'{topology.effective}', so no default_agent/entry point is "
                "written and the deny would lock every agent. The role is still "
                "emitted as a subagent; set orchestrator.topology: primary to "
                "activate the gate."
            )
        elif mode_hides:
            log.warning(
                "runtime gate (permission.edit/bash deny) NOT written for "
                f"provider '{provider}': orchestrator.mode 'main-chat' does not "
                f"emit the primary role '{gate_role}', so the gate would lock "
                "every agent; set orchestrator.mode: strict (or remove the "
                "provider override) to activate the gate"
            )
        else:
            log.warning(
                "runtime gate (permission.edit/bash deny) NOT written for "
                f"provider '{provider}': no explicit and generated primary-role — "
                "the gate would lock every agent; declare primary-role in "
                "config/ai-providers.yaml and keep that role in the active set"
            )
        entries = {}

    # D1a: deny and entry point are ONE invariant. Even with an explicit and
    # generated primary role the written document can end up WITHOUT a valid
    # ``default_agent`` — the user deleted the managed key (state record still
    # present) or replaced it with an unusable value. Writing the deny in that
    # state is the #1006 lockout. Treat it as a state error: suspend the gate
    # (the rollback branch below takes back a managed deny), warn loudly, and
    # never write a half-active gate.
    #
    # v2 surfaces are excluded here: their deny lives in ``permissions[]``, not
    # in this map. The same D1a invariant is enforced there by
    # ``reconcile_surface_gate`` itself, which validates the written
    # document's ``default_agent`` before it lets a triple through (M1) — so a
    # v2 gate is never half-active and this v1-only branch cannot lie about it.
    invariant_suspended = False
    if (
        entries
        and not is_v2_surface
        and not _has_valid_default_agent(existing, entry, da_state)
    ):
        log.warning(_gate_invariant_warning(provider, entry))
        entries = {}
        invariant_suspended = True

    before_default_agent = existing.get(_DEFAULT_AGENT_JSON_KEY)
    new_da_state = _merge_default_agent(
        existing, entry, da_state, bool(entries), log,
        warn=not invariant_suspended,
    )

    permission_changed = False
    deny_written = False
    deny_removed = False
    state_changed = False

    if not is_v2_surface:
        permission = existing.get("permission")
        if not isinstance(permission, dict):
            permission = {}

        for family in _RUNTIME_GATE_FAMILIES:
            mapping = _permission_mapping(permission.get(family))
            current = mapping.get(_RUNTIME_GATE_GLOB)

            if entries:
                # Strict: record the prior user value once, then claim the glob.
                if family not in gate_state:
                    gate_state[family] = current
                    state_changed = True
                if current != _RUNTIME_GATE_DECISION:
                    mapping[_RUNTIME_GATE_GLOB] = _RUNTIME_GATE_DECISION
                    permission[family] = mapping
                    permission_changed = True
                    deny_written = True
            else:
                # Non-strict rollback: only remove OUR deny, then restore the prior.
                if family in gate_state:
                    if current == _RUNTIME_GATE_DECISION:
                        prior = gate_state.get(family)
                        if prior is None:
                            mapping.pop(_RUNTIME_GATE_GLOB, None)
                        else:
                            mapping[_RUNTIME_GATE_GLOB] = prior
                        permission[family] = mapping
                        permission_changed = True
                        deny_removed = True
                    gate_state.pop(family, None)
                    state_changed = True

        if permission_changed:
            existing["permission"] = permission

        if rollback_only and permission_changed:
            # A full rollback must not leave residue (#1020): an emptied family
            # (``edit: {}``) is not a user decision and would keep the document
            # from returning to its pre-gate shape. Only containers WE emptied
            # are pruned — the untouched families keep their keys.
            for family in _RUNTIME_GATE_FAMILIES:
                if permission.get(family) == {}:
                    permission.pop(family, None)
            if not permission:
                existing.pop("permission", None)

    settings_content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
    rel_settings = _GATE_SETTINGS_FILE

    if not dry_run:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
    default_agent_changed = existing.get(_DEFAULT_AGENT_JSON_KEY) != before_default_agent
    # Compose only the parts that actually changed: a non-strict sync writes no
    # deny, so "runtime-gate deny: …" would be misleading there.
    action_parts = []
    if deny_written:
        action_parts.append("runtime-gate deny: permission.edit/bash '**'")
    elif deny_removed:
        action_parts.append("runtime-gate deny removed: permission.edit/bash '**'")
    if default_agent_changed:
        action_parts.append("default_agent")
    if write_checked(settings_path, settings_content, log, rel_settings, dry_run=dry_run):
        log.action("WRITE", rel_settings, ", ".join(action_parts) or "runtime-gate")
    else:
        log.note_unchanged(rel_settings)
    if state_changed:
        _write_state(
            state_path,
            {_RUNTIME_GATE_GLOB: gate_state} if gate_state else {},
            dry_run,
            _STATE_RUNTIME_GATE_KEY,
        )
    if new_da_state != da_state:
        _write_state(state_path, new_da_state, dry_run, _STATE_DEFAULT_AGENT_KEY)


def _rollback_opencode_isolation_deny(
    project_root: Path, log: SyncLog, dry_run: bool,
) -> None:
    """Take back the provider-isolation globs recorded in the state file.

    Covers BOTH v1 namespaces: ``isolation-deny`` (globs denied in ``read`` and
    ``edit``) and ``isolation-read-allow`` (analysis-exception globs allowed in
    ``read``). The v2 list form is tracked in ``isolation-v2`` and is rolled
    back by the shared triple merge, not here.

    #1020 (b): only the Opencode surface keeps its isolation entries in a
    SHARED document (``opencode.json``); every other provider's artifact lives
    inside its own directory and disappears with it. When the Opencode
    provider is removed/deactivated its writers never run again — the state
    file is deleted with the directory, so the denies would stay unowned.

    Conservative: a glob is removed only while its value is still the managed
    one (``"deny"`` / ``"allow"``; a user-changed value is left alone), and the
    record is dropped either way because the provider no longer manages it. An
    unparseable document keeps the state for a later retry.
    """
    root = Path(project_root)
    state_path = safe_path(root, _OPENCODE_STATE_FILE)
    managed = [glob for glob in _read_state(state_path) if isinstance(glob, str)]
    read_allowed = [
        glob for glob in _read_state(state_path, _STATE_ISOLATION_READ_ALLOW_KEY)
        if isinstance(glob, str)
    ]
    if not managed and not read_allowed:
        return

    file_path = safe_path(root, _GATE_SETTINGS_FILE)
    existing = _read_json_safe(file_path, log)
    if existing is None:
        if file_path.exists():
            return  # parse error — warning already emitted, keep the record
        existing = {}
    elif not isinstance(existing, dict):
        return

    permission = existing.get("permission")
    if not isinstance(permission, dict):
        permission = {}

    changed = False
    for family in ("read", "edit"):
        mapping = _permission_mapping(permission.get(family))
        for glob in managed:
            if mapping.get(glob) == _RUNTIME_GATE_DECISION:
                mapping.pop(glob, None)
                changed = True
        if family == "read":
            for glob in read_allowed:
                if mapping.get(glob) == _ALLOW:
                    mapping.pop(glob, None)
                    changed = True
        if mapping:
            permission[family] = mapping
        else:
            permission.pop(family, None)

    if changed:
        if permission:
            existing["permission"] = permission
        else:
            existing.pop("permission", None)
        content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
        if not dry_run:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        if write_checked(file_path, content, log, _GATE_SETTINGS_FILE, dry_run=dry_run):
            log.action("WRITE", _GATE_SETTINGS_FILE, "provider-isolation deny removed")

    # Whether or not a value was still ours, we no longer manage it. Only the
    # namespaces that actually held entries are cleared: writing an absent one
    # would just rewrite the state file for nothing.
    if managed:
        _write_state(state_path, [], dry_run)
    if read_allowed:
        _write_state(state_path, [], dry_run, _STATE_ISOLATION_READ_ALLOW_KEY)


def _rollback_opencode_isolation_v2(
    project_root: Path, provider_config: dict, log: SyncLog, dry_run: bool,
) -> None:
    """Take back the v2 isolation triples recorded in ``isolation-v2``.

    Same shared list merge as the writer (``_merge_v2_permission_triples``) and
    the same owner paths as the v2 gate writer (``_v2_committed_file`` +
    ``opencode_v2_config.opencode_state_path``). Needed on provider removal:
    the state file lives inside the removed ``.opencode/`` directory, so without
    this the ``permissions[]`` denies would stay in the shared document forever
    and the directory could never die.
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    root = Path(project_root)
    committed = _v2_committed_file(provider_config)
    if committed is None:
        return
    try:
        state_rel = opencode_v2_config.opencode_state_path(
            root, provider_config
        ).relative_to(root)
    except ValueError:
        return
    _merge_v2_permission_triples(
        safe_path(root, committed),
        safe_path(root, state_rel),
        _STATE_ISOLATION_V2_KEY,
        [],
        log,
        dry_run,
        "provider-isolation",
    )


def rollback_runtime_gate(
    project_root: Path,
    provider: str,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool = False,
    config: dict | None = None,
    *,
    include_isolation_deny: bool = False,
) -> None:
    """Roll back every managed runtime-gate key of *provider* (#1020).

    Tier- and strict-independent, complete but conservative: only values
    recorded in a state namespace are removed or restored — a user value is
    never touched. Covers

    * the v1 ``permission.edit/bash["**"]`` deny map (recorded prior restored),
    * the v2 ``permissions[]`` deny triples (``opencode-v2-permissions``),
    * ``default_agent`` from the ``default-agent`` namespace (prior restored).

    Two call sites need it because the per-provider stage never runs for them:
    the resolved tier no longer requests the gate (tier change away from
    ``permission``) and the provider is being removed (legacy cleanup /
    provider deactivation). In both cases the state file would otherwise stop
    the rollback from ever happening and be deleted with the provider
    directory, leaving an unowned deny in the shared document.

    Ownership guard first: a foreign provider returns before any read (N-M2),
    so removing e.g. Claude can never take back Opencode's gate. On a v2
    document the writer's v1 map branch is skipped by its surface guard; the
    shared rollback helpers then handle the v1 map and the list-form triples.
    ``config`` is unused (kept for symmetry with the writer) and may be ``None``.

    ``include_isolation_deny`` additionally takes back the provider-isolation
    entries recorded in the state namespaces (#1020 (b)): the v1 globs
    (``isolation-deny`` / ``isolation-read-allow``) and the v2 ``permissions[]``
    triples (``isolation-v2``, via the shared list merge on the owner's
    committed file). Only the provider-REMOVAL paths set it: the isolation stage
    runs after this helper in a normal sync and re-writes the entries for active
    providers, so rolling them back on a mere tier change would only cause write
    churn.
    """
    if not owns_gate_surface(provider_config, provider):
        return

    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    if include_isolation_deny:
        _rollback_opencode_isolation_deny(project_root, log, dry_run)
        if opencode_v2_config.owns_opencode_surface(provider_config, provider):
            _rollback_opencode_isolation_v2(project_root, provider_config, log, dry_run)
    sync_runtime_gate(
        Path(project_root), config or {}, provider, provider_config, None, log,
        dry_run, rollback_only=True,
    )
    if opencode_v2_config.owns_opencode_surface(provider_config, provider):
        _rollback_opencode_v1_gate_map(project_root, provider_config, log, dry_run)
        _sync_opencode_v2_gate_permissions(
            project_root, provider_config, [], log, dry_run
        )
    _prune_state_file_if_empty(
        safe_path(Path(project_root), _OPENCODE_STATE_FILE), dry_run
    )


# ---------------------------------------------------------------------------
# Opencode v2: gate permissions in LIST form (#1007, C1)
# ---------------------------------------------------------------------------
#
# The v2 surface expresses permissions as a LIST of
# ``{action, resource, effect}`` objects (the v1 surface keeps the
# ``permission`` mapping). Amendment B1 (Spike Q3, VERIFIED) fixed the
# evaluation order: *last matching rule wins* and agent rules are appended last,
# so a managed global ``deny`` is only effective at the END of the list — an
# early entry would be overridden by every later rule, including an agent
# ``allow``. The rollback therefore identifies its own entries by the exact
# triple, never by a list index.

_V2_PERMISSIONS_KEY = "permissions"
# The gate families the list form manages: the same two families as the Spec-A
# mapping form (``_RUNTIME_GATE_FAMILIES``), expressed with their v2 names.
_V2_GATE_ACTIONS = ("edit", "shell")
# v1 -> v2 action names. Data, not a code branch: a v1 family name is translated
# through this map instead of comparing provider names or surface versions.
_V2_ACTION_RENAME = {"bash": "shell", "task": "subagent", "edit": "edit"}
_V2_GATE_RESOURCE = "**"
_V2_GATE_EFFECT = "deny"
# State shape: ``{"triples": [[action, resource, effect], ...]}``.
_V2_TRIPLES_KEY = "triples"


def permission_deny_required(
    provider_config: dict,
    capabilities: dict,
    plugin_mode: str,
) -> bool:
    """True iff the deny must be enforced through permissions (IC-4 companion).

    A pure function over already-resolved data: ``True`` iff the resolved gate
    tier is ``"permission"`` or ``"plugin"``. Since P6 passed (2026-12-16,
    #1256) the static ``permissions[]`` deny stays as fallback in both plugin
    modes: P6b proved a statically configured deny is final and the permission
    hook is not called, so keeping it causes no double block.

    ``provider_config`` is ONE resolved provider entry (``pc``), ``capabilities``
    its ``provider-capabilities.yaml`` record. ``plugin_mode`` comes from
    ``runtime_gate._baked_plugin_mode``; the parameter is kept for callers and
    the mode-invariant fallback (observe and enforce both require the deny).
    Never a provider-name literal — the tier comes from the shared IC-03
    resolver.
    """
    pc = provider_config if isinstance(provider_config, dict) else {}
    caps = capabilities if isinstance(capabilities, dict) else {}
    tier = providers.provider_runtime_gate_tier(pc, caps)
    return tier in ("permission", "plugin")


def _capabilities_for(capabilities: dict, provider: str) -> dict:
    """The per-provider capability record out of either accepted shape.

    Callers pass the full ``capabilities`` registry (``load_provider_capabilities``),
    but a single per-provider record is tolerated as well — detected by the
    absence of the provider key, never by a provider literal.
    """
    if not isinstance(capabilities, dict):
        return {}
    scoped = capabilities.get(provider)
    if isinstance(scoped, dict):
        return scoped
    return capabilities


def _v2_provider_entry(provider_config: dict, provider: str) -> dict:
    """One provider entry out of a registry or a single entry (defensive)."""
    if isinstance(provider_config, dict):
        entry = provider_config.get(provider)
        if isinstance(entry, dict):
            return entry
        return provider_config
    return {}


def _v2_committed_file(provider_config: dict) -> str | None:
    """The owner's ``mcp-config.committed-file``, if declared.

    Accepts a single provider entry or the resolved registry; a registry is
    searched for the entry that declares the v2 surface format (the same marker
    ``opencode_v2_config.owns_opencode_surface`` uses), never by provider name.
    """

    def _from_entry(entry: object) -> str | None:
        if not isinstance(entry, dict):
            return None
        mcp_config = entry.get("mcp-config")
        if not isinstance(mcp_config, dict):
            return None
        committed = mcp_config.get("committed-file")
        return committed if isinstance(committed, str) and committed else None

    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    direct = _from_entry(provider_config)
    if direct is not None:
        return direct
    if isinstance(provider_config, dict):
        for entry in provider_config.values():
            if not isinstance(entry, dict):
                continue
            surface_formats = (entry.get("mcp-config") or {}).get("surface-formats")
            if not (
                isinstance(surface_formats, dict)
                and opencode_v2_config.V2_MCP_FORMAT in surface_formats.values()
            ):
                continue
            found = _from_entry(entry)
            if found is not None:
                return found
    return None


def _v2_committed_document(project_root: Path, provider_config: dict) -> dict | None:
    """The owner's v2 document, ``{}`` when absent, ``None`` when unreadable.

    Read-only counterpart of the writer's own read (``_sync_opencode_v2_gate_
    permissions``): the D1a guard needs the document BEFORE the triples are
    written, and it must not warn twice for the same parse error. ``None``
    therefore means "cannot be judged" and makes the guard stand down — the
    writer refuses to touch an unparseable document anyway, so no deny can
    appear either.
    """
    committed = _v2_committed_file(provider_config)
    if committed is None:
        return None
    path = safe_path(Path(project_root), committed)
    if not path.exists():
        return {}
    parsed = read_json_lenient(path)
    return parsed if isinstance(parsed, dict) else None


def _v2_entry_point_will_be_valid(
    document: dict,
    desired: str | None,
    da_state: dict,
    merge_writes: bool,
) -> bool:
    """D1a on the v2 surface: will the written doc carry a valid entry point?

    The v2 path never merges ``default_agent`` itself: ``settings-init`` writes
    it once (``context.apply_settings_surface_shape``) and, on the tier that
    dispatches the Spec-A writer, its step 3 merges it BEFORE this reconciler
    runs. So the committed document is authoritative. ``merge_writes`` covers
    the one case where it is not yet true: that merge is part of the same run
    but a dry run does not persist it — then ``_has_valid_default_agent``
    answers exactly what the merge will leave behind, so a dry run and a real
    run report the same gate decision (M4: reader and writer must agree).

    A non-empty string is always valid — the user's own value included (D1c:
    it is respected, never overwritten). An absent key, an empty string or a
    non-string (``42``) is not a usable entry point.
    """
    current = document.get(_DEFAULT_AGENT_JSON_KEY)
    if isinstance(current, str) and current.strip():
        return True
    return bool(merge_writes) and _has_valid_default_agent(document, desired, da_state)


def _v2_gate_invariant_warning(
    provider: str,
    desired: str | None,
    *,
    merge_rewrites: bool,
    topology=None,
) -> str:
    """Loud state-error text for the v2 surface (D1a, M1).

    Same invariant and same consequence as the Spec-A text
    (``_gate_invariant_warning``), only the deny form and the remedy differ: the
    v2 deny is a ``permissions[]`` triple, and on a tier where no ``default_agent``
    merge runs the user has to set the key themselves (a deleted value is not
    re-added, OQ-B12/Amendment B4).

    ``topology`` (IC-7/G7) is the already resolved position. When it is not
    ``primary`` the role never becomes a session default, so recommending
    ``default_agent`` would send the user against the resolved configuration:
    the remedy then names the position instead. ``topology=None`` keeps the
    historic remedy for callers without topology information.
    """
    if topology is not None and topology.effective != "primary":
        remedy = (
            f"Write no entry point: the effective orchestrator topology is "
            f"'{topology.effective}', so '{desired}' is never a session default "
            "(see orchestrator-topology.gate-inactive). Set "
            "orchestrator.topology: primary to activate the deny, or disable "
            "strict for this provider via orchestrator.provider-overrides."
        )
    elif merge_rewrites:
        remedy = (
            f"Restore default_agent to '{desired}' (or remove the "
            f"'{_STATE_DEFAULT_AGENT_KEY}' record from {_OPENCODE_STATE_FILE} "
            "so the merge writes it again)."
        )
    else:
        remedy = (
            f"Set default_agent to '{desired}' (or disable strict for this "
            "provider via orchestrator.provider-overrides)."
        )
    return (
        "runtime gate (permissions edit/shell deny) SUSPENDED for provider "
        f"'{provider}': default_agent is missing or was removed while the gate "
        "is wanted, so no agent would be able to act — deny and entry point are "
        "one invariant, writing the deny would lock the main chat out. " + remedy
    )


def _opencode_v2_gate_permissions(
    config: dict,
    provider: str,
    agent_meta_root: Path,
    provider_config: dict,
    capabilities: dict,
    plugin_mode: str,
    *,
    active_set,
    topology=None,
) -> list[dict]:
    """The effective v2 deny triples for *provider*; empty when inactive.

    Non-empty exactly when all of the following hold: the resolved surface is v2
    (``opencode_v2_config.v2_active``), ``permission_deny_required`` is true, the
    gate is effectively strict for this provider (``_resolve_effective_strict``,
    the same three-tier precedence as IC-4) and an explicit AND generated entry
    point exists (Spec A ``_opencode_entry_point``) — without it the deny would
    lock every agent (Spec A IC-6 step 2).

    ``active_set`` is a required keyword and must be the *same* value the Spec-A
    writer receives (``sync_runtime_gate(..., active_set=...)``): the
    entry-point predicate is "explicit AND generated", so a role that is only
    declared but not part of the active set never yields triples (QA-C-01). It
    is deliberately not defaulted to ``None`` — that fail-open made this builder
    contradict Spec A and write v2 denies for a role that was never generated.

    ``topology`` (IC-7/G7) is the ``TopologyResolution`` the caller already
    resolved for this provider; it is handed to the same entry-point predicate
    the Spec-A writer uses, so both actors agree on the position instead of this
    one silently assuming ``primary``. It is never resolved here — that would be
    a third resolution point per provider and run.

    The calculation is independent of ``_opencode_runtime_gate_entries`` (Spec-A
    freeze): it produces the LIST form, never the v1 mapping, and never calls
    the Spec-A decision function.
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    if not opencode_v2_config.v2_active(provider_config, provider):
        return []

    if not isinstance(capabilities, dict):
        try:
            capabilities = providers.load_provider_capabilities(agent_meta_root)
        except Exception:  # noqa: BLE001 - unreadable registry degrades to advisory
            capabilities = {}

    pc = _v2_provider_entry(provider_config, provider)
    if not permission_deny_required(pc, _capabilities_for(capabilities, provider), plugin_mode):
        return []

    orch = config.get("orchestrator", {}) if isinstance(config, dict) else {}
    if not _resolve_effective_strict(orch, provider, agent_meta_root):
        return []

    if _opencode_entry_point(
        provider, provider_config, active_set, config, topology=topology
    ) is None:
        return []

    return [
        {"action": action, "resource": _V2_GATE_RESOURCE, "effect": _V2_GATE_EFFECT}
        for action in _V2_GATE_ACTIONS
    ]


def _permission_triple(entry: object) -> tuple | None:
    """``(action, resource, effect)`` of a permission list entry, else ``None``."""
    if not isinstance(entry, dict):
        return None
    action = entry.get("action")
    resource = entry.get("resource")
    effect = entry.get("effect")
    if all(isinstance(part, str) and part for part in (action, resource, effect)):
        return (action, resource, effect)
    return None


def _triple_entry(triple: tuple) -> dict:
    """The list entry for a ``(action, resource, effect)`` triple."""
    action, resource, effect = triple
    return {"action": action, "resource": resource, "effect": effect}


def _triples_from_state(state: object) -> list[tuple]:
    """The recorded triples of a ``{"triples": [...]}`` state namespace."""
    if not isinstance(state, dict):
        return []
    raw = state.get(_V2_TRIPLES_KEY)
    if not isinstance(raw, list):
        return []
    triples: list[tuple] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            continue
        triple = tuple(item)
        if not all(isinstance(part, str) and part for part in triple):
            continue
        if triple not in triples:
            triples.append(triple)
    return triples


def _last_triple_index(permissions: list, triple: tuple) -> int | None:
    """Index of the LAST entry equal to *triple* (ours are appended last)."""
    for index in range(len(permissions) - 1, -1, -1):
        if _permission_triple(permissions[index]) == triple:
            return index
    return None


def _wanted_triples(entries) -> list[tuple]:
    """Unique ``(action, resource, effect)`` triples of *entries*.

    Accepts the dict form (``{"action": ..., "resource": ..., "effect": ...}``,
    what the runtime-gate builder produces) as well as a bare 3-tuple/list
    (what the isolation writer composes). Malformed entries are skipped.
    """
    wanted: list[tuple] = []
    for entry in entries or []:
        if isinstance(entry, dict):
            triple = _permission_triple(entry)
        elif isinstance(entry, (list, tuple)) and len(entry) == 3:
            triple = tuple(entry)
            if not all(isinstance(part, str) and part for part in triple):
                triple = None
        else:
            triple = None
        if triple is not None and triple not in wanted:
            wanted.append(triple)
    return wanted


def _merge_v2_permission_triples(
    file_path: Path,
    state_path: Path,
    state_key: str,
    wanted: list,
    log: SyncLog,
    dry_run: bool,
    label: str,
) -> bool:
    """Merge/roll back managed ``permissions[]`` triples of ONE state namespace.

    Shared by the runtime gate (``opencode-v2-permissions``) and provider
    isolation (``isolation-v2``) so both writers use the SAME list-form
    algorithm:

    - insertion at the END of the list (Amendment B1: last match wins);
    - a triple that already exists — e.g. an identical user entry — is neither
      duplicated nor claimed (it stays untracked and survives a rollback);
    - the rollback is position-independent: it looks up the exact triple, so a
      user reordering the list cannot make it delete the wrong entry;
    - the user's entries keep their relative order and are never rewritten.

    Reads and writes only *file_path* and the *state_key* namespace of
    *state_path*; sibling namespaces are preserved verbatim. Returns ``True``
    when the document or the state changed. ``dry_run`` reports the change
    without touching the file or the state. An unparseable document or a
    non-list ``permissions`` value is left untouched (data-loss guard).
    """
    recorded = _triples_from_state(_read_state(state_path, state_key))

    wanted_triples = _wanted_triples(wanted)

    if not wanted_triples and not recorded:
        return False

    existing = _read_json_safe(file_path, log)
    if existing is None:
        if file_path.exists():
            return False  # parse error — warning already emitted
        existing = {}
    elif not isinstance(existing, dict):
        return False  # not ours to rewrite

    rel_label = file_path.name
    raw_permissions = existing.get(_V2_PERMISSIONS_KEY)
    if raw_permissions is None:
        permissions: list = []
    elif isinstance(raw_permissions, list):
        permissions = list(raw_permissions)
    else:
        log.warning(
            f"{rel_label}: '{_V2_PERMISSIONS_KEY}' is not a list — "
            "leaving the managed permissions untouched"
        )
        return False

    wanted_list = wanted_triples
    wanted_set = set(wanted_list)
    file_changed = False

    # Rollback: exactly the recorded triples that are no longer wanted, located
    # by value (position-independent), last occurrence first (our entries are
    # appended at the end).
    for triple in recorded:
        if triple in wanted_set:
            continue
        index = _last_triple_index(permissions, triple)
        if index is not None:
            del permissions[index]
            file_changed = True

    present = {
        triple
        for triple in (_permission_triple(item) for item in permissions)
        if triple is not None
    }
    appended: set = set()
    for triple in wanted_list:
        if triple in present:
            # An identical entry is already there (ours from an earlier sync, or
            # a user's own) — never duplicate it and never move it.
            continue
        permissions.append(_triple_entry(triple))
        present.add(triple)
        appended.add(triple)
        file_changed = True

    recorded_set = set(recorded)
    new_triples = [
        triple
        for triple in wanted_list
        if triple in appended or triple in recorded_set
    ]
    new_state = (
        {_V2_TRIPLES_KEY: [list(triple) for triple in new_triples]}
        if new_triples
        else {}
    )
    old_state = (
        {_V2_TRIPLES_KEY: [list(triple) for triple in recorded]}
        if recorded
        else {}
    )
    state_changed = new_state != old_state

    if file_changed:
        if permissions:
            existing[_V2_PERMISSIONS_KEY] = permissions
        else:
            # Prune the container we filled: an empty ``permissions`` list would
            # be an unknown key on a v1 document after a surface switch.
            existing.pop(_V2_PERMISSIONS_KEY, None)
        content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
        if not dry_run:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        if write_checked(
            file_path,
            content,
            log,
            rel_label,
            allow_secrets=False,
            config=None,
            dry_run=dry_run,
            verify_gitignored=False,
        ):
            log.action("WRITE", rel_label, label)
        else:
            log.note_unchanged(rel_label)

    if state_changed:
        _write_state(state_path, new_state, dry_run, state_key)

    return file_changed or state_changed


def _sync_opencode_v2_gate_permissions(
    project_root: Path,
    provider_config: dict,
    entries: list[dict],
    log: SyncLog,
    dry_run: bool,
) -> bool:
    """Merge/roll back the v2 gate triples in the owner's ``permissions[]``.

    Path resolution stays here (owner committed file + owner state file); the
    list merge itself is the shared ``_merge_v2_permission_triples`` with the
    ``opencode-v2-permissions`` namespace. See that helper for the algorithm.
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    root = Path(project_root)
    committed = _v2_committed_file(provider_config)
    if committed is None:
        return False

    try:
        state_rel = opencode_v2_config.opencode_state_path(
            root, provider_config
        ).relative_to(root)
    except ValueError:
        return False

    return _merge_v2_permission_triples(
        safe_path(root, committed),
        safe_path(root, state_rel),
        _STATE_V2_PERMISSIONS,
        entries,
        log,
        dry_run,
        "opencode-v2 gate permissions",
    )


def _rollback_opencode_v1_gate_map(
    project_root: Path,
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Take back the Spec-A ``permission`` map after a v1 → v2 surface switch.

    Mirrors the else-branch of Spec A step 4 (``sync_runtime_gate``)
    without touching that frozen function: the ``**`` deny is removed only while
    it still carries the managed decision, the recorded ``prior`` value is
    restored, the family entry is dropped, empty containers are pruned and the
    ``runtime-gate-deny`` namespace is emptied. A value the user changed is left
    alone — only the state entry goes (we no longer own it). No state ⇒ no-op,
    so the call can run on every v2 surface.

    The state lives in the parent of the owner's committed file, never in a
    hardcoded path (N-M2/§3.2).
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    root = Path(project_root)
    committed = _v2_committed_file(provider_config)
    if committed is None:
        return
    try:
        state_rel = opencode_v2_config.opencode_state_path(
            root, provider_config
        ).relative_to(root)
    except ValueError:
        return
    state_path = safe_path(root, state_rel)

    state = _read_state(state_path, _STATE_RUNTIME_GATE_KEY)
    gate_state = state.get(_RUNTIME_GATE_GLOB)
    if not isinstance(gate_state, dict) or not gate_state:
        return
    before = dict(gate_state)

    file_path = safe_path(root, committed)
    existing = _read_json_safe(file_path, log)
    if existing is None:
        if file_path.exists():
            return  # parse error — warning already emitted, skip the write
        existing = {}
    elif not isinstance(existing, dict):
        return  # not ours to rewrite

    permission = existing.get("permission")
    permission = permission if isinstance(permission, dict) else {}

    file_changed = False
    for family in _RUNTIME_GATE_FAMILIES:
        if family not in gate_state:
            continue
        mapping = _permission_mapping(permission.get(family))
        if mapping.get(_RUNTIME_GATE_GLOB) == _RUNTIME_GATE_DECISION:
            prior = gate_state.get(family)
            if prior is None:
                mapping.pop(_RUNTIME_GATE_GLOB, None)
            else:
                mapping[_RUNTIME_GATE_GLOB] = prior
            if mapping:
                permission[family] = mapping
            else:
                permission.pop(family, None)
            file_changed = True
        # Whether or not the value was still ours, the record is stale now.
        gate_state.pop(family, None)

    if file_changed:
        if permission:
            existing["permission"] = permission
        else:
            existing.pop("permission", None)
        content = json.dumps(existing, indent=2, ensure_ascii=False) + "\n"
        if not dry_run:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        if write_checked(file_path, content, log, committed, dry_run=dry_run):
            log.action("WRITE", committed, "runtime-gate deny removed: permission map")
        else:
            log.note_unchanged(committed)

    if gate_state != before:
        _write_state(
            state_path,
            {_RUNTIME_GATE_GLOB: gate_state} if gate_state else {},
            dry_run,
            _STATE_RUNTIME_GATE_KEY,
        )


def _reconcile_v2_default_agent(
    project_root: Path,
    config: dict,
    provider: str,
    provider_config: dict,
    active_set,
    topology,
    entry: str | None,
    log: SyncLog,
    dry_run: bool,
) -> None:
    """Own the entry point on a v2 surface whose tier skips the Spec-A merge.

    POS-1/POS-2 promise (SPEC-orchestrator-mode-topology-2026-11-09 §3.8.3,
    AC-34): a position that withholds the entry point must not leave a
    sync-written ``default_agent`` behind, and a user-owned one must be reported
    exactly once. The ``default_agent`` merge lives in the Spec-A writer
    (``sync_runtime_gate``), whose dispatch condition is the
    ``permission`` tier — a v2 project resolves to ``plugin`` and would never
    reach it. This is the v2 counterpart, called with the SAME resolved
    ``entry`` and active set.

    Rollback/warn only: ``desired`` is always ``None`` here, so
    ``_merge_default_agent`` can only take a *still-managed* value back (and
    restore its prior) — a value that is absent or user-owned is never written.
    That keeps OQ-B12's remaining accepted limit intact: a deleted entry point is
    not re-added, and a *divergent* user value stays unmentioned.

    A dry run reports without persisting, exactly like Spec A.
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    committed = _v2_committed_file(provider_config)
    if committed is None:
        return
    root = Path(project_root)
    file_path = safe_path(root, committed)
    try:
        state_rel = opencode_v2_config.opencode_state_path(
            root, provider_config
        ).relative_to(root)
    except ValueError:
        return
    state_path = safe_path(root, state_rel)

    document = _v2_committed_document(root, provider_config)
    if document is None:
        return  # unparseable — the warning was already emitted by the reader

    da_state = _read_state(state_path, _STATE_DEFAULT_AGENT_KEY)
    state_value = da_state.get("value") if isinstance(da_state, dict) else None
    before = document.get(_DEFAULT_AGENT_JSON_KEY)

    _warn_user_owned_default_agent(
        config,
        provider,
        provider_config,
        active_set,
        topology,
        entry,
        current=before,
        state_value=state_value,
        log=log,
    )

    # ``gate_effective=False``: no value is written here, so the deny
    # consequence of ``_merge_default_agent``'s divergent-value text cannot apply.
    new_da_state = _merge_default_agent(document, None, da_state, False, log)
    if document.get(_DEFAULT_AGENT_JSON_KEY) == before and new_da_state == da_state:
        return

    content = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if not dry_run:
        file_path.parent.mkdir(parents=True, exist_ok=True)
    if write_checked(
        file_path,
        content,
        log,
        committed,
        allow_secrets=False,
        config=None,
        dry_run=dry_run,
        verify_gitignored=False,
    ):
        log.action("WRITE", committed, "default_agent")
    if new_da_state != da_state:
        _write_state(state_path, new_da_state, dry_run, _STATE_DEFAULT_AGENT_KEY)


def reconcile_surface_gate(
    project_root: Path,
    config: dict,
    provider: str,
    provider_config: dict,
    agent_meta_root: Path,
    log: SyncLog,
    dry_run: bool,
    *,
    active_set,
    topology=None,
) -> None:
    """Reconcile the gate form with the active opencode surface (spec §3.4).

    The single actor for the v2 ``permissions[]`` triples and for the surface
    switch rollback. Tier-independent (it also runs when the Spec-A writer does
    not) but provider-bound: a non-owner returns before any state or file read
    (N-M2), so a Claude/Gemini iteration can never undo the opencode state.

    ``active_set`` is a required keyword (QA-C-01): both production call sites
    pass the same per-sync active set as the Spec-A writer
    (``sync_runtime_gate``), so the "explicit AND generated primary
    role" predicate (``_opencode_entry_point``) is evaluated identically in both
    writers. A fail-open default (``None``) is not acceptable here — it made
    this function write deny triples for a declared-but-not-generated role while
    Spec A refused its deny and warned "the gate would lock every agent".

    ``topology`` (IC-7/G7) is the ``TopologyResolution`` the CALLER resolved for
    this provider — the same object the render seams use. It is passed through
    to both actors below (the direct entry-point lookup and the triples builder)
    and never resolved here: one resolution per provider per run, no third
    resolution point. Without it the two actors would assume ``primary`` and
    write a v2 deny the resolved position cannot back with an entry point.

    Binding rollback matrix, in order:

    1. v1 → v2: first take back the Spec-A ``permission`` map recorded in the
       ``runtime-gate-deny`` namespace, then write the ``permissions[]`` triples.
    2. v2 → v1: remove the triples recorded in ``opencode-v2-permissions`` (only
       the unchanged ones) and empty the namespace — regardless of tier; the v1
       map is then written by Spec A on the ``permission`` tier.
    3. v2, tier ``permission``, strict off: entries ``[]`` → remove the triples.
    4. v2, tier ``plugin`` (observe or enforce), strict on:
       ``permission_deny_required`` true → the triples stay/get written as the
       static fallback (P6b: the static deny is final, no double block).
    5. v2, tier ``advisory``: entries ``[]`` → remove the triples, even when the
       Spec-A writer never ran.
    6. v2, no entry point: entries ``[]`` → remove the triples; when the tier is
       not ``permission`` (Spec A step 2 does not run) this function emits the
       ``primary-role`` warning itself, otherwise Spec A's warning stays the only
       one.
    7. v2, nothing in state, strict off: no-op.
    8. v2, entry point withheld and Spec A did not run (not the ``permission``
       tier): a still-managed ``default_agent`` is rolled back and a user-owned
       one is reported once (``_reconcile_v2_default_agent``, AC-34/POS-1).

    D1a is enforced here for the list form too (M1): the triples are written
    ONLY when the committed document carries a usable ``default_agent``.
    Otherwise the gate is suspended — ``entries`` are dropped, a recorded triple
    is rolled back by the writer, and a loud warning states the remedy. Deny and
    working entry point are one invariant; a half-active gate (deny, no agent
    pre-selected) is the #1006 lockout, so it is never written.

    ``plugin_mode`` comes from ``runtime_gate._baked_plugin_mode`` and
    ``capabilities`` from ``providers.load_provider_capabilities``. Both imports
    stay function-local: ``isolation`` ↔ ``opencode_v2_config`` would be an
    import cycle, and the plugin mode is a sync-time constant.
    """
    from . import opencode_v2_config  # lazy: breaks the isolation <-> v2 cycle

    if not opencode_v2_config.owns_opencode_surface(provider_config, provider):
        return

    from . import runtime_gate  # lazy: keeps the module import surface small

    plugin_mode = runtime_gate._baked_plugin_mode()
    try:
        capabilities = providers.load_provider_capabilities(agent_meta_root)
    except Exception:  # noqa: BLE001 - unreadable registry degrades to advisory
        capabilities = {}

    is_v2_surface = opencode_v2_config.v2_active(provider_config, provider)

    # Entry point and tier are resolved once: the D1a guard below and row 6 both
    # need them, and both must use the same active set as the builder and the
    # Spec-A writer (QA-C-01). The tier is pure data (IC-03 resolver), never a
    # provider literal.
    entry = (
        _opencode_entry_point(
            provider, provider_config, active_set, config, topology=topology
        )
        if is_v2_surface
        else None
    )
    tier = None
    if is_v2_surface:
        tier = providers.provider_runtime_gate_tier(
            _v2_provider_entry(provider_config, provider),
            _capabilities_for(capabilities, provider),
        )
        # Row 1: the old v1 mapping must go before the v2 list is written.
        _rollback_opencode_v1_gate_map(project_root, provider_config, log, dry_run)

    entries = _opencode_v2_gate_permissions(
        config, provider, agent_meta_root, provider_config, capabilities, plugin_mode,
        active_set=active_set, topology=topology,
    )

    # D1a on the v2 surface (M1): deny and entry point are ONE invariant — no
    # ``permissions[]`` deny in a document without a valid ``default_agent``.
    # Enforced HERE, before the writer runs, because this function is the only
    # actor for the triples: without it a v2 sync writes the project-wide deny
    # while no agent is pre-selected (#1006 lockout in the list form). The guard
    # is deliberately outside the tier branch — on every tier the written
    # document, not the tier, decides whether a deny is safe.
    #
    # A violation is a state error, never a silent half-active gate: the triples
    # are dropped (the writer's rollback branch then takes back a recorded one)
    # and a loud warning names the remedy — full gate, or no deny at all.
    if is_v2_surface and entries:
        document = _v2_committed_document(project_root, provider_config)
        if document is not None:
            # The Spec-A writer shares the tier-``permission`` dispatch
            # condition (IC-7), and its merge reads this namespace; passing the
            # same record keeps the dry-run and the real run decision identical.
            try:
                state_rel = opencode_v2_config.opencode_state_path(
                    Path(project_root), provider_config
                ).relative_to(Path(project_root))
            except ValueError:
                state_rel = Path(_OPENCODE_STATE_FILE)
            da_state = _read_state(
                safe_path(Path(project_root), state_rel),
                _STATE_DEFAULT_AGENT_KEY,
            )
            merge_writes = tier == _TIER_PERMISSION
            if not _v2_entry_point_will_be_valid(
                document, entry, da_state, merge_writes
            ):
                log.warning(
                    _v2_gate_invariant_warning(
                        provider, entry, merge_rewrites=merge_writes,
                        topology=topology,
                    )
                )
                entries = []

    # Row 6 (AC-C15): on the ``permission`` tier Spec A's coupling warning is
    # the single one; on every other tier Spec A never runs, so the consequence
    # of a missing entry point would otherwise go untold. The predicate uses the
    # same active set as the builder and the Spec-A writer (QA-C-01).
    #
    # G7/AC-22: the warning is cause-aware. When a topology was passed and it is
    # not ``primary``, the entry point is withheld BY POSITION — the
    # ``primary-role`` diagnosis would be wrong and its remedy ("declare
    # primary-role") would contradict the resolved configuration. No topology
    # information (``topology is None``) keeps the historic text: there the
    # missing role really is the cause.
    if is_v2_surface and not entries and entry is None and tier != _TIER_PERMISSION:
        if topology is not None and topology.effective != "primary":
            log.warning(
                "opencode-v2 gate (permissions deny) NOT written for "
                f"provider '{provider}': the effective orchestrator "
                f"topology is '{topology.effective}' — no entry point is "
                "written and the deny would lock every agent; see "
                "orchestrator-topology.gate-inactive."
            )
        else:
            log.warning(
                "opencode-v2 gate (permissions deny) NOT written for "
                f"provider '{provider}': no explicit and generated "
                "primary-role — the gate would lock every agent; declare "
                "primary-role in config/ai-providers.yaml and keep that "
                "role in the active set"
            )

    # POS-1/POS-2 (AC-34, §3.8.3): the entry point of a v2 document is owned by
    # the SAME merge as on v1, but Spec A only runs on the ``permission`` tier,
    # while a v2 project resolves to ``plugin``. Same guard as the row-6 warning
    # above: when Spec A did not run and the position withholds the entry point,
    # take back a still-managed value and report a user-owned one — exactly once
    # per channel.
    if is_v2_surface and entry is None and tier != _TIER_PERMISSION:
        _reconcile_v2_default_agent(
            project_root, config, provider, provider_config, active_set,
            topology, entry, log, dry_run,
        )

    _sync_opencode_v2_gate_permissions(
        project_root, provider_config, entries, log, dry_run
    )


# ---------------------------------------------------------------------------
# Gemini: TOML policy file .gemini/policies/provider-isolation.toml
# ---------------------------------------------------------------------------

def _isolation_display_name(provider: str, provider_config: dict) -> str:
    """Human-readable provider name for isolation deny-messages.

    Sourced from config/ai-providers.yaml::isolation-display-name. Falls back
    to the raw provider registry key when no override is configured — true
    for e.g. Opencode/Continue, whose key already matches the desired label.
    Replaces the former directory-substring guessing (issue #627): ownership
    is already known by the caller, no need to re-derive it from the path.
    """
    if not provider:
        return "another provider"
    return provider_config.get(provider, {}).get("isolation-display-name", provider)


_GEMINI_READ_WRITE_TOOLS = ["read_file", "write_file", "replace", "list_directory"]
_GEMINI_WRITE_TOOLS = ["write_file", "replace"]


def _build_gemini_toml_rule(
    directory: str,
    priority_offset: int,
    owner_provider: str,
    provider_config: dict,
    *,
    tool_names: list[str] | None = None,
    priority_base: int = 900,
) -> str:
    """Build a single [[rule]] TOML block for a foreign directory.

    Gemini policy rules match on tool argument patterns (regex on JSON-serialised
    arguments). The argsPattern targets file_path and path keys commonly used by
    file-reading and file-writing tools.

    ``tool_names`` defaults to the read+write tool list (full deny); the
    analysis-exception caller passes the write-only list so reads stay allowed.
    ``priority_base`` defaults to 900 (hard dirs); analysis rules pass a LOWER
    base so they can never outrank a hard rule (Gemini evaluates higher
    priorities first), and private-path rules use 990+ because they must win
    over the analysis read-allow of their parent dir.
    """
    # Regex-escape the directory path; slashes are literal.
    pattern_dir = re.escape(directory)

    # Build the deny message — strip trailing slash for readability
    display_dir = directory.rstrip("/")
    provider_name = _isolation_display_name(owner_provider, provider_config)

    tools = _GEMINI_READ_WRITE_TOOLS if tool_names is None else tool_names
    priority = priority_base + priority_offset

    args_pattern = f'"(?:file_path|path)":"[^"]*{pattern_dir}'
    deny_message = (
        f"Provider isolation: {display_dir} is managed by {provider_name} only."
    )
    lines = [
        "[[rule]]",
        f"toolName = {json.dumps(tools)}",
        # json.dumps yields a valid TOML basic string: every quote/backslash of
        # the path is escaped instead of breaking the document (ID 148 / L143).
        f"argsPattern = {json.dumps(args_pattern)}",
        'decision = "deny"',
        f"priority = {priority}",
        f"denyMessage = {json.dumps(deny_message)}",
    ]
    return "\n".join(lines)


def _sync_gemini_isolation(
    project_root: Path,
    hard_dirs: list[str],
    analysis_dirs: list[str],
    private_paths: list[str],
    dir_owner: dict[str, str],
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    _provider: str,  # dispatch-table signature; this writer needs no provider data
) -> None:
    """Generate .gemini/policies/provider-isolation.toml with one rule per path.

    Three rule modes (see the file header): hard dirs deny read+write, analysis
    exception dirs deny only the write tools, private paths deny read+write at a
    higher priority so they stay blocked below an exempt parent dir.
    """
    target_path = safe_path(project_root, _GEMINI_ISOLATION_FILE)
    rel = _GEMINI_ISOLATION_FILE

    rule_blocks = []
    for idx, d in enumerate(hard_dirs):
        rule_blocks.append(_build_gemini_toml_rule(d, idx, dir_owner.get(d, ""), provider_config))
    for idx, d in enumerate(analysis_dirs):
        # Lower base than the hard rules: an analysis exception may only narrow
        # a read (write-only deny), never outrank the full deny of a hard dir.
        rule_blocks.append(_build_gemini_toml_rule(
            d, idx, dir_owner.get(d, ""), provider_config,
            tool_names=_GEMINI_WRITE_TOOLS, priority_base=880,
        ))
    for idx, p in enumerate(private_paths):
        # Higher priority: Gemini evaluates higher priority values first, so the
        # private read+write deny wins over the analysis read-allow of its parent.
        rule_blocks.append(_build_gemini_toml_rule(
            p, idx, dir_owner.get(p, ""), provider_config, priority_base=990,
        ))

    content_lines = [
        "# agent-meta managed — do not edit manually",
        "# Generated by sync.py — provider isolation rules for Gemini CLI",
        "# Three rule modes (Gemini evaluates HIGHER priority values first):",
        "#   hard     read + write denied                    (priority 900+)",
        "#   analysis read allowed, write denied            (priority 880+, never outranks hard)",
        "#   private  read + write denied, always wins       (priority 990+)",
    ]
    content = "\n".join(content_lines) + "\n\n" + "\n\n".join(rule_blocks) + "\n"

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
    if write_checked(target_path, content, log, rel, dry_run=dry_run):
        log.action(
            "WRITE", rel,
            f"provider-isolation ({len(hard_dirs)} hard, "
            f"{len(analysis_dirs)} read-only, {len(private_paths)} private)",
        )
    else:
        log.note_unchanged(rel)


# ---------------------------------------------------------------------------
# Continue: soft rule .continue/rules/provider-isolation.md
# ---------------------------------------------------------------------------

def _sync_continue_isolation(
    project_root: Path,
    hard_dirs: list[str],
    analysis_dirs: list[str],
    private_paths: list[str],
    dir_owner: dict[str, str],
    provider_config: dict,
    log: SyncLog,
    dry_run: bool,
    _provider: str,  # dispatch-table signature; this writer needs no provider data
) -> None:
    """Generate .continue/rules/provider-isolation.md (soft guidance, no native hard block)."""
    target_path = safe_path(project_root, _CONTINUE_ISOLATION_FILE)
    rel = _CONTINUE_ISOLATION_FILE

    def _owned_lines(paths: list[str]) -> list[str]:
        lines = []
        for p in paths:
            provider_name = _isolation_display_name(dir_owner.get(p, ""), provider_config)
            lines.append(f"- `{p.rstrip('/')}` — {provider_name} only")
        return lines

    sections: list[str] = []
    if hard_dirs:
        sections.append(
            "## Hard-blocked (read and write)\n\n"
            "Do not read or write:\n\n" + "\n".join(_owned_lines(hard_dirs))
        )
    if analysis_dirs:
        sections.append(
            "## Analysis exceptions (read-only)\n\n"
            "Reading is allowed only to analyse the foreign provider configuration;\n"
            "writing stays blocked:\n\n" + "\n".join(_owned_lines(analysis_dirs))
        )
    if private_paths:
        sections.append(
            "## Private provider state (never read or write)\n\n"
            "Agent memory and local settings are owner-only state, even below an\n"
            "analysis exception:\n\n" + "\n".join(_owned_lines(private_paths))
        )

    content = (
        "# Provider Isolation\n"
        "\n"
        "This project uses multiple AI providers. Do not read or write files in directories\n"
        "managed by other providers:\n"
        "\n"
        + "\n\n".join(sections) + "\n"
        "\n"
        "Only read files in your own provider directory (`.continue/`) unless explicitly\n"
        "asked by the user to inspect another provider's configuration.\n"
        "\n"
        "<!-- agent-meta managed — do not edit manually -->\n"
    )

    if not dry_run:
        target_path.parent.mkdir(parents=True, exist_ok=True)
    if write_checked(target_path, content, log, rel, dry_run=dry_run):
        log.action(
            "WRITE", rel,
            f"provider-isolation ({len(hard_dirs)} hard, "
            f"{len(analysis_dirs)} read-only, {len(private_paths)} private)",
        )
    else:
        log.note_unchanged(rel)


# ---------------------------------------------------------------------------
# Mechanism dispatch table (config/ai-providers.yaml::isolation-mechanism -> handler)
# ---------------------------------------------------------------------------

_ISOLATION_MECHANISM_HANDLERS = {
    "claude-settings-deny": _sync_claude_isolation,
    _OPENCODE_ISOLATION_MECHANISM: _sync_opencode_isolation,
    "gemini-toml-policy": _sync_gemini_isolation,
    "continue-soft-rule": _sync_continue_isolation,
}
