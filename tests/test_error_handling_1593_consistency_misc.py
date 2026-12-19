"""Error-handling cluster #1593, work package WP-D: consistency checks + small modules.

One regression test per confirmed finding from
``.tmp/audit/issue-1593-error-handling.md`` (see the WP-D assignment for the
line list). Every test is written against the *fixed* contract and fails on the
pre-fix code (red-first):

* an unreadable source never aborts a read-only check -- it is skipped (or
  reported as one INFO finding) instead of raising,
* malformed config types are treated as "absent", never as AttributeError,
* a genuinely empty allow-list is a configuration error, not a silent
  drop-everything,
* malformed tool lists fall back instead of iterating a string character-wise.

The tests are self-contained: each builds a tiny framework root under
``tmp_path`` and only touches the module named in its docstring.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.consistency.commands import check_command_frontmatter
from lib.consistency.crossrefs import (
    _parse_role_names_regex,
    check_changelog_mentions_new_files,
    check_orchestrator_table,
)
from lib.consistency.doc_index import (
    CHECK_SKIPPED,
    check_doc_index,
    resolve_index_target,
)
from lib.consistency.hook_drift import (
    check_hook_enablement_consistency,
    check_stale_deployed_hooks,
)
from lib.consistency.hook_known_tool_names import load_expected_tool_names
from lib.consistency.model_contracts import check_model_contracts
from lib.consistency.provider_literals import check_provider_literal
from lib.consistency.report import Severity
from lib.errors import SyncError
from lib.log import SyncLog
from lib.skills import sync_external_skills_for_provider
from lib.standalone import render_index
from lib.surface_view import apply_tool_allowlist
from lib.tier_mapping import clamp_tier_to_range
from lib.toml_writer import dumps, format_value
from lib.variables import (
    WORKER_CONTROL_TOOLS_FALLBACK,
    render_worker_control_tools,
)

_UNDECODABLE = b"\xff\xfe\x00 not utf-8"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _write_bytes(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _load_consistency_check():
    """Import scripts/consistency-check.py (hyphenated name -> importlib)."""
    spec = importlib.util.spec_from_file_location(
        "consistency_check_1593", REPO_ROOT / "scripts" / "consistency-check.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# 1. scripts/consistency-check.py:477 -- relative_to ValueError
# ---------------------------------------------------------------------------

def test_file_outside_root_is_a_containment_finding(tmp_path):
    """--file outside the framework root must not crash with ValueError."""
    module = _load_consistency_check()
    root = tmp_path / "framework"
    root.mkdir()
    outside = _write(tmp_path / "outside.md", "---\nname: outside\n---\n")

    findings = module.run_checks(root, specific_file=outside)

    assert [f.check for f in findings] == ["path.outside-root"]
    assert findings[0].severity is Severity.ERROR
    assert "outside" in findings[0].message

    # The CLI turns that into exit code 2 (script error), like "file not found".
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "consistency-check.py"),
         "--file", str(outside), "--root", str(root)],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=120, check=False,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "outside" in result.stderr


# ---------------------------------------------------------------------------
# 2. consistency/commands.py:28 -- non-string description
# ---------------------------------------------------------------------------

def test_non_string_command_description_yields_finding(tmp_path):
    root = tmp_path / "am"
    cmd = _write(
        root / "commands" / "1-generic" / "demo.md",
        "---\ndescription:\n  - one\n  - two\nallowed-tools: [Bash]\n---\nbody\n",
    )
    findings = check_command_frontmatter(cmd, cmd.read_text(encoding="utf-8"), root)
    assert any(f.check == "commands.description-not-string" for f in findings)
    assert all(f.severity is Severity.ERROR
               for f in findings if f.check == "commands.description-not-string")


# ---------------------------------------------------------------------------
# 3. consistency/crossrefs.py:128/167/327 -- unguarded read_text
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["orchestrator", "changelog", "role-names-regex"])
def test_unreadable_crossref_source_is_skipped(tmp_path, case):
    root = tmp_path / "am"
    if case == "orchestrator":
        _write(root / "config" / "role-defaults.yaml",
               "roles:\n  orchestrator:\n    workflow_tier: required\n")
        _write_bytes(root / "agents" / "1-generic" / "orchestrator.md", _UNDECODABLE)
        assert check_orchestrator_table(root) == []
    elif case == "changelog":
        _write_bytes(root / "CHANGELOG.md", _UNDECODABLE)
        assert check_changelog_mentions_new_files(
            root, ["agents/1-generic/orchestrator.md"]) == []
    else:
        path = _write_bytes(root / "config" / "role-defaults.yaml", _UNDECODABLE)
        assert _parse_role_names_regex(path) == {"roles": {}}


# ---------------------------------------------------------------------------
# 4. consistency/doc_index.py:120 -- nested get on a non-mapping
# ---------------------------------------------------------------------------

def test_non_mapping_index_config_is_ignored(tmp_path):
    root = tmp_path / "project"
    _write(
        root / ".meta-config" / "project.yaml",
        "spec-plan-workflow: file-index\nknowledge-engine: [broken]\n",
    )
    index, skip_reason = resolve_index_target(root)
    assert skip_reason is None
    assert index == root / "docs" / "INDEX.md"


# ---------------------------------------------------------------------------
# 5. consistency/doc_index.py:217 -- unguarded iterdir()
# ---------------------------------------------------------------------------

def test_unlistable_docs_dir_yields_skip_finding(tmp_path, monkeypatch):
    root = tmp_path / "project"
    _write(root / "docs" / "INDEX.md", "# Index\n")
    real_iterdir = Path.iterdir

    def _iterdir(self):
        if self == root / "docs":
            raise OSError("permission denied (synthetic)")
        return real_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", _iterdir)
    findings = check_doc_index(root, index_path=root / "docs" / "INDEX.md", policy={})
    assert [f.check for f in findings] == [CHECK_SKIPPED]
    assert findings[0].severity is Severity.INFO


# ---------------------------------------------------------------------------
# 6. consistency/hook_drift.py:50/138 -- unguarded source read_text
# ---------------------------------------------------------------------------

def test_unreadable_hook_source_is_skipped(tmp_path):
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    _write_bytes(agent_meta_root / "hooks" / "1-generic" / "broken.sh", _UNDECODABLE)

    assert check_stale_deployed_hooks(
        project_root, agent_meta_root, {"platforms": []}, {}) == []
    assert check_hook_enablement_consistency(
        project_root, agent_meta_root, {"platforms": []}, {}) == []


# ---------------------------------------------------------------------------
# 7. consistency/hook_known_tool_names.py:92 -- registry load outside try
# ---------------------------------------------------------------------------

def test_registry_load_failure_never_escapes(tmp_path, monkeypatch):
    from lib.consistency import hook_known_tool_names as mod

    def _boom(_root):
        raise RuntimeError("registry exploded")

    monkeypatch.setattr(mod, "load_provider_capabilities", _boom)
    assert load_expected_tool_names(tmp_path) == frozenset()


# ---------------------------------------------------------------------------
# 8. consistency/model_contracts.py:60 -- only OSError caught
# ---------------------------------------------------------------------------

def test_undecodable_model_artifact_is_skipped(tmp_path):
    root = tmp_path / "am"
    _write(root / "config" / "ai-providers.yaml",
           "providers:\n  fixture:\n    agents_dir: .fixture/agents\n")
    _write_bytes(root / ".fixture" / "agents" / "a.md", _UNDECODABLE)
    assert check_model_contracts(root) == []


# ---------------------------------------------------------------------------
# 9. consistency/provider_literals.py:83 -- unguarded read_text
# ---------------------------------------------------------------------------

def test_undecodable_template_is_skipped(tmp_path):
    root = tmp_path / "am"
    _write(root / "config" / "ai-providers.yaml", "providers:\n  claude: {}\n")
    _write_bytes(root / "agents" / "1-generic" / "broken.md", _UNDECODABLE)
    assert check_provider_literal(root) == []


# ---------------------------------------------------------------------------
# 10. scripts/lib/skills.py:446 -- blind except around capabilities
# ---------------------------------------------------------------------------

def test_capability_load_failure_warns_and_propagates_unexpected(tmp_path, monkeypatch):
    import lib.providers as providers_mod

    root = tmp_path / "am"
    root.mkdir()
    project = tmp_path / "project"
    project.mkdir()
    log = SyncLog()
    kwargs = {
        "config": {}, "variables": {}, "log": log, "dry_run": True,
        "provider": "claude", "provider_config": {"claude": {}},
    }

    def _sync_error(_root):
        raise SyncError("capability registry exploded")

    monkeypatch.setattr(providers_mod, "load_provider_capabilities", _sync_error)
    sync_external_skills_for_provider(root, project, **kwargs)
    assert any("capability registry exploded" in warning for warning in log.warnings)

    def _programming_error(_root):
        raise RuntimeError("programming error")

    monkeypatch.setattr(providers_mod, "load_provider_capabilities", _programming_error)
    with pytest.raises(RuntimeError, match="programming error"):
        sync_external_skills_for_provider(root, project, **kwargs)


# ---------------------------------------------------------------------------
# 11. scripts/lib/standalone.py:599 -- ["roles"] KeyError
# ---------------------------------------------------------------------------

def test_render_index_tolerates_roles_config_without_roles(tmp_path, monkeypatch):
    from lib import standalone as mod

    root = tmp_path / "am"
    root.mkdir()
    monkeypatch.setattr(mod, "load_roles_config", lambda _root: {})
    text = render_index(root, roles=())
    assert "# Standalone Agent Personas" in text


# ---------------------------------------------------------------------------
# 12. scripts/lib/surface_view.py:369 -- empty allowlist drops every tool
# ---------------------------------------------------------------------------

def test_empty_tool_allowlist_is_a_config_error():
    with pytest.raises(ValueError, match="tool-allowlist"):
        apply_tool_allowlist(["Read", "Bash"], [])


# ---------------------------------------------------------------------------
# 13. scripts/lib/tier_mapping.py:59 -- inverted bracket
# ---------------------------------------------------------------------------

def test_inverted_tier_bracket_passes_through():
    # lo=max(rank 4) > hi=fast(rank 1): clamping would return a tier outside
    # the bracket ("fast"), so the original tier passes through unchanged.
    assert clamp_tier_to_range("balanced", "max", "fast") == "balanced"
    assert clamp_tier_to_range("nano", "ultra", "nano") == "nano"


# ---------------------------------------------------------------------------
# 14. scripts/lib/toml_writer.py:144 -- inf/nan serialize to invalid TOML
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [float("inf"), float("-inf"), float("nan")],
                         ids=["inf", "-inf", "nan"])
def test_non_finite_floats_are_rejected(bad):
    with pytest.raises(ValueError, match="non-finite"):
        format_value(bad)
    with pytest.raises(ValueError, match="non-finite"):
        dumps({"x": [bad]})


# ---------------------------------------------------------------------------
# 15. scripts/lib/variables.py:53 -- malformed worker-control tools
# ---------------------------------------------------------------------------

def test_malformed_worker_control_tools_fall_back():
    assert render_worker_control_tools("Bash") == WORKER_CONTROL_TOOLS_FALLBACK
    assert render_worker_control_tools(42) == WORKER_CONTROL_TOOLS_FALLBACK
    # The legitimate list path is unchanged (non-str entries still filtered).
    assert render_worker_control_tools(["Bash", 3]) == "`Bash`"


# ---------------------------------------------------------------------------
# 16. scripts/consistency-check.py -- matrix error degrades the doc-index
#     check (#1594/371): USER DECISION = fail-open + clear warning, no ERROR.
# ---------------------------------------------------------------------------

def test_doc_index_matrix_failure_warns_and_continues_fail_open(
    tmp_path, monkeypatch, capsys
):
    module = _load_consistency_check()
    seen: dict = {}

    def _boom(*_args, **_kwargs):
        raise RuntimeError("synthetic matrix failure")

    def _spy_doc_index(root, *, legacy_patterns=()):
        seen["root"] = root
        seen["legacy_patterns"] = legacy_patterns
        return []

    monkeypatch.setattr(module, "resolve_artifact_locations", _boom)
    monkeypatch.setattr(module, "check_doc_index_for_project", _spy_doc_index)
    for name in (
        "check_sync_cli_docs", "check_ui_help_mappings", "check_readme_docs_index",
        "check_requirements_no_plan_sections", "check_context_file_size",
        "check_context_topology_consistency",
    ):
        monkeypatch.setattr(module, name, lambda *_a, **_k: [])

    findings = module._docs_and_ui_checks(tmp_path, None, {})

    assert findings == []                      # fail-open: no ERROR, no raise
    assert seen["root"] == tmp_path             # the doc-index check still ran
    assert seen["legacy_patterns"] == ()
    err = capsys.readouterr().err
    assert "WARNING: artifact-locations matrix resolution failed" in err
    assert "RuntimeError" in err
