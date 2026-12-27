"""Local-delegation policy and local-workers resolver helpers (task-2).

Covers IC-1 and AC 22/54/57/67/78/80 of SPEC-local-model-routing:

* ``resolve_local_delegation`` effective shape and per-key precedence
  provider > global > default for ``mode``, ``allowed-roles``,
  ``max-task-size``, ``on-zero-write`` and D10 ``runtime-instructions``.
* Defensive normalization without raising for malformed/non-mapping blocks.
* D10 fail-closed: first scope in which ``runtime-instructions`` is present
  decides; literal booleans keep their value, present non-booleans normalize
  to ``False`` without falling through; absent in both scopes -> ``True``.
* ``resolve_local_workers`` reads only the provider scope and accepts only a
  literal boolean ``True``.
"""
from __future__ import annotations

from scripts.lib import model_resolution, roles

_PROVIDER = "Synthetic"
_OTHER = "OtherProvider"

_DEFAULTS = {
    "mode": "off",
    "allowed-roles": [],
    "max-task-size": None,
    "on-zero-write": "block",
    "runtime-instructions": True,
}


def _resolve_delegation(project_config, provider=_PROVIDER):
    return model_resolution.resolve_local_delegation(project_config, provider)


def _resolve_workers(project_config, provider=_PROVIDER):
    return model_resolution.resolve_local_workers(project_config, provider)


def _project(global_block=None, provider_block=None, provider=_PROVIDER):
    orchestrator: dict = {}
    if global_block is not None:
        orchestrator["local-delegation"] = global_block
    overrides: dict = {}
    if provider_block is not None:
        overrides[provider] = {"local-delegation": provider_block}
    orchestrator["provider-overrides"] = overrides
    return {"orchestrator": orchestrator}


# --------------------------------------------------------------------------
# Red-before anchor tests (task-2)
# --------------------------------------------------------------------------


def test_task_2_local_delegation_defaults():
    assert _resolve_delegation({}) == _DEFAULTS
    assert set(_resolve_delegation({}).keys()) == set(_DEFAULTS.keys())

    # Malformed / non-mapping inputs never raise and normalize to defaults.
    for bad in (None, [], "x", 1, True):
        assert _resolve_delegation(bad) == _DEFAULTS
    for bad_block in (None, "allowlist", ["mode"], 1, True):
        assert _resolve_delegation({"orchestrator": {"local-delegation": bad_block}}) == _DEFAULTS

    # Per-key precedence: provider block wins per key, other keys inherit
    # global, absent keys fall to default.
    project = _project(
        {
            "mode": "allowlist",
            "allowed-roles": ["developer", "tester"],
            "max-task-size": "M",
            "on-zero-write": "escalate",
        },
        {"mode": "all-workers", "max-task-size": "S"},
    )
    assert _resolve_delegation(project) == {
        "mode": "all-workers",
        "allowed-roles": ["developer", "tester"],
        "max-task-size": "S",
        "on-zero-write": "escalate",
        "runtime-instructions": True,
    }
    assert _resolve_delegation(project, _OTHER) == {
        "mode": "allowlist",
        "allowed-roles": ["developer", "tester"],
        "max-task-size": "M",
        "on-zero-write": "escalate",
        "runtime-instructions": True,
    }

    # Provider block overrides global on-zero-write and allowed-roles wholly.
    project = _project(
        {"allowed-roles": ["developer"], "on-zero-write": "block"},
        {"allowed-roles": ["tester"], "on-zero-write": "escalate"},
    )
    effective = _resolve_delegation(project)
    assert effective["allowed-roles"] == ["tester"]
    assert effective["on-zero-write"] == "escalate"
    assert _resolve_delegation(project, _OTHER)["allowed-roles"] == ["developer"]

    # Malformed values normalize defensively (never raise).
    project = _project(
        {
            "mode": "unknown",
            "allowed-roles": "developer",
            "max-task-size": "XL",
            "on-zero-write": "retry",
        }
    )
    effective = _resolve_delegation(project)
    assert effective["mode"] == "off"
    assert effective["allowed-roles"] == []
    assert effective["max-task-size"] is None
    assert effective["on-zero-write"] == "block"

    for bad in (None, 1, True, ["off"], {"mode": "off"}):
        effective = _resolve_delegation(_project({"mode": bad}))
        assert effective["mode"] == "off", repr(bad)
    for bad in (None, 1, True, [], {"allowed": "developer"}):
        effective = _resolve_delegation(_project({"allowed-roles": bad}))
        assert effective["allowed-roles"] == [], repr(bad)
    for bad in (None, 1, True, "L", "xl", [], {"size": "S"}):
        effective = _resolve_delegation(_project({"max-task-size": bad}))
        assert effective["max-task-size"] is None, repr(bad)
    for bad in (None, 1, True, "bogus", [], {"value": "escalate"}):
        effective = _resolve_delegation(_project({"on-zero-write": bad}))
        assert effective["on-zero-write"] == "block", repr(bad)
    # Non-string entries in allowed-roles are filtered out.
    effective = _resolve_delegation(
        _project({"allowed-roles": ["developer", 1, None, {"r": "tester"}, "tester"]})
    )
    assert effective["allowed-roles"] == ["developer", "tester"]

    # A malformed provider local-delegation block falls through to global.
    project = _project({"mode": "allowlist"}, provider_block="not-a-mapping")
    assert _resolve_delegation(project)["mode"] == "allowlist"


