"""Resolver, axis-gate, projection and explain tests (Issue #1188, T5-T8).

Covers AC-14 (seven precedence levels with ``source``), AC-15 (both sources
visible), AC-11 (disabled axis yields no labels), AC-2b (cardinality-specific
separator) and AC-20 (label-name limits before any HTTP).

Run: python -m pytest tests/test_issue_conventions_resolver.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.issue_conventions import (  # noqa: E402
    Axis,
    IssueConfigError,
    ResolvedTaxonomy,
    project_label,
    format_color,
    resolve_issue_conventions,
    render_explain,
    validate_label_name,
)


# ---------------------------------------------------------------------------
# tmp_path fixtures: a presets file + a single-adapter registry
# ---------------------------------------------------------------------------

_ADAPTERS = """\
adapters:
  gitlab:
    kind: http
    auth:
      env: GITLAB_TOKEN
      header: "PRIVATE-TOKEN: {token}"
    base-url: "https://gitlab.com/api/v4"
    defaults:
      separator:
        single: "::"
        multi: "-"
      color-format: "#{color}"
      label-case: lower
      max-length: 50
      allowed-pattern: "^[a-z0-9][a-z0-9:_/-]*$"
    pagination:
      param: page
      size-param: per_page
      size: 100
    api:
      list:
        method: GET
        path: "/projects/{project_id}/labels"
      create:
        method: POST
        path: "/projects/{project_id}/labels"
      update:
        method: PUT
        path: "/projects/{project_id}/labels/{name}"
      delete:
        method: DELETE
        path: "/projects/{project_id}/labels/{name}"
    capabilities: [labels, scoped-labels, issue-templates]
"""

_PRESETS = """\
presets:
  default:
    taxonomy:
      type:
        enabled: true
        cardinality: single
        values:
          bug:
            color: "d73a4a"
            description: "Bug"
          feature:
            color: "0e8a16"
            description: "Feature"
      area:
        enabled: false
        cardinality: multi
        values: {}
      priority:
        enabled: true
        cardinality: single
        values:
          P2:
            color: "fbca04"
            description: "Planned"
    mapping:
      fix: bug
      feat: feature
"""

_PRESETS_SMALL = """\
presets:
  default:
    taxonomy:
      type:
        enabled: true
        cardinality: single
        values:
          bug:
            color: "d73a4a"
            description: "Bug"
      priority:
        enabled: true
        cardinality: single
        values:
          P2:
            color: "fbca04"
            description: "Planned"
    mapping:
      fix: bug
"""


def _root(tmp_path: Path, presets: str = _PRESETS,
          adapters: str = _ADAPTERS) -> Path:
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "issue-conventions-presets.yaml").write_text(
        presets, encoding="utf-8")
    (config_dir / "issue-adapters.yaml").write_text(adapters, encoding="utf-8")
    return tmp_path


def _project(**section) -> dict:
    section.setdefault("enabled", True)
    return {"issue-conventions": section, "git": {"platform": "gitlab"}}


def _real_root() -> Path:
    return REPO_ROOT


# ---------------------------------------------------------------------------
# T5: seven precedence levels (AC-14)
# ---------------------------------------------------------------------------

def test_level1_project_platform_override_wins(tmp_path):
    root = _root(tmp_path)
    config = _project(**{"platform-overrides": {
        "gitlab": {"taxonomy": {"type": {"values": {"bug": {"color": "000000"}}}}},
    }})
    resolved = resolve_issue_conventions(config, root)
    assert resolved.sources["taxonomy.type.values.bug.color"] == (
        "project:platform-overrides:gitlab")
    assert resolved.axes["type"].values["bug"].color == "000000"


def test_level2_project_wins(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": True}}), root)
    assert resolved.axes["area"].enabled is True
    assert resolved.sources["taxonomy.area.enabled"] == "project"
    assert resolved.overridden_sources["taxonomy.area.enabled"]


def test_level3_project_preset_source(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(preset="default"), root)
    assert resolved.sources["taxonomy.type.enabled"] == "project:preset:default"


def test_level4_framework_platform_source():
    resolved = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        _real_root())
    assert resolved.sources["defaults.separator.single"] == (
        "framework:platform:gitlab")
    assert resolved.projection.separator_single.value == "::"


def test_level5_framework_preset_source(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    assert resolved.sources["taxonomy.type.enabled"] == "preset:default"


def test_level6_adapter_default_source(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    assert resolved.sources["defaults.separator.single"] == "adapter:gitlab"
    assert resolved.projection.separator_single.value == "::"


def test_level7_schema_default_source(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    assert resolved.sources["taxonomy.type.max-length"] == "schema-default"
    assert resolved.axes["type"].max_length == 50
    assert resolved.sources["defaults.title-format"] == "schema-default"


def test_ac14_order_platform_beats_preset(tmp_path):
    presets = _PRESETS.replace(
        "    mapping:\n      fix: bug\n      feat: feature\n",
        "    defaults:\n      separator:\n        single: \"/\"\n"
        "    mapping:\n      fix: bug\n      feat: feature\n",
    ) + """\
