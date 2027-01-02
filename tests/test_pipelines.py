"""Test suite for quality pipeline configuration management."""

import ast
import copy
import json
import re
from pathlib import Path

import pytest
import yaml

from scripts.lib import config as config_lib
from scripts.lib.config_audit import _collect_pipeline_role_refs
from scripts.lib.pipelines import (
    PIPELINE_MODES,
    _pipeline_active_for_provider,
    _registered_providers,
    _validate_task_review_rounds,
    apply_overrides,
    build_pipeline_variables,
    check_pipeline_config,
    lost_security_selections,
    pipeline_config_notices,
    validate_pipelines,
)
from scripts.lib.providers import registered_provider_names

REPO_ROOT = Path(__file__).resolve().parents[1]
_PIPELINES_MODULE = REPO_ROOT / "scripts" / "lib" / "pipelines.py"


def _provider_literal_collections(module_path: Path, names: set) -> list:
    """Module-level tuple/list/set literals holding >= 2 registered provider names.

    AC-4: the provider list must come from the registry, not from a literal.
    """
    tree = ast.parse(module_path.read_text(encoding="utf-8"))
    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Tuple, ast.List, ast.Set)) or len(node.elts) < 2:
            continue
        values = [
            elt.value for elt in node.elts
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
        ]
        hits = [value for value in values if value in names]
        if len(hits) >= 2:
            offenders.append((node.lineno, hits))
    return offenders


def test_registered_providers_are_derived_from_the_registry():
    """AC-4: the pipeline provider list IS the provider registry."""
    assert _registered_providers(REPO_ROOT) == registered_provider_names(REPO_ROOT)


def test_pipelines_module_has_no_provider_literal_list():
    """AC-4: no hardcoded provider collection may remain in pipelines.py."""
    names = set(registered_provider_names(REPO_ROOT))
    assert names, "registry must declare providers for this guard to be meaningful"
    assert _provider_literal_collections(_PIPELINES_MODULE, names) == []


def test_empty_registry_is_fail_safe(tmp_path, caplog):
    """An empty registry yields no providers — no literal-list fallback, no crash."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "ai-providers.yaml").write_text("providers: {}\n", encoding="utf-8")

    with caplog.at_level("WARNING"):
        assert _registered_providers(tmp_path) == []

    assert any("registry" in record.message.lower() for record in caplog.records)
    # Rendering still works: the provider block map is simply empty.
    variables = build_pipeline_variables(
        {"p1": {"stages": [{"id": "s", "agent": "tester", "task": "t"}]}},
        {},
        agent_meta_root=tmp_path,
    )
    assert variables["PIPELINE_P1_PROVIDER_BLOCKS"] == {}


def test_unreadable_registry_is_fail_safe(tmp_path, caplog, monkeypatch):
    """An unreadable registry must not resurrect a hardcoded provider list."""
    monkeypatch.setattr(
        "scripts.lib.pipelines.registered_provider_names",
        lambda _root: (_ for _ in ()).throw(OSError("boom")),
    )
    with caplog.at_level("WARNING"):
        assert _registered_providers(tmp_path) == []
    assert any("unreadable" in record.message.lower() for record in caplog.records)


def test_pipeline_active_for_provider_no_field_means_everywhere_active():
    pipeline = {"stages": []}
    for provider in registered_provider_names(REPO_ROOT):
        assert _pipeline_active_for_provider(pipeline, provider) is True


def test_pipeline_active_for_provider_exclude():
    pipeline = {"providers": {"default": "active", "exclude": ["Claude"]}}
    assert _pipeline_active_for_provider(pipeline, "Claude") is False
    assert _pipeline_active_for_provider(pipeline, "Opencode") is True


def test_pipeline_active_for_provider_include_only():
    pipeline = {"providers": {"default": "inactive", "include": ["Gemini"]}}
    assert _pipeline_active_for_provider(pipeline, "Gemini") is True
    assert _pipeline_active_for_provider(pipeline, "Claude") is False


def test_build_pipeline_variables_empty_block_for_excluded_provider():
    pipelines = {
        "concept-to-review": {
            "description": "test",
            "providers": {"default": "active", "exclude": ["Claude"]},
            "stages": [{"id": "plan", "agent": "planner", "task": "Plan", "mode": "sequential"}],
        }
    }
    variables = build_pipeline_variables(pipelines, {})
    blocks = variables["PIPELINE_CONCEPT_TO_REVIEW_PROVIDER_BLOCKS"]
    assert blocks["Claude"] == ""
    assert blocks["Opencode"] != ""


def test_validate_pipelines_rejects_unknown_provider():
    pipelines = {
        "p1": {
            "providers": {"default": "active", "exclude": ["NotAProvider"]},
            "stages": [],
        }
    }
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("NotAProvider" in e for e in errors)


def test_validate_pipelines_rejects_bad_default_value():
    pipelines = {"p1": {"providers": {"default": "sometimes"}, "stages": []}}
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("providers.default" in e for e in errors)


def test_validate_pipelines_reports_dict_stages_instead_of_crashing():
    # Regression test for audit #403: a malformed override (e.g. a stale
    # per-stage override fragment adopted as a whole pipeline by
    # apply_overrides()) can leave 'stages' as a dict instead of a list.
    # This must surface as a clean validation error, not an AttributeError.
    pipelines = {"p1": {"stages": {"review": {"loop": {"max_iterations": 5}}}}}
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("'stages' must be a list" in e and "dict" in e for e in errors)


def test_validate_pipelines_reports_string_stages_instead_of_crashing():
    pipelines = {"p1": {"stages": "not-a-list"}}
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("'stages' must be a list" in e and "str" in e for e in errors)


def test_validate_pipelines_malformed_stages_referenced_via_run_pipeline_does_not_crash():
    # A second pipeline with valid stages that run_pipeline-references the
    # malformed one must not crash while walking the composition graph.
    pipelines = {
        "p1": {"stages": {"review": {"loop": {"max_iterations": 5}}}},
        "p2": {"stages": [{"id": "x", "agent": "developer", "task": "t",
                            "mode": "sequential", "run_pipeline": "p1"}]},
    }
    errors = validate_pipelines(pipelines, available_roles=["developer"])
    assert any("'stages' must be a list" in e for e in errors)


def test_build_variables_surfaces_malformed_pipeline_override_as_warning():
    # Regression test for audit #402: a malformed quality-pipelines override
    # (e.g. targeting a pipeline name that no longer exists after a rename,
    # exactly what happened in .meta-config/project.yaml before PR #401's
    # follow-up fix) used to be swallowed by a bare `except Exception: pass`
    # in build_variables(), leaving PIPELINE_MATCH_TABLE silently unset with
    # zero indication of why. It must now show up in the warnings list.
    from pathlib import Path

    from scripts.lib.config import build_variables

    repo_root = Path(__file__).resolve().parents[1]
    config = {
        "quality-pipelines": {
            "overrides": {
                "this-pipeline-does-not-exist": {
                    "stages": {"review": {"loop": {"max_iterations": 5}}}
                }
            }
        }
    }
    variables, warnings = build_variables(config, repo_root)
    assert any("quality-pipelines" in w for w in warnings)
    assert "PIPELINE_MATCH_TABLE" in variables


def test_validate_pipelines_all_role_defaults_pipelines_are_clean():
    # End-to-end guard: every pipeline actually shipped in
    # config/role-defaults.yaml must validate cleanly against its own
    # roles. Catches structural drift (e.g. the #402/#403 regression)
    # without needing one hand-written test per pipeline.
    from pathlib import Path

    import yaml

    from scripts.lib.pipelines import load_quality_pipelines

    repo_root = Path(__file__).resolve().parents[1]
    pipelines = load_quality_pipelines(str(repo_root))
    assert pipelines, "expected at least one pipeline in config/role-defaults.yaml"

    with open(repo_root / "config" / "role-defaults.yaml", encoding="utf-8") as f:
        roles_cfg = yaml.safe_load(f)
    all_roles = list(roles_cfg.get("roles", {}).keys())

    errors = validate_pipelines(pipelines, all_roles)
    assert errors == [], f"Unexpected validation errors: {errors}"


def test_generate_pipeline_block_skips_inactive_dod_flag_stage():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {"id": "always", "agent": "git", "task": "Branch anlegen", "mode": "sequential"},
            {
                "id": "req",
                "agent": "requirements",
                "task": "REQ-ID vergeben",
                "mode": "conditional",
                "condition": {"dod_flag": "req-traceability"},
            },
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode", active_dod={"req-traceability": False})
    assert "Branch anlegen" in block
    assert "REQ-ID vergeben" not in block


def test_generate_pipeline_block_includes_active_dod_flag_stage():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "req",
                "agent": "requirements",
                "task": "REQ-ID vergeben",
                "mode": "conditional",
                "condition": {"dod_flag": "req-traceability"},
            },
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode", active_dod={"req-traceability": True})
    assert "REQ-ID vergeben" in block


def test_generate_pipeline_block_dod_flag_defaults_to_active_when_missing():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "req",
                "agent": "requirements",
                "task": "REQ-ID vergeben",
                "mode": "conditional",
                "condition": {"dod_flag": "req-traceability"},
            },
        ]
    }
    # active_dod does not mention "req-traceability" at all
    block = _generate_pipeline_block(pipeline, "Opencode", active_dod={})
    assert "REQ-ID vergeben" in block


def test_generate_pipeline_block_dod_flag_survivor_renders_as_plain_instruction():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "req",
                "agent": "requirements",
                "task": "REQ-ID vergeben",
                "mode": "conditional",
                "condition": {"dod_flag": "req-traceability"},
            },
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode", active_dod={"req-traceability": True})
    assert "REQ-ID vergeben" in block
    # Must NOT render as an unresolved conditional wrapper — the flag is
    # already decided at sync time, nothing left to evaluate at runtime.
    assert "Conditional execution" not in block
    assert "Condition evaluated by" not in block


def test_generate_pipeline_block_payload_flag_annotation():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "scope",
                "agent": "ideation",
                "task": "Idee scopen",
                "mode": "conditional",
                "condition": {"payload_flag": "needs_scoping"},
            },
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode")
    # payload_flag stages stay in the text (unlike dod_flag) — orchestrator
    # decides at runtime whether to skip them.
    assert "Idee scopen" in block
    assert "needs_scoping" in block


def test_validate_pipelines_only_orchestrator_is_circular_guard():
    from scripts.lib.pipelines import validate_pipelines

    # "feature" must no longer trigger the circular-orchestration guard —
    # it is being retired as a role in this plan.
    pipelines = {
        "p1": {"stages": [{"id": "x", "agent": "feature", "task": "t", "mode": "sequential"}]}
    }
    errors = validate_pipelines(pipelines, available_roles=["feature"])
    assert not any("circular delegation" in e for e in errors)

    # "orchestrator" must still trigger it.
    pipelines2 = {
        "p1": {"stages": [{"id": "x", "agent": "orchestrator", "task": "t", "mode": "sequential"}]}
    }
    errors2 = validate_pipelines(pipelines2, available_roles=["orchestrator"])
    assert any("circular delegation" in e for e in errors2)


def test_validate_pipelines_detects_direct_cycle():
    from scripts.lib.pipelines import validate_pipelines

    pipelines = {
        "a": {"stages": [{"id": "x", "run_pipeline": "b", "mode": "run_pipeline"}]},
        "b": {"stages": [{"id": "y", "run_pipeline": "a", "mode": "run_pipeline"}]},
    }
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("circular" in e.lower() for e in errors)


def test_validate_pipelines_detects_missing_referenced_pipeline():
    from scripts.lib.pipelines import validate_pipelines

    pipelines = {
        "a": {"stages": [{"id": "x", "run_pipeline": "does-not-exist", "mode": "run_pipeline"}]},
    }
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("does-not-exist" in e for e in errors)


def test_validate_pipelines_enforces_default_max_depth():
    from scripts.lib.pipelines import validate_pipelines

    # a -> b -> c -> d -> e is 4 hops; default max_depth is 4, so 5 pipelines
    # (depth 5 reached) must fail, depth 4 must pass.
    pipelines = {
        "a": {"stages": [{"id": "x", "run_pipeline": "b", "mode": "run_pipeline"}]},
        "b": {"stages": [{"id": "x", "run_pipeline": "c", "mode": "run_pipeline"}]},
        "c": {"stages": [{"id": "x", "run_pipeline": "d", "mode": "run_pipeline"}]},
        "d": {"stages": [{"id": "x", "run_pipeline": "e", "mode": "run_pipeline"}]},
        "e": {"stages": []},
    }
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("max_depth" in e for e in errors)


def test_validate_pipelines_max_depth_override_allows_deeper_nesting():
    from scripts.lib.pipelines import validate_pipelines

    pipelines = {
        "a": {
            "max_depth": 5,
            "stages": [{"id": "x", "run_pipeline": "b", "mode": "run_pipeline"}],
        },
        "b": {"stages": [{"id": "x", "run_pipeline": "c", "mode": "run_pipeline"}]},
        "c": {"stages": [{"id": "x", "run_pipeline": "d", "mode": "run_pipeline"}]},
        "d": {"stages": [{"id": "x", "run_pipeline": "e", "mode": "run_pipeline"}]},
        "e": {"stages": []},
    }
    errors = validate_pipelines(pipelines, available_roles=[])
    assert errors == []


def test_generate_pipeline_block_renders_nested_pipeline_indented():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipelines = {
        "outer": {
            "stages": [{"id": "implement", "run_pipeline": "inner", "mode": "run_pipeline"}]
        },
        "inner": {
            "stages": [{"id": "step", "agent": "developer", "task": "Feature implementieren", "mode": "sequential"}]
        },
    }
    block = _generate_pipeline_block(pipelines["outer"], "Opencode", all_pipelines=pipelines)
    assert "enthält Pipeline `inner`" in block
    assert "Feature implementieren" in block


def test_generate_pipeline_block_run_pipeline_missing_reference_is_marked():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {"stages": [{"id": "implement", "run_pipeline": "ghost", "mode": "run_pipeline"}]}
    block = _generate_pipeline_block(pipeline, "Opencode", all_pipelines={})
    assert "nicht aufgelöst" in block


def test_generate_pipeline_block_cuts_off_at_root_max_depth():
    """Rendering must honour the ROOT pipeline's max_depth for the whole chain,
    not re-derive a fresh default at every nesting level (mirrors
    _validate_pipeline_composition()'s semantics — see task-4 review finding 2).
    """
    from scripts.lib.pipelines import _generate_pipeline_block

    # a -> b -> c -> d -> e is a 5-hop chain. Root "a" overrides max_depth to 6,
    # so validate_pipelines() would accept it in full. Intermediate pipelines
    # deliberately set no max_depth of their own (implicit default 4) to prove
    # the root override — not a per-level recomputed default — governs rendering.
    pipelines = {
        "a": {
            "max_depth": 6,
            "stages": [{"id": "x", "run_pipeline": "b", "mode": "run_pipeline"}],
        },
        "b": {"stages": [{"id": "x", "run_pipeline": "c", "mode": "run_pipeline"}]},
        "c": {"stages": [{"id": "x", "run_pipeline": "d", "mode": "run_pipeline"}]},
        "d": {"stages": [{"id": "x", "run_pipeline": "e", "mode": "run_pipeline"}]},
        "e": {
            "stages": [
                {"id": "leaf", "agent": "developer", "task": "Leaf-Stage erreicht", "mode": "sequential"}
            ]
        },
    }
    block = _generate_pipeline_block(pipelines["a"], "Opencode", all_pipelines=pipelines)
    # The full chain must resolve (root max_depth=6 covers 5 hops) — no
    # intermediate level may cut off early using its own default-4.
    assert "Leaf-Stage erreicht" in block
    assert "max_depth" not in block


def test_generate_pipeline_block_render_cutoff_when_depth_exceeds_max_depth():
    """Covers the _depth >= _max_depth render branch directly (not just via
    validate_pipelines' separate walk)."""
    from scripts.lib.pipelines import _generate_pipeline_block

    pipelines = {
        "a": {
            "max_depth": 2,
            "stages": [{"id": "x", "run_pipeline": "b", "mode": "run_pipeline"}],
        },
        "b": {"stages": [{"id": "x", "run_pipeline": "c", "mode": "run_pipeline"}]},
        "c": {"stages": [{"id": "x", "run_pipeline": "d", "mode": "run_pipeline"}]},
        "d": {"stages": []},
    }
    block = _generate_pipeline_block(pipelines["a"], "Opencode", all_pipelines=pipelines)
    assert "max_depth=2 erreicht" in block


def test_generate_pipeline_block_run_pipeline_respects_provider_filter():
    """Final-review finding F1: run_pipeline recursion must honour the
    referenced sub-pipeline's own `providers` filter instead of always
    inlining it regardless of the current provider."""
    from scripts.lib.pipelines import _generate_pipeline_block

    pipelines = {
        "outer": {
            "stages": [{"id": "implement", "run_pipeline": "inner", "mode": "run_pipeline"}]
        },
        "inner": {
            "providers": {"default": "inactive", "include": ["Gemini"]},
            "stages": [
                {"id": "step", "agent": "developer", "task": "Feature implementieren", "mode": "sequential"}
            ],
        },
    }
    block = _generate_pipeline_block(pipelines["outer"], "Claude", all_pipelines=pipelines)
    assert "Feature implementieren" not in block
    assert "inaktiv" in block
    assert "inner" in block

    active_block = _generate_pipeline_block(pipelines["outer"], "Gemini", all_pipelines=pipelines)
    assert "Feature implementieren" in active_block
    assert "inaktiv" not in active_block


def test_generate_pipeline_block_default_max_depth_cuts_off_five_chain():
    """Final-review finding F2: with the default max_depth=4, a 5-pipeline
    chain (root + 4 hops) must be cut off exactly at the last hop — mirroring
    validate_pipelines(), which rejects this chain as exceeding max_depth."""
    from scripts.lib.pipelines import _generate_pipeline_block

    pipelines = {
        "a": {"stages": [{"id": "x", "run_pipeline": "b", "mode": "run_pipeline"}]},
        "b": {"stages": [{"id": "x", "run_pipeline": "c", "mode": "run_pipeline"}]},
        "c": {"stages": [{"id": "x", "run_pipeline": "d", "mode": "run_pipeline"}]},
        "d": {"stages": [{"id": "x", "run_pipeline": "e", "mode": "run_pipeline"}]},
        "e": {
            "stages": [
                {"id": "leaf", "agent": "developer", "task": "Leaf-Stage erreicht", "mode": "sequential"}
            ]
        },
    }
    block = _generate_pipeline_block(pipelines["a"], "Opencode", all_pipelines=pipelines)
    assert "Leaf-Stage erreicht" not in block
    assert "max_depth=4 erreicht" in block


def test_build_pipeline_variables_resolves_run_pipeline_via_all_pipelines():
    """Integration test proving all_pipelines actually reaches
    _generate_pipeline_block() through build_pipeline_variables() (task-4
    review finding 1) — a run_pipeline composition must render the sub-pipeline
    content, not the "nicht aufgelöst" fallback."""
    from scripts.lib.pipelines import build_pipeline_variables

    pipelines = {
        "outer": {
            "stages": [{"id": "implement", "run_pipeline": "inner", "mode": "run_pipeline"}]
        },
        "inner": {
            "stages": [
                {"id": "step", "agent": "developer", "task": "Feature implementieren", "mode": "sequential"}
            ]
        },
    }
    variables = build_pipeline_variables(pipelines, active_dod={})
    provider_blocks = variables["PIPELINE_OUTER_PROVIDER_BLOCKS"]
    for provider, block in provider_blocks.items():
        assert "nicht aufgelöst" not in block, f"provider={provider}"
        assert "Feature implementieren" in block, f"provider={provider}"


def test_inject_pipeline_blocks_resolves_run_pipeline_via_all_pipelines():
    """Integration test proving all_pipelines reaches _generate_pipeline_block()
    through inject_pipeline_blocks() as well (task-4 review finding 1)."""
    from scripts.lib.pipelines import inject_pipeline_blocks

    pipelines = {
        "outer": {
            "stages": [{"id": "implement", "run_pipeline": "inner", "mode": "run_pipeline"}]
        },
        "inner": {
            "stages": [
                {"id": "step", "agent": "developer", "task": "Feature implementieren", "mode": "sequential"}
            ]
        },
    }
    content = "{{PIPELINE_OUTER_BLOCK}}"
    result = inject_pipeline_blocks(content, pipelines, "Opencode", active_dod={})
    assert "nicht aufgelöst" not in result
    assert "Feature implementieren" in result


def test_validate_pipelines_plan_driven_rejects_unknown_fallback_agent():
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "implement",
                    "mode": "plan-driven",
                    "plan-driven": {"fallback_agent": "ghost-role"},
                }
            ]
        }
    }
    errors = validate_pipelines(pipelines, available_roles=["developer"])
    assert any("ghost-role" in e for e in errors)


