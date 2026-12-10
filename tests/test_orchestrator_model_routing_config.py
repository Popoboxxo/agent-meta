"""Schema and load-time validation tests for orchestrator model routing.

Part 1 (OMR-01) -- SPEC-ORCHESTRATOR-MODEL-ROUTING-2026-12-07 (IC-1,
AC-1/AC-8/AC-9/AC-17): ``config/project-config.schema.json`` must accept the
orthogonal routing axis under ``orchestrator`` (global) and
``orchestrator.provider-overrides.<P>``:

- ``model`` (pin, string), ``model-routing`` (``static`` default |
  ``orchestrator-decides``), ``ignore-tiers``/``ignore-free``/
  ``ignore-preferred`` and ``allow-free-for-security`` (booleans, false).
- Provider scope additionally carries the collectors (``free-models``/
  ``preferred-models``, each a list of string or ``{model, best_for}``) and
  ``model-literal-overrides`` (role -> literal StringMap).
- ``orchestrator.provider-overrides.<P>`` keeps ``additionalProperties: false``
  so a typo stays a validation error instead of a silently ignored key.

The keys are additive only: a config without them still validates (AC-1).

Part 2 (OMR-09) -- the load-time IC-5 matrix of
``scripts.lib.config._validate_model_routing``: every ERROR code exits 1
(``pytest.raises(SystemExit)``), the cross-scope ``model-routing.inert`` case
stays non-fatal (its WARNING is owned by the consistency check, OMR-13), and
``model-routing.empty-pool`` never fires on registry defaults alone.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scripts.lib.active_set import ActiveSet
from scripts.lib.config import _validate_model_routing

jsonschema = pytest.importorskip("jsonschema")

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_PATH = _REPO_ROOT / "config" / "project-config.schema.json"


def _schema() -> dict:
    with _SCHEMA_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _validator() -> "jsonschema.Draft7Validator":
    return jsonschema.Draft7Validator(_schema())


def _config(**extra) -> dict:
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
    }
    base.update(extra)
    return base


def _errors(config: dict) -> list:
    return sorted(_validator().iter_errors(config), key=lambda e: list(e.path))


def _full_block() -> dict:
    return {
        "model": "powerful",
        "model-routing": "orchestrator-decides",
        "ignore-tiers": True,
        "ignore-free": False,
        "ignore-preferred": True,
        "allow-free-for-security": True,
        "provider-overrides": {
            "Opencode": {
                "model": "opencode-go/kimi-k3",
                "model-routing": "orchestrator-decides",
                "ignore-tiers": True,
                "ignore-free": False,
                "ignore-preferred": True,
                "allow-free-for-security": False,
                "free-models": [
                    {
                        "model": "opencode-go/deepseek-v4.1-flash",
                        "best_for": "Schnelle Routine-Tasks, einfache Bugfixes",
                    },
                    "opencode-go/qwen3.7-plus",
                ],
                "preferred-models": [
                    {
                        "model": "opencode-go/deepseek-v4-pro",
                        "best_for": "Komplexe Architektur, Security-Reviews",
                    }
                ],
                "model-literal-overrides": {"orchestrator": "pro"},
            }
        },
    }


def test_orchestrator_model_routing_schema_accepts_full_block():
    errors = _errors(_config(orchestrator=_full_block()))
    assert errors == [], "\n".join(f"{list(e.path)}: {e.message}" for e in errors)

    # The block is declarative: defaults and enums are pinned so a later edit
    # cannot silently change the contract the validator (OMR-09) relies on.
    orch = _schema()["properties"]["orchestrator"]["properties"]
    assert orch["model-routing"]["enum"] == ["static", "orchestrator-decides"]
    assert orch["model-routing"]["default"] == "static"
    assert orch["model"]["type"] == "string"
    for flag in (
        "ignore-tiers",
        "ignore-free",
        "ignore-preferred",
        "allow-free-for-security",
    ):
        assert orch[flag]["type"] == "boolean", flag
        assert orch[flag]["default"] is False, flag

    provider = orch["provider-overrides"]["additionalProperties"]
    assert provider["additionalProperties"] is False
    for key in (
        "model",
        "model-routing",
        "ignore-tiers",
        "ignore-free",
        "ignore-preferred",
        "allow-free-for-security",
        "free-models",
        "preferred-models",
        "model-literal-overrides",
    ):
        assert key in provider["properties"], key


def test_orchestrator_model_routing_schema_rejects_unknown_enum():
    for scope in ("global", "provider"):
        orchestrator = {"model-routing": "dynamic"}
        if scope == "provider":
            orchestrator = {"provider-overrides": {"Opencode": {"model-routing": "dynamic"}}}
        errors = _errors(_config(orchestrator=orchestrator))
        assert errors, f"{scope}: `model-routing: dynamic` must be rejected"
        messages = " ".join(e.message for e in errors)
        assert "dynamic" in messages, messages
        assert "orchestrator-decides" in messages, messages


def test_orchestrator_provider_override_rejects_unknown_key():
    errors = _errors(
        _config(orchestrator={"provider-overrides": {"Opencode": {"bogus": 1}}})
    )
    assert errors, "provider-overrides must keep additionalProperties: false"


def test_orchestrator_model_routing_absence_is_valid():
    assert _errors(_config()) == []


# ===========================================================================
# Part 2 -- load-time validation matrix (OMR-09, IC-5)
# ===========================================================================

# A minimal two-provider registry. Entries are deliberately small: the
# validator only reads model-format, model-tiers, the collectors and (per test)
# agent-transform.model-pattern / model-catalog.
_PROVIDERS: dict = {
    "Claude": {
        "model-format": "{model}",
        "model-tiers": {
            "nano": "claude-haiku-5-5",
            "fast": "claude-haiku-5-5",
            "balanced": "claude-sonnet-5-5",
            "powerful": "claude-opus-5-5",
        },
        "free-models": [],
        "preferred-models": [],
    },
    "Opencode": {
        "model-format": "{model}",
        "model-tiers": {
            "fast": "opencode-fast",
            "balanced": "opencode-balanced",
            "powerful": "opencode-powerful",
        },
        "free-models": ["opencode-free-1"],
        "preferred-models": ["opencode-preferred-1"],
    },
}


def _active_set(*roles: str) -> ActiveSet:
    role_set = frozenset(roles)
    return ActiveSet(
        roles=role_set,
        routable=role_set,
        known_roles=role_set,
        sources={role: "framework" for role in roles},
        gates={},
        gate_dropped=(),
        missing_template=(),
        producers={},
        raw_roles=None,
    )


def _run(config: dict, *, active=(), providers: dict | None = None) -> None:
    _validate_model_routing(
        config,
        Path("project.yaml"),
        copy.deepcopy(_PROVIDERS if providers is None else providers),
        _active_set(*active),
    )


def _base(orchestrator: dict | None = None, **extra) -> dict:
    config: dict = {"ai-providers": ["Claude", "Opencode"]}
    if orchestrator is not None:
        config["orchestrator"] = orchestrator
    config.update(extra)
    return config


def _expect_error(capsys, config: dict, code: str, *, active=(), providers=None) -> str:
    with pytest.raises(SystemExit) as excinfo:
        _run(config, active=active, providers=providers)
    assert excinfo.value.code == 1
    stderr = capsys.readouterr().err
    assert code in stderr, f"expected {code!r} in stderr:\n{stderr}"
    return stderr


def _expect_ok(capsys, config: dict, *, active=(), providers=None) -> str:
    _run(config, active=active, providers=providers)
    stderr = capsys.readouterr().err
    assert "ERROR" not in stderr, stderr
    return stderr


# ---------------------------------------------------------------------------
# model-routing.invalid / main-chat-conflict / inert (AC-8)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("case", "orchestrator", "code"),
    [
        ("invalid", {"model-routing": "dynamic"}, "model-routing.invalid"),
        (
            "invalid",
            {"provider-overrides": {"Opencode": {"model-routing": "dynamic"}}},
            "model-routing.invalid",
        ),
        (
            "main-chat-conflict",
            {"model-routing": "orchestrator-decides", "mode": "main-chat"},
            "model-routing.main-chat-conflict",
        ),
        (
            "main-chat-conflict",
            {
                "provider-overrides": {
                    "Opencode": {
                        "model-routing": "orchestrator-decides",
                        "mode": "main-chat",
                    }
                }
            },
            "model-routing.main-chat-conflict",
        ),
    ],
)
def test_routing_mode_matrix_errors(case, orchestrator, code, capsys):
    _expect_error(capsys, _base(orchestrator), code)


def test_routing_mode_matrix_inert(capsys):
    # Cross-scope is inert, never an error: a provider override `decides` under
    # a global `main-chat` (and the reverse) has no consumer, so it must not
    # exit. The `model-routing.inert` WARNING is the consistency check's
    # (OMR-13, IC-9) -- OMR-09 owns no duplicate.
    _expect_ok(
        capsys,
        _base(
            {
                "mode": "main-chat",
                "provider-overrides": {
                    "Opencode": {"model-routing": "orchestrator-decides"}
                },
            }
        ),
    )
    _expect_ok(
        capsys,
        _base(
            {
                "model-routing": "orchestrator-decides",
                "provider-overrides": {"Opencode": {"mode": "main-chat"}},
            }
        ),
    )


# ---------------------------------------------------------------------------
# model-routing.override-all-conflict / inherit-conflict and
# orchestrator-model.conflict (AC-9)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("case", "config", "code"),
    [
        (
            "override-all-conflict",
            _base(
                {
                    "provider-overrides": {
                        "Opencode": {"model-routing": "orchestrator-decides"}
                    }
                },
                **{"model-override-all": {"Opencode": "powerful"}},
            ),
            "model-routing.override-all-conflict",
        ),
        (
            "inherit-conflict",
            _base(
                {"model-routing": "orchestrator-decides"},
                **{"model-inherit-main-chat": {"Opencode": True}},
            ),
            "model-routing.inherit-conflict",
        ),
        (
            "conflict",
            _base({"model": "fast"}, **{"model-inherit-main-chat": {"Opencode": True}}),
            "orchestrator-model.conflict",
        ),
    ],
)
def test_model_block_conflicts(case, config, code, capsys):
    _expect_error(capsys, config, code)


# ---------------------------------------------------------------------------
# orchestrator-model.unresolved / ignored-source / global-nonportable /
# double-pin (AC-7)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("case", "config", "code"),
    [
        ("unresolved", _base({"model": "ultra"}), "orchestrator-model.unresolved"),
        (
            "ignored-source",
            {
                "ai-providers": ["Opencode"],
                "orchestrator": {"model": "free", "ignore-free": True},
            },
            "orchestrator-model.ignored-source",
        ),
        (
            "global-nonportable",
            _base({"model": "opencode-go/kimi-k3"}),
            "orchestrator-model.global-nonportable",
        ),
        (
            "double-pin",
            _base(
                {
                    "model": "fast",
                    "provider-overrides": {
                        "Opencode": {
                            "model-literal-overrides": {"orchestrator": "pro"}
                        }
                    },
                }
            ),
            "orchestrator-model.double-pin",
        ),
    ],
)
def test_orchestrator_pin(case, config, code, capsys):
    _expect_error(capsys, config, code)


# ---------------------------------------------------------------------------
# model-routing.empty-pool / ignore-type (AC-9)
# ---------------------------------------------------------------------------

def test_ignore_flags(capsys):
    _expect_error(
        capsys,
        {
            "ai-providers": ["Claude"],
            "orchestrator": {
                "ignore-tiers": True,
                "ignore-free": True,
                "ignore-preferred": True,
            },
        },
        "model-routing.empty-pool",
    )

    # Registry defaults alone never trigger the empty-pool error.
    _expect_ok(capsys, _base())

    _expect_error(
        capsys,
        {"ai-providers": ["Opencode"], "orchestrator": {"ignore-tiers": "yes"}},
        "model-routing.ignore-type",
    )


# ---------------------------------------------------------------------------
# model-routing.security-free-only (AC-10)
# ---------------------------------------------------------------------------

def test_security_free_only(capsys):
    free_only = {
        "ai-providers": ["Opencode"],
        "orchestrator": {"ignore-tiers": True, "ignore-preferred": True},
    }
    _expect_error(capsys, free_only, "model-routing.security-free-only", active=("code-reviewer",))

    # The opt-in is the documented escape hatch (no error; the consistency
    # WARNING model-routing.security-free-optin is OMR-13's).
    _expect_ok(
        capsys,
        {
            "ai-providers": ["Opencode"],
            "orchestrator": {
                "ignore-tiers": True,
                "ignore-preferred": True,
                "allow-free-for-security": True,
            },
        },
        active=("code-reviewer",),
    )

    # No active security role -> no error.
    _expect_ok(capsys, free_only)


# ---------------------------------------------------------------------------
# model-collector.* / model-literal.unknown-role (AC-13)
# ---------------------------------------------------------------------------

def _collector_providers(**opencode_extra) -> dict:
    providers = copy.deepcopy(_PROVIDERS)
    providers["Opencode"].update(opencode_extra)
    return providers


def test_collector_entries(capsys):
    opencode = {"ai-providers": ["Opencode"]}

    # duplicate -- inside one list ...
    _expect_error(
        capsys,
        {**opencode, "orchestrator": {"provider-overrides": {
            "Opencode": {"free-models": ["dup", "dup"]}}}},
        "model-collector.duplicate",
    )
    # ... and across free union preferred.
    _expect_error(
        capsys,
        {**opencode, "orchestrator": {"provider-overrides": {
            "Opencode": {"free-models": ["shared"], "preferred-models": ["shared"]}}}},
        "model-collector.duplicate",
    )

    # empty-model: empty and non-string ids are rejected before normalization.
    for bad in ({"model": ""}, {"model": 5}, {"best_for": "no model"}):
        _expect_error(
            capsys,
            {**opencode, "orchestrator": {"provider-overrides": {
                "Opencode": {"free-models": [bad]}}}},
            "model-collector.empty-model",
        )

    # best-for-invalid: empty, multi-line and >120 chars.
    for bad in ("", "line one\nline two", "x" * 121):
        _expect_error(
            capsys,
            {**opencode, "orchestrator": {"provider-overrides": {
                "Opencode": {"free-models": [{"model": "ok", "best_for": bad}]}}}},
            "model-collector.best-for-invalid",
        )

    # invalid-model: v2 model-pattern ...
    _expect_error(
        capsys,
        {**opencode, "orchestrator": {"provider-overrides": {
            "Opencode": {"free-models": ["no-slash"]}}}},
        "model-collector.invalid-model",
        providers=_collector_providers(
            **{
                "agent-transform": {"model-pattern": r"^[^/]+/[^/]+$"},
                "preferred-models": [],
            }
        ),
    )
    # ... and model-catalog containment, but only when the provider declares it.
    catalog = _collector_providers(
        **{"model-catalog": ["opencode-free-1"], "preferred-models": []}
    )
    _expect_error(
        capsys,
        {**opencode, "orchestrator": {"provider-overrides": {
            "Opencode": {"free-models": ["not-in-catalog"]}}}},
        "model-collector.invalid-model",
        providers=catalog,
    )
    _expect_ok(
        capsys,
        {**opencode, "orchestrator": {"provider-overrides": {
            "Opencode": {"free-models": ["not-in-catalog"]}}}},
        providers=_collector_providers(),  # no catalog -> containment is off (Q6)
    )

    # unknown-provider: a provider-overrides key outside the registry.
    _expect_error(
        capsys,
        _base({"provider-overrides": {"Bogus": {"ignore-free": True}}}),
        "model-collector.unknown-provider",
    )

    # model-literal.unknown-role against the roles registry.
    _expect_error(
        capsys,
        _base({"provider-overrides": {"Opencode": {
            "model-literal-overrides": {"definitely-not-a-role": "pro"}}}}),
        "model-literal.unknown-role",
    )
    _expect_ok(
        capsys,
        _base({"provider-overrides": {"Opencode": {
            "model-literal-overrides": {"orchestrator": "pro"}}}}),
    )
