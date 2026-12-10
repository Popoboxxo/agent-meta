"""Per-role model literals in the provider transform (OMR-07, IC-2, AC-7).

``_apply_agent_transform`` resolves the emitted ``model:`` literal with this
precedence (highest first):

1. project ``orchestrator.provider-overrides.<P>.model-literal-overrides.<role>``
2. registry ``model-literal-overrides.<role>`` (``config/ai-providers.yaml``)
3. provider-wide ``model-literal``
4. ``resolve_model()``

The tests use the real provider/role registry (no mocking); role names are read
from ``load_roles_config`` instead of being hardcoded.

Run: python3 -m pytest tests/test_provider_transform_model_literal.py -q
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

from scripts.lib.log import SyncLog
from scripts.lib.provider_transform import transform_agent_content_for_provider
from scripts.lib.providers import load_providers_config
from scripts.lib.roles import load_roles_config, resolve_model

REPO_ROOT = Path(__file__).resolve().parents[1]

# Gemini carries a provider-wide ``model-literal`` and an injecting transform.
_PROVIDER = "Gemini"

_PROVIDER_CONFIG = load_providers_config(REPO_ROOT)


def _roles() -> list:
    return list(load_roles_config(REPO_ROOT)["roles"])


def _role() -> str:
    return _roles()[0]


def _other_role() -> str:
    primary = _role()
    return next(r for r in _roles() if r != primary)


def _sample_agent_content() -> str:
    return (
        "---\n"
        "name: template-agent\n"
        'version: "1.0.0"\n'
        "description: old description\n"
        "tools:\n"
        "  - Read\n"
        "---\n"
        "\n"
        "Body content.\n"
    )


def _transform(
    role: str,
    project_config: dict | None = None,
    provider_config: dict | None = None,
) -> dict:
    """Run the provider transform and return the emitted frontmatter."""
    config = provider_config if provider_config is not None else _PROVIDER_CONFIG
    log = SyncLog()
    out = transform_agent_content_for_provider(
        _sample_agent_content(),
        _PROVIDER,
        role,
        role,
        "desc",
        f"1-generic/{role}.md@1.0.0",
        project_config or {},
        REPO_ROOT,
        REPO_ROOT,
        REPO_ROOT / ".gemini" / "agents" / f"{role}.md",
        config,
        log,
    )
    block = out.split("---", 2)[1]
    parsed = yaml.safe_load(block)
    assert isinstance(parsed, dict)
    return parsed


def _provider_literal() -> str:
    return _PROVIDER_CONFIG[_PROVIDER]["model-literal"]


def _config_with_registry_override(role: str, literal: str) -> dict:
    config = copy.deepcopy(_PROVIDER_CONFIG)
    config[_PROVIDER]["model-literal-overrides"] = {role: literal}
    return config


def test_role_literal_beats_provider_literal() -> None:
    role = _role()
    config = _config_with_registry_override(role, "pro")

    frontmatter = _transform(role, provider_config=config)

    assert frontmatter["model"] == "pro"
    assert frontmatter["model"] != _provider_literal()


def test_other_roles_keep_provider_literal() -> None:
    role = _role()
    other = _other_role()
    config = _config_with_registry_override(role, "pro")

    frontmatter = _transform(other, provider_config=config)

    assert frontmatter["model"] == _provider_literal()


def test_no_literal_override_keeps_resolve_model() -> None:
    role = _role()
    config = copy.deepcopy(_PROVIDER_CONFIG)
    config[_PROVIDER].pop("model-literal", None)
    config[_PROVIDER].pop("model-literal-overrides", None)
    expected = resolve_model(
        role, {}, REPO_ROOT, provider=_PROVIDER, provider_config=config,
    )
    assert expected, "fixture sanity: resolve_model must yield a model id"

    frontmatter = _transform(role, provider_config=config)

    assert frontmatter["model"] == expected


def test_project_override_beats_registry() -> None:
    role = _role()
    config = _config_with_registry_override(role, "pro")
    project_config = {
        "orchestrator": {
            "provider-overrides": {
                _PROVIDER: {
                    "model-literal-overrides": {role: "flash"},
                },
            },
        },
    }

    frontmatter = _transform(role, project_config=project_config, provider_config=config)

    assert frontmatter["model"] == "flash"