def test_validate_pipelines_plan_driven_ignores_unknown_allowed_agent():
    # Issue #718: allowed_agents is an allowlist of OPTIONAL extra implementers.
    # A role in it that the project never enabled is filtered at render time, not
    # a config error -- so an unknown allowed_agents entry must NOT be rejected.
    # (Previously this asserted the opposite; that was the #718 bug.)
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "implement",
                    "mode": "plan-driven",
                    "plan-driven": {
                        "fallback_agent": "developer",
                        "allowed_agents": ["developer", "ghost-role"],
                    },
                }
            ]
        }
    }
    errors = validate_pipelines(pipelines, available_roles=["developer"])
    assert not any("ghost-role" in e for e in errors)


def test_validate_pipelines_plan_driven_accepts_known_roles():
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "implement",
                    "mode": "plan-driven",
                    "plan-driven": {
                        "fallback_agent": "developer",
                        "allowed_agents": ["junior-developer", "developer", "senior-developer"],
                    },
                }
            ]
        }
    }
    errors = validate_pipelines(
        pipelines, available_roles=["junior-developer", "developer", "senior-developer"]
    )
    assert errors == []


def test_generate_pipeline_block_plan_driven_rendering():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "implement",
                "mode": "plan-driven",
                "plan-driven": {
                    "fallback_agent": "developer",
                    "allowed_agents": ["junior-developer", "developer", "senior-developer"],
                },
            }
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode")
    assert "Plan-driven" in block
    assert "developer" in block
    assert "Plan-Validierung (vor Delegation)" in block
    assert "Prüfe: payload.plan_ref-Pfad existiert" in block
    assert "Prüfe: Plan-Frontmatter `pipeline_stages` enthält `implement`" in block


def test_sync_agents_passes_real_dod_resolved_to_inject_pipeline_blocks(monkeypatch):
    import scripts.lib.agent_sync as agent_sync_mod

    captured = {}

    def _fake_inject(content, pipelines, provider, active_dod):
        captured["active_dod"] = active_dod
        return content

    monkeypatch.setattr(agent_sync_mod, "inject_pipeline_blocks", _fake_inject, raising=False)
    # This test only asserts the call-site wiring, not the full sync pipeline.
    # The pipeline/DoD resolution lives in the per-role content pipeline since
    # the #483 split (per-role V1 semantics), so the source inspection targets
    # that call site instead of the sync_agents_for_provider orchestrator:
    import inspect

    source = inspect.getsource(agent_sync_mod._apply_content_pipeline)
    assert "inject_pipeline_blocks(content, effective, provider, {})" not in source
    assert "resolve_dod(" in source


def test_generate_pipeline_block_no_approval_gate_by_default():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {"id": "implement", "agent": "developer", "task": "Feature bauen", "mode": "sequential"},
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode")
    assert "Abnahme erforderlich" not in block


def test_generate_pipeline_block_stage_requires_approval_renders_gate():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "implement",
                "agent": "developer",
                "task": "Feature bauen",
                "mode": "sequential",
                "requires_approval": True,
            },
        ]
    }
    block = _generate_pipeline_block(pipeline, "Opencode")
    assert "Abnahme erforderlich vor Stage 'implement'" in block
    # Gate must precede the stage's own rendered line.
    assert block.index("Abnahme erforderlich") < block.index("Feature bauen")


def test_generate_pipeline_block_pipeline_approval_default_applies_to_all_stages():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "approval_default": True,
        "stages": [
            {"id": "implement", "agent": "developer", "task": "Feature bauen", "mode": "sequential"},
            {"id": "commit", "agent": "git", "task": "Commit + PR", "mode": "sequential"},
        ],
    }
    block = _generate_pipeline_block(pipeline, "Opencode")
    assert "Abnahme erforderlich vor Stage 'implement'" in block
    assert "Abnahme erforderlich vor Stage 'commit'" in block


def test_generate_pipeline_block_stage_requires_approval_overrides_pipeline_default():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "approval_default": True,
        "stages": [
            {
                "id": "implement",
                "agent": "developer",
                "task": "Feature bauen",
                "mode": "sequential",
                "requires_approval": False,
            },
        ],
    }
    block = _generate_pipeline_block(pipeline, "Opencode")
    assert "Abnahme erforderlich" not in block


def test_validate_pipelines_rejects_non_bool_approval_default():
    pipelines = {"p1": {"approval_default": "yes", "stages": []}}
    errors = validate_pipelines(pipelines, available_roles=[])
    assert any("approval_default" in e and "boolean" in e for e in errors)