platform:
  gitlab:
    defaults:
      separator:
        single: "::"
"""
    root = _root(tmp_path, presets=presets)
    resolved = resolve_issue_conventions(_project(), root)
    assert resolved.projection.separator_single.value == "::"
    assert resolved.projection.separator_single.source == (
        "framework:platform:gitlab")


def test_project_beats_platform_for_enabled(tmp_path):
    presets = _PRESETS + """\
platform:
  gitlab:
    taxonomy:
      area:
        enabled: false
"""
    root = _root(tmp_path, presets=presets)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": True}}), root)
    assert resolved.axes["area"].enabled is True
    assert resolved.sources["taxonomy.area.enabled"] == "project"
    assert "framework:platform:gitlab" in (
        resolved.overridden_sources["taxonomy.area.enabled"])


def test_platform_default_never_renames(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(
        _project(**{"platform-overrides": {"gitlab": {"taxonomy": {"type": {
            "values": {"user-error": {"color": "ededed"}}}}}}}),
        root)
    assert "user-error" in resolved.axes["type"].values
    assert resolved.axes["type"].values["user-error"].source == (
        "project:platform-overrides:gitlab")


def test_source_strings_exact(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    assert resolved.sources["taxonomy.type.enabled"] == "preset:default"   # L5
    assert resolved.sources["defaults.separator.single"] == "adapter:gitlab"  # L6
    assert resolved.sources["taxonomy.type.max-length"] == "schema-default"  # L7

    explicit = resolve_issue_conventions(_project(preset="default"), root)
    assert explicit.sources["taxonomy.type.enabled"] == "project:preset:default"

    real = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        _real_root())
    assert real.sources["defaults.separator.single"] == "framework:platform:gitlab"

    project = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": False}}), root)
    assert project.sources["taxonomy.area.enabled"] == "project"


# ---------------------------------------------------------------------------
# T6: axis gate and enabled:false (AC-9 / AC-11)
# ---------------------------------------------------------------------------

def test_area_disabled_yields_no_labels(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    assert resolved.axes["area"].enabled is False
    assert resolved.axes["area"].values == {}
    assert [a.name for a in resolved.active_axes()] == ["priority", "type"]
    assert not any(path.startswith("taxonomy.area.values")
                   for path in resolved.sources)


def test_missing_section_defaults_to_enabled():
    """#1211 AC-1: an absent section uses the enabled default."""
    resolved = resolve_issue_conventions({}, _real_root())
    assert resolved.enabled is True
    assert resolved.adapter == "github"
    assert resolved.axes["type"].enabled is True
    assert resolved.axes["type"].values


def test_disabled_returns_neutral_model():
    resolved = resolve_issue_conventions(
        {"issue-conventions": {"enabled": False}}, _real_root())
    assert resolved.enabled is False
    assert resolved.axes == {}
    assert resolved.mapping == {}
    assert resolved.projection.sources == {}
    assert resolved.sources == {}


def test_language_still_resolves_when_disabled():
    resolved = resolve_issue_conventions(
        {"issue-conventions": {"enabled": False},
         "conventions": {"issues": {"language": "german"}}}, _real_root())
    assert resolved.enabled is False
    assert resolved.language == "german"


def test_disabled_ignores_section_language():
    """AC-9: a non-activated section must not change today's ISSUE_LANGUAGE."""
    resolved = resolve_issue_conventions(
        {"issue-conventions": {"enabled": False,
                               "defaults": {"language": "german"}}},
        _real_root())
    assert resolved.enabled is False
    assert resolved.language == "english"


def test_missing_adapter_separator_raises(tmp_path):
    adapters = _ADAPTERS.replace(
        "    defaults:\n"
        "      separator:\n"
        "        single: \"::\"\n"
        "        multi: \"-\"\n",
        "    defaults:\n",
    )
    root = _root(tmp_path, adapters=adapters)
    with pytest.raises(IssueConfigError) as exc:
        resolve_issue_conventions(_project(), root)
    message = str(exc.value)
    assert "defaults.separator.single" in message
    assert "gitlab" in message


