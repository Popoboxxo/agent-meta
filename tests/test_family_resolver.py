"""IC-2: family source resolver, class allowlist and provenance (#877).

Covers AC-5, AC-6 (fail-closed checkout/pin errors), AC-8 (roster
identity), AC-19 (unknown canon files ignored + WARN) and AC-23 (no
network/git surface beyond one ``git rev-parse HEAD`` per checkout).

Run: python3 -m pytest tests/test_family_resolver.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from lib.family import (
    FamilyError,
    FamilySource,
    resolve_family_sources,
)
from lib.log import SyncLog

CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
OTHER_PIN = "fedcba9876543210fedcba9876543210fedcba98"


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


def _canon_root(project_root: Path, checkout: str = "external/ha-gauge-canon") -> Path:
    root = project_root / checkout
    root.mkdir(parents=True, exist_ok=True)
    return root


def _write(path: Path, text: str = "content\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _roster(canon_root: Path, members: str = "[ha-go-gauge]") -> None:
    _write(
        canon_root / "family.yaml",
        f"family: ha-gauge\ncanon: {CANON}\nmembers: {members}\n",
    )


# --- absence of key --------------------------------------------------------


def test_without_family_key_returns_empty_without_git_or_fs_access(monkeypatch):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    log = SyncLog()

    result = resolve_family_sources(
        {"project": {"name": "x"}}, Path("/nonexistent/member"), log,
    )

    assert result == []
    assert spy.calls == []
    assert log.warnings == []


# --- classification and provenance ----------------------------------------


def test_valid_canon_classifies_allowlisted_direct_children_sorted(
    tmp_path, monkeypatch,
):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "rules" / "b-rule.md")
    _write(canon_root / "rules" / "a-rule.md")
    _write(canon_root / "snippets" / "naming.md")
    _write(canon_root / "contracts" / "z.yml")
    _write(canon_root / "contracts" / "x.yaml")
    _write(canon_root / "contracts" / "y.json")
    log = SyncLog()

    sources = resolve_family_sources(_config(), project_root, log)

    assert len(sources) == 1
    source = sources[0]
    assert isinstance(source, FamilySource)
    assert source.family == "ha-gauge"
    assert source.canon == CANON
    assert source.member == "ha-go-gauge"
    assert source.root == canon_root.resolve()
    assert source.pinned_commit == PIN
    assert source.rules == (
        canon_root / "rules" / "a-rule.md",
        canon_root / "rules" / "b-rule.md",
    )
    assert source.snippets == (canon_root / "snippets" / "naming.md",)
    assert source.contracts == (
        canon_root / "contracts" / "x.yaml",
        canon_root / "contracts" / "y.json",
        canon_root / "contracts" / "z.yml",
    )
    assert source.provenance == f"ha-gauge@{CANON}@{PIN}"
    assert log.warnings == []


def test_provenance_uses_normalized_canon_ref(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root, "[ha-go-gauge, ha-command-gauge]")
    _write(canon_root / "rules" / "a-rule.md")

    sources = resolve_family_sources(
        _config(canon=CANON + ".git/"), project_root, SyncLog(),
    )

    assert sources[0].canon == CANON
    assert sources[0].provenance == f"ha-gauge@{CANON}@{PIN}"


# --- allowlist: unknown files ignored + WARN ------------------------------


def test_unknown_canon_files_ignored_and_warned(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "rules" / "a-rule.md")
    _write(canon_root / "roles" / "x.md")
    _write(canon_root / "hooks" / "x.sh")
    _write(canon_root / "commands" / "x.md")
    _write(canon_root / "README.md")
    _write(canon_root / "rules" / "nested" / "deep.md")
    _write(canon_root / "contracts" / "notes.txt")
    log = SyncLog()

    sources = resolve_family_sources(_config(), project_root, log)

    source = sources[0]
    assert source.rules == (canon_root / "rules" / "a-rule.md",)
    assert source.snippets == ()
    assert source.contracts == ()
    joined = "\n".join(log.warnings)
    for rel in (
        "roles/x.md",
        "hooks/x.sh",
        "commands/x.md",
        "README.md",
        "rules/nested/deep.md",
        "contracts/notes.txt",
    ):
        assert rel in joined
        assert any(rel in warning and "family: ignored" in warning
                   for warning in log.warnings)
    assert not any("family.yaml" in warning for warning in log.warnings)


def test_disabled_class_is_not_classified(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "rules" / "a-rule.md")
    _write(canon_root / "snippets" / "naming.md")
    log = SyncLog()

    sources = resolve_family_sources(
        _config(classes=["rules"]), project_root, log,
    )

    assert sources[0].rules == (canon_root / "rules" / "a-rule.md",)
    assert sources[0].snippets == ()
    assert any("snippets/naming.md" in warning for warning in log.warnings)


# --- roster warnings ------------------------------------------------------


def test_missing_roster_warns(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _write(canon_root / "rules" / "a-rule.md")
    log = SyncLog()

    sources = resolve_family_sources(_config(), project_root, log)

    assert sources[0].family == "ha-gauge"
    assert any("family: no family.yaml" in w for w in log.warnings)


def test_member_not_in_roster_warns_with_both_values(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root, "[ha-command-gauge]")
    _write(canon_root / "rules" / "a-rule.md")
    log = SyncLog()

    resolve_family_sources(_config(), project_root, log)

    assert any(
        "family: member 'ha-go-gauge' is not in roster of 'ha-gauge'" in w
        for w in log.warnings
    )


def test_member_in_roster_emits_no_roster_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root, "[ha-go-gauge, ha-command-gauge]")
    _write(canon_root / "rules" / "a-rule.md")
    log = SyncLog()

    resolve_family_sources(_config(), project_root, log)

    assert log.warnings == []


# --- fail-closed errors ---------------------------------------------------


def test_identity_mismatch_raises_family_error(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _write(
        canon_root / "family.yaml",
        "family: ha-other\ncanon: https://github.com/org/other-canon\n"
        "members: [ha-go-gauge]\n",
    )

    with pytest.raises(FamilyError) as excinfo:
        resolve_family_sources(_config(), project_root, SyncLog())

    assert "family.identity-mismatch" in str(excinfo.value)


def test_missing_checkout_raises_family_error_with_submodule_hint(
    tmp_path, monkeypatch,
):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    project_root = tmp_path / "member"
    project_root.mkdir()

    with pytest.raises(FamilyError) as excinfo:
        resolve_family_sources(_config(), project_root, SyncLog())

    message = str(excinfo.value)
    assert "family.checkout-missing" in message
    assert "git submodule update --init external/ha-gauge-canon" in message
    assert spy.calls == []


def test_pin_mismatch_raises_family_error_with_actual_and_expected(
    tmp_path, monkeypatch,
):
    spy = _RunSpy(stdout=OTHER_PIN + "\n")
    monkeypatch.setattr(subprocess, "run", spy)
    project_root = tmp_path / "member"
    project_root.mkdir()
    _canon_root(project_root)

    with pytest.raises(FamilyError) as excinfo:
        resolve_family_sources(_config(), project_root, SyncLog())

    message = str(excinfo.value)
    assert "family.pin-mismatch" in message
    assert f"actual={OTHER_PIN}" in message
    assert f"expected={PIN}" in message


def test_invalid_pin_raises_family_error_with_ic1_code(tmp_path):
    project_root = tmp_path / "member"
    project_root.mkdir()
    _canon_root(project_root)

    with pytest.raises(FamilyError) as excinfo:
        resolve_family_sources(
            _config(pinned_commit="not-a-sha"), project_root, SyncLog(),
        )

    assert "family.pin-not-a-commit" in str(excinfo.value)


def test_invalid_config_raises_family_error_with_all_ic1_messages(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()

    with pytest.raises(FamilyError) as excinfo:
        resolve_family_sources(
            _config(slug="Bad_Slug", pinned_commit="nope"),
            project_root, SyncLog(),
        )

    message = str(excinfo.value)
    assert "family.invalid-config" in message
    assert "family.pin-not-a-commit" in message
    assert "family.checkout-missing" in message


def test_symlink_candidate_escaping_checkout_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    outside = tmp_path / "outside.md"
    outside.write_text("secret\n", encoding="utf-8")
    (canon_root / "rules").mkdir()
    (canon_root / "rules" / "escape.md").symlink_to(outside)

    with pytest.raises(FamilyError):
        resolve_family_sources(_config(), project_root, SyncLog())


# --- git surface -----------------------------------------------------------

def test_exactly_one_git_rev_parse_per_checkout_without_clone_or_fetch(
    tmp_path, monkeypatch,
):
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    project_root = tmp_path / "member"
    project_root.mkdir()
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "rules" / "a-rule.md")

    resolve_family_sources(_config(), project_root, SyncLog())

    assert spy.commands == [["git", "rev-parse", "HEAD"]]
    assert spy.calls[0][1]["timeout"] == 5
    assert spy.calls[0][1]["cwd"] == canon_root.resolve()
    assert not any(
        "clone" in cmd or "fetch" in cmd for cmd in spy.commands
    )
