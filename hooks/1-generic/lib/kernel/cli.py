"""JSON wire format for the hook kernel (issue #1528, migration steps 2+3).

One entry point for shell adapters::

    NormEvent JSON  --stdin-->  cli.main  --stdout-->  Decision JSON

The kernel never reads a provider environment variable and never emits a
provider-specific block protocol -- mapping a ``Decision`` to Claude's exit
codes / ``permissionDecision`` JSON is the adapter's job
(``hook_decision_exit`` in ``hook_common.sh``). Adapters build the
``NormEvent`` from their own payload contract (``hook_norm_event``) and hand
the JSON over here.

Fail-closed: an input that cannot be turned into a valid ``NormEvent`` (bad
JSON, unknown ``tool_kind``/``identity_source``, non-object) yields a
``deny`` Decision with reason ``kernel.invalid-event`` -- never an allow.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from .model import Decision, NormEvent

#: Fields of :class:`NormEvent`; anything else in the JSON object is ignored
#: so an adapter can carry extra audit data without breaking the kernel.
_EVENT_FIELDS = (
    "tool_kind", "path", "command", "cwd", "project_dir",
    "agent_id", "declared_agent", "identity_source", "event",
)


def event_from_dict(data: Any) -> NormEvent:
    """Build a :class:`NormEvent` from its JSON form.

    :raises ValueError: when ``data`` is not an object or carries an invalid
        ``tool_kind``/``identity_source`` (NormEvent validates both).
    """
    if not isinstance(data, dict):
        raise ValueError("NormEvent must be a JSON object")
    # Only keys actually present: an absent optional field must fall back to
    # the NormEvent default (e.g. identity_source="none"), never to None --
    # None is invalid for identity_source and would reject a valid event.
    return NormEvent(**{key: data[key] for key in _EVENT_FIELDS if key in data})


def decision_to_dict(decision: Decision) -> Dict[str, Any]:
    """Return the JSON form of ``decision`` (outcome, reason, audit)."""
    return {
        "outcome": decision.outcome,
        "reason": decision.reason,
        "audit": decision.audit,
    }


def main(argv: List[str], stdin: str) -> int:
    """Read one NormEvent JSON from ``stdin`` and print the Decision JSON.

    ``argv`` is reserved (no options today); a non-empty argument list is a
    usage error and returns 2 without output.
    """
    if argv:
        return 2
    # Imported here, not at module level: kernel/__init__.py imports this
    # module before it defines decide(), so a top-level import would see a
    # partially initialized package (circular import).
    from . import decide
    try:
        decision = decide(event_from_dict(json.loads(stdin)))
    except Exception as exc:  # malformed JSON, invalid event, kernel crash
        decision = Decision.deny(
            "kernel.invalid-event", {"error": str(exc), "exception": type(exc).__name__}
        )
    print(json.dumps(decision_to_dict(decision), sort_keys=True))
    return 0
