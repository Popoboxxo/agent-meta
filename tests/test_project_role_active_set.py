"""Project role metadata merge, active set and routing (#958, IC-4/IC-5/IC-6).

Spec ``docs/specs/2026-12-14-project-roles-958-spec.md``:
- AC-9: declared project role is active, ``sources[role] == "project"``,
  ``producers`` carries its ``output_contract``, no ``unknown-role`` warning.
- AC-10: ``enabled: false`` drops the role from Layer 1 (no error); a
  ``roles: [developer]`` whitelist does NOT filter project roles (D11/O8).
- AC-11 (a)/(b): routing rules / name_index from the merged definition; the
  tracked ``roles:`` enum stays byte-identical (D5).

Section (a)/(b) = S2-T1; section (c) = S2-T2/S2-T3; routing = S2-T4.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.role_config import (  # noqa: E402
    ProjectRoleCollision,
    build_role_map,
    load_roles_config,
    merge_project_role_defaults,
)
from lib.roles import resolve_active_roles  # noqa: E402


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _template(name: str) -> str:
    return (
        "---\n"
        f"name: {name}\n"
        "version: 1.0.0\n"
        "description: project-local fixture role\n"
        "tools: Read\n"
        "---\n\n"
        f"# {name}\n"
    )


def _project(
    tmp_path: Path,
    *,
    roles: dict | None = None,
    extra_roles: tuple[str, ...] = (),
    config_extra: str = "",
) -> tuple[Path, dict]:
    """Return ``(project_root, project_config)`` with a declared ``auditor``."""
    project = tmp_path / "project"
    declared = {
        "auditor": {
            "short_desc": "audits one contract",
            "model": "balanced",
            "description": "audits one contract",
            "routing": {"addressability": "keyword"},
            "routing_patterns": {"keywords": ["audit", "contract"]},
            "handoff": {"output_contract": "audit-report"},
        },
    }
    declared.update(roles or {})
    for role in ("auditor", *extra_roles, *declared):
        if role == "developer":
            continue
        _write(project / ".meta-config" / "agents" / f"{role}.md", _template(role))
    lines = []
    for role, entry in declared.items():
        lines.append(f"  {role}:")
        for key, value in entry.items():
            if isinstance(value, dict):
                lines.append(f"    {key}:")
                for sub, subvalue in value.items():
                    if isinstance(subvalue, list):
                        rendered = "[" + ", ".join(str(v) for v in subvalue) + "]"
                        lines.append(f"      {sub}: {rendered}")
                    else:
                        lines.append(f"      {sub}: {subvalue}")
            else:
                lines.append(f"    {key}: {value}")
    _write(
        project / ".meta-config" / "project.yaml",
        "project:\n  name: fixture\n  prefix: fx\n"
        f"project-roles:\n{chr(10).join(lines)}\n{config_extra}",
    )
    base = {"platforms": [], "orchestrator": {"mode": "advisory"}}
    return project, base


# ---------------------------------------------------------------------------
# (a) merge_project_role_defaults — IC-4, S2-T1
# ---------------------------------------------------------------------------

def test_merge_adds_project_key_and_keeps_framework_unchanged():
    framework = {"developer": {"model": "balanced"}}
    project = {"auditor": {"short_desc": "audit", "enabled": False}}

    merged = merge_project_role_defaults(framework, project)

    assert merged == {
        "developer": {"model": "balanced"},
        "auditor": {"short_desc": "audit", "enabled": False},
    }
    # Pure function: inputs are not mutated, result is a copy.
    assert framework == {"developer": {"model": "balanced"}}
    assert merged["developer"] is not framework["developer"]
    assert merged is not framework


def test_merge_collision_raises_with_stem_and_both_sources():
    framework = {"developer": {"model": "balanced"}}
    project = {"developer": {"short_desc": "project override attempt"}}

    with pytest.raises(ProjectRoleCollision) as excinfo:
        merge_project_role_defaults(framework, project)

    message = str(excinfo.value)
    assert "developer" in message
    assert "role-defaults" in message
    assert "project-roles" in message


def test_merge_keeps_enabled_false_as_metadata():
    merged = merge_project_role_defaults({}, {"auditor": {"short_desc": "x", "enabled": False}})

    assert merged["auditor"]["enabled"] is False


# ---------------------------------------------------------------------------
# (b) build_role_map — IC-4, S2-T1
# ---------------------------------------------------------------------------

def test_build_role_map_without_project_roles_is_unchanged():
    expected = {role: role for role in load_roles_config(_ROOT)["roles"]}

    assert build_role_map(_ROOT) == expected


def test_build_role_map_adds_project_role_identity():
    role_map = build_role_map(
        _ROOT,
        project_roles={
            "auditor": {"short_desc": "audit"},
            "developer": {"short_desc": "collision is dropped at the gate"},
        },
    )

    assert role_map["auditor"] == "auditor"
    assert role_map["developer"] == "developer"
    framework_roles = load_roles_config(_ROOT)["roles"]
    for role in framework_roles:
        assert role_map[role] == role


# ---------------------------------------------------------------------------
# (c) Layer 1/2, whitelist exception and cache freshness — IC-5, S2-T2
# ---------------------------------------------------------------------------

_EMPTY_CONFIG = {"platforms": [], "orchestrator": {"mode": "advisory"}}


def _empty_project(tmp_path: Path) -> Path:
    project = tmp_path / "empty-project"
    (project / ".meta-config").mkdir(parents=True)
    _write(project / ".meta-config" / "project.yaml", "project:\n  name: empty\n")
    return project


def test_project_role_is_in_layer1_without_role_defaults_entry():
    active = resolve_active_roles(
        _ROOT,
        _EMPTY_CONFIG,
        require_template=False,
        project_universe=frozenset({"auditor"}),
    )

    assert "auditor" in active


def test_project_role_in_layer2_without_template_warning():
    sink: list[str] = []
    active = resolve_active_roles(
        _ROOT,
        _EMPTY_CONFIG,
        require_template=True,
        template_roles={"auditor"},
        warn_sink=sink,
        project_universe=frozenset({"auditor"}),
    )

    assert "auditor" in active
    assert "active role without template: auditor" not in sink
    assert "template without role-defaults entry: auditor" not in sink


def test_whitelist_does_not_filter_project_roles():
    config = dict(_EMPTY_CONFIG, roles=["developer"])
    active = resolve_active_roles(
        _ROOT,
        config,
        require_template=False,
        project_universe=frozenset({"auditor"}),
    )

    assert "auditor" in active
    assert set(active) - {"auditor"} <= {"developer"}


# ---------------------------------------------------------------------------
# (c) ActiveSet: known/sources/producers/whitelist/enabled/cache — S2-T3
# ---------------------------------------------------------------------------

def test_compute_active_set_exposes_project_role(tmp_path: Path):
    from lib.active_set import compute_active_set

    project, config = _project(tmp_path)
    sink: list[str] = []

    active = compute_active_set(config, _ROOT, project, warn_sink=sink)

    assert "auditor" in active.roles
    assert active.sources["auditor"] == "project"
    assert "auditor" in active.known_roles
    assert "auditor" in active.producers["audit-report"]
    assert not any("unknown-role" in w and "auditor" in w for w in sink), sink
    assert not any("active role without template: auditor" in w for w in sink), sink


def test_enabled_false_project_role_is_inactive_without_error(tmp_path: Path):
    from lib.active_set import compute_active_set

    project, config = _project(tmp_path, roles={"auditor": {
        "short_desc": "x", "enabled": False,
    }})
    sink: list[str] = []

    active = compute_active_set(config, _ROOT, project, warn_sink=sink)

    assert "auditor" not in active.roles
    assert "auditor" in active.known_roles
    assert not any("auditor" in w and "unknown-role" in w for w in sink), sink


def test_whitelist_does_not_filter_project_roles(tmp_path: Path):
    from lib.active_set import compute_active_set

    project, config = _project(tmp_path)
    config = dict(config, roles=["developer"])

    active = compute_active_set(config, _ROOT, project)

    assert "auditor" in active.roles
    assert set(active.roles) - {"auditor"} <= {"developer"}


def test_second_run_with_other_project_config_is_not_stale(tmp_path: Path):
    from lib.active_set import compute_active_set

    with_role, config = _project(tmp_path)
    empty = _empty_project(tmp_path)

    first = compute_active_set(config, _ROOT, with_role)
    second = compute_active_set(config, _ROOT, empty)
    third = compute_active_set(config, _ROOT, with_role)

    assert "auditor" in first.roles
    assert "auditor" not in second.roles
    assert "auditor" in third.roles


def test_colliding_project_role_is_not_active_and_not_project_sourced(tmp_path: Path):
    from lib.active_set import compute_active_set

    project, config = _project(tmp_path, roles={"developer": {"short_desc": "x"}})

    active = compute_active_set(config, _ROOT, project)

    assert active.sources.get("developer") != "project"


# ---------------------------------------------------------------------------
# Routing chain from the merged definition — IC-6, S2-T4
# ---------------------------------------------------------------------------

def _model(roles: dict):
    from lib.routing_manifest import RoutingModel

    return RoutingModel(
        roles=roles, targets=(), sources={}, violations=(), warnings=(), notes=())


def _merged_model(project: Path):
    from lib.project_roles import load_project_roles

    return _model(merge_project_role_defaults(
        load_roles_config(_ROOT)["roles"], load_project_roles(project)
    ))


def test_routing_rules_include_project_role_with_keywords(tmp_path: Path):
    from lib.active_set import compute_active_set
    from lib.delegation_table import get_routing_rules

    project, config = _project(tmp_path)
    active_set = compute_active_set(config, _ROOT, project)

    routing = get_routing_rules(
        _ROOT, config, {}, model=_merged_model(project), active_set=active_set
    )

    assert "auditor" in routing["target_agents"]
    rule = next(r for r in routing["rules"] if r["agent"] == "auditor")
    assert rule["keywords"] == ["audit", "contract"]
    assert rule["output_contract"] == "audit-report"
    assert any(entry["agent"] == "auditor" for entry in routing["name_index"])
    assert "orchestrator" not in routing["target_agents"]


def test_project_role_without_patterns_is_name_index_only(tmp_path: Path):
    from lib.active_set import compute_active_set
    from lib.delegation_table import get_routing_rules

    project, config = _project(tmp_path, roles={"auditor": {"short_desc": "plain"}})
    active_set = compute_active_set(config, _ROOT, project)

    routing = get_routing_rules(
        _ROOT, config, {}, model=_merged_model(project), active_set=active_set
    )

    assert "auditor" in routing["target_agents"]
    assert not any(r["agent"] == "auditor" for r in routing["rules"])
    assert any(entry["agent"] == "auditor" for entry in routing["name_index"])


def test_merged_definition_keeps_input_contract_of_project_producer():
    from lib.active_set import ActiveSet
    from lib.delegation_table import get_routing_rules

    role_defs = {
        "auditor": {
            "short_desc": "audit",
            "routing": {"addressability": "keyword"},
            "routing_patterns": {"keywords": ["audit"]},
            "handoff": {"output_contract": "audit-report"},
        },
        "reviewer": {
            "short_desc": "reviews the audit report",
            "routing": {"addressability": "keyword"},
            "routing_patterns": {"keywords": ["review"]},
            "handoff": {
                "output_contract": "review-report",
                "input_contracts": ["audit-report", "never-produced"],
            },
        },
    }
    active_set = ActiveSet(
        roles=frozenset({"auditor", "reviewer"}),
        routable=frozenset({"auditor", "reviewer"}),
        known_roles=frozenset({"auditor", "reviewer"}),
        sources={"auditor": "project", "reviewer": "framework"},
        gates={},
        gate_dropped=(),
        missing_template=(),
        producers={"audit-report": frozenset({"auditor"})},
        raw_roles=None,
    )

    routing = get_routing_rules(
        _ROOT, _EMPTY_CONFIG, {}, model=_model(role_defs), active_set=active_set
    )

    rule = next(r for r in routing["rules"] if r["agent"] == "reviewer")
    assert rule["input_contracts"] == ["audit-report"]


# ---------------------------------------------------------------------------
# Size-class precedence (stage 3, IC-5, AC-15) — one test per stage
# ---------------------------------------------------------------------------

def _size_class(role: str, config: dict):
    from lib.model_resolution import _role_size_class

    return _role_size_class(role, config, _ROOT)


def test_size_class_override_applies_to_a_project_role():
    config = {
        "routing-overrides": {"roles": {"auditor": {"size_class": "XL"}}},
        "routing": {"roles": {"auditor": {"size_class": "M"}}},
        "project-roles": {"auditor": {"routing": {"size_class": "L"}}},
    }
    assert _size_class("auditor", config) == "XL"


def test_size_class_legacy_section_beats_a_project_role():
    config = {
        "routing": {"roles": {"auditor": {"size_class": "M"}}},
        "project-roles": {"auditor": {"routing": {"size_class": "L"}}},
    }
    assert _size_class("auditor", config) == "M"


def test_size_class_of_a_project_role_comes_from_project_roles():
    config = {"project-roles": {"auditor": {"routing": {"size_class": "L"}}}}
    assert _size_class("auditor", config) == "L"


def test_size_class_falls_back_to_the_framework_role():
    assert _size_class("git", {}) == "S"


def test_roles_enum_is_not_mutated_by_project_roles(tmp_path: Path):
    import json
    import shutil

    from lib.schema import update_roles_enum

    meta = tmp_path / "meta"
    (meta / "config").mkdir(parents=True)
    shutil.copy(
        _ROOT / "config" / "project-config.schema.json",
        meta / "config" / "project-config.schema.json",
    )
    shutil.copy(
        _ROOT / "config" / "role-defaults.yaml",
        meta / "config" / "role-defaults.yaml",
    )
    schema_path = meta / "config" / "project-config.schema.json"
    before = schema_path.read_text(encoding="utf-8")

    count = update_roles_enum(meta)

    after = schema_path.read_text(encoding="utf-8")
    enum_after = json.loads(after)["properties"]["roles"]["items"]["enum"]
    assert "auditor" not in enum_after
    assert after == before
    assert count == len(enum_after)
