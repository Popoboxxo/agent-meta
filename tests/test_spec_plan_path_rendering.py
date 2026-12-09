"""#1510 PR 1: spec/plan paths reach the agent prompts (D1/D2/D3).

The artifact-locations matrix is the single path source: its framework
default renders when a project configures nothing, and a project override
under ``artifact-locations.classes.*.path`` changes both the ``ARTIFACT_*``
value and its ``SPEC_PLAN_*`` alias. Master-Rule references are bound to
``SPEC_PLAN_WORKFLOW_ENABLED`` so no prompt points at a rule the rule gate
withholds.

Run: python3 -m pytest tests/test_spec_plan_path_rendering.py \
        --basetemp=/var/tmp/pytest-1510 -q
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.active_set import compute_active_set  # noqa: E402
from lib.config import build_variables  # noqa: E402
from lib.substitution import substitute_placeholders  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks  # noqa: E402

_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
_MASTER_RULE_RE = re.compile(r"Master-Rule `spec-plan-workflow`(?![-\w])")
_GATED_TEMPLATES = (
    "concept-specifier",
    "concept-reviewer",
    "planner",
    "ideation",
    "requirements",
)


def _config(**classes: str) -> dict:
    """Consumer config: the matrix carries the paths, nothing else."""
    config: dict = {"platforms": [], "spec-plan-workflow": {"enabled": True}}
    if classes:
        config["artifact-locations"] = {
            "classes": {name: {"path": path} for name, path in classes.items()},
        }
    return config


def _read(role: str) -> str:
    return (REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(
        encoding="utf-8",
    )


def _render(role: str, config: dict, project_root: Path) -> str:
    variables, _ = build_variables(config, REPO_ROOT, project_root)
    text = strip_inactive_conditional_blocks(_read(role), variables)
    return substitute_placeholders(text, _PLACEHOLDER_RE, variables.get)


def _strip_conditionals(role: str, enabled: bool) -> str:
    return strip_inactive_conditional_blocks(_read(role), {
        "SPEC_PLAN_WORKFLOW_ENABLED": "true" if enabled else "false",
        "SPEC_PLAN_APPROVAL_DELEGATED": "false",
    })


# --- AC-1/AC-2: one path source (IC-1) ---------------------------------------


def test_spec_plan_dirs_alias_the_matrix(tmp_path):
    """AC-1: SPEC_PLAN_* copies the resolved ARTIFACT_* matrix value."""
    variables, _ = build_variables(
        _config(specs="consumer/specs", plans="consumer/plans"),
        REPO_ROOT, tmp_path,
    )
    assert variables["ARTIFACT_SPECS_DIR"] == "consumer/specs"
    assert variables["SPEC_PLAN_SPECS_DIR"] == "consumer/specs"
    assert variables["ARTIFACT_PLANS_DIR"] == "consumer/plans"
    assert variables["SPEC_PLAN_PLANS_DIR"] == "consumer/plans"
    assert variables["SPEC_PLAN_WORKFLOW_ENABLED"] == "true"


def test_matrix_default_renders_and_project_override_wins(tmp_path):
    """Default chain: matrix default -> rendered value -> project override."""
    default, _ = build_variables(_config(), REPO_ROOT, tmp_path)
    assert default["ARTIFACT_SPECS_DIR"] == "docs/specs"
    assert default["SPEC_PLAN_SPECS_DIR"] == "docs/specs"
    overridden, _ = build_variables(
        _config(specs="consumer/specs"), REPO_ROOT, tmp_path,
    )
    assert overridden["SPEC_PLAN_SPECS_DIR"] == "consumer/specs"


def test_deprecated_alias_never_overrides_the_matrix(tmp_path):
    """AC-2: a diverging alias warns but keeps the matrix value."""
    config = {
        "platforms": [],
        "spec-plan-workflow": {
            "enabled": True, "paths": {"specs": "legacy/specs"},
        },
    }
    active = compute_active_set(config, REPO_ROOT, tmp_path)
    variables, warnings = build_variables(
        config, REPO_ROOT, tmp_path, active_set=active,
    )
    assert variables["ARTIFACT_SPECS_DIR"] == "docs/specs"
    assert variables["SPEC_PLAN_SPECS_DIR"] == "docs/specs"
    assert any(
        "spec-plan-workflow.paths.specs" in warning and "matrix value wins" in warning
        for warning in warnings
    )


def test_alias_equal_to_the_matrix_is_silent(tmp_path):
    """AC-2: the legacy value stays readable when it agrees with the matrix."""
    config = {
        "platforms": [],
        "spec-plan-workflow": {
            "enabled": True, "paths": {"specs": "docs/specs"},
        },
    }
    active = compute_active_set(config, REPO_ROOT, tmp_path)
    variables, warnings = build_variables(
        config, REPO_ROOT, tmp_path, active_set=active,
    )
    assert variables["SPEC_PLAN_SPECS_DIR"] == "docs/specs"
    assert not any("spec-plan-workflow.paths.specs" in warning for warning in warnings)


# --- AC-3/AC-4: the resolved paths reach the prompts (IC-2) ------------------


def test_consumer_specs_path_reaches_concept_specifier(tmp_path):
    """AC-3: consumer matrix value renders, no framework root path on that line."""
    rendered = _render(
        "concept-specifier", _config(specs="consumer/specs"), tmp_path,
    )
    path_lines = [line for line in rendered.splitlines() if "consumer/specs" in line]
    assert path_lines
    assert all("docs/specs" not in line for line in path_lines)


def test_framework_default_specs_path_is_rendered(tmp_path):
    """The default matrix value renders into the prompt instead of nothing."""
    rendered = _render("concept-specifier", _config(), tmp_path)
    assert "docs/specs" in rendered


def test_consumer_paths_reach_planner_explorer_and_reviewer(tmp_path):
    """AC-4: plans -> planner, spikes -> explorer, specs -> concept-reviewer."""
    config = _config(
        specs="consumer/specs", plans="consumer/plans", spikes="consumer/spikes",
    )
    assert "consumer/plans" in _render("planner", config, tmp_path)
    assert "consumer/spikes" in _render("explorer", config, tmp_path)
    assert "consumer/specs" in _render("concept-reviewer", config, tmp_path)


# --- AC-5: no dangling Master-Rule reference (IC-2) --------------------------


def test_master_rule_reference_is_bound_to_the_workflow_flag():
    """AC-5: present when the workflow is on, absent when it is off."""
    for role in _GATED_TEMPLATES:
        assert _MASTER_RULE_RE.search(_strip_conditionals(role, True)), role
        assert not _MASTER_RULE_RE.search(_strip_conditionals(role, False)), role
