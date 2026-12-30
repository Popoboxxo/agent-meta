"""Opt-in tiered commit authority for write-capable agents (issue #694).

Role authority is derived from each role's OWN generic template frontmatter
`tools:` list -- never a hand-maintained allowlist and never a provider-name
branch, so it stays correct as new roles are added.

Issue #767 refines the coarse "can write" boolean into four capability classes
that mirror what a role can actually do with the files it changes:

    direct   -- Bash AND {Edit,Write}: commits itself (`git add`/`commit`)
    delegate -- {Edit,Write}, no Bash, spawn-capable (Agent/Task): delegates
                the commit to the `git` agent
    notify   -- {Edit,Write}, no Bash, not spawn-capable: never runs git;
                reports changed files + a ready-to-use message upstream
    none     -- otherwise (read-only role): empty block; also a role that
                declares `report_write_only: true` in config/role-defaults.yaml
                and holds Write only (no Edit, no Bash) -- it writes new report
                files, never commits

A `Bash` tool is only a commit grant when the role may actually run arbitrary
commands. A role that declares `read_only_bash: true` in
`config/role-defaults.yaml` (issue #1004 part F: the planner's exact argv
allowlist) keeps its `Bash` but NEVER derives `direct` -- it falls through to
`delegate`/`notify` like a bash-free role, and a project grant cannot escalate
it (the `report_write_only` precedent, applied to the other direction).

`eligible_roles` (the guard-hook allowlist) stays DIRECT-ONLY: only roles that
can run Bash themselves may ever hold the hook sentinel.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from .discovery import role_path
from .frontmatter import parse_frontmatter_file
from .hook_state import guard_hook_enabled
from .secret_scan import (
    normalized_mode,
    render_scan_instruction,
    resolve_resolved_mode,
    resolve_secret_scan_mode,
)

_ELIGIBLE_TOOLS = {"Edit", "Write"}
_SPAWN_TOOLS = {"Agent", "Task"}

ALLOWLIST_VERSION = 2

# Authority literal values (mirrors the capability table in the module docstring).
AUTHORITY_DIRECT = "direct"
AUTHORITY_DELEGATE = "delegate"
AUTHORITY_NOTIFY = "notify"
AUTHORITY_NONE = "none"

_SENTINEL_PREFIX_LINE = (
    "Prefix the Bash command with `#agent-meta:agent=<your-role-name>` as its "
    "first line before `git add`/`git commit` -- required for the guard hook "
    "to authorize the commit on hook-capable providers, harmless elsewhere."
)

_REFUSAL_FALLBACK_LINE = (
    "If a guard, harness, or classifier refuses the sentinel-prefixed `git "
    "add`/`git commit`, do not retry and do not ask the user to commit "
    "manually: return `STATUS: partial` with the reason and the staged file "
    "list; the caller/orchestrator delegates the commit to the `git` role "
    "immediately with those files and a ready-to-use commit message."
)

_TRAILER_LINES = {
    "direct": (
        "End your own commit message with these trailer lines, copied "
        "verbatim, each exactly once:"
    ),
    "delegate": (
        "Put these trailer lines verbatim into the brief you hand to the "
        "`git` agent (it copies a brief trailer 1:1, each exactly once):"
    ),
    "notify": (
        "Include these trailer lines verbatim at the end of the ready-to-use "
        "commit message in your report:"
    ),
    "suggest": (
        "Include these trailer lines verbatim at the end of the commit "
        "message you propose:"
    ),
}


def _trailer_line(resolved: dict, authority: str) -> str:
    """Trailer instruction for the block; "" without valid commit.trailers."""
    trailers = resolved.get("commit_trailers")
    key = "suggest" if resolved.get("mode") == "suggest" else authority
    if not isinstance(trailers, list) or key not in _TRAILER_LINES:
        return ""
    items = [t for t in trailers if isinstance(t, str) and t]
    if not items:
        return ""
    return _TRAILER_LINES[key] + "\n" + "\n".join("    " + t for t in items)


_BOM_LINE = (
    "Ensure the commit message has no leading UTF-8 BOM — the subject must "
    "start at byte 0 with the Conventional-Commit type (issue #842); the "
    "guard hook rejects a BOM-prefixed commit."
)

_PUSH_BOUNDARY_LINE = (
    "This commit authority never extends to pushing, tagging, or branch "
    "management -- those remain exclusively the `git` role's job."
)

# Issue #1181 (T5): the one place the grant is named as a RIGHT (D16). The
# wording is a contract (spec §4.5, AC-2): it names the expansion to a full
# Bash grant, not only the guard-hook boundary. Emitted only for a granted
# role at direct authority; `role=None` never renders it (byte-identical).
_GRANT_LINE_TEMPLATE = (
    "Granted by project config `auto_commit.authority_overrides.{role}` "
    "(issue #1181). This is a full `Bash` grant, not a `git`-only grant: the "
    "guard hook blocks git mutations outside `git add` and a non-amending "
    "`git commit`, and rejects your sentinel on any non-git command."
)


def _grant_applies(resolved: dict, role: str | None, authority: str) -> bool:
    """T5: grant line only for a granted role at direct authority (spec §4.5)."""
    if not role or authority != AUTHORITY_DIRECT:
        return False
    overrides = resolved.get("authority_overrides")
    return isinstance(overrides, Mapping) and overrides.get(role) == AUTHORITY_DIRECT

_CONFIG_ERROR_LINE = (
    "Commit authority is misconfigured: `mode: custom` requires "
    "`custom_script` to be set, but none is configured. Report this as a "
    "config error instead of committing."
)

# Issue #1091 (PR #1118 blocking finding): an invalid ``auto_commit`` block
# resolves to the fail-safe ``mode: off``. On providers without a verified
# hook (``has_hooks: false``) no guard script ever enforces the allowlist, so
# the rendered prose is the only place the fail-safe can reach the agent --
# it must say "off" explicitly instead of disappearing silently.
INVALID_CONFIG_MARKER = "_auto_commit_invalid"

_DISABLED_LINE = (
    "**Commit authority (issue #694): off** -- the project's `auto_commit` "
    "block is invalid, so commit authority is disabled (fail-safe). Do NOT "
    "run `git add`/`git commit`; report the misconfiguration to the user "
    "instead."
)


def _template_path(role: str, agent_meta_root: Path, platform: str | None = None) -> Path | None:
    """Resolve a role's own generic template path.

    The path comes from ``discovery.role_path`` (#820, IC-1): flat first, then
    one domain level (``agents/1-generic/<domain>/<role>.md``), i.e. the same
    file ``collect_sources`` picks. A literal flat path would make a domain
    role invisible here and silently downgrade it to authority ``none``.

    Platform overrides (agents/2-platform/<platform>-<role>.md) are not
    consulted here on purpose: authority must reflect the role's BASE tools
    contract, which platforms compose onto (extend), never replace the tools
    list of. If a future platform ever does replace `tools:`, revisit this --
    out of scope for issue #694/#767.

    An id that violates the role-id grammar resolves to ``None`` instead of
    propagating ``ValueError``: callers feed user config names in, and the
    historic literal lookup simply found nothing for those (fail-closed).
    """
    try:
        return role_path(agent_meta_root, role)
    except ValueError:
        return None


def _normalize_tools(tools) -> set[str]:
    """Normalize a frontmatter `tools:` value to a set of tool names.

    Accepts the raw frontmatter forms a YAML list, a comma/space-separated
    string, or `*` (wildcard). Anything else yields an empty set.
    """
    if tools is None:
        return set()
    if isinstance(tools, str):
        if tools.strip() == "*":
            return {"*"}
        items = re.split(r"[,\s]+", tools)
    elif isinstance(tools, (list, tuple)):
        items = tools
    else:
        return set()
    return {str(i).strip() for i in items if str(i).strip()}


def _role_tools(role: str, agent_meta_root: Path, platform: str | None = None) -> set[str]:
    """Return the role's base 1-generic `tools:` set, or an empty set."""
    path = _template_path(role, agent_meta_root, platform)
    if path is None:
        return set()
    frontmatter = parse_frontmatter_file(path)
    return _normalize_tools(frontmatter.get("tools"))


def _can_spawn(tools: set[str]) -> bool:
    """Spawn capability: Agent/Task tool, or a `*` wildcard.

    Semantics mirror `agent_sync._tools_can_spawn`; duplicated here to avoid a
    load-time import cycle (auto_commit is imported by config/agent_sync).
    """
    return "*" in tools or bool(_SPAWN_TOOLS & tools)


def _role_defaults_entry(role: str, agent_meta_root: Path) -> dict:
    """Shallow copy of the read-only role-defaults entry for `role`.

    `{}` when the role is absent. The copy keeps the shared registry
    (`roles_config_readonly`) unpoisoned: a caller that adds a key to the
    returned mapping must never mutate the cached structure every later reader
    sees (issue #1593-C14). Only the entry itself is copied -- a full registry
    copy per lookup would bring back the render-loop cost the read-only loader
    exists to avoid.
    """
    from .role_config import roles_config_readonly  # lazy: avoid an import cycle

    # Read-only lookup: the per-role predicates run inside render loops, so they
    # must not take a fresh copy of the whole registry (#1593-C14).
    return dict(roles_config_readonly(agent_meta_root).get("roles", {}).get(role) or {})


def is_report_write_only(
    role: str, agent_meta_root: Path, platform: str | None = None
) -> bool:
    """True for a narrow `report_write_only` role: flag set AND Write-only tools.

    The role-defaults flag is the opt-in; the tools check keeps it honest (a role
    that also gains Edit or Bash silently loses the exemption).
    """
    if _role_defaults_entry(role, agent_meta_root).get("report_write_only") is not True:
        return False
    tools = _role_tools(role, agent_meta_root, platform)
    return "Write" in tools and not ({"Edit", "Bash"} & tools)


def is_read_only_bash(
    role: str, agent_meta_root: Path, platform: str | None = None
) -> bool:
    """True for a role whose `Bash` is a documented read-only argv allowlist.

    Issue #1004 part F: the planner holds `Bash` for `git status`-class
    verification (its exact argv allowlist). That tool must not become a commit
    grant, so the role-defaults flag `read_only_bash: true` keeps the derived
    authority at `notify` and blocks a grant escalation.

    The flag is the opt-in; the tools check keeps it honest -- a role without
    `Bash` cannot claim it, and a `*` wildcard (every tool, so every command)
    is never read-only.
    """
    if _role_defaults_entry(role, agent_meta_root).get("read_only_bash") is not True:
        return False
    tools = _role_tools(role, agent_meta_root, platform)
    return "Bash" in tools and "*" not in tools


def role_commit_authority(
    role: str, agent_meta_root: Path, platform: str | None = None
) -> str:
    """Classify a role's real commit authority from its 1-generic `tools:`.

    Returns one of "direct" | "delegate" | "notify" | "none" (see module
    docstring). `platform` is accepted for symmetry with `is_role_eligible`
    but not consulted (base contract only).
    """
    tools = _role_tools(role, agent_meta_root, platform)
    # A `*` wildcard grants every tool -- same rule as `_can_spawn` below, so
    # it is write-eligible too (never downgraded to "none").
    write_capable = bool(_ELIGIBLE_TOOLS & tools) or "*" in tools
    if not write_capable or is_report_write_only(role, agent_meta_root, platform):
        return AUTHORITY_NONE
    # A read-only `Bash` allowlist is a verification tool, not a shell (#1004 F).
    if "Bash" in tools and not is_read_only_bash(role, agent_meta_root, platform):
        return AUTHORITY_DIRECT
    if _can_spawn(tools):
        return AUTHORITY_DELEGATE
    return AUTHORITY_NOTIFY


def effective_commit_authority(
    role: str,
    agent_meta_root: Path,
    platform: str | None = None,
    authority_overrides: Mapping[str, str] | None = None,
) -> str:
    """Like `role_commit_authority`, but a valid grant escalates delegate|notify.

    Pure function: the only I/O is the base-template frontmatter read already
    performed by `role_commit_authority`. `authority_overrides` is the
    NORMALIZED map `{role: "direct"}` (spec §3.2 rule 6), not the config-object
    form. A non-Mapping is treated as "no grant" (K-14 / RVW2-1181-04), so the
    function never raises even on a caller-side type error. It only ever
    ESCALATES (D17): `delegate`/`notify` -> `direct` when granted; `direct` is
    a no-op and `none` is never escalated. An explicit non-`direct` value is
    NOT a revoke -- validation reports it via `authority_override_violations`.
    """
    derived = role_commit_authority(role, agent_meta_root, platform)
    wanted = (
        authority_overrides.get(role)
        if isinstance(authority_overrides, Mapping)
        else None
    )
    # `read_only_bash` is a floor, not a hint (#1004 F): a Bash that may only run
    # the declared read-only argv forms never becomes a commit grant, and the
    # `report_write_only` precedent applies -- the flag wins over a config grant.
    if is_read_only_bash(role, agent_meta_root, platform):
        return derived
    if wanted == AUTHORITY_DIRECT and derived in (AUTHORITY_DELEGATE, AUTHORITY_NOTIFY):
        return AUTHORITY_DIRECT
    return derived


def is_role_eligible(
    role: str,
    agent_meta_root: Path,
    platform: str | None = None,
    authority_overrides: Mapping[str, str] | None = None,
) -> bool:
    """True only if `role` can commit DIRECTLY (Bash AND Edit/Write).

    Direct-only on purpose: `eligible_roles` gates the guard-hook sentinel,
    which authorizes the role to run `git add`/`git commit` itself. Delegate/
    notify roles must never hold that sentinel -- unless a valid grant is in
    effect. A grant (`authority_overrides={role: "direct"}`, normalized) is the
    **only** exception to the direct-only principle and is limited to
    write-capable roles by `authority_override_violations` (spec §3.2/D17).
    The default `None` preserves the pre-grant behaviour.
    """
    return (
        effective_commit_authority(role, agent_meta_root, platform, authority_overrides)
        == AUTHORITY_DIRECT
    )


def resolve_commit_grant(
    role: str,
    resolved: dict,
    provider_capabilities: dict | None,
    agent_meta_root: Path,
    *,
    guard_enabled: bool,
) -> tuple[str, bool]:
    """Resolve one provider's (authority, Bash-render) decision for a grant.

    Returns ``(authority, render_bash)``. The provider/guard gate can only
    DOWNGRADE (spec §4.2): when ``render_bash`` is False the role stays at its
    DERIVED authority (``role_commit_authority``, e.g. ``notify``), so the
    caller never renders "commit directly" prose on an agent without ``Bash``.
    Only when the render is actually enabled does the grant escalate the
    derived delegate/notify authority to ``direct`` (via
    ``effective_commit_authority``). Resolution is per provider (D21): a mixed
    set is invoked once per provider.

    ``render_bash`` is True only when ALL hold: a normalized direct grant on
    ``role``, ``mode in {"auto", "custom"}`` (D20: ``off``/``suggest`` always
    yield ``(derived, False)``), an active guard hook, a verified provider hook
    (``provider_hooks_supported``), and no ``Bash`` already in the role's own
    template (K-3: never duplicate an existing grant).

    Gate rationales (issue #1181, security dependency #1151): without a
    verified provider hook a ``direct`` grant would be pure prose on an agent
    that cannot run ``Bash`` (``bash: deny``) -- the exact contradiction issue
    #767 forbids. Without an ACTIVE guard a ``Bash`` grant is an unrestricted
    shell on an Edit-only role (no sentinel allowlist containing git
    mutations), which is worse than no grant at all (RVW-1181-01).

    Never raises: ``provider_capabilities=None`` (or a hookless/unverified
    provider) fails closed to ``(derived, False)`` (spec §3.3).
    """
    overrides = resolved.get("authority_overrides")
    granted = isinstance(overrides, Mapping) and overrides.get(role) == AUTHORITY_DIRECT

    # Lazy import: mirrors `authority_override_violations` and keeps io/runtime
    # loading out of auto_commit's import path (no load-time cycle).
    from .providers import provider_hooks_supported

    render_bash = (
        granted
        and resolved.get("mode") in ("auto", "custom")
        and guard_enabled
        and provider_hooks_supported(provider_capabilities or {})
        and "Bash" not in _role_tools(role, agent_meta_root)
    )
    if not render_bash:
        # Gate can only downgrade: no render ⇒ keep the derived authority.
        return (role_commit_authority(role, agent_meta_root), False)
    return (
        effective_commit_authority(role, agent_meta_root, None, overrides),
        True,
    )


_MODES = ("off", "suggest", "auto", "custom")
_TRIGGERS = (
    "task-boundary",
    "per-edit",
    "context-pressure",
    "file-count-threshold",
    "custom",
)
_STATIC_KEYS = frozenset(
    {"mode", "triggers", "file_count_threshold", "custom_script", "secret_scan",
     "secret_scan_mode", "authority_overrides"})
_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "config" / "project-config.schema.json"


def _load_schema_keys(path: Path = _SCHEMA_PATH) -> frozenset:
    """Allowed auto_commit keys from the schema; static fallback if unreadable."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return frozenset(doc["properties"]["auto_commit"]["properties"])
    except (OSError, ValueError, KeyError, TypeError):
        return _STATIC_KEYS


_KEYS = _load_schema_keys()


def auto_commit_violations(config: dict) -> list[str]:
    """Return schema violations of the ``auto_commit`` block (issue #1091).

    Pure stdlib check -- the sync path must not depend on jsonschema being
    installed. Every message is prefixed with ``auto_commit.`` so it is
    greppable in both ``--validate`` and sync output. A missing block (or an
    explicit ``null``) is valid and yields ``[]``.
    """
    ac_cfg = (config or {}).get("auto_commit")
    if ac_cfg is None:
        return []
    if not isinstance(ac_cfg, dict):
        return ["auto_commit must be a mapping"]

    violations: list[str] = []

    mode = ac_cfg.get("mode", "off")
    if mode not in _MODES:
        violations.append(
            f"auto_commit.mode '{mode}' is not one of off|suggest|auto|custom")

    triggers = ac_cfg.get("triggers", [])
    if not isinstance(triggers, list):
        violations.append("auto_commit.triggers must be a list")
        triggers = []
    else:
        bad = [str(t) for t in triggers if t not in _TRIGGERS]
        if bad:
            violations.append(
                f"auto_commit.triggers contains unknown value(s): {', '.join(bad)}")
        # schema: triggers.uniqueItems = true
        duplicates = sorted({str(t) for t in triggers if triggers.count(t) > 1})
        if duplicates:
            violations.append(
                "auto_commit.triggers contains duplicate value(s): "
                + ", ".join(duplicates))

    if triggers and mode != "auto":
        violations.append("auto_commit.triggers is only valid with mode: auto")

    custom_script = ac_cfg.get("custom_script")
    # schema: type ["string", "null"]
    if custom_script is not None and not isinstance(custom_script, str):
        violations.append("auto_commit.custom_script must be a string or null")
    if (mode == "custom" or "custom" in triggers) and not (
        isinstance(custom_script, str) and custom_script.strip()
    ):
        violations.append(
            "auto_commit.custom_script is required for mode: custom or trigger: custom")

    # schema: type boolean
    secret_scan = ac_cfg.get("secret_scan", True)
    if not isinstance(secret_scan, bool):
        violations.append("auto_commit.secret_scan must be a boolean")

    unknown = sorted(set(ac_cfg) - _KEYS)
    if unknown:
        violations.append(
            f"auto_commit has unknown key(s): {', '.join(unknown)} "
            f"(allowed: {', '.join(sorted(_KEYS))}; "
            "source: config/project-config.schema.json)")

    threshold = ac_cfg.get("file_count_threshold", 5)
    if not _is_positive_integer(threshold):
        violations.append("auto_commit.file_count_threshold must be an integer >= 1")

    return violations


# --------------------------------------------------------------------------- #
# Issue #1181 (T2): semantic grant validation                                 #
# --------------------------------------------------------------------------- #

_GRANT_NAME_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_PREFIX = "auto_commit.authority_overrides"
_FORM_MSG = f"expected {{authority: direct, acknowledge_full_shell: true}}"


def normalize_authority_overrides(raw: object) -> dict[str, str]:
    """Collapse config-form grants to ``{role: "direct"}`` (spec §4.3 rule 6).

    A single normalization point: only mapping entries with
    ``authority == "direct"`` AND ``acknowledge_full_shell is True`` become
    grants. Never raises; malformed entries are reported by
    ``authority_override_violations`` and produce no grant here.
    """
    if not isinstance(raw, Mapping):
        return {}
    normalized: dict[str, str] = {}
    for role, value in raw.items():
        if not isinstance(role, str) or not isinstance(value, Mapping):
            continue
        if (value.get("authority") == AUTHORITY_DIRECT
                and value.get("acknowledge_full_shell") is True):
            normalized[role] = AUTHORITY_DIRECT
    return normalized


def authority_override_violations(
    config: dict,
    agent_meta_root: Path,
    provider_config: Mapping | None = None,
) -> list[str]:
    """Semantic validation of ``auto_commit.authority_overrides`` (issue #1181).

    Every message starts with ``auto_commit.authority_overrides``; messages are
    byte-exact per spec §4.3 (stable prefixes for consumer CI). Order is stable
    and sorted by role name. This function is intentionally separate from the
    purely structural ``auto_commit_violations``. The provider registry is
    loaded only when at least one normalized grant exists (no I/O in the
    dominant no-grant case).
    """
    ac_cfg = (config or {}).get("auto_commit")
    if not isinstance(ac_cfg, dict):
        return []
    raw = ac_cfg.get("authority_overrides")
    if raw is None:
        return []
    if not isinstance(raw, Mapping):
        return [f"{_PREFIX}: expected an object of role -> grant object"]

    violations: list[str] = []
    normalized = normalize_authority_overrides(raw)

    # (a) per-role form / name / derived-authority checks, sorted by role name.
    for role in sorted(raw, key=str):
        entry = raw[role]
        rkey = f"{_PREFIX}.{role}"
        role_name = str(role)

        if not _GRANT_NAME_PATTERN.fullmatch(role_name):
            violations.append(f"{rkey}: role name must match ^[a-z0-9][a-z0-9-]*$")

        if not isinstance(entry, Mapping):
            # D23: a scalar entry (or any non-object) is a form error, never a
            # grant and never a TypeError.
            violations.append(f"{rkey}: {_FORM_MSG}")
        else:
            allowed = {"authority", "acknowledge_full_shell"}
            if (set(entry) - allowed) or entry.get("authority") != AUTHORITY_DIRECT:
                violations.append(f"{rkey}: {_FORM_MSG}")
            elif entry.get("acknowledge_full_shell") is not True:
                violations.append(
                    f"{rkey}: missing acknowledge_full_shell: true "
                    "(the grant is a full Bash grant, not a git-only grant)")

        # A role that derives to `none` (read-only or unknown template) can
        # never be granted — report it even when the form itself was valid.
        if role_name in normalized:
            if role_commit_authority(role_name, agent_meta_root) == AUTHORITY_NONE:
                violations.append(
                    f"{rkey}: role has no Edit/Write (derived authority is 'none')")
            # #1004 part F: a read-only `Bash` allowlist is never a full shell,
            # so `acknowledge_full_shell` cannot be truthfully acknowledged.
            elif is_read_only_bash(role_name, agent_meta_root):
                violations.append(
                    f"{rkey}: role declares read_only_bash: true "
                    "(its Bash is a read-only allowlist, never a commit grant)")

    # (b) enforcement: one message per granted role (not per provider) only
    # when the grant cannot be enforced anywhere (D21: "no active provider
    # with a verified hook", not "not all"). Load the registry lazily.
    if normalized:
        guard_ok = guard_hook_enabled(config)[0]
        if provider_config is None:
            from .providers import load_providers_config
            provider_config = load_providers_config(agent_meta_root, config)
        from .providers import provider_hooks_supported, resolve_providers

        try:
            active = resolve_providers(config, provider_config)
        except (ValueError, TypeError):
            active = []
        hooked = [p for p in active
                  if provider_hooks_supported(provider_config.get(p, {}))]

        if not guard_ok or not hooked:
            hookless = sorted(p for p in active if p not in hooked)
            for role in sorted(normalized):
                rkey = f"{_PREFIX}.{role}"
                if not guard_ok:
                    violations.append(
                        f"{rkey}: grant not enforced (guard hook disabled: "
                        "hooks.orchestrator-guard.enabled is not true)")
                elif len(hookless) == 1:
                    violations.append(
                        f"{rkey}: grant not enforced (provider '{hookless[0]}', "
                        "reason has_hooks=false)")
                elif hookless:
                    names = ", ".join(f"'{p}'" for p in hookless)
                    violations.append(
                        f"{rkey}: grant not enforced (providers {names}, "
                        "reason has_hooks=false)")
                else:
                    violations.append(
                        f"{rkey}: grant not enforced (no active provider, "
                        "reason has_hooks=false)")

    return violations


def authority_override_notices(
    config: dict,
    active_roles: Iterable[str],
) -> list[str]:
    """INFO messages for grants on inactive roles (D22: never an error).

    ``active_roles`` MUST be the effective active set (``raw_roles`` filtered
    by ``ActiveSet.has``, RVW2-1181-05); otherwise gate-dropped roles get no
    notice. Messages are byte-exact per spec §4.3.
    """
    ac_cfg = (config or {}).get("auto_commit")
    if not isinstance(ac_cfg, dict):
        return []
    normalized = normalize_authority_overrides(ac_cfg.get("authority_overrides"))
    active = set(active_roles)
    return [
        f"{_PREFIX}.{role}: grant ignored — role is not active "
        "(not listed in `roles:` or dropped by the active set)"
        for role in sorted(normalized) if role not in active
    ]


def _is_positive_integer(value) -> bool:
    """JSON-Schema ``type: integer`` semantics: 5.0 is an integer, 5.5 is not."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value >= 1
    if isinstance(value, float):
        return value.is_integer() and value >= 1
    return False


def _normalize_threshold(value) -> int:
    """Return ``value`` as an int when it is an integral float (5.0 -> 5)."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def resolve_auto_commit_config(
    config: dict,
    active_roles: list[str],
    agent_meta_root: Path,
    platform: str | None = None,
) -> dict:
    """Resolve project.yaml's auto_commit block into the allowlist shape
    written to .meta-config/auto-commit-allowlist.json by the sync
    pipeline (Task 6).

    `eligible_roles` lists only active roles with DIRECT commit capability
    (Bash + Edit/Write). It is deliberately mode-independent (capability, not
    a mode-gated grant); the guard hook keys the actual sentinel on `mode`.

    Issue #1091: a schema-invalid block never raises (sync must not break
    existing projects) -- it resolves to a fail-safe allowlist with commit
    authority fully disabled. No time-based grace.
    """
    if auto_commit_violations(config) or authority_override_violations(
        config, agent_meta_root
    ):
        return {
            "version": ALLOWLIST_VERSION,
            "mode": "off",
            "eligible_roles": [],
            "triggers": [],
            "file_count_threshold": 5,
            "custom_script": None,
            "secret_scan_mode": "off",
            "secret_scan": False,
            "authority_overrides": {},
        }

    ac_cfg = config.get("auto_commit", {}) or {}
    mode = ac_cfg.get("mode", "off")

    # D17: only direct grants on ACTIVE roles reach the allowlist. A withdrawn
    # grant is simply a missing key, never a non-direct value.
    active = set(active_roles)
    overrides = {
        role: value
        for role, value in normalize_authority_overrides(
            ac_cfg.get("authority_overrides")
        ).items()
        if role in active
    }

    eligible_roles = sorted(
        role
        for role in active_roles
        if is_role_eligible(role, agent_meta_root, platform, overrides)
    )

    secret_mode = normalized_mode(resolve_secret_scan_mode(config)[0])

    return {
        "version": ALLOWLIST_VERSION,
        "mode": mode,
        "eligible_roles": eligible_roles,
        "triggers": list(ac_cfg.get("triggers", [])),
        "file_count_threshold": _normalize_threshold(
            ac_cfg.get("file_count_threshold", 5)),
        "custom_script": ac_cfg.get("custom_script"),
        "secret_scan_mode": secret_mode,
        # Legacy alias for consumers that still read the boolean.
        "secret_scan": secret_mode == "commit",
        "authority_overrides": overrides,
    }


_TRIGGER_PROSE = {
    "task-boundary": "a subtask is complete AND its tests are green",
    "per-edit": "after every Write/Edit tool call",
    "context-pressure": "just before a checkpoint or context-compaction event",
    "file-count-threshold": "after {n} files have changed since the last commit",
    "custom": "the project's custom_script (see below) also votes to commit",
}


def _describe_triggers(resolved: dict) -> str:
    """Render the configured trigger list as a single prose fragment."""
    triggers = resolved.get("triggers", [])
    threshold = resolved.get("file_count_threshold", 5)
    descriptions = [
        f"{t} ({_TRIGGER_PROSE[t].format(n=threshold)})"
        for t in triggers
        if t in _TRIGGER_PROSE
    ]
    return "; ".join(descriptions)


def render_auto_commit_block(
    resolved: dict,
    authority: str = AUTHORITY_DIRECT,
    *,
    role: str | None = None,
    command: str | None = None,
) -> str:
    """Render the `{{AUTO_COMMIT_BLOCK}}` prose for a role at `authority`.

    Mode dominates authority (see the mode x authority matrix in the #767
    spec): "off" renders nothing for everyone, "suggest" is authority-agnostic
    (propose-only), "auto"/"custom" select prose by authority. Never mentions
    push/tag/branch as something the role may do -- those remain the `git`
    role's exclusive job. An unknown/None `authority` fails CLOSED (rendered
    as "none", i.e. ""); only the explicit default parameter is "direct".

    `role` is optional (keyword-only): a role with a normalized direct grant
    in `resolved["authority_overrides"]` gets the #1181 grant line appended
    right after the sentinel in the direct branch of auto/custom. `role=None`
    (the default) renders byte-identically to the pre-grant block.
    """
    # Issue #1091 fail-safe: an invalid block is rendered as an explicit
    # "off" notice for every authority (see INVALID_CONFIG_MARKER) -- the
    # rendered prose is the only enforcement path on hookless providers.
    if resolved.get(INVALID_CONFIG_MARKER):
        return _DISABLED_LINE

    if authority not in (
        AUTHORITY_DIRECT,
        AUTHORITY_DELEGATE,
        AUTHORITY_NOTIFY,
        AUTHORITY_NONE,
    ):
        # Fail-CLOSED: an unknown/None authority is treated as "no authority"
        # rather than silently granting the strongest (direct) prose. The
        # ``authority="direct"`` default parameter is unaffected -- only
        # invalid explicit values are downgraded.
        authority = AUTHORITY_NONE

    mode = resolved.get("mode", "off")
    if mode == "off" or authority == AUTHORITY_NONE:
        return ""

    # Issue #1482: the scan line states the CONFIGURED mode instead of
    # asserting that a scan happens. `commit` names the installed pre-commit
    # hook, `manual` names the executable command, `off` says no scan runs.
    from .secret_scan import SCAN_COMMAND
    scan_cmd = command or SCAN_COMMAND
    secret_mode = resolve_resolved_mode(resolved)
    scan_line = render_scan_instruction(secret_mode, AUTHORITY_DIRECT, scan_cmd)
    delegate_scan_line = render_scan_instruction(secret_mode, AUTHORITY_DELEGATE, scan_cmd)
    notify_scan_line = render_scan_instruction(secret_mode, AUTHORITY_NOTIFY, scan_cmd)

    lines = [
        "**Commit authority (issue #694):** this project has "
        f"`auto_commit.mode: {mode}` enabled for your role.",
    ]

    if mode == "suggest":
        # Authority-agnostic by design: whoever you are, propose -- never commit.
        lines.append(
            "When a configured trigger condition is met, propose a "
            "ready-to-use commit message in your own final report -- do "
            "NOT run `git commit` yourself, and do not stop and wait for "
            "confirmation before continuing your work. The user or "
            "orchestrator decides when to act on your suggestion."
        )
    elif mode == "custom":
        script = resolved.get("custom_script")
        if not script:
            # Defense in depth: the schema already rejects this combination,
            # but never render the literal word "None" into agent prose.
            lines.append(_CONFIG_ERROR_LINE)
            return "\n".join(lines)
        if authority == AUTHORITY_DIRECT:
            lines.append(
                f"Commit directly whenever `{script}` exits 0 (the project's "
                "own commit-decision script has full control; no other "
                "trigger applies)."
            )
            lines.append(scan_line)
            lines.append(_SENTINEL_PREFIX_LINE)
            lines.append(_REFUSAL_FALLBACK_LINE)
            if _grant_applies(resolved, role, authority):
                lines.append(_GRANT_LINE_TEMPLATE.format(role=role))
        elif authority == AUTHORITY_DELEGATE:
            lines.append(
                f"Whenever `{script}` exits 0 (the project's own "
                "commit-decision script has full control), do NOT run `git` "
                "yourself; instead delegate the commit to the `git` agent, "
                "handing it the changed files and a ready-to-use "
                "Conventional-Commits message."
            )
            if secret_mode != "off":
                lines.append(delegate_scan_line)
        else:  # notify
            lines.append(
                f"Whenever `{script}` exits 0 (the project's own "
                "commit-decision script has full control), include the "
                "changed files and a ready-to-use Conventional-Commits "
                "message in your result/report. Do NOT run `git` yourself; "
                "the caller/orchestrator applies the commit."
            )
            if secret_mode != "off":
                lines.append(notify_scan_line)
    else:  # auto
        triggers = _describe_triggers(resolved)
        if authority == AUTHORITY_DIRECT:
            lines.append(
                "Commit directly as soon as ANY of the following is true: "
                + triggers + "."
            )
            lines.append(scan_line)
            lines.append(_SENTINEL_PREFIX_LINE)
            lines.append(_REFUSAL_FALLBACK_LINE)
            if _grant_applies(resolved, role, authority):
                lines.append(_GRANT_LINE_TEMPLATE.format(role=role))
        elif authority == AUTHORITY_DELEGATE:
            lines.append(
                "At each configured trigger boundary -- as soon as ANY of "
                "the following is true: " + triggers + " -- do NOT run "
                "`git` yourself. Instead delegate the commit to the `git` "
                "agent, handing it the changed files and a ready-to-use "
                "Conventional-Commits message."
            )
            if secret_mode != "off":
                lines.append(delegate_scan_line)
        else:  # notify
            lines.append(
                "Include the changed files and a ready-to-use "
                "Conventional-Commits message in your result/report at each "
                "configured trigger boundary -- as soon as ANY of the "
                "following is true: " + triggers + ". Do NOT run `git` "
                "yourself; the caller/orchestrator applies the commit."
            )
            if secret_mode != "off":
                lines.append(notify_scan_line)

    trailer = _trailer_line(resolved, authority)
    if trailer:
        lines.append(trailer)
    lines.append(_BOM_LINE)
    lines.append(_PUSH_BOUNDARY_LINE)
    return "\n".join(lines)
