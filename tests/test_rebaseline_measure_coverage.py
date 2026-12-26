"""#1475 coverage invariant + the named writer gaps (C1-C7).

The overlay records what the sync's writers said they would write or remove.
This module pins the *invariant* that makes an unmeasured write a loud failure
instead of a silent under-report, plus the individual writers the second review
named. The invariant's contract is documented in ``lib.measure_coverage``:
a logged would-write/would-remove path inside a managed tree that the overlay
did not capture, or a captured write the would-be baseline did not store, makes
the step fail with ``cannot measure: <paths>``.

Every test here is a *unit* test (no ``sync.py`` subprocess): the producer side
is exercised through ``lib.measure_coverage.coverage`` and the real repository
configuration, the consumer side through ``rebaseline_sync_measure``. The real
end-to-end subprocess coverage lives in ``tests/test_rebaseline_measure_overlay``
and ``tests/test_rebaseline_check_only``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture()
def lib():
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    return __import__("lib.measure_coverage", fromlist=["measure_coverage"])


@pytest.fixture()
def measure():
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from lib import rebaseline_sync_measure

    return rebaseline_sync_measure


@pytest.fixture()
def io_mod():
    if str(_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(_SCRIPTS))
    from lib import io

    return io


class _Log:
    """Minimal SyncLog stand-in: only ``action_targets`` matters here."""

    def __init__(self, *actions):
        self.action_targets = list(actions)


# ---------------------------------------------------------------------------
# The invariant: producer facts -> consumer verdict
# ---------------------------------------------------------------------------

def _report(measure, coverage, sidecar_hashes=None):
    """A ``--hash-report`` payload with *coverage* and a stored baseline.

    The producer always stamps ``complete: True`` (``hash_report.build_report``);
    the helpers below model that payload, so the flag is set here instead of in
    every case.
    """
    rel, ctx = measure.HASH_SIDECARS
    facts = dict(coverage)
    facts.setdefault("complete", True)
    return {
        "schema_version": 2,
        "sidecars": {rel: {"hashes": sidecar_hashes or {}}, ctx: {"hashes": {}}},
        "coverage": facts,
    }


def test_logged_write_not_captured_fails_loudly(measure):
    """A path the sync logged as would-write but the overlay missed -> failed.

    This is the structural anti-tail guarantee: no writer has to remember to
    record, because a missing record is detected against the log.
    """
    report = _report(measure, {
        "dirs": [".claude/agents"],
        "singles": [],
        "actions": [{"tag": "WRITE", "path": ".claude/agents/developer.md"}],
        "captured_writes": [],
        "captured_removals": [],
    })
    gaps = measure._coverage_gaps(report)
    assert gaps == [".claude/agents/developer.md"]


def test_captured_write_not_stored_fails_loudly(measure):
    """A captured write that never reaches the would-be baseline -> failed.

    This is the "created file is invisible" class (B2/C2) seen from the other
    side: the overlay has the file, the baseline does not.
    """
    report = _report(measure, {
        "dirs": [".claude/skills"],
        "singles": [],
        "actions": [],
        "captured_writes": [".claude/skills/zz/SKILL.md"],
        "captured_removals": [],
    }, sidecar_hashes={})
    assert measure._coverage_gaps(report) == [".claude/skills/zz/SKILL.md"]


def test_removal_not_captured_fails_loudly(measure):
    """A logged would-remove path the overlay missed -> failed (#1475/B4)."""
    report = _report(measure, {
        "dirs": [".claude/rules"],
        "singles": [],
        "actions": [{"tag": "DELETE", "path": ".claude/rules/branch-guard.md"}],
        "captured_writes": [],
        "captured_removals": [],
    })
    assert measure._coverage_gaps(report) == [".claude/rules/branch-guard.md"]


def test_complete_measurement_has_no_gaps(measure):
    """A fully captured run yields no gaps, including bookkeeping paths."""
    report = _report(measure, {
        "dirs": [".claude/agents"],
        "singles": [".meta-config/platform-defaults.resolved.yaml"],
        "actions": [
            {"tag": "WRITE", "path": ".claude/agents/developer.md"},
            # Bookkeeping indexes are never baseline content.
            {"tag": "WRITE", "path": ".claude/agents/.agent-meta-managed"},
            # A path outside the measured population is out of scope.
            {"tag": "UPDATE", "path": ".gitignore"},
        ],
        "captured_writes": [".claude/agents/developer.md"],
        "captured_removals": [],
    }, sidecar_hashes={".claude/agents/developer.md": "abc"})
    assert measure._coverage_gaps(report) == []


def test_missing_coverage_facts_are_a_gap(measure):
    """An older producer (or a resolution failure) must not look complete."""
    rel, ctx = measure.HASH_SIDECARS
    report = {
        "sidecars": {rel: {"hashes": {}}, ctx: {"hashes": {}}},
        "coverage": {"complete": False},
    }
    gaps = measure._coverage_gaps(report)
    assert gaps == ["<coverage facts unavailable>"]
    # ... and a report with no coverage key at all behaves the same way.
    report.pop("coverage")
    assert measure._coverage_gaps(report) == ["<coverage facts unavailable>"]


def test_producer_collects_the_measured_population(io_mod, lib, tmp_path):
    """The producer's fact set names exactly the trees the baseline walks."""
    project = tmp_path
    (project / ".meta-config").mkdir()
    pc = {
        "Claude": {
            "agents_dir": ".claude/agents",
            "skills_dir": ".claude/skills",
            "has_hooks": True,
            "hooks_dir": ".claude/hooks",
            "has_rules": True,
            "rules_dir": ".claude/rules",
            "has_commands": True,
            "commands_dir": ".claude/commands",
        }
    }
    with io_mod.dry_run_overlay() as pending:
        io_mod.record_pending(project / ".claude/agents/developer.md", "text")
        io_mod.record_pending(project / ".claude/agents/.agent-meta-managed",
                              "developer.md\n")
        io_mod.record_pending(project / ".gitignore", "not measured")
        facts = lib.coverage(
            pending=pending,
            log=_Log(
                ("WRITE", ".claude/agents/developer.md"),
                ("WRITE", ".claude/agents/.agent-meta-managed"),
                ("UPDATE", ".gitignore"),
            ),
            agent_meta_root=project,
            project_root=project,
            config={},
            provider_config=pc,
            active_providers=["Claude"],
        )
    assert ".claude/agents" in facts["dirs"]
    assert ".claude/skills" in facts["dirs"]
    # Every captured path is reported; ``is_measured_path`` is what the
    # consumer uses to drop bookkeeping and out-of-scope paths, so the producer
    # stays a pure fact collector.
    assert ".claude/agents/developer.md" in facts["captured_writes"]
    logged = {entry["path"] for entry in facts["actions"]}
    assert logged == {".claude/agents/developer.md"}
    assert lib.is_measured_path(".claude/agents/.agent-meta-managed",
                                facts["dirs"], facts["singles"]) is False
    assert lib.is_measured_path(".gitignore",
                                facts["dirs"], facts["singles"]) is False


# ---------------------------------------------------------------------------
# B-1 (round 5): the population must contain EVERY path the baseline stores
# ---------------------------------------------------------------------------

def test_b1_population_covers_every_routing_detail_and_adapter(lib, tmp_path):
    """Every active provider's detail file and adapter is a registered single.

    Structural, not enumerated: the providers come from the real registry, so a
    new provider (or a new ``context_adapter_file``) cannot silently stay outside
    the measured population. ``resolve_routing_detail_path`` returns a *string*;
    calling ``.as_posix()`` on it raised ``AttributeError`` on every provider of
    every run, and the handler's ``continue`` also skipped the adapter below it
    -- so both files were missing from the population (round-5 B-1).
    """
    from lib.deactivation import get_active_providers
    from lib.generated_file_drift import _adapter_file_for_provider
    from lib.intent_routing import resolve_routing_detail_path
    from lib.providers import load_providers_config

    repo = Path(__file__).resolve().parents[1]
    config = {"context_file": {"topology": "per-provider"}}
    provider_config = load_providers_config(repo, config)
    active = get_active_providers(config, provider_config)
    assert active, "the registry must name at least one provider"

    singles = lib.registered_single_files(
        repo, tmp_path, config, provider_config, active)

    expected = set()
    for provider in active:
        pc = provider_config.get(provider) or {}
        expected.add(Path(resolve_routing_detail_path(pc, provider)).as_posix())
        adapter = _adapter_file_for_provider(config, provider, pc)
        if adapter:
            expected.add(Path(adapter).as_posix())
    assert expected - singles == set(), (
        "paths the baseline stores are outside the invariant's population: "
        f"{sorted(expected - singles)}"
    )


def test_b1_every_baseline_key_is_inside_the_population(io_mod, lib):
    """Superset property: every key the baseline walk yields is measurable.

    ``capture_generated_file_hashes`` is the authority for *what* the baseline
    stores -- both the managed-tree walk and the extra registrations it adds on
    top (platform defaults, issue-label doc, tracker templates, routing detail
    file, context adapter). Asserting "all its keys are in the population" pins
    the population structurally: a path that reaches the baseline but not the
    population is exactly the silent under-report the invariant exists for.
    """
    from lib.generated_file_drift import capture_generated_file_hashes

    repo = Path(__file__).resolve().parents[1]
    config = _repo_config(repo)
    from lib.deactivation import get_active_providers
    from lib.providers import load_providers_config

    provider_config = load_providers_config(repo, config)
    active = get_active_providers(config, provider_config)

    with io_mod.dry_run_overlay() as pending:
        hashes = capture_generated_file_hashes(
            repo, repo, config, provider_config, dry_run=True)
        facts = lib.coverage(
            pending=pending, log=_Log(), agent_meta_root=repo,
            project_root=repo, config=config, provider_config=provider_config,
            active_providers=active,
        )
    assert hashes, "the baseline walk yielded no key at all"
    outside = sorted(
        rel for rel in hashes
        if not lib.is_measured_path(rel, facts["dirs"], facts["singles"])
    )
    assert outside == [], (
        "baseline keys outside the measured population (an unmeasured write "
        f"could not be detected): {outside}"
    )


def _repo_config(repo: Path) -> dict:
    """The repository's own ``project.yaml`` (the real measurement input)."""
    sys.path.insert(0, str(repo / "scripts"))
    from lib.io import load_yaml_file

    return load_yaml_file(repo / ".meta-config" / "project.yaml",
                          on_error="default", default={})


# ---------------------------------------------------------------------------
# N-1: ``coverage: {}`` is not a completeness claim
# ---------------------------------------------------------------------------

def test_n1_empty_coverage_block_is_unavailable(measure):
    """``{}`` and an empty-but-complete population measure nothing -> marker.

    ``hash_report.build_report`` does ``facts.setdefault("complete", True)``, so
    a negative check (``complete is False``) turned ``{}`` into an approved empty
    population -- the fail-open corner of the contract.
    """
    rel, ctx = measure.HASH_SIDECARS
    raw = {
        "sidecars": {rel: {"hashes": {}}, ctx: {"hashes": {}}},
        "coverage": {},
    }
    assert measure._coverage_gaps(raw) == ["<coverage facts unavailable>"]
    report = _report(measure, {"complete": True, "dirs": [], "singles": []})
    assert measure._coverage_gaps(report) == ["<coverage facts unavailable>"]
    report = _report(measure, {"complete": False, "dirs": [".claude/agents"]})
    assert measure._coverage_gaps(report) == ["<coverage facts unavailable>"]


# ---------------------------------------------------------------------------
# N-2: a first run must not over-report a file the baseline never stores
# ---------------------------------------------------------------------------

def test_n2_pending_file_without_index_entry_is_not_managed(io_mod, tmp_path):
    """A pending write beside the managed files is not baseline content.

    ``hooks/lib/mcp-deny.json`` is written by ``mcp_deny`` into a directory
    whose ``.agent-meta-managed`` index never names it, so the write-mode
    baseline does not store it. An absent tree used to turn *every* pending
    write below it into a baseline key, which made a converged checkout report
    that file on its first check-only run.
    """
    from lib import generated_file_drift as drift

    hooks_lib = tmp_path / ".claude" / "hooks" / "lib"
    assert not hooks_lib.exists()

    with io_mod.dry_run_overlay():
        # Managed: named by the pending index.
        io_mod.record_pending(hooks_lib / "hook_common.sh", "#!/bin/sh\n")
        # Unmanaged: written beside them, never indexed.
        io_mod.record_pending(hooks_lib / "mcp-deny.json", "{}\n")
        io_mod.record_pending(hooks_lib / ".agent-meta-managed", "hook_common.sh\n")
        files = drift._pending_managed_files(hooks_lib, ())

    relative = sorted(path.relative_to(tmp_path).as_posix() for path in files)
    assert relative == [".claude/hooks/lib/hook_common.sh"], relative


# ---------------------------------------------------------------------------
# C1: the skills managed index is overlay-aware
# ---------------------------------------------------------------------------

def test_c1_skills_index_read_sees_earlier_pending_write(io_mod, tmp_path):
    """A later writer must not drop an earlier writer's pending index entry."""
    from lib import skills

    skills_dir = tmp_path / ".claude" / "skills"
    skills_dir.mkdir(parents=True)
    index = skills_dir / ".agent-meta-managed"
    index.write_text("on-disk-skill\n", encoding="utf-8")

    with io_mod.dry_run_overlay() as pending:
        # First writer records its own merge result.
        skills._write_skills_managed_index(
            skills_dir, {"from-external"}, dry_run=True, universe={"from-external"})
        # Second writer (the skill channel) merges its universe.
        skills._write_skills_managed_index(
            skills_dir, {"from-channel"}, dry_run=True, universe={"from-channel"})
        text = io_mod.pending_text(pending, index)
    assert text is not None
    entries = set(text.split())
    assert entries == {"on-disk-skill", "from-external", "from-channel"}, text


def test_c1_dry_index_matches_real_index(io_mod, tmp_path):
    """The dry-run merge result equals the real write's result (probe 2)."""
    from lib import skills

    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    index = skills_dir / ".agent-meta-managed"
    index.write_text("existing\n", encoding="utf-8")

    with io_mod.dry_run_overlay() as pending:
        skills._write_skills_managed_index(
            skills_dir, {"first"}, dry_run=True, universe={"first"})
        skills._write_skills_managed_index(
            skills_dir, {"second"}, dry_run=True, universe={"second"})
        dry_text = io_mod.pending_text(pending, index)
    assert dry_text is not None

    skills._write_skills_managed_index(skills_dir, {"first"}, dry_run=False,
                                       universe={"first"})
    skills._write_skills_managed_index(skills_dir, {"second"}, dry_run=False,
                                       universe={"second"})
    assert dry_text == index.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# C2: a created skill DIRECTORY enters the would-be baseline
# ---------------------------------------------------------------------------

def test_c2_pending_skill_directory_is_enumerated(io_mod, tmp_path):
    """A created skill dir has no pending entry at its own path (#1475/C2)."""
    from lib import generated_file_drift as drift

    skills_dir = tmp_path / ".claude" / "skills"
    skills_dir.mkdir(parents=True)
    (skills_dir / ".agent-meta-managed").write_text("zz-probe\n", encoding="utf-8")
    skill_dir = skills_dir / "zz-probe"
    assert not skill_dir.exists()

    pc = {"agents_dir": ".claude/agents", "skills_dir": ".claude/skills"}
    with io_mod.dry_run_overlay():
        io_mod.record_pending(skill_dir / "SKILL.md", "---\nname: zz-probe\n---\n")
        io_mod.record_pending(skill_dir / "ref.md", "reference\n")
        files = drift._iter_managed_files(tmp_path, tmp_path, "Claude", pc, {})

    relative = sorted(path.relative_to(tmp_path).as_posix() for path in files)
    assert ".claude/skills/zz-probe/SKILL.md" in relative
    assert ".claude/skills/zz-probe/ref.md" in relative


# ---------------------------------------------------------------------------
# C3: hooks/lib index + stale unlink are measured
# ---------------------------------------------------------------------------

def test_c3_hook_lib_index_and_removal_are_recorded(io_mod, tmp_path):
    """Both the created lib index and the stale-file unlink are visible."""
    from lib import hook_plugins

    hooks_dir = tmp_path / ".claude" / "hooks" / "lib"
    hooks_dir.mkdir(parents=True)
    stale = hooks_dir / "hook_gone.sh"
    stale.write_text("#!/bin/sh\n", encoding="utf-8")
    (hooks_dir / ".agent-meta-managed").write_text("hook_gone.sh\n", encoding="utf-8")

    project = tmp_path
    (project / "hooks" / "1-generic" / "lib").mkdir(parents=True)
    (project / "hooks" / "1-generic" / "lib" / "hook_new.py").write_text(
        "print('new')\n", encoding="utf-8")

    from lib.log import SyncLog

    with io_mod.dry_run_overlay() as pending:
        hook_plugins.sync_hook_lib(
            agent_meta_root=project, project_root=project, config={},
            log=SyncLog(), dry_run=True, provider="Claude",
            provider_config={"Claude": {
                "hooks_dir": ".claude/hooks",
                "has_hooks": True,
                "hook_protocol": "claude-code-json",
            }},
        )
        index_text = io_mod.pending_text(pending, hooks_dir / ".agent-meta-managed")
        removed = {p.name for p in pending.removals}
        created = {p.relative_to(project).as_posix() for p in pending.writes}

    assert index_text is not None and index_text.split() == ["hook_new.py"]
    assert "hook_gone.sh" in removed, removed
    assert ".claude/hooks/lib/hook_new.py" in created, created


# ---------------------------------------------------------------------------
# C4: issue-conventions writers record their computed content
# ---------------------------------------------------------------------------

def test_c4_issue_templates_record_pending_content(io_mod, tmp_path):
    """A template the run would write/refresh is recorded (#1475/C4)."""
    from lib import issue_conventions as conv
    from lib.log import SyncLog

    repo_root = Path(__file__).resolve().parents[1]
    config = {
        "issue-conventions": {
            "enabled": True,
            "preset": "default",
            "adapter": "github",
            "repository": {"owner": "owner", "repo": "repo"},
            "defaults": {"separator": {"single": "/", "multi": "-"}},
            "templates": {"mode": "scaffold"},
        },
        "git": {"platform": "github"},
        "ai-providers": ["test"],
    }
    resolved = conv.resolve_issue_conventions(config, repo_root)
    targets = conv.issue_template_targets(repo_root, config, resolved=resolved)
    assert targets, "the adapter registry must yield at least one template"
    rel_path = targets[0]["rel_path"]

    project = tmp_path / "project"
    project.mkdir()
    with io_mod.dry_run_overlay() as pending:
        written = conv.write_issue_templates(
            project, resolved, agent_meta_root=repo_root, config=config,
            dry_run=True, force=False, log=SyncLog())
        text = io_mod.pending_text(pending, project / rel_path)

    assert written == []
    assert text is not None and conv.carries_generated_marker(text), text
    assert not (project / rel_path).exists(), "dry run wrote to disk"


# ---------------------------------------------------------------------------
# C5: a created speech-mode rule enters the index and the baseline
# ---------------------------------------------------------------------------

def test_c5_speech_mode_create_records_index_and_content(io_mod, tmp_path):
    """``speech-mode: full -> short`` records both the file and the index."""
    from lib import rules
    from lib.log import SyncLog

    project = tmp_path
    (project / "speech").mkdir()
    (project / "speech" / "short.md").write_text("# Short\n\nFacts.\n", encoding="utf-8")
    (project / ".claude" / "rules").mkdir(parents=True)
    index = project / ".claude" / "rules" / ".agent-meta-managed"
    index.write_text("branch-guard.md\n", encoding="utf-8")

    with io_mod.dry_run_overlay() as pending:
        rules.sync_speech_mode(
            agent_meta_root=project, project_root=project,
            config={"speech-mode": "short"}, log=SyncLog(), dry_run=True,
            provider_config={"has_rules": True},
        )
        text = io_mod.pending_text(pending, project / ".claude" / "rules" / "speech-mode.md")
        index_text = io_mod.pending_text(pending, index)

    assert text is not None and "Facts." in text
    assert index_text is not None
    assert set(index_text.split()) == {"branch-guard.md", "speech-mode.md"}


# ---------------------------------------------------------------------------
# C6: skill deactivation records a removal per file
# ---------------------------------------------------------------------------

def test_c6_skill_deactivation_records_every_file(io_mod, tmp_path, monkeypatch):
    """additional_files are removed too -- record each one, and nothing else (#1742)."""
    from lib import generated_file_drift, skills
    from lib.log import SyncLog

    project = tmp_path
    skills_dir = project / ".claude" / "skills"
    skill_dir = skills_dir / "zz-probe"
    (skill_dir / "ref").mkdir(parents=True)
    for name in ("SKILL.md", "extra.md", "ref/deep.md"):
        (skill_dir / name).write_text("x\n", encoding="utf-8")
    (skill_dir / "own.md").write_text("mine\n", encoding="utf-8")
    (skills_dir / ".agent-meta-managed").write_text("zz-probe\n", encoding="utf-8")
    generated_file_drift._save_hashes(project, {
        f".claude/skills/zz-probe/{name}": io_mod.content_hash("x\n")
        for name in ("SKILL.md", "extra.md", "ref/deep.md")}, dry_run=False)
    (project / ".claude" / "agents").mkdir(parents=True)
    wrapper = project / ".claude" / "agents" / "zz-probe.md"
    wrapper.write_text(
        "---\ngenerated-from: 0-external/zz-probe@abc\n---\n", encoding="utf-8")
    # The removal branch runs before the wrapper template is read, so the
    # template is optional -- it is created only to prove the loop reached it.
    template = project / "agents" / "0-external" / "_skill-wrapper.md"
    template.parent.mkdir(parents=True)
    template.write_text("{{SKILL_NAME}}\n", encoding="utf-8")

    monkeypatch.setattr(skills, "load_external_skills_config", lambda _root: {
        "skills": {"zz-probe": {"repo": "", "source": "", "entry": "SKILL.md",
                                "additional_files": ["extra.md", "ref/deep.md"]}},
        "repos": {},
    })
    with io_mod.dry_run_overlay() as pending:
        skills.sync_external_skills_for_provider(
            agent_meta_root=project, project_root=project, config={}, variables={},
            log=SyncLog(), dry_run=True, provider="Claude",
            provider_config={"Claude": {"agents_dir": ".claude/agents",
                                        "skills_dir": ".claude/skills"}},
        )
        removed = {p.relative_to(project).as_posix() for p in pending.removals}

    assert removed == {
        ".claude/agents/zz-probe.md",
        ".claude/skills/zz-probe/SKILL.md",
        ".claude/skills/zz-probe/extra.md",
        ".claude/skills/zz-probe/ref/deep.md",
    }, removed


# ---------------------------------------------------------------------------
# C7: a deactivated provider's vanished keys are CHANGED, not unknown
# ---------------------------------------------------------------------------

def test_c7_provider_deactivation_is_not_swallowed(measure, tmp_path, monkeypatch):
    """Absent + gitignored keys of a *deactivated* provider are real removals."""
    (tmp_path / ".meta-config").mkdir()
    monkeypatch.setattr(measure, "_active_provider_dirs", lambda root, options: {".claude"})
    monkeypatch.setattr("lib.io.is_absent_ignored_target", lambda path: True)
    stored = {".claude/agents/developer.md": "aaa",
              ".gemini/agents/developer.md": "bbb"}
    for rel, hashes in ((".meta-config/generated-file-hashes.json", stored),):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(json.dumps({"hashes": hashes}), encoding="utf-8")

    keys, files = measure.delta(
        tmp_path,
        {measure.HASH_SIDECARS[0]: {"hashes": {".claude/agents/developer.md": "aaa"}},
         measure.HASH_SIDECARS[1]: {"hashes": {}}},
        {},
    )
    assert keys == [".gemini/agents/developer.md"], keys
    assert files == [measure.HASH_SIDECARS[0]]
