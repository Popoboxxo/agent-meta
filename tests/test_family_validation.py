"""IC-7: family consistency checks and the 15 stable finding IDs (#877).

Covers AC-5..AC-10 and AC-13/AC-15/AC-19/AC-20/AC-24 through the consistency
module: empty result without ``family:``/``project_root``, one fixture case and
severity check per finding ID, unknown canon files ignored plus WARN, no
discovery/role finding IDs, messages naming the affected file/declaration and
``check_family_provenance`` detecting a missing sidecar or provenance line.

Run: python3 -m pytest tests/test_family_validation.py -q --basetemp=/var/tmp/agent-meta-pytest
"""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest
from lib.consistency.family import (
    FINDING_IDS,
    FINDING_SEVERITIES,
    check_family,
    check_family_provenance,
)
from lib.consistency.report import Severity
from lib.family import apply_family_provenance

CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
OTHER_PIN = "fedcba9876543210fedcba9876543210fedcba98"
PROV = f"ha-gauge@{CANON}@{PIN}"
CHECKOUT = "external/ha-gauge-canon"
ROSTER_REL = f"{CHECKOUT}/family.yaml"
PROJECT_CONFIG_REL = ".meta-config/project.yaml"

EXPECTED_IDS = {
    "family.invalid-config",
    "family.checkout-invalid",
    "family.checkout-missing",
    "family.pin-not-a-commit",
    "family.pin-mismatch",
    "family.roster-missing",
    "family.roster-invalid",
    "family.roster-mismatch",
    "family.identity-mismatch",
    "family.rule-collision",
    "family.unknown-file",
    "family.contract-invalid",
    "family.unknown-snippet-variable",
    "family.provenance-missing",
    "family.snippet-unused",
}

EXPECTED_SEVERITIES = {
    "family.invalid-config": Severity.ERROR,
    "family.checkout-invalid": Severity.ERROR,
    "family.checkout-missing": Severity.ERROR,
    "family.pin-not-a-commit": Severity.ERROR,
    "family.pin-mismatch": Severity.ERROR,
    "family.roster-missing": Severity.WARNING,
    "family.roster-invalid": Severity.ERROR,
    "family.roster-mismatch": Severity.WARNING,
    "family.identity-mismatch": Severity.ERROR,
    "family.rule-collision": Severity.ERROR,
    "family.unknown-file": Severity.WARNING,
    "family.contract-invalid": Severity.ERROR,
    "family.unknown-snippet-variable": Severity.ERROR,
    "family.provenance-missing": Severity.ERROR,
    "family.snippet-unused": Severity.INFO,
}


class _RunSpy:
    """Answer ``git rev-parse`` like the family pin check and record calls."""

    def __init__(self, stdout: str = PIN + "\n", returncode: int = 0):
        self.calls: list[list[str]] = []
        self._stdout = stdout
        self._returncode = returncode

    def __call__(self, args, **kwargs):
        self.calls.append(list(args))
        return subprocess.CompletedProcess(
            args, self._returncode, stdout=self._stdout, stderr="",
        )


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _config(**family_overrides) -> dict:
    family = {"slug": "ha-gauge", "canon": CANON, "pinned_commit": PIN}
    family.update(family_overrides)
    return {"project": {"name": "ha-go-gauge"}, "family": family}


def _project(tmp_path: Path) -> tuple[Path, Path]:
    agent_meta_root = tmp_path / "agent-meta"
    agent_meta_root.mkdir()
    project_root = tmp_path / "member"
    project_root.mkdir()
    return agent_meta_root, project_root


def _canon_root(project_root: Path) -> Path:
    root = project_root / CHECKOUT
    root.mkdir(parents=True, exist_ok=True)
    return root


def _roster(
    canon_root: Path,
    *,
    family: str = "ha-gauge",
    canon: str = CANON,
    members: str = "[ha-go-gauge]",
) -> Path:
    return _write(
        canon_root / "family.yaml",
        f"family: {family}\ncanon: {canon}\nmembers: {members}\n",
    )


def _valid_project(
    tmp_path: Path, config: dict | None = None,
) -> tuple[Path, Path, Path, dict]:
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    return agent_meta_root, project_root, canon_root, config or _config()


