"""``extends`` resolution parity between ``agent_sync`` and ``subagent_permissions``.

Spec ``docs/specs/2026-12-13-domain-subfolders-820-spec.md`` IC-5 / AC-8 (#820).

``extends:`` holds a path relative to ``agents/`` (``1-generic/<role>.md`` or
``1-generic/<domain>/<role>.md``) and is resolved by joining, not by stem, so a
domain subpath works without touching the composition semantics.

Historic defect K5: ``subagent_permissions._source_declares_tools`` joined the
value against ``agent_meta_root`` *without* ``agents/``, so
``1-generic/<role>.md`` never resolved, the ``if base_path.exists()`` branch was
dead code and the tool composition silently never happened. Every expected
behaviour below is asserted against the shared resolver
``discovery.resolve_extends_path`` and cross-checked against the other two
readers (``agent_sync`` composition, ``consistency.frontmatter`` findings).

Cases:
1. flat bases resolve below ``agents/``;
2. ``<domain>/<role>`` bases resolve identically;
3. ``agent_sync`` and ``subagent_permissions`` resolve the same value to the
   same path, and the composition is live (base tools are inherited);
4. a missing base stays a reported state (``frontmatter.extends-not-found``),
   never a silent skip;
5. traversal raises ``ValueError`` and never reads a file outside ``agents/``;
6. every ``extends`` override in ``agents/2-platform`` ends up with an explicit
   effective tool set (own or inherited, R6 mitigation).

Run: python3 -m pytest tests/test_extends_nested_parity.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.agent_sync import _compose_role_content  # noqa: E402
from lib.consistency.frontmatter import _check_extends  # noqa: E402
from lib.consistency.report import Severity  # noqa: E402
from lib.discovery import resolve_extends_path  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.subagent_permissions import (  # noqa: E402
    _source_declares_tools,
    role_declares_tools,
)

_DOMAIN = "knowledge"
_ROLE = "knowledge-ingestor"
_DOMAIN_EXTENDS = f"1-generic/{_DOMAIN}/{_ROLE}.md"
_FLAT_EXTENDS = "1-generic/developer.md"
_PLATFORM = "agent-meta"
_OVERRIDE_REL = Path("agents/2-platform") / f"{_PLATFORM}-{_ROLE}.md"

#: Base tool that only the domain base declares — proves the composition ran.
_INHERITED_TOOL = "WebFetch"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _base_template(role: str, tools: str) -> str:
    return f"---\nname: {role}\nversion: \"1.0.0\"\ntools: {tools}\n---\n\n# {role}\n"


def _fixture_root(root: Path) -> Path:
    """Minimal agent-meta tree: one flat role, one domain role, one override."""
    _write(root / "agents/1-generic/developer.md", _base_template("developer", "[Read]"))
    _write(
        root / "agents/1-generic" / _DOMAIN / f"{_ROLE}.md",
        _base_template(_ROLE, f"[Read, {_INHERITED_TOOL}]"),
    )
    # The override deliberately declares no ``tools:``: it must inherit them.
    _write(
        root / _OVERRIDE_REL,
        f"---\nname: {_ROLE}\nextends: \"{_DOMAIN_EXTENDS}\"\n---\n\n# {_ROLE} override\n",
    )
    return root


# ---------------------------------------------------------------------------
# 1 + 2: resolver contract
# ---------------------------------------------------------------------------

def test_flat_extends_resolves_below_agents_dir(tmp_path):
    root = _fixture_root(tmp_path)

    resolved = resolve_extends_path(root, _FLAT_EXTENDS)

    assert resolved == root / "agents" / "1-generic" / "developer.md"
    assert resolved.is_file(), "flat base must be found below agents/, not at the root"


def test_domain_extends_resolves_below_agents_dir(tmp_path):
    root = _fixture_root(tmp_path)

    resolved = resolve_extends_path(root, _DOMAIN_EXTENDS)

    assert resolved == root / "agents" / "1-generic" / _DOMAIN / f"{_ROLE}.md"
    assert resolved.is_file(), "domain subpath base must resolve like a flat one"


# ---------------------------------------------------------------------------
# 3: parity with agent_sync + live composition (K5)
# ---------------------------------------------------------------------------

def test_composition_is_live_for_domain_base(tmp_path):
    root = _fixture_root(tmp_path)

    assert _source_declares_tools(root / _OVERRIDE_REL, root) is True
    assert role_declares_tools(_ROLE, root, [_PLATFORM]) is True


def test_agent_sync_and_subagent_permissions_resolve_the_same_path(tmp_path):
    root = _fixture_root(tmp_path)
    override = root / _OVERRIDE_REL

    composed, _can_spawn, _rel, _version, _description = _compose_role_content(
        override,
        "Claude",
        "fixture",
        root,
        root,
        root / ".claude" / "agents" / f"{_ROLE}.md",
        SyncLog(),
    )

    # agent_sync joins ``agent_meta_root / AGENTS_DIR / extends`` — the shared
    # resolver must produce exactly that path (IC-5, one resolver for all readers).
    agent_sync_path = root / "agents" / _DOMAIN_EXTENDS
    assert resolve_extends_path(root, _DOMAIN_EXTENDS) == agent_sync_path
    assert agent_sync_path.is_file()

    # Both readers see the base tools: agent_sync through the composed text,
    # subagent_permissions through the (now reachable) composition branch.
    assert _INHERITED_TOOL in composed
    assert _source_declares_tools(override, root) is True


# ---------------------------------------------------------------------------
# 4: missing base is reported, never a silent skip
# ---------------------------------------------------------------------------

def test_missing_base_is_reported_by_the_consistency_scanner(tmp_path):
    root = _fixture_root(tmp_path)
    missing = f"1-generic/{_DOMAIN}/gone.md"

    resolved = resolve_extends_path(root, missing)

    # Existence is the caller's check — resolution itself must not invent a file.
    assert resolved == root / "agents" / missing
    assert not resolved.exists()

    findings = _check_extends(missing, "agents/2-platform/agent-meta-dangling.md", root)

    assert [f.check for f in findings] == ["frontmatter.extends-not-found"]
    assert findings[0].severity is Severity.ERROR
    assert f"agents/{missing}" in findings[0].message


def test_missing_base_does_not_silently_inherit_tools(tmp_path):
    root = _fixture_root(tmp_path)
    dangling = _write(
        root / "agents/2-platform/agent-meta-dangling.md",
        "---\nname: dangling\nextends: \"1-generic/knowledge/gone.md\"\n---\n\n# dangling\n",
    )

    # No base, no own declaration: the role must look tool-less (the strict
    # validator then names it) instead of pretending to have a tool set.
    assert _source_declares_tools(dangling, root) is False


# ---------------------------------------------------------------------------
# 5: traversal
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "value",
    ["../etc/passwd", "1-generic/../../etc/passwd", "/etc/passwd", "1-generic\\developer.md", ""],
)
def test_traversal_or_invalid_value_raises_value_error(tmp_path, value):
    root = _fixture_root(tmp_path)

    with pytest.raises(ValueError):
        resolve_extends_path(root, value)


def test_traversal_extends_is_not_composed(tmp_path):
    root = _fixture_root(tmp_path)
    escaping = _write(
        root / "agents/2-platform/agent-meta-escaping.md",
        "---\nname: escaping\nextends: \"../etc/passwd\"\n---\n\n# escaping\n",
    )

    # The read layer stays non-exiting and builds no path outside ``agents/``;
    # the traversal itself is the scanner's finding, not an inherited tool set.
    assert _source_declares_tools(escaping, root) is False


# ---------------------------------------------------------------------------
# 6: the 2-platform ``extends`` overrides end up with a real tool set (R6)
# ---------------------------------------------------------------------------

def test_platform_extends_overrides_yield_an_effective_tool_set():
    overrides = sorted(
        p
        for p in (REPO_ROOT / "agents" / "2-platform").glob("*.md")
        if "\nextends:" in p.read_text(encoding="utf-8")
    )
    assert len(overrides) == 10, "expected the 10 documented extends overrides"

    tool_less = [p.name for p in overrides if not _source_declares_tools(p, REPO_ROOT)]

    # A now-live composition must not leave an override without any tool
    # declaration; whether it is explicit or inherited is asserted per file in
    # ``EXTENDS_AUDIT`` (#820 R6).
    assert tool_less == [], f"overrides without an effective tool set: {tool_less}"
