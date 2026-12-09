"""Local config overlay ``.meta-config/project.yaml.local`` (issue #832).

Binding: ``docs/specs/2026-12-09-local-config-overlay-spec.md`` (APPROVED, Rev 3).
Covers the merge semantics (AC-1..3), backwards compatibility (AC-4),
determinism (AC-5), the path/effect gates (AC-6..8, AC-17..19), parse and JSON
handling (AC-9/10), ``--no-local-config`` (AC-11), write-back safety (AC-12),
``--validate`` wiring (AC-15), log redaction (AC-14) and the permissions warning
(AC-24). Gitignore (AC-13), log dedupe, the watcher hook and the optimizer have
their own test files.

Run: python -m pytest tests/test_local_config_overlay.py -q
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from lib import config as cfg  # noqa: E402
from lib.config import (  # noqa: E402
    _enforce_protected_equality,
    _local_overlay_allowed_paths,
    _validate_local_overlay,
    load_config,
    load_effective_config,
    local_overlay_path,
    merge_local_overlay,
)
from lib.deactivation import update_deactivation_config  # noqa: E402
from lib.log import SyncLog  # noqa: E402

_BASE = """\
project:
  name: demo
  prefix: dm
  short: Demo
variables:
  BUILD_COMMAND: make
  PROJECT_NAME: demo
  FLAGS: [a, b]
  X: 1
  Y: 2
