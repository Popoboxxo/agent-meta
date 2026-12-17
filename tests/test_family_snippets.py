"""IC-5: family snippet namespace ``FAMILY_<STEM>_BLOCK`` (#877).

Covers AC-1 (no ``FAMILY_*`` variables without the ``family:`` key),
AC-12 (``FAMILY_ENTITY_NAMING_BLOCK`` + ``FAMILY_SOURCE``;
``AGENT_BLOCK_SNIPPETS`` stays at 11 entries) and AC-13 (a defined
``{{FAMILY_..._BLOCK}}`` reference substitutes through the existing
placeholder mechanism).

Run: python3 -m pytest tests/test_family_snippets.py -q --basetemp=/var/tmp/agent-meta-pytest-877
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from lib.config import AGENT_BLOCK_SNIPPETS, build_variables
from lib.log import SyncLog
from lib.variables import substitute

REPO_ROOT = Path(__file__).resolve().parents[1]
CANON = "https://github.com/org/ha-gauge-canon"
PIN = "0123456789abcdef0123456789abcdef01234567"
PROVENANCE = f"ha-gauge@{CANON}@{PIN}"
CHECKOUT = "external/ha-gauge-canon"
SNIPPET = (
    "---\n"
    "snippet: entity-naming\n"
    "language: markdown\n"
    "---\n"
    "\n"
    "Use entity_id, never the entity name.\n"
)


class _RunSpy:
    """Answer ``git rev-parse`` like the family pin check and record calls."""

    def __init__(self, stdout: str = PIN + "\n"):
        self.calls: list[list[str]] = []
        self._stdout = stdout

    def __call__(self, args, **kwargs):
        self.calls.append(list(args))
        return subprocess.CompletedProcess(
            args, 0, stdout=self._stdout, stderr="",
        )


@pytest.fixture
def run_spy(monkeypatch) -> _RunSpy:
    spy = _RunSpy()
    monkeypatch.setattr(subprocess, "run", spy)
    return spy


def _config(**family_overrides) -> dict:
    family = {"slug": "ha-gauge", "canon": CANON, "pinned_commit": PIN}
    family.update(family_overrides)
    return {"project": {"name": "ha-go-gauge"}, "family": family}


def _project_root(tmp_path: Path) -> Path:
    root = tmp_path / "member"
    root.mkdir()
    return root


def _canon_root(project_root: Path) -> Path:
    root = project_root / CHECKOUT
    root.mkdir(parents=True)
    (root / "family.yaml").write_text(
        f"family: ha-gauge\ncanon: {CANON}\nmembers: [ha-go-gauge]\n",
        encoding="utf-8",
    )
    return root


def _write_snippet(canon_root: Path, name: str, text: str = SNIPPET) -> Path:
    path = canon_root / "snippets" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _family_keys(variables: dict) -> list[str]:
    return sorted(key for key in variables if key.startswith("FAMILY_"))


# --- with family key and enabled snippets class ----------------------------


def test_family_snippet_sets_block_and_source_variable(tmp_path, run_spy):
    project_root = _project_root(tmp_path)
    _write_snippet(_canon_root(project_root), "entity-naming.md")

    variables, _warnings = build_variables(_config(), REPO_ROOT, project_root)

    assert variables["FAMILY_ENTITY_NAMING_BLOCK"] == (
        f"> Family-Source: {PROVENANCE}\n"
        "\n"
        "Use entity_id, never the entity name.\n"
    )
    assert variables["FAMILY_SOURCE"] == PROVENANCE
    assert run_spy.calls == [["git", "rev-parse", "HEAD"]]


def test_stem_is_sanitized_to_upper_snake_case(tmp_path, run_spy):
    project_root = _project_root(tmp_path)
    _write_snippet(_canon_root(project_root), "unit.conventions-v2.md")

    variables, _warnings = build_variables(_config(), REPO_ROOT, project_root)

    assert "FAMILY_UNIT_CONVENTIONS_V2_BLOCK" in variables


def test_defined_family_placeholder_is_substituted(tmp_path, run_spy):
    project_root = _project_root(tmp_path)
    _write_snippet(_canon_root(project_root), "entity-naming.md")
    variables, _warnings = build_variables(_config(), REPO_ROOT, project_root)
    log = SyncLog()

    rendered = substitute(
        "before\n{{FAMILY_ENTITY_NAMING_BLOCK}}\nafter\n",
        variables,
        "test-family-snippet",
        log,
    )

    assert "{{FAMILY_ENTITY_NAMING_BLOCK}}" not in rendered
    assert f"> Family-Source: {PROVENANCE}" in rendered
    assert "Use entity_id, never the entity name." in rendered
    assert log.warnings == []


def test_agent_block_snippets_stays_at_eleven():
    assert len(AGENT_BLOCK_SNIPPETS) == 11


def test_resolver_warnings_are_returned_unmapped_compatible(tmp_path, run_spy):
    project_root = _project_root(tmp_path)
    canon_root = project_root / CHECKOUT
    canon_root.mkdir(parents=True)  # deliberately no family.yaml
    _write_snippet(canon_root, "entity-naming.md")

    _variables, unmapped = build_variables(_config(), REPO_ROOT, project_root)

    family_warnings = [
        warning for warning in unmapped
        if warning.startswith("family: no family.yaml")
    ]
    assert len(family_warnings) == 1
    assert not family_warnings[0].startswith("[WARN]")


# --- absence: no key, disabled class, no project root ----------------------


def test_without_family_key_no_family_variables_and_no_git(run_spy):
    variables, _warnings = build_variables(
        {"project": {"name": "ha-go-gauge"}}, REPO_ROOT,
    )

    assert _family_keys(variables) == []
    assert run_spy.calls == []


def test_snippets_class_disabled_no_family_variables(tmp_path, run_spy):
    project_root = _project_root(tmp_path)
    _write_snippet(_canon_root(project_root), "entity-naming.md")

    variables, _warnings = build_variables(
        _config(classes=["rules"]), REPO_ROOT, project_root,
    )

    assert _family_keys(variables) == []


def test_project_root_none_no_family_variables_and_no_git(run_spy):
    variables, _warnings = build_variables(_config(), REPO_ROOT)

    assert _family_keys(variables) == []
    assert run_spy.calls == []
