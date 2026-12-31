"""E-23 / PR 4.1: lazy routing detail file (E6, AC-R4).

The compact always-on block carries intent flags only; the full fields
(intents, all examples, priority, size_class, contracts) live in a single
on-demand ``routing-details.md`` referenced by exactly one pointer line.
"""
from __future__ import annotations

import subprocess

import yaml

from scripts.lib.intent_routing import render_routing_detail, routing_detail_pointer
from tests.active_set_render import _prepare, default_config


def _synced_check(project):
    """Sync a default project; return its ``--check`` runner."""
    argv = _prepare(project, default_config(), None)

    def run(*extra):
        return subprocess.run(
            [*argv, *extra], cwd=project, capture_output=True, text=True, timeout=900)

    for extra in ((), ("--check",)):
        result = run(*extra)
        assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    return lambda: run("--check")


def test_stale_routing_details_fails_check(tmp_path):
    run_check = _synced_check(tmp_path)
    detail = tmp_path / ".claude" / "routing-details.md"
    detail.write_text(detail.read_text(encoding="utf-8") + "stale\n", encoding="utf-8")
    result = run_check()
    assert result.returncode == 1
    assert "out of sync" in result.stderr
    assert detail.read_text(encoding="utf-8").endswith("stale\n")


def test_size_class_only_change_fails_check(tmp_path):
    """No model_range: the detail file is the only artefact carrying size_class."""
    run_check = _synced_check(tmp_path)
    path = tmp_path / ".meta-config" / "project.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))   # sync auto-filled it
    config["routing-overrides"] = {"roles": {"tester": {"size_class": "XL"}}}
    path.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True), encoding="utf-8")
    result = run_check()
    assert result.returncode == 1
    assert "1 file(s) out of sync" in result.stderr


def test_detail_doc_contains_all_deferred_fields():
    rules = [{
        "agent": "developer",
        "intents": ["implement", "fix"],
        "size_class": "M",
        "priority": 2,
        "keywords": ["Bugfix", "Refactoring"],
        "examples": ["Implementiere Feature X.", "Fixe Bug in cache.py."],
        "output_contract": "dev-result-v1",
        "input_contracts": ["task-spec-v1"],
    }]
    doc = render_routing_detail(rules)
    assert "## developer" in doc
    assert "implement, fix" in doc
    assert "| M |" in doc
    assert "p2" in doc
    assert "Implementiere Feature X." in doc
    assert "Fixe Bug in cache.py." in doc
    assert "dev-result-v1" in doc
    assert "task-spec-v1" in doc


def test_detail_pointer_is_single_provider_agnostic_line():
    # The path is derived from the provider's agents_dir (data), never a
    # hardcoded provider name in the template.
    line = routing_detail_pointer("generic/agents")
    assert line.count("\n") == 0
    assert "generic/routing-details.md" in line
    assert "Read" in line
    assert ".claude" not in line
