"""IC-3/IC-4: family rules as the fifth rule source slot (#877).

Covers AC-9 (namespaced output name, ``layer == "family"``, stamped
frontmatter ``family-source`` plus header line) and AC-10 (collision:
the framework source stays, the family entry is skipped with a
``family.rule-collision`` ERROR).

Run: python3 -m pytest tests/test_family_rules_channel.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from lib.errors import SyncError
from lib.log import SyncLog
from lib.rules import RuleSource, collect_rule_sources

CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
OTHER_PIN = "fedcba9876543210fedcba9876543210fedcba98"
PROV = f"ha-gauge@{CANON}@{PIN}"
CHECKOUT = "external/ha-gauge-canon"
RULE_BODY = "---\ntitle: entity naming\n---\n\n# Entity naming\n\nUse entity_id.\n"


class _RunSpy:
    """Record ``subprocess.run`` calls and answer like ``git rev-parse``."""

    def __init__(self, stdout: str = PIN + "\n", returncode: int = 0):
        self.calls: list[tuple[list[str], dict]] = []
        self._stdout = stdout
        self._returncode = returncode

    def __call__(self, args, **kwargs):
        self.calls.append((list(args), kwargs))
        return subprocess.CompletedProcess(
            args, self._returncode, stdout=self._stdout, stderr="",
        )

    @property
    def commands(self) -> list[list[str]]:
        return [args for args, _ in self.calls]


def _config(**family_overrides) -> dict:
    family = {"slug": "ha-gauge", "canon": CANON, "pinned_commit": PIN}
    family.update(family_overrides)
    return {"project": {"name": "ha-go-gauge"}, "family": family}


def _write(path: Path, text: str = "content\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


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


def _by_name(sources: list[RuleSource]) -> dict[str, RuleSource]:
    return {source.output_name: source for source in sources}


# --- fifth slot and provenance stamping ------------------------------------


def test_family_rule_is_delivered_with_namespaced_name_and_layer(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)

    sources = collect_rule_sources(
        agent_meta_root, [], config=_config(), project_root=project_root,
        log=SyncLog(),
    )

    source = _by_name(sources)["ha-gauge-entity-naming.md"]
    assert source.layer == "family"
    assert source.provenance == PROV


def test_family_rule_read_text_is_stamped_with_frontmatter_and_header(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)

    sources = collect_rule_sources(
        agent_meta_root, [], config=_config(), project_root=project_root,
        log=SyncLog(),
    )
    text = _by_name(sources)["ha-gauge-entity-naming.md"].read_text()

    assert f'family-source: "{PROV}"' in text
    assert f"> Family-Source: {PROV}" in text
    # The raw rule body survives the stamping.
    assert "title: entity naming" in text
    assert "Use entity_id." in text


def test_family_rules_are_appended_after_project_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)
    config = _config()
    config["rules"] = {"house-style": {"text": "House rule.\n"}}

    sources = collect_rule_sources(
        agent_meta_root, [], config=config, project_root=project_root,
        log=SyncLog(),
    )

    assert [source.output_name for source in sources] == [
        "house-style.md", "ha-gauge-entity-naming.md",
    ]
    assert [source.layer for source in sources] == ["3-project", "family"]


def test_without_family_key_no_family_slot_and_no_git_call(tmp_path, monkeypatch):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()

    sources = collect_rule_sources(
        agent_meta_root, [], config={"project": {"name": "x"}},
        project_root=project_root, log=SyncLog(),
    )

    assert sources == []
    assert spy.calls == []


def test_disabled_rules_class_yields_no_family_slot(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)

    sources = collect_rule_sources(
        agent_meta_root, [], config=_config(classes=["snippets"]),
        project_root=project_root, log=SyncLog(),
    )

    assert sources == []


# --- collision: framework wins, family skipped, ERROR ----------------------


def test_collision_keeps_framework_rule_and_skips_family_with_error(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    framework_rule = _write(
        agent_meta_root / "rules" / "1-generic" / "ha-gauge-entity-naming.md",
        "Framework rule.\n",
    )
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    canon_rule = _family_rule(canon_root)
    log = SyncLog()

    sources = collect_rule_sources(
        agent_meta_root, [], config=_config(), project_root=project_root, log=log,
    )

    matching = [
        source for source in sources
        if source.output_name == "ha-gauge-entity-naming.md"
    ]
    assert len(matching) == 1
    assert matching[0].layer == "1-generic"
    assert matching[0].path == framework_rule
    assert matching[0].read_text() == "Framework rule.\n"
    collision_errors = [e for e in log.errors if "family.rule-collision" in e]
    assert len(collision_errors) == 1
    assert str(framework_rule) in collision_errors[0]
    assert str(canon_rule) in collision_errors[0]


# --- fail-closed FamilyError handling --------------------------------------


def test_family_error_is_logged_and_raised_as_sync_error(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy(stdout=OTHER_PIN + "\n"))
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    _canon_root(project_root)
    log = SyncLog()

    with pytest.raises(SyncError) as excinfo:
        collect_rule_sources(
            agent_meta_root, [], config=_config(),
            project_root=project_root, log=log,
        )

    assert "family.pin-mismatch" in str(excinfo.value)
    assert any("family.pin-mismatch" in error for error in log.errors)


# --- backwards compatibility ----------------------------------------------


def test_log_is_optional_for_existing_callers(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root = tmp_path / "agent-meta"
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _family_rule(canon_root)

    sources = collect_rule_sources(
        agent_meta_root, [], config=_config(), project_root=project_root,
    )

    assert [source.output_name for source in sources] == [
        "ha-gauge-entity-naming.md",
    ]


def test_plain_rule_source_is_not_stamped(tmp_path):
    path = _write(tmp_path / "plain.md", "Plain rule.\n")

    source = RuleSource(
        output_name="plain.md", layer="1-generic", path=path, content=None,
    )

    assert source.provenance is None
    assert source.read_text() == "Plain rule.\n"
