"""Handoff-contract cross-validation over config/role-defaults.yaml.

Validates the A2A handoff wiring declared under each role's ``handoff`` block:

* target_roles existence  — referenced roles must be defined roles.
* output -> input matching — a role's output_contract should be consumed by
  at least one of its declared target_roles.
* input without producer   — a declared input_contract should be produced by
  some role as its output_contract.

Roles without a ``handoff`` block are skipped. ``task-spec-v1`` is produced
by the orchestrator at runtime and is exempt from the producer check.

Advisory handoffs (issue #1031): a read-only review role can declare
``handoff.advisory: true`` in role-defaults.yaml. That is a DATA marker, not a
role list in code: it states that the role's output contract is a report the
orchestrator (or a human) reads, not an artifact any peer ingests as its
``input_contract``. Only an exact ``True`` skips the ``output-not-consumed``
warning — every other producer still needs a consuming ``target_role``, and the
``target_roles`` existence check keeps applying.
"""
from __future__ import annotations

from pathlib import Path

from .report import Finding, Severity
from ..io import load_yaml_file

_ROLE_DEFAULTS = "config/role-defaults.yaml"

# Contracts that are produced outside of role-defaults.yaml (e.g. emitted by
# the orchestrator at runtime) and must not trigger a "no producer" warning.
# blocked-review-v1 is emitted by the reflection-loop machinery when a loop hits
# its on_blocked threshold and escalates to principal-developer — there is no
# single role that declares it as output_contract.
_RUNTIME_CONTRACTS = {"task-spec-v1", "blocked-review-v1"}


def _load_roles(agent_meta_root: Path) -> dict | None:
    """Load the ``roles`` mapping from role-defaults.yaml, or None on failure.

    Canonical single-file loader (Issue #479), fail-soft: absent/malformed
    file or missing PyYAML yields {} — the ``roles`` mapping is then empty,
    which the caller treats the same as the former explicit ``None`` (no
    findings). ``None`` is preserved for the missing-file case only.
    """
    roles_path = agent_meta_root / "config" / "role-defaults.yaml"
    if not roles_path.exists():
        return None
    data = load_yaml_file(roles_path, on_error="default", default={})
    roles = data.get("roles", {})
    return roles if isinstance(roles, dict) else {}


def _contract_list(value: object) -> list:
    """A contract field as a list: a scalar string is not iterated per character."""
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value:
        return [value]
    return []


def _handoff(cfg: dict) -> dict | None:
    """Return the handoff block of a role config, or None when absent."""
    if not isinstance(cfg, dict):
        return None
    h = cfg.get("handoff")
    return h if isinstance(h, dict) else None


def check_handoff_contracts(agent_meta_root: Path) -> list[Finding]:
    """Cross-validate handoff contracts declared in role-defaults.yaml."""
    findings: list[Finding] = []
    roles = _load_roles(agent_meta_root)
    if roles is None:
        return findings

    role_names = set(roles.keys())

    # Collect all output_contracts offered by any role → set of producer roles.
    producers: dict[str, set[str]] = {}
    for name, cfg in roles.items():
        h = _handoff(cfg)
        if not h:
            continue
        oc = h.get("output_contract")
        if oc:
            producers.setdefault(oc, set()).add(name)

    for name, cfg in roles.items():
        h = _handoff(cfg)
        if not h:
            continue  # roles without handoff are skipped

        targets = h.get("target_roles") or []
        if not isinstance(targets, list):
            targets = []
        output_contract = h.get("output_contract")
        input_contracts = h.get("input_contracts") or []
        if not isinstance(input_contracts, list):
            input_contracts = []

        # 2a) target_roles existence
        for target in targets:
            if target not in role_names:
                findings.append(Finding(
                    Severity.ERROR, "handoff.target-role-missing",
                    _ROLE_DEFAULTS,
                    f"target_role '{target}' referenced by '{name}' does not exist.",
                    f"Add a '{target}:' role to config/role-defaults.yaml or "
                    f"fix the target_roles entry of '{name}'.",
                ))

        # 2b) output -> input matching among declared target_roles.
        # ``handoff.advisory: true`` (data, role-defaults.yaml) marks a report
        # whose consumers are the orchestrator/human, so no peer declares it as
        # an input_contract (issue #1031). Checked per handoff, never via a role
        # allowlist; any non-True value leaves the gate sharp.
        if output_contract and targets and h.get("advisory") is not True:
            consumed = any(
                output_contract in _contract_list(
                    (_handoff(roles.get(t)) or {}).get("input_contracts"))
                for t in targets
                if t in role_names
            )
            if not consumed:
                findings.append(Finding(
                    Severity.WARNING, "handoff.output-not-consumed",
                    _ROLE_DEFAULTS,
                    f"output_contract '{output_contract}' of '{name}' is not "
                    f"consumed by any target_role (possible silent handoff failure).",
                    f"Add '{output_contract}' to the input_contracts of one of: "
                    f"{', '.join(targets)} — or set 'advisory: true' on this "
                    f"handoff if the output is a report no role ingests.",
                ))

        # 2c) input_contracts without producer
        for contract in input_contracts:
            if contract in _RUNTIME_CONTRACTS:
                continue  # runtime-produced, no role-level producer expected
            if contract not in producers:
                findings.append(Finding(
                    Severity.WARNING, "handoff.input-no-producer",
                    _ROLE_DEFAULTS,
                    f"input_contract '{contract}' of '{name}' has no producer.",
                    f"Declare '{contract}' as output_contract on the producing "
                    f"role, or remove it from the input_contracts of '{name}'.",
                ))

    return findings
