"""Issue #1593 (error-handling cluster), work package 1593-WP-C.

One regression test per finding in ``scripts/lib/`` (the 14 findings listed
in the work package): each test fails with the unguarded behavior and passes
once the minimal guard is in place. Legitimate paths stay untouched and are
pinned where a guard could over-reach.

Run: python -m pytest tests/test_error_handling_1593_lib_b.py -q
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.dod import load_dod_presets  # noqa: E402
from lib.frontmatter import collect_sources  # noqa: E402
from lib.hook_state import resolve_hook_enabled  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.platform import (  # noqa: E402
    _resolve_platform_defaults_cached,
    resolve_platform_defaults,
)
from lib.progress import plan_progress  # noqa: E402
from lib.recovery import build_resume_context  # noqa: E402
from lib.reflection import inject_loop_config, validate_reflection_pairs  # noqa: E402
from lib.registry_query import (  # noqa: E402
    _activation_from_config,
    resolve_active_mcp_servers,
)
from lib.release_scaffold import TARGET, scaffold_release_process  # noqa: E402
from lib.rules import (  # noqa: E402
    _validate_project_rule_file,
    resolve_rules,
)
from lib.runtime_gate import _read_managed_index  # noqa: E402


# ---------------------------------------------------------------------------
# 1. dod.py -- presets/entries assumed to be mappings
# ---------------------------------------------------------------------------

def _write_dod_presets(root: Path, text: str) -> None:
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "dod-presets.yaml").write_text(text, encoding="utf-8")


def test_load_dod_presets_tolerates_non_mapping_presets(tmp_path):
    _write_dod_presets(tmp_path, "presets:\n  - not-a-mapping\n")
    assert load_dod_presets(tmp_path) == {}


def test_load_dod_presets_skips_non_mapping_entries(tmp_path):
    _write_dod_presets(
        tmp_path,
        "presets:\n"
        "  broken: not-a-mapping\n"
        "  _comment: {ignored: true}\n"
        "  rapid-prototyping:\n"
        "    req-traceability: false\n",
    )
    assert load_dod_presets(tmp_path) == {"rapid-prototyping": {"req-traceability": False}}


# ---------------------------------------------------------------------------
# 2. frontmatter.py -- unguarded read in the deprecation filter
# ---------------------------------------------------------------------------

def test_collect_sources_survives_unreadable_template(tmp_path):
    generic = tmp_path / "agents" / "1-generic"
    generic.mkdir(parents=True)
    (generic / "good.md").write_text("---\nname: good\n---\n# Good\n", encoding="utf-8")
    (generic / "bad.md").write_bytes(b"---\nname: bad\n---\n\xff\xfe")
    (generic / "gone.md").write_text(
        "---\nname: gone\ndeprecated: true\n---\n", encoding="utf-8",
    )

    overrides, _ = collect_sources(tmp_path, [], log=SyncLog())

    assert "good" in overrides
    # The deprecation filter keeps working for readable templates.
    assert "gone" not in overrides


# ---------------------------------------------------------------------------
# 3. hook_state.py -- AttributeError on a non-dict hook entry
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("entry", ["enabled", ["enabled"], 1, None])
def test_resolve_hook_enabled_non_mapping_entry_is_invalid(entry):
    assert resolve_hook_enabled({"guard": entry}, "guard", True) == (False, True)


def test_resolve_hook_enabled_missing_entry_uses_default():
    assert resolve_hook_enabled({}, "guard", True) == (True, False)


# ---------------------------------------------------------------------------
# 4. platform.py -- cached dict handed out (cache poisoning)
# ---------------------------------------------------------------------------

def test_resolve_platform_defaults_returns_cache_copy(tmp_path):
    _resolve_platform_defaults_cached.cache_clear()
    (tmp_path / "probe.defaults.yaml").write_text(
        "dod-preset: standard\nvariables:\n  FOO: bar\n", encoding="utf-8",
    )

    first = resolve_platform_defaults(["probe"], tmp_path)
    first["dod-preset"] = "mutated"
    first["variables"]["FOO"] = "mutated"

    second = resolve_platform_defaults(["probe"], tmp_path)
    assert second["dod-preset"] == "standard"
    assert second["variables"]["FOO"] == "bar"


# ---------------------------------------------------------------------------
# 5. progress.py -- plan_progress only catches OSError
# ---------------------------------------------------------------------------

def test_plan_progress_invalid_utf8_plan_is_empty(tmp_path):
    path = tmp_path / "plan.md"
    path.write_bytes(b"# Plan\n\n### Task 1: X\n- [x] a\n\xff\xfe")
    assert plan_progress(path) == []


# ---------------------------------------------------------------------------
# 6. recovery.py -- hardcoded True ignores include-legacy
# ---------------------------------------------------------------------------

def _write_legacy_checkpoint(project_root: Path, session_id: str = "sess-legacy") -> None:
    viz = project_root / ".meta-viz"
    viz.mkdir(parents=True, exist_ok=True)
    (viz / "checkpoint-20260101-000000.json").write_text(json.dumps({
        "session_id": session_id,
        "created_at": "2026-01-01T00:00:00+00:00",
        "task_summary": "Overall task",
        "completed_steps": [],
        "pending_steps": [],
        "context": "",
    }), encoding="utf-8")


def test_build_resume_context_includes_legacy_by_default(tmp_path):
    _write_legacy_checkpoint(tmp_path)
    assert build_resume_context(tmp_path, "sess-legacy") is not None


def test_build_resume_context_respects_include_legacy_false(tmp_path):
    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir()
    (config_dir / "project.yaml").write_text(
        "spec-plan-workflow:\n  recovery:\n    include-legacy: false\n",
        encoding="utf-8",
    )
    _write_legacy_checkpoint(tmp_path)

    assert build_resume_context(tmp_path, "sess-legacy") is None


# ---------------------------------------------------------------------------
# 7./8. reflection.py -- malformed pair entries and None values
# ---------------------------------------------------------------------------

def test_validate_reflection_pairs_non_mapping_entry_is_an_error():
    errors = validate_reflection_pairs(
        ["not-a-pair"], {"developer", "code-reviewer"},
    )
    assert len(errors) == 1
    assert "not-a-pair" in errors[0]


def test_validate_reflection_pairs_missing_id_is_an_error():
    errors = validate_reflection_pairs(
        [{"generator": "missing", "critic": "code-reviewer"}],
        {"developer", "code-reviewer"},
    )
    assert len(errors) == 1
    assert "id" in errors[0]


def test_inject_loop_config_normalizes_none_values():
    template = (
        "{{MAX_ITERATIONS}}|{{CRITIC_NAME}}|{{GENERATOR_NAME}}|"
        "{{PAIR_ID}}|{{ON_BLOCKED}}"
    )
    result = inject_loop_config(template, {
        "max_iterations": None,
        "critic": None,
        "generator": None,
        "id": None,
        "on_blocked": None,
    })
    assert result == "3|unknown|unknown|unknown|escalate_to_orchestrator"


# ---------------------------------------------------------------------------
# 9./10. registry_query.py -- legacy mcp-servers type, config=None
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("legacy", [5, {"honcho": {"enabled": False}}, "honcho"])
def test_activation_from_config_rejects_malformed_legacy_servers(legacy):
    assert _activation_from_config({"mcp-servers": legacy}) == {}


def test_activation_from_config_keeps_legacy_list():
    assert _activation_from_config({"mcp-servers": ["honcho"]}) == {
        "honcho": {"enabled": True},
    }


def test_resolve_active_mcp_servers_tolerates_none_config(tmp_path):
    assert resolve_active_mcp_servers(None, tmp_path) == []


# ---------------------------------------------------------------------------
# 11. release_scaffold.py -- non-dict release section
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("release", ["hacs", ["hacs"]])
def test_release_scaffold_non_mapping_release_is_noop(tmp_path, release):
    scaffold_release_process(
        _REPO_ROOT, tmp_path, {"release": release}, {}, SyncLog(), dry_run=False,
    )
    assert not (tmp_path / TARGET).exists()


# ---------------------------------------------------------------------------
# 12. runtime_gate.py -- unguarded managed-index read
# ---------------------------------------------------------------------------

def test_read_managed_index_unreadable_file_is_empty(tmp_path):
    path = tmp_path / ".agent-meta-managed"
    path.write_bytes(b"\xff\xfe\x00not-utf8")
    assert _read_managed_index(path) == set()


def test_read_managed_index_reads_entries(tmp_path):
    path = tmp_path / ".agent-meta-managed"
    path.write_text("a.md\n\n b.md \n", encoding="utf-8")
    assert _read_managed_index(path) == {"a.md", "b.md"}


# ---------------------------------------------------------------------------
# 13./14. rules.py -- non-mapping config["rules"], stat() outside try
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rules", [["lifecycle-tasks"], "lifecycle-tasks", 5])
def test_resolve_rules_ignores_non_mapping_project_overrides(tmp_path, rules):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "rules-presets.yaml").write_text(
        "presets:\n"
        "  default:\n"
        "    lifecycle-tasks:\n"
        "      alwaysApply: false\n",
        encoding="utf-8",
    )

    assert resolve_rules({"rules": rules}, tmp_path) == {
        "lifecycle-tasks": {"alwaysApply": False},
    }


def test_project_rule_file_stat_error_is_a_finding(tmp_path, monkeypatch):
    target = tmp_path / "notes.md"
    target.write_text("# Notes\n", encoding="utf-8")
    real_stat = Path.stat

    def _flaky_stat(self, *args, **kwargs):
        if self == target:
            raise OSError("stat boom")
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", _flaky_stat)

    errors = _validate_project_rule_file(
        "my-rule", "my-rule.source", "notes.md", target,
    )
    assert len(errors) == 1
    assert "unreadable" in errors[0]