def _no_discovery_or_role_ids(findings: list) -> bool:
    """True when no finding uses a discovery/role/frontmatter finding ID."""
    for finding in findings:
        lowered = finding.check.lower()
        if lowered.startswith(("discovery.", "frontmatter.", "role.")):
            return False
        if "discovery" in lowered or "role" in lowered:
            return False
    return True


def _by_check(findings: list, check_id: str) -> list:
    return [finding for finding in findings if finding.check == check_id]


# --- stable ID set and empty/no-op behaviour --------------------------------


def test_stable_finding_ids_and_severities_match_spec():
    assert len(FINDING_IDS) == 15
    assert set(FINDING_IDS) == EXPECTED_IDS
    assert FINDING_SEVERITIES == EXPECTED_SEVERITIES


def test_empty_when_project_root_or_config_or_key_is_missing(
    tmp_path, monkeypatch,
):
    agent_meta_root, project_root = _project(tmp_path)
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)

    assert check_family(agent_meta_root, None, _config()) == []
    assert check_family(agent_meta_root, project_root, None) == []
    assert check_family(
        agent_meta_root, project_root, {"project": {"name": "x"}},
    ) == []
    assert check_family_provenance(
        project_root, {"project": {"name": "x"}},
    ) == []
    assert spy.calls == []


# --- config/checkout/pin ERROR findings -------------------------------------


def test_invalid_config_is_error_naming_declaration(tmp_path):
    agent_meta_root, project_root = _project(tmp_path)
    config = {"project": {"name": "ha-go-gauge"}, "family": []}

    findings = check_family(agent_meta_root, project_root, config)

    matching = _by_check(findings, "family.invalid-config")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == PROJECT_CONFIG_REL
    assert "family" in matching[0].message


def test_checkout_invalid_is_error(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)

    findings = check_family(
        agent_meta_root, project_root, _config(checkout="../escape"),
    )

    matching = _by_check(findings, "family.checkout-invalid")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == PROJECT_CONFIG_REL
    assert "checkout" in matching[0].message


def test_checkout_missing_is_error_with_submodule_instruction(tmp_path):
    agent_meta_root, project_root = _project(tmp_path)

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.checkout-missing")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == PROJECT_CONFIG_REL
    assert "git submodule update --init" in matching[0].message
    assert CHECKOUT in matching[0].message


def test_pin_not_a_commit_is_error(tmp_path):
    agent_meta_root, project_root = _project(tmp_path)
    _canon_root(project_root)

    findings = check_family(
        agent_meta_root, project_root, _config(pinned_commit="abc123"),
    )

    matching = _by_check(findings, "family.pin-not-a-commit")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == PROJECT_CONFIG_REL
    assert "pinned_commit" in matching[0].message


def test_pin_mismatch_is_error_with_actual_and_expected(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy(stdout=OTHER_PIN + "\n"))
    agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)

    findings = check_family(agent_meta_root, project_root, config)

    matching = _by_check(findings, "family.pin-mismatch")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == PROJECT_CONFIG_REL
    assert f"actual={OTHER_PIN}" in matching[0].message
    assert f"expected={PIN}" in matching[0].message


# --- roster and identity findings -------------------------------------------


