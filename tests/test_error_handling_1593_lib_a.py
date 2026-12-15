"""Red-first regression tests for the #1593 error-handling cluster (WP-B).

One test per finding for the smaller ``scripts/lib`` modules:
checkpoint_record, conventions, artifact_validate, ask_user,
auto_github_release, artifact_locations, context_profile_gate,
context_templates.builder, delegation_table, extensions.

Every test fails on the pre-fix code (uncaught exception, silent fallback or
non-atomic write) and passes afterwards; the legitimate-path assertions pin
that the fix did not narrow accepted behavior.

Run: python -m pytest tests/test_error_handling_1593_lib_a.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import delegation_table, extensions
from lib.artifact_locations import _PRESET_RELATIVE_PATH, load_presets
from lib.artifact_validate import validate_frontmatter
from lib.ask_user import classify_native_result
from lib.auto_github_release import decide
from lib.checkpoint import CheckpointStore
from lib.checkpoint_record import record_checkpoint
from lib.context_profile_gate import _as_candidate
from lib.context_templates.builder import TemplateBuilder
from lib.conventions import (
    _render_release_changelog,
    _render_release_cutoff,
)
from lib.log import SyncLog

# --- 1. checkpoint_record: ``log`` may be None -------------------------------


def test_checkpoint_record_without_log_still_writes(tmp_path):
    code = record_checkpoint(
        tmp_path,
        {},
        None,
        session_id="S",
        task_id="task-1",
        agent="developer",
        status="completed",
    )

    assert code == 0
    assert CheckpointStore(project_root=tmp_path).load_session("S") is not None


def test_checkpoint_record_without_log_on_store_error(tmp_path, monkeypatch):
    from lib import checkpoint_record

    class _BoomStore:
        @staticmethod
        def from_config(*_args, **_kwargs):
            return _BoomStore()

        def save_checkpoint(self, _session_id, _checkpoint):
            raise OSError("disk full")

    monkeypatch.setattr(checkpoint_record, "CheckpointStore", _BoomStore)

    code = checkpoint_record.record_checkpoint(
        tmp_path,
        {},
        None,
        session_id="S",
        task_id="task-1",
        agent="developer",
        status="completed",
    )

    assert code == 1


# --- 2. conventions: ``changelog`` non-mapping must not crash renderers -----


@pytest.mark.parametrize("value", [None, "angular"])
def test_release_changelog_renderer_normalizes_non_mapping(value):
    rendered = _render_release_changelog({"changelog": value})

    assert isinstance(rendered, str)
    assert rendered.startswith("```markdown")


def test_release_cutoff_renderer_normalizes_null_changelog():
    rendered = _render_release_cutoff({"changelog": None})

    assert "merged:>YYYY-MM-DDTHH:MM:SSZ" in rendered


# --- 3. artifact_validate: mixed frontmatter key types -----------------------


def test_validate_frontmatter_mixed_key_types_reports_instead_of_crashing():
    text = "---\nname: x\n1: y\nzzz: q\n---\nbody\n"

    findings = validate_frontmatter(
        text,
        allowed_fields={"name"},
        required_fields={"name"},
        reject_fields=set(),
        path="p.md",
    )

    messages = [finding.message for finding in findings]
    assert any("'1'" in message for message in messages)
    assert any("'zzz'" in message for message in messages)


# --- 4. ask_user: ``answers`` without an iterable guard ----------------------


def test_classify_native_result_non_iterable_answers_is_empty():
    assert classify_native_result({"answers": 5}) == "empty"


def test_classify_native_result_mapping_answers_uses_values_not_keys():
    # Iterating the mapping would treat the key "q" as a non-empty answer.
    assert classify_native_result({"answers": {"q": ""}}) == "empty"
    assert classify_native_result({"answers": {"q": "Staging"}}) == "ok"


# --- 5. auto_github_release: non-mapping ``github_release``/``versioning`` --


def test_decide_tolerates_non_mapping_github_release():
    assert decide("git push origin v1.2.3", {"github_release": "yes"}) is None
    assert decide("git push origin v1.2.3", {"github_release": ["x"]}) is None


def test_decide_tolerates_non_mapping_versioning():
    spec = {"github_release": {"enabled": True}, "versioning": "v{version}"}

    assert decide("git push origin v1.2.3", spec) is None


# --- 6. artifact_locations: broken presets.yaml must be reported ------------


def test_load_presets_warns_on_broken_preset_file(tmp_path, capsys):
    preset = tmp_path / _PRESET_RELATIVE_PATH
    preset.parent.mkdir(parents=True)
    preset.write_text("presets: [unclosed\n", encoding="utf-8")

    assert load_presets(tmp_path) == {}
    err = capsys.readouterr().err
    assert "artifact-locations" in err
    assert "presets" in err


# --- 7. context_profile_gate: non-numeric metric values ----------------------


def test_as_candidate_non_numeric_metric_values_do_not_crash():
    doc = {"model_classes": {"m": {"top1_accuracy": ["n/a", "n/a"]}}}

    candidate = _as_candidate(doc)

    assert candidate["model_classes"]["m"]["top1_accuracy"] == ["n/a", "n/a"]


def test_as_candidate_still_collapses_numeric_runs():
    doc = {"model_classes": {"m": {"top1_accuracy": [90.0, 80.0]}}}

    candidate = _as_candidate(doc)

    assert candidate["model_classes"]["m"]["top1_accuracy"] == 85.0


# --- 8. builder: partial recursion without cycle detection -------------------


def test_resolve_partials_self_cycle_raises_value_error(tmp_path):
    partials = tmp_path / "partials"
    partials.mkdir()
    (partials / "loop.md").write_text("x {{> loop}} y", encoding="utf-8")

    builder = TemplateBuilder(tmp_path)

    with pytest.raises(ValueError, match="cyclic partial inclusion"):
        builder.resolve_partials("{{> loop}}")


def test_resolve_partials_repeated_non_nested_inclusion_is_not_a_cycle(tmp_path):
    partials = tmp_path / "partials"
    partials.mkdir()
    (partials / "a.md").write_text("A", encoding="utf-8")

    assert TemplateBuilder(tmp_path).resolve_partials("{{> a}} {{> a}}") == "A A"


# --- 9. delegation_table: active role without role-defaults entry -----------


def test_active_role_without_role_defaults_entry_is_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(
        delegation_table, "load_roles_config", lambda _root: {"roles": {}}
    )
    monkeypatch.setattr(
        delegation_table, "resolve_active_roles", lambda *_a, **_k: ["ghost-role"]
    )
    sink: list[str] = []

    rows = delegation_table.get_active_agents_data(tmp_path, {}, {}, warn_sink=sink)

    assert rows == []
    assert any("ghost-role" in message for message in sink)


# --- 10. extensions: unreadable extension file must not break the run ------


def test_update_extensions_skips_unreadable_file(tmp_path):
    ext_dir = tmp_path / extensions.CLAUDE_EXT_DIR
    ext_dir.mkdir(parents=True)
    bad = ext_dir / "tp-developer-ext.md"
    bad.write_bytes(b"\xff\xfe\x00broken")
    log = SyncLog()

    drifted = extensions.update_extensions(
        tmp_path, {}, log, dry_run=False, agent_meta_root=_REPO_ROOT
    )

    assert "tp-developer-ext.md" in drifted
    assert any("tp-developer-ext.md" in warning for warning in log.warnings)


# --- 11. extensions: user section written atomically --------------------------


def test_update_extensions_writes_through_write_atomic(tmp_path, monkeypatch):
    variables = {
        "PROJECT_NAME": "demo",
        "PLATFORM": "Linux",
        "RUNTIME": "Python 3",
        "BUILD_COMMAND": "make build",
        "TEST_COMMAND": "make test",
    }
    extensions.create_extension(
        project_root=tmp_path,
        config={"project": {"prefix": "tp"}},
        variables=variables,
        role="developer",
        log=SyncLog(),
        dry_run=False,
        agent_meta_root=_REPO_ROOT,
    )
    calls: list[Path] = []
    real_write_atomic = extensions.write_atomic

    def spy(path, content, *args, **kwargs):
        calls.append(Path(path))
        return real_write_atomic(path, content, *args, **kwargs)

    monkeypatch.setattr(extensions, "write_atomic", spy)

    extensions.update_extensions(
        tmp_path,
        {**variables, "PROJECT_NAME": "renamed"},
        SyncLog(),
        dry_run=False,
        agent_meta_root=_REPO_ROOT,
    )

    assert calls and calls[0].name == "tp-developer-ext.md"
    assert "renamed" in calls[0].read_text(encoding="utf-8")
