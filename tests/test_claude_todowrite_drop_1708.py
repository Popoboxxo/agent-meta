"""Issue #1708: Claude agents must not render TodoWrite.

TodoWrite is no longer provided by default in current Claude Code. The
canonical template tool stays in frontmatter, but the Claude agent-transform
drops it (capability/data-driven) and the Claude tool allow-list (sourced
tool list, checked like Gemini surfaces) forbids it in rendered output.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.active_set import compute_active_set
from lib.frontmatter import parse_frontmatter_text
from lib.log import SyncLog
from lib.provider_transform import _apply_tool_name_map, transform_agent_content_for_provider
from lib.providers import load_provider_capabilities, load_providers_config

_PROVIDER = "Claude"
_PC = load_providers_config(REPO_ROOT)
_CAPS = load_provider_capabilities(REPO_ROOT)
_ORCH_TEMPLATE = (REPO_ROOT / "agents" / "1-generic" / "orchestrator.md").read_text(encoding="utf-8")
_DEFAULT_CONFIG = {
    "agent-meta-version": "2.0.0-beta.1",
    "ai-providers": [_PROVIDER],
    "dod-preset": "rapid-prototyping",
    "variables": {"PROJECT_NAME": "agent-meta", "PROJECT_PREFIX": "am"},
}


def _active():
    return compute_active_set(_DEFAULT_CONFIG, REPO_ROOT, REPO_ROOT, warn_sink=[])


def _render_orchestrator():
    log = SyncLog()
    out = transform_agent_content_for_provider(
        _ORCH_TEMPLATE, _PROVIDER, "orchestrator", "orchestrator",
        "desc", "1-generic/orchestrator.md@0", _DEFAULT_CONFIG,
        REPO_ROOT, REPO_ROOT, REPO_ROOT / ".claude" / "agents" / "orchestrator.md",
        _PC, log, active_set=_active(), provider_capabilities=_CAPS,
    )
    return out, log


def test_tool_name_map_drop_sentinel_is_generic():
    # null/false/__DROP__ drop; real mappings still apply; unknown passes through.
    assert _apply_tool_name_map(["TodoWrite", "Agent", "Read"], {"TodoWrite": "__DROP__"}) == ["Agent", "Read"]
    assert _apply_tool_name_map(["TodoWrite", "Read"], {"TodoWrite": None}) == ["Read"]
    assert _apply_tool_name_map(["TodoWrite", "Read"], {"TodoWrite": False}) == ["Read"]
    assert _apply_tool_name_map(["Read"], {"Read": "read_file"}) == ["read_file"]


def test_claude_config_drops_todowrite_and_declares_allowlist():
    transform = _PC[_PROVIDER]["agent-transform"]
    assert transform["tool-name-map"].get("TodoWrite") == "__DROP__"
    allow = transform.get("tool-allowlist")
    assert isinstance(allow, list)
    assert "TodoWrite" not in allow
    # Sourced Claude tool names remain allowed.
    for name in ("Read", "Write", "Edit", "Bash", "Agent", "AskUserQuestion"):
        assert name in allow
    assert "mcp__*" in allow


def test_rendered_claude_orchestrator_has_no_todowrite():
    out, _log = _render_orchestrator()
    fm = parse_frontmatter_text(out)
    tools = fm.get("tools") or []
    assert "TodoWrite" not in tools
    assert "Agent" in tools
    # Prose is capability-neutral (no hard TodoWrite instruction).
    assert "**TodoWrite**" not in out
