"""Opt-in Antigravity subagent frontmatter fields (issue #1535).

The documented custom-agent fields ``mainAgent``, ``subagent`` and
``commandExecutionPolicy`` (https://antigravity.google/docs/subagents,
retrieved 2026-11-30) are emitted only on the Antigravity surface (the
``antigravity-frontmatter`` transform key of the antigravity profile) and only
for the field whose capability flag is set. Default render stays byte-identical.

Run: python3 -m pytest tests/test_antigravity_subagent_fields.py -v
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.artifact_validate import validate_frontmatter  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.provider_transform import transform_agent_content_for_provider  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402

_CONTENT = "# Developer\n\nBody text.\n"

_FIELDS = {
    "mainAgent": "antigravity-agent-main-agent",
    "subagent": "antigravity-agent-subagent",
    "commandExecutionPolicy": "antigravity-agent-command-execution-policy",
}
_VALUES = {
    "mainAgent": False,
    "subagent": True,
    "commandExecutionPolicy": "eager",
}


def _config(profile: str | None = "antigravity", fields: dict | None = None) -> dict:
    options: dict = {}
    if profile is not None:
        options["surface-profile"] = profile
    if fields is not None:
        options["subagent-fields"] = fields
    return {"provider-options": {"Gemini": options}}


def _render(
    tmp_path: Path,
    config: dict,
    caps: dict | None = None,
    role: str = "developer",
    log: SyncLog | None = None,
) -> tuple[str, SyncLog]:
    log = log or SyncLog()
    provider_config = load_providers_config(_REPO_ROOT, config)
    content = transform_agent_content_for_provider(
        _CONTENT, "Gemini", role, role, "desc", "tpl",
        config, _REPO_ROOT, tmp_path, tmp_path / f"{role}.md",
        provider_config, log,
        provider_capabilities={"Gemini": caps or {}},
    )
    return content, log


def _frontmatter(content: str) -> dict:
    import yaml

    block = content.split("---", 2)[1]
    return yaml.safe_load(block)


def test_default_render_is_byte_identical(tmp_path):
    """No configured fields -> no field, with or without flags."""
    content, _ = _render(
        tmp_path, _config(fields=None),
        caps={flag: True for flag in _FIELDS.values()},
    )

    assert set(_frontmatter(content)) & set(_FIELDS) == set()


@pytest.mark.parametrize("field,flag", sorted(_FIELDS.items()))
def test_each_flag_emits_exactly_its_field(tmp_path, field, flag):
    content, _ = _render(
        tmp_path,
        _config(fields={"developer": dict(_VALUES)}),
        caps={flag: True},
    )

    fm = _frontmatter(content)
    assert fm[field] == _VALUES[field]
    assert set(fm) & set(_FIELDS) == {field}


def test_flag_without_configured_value_emits_nothing(tmp_path):
    content, _ = _render(
        tmp_path, _config(fields={"developer": {}}),
        caps={flag: True for flag in _FIELDS.values()},
    )

    assert set(_frontmatter(content)) & set(_FIELDS) == set()


def test_configured_value_without_flag_warns_and_emits_nothing(tmp_path):
    content, log = _render(
        tmp_path, _config(fields={"developer": {"mainAgent": False}}), caps={},
    )

    assert "mainAgent" not in _frontmatter(content)
    assert any("antigravity-agent-main-agent" in w for w in log.warnings)


@pytest.mark.parametrize(
    "field,value",
    [
        ("mainAgent", "no"),
        ("subagent", 1),
        ("commandExecutionPolicy", "sometimes"),
    ],
)
def test_invalid_value_warns_and_is_never_emitted(tmp_path, field, value):
    content, log = _render(
        tmp_path,
        _config(fields={"developer": {field: value}}),
        caps={_FIELDS[field]: True},
    )

    assert field not in _frontmatter(content)
    assert any("invalid value" in w for w in log.warnings)


@pytest.mark.parametrize("profile", [None, "gemini-cli"])
def test_fields_are_antigravity_surface_only(tmp_path, profile):
    """Without the antigravity profile the transform key is absent -> warn."""
    content, log = _render(
        tmp_path,
        _config(profile=profile, fields={"developer": dict(_VALUES)}),
        caps={flag: True for flag in _FIELDS.values()},
    )

    assert set(_frontmatter(content)) & set(_FIELDS) == set()
    assert any("antigravity-frontmatter" in w for w in log.warnings)


def test_non_bool_flag_never_emits(tmp_path):
    content, _ = _render(
        tmp_path,
        _config(fields={"developer": {"mainAgent": False}}),
        caps={"antigravity-agent-main-agent": "true"},
    )

    assert "mainAgent" not in _frontmatter(content)


def test_emitted_fields_pass_the_frontmatter_contract(tmp_path):
    """--validate proxy: the rendered keys are in the declared allow-list."""
    content, _ = _render(
        tmp_path,
        _config(fields={"developer": dict(_VALUES)}),
        caps={flag: True for flag in _FIELDS.values()},
    )
    provider_config = load_providers_config(_REPO_ROOT, _config())
    transform = provider_config["Gemini"]["agent-transform"]
    allowed = set(transform["validate-allowed-keys"])

    findings = validate_frontmatter(
        content,
        allowed_fields=allowed,
        required_fields={"name", "description"},
        reject_fields=set(transform.get("reject-fields") or []),
        path="developer.md",
    )

    assert findings == []
