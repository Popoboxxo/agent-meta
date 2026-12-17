"""Schema tests for the ``issue-conventions`` section (Issue #1188, T1/T4, AC-1/AC-12/AC-13).

SPEC-issue-label-taxonomy-2026-11-09 §IC-1 contract:

- ``issue-conventions`` is an optional root section, closed on every level
  (``additionalProperties: false``); the only open key is the adapter id under
  ``platform-overrides``.
- Defaults: ``enabled: true``, ``preset: "default"``, ``adapter: "inherit"``,
  ``sync.prune: false``, ``sync.prune-allow: []``,
  ``enforcement.single-axis-per-issue: "error"``, ``templates.mode: "off"``,
  ``templates.force: false``.
- ``platform-overrides.<adapter>`` is the only place for transport overrides and
  accepts ``base-url``/``api``/``ids``/``pagination``/``auth.header``/``defaults`` —
  never ``auth.env`` or ``auth.token``.
- Both ``project.yaml.example`` files carry the same closed section.

Test style follows ``tests/test_artifact_locations_schema.py``.
Run: python -m pytest tests/test_issue_conventions_schema.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "config" / "project-config.schema.json"
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.io import yaml_safe_load  # noqa: E402  (path setup must precede local import)

EXAMPLE_FILES = (
    REPO_ROOT / "howto" / "configs" / "project.yaml.example",
    REPO_ROOT / "templates" / "configs" / "project.yaml.example",
)

IC1_KEYS = frozenset(
    {
        "enabled",
        "preset",
        "adapter",
        "defaults",
        "taxonomy",
        "platform-overrides",
        "mapping",
        "repository",
        "templates",
        "create",
        "sync",
        "enforcement",
    }
)


def _schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _section_schema() -> dict:
    return _schema()["properties"]["issue-conventions"]


def _validate_section(section: dict) -> None:
    """Validate one section inside a minimal full config.

    The section schema uses ``#/$defs/...`` pointers, so it must be validated
    through the document root — a validator built on the sub-schema alone cannot
    resolve them.
    """
    jsonschema.validate(_config(**{"issue-conventions": section}), _schema())


def _config(**extra) -> dict:
    base = {
        "project": {"name": "t", "prefix": "t", "short": "t"},
        "ai-providers": ["Claude"],
    }
    base.update(extra)
    return base


def _section(**body) -> dict:
    return {"issue-conventions": body}


# ── Section shape (AC-1) ───────────────────────────────────────────────────

def test_section_is_closed():
    jsonschema.validate(_config(**_section(enabled=False)), _schema())
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(_config(**_section(bogus=1)), _schema())


def test_section_is_optional():
    """The section is optional: a config without it stays valid and uses the default."""
    jsonschema.validate(_config(), _schema())
    assert _section_schema()["properties"]["enabled"]["default"] is True


def test_defaults_match_ic1():
    props = _section_schema()["properties"]
    assert props["enabled"]["default"] is True
    assert props["preset"]["default"] == "default"
    assert props["adapter"]["default"] == "inherit"
    assert props["sync"]["properties"]["prune"]["default"] is False
    assert props["sync"]["properties"]["prune-allow"]["default"] == []
    assert props["enforcement"]["properties"]["single-axis-per-issue"]["default"] == "error"
    assert props["templates"]["properties"]["mode"]["default"] == "off"
    assert props["templates"]["properties"]["force"]["default"] is False
    assert props["create"]["properties"]["on-missing-label"]["default"] == "warn-and-omit"
    assert props["defaults"]["properties"]["language"]["default"] == "english"


def test_taxonomy_axis_is_closed():
    _validate_section({"taxonomy": {"type": {"enabled": True, "cardinality": "single"}}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"taxonomy": {"type": {"bogus": 1}}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section(
            {"taxonomy": {"type": {"values": {"bug": {"bogus": 1}}}}}
        )


def test_taxonomy_axis_has_no_default_field():
    """K-11: 'exactly one single-axis value' is a runtime rule, not a schema default."""
    axis = _schema()["$defs"]["taxonomyAxis"]
    assert "default" not in axis["properties"]


def test_cardinality_enum():
    _validate_section({"taxonomy": {"area": {"cardinality": "multi"}}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"taxonomy": {"area": {"cardinality": "many"}}})


# ── platform-overrides (AC-1, RVW-1188-03) ─────────────────────────────────

def test_platform_overrides_declared():
    """Adapter ids stay open (a fourth tracker is data, not a schema change)."""
    overrides = _section_schema()["properties"]["platform-overrides"]
    assert isinstance(overrides["additionalProperties"], dict)
    assert overrides["additionalProperties"]["additionalProperties"] is False


def test_platform_override_value_is_closed():
    _validate_section({"platform-overrides": {"acme": {}}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"platform-overrides": {"acme": {"bogus": 1}}})


def test_platform_override_accepts_transport_keys():
    _validate_section(
        {
            "platform-overrides": {
                "acme": {
                    "base-url": "https://tracker.example/api",
                    "api": {"list": {"method": "GET", "path": "/labels"}},
                    "ids": {"op": "list", "key": "id"},
                    "pagination": {"param": "page", "size-param": "per_page", "size": 50},
                    "auth": {"header": "PK: {token}"},
                    "defaults": {
                        "separator": {"single": "/", "multi": "-"},
                        "color-format": "{color}",
                        "label-case": "lower",
                        "max-length": 40,
                        "allowed-pattern": "^[a-z0-9]+$",
                    },
                }
            }
        }
    )


def test_platform_override_rejects_auth_env():
    with pytest.raises(jsonschema.ValidationError):
        _validate_section(
            {"platform-overrides": {"acme": {"auth": {"env": "ACME_TOKEN"}}}}
        )


def test_platform_override_rejects_auth_token():
    with pytest.raises(jsonschema.ValidationError):
        _validate_section(
            {"platform-overrides": {"acme": {"auth": {"token": "ghp_secret"}}}}
        )


def test_platform_override_api_path_must_be_relative_by_shape():
    """The schema closes the operation object; the path rule itself is code (H-3)."""
    with pytest.raises(jsonschema.ValidationError):
        _validate_section(
            {"platform-overrides": {"acme": {"api": {"list": {"method": "GET"}}}}}
        )


# ── Sub-sections ───────────────────────────────────────────────────────────

def test_create_enum():
    _validate_section({"create": {"on-missing-label": "fail"}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"create": {"on-missing-label": "ignore"}})


def test_repository_subsection_closed_and_documented():
    _validate_section({"repository": {"owner": "o", "repo": "r", "project-id": "g%2Fp"}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"repository": {"bogus": "x"}})


def test_templates_subsection_closed():
    _validate_section({"templates": {"mode": "scaffold", "force": True}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"templates": {"bogus": 1}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"templates": {"mode": "auto"}})


def test_separator_is_object_form_only():
    """K-2: one canonical separator shape on every level; a bare string is invalid."""
    _validate_section({"defaults": {"separator": {"single": "/", "multi": "-"}}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"defaults": {"separator": "/"}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_section({"defaults": {"label-separator": "/"}})


# ── Examples stay in sync (RVW2-1188-02) ───────────────────────────────────

@pytest.mark.parametrize("example", EXAMPLE_FILES, ids=lambda p: p.parent.parent.name)
def test_examples_contain_closed_section(example):
    text = example.read_text(encoding="utf-8")
    data = yaml_safe_load(text)
    assert isinstance(data, dict), example
    assert "issue-conventions" in data, f"{example}: section missing"
    section = data["issue-conventions"]
    assert isinstance(section, dict), example
    unknown = sorted(set(section) - IC1_KEYS)
    assert not unknown, f"{example}: unexpected keys {unknown}"
    _validate_section(section)
    assert section.get("enabled", True) is True, example
    # documented but inert keys must be visible in the example text
    for key in ("repository:", "platform-overrides:", "taxonomy:"):
        assert key in text, f"{example}: {key} not documented"


# ── Configuration validator (T4, AC-12/AC-13) ──────────────────────────────
# This block belongs to the T4 commit; the T1 commit ships the file without it.

from lib.issue_conventions import (  # noqa: E402
    TYPE_AXIS_DISABLED_WARNING,
    Axis,
    AxisValue,
    IssueConfigError,
    ResolvedTaxonomy,
    validate_issue_conventions,
)


def _axis(name, *, enabled=True, cardinality="single", values=None, pattern=""):
    vals = values if values is not None else {"v1": AxisValue(name="v1")}
    return Axis(name=name, enabled=enabled, cardinality=cardinality, values=vals,
                allowed_pattern=pattern)


def _resolved(**overrides):
    axes = overrides.pop("axes", None)
    if axes is None:
        axes = {"type": _axis("type"), "priority": _axis("priority"),
                "area": _axis("area", enabled=False, cardinality="multi", values={})}
    return ResolvedTaxonomy(enabled=True, axes=axes, **overrides)


def test_disabled_taxonomy_returns_no_warnings():
    assert validate_issue_conventions(ResolvedTaxonomy(enabled=False)) == ()


def test_enabled_axis_with_empty_values_fails():
    resolved = _resolved(axes={"type": _axis("type", values={})})
    with pytest.raises(IssueConfigError) as exc:
        validate_issue_conventions(resolved)
    assert "taxonomy.type" in str(exc.value)


def test_enabled_with_no_active_axis_fails():
    axes = {
        "type": _axis("type", enabled=False, values={"v1": AxisValue("v1")}),
        "area": _axis("area", enabled=False, cardinality="multi", values={}),
        "priority": _axis("priority", enabled=False, values={"v1": AxisValue("v1")}),
    }
    with pytest.raises(IssueConfigError):
        validate_issue_conventions(ResolvedTaxonomy(enabled=True, axes=axes))


def test_type_axis_disabled_warns_not_raises():
    axes = {
        "type": _axis("type", enabled=False, values={"v1": AxisValue("v1")}),
        "priority": _axis("priority"),
    }
    warnings = validate_issue_conventions(ResolvedTaxonomy(enabled=True, axes=axes))
    assert TYPE_AXIS_DISABLED_WARNING in warnings


def test_invalid_allowed_pattern_fails():
    resolved = _resolved(axes={"type": _axis("type", pattern="[unclosed")})
    with pytest.raises(IssueConfigError) as exc:
        validate_issue_conventions(resolved)
    assert "allowed-pattern" in str(exc.value)


def test_multi_axis_with_scoped_separator_is_allowed_but_documented():
    axes = {
        "type": _axis("type"),
        "area": _axis("area", cardinality="multi", values={"core": AxisValue("core")}),
    }
    warnings = validate_issue_conventions(
        ResolvedTaxonomy(enabled=True, axes=axes,
                         defaults={"separator": {"single": "::", "multi": "::"}})
    )
    assert any("separator.multi" in w for w in warnings)


def test_scoped_separator_without_multi_axis_is_silent():
    warnings = validate_issue_conventions(
        ResolvedTaxonomy(enabled=True,
                         axes={"type": _axis("type")},
                         defaults={"separator": {"single": "::", "multi": "::"}})
    )
    assert warnings == ()



# ── pr-templates section (Issue #957, IC-11, §3.3) ─────────────────────────

PR_TEMPLATES_KEYS = frozenset(
    {"enabled", "mode", "force", "default", "templates", "variables"}
)
PR_TEMPLATES_DOC_REF = "docs/guides/features/pr-templates.md"


def _pr_section_schema() -> dict:
    return _schema()["properties"]["pr-templates"]


def _validate_pr_section(section: dict) -> None:
    jsonschema.validate(_config(**{"pr-templates": section}), _schema())


def test_pr_templates_section_is_closed_and_optional():
    jsonschema.validate(_config(), _schema())
    _validate_pr_section({"enabled": False})
    with pytest.raises(jsonschema.ValidationError):
        _validate_pr_section({"bogus": 1})
    with pytest.raises(jsonschema.ValidationError):
        _validate_pr_section({"enabled": False, "unknown": True})


def test_pr_templates_section_accepts_valid_values():
    _validate_pr_section({
        "enabled": True,
        "mode": "manage",
        "force": True,
        "default": "default",
        "templates": ["default", "bugfix", "release"],
        "variables": {"ticket_prefix": "PROJ"},
    })
    with pytest.raises(jsonschema.ValidationError):
        _validate_pr_section({"mode": "auto"})


def test_pr_templates_defaults_are_pinned():
    props = _pr_section_schema()["properties"]
    assert props["enabled"]["default"] is False
    assert props["mode"]["default"] == "off"
    assert props["force"]["default"] is False
    assert props["default"]["default"] == "default"


def test_pr_templates_mode_enum_matches_issue_template_modes():
    from lib.issue_conventions import ISSUE_TEMPLATE_MODES

    enum = _pr_section_schema()["properties"]["mode"]["enum"]
    assert tuple(enum) == tuple(ISSUE_TEMPLATE_MODES)


def test_pr_templates_templates_and_variables_shapes():
    _validate_pr_section({"templates": ["default", "bugfix"]})
    with pytest.raises(jsonschema.ValidationError):
        _validate_pr_section({"templates": ["default", "default"]})
    with pytest.raises(jsonschema.ValidationError):
        _validate_pr_section({"templates": "default"})
    _validate_pr_section({"variables": {"ticket_prefix": "PROJ"}})
    with pytest.raises(jsonschema.ValidationError):
        _validate_pr_section({"variables": {"ticket_prefix": 42}})


@pytest.mark.parametrize("example", EXAMPLE_FILES, ids=lambda p: p.parent.parent.name)
def test_examples_contain_pr_templates_section(example):
    text = example.read_text(encoding="utf-8")
    data = yaml_safe_load(text)
    assert isinstance(data, dict), example
    assert "pr-templates" in data, f"{example}: pr-templates section missing"
    section = data["pr-templates"]
    assert isinstance(section, dict), example
    assert set(section) <= PR_TEMPLATES_KEYS
    assert section["enabled"] is False
    assert section["mode"] == "off"
    assert section["default"] == "default"
    assert section["templates"] == ["default", "bugfix", "release"]
    assert "ticket_prefix" in (section.get("variables") or {})
    _validate_pr_section(section)
    assert PR_TEMPLATES_DOC_REF in text, f"{example}: doc reference missing"


def test_examples_carry_identical_pr_templates_section():
    sections = [yaml_safe_load(p.read_text(encoding="utf-8"))["pr-templates"]
                for p in EXAMPLE_FILES]
    assert sections[0] == sections[1]