def test_validate_pipelines_rejects_non_bool_requires_approval():
    pipelines = {
        "p1": {
            "stages": [
                {"id": "implement", "agent": "developer", "task": "t", "mode": "sequential",
                 "requires_approval": "yes"}
            ]
        }
    }
    errors = validate_pipelines(pipelines, available_roles=["developer"])
    assert any("requires_approval" in e and "boolean" in e for e in errors)


def test_role_defaults_pipelines_render_no_approval_gate_by_default():
    # Backward-compat guard: under the DEFAULT DoD no shipped base pipeline may
    # emit a gate line. The spec-plan `approve` stage ships
    # `requires_approval: true` behind `dod_flag: spec-plan-enabled`, which the
    # `full` preset leaves disabled — so the default render stays gate-free.
    from scripts.lib.dod import resolve_dod
    from scripts.lib.pipelines import build_pipeline_variables, load_quality_pipelines

    pipelines = load_quality_pipelines(".")
    active_dod = resolve_dod({"platforms": []}, Path("."))
    variables = build_pipeline_variables(pipelines, active_dod=active_dod)
    for var_name, value in variables.items():
        if not var_name.endswith("_PROVIDER_BLOCKS"):
            continue
        for provider, block in value.items():
            assert "Abnahme erforderlich" not in block, f"{var_name}/{provider}"


def test_generate_pipeline_detail_blocks_aggregates_active_pipelines():
    from scripts.lib.pipelines import generate_pipeline_detail_blocks

    pipelines = {
        "p1": {"stages": [{"id": "x", "agent": "developer", "task": "Task A", "mode": "sequential"}]},
        "p2": {"stages": [{"id": "y", "agent": "git", "task": "Task B", "mode": "sequential"}]},
    }
    result = generate_pipeline_detail_blocks(pipelines, "Opencode", active_dod={})
    assert "`p1`" in result
    assert "`p2`" in result
    assert "Task A" in result
    assert "Task B" in result


def test_generate_pipeline_detail_blocks_skips_disabled_and_inactive_provider():
    from scripts.lib.pipelines import generate_pipeline_detail_blocks

    pipelines = {
        "disabled": {"enabled": False, "stages": [{"id": "x", "agent": "developer", "task": "Nope", "mode": "sequential"}]},
        "claude-only": {
            "providers": {"default": "inactive", "include": ["Claude"]},
            "stages": [{"id": "y", "agent": "developer", "task": "OnlyClaude", "mode": "sequential"}],
        },
    }
    result = generate_pipeline_detail_blocks(pipelines, "Opencode", active_dod={})
    assert "Nope" not in result
    assert "OnlyClaude" not in result
    assert "disabled" not in result
    assert "claude-only" not in result


def test_inject_pipeline_blocks_replaces_aggregate_marker():
    from scripts.lib.pipelines import inject_pipeline_blocks

    pipelines = {
        "p1": {"stages": [{"id": "x", "agent": "developer", "task": "Feature bauen", "mode": "sequential"}]},
    }
    content = "before\n{{PIPELINE_DETAIL_BLOCKS}}\nafter"
    result = inject_pipeline_blocks(content, pipelines, "Opencode", active_dod={})
    assert "{{PIPELINE_DETAIL_BLOCKS}}" not in result
    assert "Feature bauen" in result
    assert "before" in result and "after" in result


def test_use_orchestrator_rule_wires_pipeline_details_dir_marker():
    # Regression guard for the main-chat-mode lean-detail follow-up: unlike
    # orchestrator.md (full PIPELINE_DETAIL_BLOCKS inline, fine for the
    # subagent), use-orchestrator.md is always-loaded in main-chat mode —
    # it must reference PIPELINE_DETAILS_DIR (one Read-on-demand pointer),
    # never PIPELINE_DETAIL_BLOCKS (which would inline every pipeline's full
    # stage detail into the always-on rules file).
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[1]
    content = (repo_root / "rules" / "1-generic" / "use-orchestrator.md").read_text(encoding="utf-8")
    assert "{{PIPELINE_DETAILS_DIR}}" in content
    assert "{{PIPELINE_DETAIL_BLOCKS}}" not in content


def test_orchestrator_template_wires_pipeline_detail_blocks_marker():
    # Regression guard for review finding C1: the aggregate per-pipeline
    # stage-detail rendering (_generate_pipeline_block via
    # generate_pipeline_detail_blocks) previously had NO template consumer
    # anywhere — computed but never substituted into any generated file.
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[1]
    content = (repo_root / "agents" / "1-generic" / "orchestrator.md").read_text(encoding="utf-8")
    assert "{{PIPELINE_DETAIL_BLOCKS}}" in content


def test_build_variables_wires_roles_config_into_plan_producer_coupling_check():
    # Regression guard for review finding C2: validate_pipelines() was being
    # called from build_variables() with only 2 positional args, so its
    # optional roles_config-driven plan-producer-coupling check (a real,
    # tested code path in pipelines.py) never actually ran in production —
    # a plan-driven pipeline with no declared producer role would silently
    # pass validation. A custom pipeline with a plan-driven stage and no
    # producer role declaring `produces.plan.pipeline` for it must surface
    # a warning end-to-end through build_variables().
    from pathlib import Path

    from scripts.lib.config import build_variables

    repo_root = Path(__file__).resolve().parents[1]
    config = {
        "quality-pipelines": {
            "custom-pipelines": {
                "custom-plan-driven": {
                    "stages": [
                        {
                            "id": "implement",
                            "mode": "plan-driven",
                            "plan-driven": {"fallback_agent": "developer"},
                        }
                    ]
                }
            }
        }
    }
    variables, warnings = build_variables(config, repo_root)
    assert any("custom-plan-driven" in w and "produces.plan.pipeline" in w for w in warnings)


def test_check_plan_producer_coupling_survives_malformed_stages_dict():
    # Regression test discovered while fixing review finding C2: wiring
    # roles_config through to validate_pipelines() makes
    # check_plan_producer_coupling() actually run in production for the
    # first time — it must not crash on the same malformed 'stages' shape
    # (dict instead of list) that validate_pipelines()'s own loop already
    # guards against (audit #402/#403).
    from scripts.lib.pipelines import check_plan_producer_coupling

    pipelines = {"p1": {"stages": {"review": {"loop": {"max_iterations": 5}}}}}
    warnings = check_plan_producer_coupling(pipelines, {"roles": {}})
    assert warnings == []


def test_resolve_pipeline_details_dir_explicit_override_wins():
    from scripts.lib.pipelines import resolve_pipeline_details_dir

    pc = {"agents_dir": ".claude/agents", "pipeline_details_dir": ".claude/custom-dir"}
    assert resolve_pipeline_details_dir(pc, "Claude") == ".claude/custom-dir"


def test_resolve_pipeline_details_dir_derives_from_agents_dir_sibling():
    from scripts.lib.pipelines import resolve_pipeline_details_dir

    pc = {"agents_dir": ".claude/agents"}
    assert resolve_pipeline_details_dir(pc, "Claude") == ".claude/pipeline-details"


def test_resolve_pipeline_details_dir_handles_nested_agents_dir():
    # Regression guard: a naive f".{provider.lower()}/pipeline-details" would
    # produce the wrong ".copilot/pipeline-details" for a provider whose
    # agents_dir nests deeper than the provider-name convention (Copilot:
    # .github/copilot/agents) — must derive from agents_dir's actual parent.
    from scripts.lib.pipelines import resolve_pipeline_details_dir

    pc = {"agents_dir": ".github/copilot/agents"}
    assert resolve_pipeline_details_dir(pc, "Copilot") == ".github/copilot/pipeline-details"


def test_resolve_pipeline_details_dir_falls_back_without_agents_dir():
    from scripts.lib.pipelines import resolve_pipeline_details_dir

    assert resolve_pipeline_details_dir({}, "Gemini") == ".gemini/pipeline-details"


def test_sync_pipeline_detail_files_writes_one_file_per_active_pipeline(tmp_path):
    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import sync_pipeline_detail_files

    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "pipeline-details"
    pipelines = {
        "p1": {"stages": [{"id": "x", "agent": "developer", "task": "Task A", "mode": "sequential"}]},
        "p2": {"stages": [{"id": "y", "agent": "git", "task": "Task B", "mode": "sequential"}]},
    }
    sync_pipeline_detail_files(pipelines, "Opencode", target_dir, project_root, {}, SyncLog(), dry_run=False)

    p1_file = target_dir / "p1.md"
    p2_file = target_dir / "p2.md"
    assert p1_file.exists()
    assert p2_file.exists()
    assert "Task A" in p1_file.read_text(encoding="utf-8")
    assert "Task B" in p2_file.read_text(encoding="utf-8")

    index_path = target_dir / ".agent-meta-managed"
    assert set(index_path.read_text(encoding="utf-8").split()) == {"p1.md", "p2.md"}


def test_sync_pipeline_detail_files_skips_disabled_and_inactive_provider(tmp_path):
    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import sync_pipeline_detail_files

    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "pipeline-details"
    pipelines = {
        "disabled": {"enabled": False, "stages": [{"id": "x", "agent": "developer", "task": "t", "mode": "sequential"}]},
        "claude-only": {
            "providers": {"default": "inactive", "include": ["Claude"]},
            "stages": [{"id": "y", "agent": "developer", "task": "t", "mode": "sequential"}],
        },
    }
    sync_pipeline_detail_files(pipelines, "Opencode", target_dir, project_root, {}, SyncLog(), dry_run=False)

    assert not (target_dir / "disabled.md").exists()
    assert not (target_dir / "claude-only.md").exists()


def test_sync_pipeline_detail_files_removes_stale_file_when_pipeline_deactivated(tmp_path):
    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import sync_pipeline_detail_files

    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "pipeline-details"
    both = {
        "p1": {"stages": [{"id": "x", "agent": "developer", "task": "Task A", "mode": "sequential"}]},
        "p2": {"stages": [{"id": "y", "agent": "git", "task": "Task B", "mode": "sequential"}]},
    }
    sync_pipeline_detail_files(both, "Opencode", target_dir, project_root, {}, SyncLog(), dry_run=False)
    assert (target_dir / "p1.md").exists()
    assert (target_dir / "p2.md").exists()

    only_p1 = {"p1": both["p1"]}
    sync_pipeline_detail_files(only_p1, "Opencode", target_dir, project_root, {}, SyncLog(), dry_run=False)
    assert (target_dir / "p1.md").exists()
    assert not (target_dir / "p2.md").exists()

    index_path = target_dir / ".agent-meta-managed"
    assert set(index_path.read_text(encoding="utf-8").split()) == {"p1.md"}


def test_sync_pipeline_detail_files_index_absent_is_fail_closed(tmp_path):
    """R-05: with no managed index, a pre-existing marker-less pipeline-detail
    file is never adopted/swept (fail-closed bootstrap); the current run's file
    is written and the index is created."""
    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import sync_pipeline_detail_files

    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "pipeline-details"
    target_dir.mkdir(parents=True)
    legacy = target_dir / "legacy-orphan.md"
    legacy.write_text("legacy, no index\n", encoding="utf-8")
    pipelines = {
        "p1": {"stages": [{"id": "x", "agent": "developer", "task": "Task A", "mode": "sequential"}]},
    }

    sync_pipeline_detail_files(
        pipelines, "Opencode", target_dir, project_root, {}, SyncLog(), dry_run=False)

    assert legacy.exists()
    assert (target_dir / "p1.md").exists()
    index_path = target_dir / ".agent-meta-managed"
    assert set(index_path.read_text(encoding="utf-8").split()) == {"p1.md"}


def test_feature_lifecycle_pipeline_definition_is_valid():
    import yaml
    from scripts.lib.pipelines import load_quality_pipelines, validate_pipelines

    agent_meta_root = "."  # repo root; test runs from repo root under pytest
    pipelines = load_quality_pipelines(agent_meta_root)
    assert "standard-feature" not in pipelines
    assert "feature-lifecycle" in pipelines

    fl = pipelines["feature-lifecycle"]
    expected_keywords = {
        "Feature implementieren", "Feature bauen", "neues Feature", "Funktion bauen",
        "Feature Lifecycle", "komplexes Feature", "Feature Pipeline",
    }
    assert expected_keywords.issubset(set(fl["signal_keywords"]))

    stage_ids = [s["id"] for s in fl["stages"]]
    assert stage_ids == ["branch", "approve", "requirement", "tests", "implement", "verify", "validate-and-document", "commit"]

    implement_stage = next(s for s in fl["stages"] if s["id"] == "implement")
    assert implement_stage["mode"] == "plan-driven"
    assert implement_stage["plan-driven"]["fallback_agent"] == "developer"

    requirement_stage = next(s for s in fl["stages"] if s["id"] == "requirement")
    assert requirement_stage["condition"] == {"dod_flag": "req-traceability"}

    # role-defaults.yaml roles: `feature` must be gone.
    with open("config/role-defaults.yaml", encoding="utf-8") as f:
        roles_cfg = yaml.safe_load(f)
    assert "feature" not in roles_cfg.get("roles", {})

    # Full validation must be clean against the roles this pipeline references.
    all_roles = set(roles_cfg.get("roles", {}).keys())
    errors = validate_pipelines({"feature-lifecycle": fl}, list(all_roles))
    assert errors == [], f"Unexpected validation errors: {errors}"


