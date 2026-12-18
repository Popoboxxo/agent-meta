"""IC-3/IC-8: family rules keep the project-owned channel untouched (#877).

Covers AC-11 (a skills-channel provider receives the family rule through the
existing skill writer, never a hard ``.claude/rules/`` file), AC-21 (a project
with ``rules:`` declarations keeps its 3-project channel -- materialized file
and managed index -- while family rules append after ``3-project`` in
``collect_rule_sources``) and AC-23 (one ``git rev-parse HEAD`` per checkout,
no clone/fetch, no provider literal in family code).

Run: python3 -m pytest tests/test_family_project_rules_no_regression.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

import inspect
import re
import subprocess
from pathlib import Path

import pytest

from lib import rules as rules_mod
from lib.log import SyncLog
from lib.rules import (
    PROJECT_RULES_DIR,
    collect_rule_sources,
    resolve_project_rules,
    sync_embedded_rule_files,
    sync_project_rules,
    sync_rules,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
CHECKOUT = "external/ha-gauge-canon"
RULE_BODY = "---\ntitle: entity naming\n---\n\n# Entity naming\n\nUse entity_id.\n"
FAMILY_OUTPUT = "ha-gauge-entity-naming.md"
FAMILY_STEM = "ha-gauge-entity-naming"
PROV = f"ha-gauge@{CANON}@{PIN}"


class _RunSpy:
    """Record ``subprocess.run`` calls and answer like ``git rev-parse``."""

    def __init__(self):
        self.calls: list[tuple[list[str], dict]] = []

    def __call__(self, args, **kwargs):
        self.calls.append((list(args), kwargs))
        return subprocess.CompletedProcess(args, 0, stdout=PIN + "\n", stderr="")

    @property
    def commands(self) -> list[list[str]]:
        return [args for args, _ in self.calls]


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _config(**family_overrides) -> dict:
    family = {"slug": "ha-gauge", "canon": CANON, "pinned_commit": PIN}
    family.update(family_overrides)
    return {"project": {"name": "ha-go-gauge"}, "family": family}


def _canon_root(project_root: Path) -> Path:
    root = project_root / CHECKOUT
    root.mkdir(parents=True, exist_ok=True)
    return root


def _roster(canon_root: Path) -> None:
    _write(
        canon_root / "family.yaml",
        f"family: ha-gauge\ncanon: {CANON}\nmembers: [ha-go-gauge]\n",
    )


def _family_rule(canon_root: Path, name: str = "entity-naming.md") -> Path:
    return _write(canon_root / "rules" / name, RULE_BODY)


def _framework_rules(agent_meta_root: Path) -> None:
    _write(agent_meta_root / "rules" / "0-external" / "ext.md", "# External\n")
    _write(agent_meta_root / "rules" / "1-generic" / "gen.md", "# Generic\n")
    _write(agent_meta_root / "rules" / "2-platform" / "claude-plat.md", "# Platform\n")


# --- (a) project rules keep their channel; family appends after 3-project ---


def test_project_rules_keep_channel_and_family_appends_after_3_project(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    _framework_rules(agent_meta_root)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)
    config = _config()
    config["platforms"] = ["claude"]
    config["rules"] = {"house-style": {"text": "# House\n"}}

    sources = collect_rule_sources(
        agent_meta_root, ["claude"], config=config, project_root=project_root,
        log=SyncLog(),
    )

    assert [source.layer for source in sources] == [
        "0-external", "1-generic", "2-platform", "3-project", "family",
    ]
    assert [source.output_name for source in sources] == [
        "ext.md", "gen.md", "plat.md", "house-style.md", FAMILY_OUTPUT,
    ]

    log = SyncLog()
    sync_project_rules(
        project_root, resolve_project_rules(config, project_root), log, False,
    )

    rules_dir = project_root / PROJECT_RULES_DIR
    assert (rules_dir / "house-style.md").read_text(encoding="utf-8") == "# House\n"
    index_path = rules_dir / ".agent-meta-managed"
    assert index_path.read_text(encoding="utf-8").split() == ["house-style.md"]
    # The family content never leaks into the project-owned channel.
    assert sorted(path.name for path in rules_dir.iterdir()) == [
        ".agent-meta-managed", "house-style.md",
    ]
    index_before = index_path.read_bytes()
    sync_project_rules(
        project_root, resolve_project_rules(config, project_root), log, False,
    )
    assert index_path.read_bytes() == index_before


# --- (b) skills channel: family rule through the existing writer -----------


def _skills_only_provider_config() -> dict:
    return {"Alpha": {
        "skills_dir": ".alpha/skills",
        "has_rules": False,
        "rules_read_channels": ["skills"],
    }}


def test_skills_channel_writer_delivers_family_rule_as_skill(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)
    config = _config()
    # Options-only entry: routes the family rule to the lazy file channel.
    config["rules"] = {FAMILY_STEM: {"embed": False}}

    sync_embedded_rule_files(
        agent_meta_root, project_root, config, SyncLog(), dry_run=False,
        variables={}, provider="Alpha",
        provider_config=_skills_only_provider_config(), active_set=frozenset(),
    )

    skill = project_root / ".alpha" / "skills" / FAMILY_STEM / "SKILL.md"
    assert skill.exists()
    text = skill.read_text(encoding="utf-8")
    assert f'family-source: "{PROV}"' in text
    assert f"> Family-Source: {PROV}" in text
    assert not (project_root / ".claude" / "rules").exists()


def test_skill_channel_writer_reports_family_warnings_to_caller_log(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    _canon_root(project_root)  # no family.yaml -> warning-only roster problem
    config = _config()
    config["rules"] = {FAMILY_STEM: {"embed": False}}
    log = SyncLog()

    sync_embedded_rule_files(
        agent_meta_root, project_root, config, log, dry_run=False,
        variables={}, provider="Alpha",
        provider_config=_skills_only_provider_config(), active_set=frozenset(),
    )

    assert any("family:" in w for w in log.warnings), log.warnings


# --- log pass-through on the sync_rules path ------------------------------


def test_family_collision_error_reaches_caller_log_via_sync_rules(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    framework_rule = _write(
        agent_meta_root / "rules" / "1-generic" / FAMILY_OUTPUT, "Framework rule.\n",
    )
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    canon_rule = _family_rule(canon_root)
    log = SyncLog()

    sync_rules(
        agent_meta_root, project_root, _config(), log, dry_run=False,
        provider="Claude", provider_config={"Claude": {"has_rules": True}},
        variables={}, active_set=frozenset(),
    )

    collisions = [error for error in log.errors if "family.rule-collision" in error]
    assert len(collisions) == 1, log.errors
    assert str(framework_rule) in collisions[0]
    assert str(canon_rule) in collisions[0]


# --- (c) grep guard: no provider literal in family code --------------------


_FAMILY_MODULES = (
    "scripts/lib/family.py",
    "scripts/lib/family_contracts.py",
    "scripts/lib/consistency/family.py",
)
_PROVIDER_BRANCH_RE = re.compile(r"if\s+provider\s*==")


@pytest.mark.parametrize("relative", _FAMILY_MODULES)
def test_family_module_has_no_provider_branch(relative):
    path = REPO_ROOT / relative
    if not path.exists():
        pytest.skip(f"{relative} is created in a later plan task")
    assert not _PROVIDER_BRANCH_RE.search(path.read_text(encoding="utf-8")), relative


def test_family_slot_in_rules_has_no_provider_branch():
    slot = inspect.getsource(rules_mod._add_family_rule_sources)
    assert not _PROVIDER_BRANCH_RE.search(slot)


# --- (d) one git rev-parse per checkout, no clone/fetch --------------------


def test_family_resolution_runs_one_rev_parse_and_no_network(tmp_path, monkeypatch):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root, "entity-naming.md")
    _family_rule(canon_root, "state-naming.md")

    collect_rule_sources(
        agent_meta_root, [], config=_config(), project_root=project_root,
        log=SyncLog(),
    )

    assert len(spy.calls) == 1, spy.commands
    args, kwargs = spy.calls[0]
    assert args == ["git", "rev-parse", "HEAD"]
    assert Path(kwargs["cwd"]).resolve() == canon_root.resolve()
    assert kwargs["timeout"] == 5
    assert all(
        "clone" not in command and "fetch" not in command
        for command in spy.commands
    )