# ---------------------------------------------------------------------------
# T7: projection and limits (AC-2b / AC-20)
# ---------------------------------------------------------------------------

def test_gitlab_type_uses_double_colon(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    axis = resolved.axes["type"]
    assert project_label(axis, "bug", resolved.projection) == "type::bug"


def test_gitlab_area_uses_single_dash(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": True, "values": {
            "core": {"color": "c5def5"}}}}), root)
    axis = resolved.axes["area"]
    assert project_label(axis, "core", resolved.projection) == "area-core"


def test_github_uses_slash():
    resolved = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "github"}},
        _real_root())
    axis = resolved.axes["type"]
    assert project_label(axis, "bug", resolved.projection) == "type/bug"


def test_projected_name_stays_unencoded(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": True, "values": {
            "core": {"color": "c5def5"}}}}), root)
    labels = [
        project_label(resolved.axes["type"], "bug", resolved.projection),
        project_label(resolved.axes["area"], "core", resolved.projection),
    ]
    for label in labels:
        assert "%" not in label


def test_color_format_per_adapter():
    gitlab = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        _real_root())
    github = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "github"}},
        _real_root())
    gitea = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitea"}},
        _real_root())
    bug = lambda r: r.axes["type"].values["bug"].color  # noqa: E731
    assert format_color(bug(gitlab), gitlab.projection) == "#d73a4a"
    assert format_color(bug(github), github.projection) == "d73a4a"
    assert format_color(bug(gitea), gitea.projection) == "#d73a4a"


def test_label_case_lower(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(_project(), root)
    assert project_label(resolved.axes["type"], "BUG", resolved.projection) == (
        "type::bug")


def test_max_length_exceeded_fails_before_http(tmp_path):
    root = _root(tmp_path)
    long_value = "a" * 51
    with pytest.raises(IssueConfigError) as exc:
        resolve_issue_conventions(
            _project(taxonomy={"area": {"enabled": True, "values": {
                long_value: {"color": "c5def5"}}}}), root)
    assert "max-length" in str(exc.value)


def test_allowed_pattern_violation_fails(tmp_path):
    root = _root(tmp_path)
    with pytest.raises(IssueConfigError) as exc:
        resolve_issue_conventions(
            _project(taxonomy={"type": {"values": {
                "bad!": {"color": "000000"}}}}), root)
    assert "allowed-pattern" in str(exc.value)


def test_axis_level_override_beats_adapter_default(tmp_path):
    root = _root(tmp_path)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"max-length": 40}}), root)
    assert resolved.axes["area"].max_length == 40


def test_separator_is_object_form_only():
    jsonschema = pytest.importorskip("jsonschema")
    schema = __import__("json").loads(
        (REPO_ROOT / "config" / "project-config.schema.json").read_text(
            encoding="utf-8"))
    base = {"project": {"name": "t", "prefix": "t", "short": "t"},
            "ai-providers": ["Claude"]}
    jsonschema.validate(
        {**base, "issue-conventions": {
            "defaults": {"separator": {"single": "/", "multi": "-"}}}},
        schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            {**base, "issue-conventions": {"defaults": {"separator": "/"}}},
            schema)


# ---------------------------------------------------------------------------
# T8: explain (AC-14 / AC-15)
# ---------------------------------------------------------------------------

def test_explain_lines(tmp_path):
    root = _root(tmp_path, presets=_PRESETS_SMALL)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": False}}), root)
    assert render_explain(resolved) == [
        "area \u2190 project",
        "priority/P2 \u2190 preset:default",
        "type/bug \u2190 preset:default",
        "separator \u2190 adapter:gitlab",
    ]


def test_explain_shows_platform_stage_four():
    resolved = resolve_issue_conventions(
        {"issue-conventions": {"enabled": True}, "git": {"platform": "gitlab"}},
        _real_root())
    lines = render_explain(resolved)
    separator = [line for line in lines if line.startswith("separator \u2190")]
    assert separator and "framework:platform:gitlab" in separator[0]
    assert not any(line.startswith("separator \u2190 preset:default")
                   for line in lines)


def test_explain_shows_both_sources_for_overruled_platform_default(tmp_path):
    presets = _PRESETS + """\
platform:
  gitlab:
    taxonomy:
      area:
        enabled: true
"""
    root = _root(tmp_path, presets=presets)
    resolved = resolve_issue_conventions(
        _project(taxonomy={"area": {"enabled": False}}), root)
    line = [ln for ln in render_explain(resolved) if ln.startswith("area \u2190")]
    assert line and line[0].startswith("area \u2190 project")
    assert "framework:platform:gitlab" in line[0]