def test_plan_driven_allowed_agents_not_in_roles_is_filtered_not_error():
    # Issue #718: a backend-only project without frontend-component-engineer
    # active must not get a permanent, unresolvable validation error for
    # every sync just because feature-lifecycle's allowed_agents list names
    # a role the project never enabled.
    pipelines = {
        "feature-lifecycle": {
            "stages": [
                {"id": "implement", "agent": "developer", "mode": "plan-driven",
                 "plan-driven": {
                     "fallback_agent": "developer",
                     "allowed_agents": ["developer", "frontend-component-engineer"],
                 }},
            ],
        },
    }
    errors = validate_pipelines(pipelines, ["developer"])
    assert errors == []


def test_plan_driven_fallback_agent_not_in_roles_is_still_an_error():
    # fallback_agent is the one role plan-driven ALWAYS falls back to if the
    # plan names nobody usable -- unlike allowed_agents (an allowlist of
    # optional extras), a missing fallback_agent is a real config error.
    pipelines = {
        "feature-lifecycle": {
            "stages": [
                {"id": "implement", "agent": "developer", "mode": "plan-driven",
                 "plan-driven": {"fallback_agent": "frontend-component-engineer",
                                 "allowed_agents": ["developer"]}},
            ],
        },
    }
    errors = validate_pipelines(pipelines, ["developer"])
    # fallback_agent must still be flagged; allowed_agents must NOT be. (An exact
    # error count is brittle: validate_pipelines also appends a consolidated
    # "Summary: N missing role(s)" line whenever any role is missing, so the
    # fallback error yields two entries, not one.)
    assert any("fallback_agent" in e for e in errors)
    assert not any("allowed_agents" in e for e in errors)


def test_concept_driven_dev_spec_plan_stage_order():
    from scripts.lib.pipelines import inject_pipeline_blocks, load_quality_pipelines
    from scripts.lib.dod import resolve_dod
    pipelines = load_quality_pipelines(str(REPO_ROOT))
    dod = resolve_dod({"platforms": [], "spec-plan-workflow": {"enabled": True}}, REPO_ROOT)
    rendered = inject_pipeline_blocks(
        "{{PIPELINE_CONCEPT_DRIVEN_DEV_BLOCK}}", pipelines, "Claude", dod,
    )
    # Exakte Claude-Render-Strings (pipelines.py:639 sequential_item):
    #   {index}. background(agent="{agent}", prompt="{task}")
    assert 'background(agent="ideation"' in rendered
    order = [
        rendered.index('background(agent="ideation"'),
        rendered.index('background(agent="concept-specifier"'),
        rendered.index('background(agent="planner"'),
        rendered.index('prompt="Implementierung'),
    ]
    assert order == sorted(order)
    assert "Abnahme erforderlich vor Stage 'approve'" in rendered


def test_concept_driven_dev_spec_plan_hidden_when_disabled():
    from scripts.lib.pipelines import inject_pipeline_blocks, load_quality_pipelines
    from scripts.lib.dod import resolve_dod
    pipelines = load_quality_pipelines(str(REPO_ROOT))
    dod = resolve_dod({"platforms": [], "spec-plan-workflow": {"enabled": False}}, REPO_ROOT)
    rendered = inject_pipeline_blocks(
        "{{PIPELINE_CONCEPT_DRIVEN_DEV_BLOCK}}", pipelines, "Claude", dod,
    )
    assert "Abnahme erforderlich" not in rendered
    assert 'background(agent="planner"' not in rendered
    assert 'background(agent="ideation"' not in rendered


def test_planner_template_mentions_pipeline_stages_mandate(tmp_path):
    text = (REPO_ROOT / "agents" / "1-generic" / "planner.md").read_text(encoding="utf-8")
    assert "pipeline_stages" in text
    assert "fallback_agent" in text
    # A minimal generated plan with the documented frontmatter parses.
    plan = tmp_path / "2026-09-13-demo.md"
    plan.write_text("---\npipeline_stages:\n  implement: 1\n---\n# Demo\n", encoding="utf-8")
    from scripts.lib.pipelines import parse_plan_ref
    assert parse_plan_ref(str(plan))["stages"] == {"implement": 1}


# ---------------------------------------------------------------------------
# Task 21 (spec §Revision v6 A.3): concept-specify-loop + loop_ref support
# ---------------------------------------------------------------------------

_CONCEPT_PAIRS = [
    {
        "id": "concept-specify-loop",
        "generator": "concept-specifier",
        "critic": "concept-reviewer",
        "max_iterations": 3,
        "on_blocked": "escalate_to_orchestrator",
    }
]


def test_loop_ref_renders_resolved_generator_critic_and_max_iterations():
    """(a) A `loop_ref` stage renders the resolved pair's generator/critic/max."""
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "review",
                "agent": "concept-reviewer",
                "task": "Spec/Design reviewen",
                "mode": "loop",
                "loop_ref": "concept-specify-loop",
            }
        ]
    }
    block = _generate_pipeline_block(
        pipeline, "Opencode", reflection_pairs=_CONCEPT_PAIRS
    )
    assert 'subagent(agent="concept-specifier"' in block
    assert 'subagent(agent="concept-reviewer"' in block
    assert "Max iterations: 3" in block


def test_loop_ref_renders_from_real_role_defaults_without_explicit_pairs():
    """(a) Real config resolves without an explicit reflection_pairs argument."""
    from scripts.lib.pipelines import _generate_pipeline_block, load_quality_pipelines

    pipelines = load_quality_pipelines(str(REPO_ROOT))
    stage_pipeline = {"stages": [
        s for s in pipelines["concept-driven-dev"]["stages"] if s["id"] == "review"
    ]}
    block = _generate_pipeline_block(stage_pipeline, "Opencode")
    assert 'subagent(agent="concept-specifier"' in block
    assert 'subagent(agent="concept-reviewer"' in block
    assert "Max iterations: 3" in block


def test_validate_pipelines_rejects_unknown_loop_ref():
    """(b) An unknown `loop_ref` id is a validation error."""
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "review",
                    "agent": "concept-reviewer",
                    "mode": "loop",
                    "loop_ref": "does-not-exist",
                }
            ]
        }
    }
    errors = validate_pipelines(
        pipelines, available_roles=["concept-reviewer"], reflection_pairs=_CONCEPT_PAIRS
    )
    assert any("does-not-exist" in e for e in errors)


def test_validate_pipelines_rejects_both_loop_and_loop_ref():
    """(c) `loop` and `loop_ref` must not be combined on one stage."""
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "review",
                    "agent": "concept-reviewer",
                    "mode": "loop",
                    "loop": {"generator": "concept-specifier", "critic": "concept-reviewer"},
                    "loop_ref": "concept-specify-loop",
                }
            ]
        }
    }
    errors = validate_pipelines(
        pipelines, available_roles=["concept-reviewer", "concept-specifier"],
        reflection_pairs=_CONCEPT_PAIRS,
    )
    assert any("both" in e and "loop_ref" in e for e in errors)


def test_validate_pipelines_requires_loop_source_for_loop_mode():
    """(d) `mode: loop` with neither `loop` nor `loop_ref` is an error."""
    pipelines = {
        "p1": {
            "stages": [
                {"id": "review", "agent": "concept-reviewer", "mode": "loop"}
            ]
        }
    }
    errors = validate_pipelines(pipelines, available_roles=["concept-reviewer"])
    assert any("requires" in e and "loop" in e for e in errors)


def test_validate_pipelines_checks_resolved_loop_ref_roles():
    """Resolved generator/critic of a `loop_ref` are checked against roles."""
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "review",
                    "agent": "concept-reviewer",
                    "mode": "loop",
                    "loop_ref": "concept-specify-loop",
                }
            ]
        }
    }
    errors = validate_pipelines(
        pipelines, available_roles=["concept-reviewer"], reflection_pairs=_CONCEPT_PAIRS
    )
    assert any("concept-specifier" in e for e in errors)


def test_resolve_stage_loop_concept_driven_dev_review_ratchet():
    """(e) Equivalence ratchet: the migrated stage resolves to the pair values."""
    from scripts.lib.pipelines import load_quality_pipelines
    from scripts.lib.reflection import load_reflection_pairs, resolve_stage_loop

    pipelines = load_quality_pipelines(str(REPO_ROOT))
    pairs = load_reflection_pairs(str(REPO_ROOT / "config"))
    stage = next(
        s for s in pipelines["concept-driven-dev"]["stages"] if s["id"] == "review"
    )
    assert resolve_stage_loop(stage, pairs) == {
        "generator": "concept-specifier",
        "critic": "concept-reviewer",
        "max_iterations": 3,
    }


def test_find_pair_returns_none_for_unknown_and_missing_id():
    from scripts.lib.reflection import find_pair

    assert find_pair(_CONCEPT_PAIRS, "concept-specify-loop") is not None
    assert find_pair(_CONCEPT_PAIRS, "nope") is None
    assert find_pair(_CONCEPT_PAIRS, None) is None
    assert find_pair(None, "concept-specify-loop") is None


def test_generate_pipeline_block_raises_on_unknown_loop_ref():
    """M5: an unresolved `loop_ref` is fatal at render (no silent crit='')."""
    from scripts.lib.io import SyncError
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {
        "stages": [
            {
                "id": "review",
                "agent": "concept-reviewer",
                "task": "Spec/Design reviewen",
                "mode": "loop",
                "loop_ref": "does-not-exist",
            }
        ]
    }
    with pytest.raises(SyncError):
        _generate_pipeline_block(pipeline, "Opencode", reflection_pairs=_CONCEPT_PAIRS)


def test_inject_pipeline_blocks_honours_project_reflection_pair_overrides(tmp_path):
    """M4: a project override of a pair reaches the render path.

    ``inject_pipeline_blocks`` is the single resolution point: without an
    explicit list it must load the *effective* pairs (framework + project
    ``reflection-pairs.overrides``), not the framework-only fallback.
    """
    from scripts.lib.pipelines import inject_pipeline_blocks

    root = tmp_path / "agent-meta"
    (root / "config").mkdir(parents=True)
    (root / "config" / "role-defaults.yaml").write_text(
        "reflection_pairs:\n"
        "  - id: concept-specify-loop\n"
        "    generator: concept-specifier\n"
        "    critic: concept-reviewer\n"
        "    max_iterations: 3\n"
        "quality_pipelines: {}\n",
        encoding="utf-8",
    )
    (root / ".meta-config").mkdir(parents=True)
    (root / ".meta-config" / "project.yaml").write_text(
        "reflection-pairs:\n"
        "  overrides:\n"
        "    concept-specify-loop:\n"
        "      max_iterations: 7\n",
        encoding="utf-8",
    )
    pipelines = {
        "p": {
            "stages": [
                {
                    "id": "review",
                    "agent": "concept-reviewer",
                    "task": "review",
                    "mode": "loop",
                    "loop_ref": "concept-specify-loop",
                }
            ]
        }
    }
    rendered = inject_pipeline_blocks(
        "{{PIPELINE_DETAIL_BLOCKS}}", pipelines, "Opencode", {},
        agent_meta_root=root,
    )
    assert "Max iterations: 7" in rendered


def test_main_reflection_pair_is_pinned_to_dev_review_loop():
    """L2: MAX_ITERATIONS must follow `dev-review-loop`, not the first pair."""
    from scripts.lib.config import _select_main_reflection_pair

    pairs = [
        {"id": "concept-specify-loop", "max_iterations": 9},
        {"id": "dev-review-loop", "max_iterations": 4},
    ]
    assert _select_main_reflection_pair(pairs)["id"] == "dev-review-loop"
    assert _select_main_reflection_pair([{"id": "other", "max_iterations": 2}])["id"] == "other"
    assert _select_main_reflection_pair([]) is None


_TASK_REVIEW_PAIRS = [
    {
        "id": "task-req-review-loop",
        "generator": "developer",
        "critic": "validator",
        "max_iterations": 2,
        "on_blocked": "escalate_to_orchestrator",
    },
    {
        "id": "task-quality-review-loop",
        "generator": "developer",
        "critic": "code-reviewer",
        "max_iterations": 2,
        "on_blocked": "escalate_to_orchestrator",
    },
]