def test_roster_missing_is_warning_naming_roster_file(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    _canon_root(project_root)

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.roster-missing")
    assert len(matching) == 1
    assert matching[0].severity == Severity.WARNING
    assert matching[0].file == ROSTER_REL
    assert "family.yaml" in matching[0].message


def test_roster_invalid_is_error(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root, members="not-a-list")

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.roster-invalid")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == ROSTER_REL
    assert "members" in matching[0].message


def test_roster_mismatch_is_warning_naming_both_values(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root, members="[other-member]")

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.roster-mismatch")
    assert len(matching) == 1
    assert matching[0].severity == Severity.WARNING
    assert matching[0].file == ROSTER_REL
    assert "ha-go-gauge" in matching[0].message
    assert "other-member" in matching[0].message


def test_identity_mismatch_is_error(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root, family="other-family")

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.identity-mismatch")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == ROSTER_REL
    assert "other-family" in matching[0].message
    assert "ha-gauge" in matching[0].message


# --- rule collision ---------------------------------------------------------


def test_rule_collision_is_error_naming_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    canon_rule = _write(canon_root / "rules" / "entity-naming.md", "# Canon\n")
    _write(
        agent_meta_root / "rules" / "1-generic" / "ha-gauge-entity-naming.md",
        "# Framework\n",
    )

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.rule-collision")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert "ha-gauge-entity-naming.md" in matching[0].message
    assert canon_rule.name in matching[0].message
    assert "rules/entity-naming.md" in matching[0].message


# --- unknown canon files ----------------------------------------------------


@pytest.mark.parametrize("rel", ["roles/x.md", "hooks/x.sh", "commands/x.md"])
def test_unknown_canon_file_is_exactly_one_warning_and_no_output(
    tmp_path, monkeypatch, rel,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / rel, "should be ignored\n")

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.unknown-file")
    assert len(matching) == 1
    assert findings == matching
    assert matching[0].severity == Severity.WARNING
    assert matching[0].file == f"{CHECKOUT}/{rel}"
    assert rel in matching[0].message
    assert all(finding.check in FINDING_IDS for finding in findings)
    assert _no_discovery_or_role_ids(findings)
    # The unknown file is neither rendered nor treated as a role/command/rule.
    assert not (project_root / ".claude").exists()


# --- contract-invalid -------------------------------------------------------


def test_contract_invalid_is_error_naming_file(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "contracts" / "bad.yaml", "entries: [unclosed\n")

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.contract-invalid")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == f"{CHECKOUT}/contracts/bad.yaml"
    assert "bad.yaml" in matching[0].message


# --- snippet namespace findings ---------------------------------------------


def test_unknown_snippet_variable_in_agent_template_is_error(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    _write(
        agent_meta_root / "agents" / "1-generic" / "role.md",
        "Use {{FAMILY_FOO_BLOCK}} here.\n",
    )

    findings = check_family(agent_meta_root, project_root, config)

    matching = _by_check(findings, "family.unknown-snippet-variable")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == "agents/1-generic/role.md"
    assert "FAMILY_FOO_BLOCK" in matching[0].message


def test_unknown_snippet_variable_in_project_extension_is_error(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    _write(
        project_root / ".claude" / "3-project" / "local-ext.md",
        "{{FAMILY_BAR_BLOCK}}\n",
    )

    findings = check_family(agent_meta_root, project_root, config)

    matching = _by_check(findings, "family.unknown-snippet-variable")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == ".claude/3-project/local-ext.md"
    assert "FAMILY_BAR_BLOCK" in matching[0].message


def test_unused_canon_snippet_is_info(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    snippet = _write(
        canon_root / "snippets" / "entity-naming.md",
        "---\nsnippet: entity-naming\n---\n\nUse entity_id.\n",
    )

    findings = check_family(agent_meta_root, project_root, _config())

    matching = _by_check(findings, "family.snippet-unused")
    assert len(matching) == 1
    assert matching[0].severity == Severity.INFO
    assert matching[0].file == f"{CHECKOUT}/snippets/entity-naming.md"
    assert "FAMILY_ENTITY_NAMING_BLOCK" in matching[0].message
    assert snippet.exists()


def test_referenced_snippet_is_neither_unknown_nor_unused(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(
        canon_root / "snippets" / "entity-naming.md",
        "---\nsnippet: entity-naming\n---\n\nUse entity_id.\n",
    )
    _write(
        project_root / ".claude" / "3-project" / "local-ext.md",
        "{{FAMILY_ENTITY_NAMING_BLOCK}}\n",
    )

    findings = check_family(agent_meta_root, project_root, _config())

    assert _by_check(findings, "family.unknown-snippet-variable") == []
    assert _by_check(findings, "family.snippet-unused") == []


def test_snippet_scan_is_deterministically_sorted(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    _write(
        agent_meta_root / "agents" / "z-role.md", "{{FAMILY_Z_BLOCK}}\n",
    )
    _write(
        agent_meta_root / "agents" / "a-role.md", "{{FAMILY_A_BLOCK}}\n",
    )

    first = [
        (finding.file, finding.message)
        for finding in check_family(agent_meta_root, project_root, config)
        if finding.check == "family.unknown-snippet-variable"
    ]
    second = [
        (finding.file, finding.message)
        for finding in check_family(agent_meta_root, project_root, config)
        if finding.check == "family.unknown-snippet-variable"
    ]

    assert first == second
    assert [file for file, _ in first] == [
        "agents/a-role.md", "agents/z-role.md",
    ]


# --- provenance verification ------------------------------------------------


def test_provenance_check_detects_missing_sidecar(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    _agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    _write(
        project_root / ".meta-config" / "family" / "ha-gauge-entities.json",
        '{\n  "version": 2\n}\n',
    )

    findings = check_family_provenance(project_root, config)

    matching = _by_check(findings, "family.provenance-missing")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == ".meta-config/family/ha-gauge-entities.json"
    assert "ha-gauge-entities.meta.yaml" in matching[0].message


def test_provenance_check_detects_sidecar_sha256_mismatch(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    _agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    family_dir = project_root / ".meta-config" / "family"
    _write(family_dir / "ha-gauge-entities.json", '{\n  "version": 2\n}\n')
    _write(
        family_dir / "ha-gauge-entities.meta.yaml",
        (
            f'family-source: "{PROV}"\n'
            'family: "ha-gauge"\n'
            f'canon: "{CANON}"\n'
            f'pin: "{PIN}"\n'
            'source: "contracts/entities.yaml"\n'
            'sha256: "' + "0" * 64 + '"\n'
        ),
    )

    findings = check_family_provenance(project_root, config)

    matching = _by_check(findings, "family.provenance-missing")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == ".meta-config/family/ha-gauge-entities.meta.yaml"
    assert "sha256" in matching[0].message


def test_provenance_check_accepts_valid_sidecar(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    _agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    family_dir = project_root / ".meta-config" / "family"
    json_text = '{\n  "version": 2\n}\n'
    _write(family_dir / "ha-gauge-entities.json", json_text)
    digest = hashlib.sha256(json_text.encode("utf-8")).hexdigest()
    _write(
        family_dir / "ha-gauge-entities.meta.yaml",
        (
            f'family-source: "{PROV}"\n'
            'family: "ha-gauge"\n'
            f'canon: "{CANON}"\n'
            f'pin: "{PIN}"\n'
            'source: "contracts/entities.yaml"\n'
            f'sha256: "{digest}"\n'
        ),
    )

    findings = check_family_provenance(project_root, config)

    assert _by_check(findings, "family.provenance-missing") == []


def test_provenance_check_detects_missing_rule_provenance_line(
    tmp_path, monkeypatch,
):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    _agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "rules" / "entity-naming.md", "# Canon\n")
    target = _write(
        project_root / ".claude" / "rules" / "ha-gauge-entity-naming.md",
        "# Entity naming without provenance\n",
    )

    findings = check_family_provenance(project_root, _config())

    matching = _by_check(findings, "family.provenance-missing")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
    assert matching[0].file == ".claude/rules/ha-gauge-entity-naming.md"
    assert "family-source" in matching[0].message
    assert "Family-Source" in matching[0].message
    assert target.exists()


def test_provenance_check_accepts_stamped_rule_target(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    _agent_meta_root, project_root = _project(tmp_path)
    canon_root = _canon_root(project_root)
    _roster(canon_root)
    _write(canon_root / "rules" / "entity-naming.md", "# Canon\n")
    stamped = apply_family_provenance("# Entity naming\n", PROV)
    _write(
        project_root / ".claude" / "rules" / "ha-gauge-entity-naming.md",
        stamped,
    )

    findings = check_family_provenance(project_root, _config())

    assert _by_check(findings, "family.provenance-missing") == []


def test_check_family_includes_provenance_findings(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _RunSpy())
    agent_meta_root, project_root, _canon, config = _valid_project(tmp_path)
    _write(
        project_root / ".meta-config" / "family" / "ha-gauge-entities.json",
        '{\n  "version": 2\n}\n',
    )

    findings = check_family(agent_meta_root, project_root, config)

    matching = _by_check(findings, "family.provenance-missing")
    assert len(matching) == 1
    assert matching[0].severity == Severity.ERROR
