"""#1476: ``PENDING_TASKS_FILE`` is a consumer-less (producer-only) variable.

The variable is assigned by three producer files (``context.py``, the
agent-sync bundle in ``agent_sync.py`` and the rule vars in ``rules.py``) and
rendered by **no** template since #1427 neutralised the shared
``lifecycle-tasks`` rule. It is therefore *legitimately*
consumer-less, not an "unproven capability" -- but that must stay boxed in:

* The registry says so explicitly (consumer-only classification).
* ``--validate`` enforces it in **both** directions (shrink-only ratchet, same
  style as ``_UNREGISTERED_BUILDER_RATCHET`` / ``_UNKNOWN_TEMPLATE_RATCHET``):
  - a template that starts consuming it is an ERROR (it would re-introduce a
    provider-scoped path into a shared artifact -- exactly what #1427 removed);
  - a consumer-only entry that loses all its producers is an ERROR too.

The generated provider trees are checked as well: a consumer that only appears
after rendering (e.g. a preset-driven skill body) must not slip through either.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from lib.consistency import placeholders as ph  # noqa: E402
from lib.consistency.report import Finding, Severity  # noqa: E402

TOKEN = "{{PENDING_TASKS_FILE}}"
CHECK = "placeholders.consumer-only"


def test_pending_tasks_file_is_classified_consumer_only():
    assert "PENDING_TASKS_FILE" in ph._CONSUMER_ONLY_VARS


def test_consumer_only_var_stays_a_producer_registered_builtin():
    """Consumer-less is not "unregistered": producers still assign it."""
    assert "PENDING_TASKS_FILE" in ph._BUILTIN_VARS


def test_current_tree_has_no_consumer_for_the_variable():
    """The regression net: no shipped template may render it again (#1427)."""
    assert ph.check_consumer_only_vars(_ROOT) == []


def test_a_template_consuming_the_variable_is_an_error(tmp_path):
    (tmp_path / "rules" / "1-generic").mkdir(parents=True)
    (tmp_path / "rules" / "1-generic" / "lifecycle-tasks.md").write_text(
        "Beim Start prüfen: existiert `" + TOKEN + "`?\n", encoding="utf-8")

    findings = ph.check_consumer_only_vars(tmp_path)

    hits = [f for f in findings if "PENDING_TASKS_FILE" in f.message]
    assert len(hits) == 1, findings
    assert hits[0].severity is Severity.ERROR
    assert hits[0].check == CHECK
    assert hits[0].file == "rules/1-generic/lifecycle-tasks.md"


def test_a_provider_artifact_consuming_the_variable_is_an_error(tmp_path):
    """A rendered artifact consuming it is just as wrong (a provider path leaks)."""
    (tmp_path / ".claude" / "skills" / "lifecycle-tasks").mkdir(parents=True)
    (tmp_path / ".claude" / "skills" / "lifecycle-tasks" / "SKILL.md").write_text(
        "Pending: `" + TOKEN + "`\n", encoding="utf-8")

    findings = ph.check_consumer_only_vars(tmp_path)

    assert [f.severity for f in findings if "PENDING_TASKS_FILE" in f.message] == [
        Severity.ERROR]


def test_a_consumer_in_a_code_span_is_still_a_consumer(tmp_path):
    """Substitution is textual: backticks do not protect a token (#1476).

    This is exactly the shape #1427 removed from the shared rule --
    ``Beim Start prüfen: existiert `{{PENDING_TASKS_FILE}}`?`` -- so treating a
    code-span occurrence as inert would reopen the bug.
    """
    (tmp_path / "rules" / "1-generic").mkdir(parents=True)
    (tmp_path / "rules" / "1-generic" / "x.md").write_text(
        "Use `" + TOKEN + "` in a provider-scoped rule only.\n", encoding="utf-8")

    assert [f.severity for f in ph.check_consumer_only_vars(tmp_path)] == [
        Severity.ERROR]


def test_an_escaped_example_is_not_a_consumer(tmp_path):
    """``{{%VAR%}}`` is the framework's escape and never substitutes."""
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "_reference-agent.md").write_text(
        "Example: `{{%PENDING_TASKS_FILE%}}`\n", encoding="utf-8")

    assert ph.check_consumer_only_vars(tmp_path) == []


def test_a_consumer_only_var_without_producers_is_an_error(tmp_path, monkeypatch):
    """The producer side is only decidable where the producer could live."""
    monkeypatch.setitem(ph._CONSUMER_ONLY_VARS, "ORPHANED_VAR",
                        frozenset({"scripts/lib/nowhere.py"}))
    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "scripts" / "lib").mkdir(parents=True)

    findings = ph.check_consumer_only_vars(tmp_path)

    hits = [f for f in findings if "ORPHANED_VAR" in f.message]
    assert len(hits) == 1, findings
    assert hits[0].severity is Severity.ERROR
    assert "producer" in hits[0].message.lower()


def test_a_consumer_under_a_non_default_provider_root_is_an_error(tmp_path):
    """The guard covers every registered provider root, not six of nine (#1476).

    ``.mammouth`` is a registry provider whose root the static tuple missed, so
    a skill body rendered there could consume the variable unnoticed.
    """
    (tmp_path / ".mammouth" / "skills" / "lifecycle-tasks").mkdir(parents=True)
    (tmp_path / ".mammouth" / "skills" / "lifecycle-tasks" / "SKILL.md").write_text(
        "Pending: `" + TOKEN + "`\n", encoding="utf-8")

    findings = ph.check_consumer_only_vars(tmp_path)

    assert [(f.severity, f.file) for f in findings if "PENDING_TASKS_FILE" in f.message] == [
        (Severity.ERROR,
         ".mammouth/skills/lifecycle-tasks/SKILL.md")]


def test_provider_roots_are_registry_derived():
    """Every registry provider contributes its roots -- nothing is hardcoded."""
    import yaml

    data = yaml.safe_load(
        (_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    roots = set(ph._provider_roots(_ROOT))
    missing = []
    for name, cfg in (data.get("providers") or {}).items():
        for value in (cfg or {}).get("provider_root_dirs") or ():
            first = value.strip("/").split("/")[0]
            if first.startswith(".") and first not in roots:
                missing.append((name, first))
    assert missing == []
    assert {".mammouth", ".codex", ".zcode", ".kimi-code"} <= roots


def test_consumer_only_entries_carry_their_producers():
    """The registry records where each producer assigns the variable."""
    for var, producers in ph._CONSUMER_ONLY_VARS.items():
        assert producers, var
        for rel in producers:
            path = _ROOT / rel
            assert path.is_file(), (var, rel)
            assert var in path.read_text(encoding="utf-8"), (var, rel)


def test_validate_runs_the_guard(tmp_path, monkeypatch):
    """The guard is wired into ``--validate``'s source-consistency suite."""
    runner = _load_runner()
    findings = runner.run_checks(_ROOT)
    assert [f for f in findings if f.check == CHECK] == []

    sentinel = Finding(Severity.INFO, "test.consumer-only.sentinel", "x", "called")
    seen: list[Path] = []

    def fake_guard(agent_meta_root: Path) -> list[Finding]:
        seen.append(agent_meta_root)
        return [sentinel]

    monkeypatch.setattr(runner, "check_consumer_only_vars", fake_guard)
    findings = runner.run_checks(tmp_path)
    assert len(seen) == 1
    assert sentinel in findings


def _load_runner():
    import importlib.util

    path = _ROOT / "scripts" / "consistency-check.py"
    spec = importlib.util.spec_from_file_location("_cc_consumer_only", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