def _task_review_pipeline(max_rounds=4):
    pipeline = {
        "stages": [
            {"id": "implement", "agent": "developer", "mode": "sequential"},
            {
                "id": "review-req",
                "agent": "validator",
                "mode": "loop",
                "loop_ref": "task-req-review-loop",
            },
            {
                "id": "review-quality",
                "agent": "code-reviewer",
                "mode": "loop",
                "loop_ref": "task-quality-review-loop",
            },
        ],
    }
    if max_rounds is not None:
        pipeline["task-review"] = {"max-rounds": max_rounds}
    return pipeline


def test_task_review_rounds_cap_enforced():
    """AC-22: a cap below the sum of both review pairs is an error naming the pipeline."""
    pipelines = {"concept-driven-dev": _task_review_pipeline(max_rounds=3)}
    errors = _validate_task_review_rounds(pipelines, _TASK_REVIEW_PAIRS)
    assert any("concept-driven-dev" in e and "max-rounds" in e for e in errors), errors


def test_task_review_rounds_default_ok():
    """AC-22: 2 + 2 iterations fit the explicit cap of 4 and the implicit default."""
    pipelines = {"concept-driven-dev": _task_review_pipeline(max_rounds=4)}
    assert _validate_task_review_rounds(pipelines, _TASK_REVIEW_PAIRS) == []

    without_cap = {"concept-driven-dev": _task_review_pipeline(max_rounds=None)}
    assert _validate_task_review_rounds(without_cap, _TASK_REVIEW_PAIRS) == []


def test_task_review_rounds_missing_loop_ref_errors():
    """Fail-closed: a review stage without a loop_ref is rejected."""
    pipelines = {
        "p1": {
            "stages": [{"id": "review-req", "agent": "validator", "mode": "loop"}],
        }
    }
    errors = _validate_task_review_rounds(pipelines, _TASK_REVIEW_PAIRS)
    assert any("p1" in e and "review-req" in e for e in errors), errors


def test_task_review_rounds_missing_max_iterations_errors():
    """Fail-closed: an explicit max_iterations >= 1 is required on the pair."""
    pipelines = {
        "p1": {
            "stages": [
                {
                    "id": "review-quality",
                    "agent": "code-reviewer",
                    "mode": "loop",
                    "loop_ref": "task-quality-review-loop",
                }
            ],
        }
    }
    pairs = [
        {
            "id": "task-quality-review-loop",
            "generator": "developer",
            "critic": "code-reviewer",
        }
    ]
    errors = _validate_task_review_rounds(pipelines, pairs)
    assert any("p1" in e and "review-quality" in e for e in errors), errors


def test_task_review_rounds_shipped_config_is_clean():
    """AC-21: the shipped concept-driven-dev review stages satisfy the round cap."""
    from scripts.lib.pipelines import load_quality_pipelines
    from scripts.lib.reflection import load_reflection_pairs

    pipelines = load_quality_pipelines(str(REPO_ROOT))
    pairs = load_reflection_pairs(str(REPO_ROOT / "config"))
    assert _validate_task_review_rounds(pipelines, pairs) == []


def test_bugfix_has_mandatory_root_cause_stage():
    """AC-23: bugfix gates the fix behind an unconditional root-cause stage."""
    from scripts.lib.pipelines import load_quality_pipelines

    pipelines = load_quality_pipelines(str(REPO_ROOT))
    stages = pipelines["bugfix"]["stages"]
    ids = [stage["id"] for stage in stages]

    assert "root-cause" in ids, ids
    assert ids.index("triage") < ids.index("root-cause") < ids.index("fix")

    root_cause = stages[ids.index("root-cause")]
    assert root_cause["agent"] == "bug-feature-analyzer"
    assert root_cause["mode"] == "sequential"
    assert "condition" not in root_cause


def test_quick_fix_root_cause_is_conditional():
    """AC-23: quick-fix keeps the root-cause stage behind the DoD flag."""
    from scripts.lib.pipelines import load_quality_pipelines

    pipelines = load_quality_pipelines(str(REPO_ROOT))
    stages = pipelines["quick-fix"]["stages"]
    ids = [stage["id"] for stage in stages]

    assert "root-cause" in ids, ids
    assert ids.index("root-cause") < ids.index("fix")

    root_cause = stages[ids.index("root-cause")]
    assert root_cause["agent"] == "bug-feature-analyzer"
    assert root_cause["mode"] == "conditional"
    assert root_cause["condition"] == {"dod_flag": "root-cause-required"}


# --- IC-18 no. 12 / IC-15 no. 18: validation against ActiveSet.roles (AC-52) ---

_ACTIVE_SET_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "active-set"


def _fixture_pipeline_warnings(tmp_path, fixture):
    """Run build_variables for an active-set fixture, return its pipeline warnings.

    The active-set drops are reported once per pipeline as
    ``active-set.pipeline-dropped``; per-stage ``quality-pipelines:`` duplicates
    for missing roles are suppressed (#1692).
    """
    import shutil

    from scripts.lib.config import build_variables, load_config

    (tmp_path / ".meta-config").mkdir()
    dest = tmp_path / ".meta-config" / "project.yaml"
    shutil.copyfile(_ACTIVE_SET_FIXTURES / fixture / ".meta-config" / "project.yaml", dest)
    with dest.open("a", encoding="utf-8") as fh:
        fh.write("project:\n  name: t\n  prefix: t\n")
    config = load_config(dest)
    _, warnings = build_variables(config, REPO_ROOT, tmp_path)
    return [
        w for w in warnings
        if w.startswith("quality-pipelines:") or w.startswith("active-set.pipeline-dropped:")
    ]


def test_p20_pipeline_warning_names_gate_dropped_senior_developer(tmp_path):
    # AC-52: the p20 fixture lists senior-developer in `roles:` but the
    # developer_tiers gate drops it -- the old raw allowlist check stayed silent.
    warnings = _fixture_pipeline_warnings(tmp_path, "p20")
    dropped = [w for w in warnings if w.startswith("active-set.pipeline-dropped:")]
    assert any("senior-developer" in w for w in dropped), warnings
    # #1692: the missing role is reported once, not per stage + summary.
    assert not [w for w in warnings if "not found in available roles" in w], warnings


def test_pall_default_reports_gate_dropped_roles_referenced_by_pipelines(tmp_path):
    # F-23: without a `roles:` key the validator used ALL roles (0 warnings).
    warnings = _fixture_pipeline_warnings(tmp_path, "pall")
    joined = "\n".join(warnings)
    assert "validator" in joined and "senior-developer" in joined, warnings


def test_p10_inactive_dod_flag_stage_does_not_warn(tmp_path):
    # AC-52: quick-fix/root-cause is conditional on root-cause-required (off in the
    # default DoD preset) and not rendered -> no warning for bug-feature-analyzer
    # there, although p10 lacks that role. Other stages (bugfix) still warn.
    warnings = _fixture_pipeline_warnings(tmp_path, "p10")
    assert not [w for w in warnings if "quick-fix" in w], warnings
    assert any("pipeline 'bugfix'" in w and "bug-feature-analyzer" in w for w in warnings)


def _conditional_pipeline():
    return {
        "p": {
            "stages": [
                {"id": "a", "agent": "git", "mode": "sequential", "task": "x"},
                {"id": "b", "agent": "ghost", "mode": "conditional", "task": "y",
                 "condition": {"dod_flag": "some-flag"}},
            ]
        }
    }


def test_validate_pipelines_skips_stage_with_inactive_dod_flag():
    assert validate_pipelines(_conditional_pipeline(), ["git"], active_dod={"some-flag": False}) == []


def test_validate_pipelines_still_checks_stage_with_active_dod_flag():
    errors = validate_pipelines(_conditional_pipeline(), ["git"], active_dod={"some-flag": True})
    assert any("ghost" in e for e in errors)
    # Without DoD information every stage is validated (unchanged behavior).
    assert any("ghost" in e for e in validate_pipelines(_conditional_pipeline(), ["git"]))


def test_agent_renderer_consumes_the_variable_builders_effective_pipelines(tmp_path):
    # IC-18 no. 12: no re-derivation in the renderer -- the dict from the
    # variable builder (config.py) decides which pipeline blocks are injected.
    from scripts.lib.agent_sync import _apply_content_pipeline
    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import PIPELINES_EFFECTIVE_KEY

    only_custom = {
        "custom-pipe": {
            "description": "custom",
            "stages": [{"id": "s1", "agent": "git", "task": "UNIQUE-TASK-MARKER", "mode": "sequential"}],
        }
    }
    config = {}
    content = _apply_content_pipeline(
        "A {{PIPELINE_CUSTOM_PIPE_BLOCK}} B {{PIPELINE_FEATURE_LIFECYCLE_BLOCK}}",
        config, "Claude", {PIPELINES_EFFECTIVE_KEY: only_custom}, "src.md", None, REPO_ROOT, SyncLog(),
    )
    assert "UNIQUE-TASK-MARKER" in content
    # feature-lifecycle is not in the builder's dict -> its placeholder stays untouched.
    assert "Feature-Branch anlegen" not in content


def test_feature_lifecycle_approval_gate_follows_spec_plan_switch():
    # #1158 K-03: feature-lifecycle must not bypass the spec/plan approval
    # gate. With the workflow on, an `approve` gate precedes implementation;
    # with it off (e.g. rapid-prototyping default), no gate and no overhead.
    from scripts.lib.pipelines import inject_pipeline_blocks, load_quality_pipelines
    from scripts.lib.dod import resolve_dod
    pipelines = load_quality_pipelines(str(REPO_ROOT))
    for enabled in (True, False):
        dod = resolve_dod({"platforms": [], "spec-plan-workflow": {"enabled": enabled}}, REPO_ROOT)
        rendered = inject_pipeline_blocks(
            "{{PIPELINE_FEATURE_LIFECYCLE_BLOCK}}", pipelines, "Claude", dod,
        )
        gate = "Abnahme erforderlich vor Stage 'approve'"
        assert (gate in rendered) is enabled
        if enabled:
            assert "Status: APPROVED" in rendered
            assert rendered.index(gate) < rendered.index("**implement**")


