"""Issue #1593 (error-handling cluster), Batch 2 / work package WP-D.

One regression test per finding in ``scripts/lib/`` (15 small findings): each
test fails with the unguarded behavior and passes once the minimal guard is in
place. Legitimate paths stay untouched and are pinned where a guard could
over-reach.

Run: python3 -m pytest tests/test_error_handling_1593_b2_small_b.py -q
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.log import SyncLog  # noqa: E402

_MANAGED_MD = (
    "<!-- agent-meta:managed-begin -->\n"
    "name: probe\n"
    "<!-- agent-meta:managed-end -->\n"
)


# ---------------------------------------------------------------------------
# 1. artifact_status.py -- `**` in the middle of a pattern only matches a prefix
# ---------------------------------------------------------------------------

def test_1593_wpd_01_double_star_matches_the_whole_pattern():
    from lib.artifact_status import _pattern_matches

    # prefix-only matching accepted any path under docs/ -- the segments after
    # the `**` were ignored.
    assert _pattern_matches("docs/other/file.md", "docs/**/generated/*.md") is False
    assert _pattern_matches("docs/a/b/generated/x.md", "docs/**/generated/*.md") is True
    # legitimate shapes stay untouched: recursive dir/** and plain fnmatch.
    assert _pattern_matches("docs/a/b/x.md", "docs/**") is True
    assert _pattern_matches("notes.md", "*.md") is True


# ---------------------------------------------------------------------------
# 2. cache.py -- shallow copy of the module default lets a write mutate it
# ---------------------------------------------------------------------------

def test_1593_wpd_02_cache_write_does_not_mutate_the_module_default(tmp_path):
    from lib import cache

    baseline = copy.deepcopy(cache._EMPTY_CACHE)
    cache.write(str(tmp_path / "delegation-cache.json"), "key", {"answer": 1})

    assert cache._EMPTY_CACHE == baseline


# ---------------------------------------------------------------------------
# 3. hash_report.py -- coverage without `complete` claimed completeness
# ---------------------------------------------------------------------------

def test_1593_wpd_03_coverage_without_complete_claims_incomplete(tmp_path):
    from lib.hash_report import build_report

    assert build_report(tmp_path, {}, coverage={"captured": []})["coverage"]["complete"] is False
    assert build_report(tmp_path, {}, coverage=None)["coverage"]["complete"] is False
    # an explicit fact is never overwritten
    assert build_report(tmp_path, {}, coverage={"complete": True})["coverage"]["complete"] is True
    # the legacy producer shape (full fact set, no explicit flag) stays usable
    full = {"dirs": [".claude/agents"], "singles": [], "actions": [],
            "captured_writes": [], "captured_removals": []}
    assert build_report(tmp_path, {}, coverage=full)["coverage"]["complete"] is True


# ---------------------------------------------------------------------------
# 4. hook_plugins.py -- a failed gate deploy was still recorded as managed
# ---------------------------------------------------------------------------

def _boom(*_args, **_kwargs):
    raise RuntimeError("disk full")


def test_1593_wpd_04_failed_gate_deploy_is_not_recorded_as_managed(tmp_path, monkeypatch):
    from lib import hook_plugins

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    gates = agent_meta_root / "hooks" / "1-generic" / "release-gates"
    gates.mkdir(parents=True)
    (gates / "probe-gate.sh").write_text(
        "#!/bin/sh\n# hook: probe-gate\n", encoding="utf-8")

    monkeypatch.setattr(hook_plugins, "write_checked", _boom)
    hook_plugins.sync_release_gates(
        agent_meta_root, project_root, {"platforms": []}, SyncLog(), dry_run=False)

    index = project_root / ".claude" / "hooks" / "release-gates" / ".agent-meta-managed"
    assert not index.exists() or "probe-gate.sh" not in index.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 5. hooks.py -- same before-the-try bookkeeping in sync_hooks
# ---------------------------------------------------------------------------

def test_1593_wpd_05_failed_hook_deploy_is_not_recorded_as_managed(tmp_path, monkeypatch):
    from lib import hooks

    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "project"
    generic = agent_meta_root / "hooks" / "1-generic"
    generic.mkdir(parents=True)
    (generic / "probe-hook.sh").write_text(
        "#!/bin/sh\n# hook: probe-hook\n", encoding="utf-8")

    monkeypatch.setattr(hooks, "write_checked", _boom)
    hooks.sync_hooks(
        agent_meta_root, project_root, {"platforms": []}, SyncLog(), dry_run=False)

    index = project_root / ".claude" / "hooks" / ".agent-meta-managed"
    assert not index.exists() or "probe-hook.sh" not in index.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 6. intent_routing.py -- pointer ignored the explicit routing_detail_file
# ---------------------------------------------------------------------------

def test_1593_wpd_06_pointer_honors_routing_detail_file():
    from lib.intent_routing import routing_detail_pointer

    provider_config = {
        "agents_dir": "generic/agents",
        "routing_detail_file": "custom/routing-details.md",
    }
    line = routing_detail_pointer("generic/agents", provider_config, "generic")

    assert "custom/routing-details.md" in line
    assert "generic/routing-details.md" not in line


# ---------------------------------------------------------------------------
# 7. gitignore.py -- whole-dir exclude unanchored while re-includes are anchored
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    strict=True,
    reason="blocked: anchoring the whole-dir exclude changes behavior pinned by "
           "tests/test_gitignore_keep.py and tests/test_gitignore_provider_dirs.py, "
           "which are outside this work package's file set",
)
def test_1593_wpd_07_whole_dir_exclude_is_anchored():
    from lib.gitignore import compute_base_gitignore_entries

    provider_config = {
        "Claude": {
            "has_dedicated_context_file": True,
            "agents_dir": ".claude/agents",
            "provider_root_dirs": [".claude/"],
        }
    }
    entries = compute_base_gitignore_entries(
        ["Claude"], provider_config, {"ignore-provider-dirs": True})

    assert "/.claude/" in entries
    assert ".claude/" not in entries


# ---------------------------------------------------------------------------
# 8. yaml_roundtrip.py -- one parse error disabled the order check for both sides
# ---------------------------------------------------------------------------

def test_1593_wpd_08_parse_error_does_not_disable_the_order_check():
    from lib.yaml_roundtrip import analyze_roundtrip

    # reordered AND unparseable replacement: previously both sides were set to
    # None, so the reorder was silently accepted.
    report = analyze_roundtrip("a: 1\nb: 2\n", "b: 2\na: 1\n[")
    assert report.order_changed is True
    assert report.order_before == ("a", "b")  # the parsable side keeps its info

    # the other direction must not raise a false alarm: the original is a
    # fragment, the replacement is valid YAML.
    assert analyze_roundtrip("a: [", "a: 1\n").order_changed is False


# ---------------------------------------------------------------------------
# 9. auto_commit.py -- `*` wildcard was spawn-capable but not write-capable
# ---------------------------------------------------------------------------

def test_1593_wpd_09_wildcard_tools_are_write_capable(tmp_path):
    from lib.auto_commit import role_commit_authority

    (tmp_path / "agents" / "1-generic").mkdir(parents=True)
    (tmp_path / "agents" / "1-generic" / "probe-role.md").write_text(
        "---\nname: probe-role\ntools: \"*\"\n---\nbody\n", encoding="utf-8")

    # `*` grants every tool, so it is at least as capable as {Edit, Write} +
    # {Agent, Task}: it must never fall through to "none".
    assert role_commit_authority("probe-role", tmp_path) == "delegate"


# ---------------------------------------------------------------------------
# 10. doctor.py -- role-resolution failure degraded to an INFO success
# ---------------------------------------------------------------------------

def test_1593_wpd_10_role_resolution_error_is_an_error_finding(tmp_path, monkeypatch):
    import lib.roles
    from lib import doctor
    from lib.consistency.report import Severity

    def _broken(*_args, **_kwargs):
        raise RuntimeError("role-defaults.yaml is broken")

    monkeypatch.setattr(lib.roles, "resolve_active_roles", _broken)
    finding = doctor._check_generated_roles(tmp_path, tmp_path, {}, {}, [])

    assert finding.severity is Severity.ERROR
    assert "role-defaults.yaml is broken" in finding.message


# ---------------------------------------------------------------------------
# 11. doctor.py -- active-set warnings were dropped by `warn_sink=[]`
# ---------------------------------------------------------------------------

def test_1593_wpd_11_active_set_warnings_reach_the_report(tmp_path, monkeypatch):
    from lib import doctor
    from lib.active_set import compute_active_set as real_compute

    warning = "active-set.unknown-role: 'ghost' is not defined in role-defaults"

    def _fake(config, agent_meta_root, project_root, *, warn_sink=None):
        if warn_sink is not None:
            warn_sink.append(warning)
        return real_compute(config, agent_meta_root, project_root, warn_sink=[])

    monkeypatch.setattr(doctor, "compute_active_set", _fake)
    monkeypatch.setattr(doctor, "load_known_issues", lambda _root: ([], []))

    report = doctor.run_doctor(tmp_path, _REPO_ROOT, {})

    assert warning in report.warnings
    assert warning in doctor.report_to_dict(report)["summary"]["active_set_warnings"]


# ---------------------------------------------------------------------------
# 12. doctor_formats.py -- prerelease versions ordered lexicographically
# ---------------------------------------------------------------------------

def test_1593_wpd_12_prerelease_versions_order_numerically():
    from lib.doctor_formats import version_key

    assert version_key("1.0.0-rc2") < version_key("1.0.0-rc10")
    # a release still sorts after its prereleases
    assert version_key("1.0.0-rc10") < version_key("1.0.0")


# ---------------------------------------------------------------------------
# 13. doctor_formats.py -- _split_top ignored backslash escapes inside quotes
# ---------------------------------------------------------------------------

def test_1593_wpd_13_split_top_handles_escaped_quotes():
    from lib.doctor_formats import _split_top

    assert _split_top(r'"a\"b", c', ",") == [r'"a\"b"', " c"]


# ---------------------------------------------------------------------------
# 14. generated_file_drift.py -- dry-run verified a never-written path
# ---------------------------------------------------------------------------

def test_1593_wpd_14_dry_run_verifies_the_planned_payload(tmp_path):
    from lib.generated_file_drift import migrate_managed_artifact

    old = tmp_path / "old" / "agent.md"
    old.parent.mkdir(parents=True)
    old.write_text(_MANAGED_MD, encoding="utf-8")
    new = tmp_path / "new" / "agent.md"
    verified: list[str] = []

    def _verify(path: Path) -> bool:
        text = path.read_text(encoding="utf-8")
        verified.append(text)
        return "agent-meta:managed-begin" in text

    result = migrate_managed_artifact(
        old, new, tmp_path, SyncLog(), dry_run=True, verify=_verify)

    assert result["status"] == "would-migrate"
    assert verified == [_MANAGED_MD]  # the payload a real run would write
    assert not new.exists()  # dry-run still writes nothing at the target


# ---------------------------------------------------------------------------
# 15. generated_file_drift.py -- substring marker classified any user file
# ---------------------------------------------------------------------------

def test_1593_wpd_15_marker_needs_comment_or_provenance_position(tmp_path):
    from lib.generated_file_drift import is_managed_artifact

    prose = tmp_path / "prose.md"
    prose.write_text("The writer emits agent-meta:managed-begin markers.\n", encoding="utf-8")
    assert is_managed_artifact(prose) is False

    managed = tmp_path / "managed.md"
    managed.write_text(_MANAGED_MD, encoding="utf-8")
    assert is_managed_artifact(managed) is True

    # isolation.py's JSON provenance value stays recognized (issue #802).
    state = tmp_path / "agent-meta-state.json"
    state.write_text(
        '{\n  "_agent-meta": "agent-meta managed — do not edit manually"\n}\n',
        encoding="utf-8")
    assert is_managed_artifact(state) is True
