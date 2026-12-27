"""Provider Abstraction Layer — Delegation Syntax Engine.

Lädt config/delegation-syntax.yaml und substituiert abstrakte
{{PAL_*}} Platzhalter in Templates durch provider-spezifische Syntax.

Usage:
    from scripts.lib.delegation_syntax import DelegationSyntaxEngine

    engine = DelegationSyntaxEngine()
    processed = engine.apply(content, provider="Gemini")
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .errors import SyncError
from .io import load_yaml_cached
from .roles import (
    _TIER_SEQUENCE,
    _active_preset_data,
    _framework_preset_fallback_blocked,
    apply_model_format,
    has_routing_effective_tiers,
    resolve_local_delegation,
    resolve_model,
    resolve_model_collectors,
    resolve_routing_scope,
)

#: P3 instance identity fields (AC-11). Every field is optional at every N;
#: at N>1 the four together form the audit record
#: ``{orchestrator_id, scope_id, spawned_by, spawned_at}``. The dispatch
#: target stays the plain role name — the identity never becomes a suffix.
INSTANCE_IDENTITY_FIELDS: tuple[str, ...] = (
    "orchestrator_id",
    "scope_id",
    "spawned_by",
    "spawned_at",
)

#: The one instance-identity grammar (D6/IC-10), mirrored from
#: ``topology.ORCHESTRATOR_ID_RE`` for the stdlib-only error text.
_INSTANCE_ID_GRAMMAR = "[a-z0-9][a-z0-9._-]{0,39}"

# Known A2A schemas shipped with agent-meta (relative to repo root).
# These paths are intentionally relative so they remain valid when the repo is
# used as a Git submodule embedded inside another project.
_SCHEMA_PATHS: dict[str, str] = {
    "a2a-handoff": "schemas/a2a-handoff.schema.json",
    "task-spec": "schemas/handoffs/task-spec.schema.json",
}

# Required fields in an A2A envelope (mirrors a2a-handoff.schema.json).
# Maintained here as a fast stdlib-only check — no jsonschema dependency needed.
_A2A_REQUIRED_FIELDS: tuple[str, ...] = (
    "protocol_version",
    "handoff_id",
    "source_agent",
    "target_agent",
    "payload",
    "delegation_depth",
)

# Fallback policy when config/role-defaults.yaml has no tier-override-policy
# block (issue #346): these roles must never be DOWNGRADED via the optional
# payload.tier_override envelope field. Config always wins over this default.
_DEFAULT_SECURITY_CRITICAL_ROLES: frozenset[str] = frozenset(
    {"security-auditor", "code-reviewer"}
)

# Known FANOUT dispatch mechanisms (issue #265). Config NAMES a mechanism
# (config/provider-capabilities.yaml: fanout_mechanism) — Python validates the
# key and gates generation on it, never on a provider name (provider-agnostic
# policy; same pattern as hook_protocol / isolation-mechanism).
#   native-batch         all dispatch tool-calls in one response; harness runs
#                        them in parallel; turn returns when all complete
#   tool-mediated        explicit collect step via a named harness tool
#   swarm                one tool call fans out N items, aggregated report
#   background-report    all calls in one response are dispatched in parallel,
#                        but collection is report-based (later messages), not a
#                        barrier (issue #1426; OpenCode v2.4.2, spike S-O2)
#   sequential-fallback  no verified parallelism — FANOUT renders sequentially
FANOUT_MECHANISMS: frozenset[str] = frozenset(
    {
        "native-batch",
        "tool-mediated",
        "swarm",
        "background-report",
        "sequential-fallback",
    }
)

# Mechanisms that actually dispatch in parallel (i.e. an async FANOUT exists).
_ASYNC_FANOUT_MECHANISMS: frozenset[str] = FANOUT_MECHANISMS - {"sequential-fallback"}

# Exhaustive barrier decision per mechanism — single source of truth
# (issue #265/#1426), consumed by the post-sync drift check in
# consistency/fanout_contracts.py. A MAPPING, not a derived set: every
# mechanism carries an EXPLICIT True/False, so a mechanism added to
# FANOUT_MECHANISMS cannot inherit a silent default that flips the failure
# direction from fail-closed to fail-open.
#   True   all N outcomes arrive as tool data before generation continues
#   False  report-based collection, or no parallel collection at all
# Deliberately NOT derived from _ASYNC_FANOUT_MECHANISMS: "async ⇒ barrier" is
# exactly what #1426 disproves — ``background-report`` dispatches in parallel
# but collects each result as a later message.
_BARRIER_EXPECTATION: dict[str, bool] = {
    "native-batch": True,
    "tool-mediated": True,
    "swarm": True,
    "background-report": False,
    "sequential-fallback": False,
}


def _assert_barrier_expectation_exhaustive() -> None:
    """Import-time invariant: the mapping equals FANOUT_MECHANISMS exactly.

    A mechanism added without an explicit True/False decision — or a stale
    expectation for a removed one — is framework drift. Raising at import keeps
    it loud and early instead of letting :func:`expects_barrier_collect` invent
    a default for an undecided key.
    """
    missing = FANOUT_MECHANISMS - set(_BARRIER_EXPECTATION)
    unknown = set(_BARRIER_EXPECTATION) - FANOUT_MECHANISMS
    if missing or unknown:
        raise RuntimeError(
            "_BARRIER_EXPECTATION must cover FANOUT_MECHANISMS exactly: "
            f"missing={sorted(missing)}, unknown={sorted(unknown)} — declare an "
            "explicit True/False barrier decision for every mechanism"
        )


_assert_barrier_expectation_exhaustive()


def has_async_fanout_mechanism(mechanism: str | None) -> bool:
    """True when *mechanism* dispatches a FANOUT in parallel.

    Pure function over the mechanism key (the engine method
    :meth:`DelegationSyntaxEngine.has_async_fanout` resolves the provider
    capability first). ``None`` (no mapping) is fail-closed ``False``.
    """
    return mechanism in _ASYNC_FANOUT_MECHANISMS


def expects_barrier_collect(mechanism: str | None) -> bool:
    """True when *mechanism* collects its results at a true BARRIER.

    Looks the answer up in :data:`_BARRIER_EXPECTATION` (exhaustive over
    :data:`FANOUT_MECHANISMS`). ``False`` for ``background-report`` (parallel
    dispatch, report-based collection) and for ``sequential-fallback``;
    ``None`` (no mapping) is fail-closed ``False`` — same as
    :func:`has_async_fanout_mechanism`.

    Raises:
        ValueError: for a mechanism key that has no explicit barrier decision
            — never a silent default, so a new mechanism cannot slip through
            the async set while quietly demanding ``barrier_collect: false``.
    """
    if mechanism is None:
        return False
    try:
        return _BARRIER_EXPECTATION[mechanism]
    except KeyError:
        raise ValueError(
            f"Unknown fanout mechanism {mechanism!r} has no barrier expectation "
            f"— declare it in _BARRIER_EXPECTATION (known: "
            f"{', '.join(sorted(_BARRIER_EXPECTATION))})"
        ) from None


def _is_iso_datetime(value: str) -> bool:
    """True when *value* parses as ISO 8601 (``Z`` accepted, Python 3.9-safe)."""
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _default_t_size_limit() -> int:
    """Return the framework default ``payload.t`` ceiling.

    Imported lazily to avoid the ``config → agents → delegation_syntax`` import
    cycle (``config`` imports ``agents``, which imports this module).
    """
    from .config import DEFAULT_A2A_T_SIZE_LIMIT

    return DEFAULT_A2A_T_SIZE_LIMIT


def _iter_payload_task_lines(payload: Any):
    """Yield ``(field_path, t)`` for both IPayload shapes.

    Covers the single-object form (``payload.t``) and the FANOUT batch form
    (``payload[<index>].t`` per entry). Non-dict entries and missing ``t`` are
    skipped — their structure is the schema validator's concern.
    """
    if isinstance(payload, dict):
        yield "payload.t", payload.get("t")
    elif isinstance(payload, list):
        for idx, entry in enumerate(payload):
            if isinstance(entry, dict):
                yield f"payload[{idx}].t", entry.get("t")


def _iter_payload_entries(payload: Any):
    """Yield ``(field_path, entry)`` for both IPayload shapes.

    Covers the single-object form (``payload``) and the FANOUT batch form
    (``payload[<index>]`` per entry). Non-dict entries are skipped — their
    structure is the schema validator's concern.
    """
    if isinstance(payload, dict):
        yield "payload", payload
    elif isinstance(payload, list):
        for idx, entry in enumerate(payload):
            if isinstance(entry, dict):
                yield f"payload[{idx}]", entry


class DelegationSyntaxEngine:
    """Substitutes abstract delegation placeholders with provider-specific syntax.

    ## Placeholder taxonomy

    This engine handles exclusively **build-time** PAL_* placeholders — they are
    resolved during `sync.py` and replaced with provider-specific syntax strings
    (e.g. native tool-call syntax, YAML text blocks).

    **Runtime placeholders** such as ``<agent-name>`` and ``<task-description>``
    are intentionally NOT handled here.  They are filled in by the LLM at runtime
    when it constructs an actual delegation call.  Using ``{{double-braces}}``
    for these tokens is explicitly avoided: the LLM interprets curly-brace syntax
    as unresolved sync.py placeholders and refuses to delegate (Issue #277 root
    cause).  The angle-bracket convention (``<agent-name>``) signals a
    human-readable slot that the LLM is expected to fill with a concrete value.

    See also: docs/conclusions/conclusions-2026-06-12.md for the historical
    rationale behind this split.

    ## A2A schema integration

    The PAL_HANDOFF placeholder, once substituted, injects provider-specific
    envelope syntax into templates.  The canonical schema for these envelopes is
    ``schemas/a2a-handoff.schema.json`` (repo root).

    Use :meth:`get_schema_ref` to obtain the relative path to a named schema and
    :meth:`validate_envelope` for a lightweight required-fields check that works
    without any third-party dependencies.  Full JSON Schema validation (if
    ``jsonschema`` is installed) is available via :meth:`validate_envelope` as
    well — it degrades gracefully when the library is absent.

    See also: docs/concepts/a2a-handoff-protocol.md for architecture rationale.
    """

    PLACEHOLDERS: dict[str, str] = {  # noqa: RUF012
        "PAL_DELEGATE": "delegate",
        "PAL_FANOUT": "fanout",
        "PAL_PARALLEL_GROUP": "parallel_group",
        "PAL_FALLBACK": "fallback",
        "PAL_TOOL_PREAMBLE": "tool_preamble",
        "PAL_PARALLEL_PATTERN": "parallel_pattern",
        "PAL_HANDOFF": "handoff",
        # Issue #1344: capability-gated template text. Each key is defined per
        # provider in delegation-syntax.yaml; absent keys evaluate to empty, so
        # only the provider that declares them (Opencode) renders its branch.
        "PAL_DISPATCH_REJECT_CALL": "dispatch_reject_call",
        "PAL_ROUTE_SOURCE_PHRASE": "route_source_phrase",
        "PAL_FAIL_CLOSED_DISPATCH": "fail_closed_dispatch",
        # OMR-11 (IC-7): the runtime model slot of the dispatch expression.
        # The caller (agent_sync) gates it by role and effective capability and
        # passes the provider-agnostic runtime hint via ``apply(model_slot=...)``;
        # the provider's ``model_slot`` entry declares the syntax shape.
        "PAL_MODEL_SLOT": "model_slot",
        # Progress-report variant of the checkpointing snippet (#1279): the
        # expanded BARRIER/CLI/progress-file prose is declared only by
        # Opencode; every other provider keeps the pre-#1279 baseline text.
        # Two complementary keys because PAL has no {{else}}.
        "PAL_PROGRESS_REPORT": "progress_report",
        "PAL_PROGRESS_REPORT_BASELINE": "progress_report_baseline",
    }

    def __init__(self, config_dir: Path | None = None) -> None:
        if config_dir is None:
            config_dir = Path(__file__).parent.parent.parent / "config"
        self.config_dir = config_dir
        self._syntax_registry: dict[str, Any] | None = None
        self._capabilities_registry: dict[str, Any] | None = None
        self._tier_presets: dict[str, Any] | None = None
        self._role_defaults: dict[str, Any] | None = None

    # ------------------------------------------------------------------
    # Internal registries
    # ------------------------------------------------------------------

    @property
    def syntax_registry(self) -> dict[str, Any]:
        if self._syntax_registry is None:
            # Canonical single-file loader (Issue #479), fail-soft: absent or
            # malformed registry yields {} — same as the former hand-rolled
            # loader (FileNotFoundError/yaml.YAMLError → {}).
            self._syntax_registry = load_yaml_cached(
                self.config_dir / "delegation-syntax.yaml",
                on_error="default",
                default={},
            )
        return self._syntax_registry or {}

    @property
    def capabilities_registry(self) -> dict[str, Any]:
        if self._capabilities_registry is None:
            self._capabilities_registry = load_yaml_cached(
                self.config_dir / "provider-capabilities.yaml",
                on_error="default",
                default={},
            )
        return self._capabilities_registry or {}

    def get_syntax(self, provider: str) -> dict[str, Any]:
        """Return the delegation syntax map for a provider."""
        return self.syntax_registry.get("delegation_syntax", {}).get(provider, {})

    def get_capabilities(self, provider: str) -> dict[str, Any]:
        """Return capabilities for a provider."""
        return self.capabilities_registry.get("capabilities", {}).get(provider, {})

    @property
    def tier_presets(self) -> dict[str, Any]:
        """Tier preset curves from ``config/tier-presets.yaml`` (fail-soft → ``{}``).

        Same loader pattern as :attr:`syntax_registry` — the file is framework
        config, absent or malformed content yields an empty registry.
        """
        if self._tier_presets is None:
            self._tier_presets = load_yaml_cached(
                self.config_dir / "tier-presets.yaml",
                on_error="default",
                default={},
            )
        return self._tier_presets or {}

    @property
    def role_defaults(self) -> dict[str, Any]:
        """Raw ``config/role-defaults.yaml`` content (fail-soft → ``{}``).

        Loads the unfiltered file (unlike ``roles.load_roles_config``, which
        strips everything but ``roles``) because the tier-override policy block
        is a top-level sibling of ``roles``.
        """
        if self._role_defaults is None:
            self._role_defaults = load_yaml_cached(
                self.config_dir / "role-defaults.yaml",
                on_error="default",
                default={},
            )
        return self._role_defaults or {}

    # ------------------------------------------------------------------
    # A2A schema helpers
    # ------------------------------------------------------------------

    def get_schema_ref(self, schema_name: str) -> str:
        """Return the relative repo path for a named A2A schema.

        Args:
            schema_name: Key from the internal registry, e.g. ``"a2a-handoff"``
                or ``"task-spec"``.

        Returns:
            Relative path string (e.g. ``"schemas/a2a-handoff.schema.json"``),
            or an empty string when the name is unknown.
        """
        return _SCHEMA_PATHS.get(schema_name, "")

    # ------------------------------------------------------------------
    # P3 multi-instance identity (AC-11)
    # ------------------------------------------------------------------

    def apply_instance_identity(
        self,
        envelope: dict[str, Any],
        *,
        orchestrator_id: str | None = None,
        scope_id: str | None = None,
        spawned_by: str | None = None,
        spawned_at: str | None = None,
    ) -> dict[str, Any]:
        """Return the id-bearing dispatch form of *envelope* (P3, AC-11).

        The dispatch target remains the plain role name ``orchestrator``; the
        identity travels exclusively as envelope fields, never as a
        ``orchestrator#<scope>`` suffix.

        * **N=1** — all four arguments are ``None``: the input envelope is
          returned **unchanged** (same object, zero new keys). The
          single-instance dispatch stays byte-identical to today.
        * **N>1** — a shallow copy receives the fields that were passed;
          ``orchestrator_id`` / ``scope_id`` are validated against the shared
          instance grammar ``[a-z0-9][a-z0-9._-]{0,39}`` (``ValueError`` on
          a violation).

        Emit/parse are inverse operations: see :meth:`parse_instance_identity`.
        """
        from .topology import is_valid_orchestrator_id

        provided = {
            "orchestrator_id": orchestrator_id,
            "scope_id": scope_id,
            "spawned_by": spawned_by,
            "spawned_at": spawned_at,
        }
        if all(value is None for value in provided.values()):
            return envelope

        for field in ("orchestrator_id", "scope_id"):
            value = provided[field]
            if value is not None and not is_valid_orchestrator_id(value):
                raise ValueError(
                    f"invalid {field} {value!r}: expected "
                    f"{_INSTANCE_ID_GRAMMAR} (1..40 chars, no '..')"
                )
        identity = {key: value for key, value in provided.items() if value is not None}
        return {**envelope, **identity}

    def parse_instance_identity(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """Read the four instance fields from an id-bearing envelope.

        Returns ``{orchestrator_id, scope_id, spawned_by, spawned_at}`` with
        ``None`` for every absent field. ``metadata.scope_id`` is the
        documented alternate placement; a top-level ``scope_id`` wins.
        """
        metadata = envelope.get("metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        return {
            "orchestrator_id": envelope.get("orchestrator_id"),
            "scope_id": envelope.get("scope_id", metadata.get("scope_id")),
            "spawned_by": envelope.get("spawned_by"),
            "spawned_at": envelope.get("spawned_at"),
        }

    def validate_envelope(
        self,
        envelope: dict[str, Any],
        schema_name: str = "a2a-handoff",
        agent_meta_root: Path | None = None,
        t_size_limit: int | None = None,
    ) -> list[str]:
        """Validate an A2A envelope dict and return a list of error strings.

        .. note:: **Dormant by design — not a runtime gate.**

           This is a manually-invokable utility, not an enforcement hook. There
           is no interception point for it: the orchestrator dispatches
           subagents through the provider's ``Agent``/``Task`` tool call, not
           through a Python layer, and ``orchestrator-guard.sh`` (the only
           PreToolUse hook running on every tool) can inspect ``Write``,
           ``Edit`` and ``Bash`` only. The gates in
           ``.claude/rules/a2a-delegation-gates.md`` are therefore conventions
           the model follows, not barriers the framework enforces — that rule
           file states this explicitly, and the decision is recorded in
           ``docs/concepts/a2a-handoff-protocol.md``. Do not cite this function
           as evidence that the gates are enforced (issue #460).

        .. note:: **Delegation depth is NOT validated here anymore (issue #346).**

           The former ``max_depth`` range check was removed: platform limits
           (e.g. Claude Code's own subagent depth cap) already enforce a depth
           ceiling, making the local check ritual without gate effect. The
           ``max_depth`` project.yaml configuration
           (``orchestrator.delegation.max_depth``) is documented in
           ``docs/concepts/a2a-handoff-protocol.md`` but no longer plumbed
           through this function. ``delegation_depth`` remains a required
           envelope field for traceability.

        Validation strategy (two tiers):

        1. **Stdlib required-fields check** — always runs, no extra dependencies.
           Verifies that all fields listed in ``_A2A_REQUIRED_FIELDS`` are present,
           rejects self-handoffs (source_agent == target_agent), performs a
           structural type check on ``payload.tier_override`` and enforces the
           ``payload.t`` length ceiling (``t_size_limit``, default
           ``config.DEFAULT_A2A_T_SIZE_LIMIT``). For batch payloads every
           ``payload[].t`` entry is checked independently. The full
           tier_override guardrails (preset bounds, security-critical downgrade
           block, audit record) live in :meth:`resolve_tier_override`.

        2. **Full JSON Schema validation** — runs only when ``jsonschema`` is
           importable *and* the schema file can be resolved.  Gracefully skipped
           when either condition is not met (e.g. lightweight CI environments).
           The schema declares ``maxLength`` for ``payload.t`` (issue #812), so
           this tier mirrors the stdlib check when available.

        Args:
            envelope:        The envelope dict to validate.
            schema_name:     Schema key (default ``"a2a-handoff"``).
            agent_meta_root: Repo root path used to locate the schema file.
                             Derived from ``config_dir`` when not provided.
            t_size_limit:    Optional resolved ``payload.t`` character ceiling
                             (the caller's ``A2A_T_SIZE_LIMIT``). Falls back to
                             ``config.DEFAULT_A2A_T_SIZE_LIMIT`` (300) when
                             omitted — the same constant that backs the
                             ``{{A2A_T_SIZE_LIMIT}}`` template variable.

        Returns:
            A list of human-readable error strings.  Empty list means valid.
        """
        errors: list[str] = []

        # Tier 1: required-fields check (stdlib, always runs)
        missing = [f for f in _A2A_REQUIRED_FIELDS if f not in envelope]
        if missing:
            errors.append(f"Missing required fields: {', '.join(missing)}")

        # Tier 1.5: topological hard rejects (Anti-Re-Delegation)
        sa = envelope.get("source_agent")
        ta = envelope.get("target_agent")
        if sa is not None and ta is not None and sa == ta:
            errors.append(
                f"Self-handoff rejected: source_agent ('{sa}') == target_agent ('{ta}'). "
                "Delegation to self is structurally forbidden."
            )

        # Tier 1.6: tier_override structural check (type only — the full
        # guardrails need role/preset context and live in resolve_tier_override).
        payload = envelope.get("payload")
        if isinstance(payload, dict) and "tier_override" in payload:
            tier_override = payload.get("tier_override")
            if not isinstance(tier_override, str) or not tier_override.strip():
                errors.append(
                    "Invalid tier_override: must be a non-empty string tier name, "
                    f"got {type(tier_override).__name__}"
                )

        # Tier 1.6b: model_override structural check (type only — pool
        # containment and the security guard need provider context and live in
        # resolve_model_override). Both payload shapes are checked.
        for field_path, entry in _iter_payload_entries(payload):
            if "model_override" not in entry:
                continue
            model_override = entry.get("model_override")
            if not isinstance(model_override, str) or not model_override.strip():
                errors.append(
                    f"Invalid {field_path}.model_override: must be a non-empty "
                    f"string model ID, got {type(model_override).__name__}"
                )

        # Tier 1.7: optional P3 instance identity (AC-11). Stdlib-only, and
        # optional at every N (the count is unknown to the validator). The
        # dispatch target never carries the identity as a `#` suffix.
        target = envelope.get("target_agent")
        if isinstance(target, str) and "#" in target:
            errors.append(
                "target_agent must stay the plain role name (e.g. "
                f"'orchestrator'); got {target!r}. Instance identity travels in "
                "orchestrator_id/scope_id, not as a '#' suffix."
            )

        from .topology import is_valid_orchestrator_id  # lazy: keep import graph flat

        for field in ("orchestrator_id", "scope_id"):
            value = envelope.get(field)
            if value is not None and not is_valid_orchestrator_id(value):
                errors.append(
                    f"Invalid {field}: expected {_INSTANCE_ID_GRAMMAR} "
                    "(1..40 chars, no '..'), "
                    f"got {value!r}"
                )
        metadata = envelope.get("metadata")
        if isinstance(metadata, dict) and "scope_id" in metadata:
            value = metadata.get("scope_id")
            if not is_valid_orchestrator_id(value):
                errors.append(
                    "Invalid metadata.scope_id: expected "
                    f"{_INSTANCE_ID_GRAMMAR} (1..40 chars, no '..'), got {value!r}"
                )
        spawned_by = envelope.get("spawned_by")
        if spawned_by is not None and (
            not isinstance(spawned_by, str) or not spawned_by.strip()
        ):
            errors.append(
                "Invalid spawned_by: must be a non-empty string, "
                f"got {spawned_by!r}"
            )
        spawned_at = envelope.get("spawned_at")
        if spawned_at is not None:
            if not isinstance(spawned_at, str) or not _is_iso_datetime(spawned_at):
                errors.append(
                    "Invalid spawned_at: must be an ISO 8601 date-time string, "
                    f"got {spawned_at!r}"
                )

        limit = t_size_limit if t_size_limit is not None else _default_t_size_limit()
        for field_path, task_text in _iter_payload_task_lines(payload):
            if isinstance(task_text, str) and len(task_text) > limit:
                errors.append(
                    f"{field_path} exceeds the {limit}-character limit "
                    f"(got {len(task_text)}). Move long context to ctx/con/refs "
                    "and keep t a single concise task line."
                )


        schema_rel = self.get_schema_ref(schema_name)
        if schema_rel:
            if agent_meta_root is None:
                agent_meta_root = self.config_dir.parent
            schema_path = agent_meta_root / schema_rel
            try:
                import jsonschema  # type: ignore[import]
                with open(schema_path, encoding="utf-8") as f:
                    schema = json.load(f)
                validator = jsonschema.Draft7Validator(schema)
                for err in sorted(validator.iter_errors(envelope), key=str):
                    errors.append(str(err.message))
            except ImportError:
                pass  # jsonschema not installed — tier-1 check is sufficient
            except (FileNotFoundError, json.JSONDecodeError):
                pass  # schema file missing/corrupt — skip silently

        return errors

    # ------------------------------------------------------------------
    # Per-task tier override (issue #346)
    # ------------------------------------------------------------------

    def resolve_tier_override(
        self,
        envelope: dict[str, Any],
        role: str | None = None,
        active_preset: str = "Normal",
        provider: str | None = None,
    ) -> dict[str, Any]:
        """Resolve the optional ``payload.tier_override`` A2A envelope field.

        Per-task tier override (issue #346): ``payload.tier_override: <tier>``
        overrides the role→tier resolution (``role-defaults.yaml`` → ``model``)
        for exactly one dispatch. This method enforces the guardrails and
        returns an audit record for every override attempt — accepted or
        rejected (audit-log duty).

        .. note:: **Dormant by design — reference implementation.**

           Like :meth:`validate_envelope`, this is a manually-invokable
           validation utility, not a runtime interception point. The guardrails
           are prompt-enforced via the orchestrator template (tier-selection
           section) and ``.claude/rules/a2a-delegation-gates.md``; this function
           is the testable single source of truth for their semantics.

        Guardrails, evaluated in order:

        1. **Type** — ``tier_override`` must be a non-empty string.
        2. **Known tier** — must be one of the abstract tier names
           (``nano/fast/balanced/powerful/max/ultra``, mirrored from
           ``scripts/lib/roles.py``).
        3. **Preset bounds** — the tier must exist in the active tier preset
           (``config/tier-presets.yaml``): the preset's global ``tiers:`` map,
           or the union with ``providers.<provider>.tiers`` when a provider
           context is given. Unknown preset → rejected.
        4. **No downgrade of security-critical roles** — roles listed in
           ``tier-override-policy.security-critical-roles`` (from
           ``config/role-defaults.yaml``; default: ``security-auditor``,
           ``code-reviewer``) may only be overridden to the same or a higher
           tier. Roles whose ``model`` value is not an abstract tier (e.g. a
           raw model ID) skip the rank comparison — model IDs carry no
           intrinsic ordering.

        Args:
            envelope:      The A2A envelope dict (reads ``payload.tier_override``).
            role:          Role the envelope is dispatched to. Falls back to
                           ``target_agent`` when omitted.
            active_preset: Name of the active tier preset (project.yaml
                           ``tier-preset``, default ``"Normal"``).
            provider:      Optional provider name; widens the preset bounds to
                           the provider-specific tier map when present.

        Returns:
            Dict with keys:

            - ``requested``: the raw override value (``None`` when absent).
            - ``effective``: the applied tier (set only when ``applied``).
            - ``applied``:   ``True`` when the override passes all guardrails.
            - ``errors``:    human-readable guardrail violations (empty when
                             applied or when no override is present).
            - ``audit``:     audit-log entry (``event``, ``target_agent``,
                             ``role``, ``requested``, ``active_preset``,
                             ``decision``, ``reason``) for every present
                             override attempt, or ``None`` when the envelope
                             carries no override.
        """
        payload = envelope.get("payload")
        if not isinstance(payload, dict) or "tier_override" not in payload:
            return {
                "requested": None,
                "effective": None,
                "applied": False,
                "errors": [],
                "audit": None,
            }

        target_agent = envelope.get("target_agent", "")
        role_name = role or (str(target_agent) if target_agent else "")
        audit: dict[str, Any] = {
            "event": "tier_override",
            "target_agent": target_agent,
            "role": role_name,
            "requested": payload.get("tier_override"),
            "active_preset": active_preset,
            "decision": "rejected",
            "reason": "",
        }
        result: dict[str, Any] = {
            "requested": audit["requested"],
            "effective": None,
            "applied": False,
            "errors": [],
            "audit": audit,
        }

        # 1. Type guard
        requested = audit["requested"]
        if not isinstance(requested, str) or not requested.strip():
            result["errors"].append(
                "tier_override must be a non-empty string tier name, "
                f"got {type(requested).__name__}"
            )
            audit["reason"] = "type error: tier_override must be a non-empty string"
            return result
        requested = requested.strip()
        audit["requested"] = requested
        result["requested"] = requested

        # 2. Known tier
        if requested not in _TIER_SEQUENCE:
            result["errors"].append(
                f"Unknown tier '{requested}': must be one of {', '.join(_TIER_SEQUENCE)}"
            )
            audit["reason"] = f"unknown tier '{requested}'"
            return result

        # 3. Preset bounds
        preset = self.tier_presets.get(active_preset)
        if not isinstance(preset, dict) or not preset:
            result["errors"].append(
                f"Active tier-preset '{active_preset}' not found in tier-presets.yaml"
            )
            audit["reason"] = f"preset '{active_preset}' not found"
            return result
        allowed_tiers = set((preset.get("tiers") or {}).keys())
        if provider:
            provider_preset = (preset.get("providers") or {}).get(provider) or {}
            allowed_tiers |= set((provider_preset.get("tiers") or {}).keys())
        if requested not in allowed_tiers:
            scope = f" (provider '{provider}')" if provider else ""
            result["errors"].append(
                f"Tier '{requested}' is not defined in active tier-preset "
                f"'{active_preset}'{scope} — override rejected, "
                "falling back to role default"
            )
            audit["reason"] = (
                f"tier '{requested}' outside active preset '{active_preset}' bounds"
            )
            return result

        # 4. Security-critical downgrade guard (config-driven, issue #346)
        policy = self.role_defaults.get("tier-override-policy")
        policy = policy if isinstance(policy, dict) else {}
        critical_roles = policy.get("security-critical-roles")
        if isinstance(critical_roles, list):
            critical = frozenset(str(r) for r in critical_roles)
        else:
            critical = _DEFAULT_SECURITY_CRITICAL_ROLES
        if role_name in critical:
            role_cfg = (self.role_defaults.get("roles") or {}).get(role_name) or {}
            default_tier = str(role_cfg.get("model") or "")
            if (
                default_tier in _TIER_SEQUENCE
                and _TIER_SEQUENCE.index(requested) < _TIER_SEQUENCE.index(default_tier)
            ):
                result["errors"].append(
                    f"tier_override downgrade rejected: '{role_name}' is "
                    f"security-critical (default tier '{default_tier}'), "
                    f"requested tier '{requested}' is lower"
                )
                audit["reason"] = (
                    f"downgrade blocked for security-critical role '{role_name}'"
                )
                return result

        result["applied"] = True
        result["effective"] = requested
        audit["decision"] = "applied"
        audit["reason"] = "within preset bounds, no tier-policy violation"
        return result

    # ------------------------------------------------------------------
    # Per-task model override (OMR-12, IC-8)
    # ------------------------------------------------------------------

    def _security_critical_roles(self) -> frozenset[str]:
        """Security-critical roles from ``tier-override-policy`` in this root.

        Same table (and fallback) as :meth:`resolve_tier_override`, read from
        ``self.config_dir`` instead of the framework root so tests and
        embedders can supply their own policy.
        """
        policy = self.role_defaults.get("tier-override-policy")
        policy = policy if isinstance(policy, dict) else {}
        configured = policy.get("security-critical-roles")
        if isinstance(configured, list):
            return frozenset(str(role) for role in configured)
        return _DEFAULT_SECURITY_CRITICAL_ROLES

    def _effective_model_pool(
        self,
        provider: str,
        provider_config: dict[str, Any],
        project_config: dict[str, Any],
    ) -> dict[str, str]:
        """Model ID → source (``free``/``preferred``/``local``/``tier``) for *provider*.

        The effective pool is everything a dispatch may select for this
        provider: the routing-effective tiers (provider registry, project
        ``provider-tier-overrides`` and the active preset) plus the active
        collector entries (``free``, ``preferred`` and ``local``). Ignored
        collectors and tiers under ``ignore-tiers`` are excluded. A model
        listed by several sources keeps the most conservative label in the
        order ``free`` > ``preferred`` > ``local`` > ``tier`` so the security
        guard sees a free model even when a tier maps onto it, and a local
        model wins over an unrestricted tier mapping. Signatures and provider
        handling stay unchanged (IC-6).
        """
        provider_config = provider_config or {}
        project_config = project_config or {}
        by_source: dict[str, list[str]] = {
            "tier": [],
            "preferred": [],
            "free": [],
            "local": [],
        }

        if has_routing_effective_tiers(provider, provider_config, project_config):
            registry_tiers = (provider_config.get(provider) or {}).get("model-tiers") or {}
            by_source["tier"].extend(
                str(model) for model in registry_tiers.values() if model
            )
            preset = _active_preset_data(project_config) or {}
            preset_provider_tiers = (
                ((preset.get("providers") or {}).get(provider) or {}).get("tiers") or {}
            )
            by_source["tier"].extend(
                str(model) for model in preset_provider_tiers.values() if model
            )
            # Mirror the resolver's authority: a global preset fallback is
            # shadowed by registry tiers unless the preset is project-local.
            preset_name = str(project_config.get("tier-preset", "Normal") or "Normal")
            if preset_name.endswith(" (SE)"):
                preset_name = preset_name.replace(" (SE)", "")
            project_presets = project_config.get("tier-presets") or {}
            is_project_local = (
                isinstance(project_presets, dict) and preset_name in project_presets
            )
            preset_global_tiers = preset.get("tiers") or {}
            if (
                preset_global_tiers
                and (is_project_local or not registry_tiers)
                and not _framework_preset_fallback_blocked(
                    provider, provider_config, project_config
                )
            ):
                by_source["tier"].extend(
                    str(model) for model in preset_global_tiers.values() if model
                )
            project_tiers = (
                project_config.get("provider-tier-overrides") or {}
            ).get(provider) or {}
            by_source["tier"].extend(
                str(model) for model in project_tiers.values() if model
            )

        collectors = resolve_model_collectors(provider, provider_config, project_config)
        ignore = collectors.get("ignore") or {}
        for source in ("preferred", "free", "local"):
            if ignore.get(source):
                continue
            for entry in collectors.get(source) or []:
                model = entry.get("model")
                if model:
                    by_source[source].append(model)

        pool: dict[str, str] = {}
        for source in ("free", "preferred", "local", "tier"):
            for model in by_source[source]:
                pool.setdefault(
                    apply_model_format(model, provider_config, provider), source
                )
        return pool

    def _role_default_model(
        self,
        role: str,
        provider: str,
        project_config: dict[str, Any],
        provider_config: dict[str, Any],
    ) -> str:
        """Role default model for *provider* (never raises).

        ``resolve_model`` is the single resolver; its orchestrator-pin errors
        are load-time findings (IC-5), so this reference implementation treats
        an unresolvable default as "no model" instead of propagating.
        """
        if not role:
            return ""
        try:
            return resolve_model(
                role,
                project_config,
                self.config_dir.parent,
                provider=provider,
                provider_config=provider_config,
            )
        except SyncError:
            return ""

    def resolve_model_override(
        self,
        envelope: dict[str, Any],
        provider: str,
        role: str | None = None,
        project_config: dict[str, Any] | None = None,
        provider_config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Resolve the optional ``payload.model_override`` A2A envelope field.

        Per-task model override (OMR-12, IC-8; extended for local models by
        IC-6): ``payload.model_override: <model-id>`` selects a concrete model
        from the effective pool of the target provider for exactly one
        dispatch. Batch entries carry their own ``payload[i].model_override``.
        The pool includes active (not ignored) local collector entries with
        source ``local``; ``payload.tier_override`` is unchanged (abstract
        tiers only, ``local`` stays rejected).

        .. note:: **Dormant by design — reference implementation.**

           Like :meth:`resolve_tier_override`, this is a manually-invokable
           utility, not a runtime interception point: the orchestrator
           dispatches through the provider's tool call, so the guardrails are
           prompt-enforced via ``rules/1-generic/a2a-delegation-gates.md`` and
           the orchestrator template. This method is the testable single
           source of truth for their semantics.

        ``provider`` is MANDATORY and comes from the caller (the orchestrator
        knows its render provider) — it is NEVER derived from the envelope,
        because roles exist once per provider. ``role`` falls back to
        ``target_agent``.

        Guardrails, evaluated per entry:

        1. **Pool containment** — the model must be in the effective pool
           after ``apply_model_format`` (tiers, free/preferred/local
           collectors with their ignore flags); otherwise the override is
           discarded with ``model-override.outside-pool`` and the role
           default is used.
        2. **Local delegation policy (default-deny from D3)** — a model whose
           pool source is ``local`` is applied only when the target role is
           permitted by the effective ``resolve_local_delegation(project_config,
           provider)`` policy: ``mode == "all-workers"`` or
           (``mode == "allowlist"`` and role in effective ``allowed-roles``).
           Otherwise it is rejected with ``model-override.local-delegation-denied``,
           audit ``decision: "rejected"`` and effective = role default.
           (``max-task-size`` is an orchestrator dispatch policy and is not
           derivable from an A2A envelope; Q-A1.)
        3. **No free model for security-critical roles** unless
           ``allow-free-for-security`` is set; with the opt-in the override is
           applied and the audit reason records it (the visible WARNING
           ``model-routing.security-free-optin`` is emitted by the consistency
           channel, IC-9).
        4. **No local model for security-critical roles** unless
           ``allow-local-for-security`` is set; without the opt-in the attempt
           is rejected with ``model-routing.security-local-blocked`` (the
           resolver/A2A guard channel code, distinct from the load-time ERROR
           codes ``model-routing.security-local-only`` /
           ``model-routing.security-local-override``) and the audit reason
           mirrors the free case. With the opt-in the override is applied and
           the audit reason records the opt-in.
        5. **Audit duty** — every attempt, applied or rejected, yields one
           record ``{event, target_agent, role, provider, requested, source:
           tier|free|preferred|local|unknown, decision: applied|rejected,
           reason}``.

        **D9/D10 boundary (doc-only):** ``on-zero-write`` and the mini-task
        envelope are post-dispatch orchestrator recovery/layout rules and are
        NOT part of the A2A envelope or this method. The method remains
        stateless and config-driven: it consults only the effective
        ``resolve_local_delegation`` policy, never ``runtime-instructions``
        (D10 exposes that switch for render/prompt only), and a runtime user
        instruction is prompt/session context that is not transported in the
        A2A envelope — no session override and no schema field is added. A
        future session-policy input would be a separate change (OQ-A24).

        **D11 boundary (doc-only):** spawn limits
        (``orchestrator.delegation.spawn-limits``, effective
        ``min(max-parallel-agents, class cap)``, assignment ``max-total``) are
        orchestrator pre-dispatch accounting/tracker prompt state, NOT part of
        the A2A envelope: no new envelope/schema field, no counter in
        ``payload``, no config auto-write, and no runtime dispatch
        interception. ``resolve_model_override``, ``resolve_tier_override``
        and ``validate_envelope`` stay unchanged in behavior and signature.

        Args:
            envelope:        The A2A envelope dict (reads ``payload``).
            provider:        Target provider name (mandatory, never derived).
            role:            Role the envelope is dispatched to; falls back to
                             ``target_agent``.
            project_config:  Loaded project config (``orchestrator`` block,
                             collectors, tier presets).
            provider_config: Loaded provider registry (provider → entry).

        Returns:
            ``{requested, effective, applied, errors, audit}``, mirroring the
            payload shape: for the single-object payload scalars
            (``effective``: model ID, ``applied``: bool, ``audit``: record or
            ``None``), for the batch array one element per payload entry
            (``effective``: list, ``applied``: list of bools, ``audit``: list of
            records for the entries that carried a value). ``requested`` is the
            top-level default (the object form's value; the array form has no
            slot for a sibling default, so it is ``None`` and each entry is
            independent). ``effective`` is the accepted override model or the
            role default when no override applied. ``errors`` collects every
            guardrail violation as human-readable strings.

        Raises:
            ValueError: when ``provider`` is empty.
        """
        if not provider or not str(provider).strip():
            raise ValueError(
                "resolve_model_override() requires a provider — it is never "
                "derived from the envelope (roles exist once per provider)"
            )
        project_config = project_config or {}
        provider_config = provider_config or {}

        target_agent = envelope.get("target_agent", "")
        role_name = role or (str(target_agent) if target_agent else "")
        scope = resolve_routing_scope(project_config, provider)
        pool = self._effective_model_pool(provider, provider_config, project_config)
        role_default = self._role_default_model(
            role_name, provider, project_config, provider_config
        )
        critical = self._security_critical_roles()

        payload = envelope.get("payload")
        is_batch = isinstance(payload, list)
        entries: list[Any] = payload if is_batch else [payload]

        def _normalize_model_override(value: Any) -> Any:
            """Apply the provider's model format to a non-empty string override."""
            if isinstance(value, str) and value.strip():
                return apply_model_format(value.strip(), provider_config, provider)
            return value

        default_requested = (
            payload.get("model_override") if isinstance(payload, dict) else None
        )
        requested = _normalize_model_override(default_requested)

        effective: list[str] = []
        applied: list[bool] = []
        audit: list[dict[str, Any]] = []
        errors: list[str] = []

        for entry in entries:
            raw = None
            if isinstance(entry, dict):
                raw = entry.get("model_override", default_requested)
            entry_effective = role_default
            entry_applied = False
            if raw is not None:
                record: dict[str, Any] = {
                    "event": "model_override",
                    "target_agent": target_agent,
                    "role": role_name,
                    "provider": provider,
                    "requested": raw,
                    "source": "unknown",
                    "decision": "rejected",
                    "reason": "",
                }
                if not isinstance(raw, str) or not raw.strip():
                    errors.append(
                        "model-override.invalid-type: model_override must be a "
                        f"non-empty string, got {type(raw).__name__}"
                    )
                    record["reason"] = (
                        "type error: model_override must be a non-empty string"
                    )
                else:
                    model = _normalize_model_override(raw)
                    record["requested"] = model
                    source = pool.get(model)
                    if source is None:
                        errors.append(
                            f"model-override.outside-pool: '{model}' is not in "
                            f"the effective model pool for provider '{provider}'"
                        )
                        record["reason"] = (
                            f"model not in the effective pool of provider "
                            f"'{provider}'"
                        )
                    else:
                        record["source"] = source
                        local_mode: str | None = None
                        local_policy_denied = False
                        if source == "local":
                            policy = resolve_local_delegation(
                                project_config, provider
                            )
                            local_mode = policy.get("mode")
                            permitted = (
                                local_mode == "all-workers"
                                or (
                                    local_mode == "allowlist"
                                    and role_name in policy.get("allowed-roles", [])
                                )
                            )
                            if not permitted:
                                local_policy_denied = True
                                errors.append(
                                    "model-override.local-delegation-denied: "
                                    f"local model '{model}' for role "
                                    f"'{role_name}' is not permitted by "
                                    f"local-delegation policy "
                                    f"(mode '{local_mode}')"
                                )
                                record["reason"] = (
                                    "local-delegation policy denies role "
                                    f"'{role_name}' (mode '{local_mode}')"
                                )
                        if local_policy_denied:
                            pass
                        elif (
                            role_name in critical
                            and source == "free"
                            and not scope["allow-free-for-security"]
                        ):
                            errors.append(
                                "model-routing.security-free-blocked: "
                                f"security-critical role '{role_name}' may not "
                                f"use free model '{model}' without "
                                "allow-free-for-security"
                            )
                            record["reason"] = (
                                "free model blocked for security-critical role "
                                "without allow-free-for-security"
                            )
                        elif (
                            role_name in critical
                            and source == "local"
                            and not scope["allow-local-for-security"]
                        ):
                            errors.append(
                                "model-routing.security-local-blocked: "
                                f"security-critical role '{role_name}' may not "
                                f"use local model '{model}' without "
                                "allow-local-for-security"
                            )
                            record["reason"] = (
                                "local model blocked for security-critical "
                                "role without allow-local-for-security"
                            )
                        else:
                            record["decision"] = "applied"
                            if role_name in critical and source == "free":
                                record["reason"] = (
                                    "security-critical role using a free model "
                                    "under the allow-free-for-security opt-in"
                                )
                            elif role_name in critical and source == "local":
                                record["reason"] = (
                                    "security-critical role using a local model "
                                    "under the allow-local-for-security opt-in"
                                )
                            elif source == "local":
                                record["reason"] = (
                                    "local model permitted by local-delegation "
                                    f"policy (mode '{local_mode}')"
                                )
                            else:
                                record["reason"] = (
                                    f"model in the effective pool ({source})"
                                )
                            entry_effective = model
                            entry_applied = True
                audit.append(record)
            effective.append(entry_effective)
            applied.append(entry_applied)

        if is_batch:
            return {
                "requested": requested,
                "effective": effective,
                "applied": applied,
                "errors": errors,
                "audit": audit,
            }
        return {
            "requested": requested,
            "effective": effective[0],
            "applied": applied[0],
            "errors": errors,
            "audit": audit[0] if audit else None,
        }

    # ------------------------------------------------------------------
    # Template substitution
    # ------------------------------------------------------------------

    def apply(
        self,
        content: str,
        provider: str,
        log=None,
        model_slot: str | None = None,
    ) -> str:
        """Apply provider-specific syntax to abstract placeholders in content.

        1. Evaluates {{#if PAL_*}}...{{/if}} blocks against this provider's
           syntax values ("false"/empty → block removed, anything else → kept).
        2. Replaces {{PAL_*}} placeholders with the native syntax defined
           for the given provider. Removes any remaining PAL placeholders.

        log: optional SyncLog — warns when content references a PAL placeholder
        that has no definition for this provider (likely a config gap).

        model_slot (OMR-11, IC-7): caller-computed runtime model hint for
        ``{{PAL_MODEL_SLOT}}``. ``None`` means the slot does not apply (role is
        not the orchestrator or runtime routing is not effective) and the
        placeholder is removed silently. A non-empty value emits the provider's
        declared ``model_slot`` syntax; ``<model>`` is never filled at sync
        time (the orchestrator chooses from the pool at dispatch time). An empty
        string means the slot applies but the runtime token map cannot answer
        it: the slot stays empty and ``model-slot.unmapped`` is warned.
        """
        syntax = self.get_syntax(provider)
        model_slot_syntax = syntax.get("model_slot", "")
        if not isinstance(model_slot_syntax, str):
            model_slot_syntax = ""

        def eval_conditional(m: re.Match) -> str:
            syntax_key = self.PLACEHOLDERS.get(m.group(1), "")
            value = syntax.get(syntax_key, "")
            active = isinstance(value, str) and value.strip().lower() not in ("", "false")
            if not active:
                return ""
            return m.group(2).strip("\n") + "\n"

        content = re.sub(
            r"\{\{#if (PAL_[A-Z_]+)\}\}\n?(.*?)\{\{/if\}\}\n?",
            eval_conditional, content, flags=re.DOTALL,
        )

        for placeholder, syntax_key in self.PLACEHOLDERS.items():
            pattern = r"\{\{" + re.escape(placeholder) + r"\}\}"
            if placeholder == "PAL_MODEL_SLOT":
                replacement = ""
                if model_slot is not None:
                    if not model_slot_syntax.strip():
                        if log is not None and model_slot:
                            log.warning(
                                "PAL: 'PAL_MODEL_SLOT' has no definition for "
                                f"provider '{provider}' — placeholder removed "
                                "(check config/delegation-syntax.yaml)"
                            )
                    elif model_slot:
                        replacement = model_slot_syntax
                    elif log is not None:
                        log.warning(
                            "model-slot.unmapped: provider "
                            f"'{provider}' declares a model slot but its "
                            "runtime token map has no entry for the chosen "
                            "model — slot left empty"
                        )
            else:
                replacement = syntax.get(syntax_key, "")
                if not isinstance(replacement, str):
                    replacement = ""
                if log is not None and not replacement and re.search(pattern, content):
                    log.warning(
                        f"PAL: '{placeholder}' has no definition for provider "
                        f"'{provider}' — placeholder removed (check config/delegation-syntax.yaml)"
                    )
            content = re.sub(pattern, lambda _m, _replacement=replacement: _replacement, content)

        # Remove any remaining {{PAL_*}} placeholders (no-ops for this provider)
        leftover = set(re.findall(r"\{\{(PAL_[A-Z_]+)\}\}", content))
        if log is not None:
            for name in sorted(leftover):
                log.warning(
                    f"PAL: unknown placeholder '{{{{{name}}}}}' for provider "
                    f"'{provider}' — removed (not in DelegationSyntaxEngine.PLACEHOLDERS)"
                )
        content = re.sub(r"\{\{PAL_[A-Z_]+\}\}", "", content)

        # Remove PAL_PREFIX: markers (used in templates to mark PAL-dependent sections)
        content = re.sub(r"PAL_PREFIX:\w+\s*\n", "", content)

        return content

    # ------------------------------------------------------------------
    # Provider capability checks
    # ------------------------------------------------------------------

    def needs_bootstrap(self, provider: str) -> bool:
        """Check if provider needs session bootstrap."""
        caps = self.get_capabilities(provider)
        return caps.get("bootstrap_required", False)

    def has_native_subagent_dispatch(self, provider: str) -> bool:
        """Check if provider has native subagent dispatch tools."""
        caps = self.get_capabilities(provider)
        return caps.get("subagent_dispatch", False)

    def has_file_based_agents(self, provider: str) -> bool:
        """Check if provider uses file-based agent discovery."""
        caps = self.get_capabilities(provider)
        return caps.get("file_based_agents", False)

    def has_route_intent_tool(self, provider: str) -> bool:
        """True when the harness registers ``route_intent`` as a callable tool.

        Fail-safe ``False``: a missing capability entry / key means no verified
        callable tool — the generated definition is prompt text only, so the
        orchestrator must fall back to its static routing rules. Callability is
        a harness property and is never inferred from the rendered definition.
        """
        caps = self.get_capabilities(provider)
        return bool(caps.get("route_intent_tool", False))

    def has_ask_user_tool(self, provider: str) -> bool:
        """True when the harness offers a native structured ask-user tool.

        Fail-safe ``False``: a missing capability entry / key means no verified
        native ask tool, so the template must use its relay/prose path. This is
        a provider *surface* property (issue #1113), not the role position and
        not the ``orchestrator.unknown-fallback.ask-user`` policy.
        """
        caps = self.get_capabilities(provider)
        return bool(caps.get("ask_user_tool", False))

    # ------------------------------------------------------------------
    # FANOUT/BARRIER capabilities (issue #265)
    # ------------------------------------------------------------------

    def get_fanout_mechanism(self, provider: str) -> str | None:
        """Return the provider's ``fanout_mechanism`` capability key.

        Returns:
            The mechanism key (one of :data:`FANOUT_MECHANISMS`), or ``None``
            when the provider has no capability entry / no key — meaning the
            provider must not receive FANOUT patterns at all.

        Raises:
            ValueError: when the configured mechanism key is unknown —
                config drift must fail loudly here, not silently degrade
                (the post-sync consistency check reports it as a Finding).
        """
        caps = self.get_capabilities(provider)
        mechanism = caps.get("fanout_mechanism")
        if mechanism is None:
            return None
        mechanism = str(mechanism)
        if mechanism not in FANOUT_MECHANISMS:
            raise ValueError(
                f"Unknown fanout_mechanism '{mechanism}' for provider "
                f"'{provider}' — must be one of {', '.join(sorted(FANOUT_MECHANISMS))}"
            )
        return mechanism

    def has_async_fanout(self, provider: str) -> bool:
        """True when the provider's mechanism dispatches a FANOUT in parallel.

        ``False`` for ``sequential-fallback`` providers and for providers
        without a mechanism mapping (fail-closed: no verified parallelism →
        no parallel FANOUT emission).
        """
        return has_async_fanout_mechanism(self.get_fanout_mechanism(provider))

    def get_barrier_collect(self, provider: str) -> bool:
        """The provider's declared ``barrier_collect`` capability (issue #265).

        A true BARRIER means all N results arrive as tool data before
        generation continues. That is **not** implied by parallel dispatch since
        issue #1426: ``background-report`` dispatches in parallel and collects
        later report messages instead. The expected value per mechanism lives in
        :func:`expects_barrier_collect`; this getter returns the configured
        value so the post-sync check can compare the two.
        """
        caps = self.get_capabilities(provider)
        return bool(caps.get("barrier_collect", False))