def test_task_2_runtime_instructions():
    # Absent in both scopes -> default True.
    assert _resolve_delegation({})["runtime-instructions"] is True
    assert _resolve_delegation(_project())["runtime-instructions"] is True

    # Literal booleans in global scope.
    assert (
        _resolve_delegation(_project({"runtime-instructions": False}))[
            "runtime-instructions"
        ]
        is False
    )
    assert (
        _resolve_delegation(_project({"runtime-instructions": True}))[
            "runtime-instructions"
        ]
        is True
    )

    # Provider literal boolean wins per key over global for that provider only.
    project = _project(
        {"runtime-instructions": False}, {"runtime-instructions": True}
    )
    assert _resolve_delegation(project)["runtime-instructions"] is True
    assert _resolve_delegation(project, _OTHER)["runtime-instructions"] is False

    project = _project(
        {"runtime-instructions": True}, {"runtime-instructions": False}
    )
    assert _resolve_delegation(project)["runtime-instructions"] is False
    assert _resolve_delegation(project, _OTHER)["runtime-instructions"] is True

    # D10 fail-closed: a present non-boolean value normalizes to False without
    # falling through to global/default.
    malformed = [
        "false",
        "true",
        0,
        1,
        None,
        [],
        ["runtime-instructions"],
        {},
        {"value": True},
    ]
    for bad in malformed:
        provider_present = _project(
            {"runtime-instructions": True}, {"runtime-instructions": bad}
        )
        assert (
            _resolve_delegation(provider_present)["runtime-instructions"] is False
        ), repr(bad)
        global_present = _project({"runtime-instructions": bad})
        assert (
            _resolve_delegation(global_present)["runtime-instructions"] is False
        ), repr(bad)

    # Provider-present literal True decides even when global is malformed.
    project = _project(
        {"runtime-instructions": "false"}, {"runtime-instructions": True}
    )
    assert _resolve_delegation(project)["runtime-instructions"] is True

    # Malformed config shapes never raise and resolve to default True.
    for bad_config in (
        None,
        [],
        {"orchestrator": "bad"},
        {"orchestrator": {"local-delegation": "bad"}},
        {"orchestrator": {"provider-overrides": "bad"}},
        {
            "orchestrator": {
                "provider-overrides": {_PROVIDER: "bad"},
            }
        },
        {
            "orchestrator": {
                "provider-overrides": {_PROVIDER: {"local-delegation": "bad"}},
            }
        },
    ):
        assert _resolve_delegation(bad_config)["runtime-instructions"] is True


def test_task_2_local_workers_provider_scope_literal_boolean():
    assert _resolve_workers({}) is False
    assert _resolve_workers(None) is False

    enabled = {
        "orchestrator": {
            "provider-overrides": {_PROVIDER: {"local-workers": True}}
        }
    }
    assert _resolve_workers(enabled) is True
    assert _resolve_workers(enabled, _OTHER) is False

    disabled = {
        "orchestrator": {
            "provider-overrides": {_PROVIDER: {"local-workers": False}}
        }
    }
    assert _resolve_workers(disabled) is False

    # Only literal boolean True counts.
    for bad in ("true", "false", 1, 0, [True], {"enabled": True}, None):
        project = {
            "orchestrator": {
                "provider-overrides": {_PROVIDER: {"local-workers": bad}}
            }
        }
        assert _resolve_workers(project) is False, repr(bad)

    # Global placement is not read.
    global_only = {"orchestrator": {"local-workers": True}}
    assert _resolve_workers(global_only) is False

    # Malformed shapes never raise.
    for bad_config in (
        [],
        "x",
        {"orchestrator": "bad"},
        {"orchestrator": {"provider-overrides": "bad"}},
        {"orchestrator": {"provider-overrides": {_PROVIDER: "bad"}}},
    ):
        assert _resolve_workers(bad_config) is False


def test_task_2_roles_reexports_helpers():
    assert (
        roles.resolve_local_delegation
        is model_resolution.resolve_local_delegation
    )
    assert roles.resolve_local_workers is model_resolution.resolve_local_workers
