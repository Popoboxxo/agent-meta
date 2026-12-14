"""Layer column of ``{{AGENT_TABLE}}`` — folder depth is not a layer (#820 D12).

The table's ``Layer`` column names the override layer of the template
(``0-external`` < ``1-generic`` < ``2-platform``), i.e. the first path
component below ``agents/``. A domain role lives in
``agents/1-generic/<domain>/<role>.md`` and is still a **1-generic** role: the
domain folder is not a fourth layer (spec D12, ADR 0009).

Regression pin: the column was derived from ``source_path.parts[-2]``, which
reported the domain folder name (``knowledge``) instead of the layer
(``1-generic``) for every domain role.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from scripts.lib.active_set import ActiveSet
from scripts.lib.agents import build_agent_table

_GENERIC = "agents/1-generic"
_PLATFORM = "agents/2-platform"
_DOMAIN = "knowledge"
_DOMAIN_ROLE = "knowledge-analyst"

_ROW_RE = re.compile(r"^\| `(?P<role>[^`]+)` \| `(?P<source>[^`]+)` \| (?P<layer>\S+) \|$")


def _template(role: str) -> str:
    return (
        "---\n"
        f"name: {role}\n"
        'version: "1.0.0"\n'
        f"description: fixture role {role}\n"
        "tools: Read\n"
        "---\n\n"
        f"# {role}\n\nFixture body.\n"
    )


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _active_set(*roles: str) -> ActiveSet:
    """Minimal ActiveSet — the table builder only reads ``roles``."""
    return ActiveSet(
        roles=frozenset(roles),
        routable=frozenset(roles),
        known_roles=frozenset(roles),
        sources={},
        gates={},
        gate_dropped=(),
        missing_template=(),
        producers={},
        raw_roles=None,
    )


def _rows(table: str) -> dict[str, tuple[str, str]]:
    """role -> (source filename, layer) parsed from the rendered table."""
    return {
        m.group("role"): (m.group("source"), m.group("layer"))
        for m in (_ROW_RE.match(line) for line in table.splitlines())
        if m is not None
    }


@pytest.fixture()
def fixture_root(tmp_path: Path) -> Path:
    _write(tmp_path / _GENERIC / "developer.md", _template("developer"))
    _write(tmp_path / _GENERIC / _DOMAIN / f"{_DOMAIN_ROLE}.md", _template(_DOMAIN_ROLE))
    _write(tmp_path / _PLATFORM / "claude-backend-reviewer.md", _template("backend-reviewer"))
    return tmp_path


def test_domain_role_reports_the_layer_not_the_domain_folder(fixture_root: Path):
    table, _unmapped = build_agent_table(
        {"platforms": []},
        fixture_root,
        active_set=_active_set("developer", _DOMAIN_ROLE),
    )

    rows = _rows(table)
    assert rows[_DOMAIN_ROLE] == (f"{_DOMAIN_ROLE}.md", "1-generic"), table


def test_flat_role_row_is_byte_identical(fixture_root: Path):
    table, _unmapped = build_agent_table(
        {"platforms": []},
        fixture_root,
        active_set=_active_set("developer", _DOMAIN_ROLE),
    )

    assert "| `developer` | `developer.md` | 1-generic |" in table


def test_platform_role_reports_its_own_layer(fixture_root: Path):
    table, _unmapped = build_agent_table(
        {"platforms": ["claude"]},
        fixture_root,
        active_set=_active_set("backend-reviewer"),
    )

    rows = _rows(table)
    assert rows["backend-reviewer"] == ("claude-backend-reviewer.md", "2-platform"), table