"""


def _project(tmp_path: Path, base_text: str = _BASE,
             overlay_text: str | None = None) -> Path:
    cfg_dir = tmp_path / ".meta-config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    config_path = cfg_dir / "project.yaml"
    config_path.write_text(base_text, encoding="utf-8")
    if overlay_text is not None:
        (cfg_dir / "project.yaml.local").write_text(overlay_text, encoding="utf-8")
    return config_path


def _overlay(path: Path) -> Path:
    return Path(str(path) + ".local")


def _notes(log: SyncLog, target: str = "local-config") -> list[str]:
    return [line for line in log.infos if f"[INFO]   {target}" in line]


# --- merge semantics (AC-1..AC-3) -------------------------------------------

def test_overlay_merges_non_blocked_keys(tmp_path):
    path = _project(
        tmp_path,
        base_text="variables:\n  BUILD_COMMAND: make\n  PROJECT_NAME: demo\n",
        overlay_text="variables:\n  BUILD_COMMAND: make -j4\n",
    )
    result = load_effective_config(path)
    assert result["variables"] == {"BUILD_COMMAND": "make -j4",
                                   "PROJECT_NAME": "demo"}


def test_overlay_list_replaces_instead_of_appending(tmp_path):
    path = _project(
        tmp_path,
        base_text="variables:\n  FLAGS: [a, b]\n",
        overlay_text="variables:\n  FLAGS: [c]\n",
    )
    assert load_effective_config(path)["variables"]["FLAGS"] == ["c"]


def test_overlay_null_deletes_key(tmp_path):
    path = _project(
        tmp_path,
        base_text="variables:\n  X: 1\n  Y: 2\n",
        overlay_text="variables:\n  X: null\n",
    )
    variables = load_effective_config(path)["variables"]
    assert "X" not in variables
    assert variables["Y"] == 2


def test_merge_is_pure():
    base = {"variables": {"A": 1}, "block": {"b": [1, 2]}}
    overlay = {"variables": {"A": 2, "C": 3}, "block": {"b": [9]}}
    base_copy = json.loads(json.dumps(base))
    overlay_copy = json.loads(json.dumps(overlay))
    merged = merge_local_overlay(base, overlay)
    assert base == base_copy and overlay == overlay_copy
    assert merged == {"variables": {"A": 2, "C": 3}, "block": {"b": [9]}}


def test_empty_overlay_mapping_is_a_noop():
    base = {"variables": {"A": 1}}
    assert merge_local_overlay(base, {"variables": {}}) == base
    assert merge_local_overlay({"variables": "scalar"}, {"variables": {}}) == {
        "variables": "scalar"}


# --- backwards compatibility + determinism (AC-4, AC-5) ---------------------

@pytest.mark.parametrize("name,extra", [
    ("project.yaml", None),
    ("project.yml", None),
    ("project.json", None),
    ("foo.json", "foo.yaml"),  # missing .json falls back to the YAML sibling
])
def test_no_overlay_is_deep_equal_to_load_config(tmp_path, name, extra):
    target = tmp_path / name
    if name.endswith(".json"):
        target.write_text(json.dumps({"project": {"name": "demo"}}), encoding="utf-8")
    else:
        target.write_text("project:\n  name: demo\nvariables:\n  A: 1\n",
                          encoding="utf-8")
    if extra:
        (tmp_path / extra).write_text("project:\n  name: sibling\n", encoding="utf-8")
    log = SyncLog()
    assert load_effective_config(target, log=log) == load_config(target)
    assert _notes(log) == []


def test_log_keys_are_sorted_regardless_of_file_order(tmp_path):
    first = _project(tmp_path / "a",
                     overlay_text="variables:\n  BUILD_COMMAND: make\nmax-parallel-agents: 3\n")
    second = _project(tmp_path / "b",
                      overlay_text="max-parallel-agents: 3\nvariables:\n  BUILD_COMMAND: make\n")
    log_a, log_b = SyncLog(), SyncLog()
    merged_a = load_effective_config(first, log=log_a)
    merged_b = load_effective_config(second, log=log_b)
    assert merged_a == merged_b
    line_a = _notes(log_a)[0]
    line_b = _notes(log_b)[0]
    assert "(keys: max-parallel-agents, variables)" in line_a
    # Same key list, only the overlay path differs between the two runs.
    assert line_a.replace(str(first), "P") == line_b.replace(str(second), "P")


# --- path gate (AC-6..AC-8, AC-19) ------------------------------------------

def test_disallowed_key_names_the_key_and_the_allowlist(tmp_path, capsys):
    path = _project(tmp_path, overlay_text="orchestrator:\n  mode: strict\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "orchestrator" in err
    assert "Allowed:" in err
    allowed = err.split("Allowed: ", 1)[1]
    assert "variables" in allowed
    assert "orchestrator" not in allowed


def test_runtime_reader_key_is_rejected(tmp_path, capsys):
    path = _project(tmp_path, overlay_text="variables:\n  TEST_COMMAND: 'false'\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "config/runtime-config-readers.yaml" in err
    assert "variables.TEST_COMMAND" in err


def test_non_reader_variable_stays_allowed(tmp_path):
    path = _project(tmp_path, overlay_text="variables:\n  BUILD_COMMAND: make\n")
    assert load_effective_config(path)["variables"]["BUILD_COMMAND"] == "make"


def test_provider_identity_keys_rejected_by_overlay_gate(tmp_path, capsys):
    path = _project(tmp_path, overlay_text="ai-providers: [Opencode]\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "ai-providers" in err
    allowed = err.split("Allowed: ", 1)[1]
    assert "ai-providers" not in allowed


def test_unknown_provider_in_base_still_hard_fails(tmp_path, capsys):
    path = _project(tmp_path, base_text="ai-providers: [Claud]\n", overlay_text=None)
    with pytest.raises(SystemExit) as exc:
        load_config(path)
    assert exc.value.code == 1
    assert "unknown provider" in capsys.readouterr().err


def test_explicit_blocklist_beats_annotation(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cfg, "_local_overlay_allowed_paths",
                        lambda schema_path=None: frozenset({"orchestrator", "hooks"}))
    base = tmp_path / "project.yaml"
    base.write_text("project: {name: demo}\n", encoding="utf-8")
    overlay_path = tmp_path / "project.yaml.local"
    for overlay in ({"orchestrator": {"mode": "strict"}}, {"hooks": {"x": {}}}):
        with pytest.raises(SystemExit) as exc:
            _validate_local_overlay(overlay, base, overlay_path)
        assert exc.value.code == 1


# --- parse errors and JSON handling (AC-9, AC-10) ---------------------------

def test_broken_overlay_yaml_reports_file_and_line(tmp_path, capsys):
    path = _project(tmp_path, overlay_text="a: [\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert _overlay(path).name in err
    assert "line" in err


def test_top_level_null_overlay_value_rejected(tmp_path, capsys):
    path = _project(tmp_path, overlay_text="variables: null\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    assert "variables" in capsys.readouterr().err


def test_non_mapping_overlay_rejected(tmp_path, capsys):
    path = _project(tmp_path, overlay_text="- just\n- a list\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "local config must be a mapping" in err and "list" in err


def test_json_config_ignores_existing_overlay_with_warning(tmp_path, capsys):
    config_path = tmp_path / "foo.json"
    config_path.write_text(json.dumps({"variables": {"A": "base"}}), encoding="utf-8")
    _overlay(config_path).write_text("variables:\n  A: local\n", encoding="utf-8")
    assert local_overlay_path(config_path) is None
    result = load_effective_config(config_path)
    assert result["variables"]["A"] == "base"
    err = capsys.readouterr().err
    assert "WARNING" in err and "only YAML configs support a local overlay" in err


def test_json_path_falls_back_to_yaml_sibling_and_merges_its_overlay(tmp_path):
    json_path = tmp_path / "foo.json"  # does not exist
    yaml_path = tmp_path / "foo.yaml"
    yaml_path.write_text("variables:\n  A: base\n", encoding="utf-8")
    _overlay(yaml_path).write_text("variables:\n  A: local\n", encoding="utf-8")
    assert load_effective_config(json_path)["variables"]["A"] == "local"


# --- --no-local-config (AC-11) ----------------------------------------------

def test_no_local_config_ignores_overlay_and_notes_once(tmp_path):
    path = _project(tmp_path, overlay_text="variables:\n  BUILD_COMMAND: overlay\n")
    log = SyncLog()
    first = load_effective_config(path, local=False, log=log)
    second = load_effective_config(path, local=False, log=log)
    assert first["variables"]["BUILD_COMMAND"] == "make"
    assert second == first
    notes = _notes(log)
    assert len(notes) == 1
    assert f"ignored {_overlay(path)} due to --no-local-config" in notes[0]


# --- write-back safety (AC-12) ----------------------------------------------

def test_fill_defaults_never_persists_overlay_values(tmp_path):
    from lib.config import fill_defaults

    path = _project(tmp_path)
    # Complete the base once so a second fill is byte-identical (idempotent).
    fill_defaults(path, _REPO_ROOT, SyncLog(), dry_run=False)
    _overlay(path).write_text("variables:\n  X: local\n", encoding="utf-8")
    before = path.read_bytes()
    fill_defaults(path, _REPO_ROOT, SyncLog(), dry_run=False)
    assert path.read_bytes() == before
    assert "local" not in path.read_text(encoding="utf-8")


def test_deactivation_config_only_writes_the_base(tmp_path):
    path = _project(tmp_path)
    _overlay(path).write_text("variables:\n  X: local\n", encoding="utf-8")
    before = load_config(path)
    update_deactivation_config(path, {}, ["Gemini"], SyncLog())
    after = load_config(path)
    changed = {key for key in set(before) | set(after)
               if before.get(key) != after.get(key)}
    assert changed == {"provider-deactivation"}
    assert "local" not in path.read_text(encoding="utf-8")


def test_write_paths_never_call_the_effective_loader(tmp_path, monkeypatch):
    from lib.config import fill_defaults

    def _explode(*args, **kwargs):
        raise AssertionError("write-back path must use load_config (base)")

    monkeypatch.setattr(cfg, "load_effective_config", _explode)
    path = _project(tmp_path)
    _overlay(path).write_text("variables:\n  X: local\n", encoding="utf-8")
    fill_defaults(path, _REPO_ROOT, SyncLog(), dry_run=False)
    update_deactivation_config(path, {}, ["Gemini"], SyncLog())


# --- log redaction (AC-14) ---------------------------------------------------

def test_log_line_names_top_level_keys_only(tmp_path):
    path = _project(tmp_path,
                    overlay_text="variables:\n  BUILD_COMMAND: make token=abc\n")
    log = SyncLog()
    load_effective_config(path, log=log)
    line = _notes(log)[0]
    assert "variables" in line
    assert "BUILD_COMMAND" not in line
    assert "abc" not in line and "token=" not in line


# --- effect equality after merge (AC-17) ------------------------------------

@pytest.mark.parametrize("overlay_text,needle,phrase", [
    ("variables: x\n", "variables", "protected key"),
    ("variables: []\n", "variables", "protected key"),
    ("variables:\n  TEST_COMMAND: null\n", "variables.TEST_COMMAND", "read at runtime"),
])
def test_parent_replacement_of_protected_block_rejected(tmp_path, capsys, overlay_text, needle, phrase):
    path = _project(tmp_path,
                    base_text="variables:\n  TEST_COMMAND: pytest\n",
                    overlay_text=overlay_text)
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert phrase in err and needle in err


def test_type_change_of_protected_block_rejected_without_protected_leaf(tmp_path, capsys):
    path = _project(tmp_path,
                    base_text="variables:\n  PROJECT_NAME: demo\n",
                    overlay_text="variables: x\n")
    with pytest.raises(SystemExit) as exc:
        load_effective_config(path)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "protected key 'variables'" in err


def test_lookup_through_non_mapping_is_missing():
    assert cfg._lookup_dotted({"a": "scalar"}, "a.b") is cfg._MISSING
    assert cfg._lookup_dotted({"a": {"b": 1}}, "a.b") == 1


# --- schema allowlist error paths (AC-18) -----------------------------------

def test_missing_schema_is_fail_closed(tmp_path, capsys):
    missing = tmp_path / "missing-schema.json"
    with pytest.raises(SystemExit) as exc:
        _local_overlay_allowed_paths(missing)
    assert exc.value.code == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err and str(missing) in err


def test_schema_without_annotations_yields_empty_allowlist(tmp_path, monkeypatch, capsys):
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"properties": {"variables": {"type": "object"}}}),
                      encoding="utf-8")
    assert _local_overlay_allowed_paths(schema) == frozenset()
    monkeypatch.setattr(cfg, "_local_overlay_allowed_paths",
                        lambda schema_path=None: frozenset())
    with pytest.raises(SystemExit) as exc:
        _validate_local_overlay({"variables": {"A": 1}},
                                tmp_path / "project.yaml",
                                tmp_path / "project.yaml.local")
    assert exc.value.code == 1


def test_initial_allowlist_is_the_spec_set():
    assert _local_overlay_allowed_paths() == frozenset({
        "model-overrides", "model-override-all", "max-tokens-overrides",
        "temperature-overrides", "tier-preset", "dod-preset",
        "conventions-preset", "variables", "max-parallel-agents",
    })


# --- permissions warning (AC-24) -------------------------------------------

@pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")
@pytest.mark.parametrize("mode,expected", [(0o644, 1), (0o600, 0)])
def test_overlay_permissions_warning(tmp_path, capsys, mode, expected):
    path = _project(tmp_path, overlay_text="variables:\n  BUILD_COMMAND: make\n")
    os.chmod(_overlay(path), mode)
    load_effective_config(path)
    err = capsys.readouterr().err
    assert err.count("group/world-readable") == expected


# --- --validate wiring (AC-15) ----------------------------------------------

_SCENARIO_CONFIG = (
    _REPO_ROOT / "tests" / "scenarios" / "configs" / "01-minimal-claude.project.yaml"
)


def _run_validate(tmp_path: Path, overlay_text: str | None,
                  *flags: str) -> subprocess.CompletedProcess[str]:
    from tests.timeouts import SYNC_VALIDATE_TIMEOUT

    config_dir = tmp_path / ".meta-config"
    config_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_SCENARIO_CONFIG, config_dir / "project.yaml")
    if overlay_text is not None:
        (config_dir / "project.yaml.local").write_text(overlay_text, encoding="utf-8")
    env = os.environ.copy()
    env["TMPDIR"] = str(tmp_path / "tmp")
    (tmp_path / "tmp").mkdir(exist_ok=True)
    return subprocess.run(
        [sys.executable, str(_REPO_ROOT / "scripts" / "sync.py"), "--validate", *flags],
        cwd=tmp_path, env=env, capture_output=True, text=True,
        timeout=SYNC_VALIDATE_TIMEOUT,
    )


def test_validate_accepts_valid_overlay(tmp_path):
    result = _run_validate(tmp_path, "variables:\n  BUILD_COMMAND: make\n")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output


def test_validate_aborts_on_disallowed_overlay_key(tmp_path):
    result = _run_validate(tmp_path, "orchestrator:\n  mode: strict\n")
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "not allowed in a local overlay" in output


def test_validate_no_local_config_ignores_invalid_overlay(tmp_path):
    result = _run_validate(tmp_path, "orchestrator:\n  mode: strict\n",
                           "--no-local-config")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "not allowed in a local overlay" not in output