def test_concept_driven_dev_stage_order_includes_review_and_approval_gate():
    """#1794: spec-draft -> review -> approve (requires_approval) -> plan."""
    import yaml

    with open(REPO_ROOT / "config" / "role-defaults.yaml", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    stages = data["quality_pipelines"]["concept-driven-dev"]["stages"]
    ids = [stage["id"] for stage in stages]
    for required in ("classify", "specify", "review", "approve", "plan"):
        assert required in ids, ids
    assert ids.index("specify") < ids.index("review") < ids.index("approve") < ids.index("plan")
    by_id = {stage["id"]: stage for stage in stages}
    assert by_id["specify"]["agent"] == "concept-specifier"
    assert by_id["review"]["agent"] == "concept-reviewer"
    assert by_id["approve"]["requires_approval"] is True
    assert by_id["plan"]["agent"] == "planner"


def test_safe_load_reflection_pairs_lets_keyboard_interrupt_through(monkeypatch):
    """#1155 F9: Ctrl-C must not be swallowed; SystemExit (no PyYAML) still is."""
    from scripts.lib import pipelines

    def _raise(exc):
        def _inner(_root=None):
            raise exc
        return _inner

    monkeypatch.setattr(pipelines, "effective_reflection_pairs", _raise(SystemExit(1)))
    assert pipelines._safe_load_reflection_pairs() == []
    monkeypatch.setattr(pipelines, "effective_reflection_pairs", _raise(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        pipelines._safe_load_reflection_pairs()


# --- Merge rules and shared check (intent routing stage 1c, IC-13 / IC-16) ---

_PAIRS = [{"id": "pair", "generator": "developer", "critic": "code-reviewer", "max_iterations": 2}]
_ROLES = {"developer", "code-reviewer", "tester"}


def _base():
    return {"p": {"description": "d", "stages": [
        {"id": "fix", "agent": "developer", "task": "t", "mode": "sequential"},
        {"id": "ref", "agent": "code-reviewer", "task": "t", "mode": "loop", "loop_ref": "pair"},
        {"id": "inline", "agent": "code-reviewer", "task": "t", "mode": "loop",
         "loop": {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}},
        {"id": "cond", "agent": "tester", "task": "t", "mode": "conditional",
         "condition": {"dod_flag": "tests-required"}},
    ]}}


def _override(stage_id, fields):
    return {"overrides": {"p": {"stages": {stage_id: fields}}}}


def _check(overrides, base=None):
    return check_pipeline_config(
        _base() if base is None else base, overrides,
        known_roles=_ROLES, reflection_pairs=_PAIRS)


def _check_stage(stage):
    return _check({"custom-pipelines": {"c": {"stages": [{"id": "s", **stage}]}}})


def _merged_stage(stage_id, fields):
    stages = apply_overrides(_base(), _override(stage_id, fields))["p"]["stages"]
    return next(stage for stage in stages if stage["id"] == stage_id)


def test_override_loop_drops_inherited_loop_ref_and_vice_versa():  # AC-53
    loop = {"generator": "developer", "critic": "code-reviewer", "max_iterations": 5}
    merged = _merged_stage("ref", {"loop": loop})
    assert merged["loop"] == loop and "loop_ref" not in merged
    merged = _merged_stage("inline", {"loop_ref": "pair"})
    assert merged["loop_ref"] == "pair" and "loop" not in merged
    assert _check(_override("ref", {"loop": loop})) == []
    # Removing the field the stage does not use keeps the inherited source.
    assert _merged_stage("ref", {"loop": None})["loop_ref"] == "pair"


def test_override_setting_loop_and_loop_ref_keeps_both():
    # Rendering stays as before (loop_ref wins); the check reports the stage.
    merged = _merged_stage("ref", {"loop": _LOOP, "loop_ref": "pair"})
    assert merged["loop"] == _LOOP and merged["loop_ref"] == "pair"


@pytest.mark.parametrize("fields", [
    {"optional": True, "agent": "inactive-role", "mode": "loop"},
    {"agent": "developer", "mode": "conditional", "condition": {"dod_flag": "off"}},
])
def test_double_loop_source_is_reported_for_skipped_stages(fields):
    stage = {"id": "s", "task": "t", "loop": _LOOP, "loop_ref": "pair", **fields}
    errors = validate_pipelines({"c": {"stages": [stage]}}, ["developer"],
                                reflection_pairs=_PAIRS, active_dod={"off": False})
    assert len([e for e in errors if "both 'loop' and 'loop_ref'" in e]) == 1, errors


def test_null_removes_inherited_stage_field_including_condition():  # AC-53
    assert "condition" not in _merged_stage("cond", {"condition": None})
    assert "task" not in _merged_stage("fix", {"task": None})
    assert "condition" not in _merged_stage(
        "new", {"agent": "developer", "task": "t", "condition": None})
    # The condition used to crash the DoD filter when it stayed None.
    effective = apply_overrides(_base(), _override("cond", {"condition": None}))
    validate_pipelines(effective, sorted(_ROLES), reflection_pairs=_PAIRS,
                       active_dod={"tests-required": False})
    assert any(e.startswith("pipeline.missing-field: override: ") and "cond.condition" in e
               for e in _check(_override("cond", {"condition": None})))


def test_apply_overrides_does_not_mutate_base():
    base = _base()
    overrides = _override("ref", {"loop": {"max_iterations": 5}, "task": None})
    overrides["overrides"]["p"]["stages"]["new"] = {"agent": "developer", "condition": None}
    apply_overrides(base, overrides)
    assert base == _base()
    assert overrides["overrides"]["p"]["stages"]["new"] == {"agent": "developer", "condition": None}


_LOOP = {"generator": "developer", "critic": "code-reviewer"}
_COMPLETE_STAGES = {
    "sequential": {"agent": "developer", "task": "t"},
    "fanout": {"agent": "developer", "task": "t"},
    "parallel_group": {"parallel_group": [{"agent": "developer", "task": "t"}]},
    "loop": {"agent": "developer", "task": "t", "loop": _LOOP},
    "conditional": {"agent": "developer", "task": "t", "condition": {"payload_flag": "x"}},
    "plan-driven": {"plan-driven": {"fallback_agent": "developer"}},
    "run_pipeline": {"run_pipeline": "p"},
}
REQUIRED_FIELD_CASES = [
    ("sequential", "agent"), ("sequential", "task"),
    ("fanout", "agent"), ("fanout", "task"),
    ("parallel_group", "parallel_group"),
    ("parallel_group", "parallel_group.0.agent"), ("parallel_group", "parallel_group.0.task"),
    ("loop", "agent"), ("loop", "task"), ("loop", "loop"),
    ("loop", "loop.generator"), ("loop", "loop.critic"),
    ("conditional", "agent"), ("conditional", "task"), ("conditional", "condition"),
    ("plan-driven", "plan-driven"), ("plan-driven", "plan-driven.fallback_agent"),
    ("run_pipeline", "run_pipeline"),
]


@pytest.mark.parametrize("mode,missing", REQUIRED_FIELD_CASES)
def test_missing_required_field_is_reported(mode, missing):
    stage = copy.deepcopy(_COMPLETE_STAGES[mode])
    target = stage
    *parents, field = [int(key) if key.isdigit() else key for key in missing.split(".")]
    for key in parents:
        target = target[key]
    del target[field]
    errors = _check_stage({"mode": mode, **stage})
    assert len(errors) == 1, errors
    assert "custom-pipelines.c" in errors[0] and str(field) in errors[0]


@pytest.mark.parametrize("mode", PIPELINE_MODES)
def test_complete_stage_of_every_mode_passes(mode):
    assert _check_stage({"mode": mode, **_COMPLETE_STAGES[mode]}) == []


def test_fanout_items_replace_the_task_and_missing_mode_is_sequential():
    assert _check_stage({"mode": "fanout", "agent": "developer", "fanout_items": [{"task": "a"}]}) == []
    assert _check_stage({"agent": "developer", "task": "t"}) == []
    assert any(".task" in e for e in _check_stage({"agent": "developer"}))


def test_unknown_mode_is_an_error():
    for mode in ("agent_decision", None, ["loop"]):
        errors = _check_stage({"mode": mode, "agent": "developer", "task": "t"})
        assert len(errors) == 1 and errors[0].startswith("pipeline.unknown-mode: custom: "), errors
        assert "plan-driven" in errors[0]


@pytest.mark.parametrize("field,value", [
    ("agent", ["developer"]), ("task", 1), ("loop", "pair"), ("loop", {"max_iterations": True}),
    ("condition", "x"), ("plan-driven", []), ("plan-driven", {"allowed_agents": "developer"}),
    ("parallel_group", {"agent": "developer"}), ("parallel_group", ["developer"]),
    ("run_pipeline", ["p"]), ("fanout_items", "x"), ("optional", "yes"), ("condition", None),
])
def test_wrong_stage_field_type_is_an_error(field, value):
    errors = _check_stage({"agent": "developer", "task": "t", field: value})
    assert any(e.startswith(f"pipeline.invalid-type: custom: quality-pipelines.custom-pipelines.c."
                            f"stages.s.{field}") for e in errors), errors


@pytest.mark.parametrize("field,value", [
    ("signal_keywords", "fix"), ("providers", {"include": None}), ("max_depth", "4"),
    ("task-review", 4), ("enabled", "yes"), ("description", None), ("on_error", 1),
])
def test_wrong_pipeline_field_type_is_an_error(field, value):
    errors = _check({"overrides": {"p": {field: value}}})
    assert any(e.startswith(f"pipeline.invalid-type: override: quality-pipelines.overrides.p.{field}")
               for e in errors), errors


_SINGLE_SEQ = {"id": "s", "agent": "developer", "task": "t"}
_SINGLE_LOOP = {"id": "s", "agent": "developer", "task": "t", "mode": "loop", "loop": _LOOP}


@pytest.mark.parametrize("overrides,where,value", [
    ({"custom-pipelines": {"c": {"stages": [
        {**_SINGLE_LOOP, "loop": {**_LOOP, "max_iterations": 0}}]}}},
     "custom: quality-pipelines.custom-pipelines.c.stages.s.loop.max_iterations", 0),
    ({"custom-pipelines": {"c": {"stages": [_SINGLE_SEQ], "task-review": {"max-rounds": 0}}}},
     "custom: quality-pipelines.custom-pipelines.c.task-review.max-rounds", 0),
    ({"custom-pipelines": {"c": {"stages": [_SINGLE_SEQ], "task-review": {"max-rounds": -1}}}},
     "custom: quality-pipelines.custom-pipelines.c.task-review.max-rounds", -1),
    ({"overrides": {"p": {"task-review": {"max-rounds": 0}}}},
     "override: quality-pipelines.overrides.p.task-review.max-rounds", 0),
])
def test_values_below_one_are_reported_with_full_path(overrides, where, value):
    errors = _check(overrides)
    assert errors == [f"pipeline.out-of-range: {where}: must be at least 1, got {value}"], errors


def test_value_of_one_is_not_reported():
    overrides = {"custom-pipelines": {"c": {
        "stages": [{**_SINGLE_LOOP, "loop": {**_LOOP, "max_iterations": 1}}],
        "task-review": {"max-rounds": 1}}}}
    assert _check(overrides) == []


def test_partial_loop_override_reports_missing_roles():
    errors = _check(_override("inline", {"loop": {"max_iterations": 5}}))
    assert any("generator" in e for e in errors) and any("critic" in e for e in errors)


@pytest.mark.parametrize("loop", [_LOOP, {}])
@pytest.mark.parametrize("mode", ["loop", "sequential"])
def test_loop_and_loop_ref_together_is_an_error(loop, mode):
    errors = _check_stage(
        {"mode": mode, "agent": "developer", "task": "t", "loop": loop, "loop_ref": "pair"})
    assert len(errors) == 1 and errors[0].startswith("pipeline.invalid: custom: "), errors
    assert "both 'loop' and 'loop_ref'" in errors[0]


def test_unknown_override_pipeline_points_to_custom_pipelines():
    errors = _check({"overrides": {"gone": {"description": "x"}}})
    assert len(errors) == 1
    assert errors[0].startswith("pipeline.stale-override: override: quality-pipelines.overrides.gone: ")
    assert "custom-pipelines" in errors[0]


def test_unknown_stage_id_needs_full_fields_but_full_entry_is_ok():
    errors = _check(_override("typo", {"agent": "developer"}))
    assert len(errors) == 1
    assert errors[0].startswith(
        "pipeline.incomplete-stage: override: quality-pipelines.overrides.p.stages.typo.task: ")
    # The key is the stage id, so a complete entry need not repeat it.
    full = _override("extra", {"agent": "developer", "task": "t"})
    assert _check(full) == []
    assert apply_overrides(_base(), full)["p"]["stages"][-1]["id"] == "extra"


@pytest.mark.parametrize("overrides,path", [
    ([], "quality-pipelines"),
    ({"overrides": "x"}, "quality-pipelines.overrides"),
    ({"custom-pipelines": ["x"]}, "quality-pipelines.custom-pipelines"),
    ({"overrides": {"p": None}}, "quality-pipelines.overrides.p"),
    ({"overrides": {"gone": "x"}}, "quality-pipelines.overrides.gone"),
    ({"custom-pipelines": {"c": "x"}}, "quality-pipelines.custom-pipelines.c"),
    (_override("fix", "x"), "quality-pipelines.overrides.p.stages.fix"),
    (_override("new", None), "quality-pipelines.overrides.p.stages.new"),
])
def test_non_mapping_override_and_stage_do_not_crash(overrides, path):
    # The malformed entry is ignored; the framework pipelines stay available.
    assert apply_overrides(_base(), overrides) == _base()
    pipeline_config_notices(_base(), overrides)
    assert [e for e in _check(overrides) if f": {path}: " in e]


def test_malformed_base_is_reported_instead_of_crashing():
    override = _override("fix", {"task": "x"})
    for broken in ("x", {"stages": "x"}, {"stages": ["x"]}, {"stages": [{"agent": "developer"}]}):
        assert _check(override, base={"p": broken}), broken
        assert _check({}, base={"p": broken}), broken


def test_shipped_pipelines_pass():
    from scripts.lib.config import build_role_map
    from scripts.lib.pipelines import load_quality_pipelines
    from scripts.lib.reflection import load_reflection_pairs

    shipped = load_quality_pipelines(str(REPO_ROOT))
    assert shipped
    assert check_pipeline_config(
        shipped, {}, known_roles=set(build_role_map(REPO_ROOT)),
        reflection_pairs=load_reflection_pairs(str(REPO_ROOT / "config"))) == []
    assert pipeline_config_notices(shipped, {}) == []


def test_notices_cover_the_two_allowed_cases():
    overrides = {
        "overrides": {"gone": {"enabled": False}, "p": {"enabled": False}},
        "custom-pipelines": {"p": _base()["p"], "own": _base()["p"]},
    }
    assert _check(overrides) == []
    notices = pipeline_config_notices(_base(), overrides)
    assert [n.split(": ")[:3] for n in notices] == [
        ["pipeline.disabled-unknown", "override", "quality-pipelines.overrides.gone"],
        ["pipeline.replaces-framework", "custom", "quality-pipelines.custom-pipelines.p"],
    ]


def test_check_result_is_sorted_and_unique():
    errors = _check({"overrides": {"z": {}, "a": {}}})
    assert errors == sorted(set(errors)) and len(errors) == 2


def _sync(quality_pipelines):
    from scripts.lib.config import build_variables

    variables, warnings = build_variables({"quality-pipelines": quality_pipelines}, REPO_ROOT)
    return variables, warnings


_SEQ = {"id": "s", "agent": "developer", "task": "t"}


@pytest.mark.parametrize("quality_pipelines,expected", [
    ({"custom-pipelines": {"c": {"stages": [{**_SEQ, "mode": "agent_decision"}]}}},
     "pipeline.unknown-mode: "),
    ({"custom-pipelines": {"c": {"stages": [{**_SEQ, "optional": "yes"}]}}},
     "pipeline.invalid-type: "),
    ({"custom-pipelines": {"c": {"stages": [{"id": "s", "agent": "developer"}]}}},
     "pipeline.missing-field: "),
    ({"custom-pipelines": {"c": {"stages": [
        {**_SEQ, "mode": "loop", "loop": _LOOP, "loop_ref": "dev-review-loop"}]}}},
     "both 'loop' and 'loop_ref'"),
    ({"overrides": {"gone": {"stages": [_SEQ]}}}, "pipeline.stale-override: "),
    ({"overrides": {"quick-fix": {"stages": {"typo": {"agent": "developer"}}}}},
     "pipeline.incomplete-stage: "),
    ({"overrides": {"gone": {"enabled": False}}}, "pipeline.disabled-unknown: "),
    ({"custom-pipelines": {"quick-fix": {"stages": [_SEQ]}}}, "pipeline.replaces-framework: "),
    ({"custom-pipelines": {"c": {"stages": [
        {**_SEQ, "mode": "loop", "loop": {**_LOOP, "max_iterations": 0}}]}}},
     "pipeline.out-of-range: "),
])
def test_sync_keeps_todays_behaviour_and_warns(quality_pipelines, expected):
    variables, warnings = _sync(quality_pipelines)
    assert len([w for w in warnings if expected in w]) == 1, warnings
    # Grace period: the affected pipeline and the shipped ones still render.
    assert variables["QUALITY_PIPELINES_ENABLED"] == "true"
    assert "`quick-fix`" in variables["PIPELINE_MATCH_TABLE"]
    for name in quality_pipelines.get("custom-pipelines", {}):
        assert f"`{name}`" in variables["PIPELINE_MATCH_TABLE"]


def test_sync_reports_the_path_even_when_validation_crashes():
    variables, warnings = _sync(
        {"custom-pipelines": {"c": {"providers": {"include": None}, "stages": [_SEQ]}}})
    assert any("custom-pipelines.c.providers.include" in w for w in warnings), warnings


def test_sync_without_overrides_adds_no_pipeline_findings():
    assert not [w for w in _sync({})[1] if w.startswith("pipeline.")]


# ---------------------------------------------------------------------------
# Stage schema, grace period and role audit (IC-16)
# ---------------------------------------------------------------------------

_SCHEMA = json.loads(
    (REPO_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
_STAGE_PROPERTIES = _SCHEMA["$defs"]["stageItem"]["properties"]


def _schema_accepts(definition):
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft7Validator(
        _SCHEMA["properties"]["quality-pipelines"] | {"$defs": _SCHEMA["$defs"]})
    return validator.is_valid({"overrides": {"p": definition}})


def test_schema_mode_enum_matches_pipeline_modes():
    assert tuple(_STAGE_PROPERTIES["mode"]["enum"]) == PIPELINE_MODES


def test_schema_declares_every_stage_field_pipelines_reads():
    source = _PIPELINES_MODULE.read_text(encoding="utf-8")
    read = set(re.findall(r'\b(?:stage|st|s)(?:\.get\(|\[)"([\w-]+)"', source))
    assert {"loop_ref", "optional", "allow_orchestrator", "requires_approval"} <= read
    assert read - set(_STAGE_PROPERTIES) == set()


def test_schema_requires_only_the_stage_id():
    assert _SCHEMA["$defs"]["stageItem"]["required"] == ["id"]
    assert _schema_accepts({"stages": [{"id": "s", "plan-driven": {"fallback_agent": "a"},
                                        "mode": "plan-driven"}]})


def test_schema_id_keyed_override_takes_partial_and_null_fields():
    override = _SCHEMA["$defs"]["stageOverride"]
    assert "required" not in override
    assert set(override["properties"]) == set(_STAGE_PROPERTIES)
    assert _schema_accepts({"stages": {"s": {"agent": "x"}}})
    assert _schema_accepts({"stages": {"s": {name: None for name in _STAGE_PROPERTIES}}})
    assert not _schema_accepts({"stages": {"s": {"agent": 5}}})
    # null removes a field only in the id-keyed form.
    assert not _schema_accepts({"stages": [{"id": "s", "condition": None}]})


@pytest.mark.parametrize("has_jsonschema", [True, False])
def test_pipeline_schema_finding_warns_once_and_does_not_abort(
        monkeypatch, capsys, tmp_path, has_jsonschema):
    if has_jsonschema:
        pytest.importorskip("jsonschema")
    monkeypatch.setattr(config_lib, "_JSONSCHEMA_AVAILABLE", has_jsonschema)
    path = tmp_path / ".meta-config" / "project.yaml"
    path.parent.mkdir(parents=True)
    stage = {**_SEQ, "optional": "yes"}
    path.write_text(yaml.safe_dump({
        "project": {"name": "probe", "prefix": "pr"}, "ai-providers": ["Claude"],
        "quality-pipelines": {"custom-pipelines": {"c": {"stages": [stage]}}},
    }), encoding="utf-8")
    config = config_lib.load_config(path)
    captured = capsys.readouterr()
    assert "quality-pipelines" not in captured.out + captured.err
    warnings = config_lib.build_variables(config, REPO_ROOT)[1]
    assert len([w for w in warnings if "stages.s.optional" in w]) == 1, warnings


def test_audit_collects_fallback_and_allowed_agents():
    plan = {"fallback_agent": "fallback-role", "allowed_agents": ["allowed-role", None]}
    refs = _collect_pipeline_role_refs({"quality-pipelines": {"overrides": {"p": {"stages": {
        "s": {"plan-driven": plan}}}}}})
    assert refs == {"fallback-role", "allowed-role"}


@pytest.mark.parametrize("condition", [None, "dod_flag"])
@pytest.mark.parametrize("section,name", [("custom-pipelines", "c"), ("overrides", "quick-fix")])
def test_condition_that_is_no_mapping_keeps_the_pipelines(condition, section, name):  # #1851
    # List form on purpose: an id-keyed override would drop a null field.
    stage = {**_SEQ, "mode": "conditional", "condition": condition}
    variables, warnings = _sync({section: {name: {"stages": [stage]}}})
    assert variables["QUALITY_PIPELINES_ENABLED"] == "true", warnings
    assert "`quick-fix`" in variables["PIPELINE_MATCH_TABLE"]
    assert f"`{name}`" in variables["PIPELINE_MATCH_TABLE"]


def test_pipeline_warnings_escape_control_characters():         # #1877
    # The unknown role drops the pipeline; else the unknown loop_ref aborts the render.
    stages = [
        {"id": "s\nx", "agent": "developer", "task": "t", "mode": "loop", "loop_ref": "no\npair"},
        {"id": "g\ny", "agent": "ghost\nrole", "task": "t"},
    ]
    _, warnings = _sync({"custom-pipelines": {"c": {"stages": stages}}})
    own = [w for w in warnings
           if "active-set.pipeline-dropped:" in w or "not found in reflection_pairs" in w]
    assert len(own) >= 2, warnings
    assert not [w for w in own if "\n" in w], own
    assert any("no\\npair" in w for w in own), own


def test_multiline_stage_texts_render_on_one_line():            # R-12
    from scripts.lib.pipelines import _generate_pipeline_block

    task = "t\n\n## 99. Injected"
    block = _generate_pipeline_block({"stages": [
        {"id": "a", "agent": "developer", "task": task},
        {"id": "b", "mode": "parallel_group",
         "parallel_group": [{"agent": "developer", "task": task}]},
    ]}, "Claude")
    assert not [line for line in block.splitlines() if line.lstrip().startswith("## ")], block
    assert block.count("t ## 99. Injected") == 2, block


def test_misspelled_pipeline_keys_are_reported_with_the_likely_name():     # R-07
    from scripts.lib.pipelines import load_quality_pipelines

    stage = {**_SEQ, "agnt": "developer"}
    notices = pipeline_config_notices(load_quality_pipelines(str(REPO_ROOT)), {
        "overides": {},
        "custom-pipelines": {"c": {"descripton": "d", "x-own": 1, "stages": [stage]}}})
    assert [n.split(": ")[:3] for n in notices] == [
        ["pipeline.unknown-key", "custom", "quality-pipelines.custom-pipelines.c.descripton"],
        ["pipeline.unknown-key", "custom", "quality-pipelines.custom-pipelines.c.stages.s.agnt"],
        ["pipeline.unknown-key", "override", "quality-pipelines.overides"],
    ]
    for notice, name in zip(notices, ("description", "agent", "overrides")):
        assert f"did you mean '{name}'?" in notice


def test_shipped_keys_are_never_reported_as_unknown():                      # R-07, AC-57
    from scripts.lib.pipelines import load_quality_pipelines

    shipped = load_quality_pipelines(str(REPO_ROOT))
    copies = {f"{name}-copy": pipeline for name, pipeline in shipped.items()}
    notices = pipeline_config_notices(shipped, {"custom-pipelines": copies})
    assert not [n for n in notices if n.startswith("pipeline.unknown-key: ")], notices


# --- Selection fields in stages (intent routing stage 6a, IC-13 / IC-16) ---

_SELECT_LOOP = {"generator": "developer", "critic": "code-reviewer", "max_iterations": 2}
_SELECT_BASE = {"p": {"stages": [
    {"id": "fix", "agent": "developer", "task": "t", "mode": "sequential", "select": "review"},
    {"id": "review", "agent": "developer", "task": "t", "mode": "loop", "select": "review",
     "rework_from": "fix", "loop": _SELECT_LOOP}]}}
_SELECT_PAIRS = [{"id": "own", "generator": "my-dev", "critic": "code-reviewer"}]


@pytest.mark.parametrize("stage,override,select,rework", [
    ("fix", {"agent": "my-dev"}, None, None),
    ("fix", {"agent": "developer"}, "review", None),
    ("fix", {"agent": "my-dev", "select": "review"}, "review", None),
    ("review", {"agent": "code-reviewer"}, "review", "fix"),               # only the critic counts
    ("review", {"loop": {**_SELECT_LOOP, "max_iterations": 5}}, "review", "fix"),
    ("review", {"loop": {**_SELECT_LOOP, "critic": "validator"}}, None, "fix"),
    ("review", {"loop": {**_SELECT_LOOP, "generator": "my-dev"}}, "review", None),
    ("review", {"loop_ref": "own"}, "review", None),
    ("review", {"select": None}, None, "fix"),
])
def test_override_drops_inherited_selection_only_for_another_role(
        stage, override, select, rework):
    result = apply_overrides(_SELECT_BASE, {"overrides": {"p": {"stages": {stage: override}}}},
                             reflection_pairs=_SELECT_PAIRS)
    merged = next(s for s in result["p"]["stages"] if s["id"] == stage)
    assert (merged.get("select"), merged.get("rework_from")) == (select, rework)


@pytest.mark.parametrize("change,text", [
    ({"mode": "fanout"}, "select"), ({"select": "nope"}, "nope"), ({"rework_from": "gone"}, "gone"),
])
def test_invalid_selection_fields_are_findings(change, text):
    stage = {"id": "s", "agent": "developer", "task": "t", "mode": "loop",
             "loop": _SELECT_LOOP, "select": "review", **change}
    found = check_pipeline_config(
        {"p": {"stages": [stage]}}, {}, known_roles={"developer", "code-reviewer"},
        reflection_pairs=[], selections={"review"})
    assert any(text in finding for finding in found)


_ONLY_FIX = [{"id": "fix", "agent": "developer", "task": "t", "mode": "sequential"}]


@pytest.mark.parametrize("section", [
    {"overrides": {"bugfix": {"stages": {"review": {"select": None}}}}},                     # row 22
    {"overrides": {"bugfix": {"stages": {"review": {"loop": {**_SELECT_LOOP, "critic": "validator"}}}}}},
    {"overrides": {"bugfix": {"stages": _ONLY_FIX}}},
    {"custom-pipelines": {"bugfix": {"stages": _ONLY_FIX}}},
])
def test_lost_security_review_is_reported(section):
    from scripts.lib.pipelines import load_quality_pipelines
    from scripts.lib.routing_manifest import framework_routing_model

    base = load_quality_pipelines(str(REPO_ROOT))
    model = framework_routing_model(REPO_ROOT)
    lost = lost_security_selections(base, apply_overrides(base, section), model)
    assert len(lost) == 1 and "bugfix" in lost[0]
    assert lost[0].startswith("routing.security-rule-disabled:")
    assert lost_security_selections(base, base, model) == []


def test_selection_merge_without_pairs_or_unknown_loop_ref_does_not_crash():
    stage = {"id": "ref", "agent": "code-reviewer", "task": "t", "mode": "loop",
             "loop_ref": "missing", "select": "review", "rework_from": "fix"}
    base = {"p": {"stages": [{"id": "fix", "agent": "developer", "task": "t"}, stage]}}
    for pairs in ((), []):
        result = apply_overrides(base, {"overrides": {"p": {"stages": {
            "ref": {"agent": "other"}}}}}, reflection_pairs=pairs)
        merged = result["p"]["stages"][1]
        assert merged["id"] == "ref"
        assert merged.get("rework_from") == "fix"
    assert apply_overrides(base, {}) == base


def test_select_does_not_change_stage_roles():                              # AC-35
    from types import SimpleNamespace

    from scripts.lib.pipelines import _stage_roles, filter_pipelines_by_active_set

    stage = {"id": "review", "agent": "code-reviewer", "task": "t", "mode": "loop",
             "loop": _SELECT_LOOP}
    with_select = {**stage, "select": "review", "rework_from": "fix"}
    assert _stage_roles(with_select, []) == _stage_roles(stage, []) == {
        "developer", "code-reviewer"}
    base = {"p": {"stages": [
        {"id": "fix", "agent": "developer", "task": "t", "mode": "sequential"}, with_select]}}
    kept, drops = filter_pipelines_by_active_set(
        base, SimpleNamespace(roles=frozenset({"developer", "code-reviewer"})), {},
        reflection_pairs=[])
    assert drops == [] and set(kept) == {"p"}


def test_generate_pipeline_block_marks_selection_and_rework():
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {"stages": [{
        "id": "review", "agent": "code-reviewer", "task": "t", "mode": "loop",
        "select": "review", "rework_from": "fix", "loop": _SELECT_LOOP}]}
    block = _generate_pipeline_block(pipeline, "Opencode")
    assert "Auswahl: `review`" in block
    assert "Nachbesserung: Rolle aus `fix`" in block


def test_shipped_pipelines_carry_review_selections():                       # IC-13 table
    from scripts.lib.pipelines import load_quality_pipelines

    shipped = load_quality_pipelines(str(REPO_ROOT))

    def stage(name, stage_id):
        return next(s for s in shipped[name]["stages"] if s.get("id") == stage_id)

    assert (stage("bugfix", "review").get("select"),
            stage("bugfix", "review").get("rework_from")) == ("review", "fix")
    assert (stage("refactor", "review").get("select"),
            stage("refactor", "review").get("rework_from")) == ("review", "implement")
    assert stage("refactor", "review")["agent"] == "developer"
    assert stage("concept-driven-dev", "review-req").get("rework_from") == "implement"
    assert "select" not in stage("concept-driven-dev", "review-req")
    assert (stage("concept-driven-dev", "review-quality").get("select"),
            stage("concept-driven-dev", "review-quality").get("rework_from")) == (
                "review", "implement")
    assert all("select" not in s for s in shipped["quick-fix"]["stages"])
    assert "Review" not in shipped["feature-lifecycle"]["description"]


# --- Output of the selection file (intent routing stage 6a, IC-10/IC-13) ---

@pytest.fixture(scope="module")
def rendered_orchestrators(tmp_path_factory):
    from scripts.lib.pipelines import resolve_pipeline_details_dir
    from scripts.lib.providers import load_provider_capabilities, load_providers_config
    from tests.conftest import ALL_PROVIDERS
    from tests.test_ac01_render_identity import _make_project

    root = tmp_path_factory.mktemp("selection-orchestrators")
    provider_config = load_providers_config(REPO_ROOT, {})
    capabilities = load_provider_capabilities(REPO_ROOT)
    rendered = {}
    for provider in ALL_PROVIDERS:
        project = _make_project(root, provider)
        caps = capabilities.get(provider) or {}
        pc = provider_config.get(provider) or {}
        agents_dir = caps.get("agents_dir") or pc.get("agents_dir") or ".claude/agents"
        ext = caps.get("agent_ext") or pc.get("agent_ext") or ".md"
        text = (project / agents_dir / f"orchestrator{ext}").read_text(encoding="utf-8")
        details = resolve_pipeline_details_dir(pc, provider)
        selection_path = project / details / "_selections.md"
        selections = (selection_path.read_text(encoding="utf-8")
                      if selection_path.is_file() else None)
        reviewer_path = project / agents_dir / f"code-reviewer{ext}"
        reviewer = (reviewer_path.read_text(encoding="utf-8")
                    if reviewer_path.is_file() else None)
        rendered[provider] = (text, selections, reviewer)
    return rendered


def test_orchestrator_names_the_selection_file_once_or_never(rendered_orchestrators):
    for provider, (text, selections, _reviewer) in rendered_orchestrators.items():
        assert text.count("_selections.md") == (1 if selections is not None else 0), provider


def test_rendered_selection_file_resolves_reviews_dir(rendered_orchestrators):
    checked = 0
    for provider, (_text, selections, _reviewer) in rendered_orchestrators.items():
        if selections is None:
            continue
        checked += 1
        assert "{{" not in selections, provider
        assert "`docs/reviews/`" in selections, provider
    assert checked > 0


def test_code_reviewer_contract():
    text = (REPO_ROOT / "agents/1-generic/code-reviewer.md").read_text(encoding="utf-8")
    assert "MISSING_SPECIALISTS" in text and "{{SELECTIONS_PATH}}" in text
    assert "{{AGENT_META_REL_PATH}}scripts/select_specialists.py" in text
    assert "Domain specialists (after this pass" not in text
    assert "after `code-reviewer` pass" not in text


def test_code_reviewer_renders_embedded_agent_meta_path(rendered_orchestrators):
    # The matrix project lives outside the framework checkout, so
    # AGENT_META_REL_PATH resolves to ".agent-meta/" (embedded submodule layout).
    rendered = [reviewer for _text, _selections, reviewer in rendered_orchestrators.values()
                if reviewer is not None and "select_specialists.py" in reviewer]
    assert rendered, "expected a provider with SUBAGENT_SHELL_ENABLED=true"
    for reviewer in rendered:
        assert "{{" not in reviewer
        assert ".agent-meta/scripts/select_specialists.py --base" in reviewer
        assert "`scripts/select_specialists.py --base" not in reviewer


def test_inactive_security_role_warns_when_review_is_used(tmp_path):
    from scripts.lib.config import build_variables, load_config

    config = load_config(REPO_ROOT / ".meta-config" / "project.yaml")
    _variables, warnings = build_variables(config, REPO_ROOT, REPO_ROOT)
    assert any(
        warning.startswith("routing.security-role-inactive:")
        and "security-auditor" in warning
        for warning in warnings
    ), warnings

    probe = load_config(REPO_ROOT / ".meta-config" / "project.yaml")
    roles = list(probe.get("roles") or [])
    if "security-auditor" not in roles:
        roles.append("security-auditor")
    probe["roles"] = roles
    _probe_vars, probe_warnings = build_variables(probe, REPO_ROOT, tmp_path)
    assert not any(
        warning.startswith("routing.security-role-inactive:")
        for warning in probe_warnings
    ), probe_warnings


def test_safe_load_reflection_pairs_uses_project_config_overrides():
    from scripts.lib.pipelines import _safe_load_reflection_pairs

    pairs = _safe_load_reflection_pairs(
        REPO_ROOT,
        config={"reflection-pairs": {"overrides": {"dev-review-loop": {
            "max_iterations": 9}}}},
    )
    pair = next(pair for pair in pairs if pair.get("id") == "dev-review-loop")
    assert pair["max_iterations"] == 9


def test_sync_pipeline_detail_files_writes_selection_file_without_active_pipeline(tmp_path):
    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import sync_pipeline_detail_files

    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "pipeline-details"
    log = SyncLog()
    text = "# Spezialisten-Auswahlen\n"
    sync_pipeline_detail_files(
        {}, "Opencode", target_dir, project_root, {}, log, dry_run=False,
        extra_files={"_selections.md": text},
    )
    assert (target_dir / "_selections.md").read_text(encoding="utf-8") == text
    index_path = target_dir / ".agent-meta-managed"
    assert set(index_path.read_text(encoding="utf-8").split()) == {"_selections.md"}


def test_selection_file_over_budget_warns(tmp_path):                       # AC-36
    from dataclasses import replace

    from scripts.lib.log import SyncLog
    from scripts.lib.pipelines import sync_pipeline_detail_files
    from scripts.lib.routing_manifest import framework_routing_model
    from scripts.lib.routing_selection import render_selections

    base = framework_routing_model(REPO_ROOT)
    rules = [
        {"id": f"r{index}", "source": "project",
         "paths": [f"**/*{'x' * 40}{index}.py"], "roles": ["ui-reviewer"]}
        for index in range(20)
    ]
    selections = {f"sel{group}": {"pick": "all", "rules": rules} for group in range(6)}
    text = render_selections(replace(base, selections=selections), {})
    assert len(text.encode("utf-8")) > 6000

    project_root = tmp_path / "project"
    target_dir = project_root / ".claude" / "pipeline-details"
    log = SyncLog()
    sync_pipeline_detail_files(
        {}, "Opencode", target_dir, project_root, {}, log, dry_run=False,
        extra_files={"_selections.md": text},
    )
    assert any("routing.budget" in warning for warning in log.warnings), log.warnings


# --- Implementation selection in pipelines (intent routing stage 6b, Task 5) ---

def _stages(name, section=None):
    from scripts.lib.pipelines import load_quality_pipelines

    pipelines = apply_overrides(load_quality_pipelines(str(REPO_ROOT)), section or {})
    return {stage["id"]: stage for stage in pipelines[name]["stages"]}


def test_shipped_implementation_stages_use_the_selection():
    for name, stage in (("bugfix", "fix"), ("refactor", "implement"),
                        ("concept-driven-dev", "implement"), ("feature-lifecycle", "implement")):
        assert _stages(name)[stage]["select"] == "implement", name
    assert all("select" not in stage for stage in _stages("quick-fix").values())
    assert "allowed_agents" not in _stages("feature-lifecycle")["implement"]["plan-driven"]
    assert "betroffene Dateien" in _stages("bugfix")["root-cause"]["task"]


def test_rework_returns_to_the_implementing_stage():                                         # row 12
    for name, stage in (("bugfix", "fix"), ("refactor", "implement")):
        assert _stages(name)["review"]["rework_from"] == stage


def test_fixed_project_role_keeps_its_stage():                                               # row 14
    section = {"overrides": {"bugfix": {"stages": {"fix": {"agent": "my-developer"}}}}}
    fix = _stages("bugfix", section)["fix"]
    assert fix["agent"] == "my-developer" and "select" not in fix


def test_tier_prose_is_gone_from_pipelines():
    from scripts.lib.pipelines import load_quality_pipelines

    text = yaml.safe_dump(load_quality_pipelines(str(REPO_ROOT))["concept-driven-dev"],
                          allow_unicode=True)
    assert not [role for role in ("junior-developer", "senior-developer", "principal-developer")
                if role in text]


ACTIVE = ("orchestrator", "developer", "documenter", "git")


@pytest.mark.parametrize("plan_driven,agent,accepted", [
    ({}, "documenter", True), ({}, "git", True), ({}, "orchestrator", False), ({}, "nobody", False),
    ({"allowed_agents": ["developer"]}, "developer", True),
    ({"allowed_agents": ["developer"]}, "documenter", False),
    ({"allowed_agents": ["developer"]}, "git", False),
])
def test_plan_roles_are_checked_against_active_roles(tmp_path, plan_driven, agent, accepted):
    from scripts.lib.pipelines import plan_agents, validate_plan_ref

    plan = tmp_path / "plan-x.md"
    plan.write_text("---\npipeline_stages:\n  implement: 1\n---\n"
                    f"| # | Step | Agent |\n|---|---|---|\n| 1 | Do it | {agent} |\n", encoding="utf-8")
    stage = {"id": "implement", "select": "implement", "plan-driven": plan_driven}
    errors = validate_plan_ref(str(plan), "p", "implement", "developer", plan_agents(stage, ACTIVE))
    assert (errors == []) is accepted


@pytest.mark.parametrize("plan_driven,expected", [
    ({"fallback_agent": "developer"}, "andere aktive Rollen wie geplant"),
    ({"fallback_agent": "developer", "allowed_agents": ["developer"]}, "∈ {developer}"),
])
def test_plan_stage_text_names_the_rule(plan_driven, expected):
    from scripts.lib.pipelines import _generate_pipeline_block

    pipeline = {"enabled": True, "description": "d", "stages": [
        {"id": "implement", "agent": "developer", "task": "t", "mode": "plan-driven",
         "select": "implement", "plan-driven": plan_driven}]}
    text = _generate_pipeline_block(pipeline, "Claude", {"p": pipeline})
    assert expected in text and "Keine allowed_agents-Restriktion" not in text
