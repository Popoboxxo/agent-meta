"""Provider-neutral hook kernel (issue #1257, concept D.2/D.3 step 1).

Public API::

    from kernel import NormEvent, decide
    verdict = decide(NormEvent(tool_kind="shell", command="git status"))

The kernel never reads a provider environment variable and never maps a
Decision to a provider block protocol -- that is the adapter's job. Since
issue #1528 the JSON wire format lives in :mod:`kernel.cli`
(``python3 -m kernel``), and the Claude adapter surface
(``hook_norm_event`` / ``hook_decision_exit``) is in
``hooks/1-generic/lib/hook_common.sh``.
"""
from __future__ import annotations

import re
from typing import Optional

from . import cli, containment, git_gate, identity
from .model import Decision, Identity, NormEvent

__all__ = [
    "Decision",
    "Identity",
    "NormEvent",
    "cli",
    "containment",
    "decide",
    "git_gate",
    "identity",
]

_WORKTREE_RE = re.compile(r"isolation\s*[:=]\s*[\"']?worktree\b", re.IGNORECASE)


def _forbidden_dispatch(command: Optional[str]) -> Optional[str]:
    """Return a deny reason for known-forbidden delegation shapes (F3-03)."""
    if not command:
        return None
    if _WORKTREE_RE.search(command):
        return "dispatch.worktree-isolation"
    lowered = command.lower()
    if "orchestrator" in lowered and (
        "subagent" in lowered or "agent" in lowered or "->" in command
    ):
        return "dispatch.orchestrator-respawn"
    return None


def decide(event: NormEvent) -> Decision:
    """Return the kernel verdict for a normalized event (fail-closed).

    A write event without a target path is DENIED (issue #1593): the
    containment gate has no target to judge, so "no verdict" must not become
    an allow. ``containment.check_containment`` keeps returning ``None`` there
    (it only reports on a write *with* a path); the dispatcher owns the
    fail-closed default. This mirrors the deployed hook, where
    ``hook_containment_path.path_verdict`` returns ``BLOCK`` for an empty
    target.
    """
    kind = event.tool_kind

    if kind == "read":
        return Decision.allow("kernel.read")

    if kind == "write":
        if not event.path:
            return Decision.deny("kernel.write-no-path")
        verdict = containment.check_containment(event)
        # A path was present, so the gate must have an opinion by contract;
        # anything else (including a future early ``None``) stays denied.
        return verdict if verdict is not None else Decision.deny("kernel.write-unresolved")

    if kind == "shell":
        result = git_gate.classify_git(event.command)
        audit = {
            "category": result.category,
            "scope": result.scope,
            "subcommand": result.subcommand,
            "identity": identity.resolve_identity(event).__dict__,
        }
        if result.category == "destructive":
            return Decision.deny("git.destructive", audit)
        if result.category == "mutation":
            return Decision.deny("git.mutation", audit)
        return Decision.allow("kernel.shell", audit)

    if kind == "dispatch":
        reason = _forbidden_dispatch(event.command)
        if reason:
            return Decision.deny(reason)
        return Decision.allow("kernel.dispatch")

    return Decision.deny("kernel.invalid-tool-kind")
