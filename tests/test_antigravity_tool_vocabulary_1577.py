"""#1577: Antigravity surface tool vocabulary (profile ``antigravity``).

The Antigravity surface profile maps the Claude template tools onto the
ag-y 1.5.30 registry vocabulary (measured 2026-12-14, evidence
``docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md``)
and restricts the rendered ``tools:`` to the surface allow-list.
Grep/Glob/WebFetch have no effective target name and are dropped by the
allow-list. Native injected tools (define_subagent, send_message,
invoke_subagent) stay covered by the allow-list.

The default Gemini profile (no ``surface-profile``) stays unchanged.

Run: python3 -m pytest tests/test_antigravity_tool_vocabulary_1577.py -q
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
for _path in (str(_REPO_ROOT / "scripts"),):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from lib.log import SyncLog  # noqa: E402
from lib.provider_transform import transform_agent_content_for_provider  # noqa: E402
from lib.providers import (  # noqa: E402
    load_provider_capabilities,
    load_providers_config,
)
from lib.surface_view import apply_tool_allowlist, resolve_dispatch_view  # noqa: E402

_PROVIDER = "Gemini"
_CAPS = load_provider_capabilities(_REPO_ROOT)

# User decision 2026-12-14: 8 mapping targets + 3 native allow-list names
# (invoke_subagent is both an Agent target and a native dispatch tool).
_AGY_MAP = {
    "Read": "view_file",
    "Write": "write_file",
    "Edit": "edit_file",
    "Bash": "run_command",
    "TodoWrite": "manage_task",
    "WebSearch": "search_web",
    "AskUserQuestion": "ask_question",
    "Agent": "invoke_subagent",
}
_NATIVE_TOOLS = ("define_subagent", "send_message", "invoke_subagent")
_AGY_ALLOWLIST = (
    "view_file",
    "write_file",
    "edit_file",
    "run_command",
    "manage_task",
    "search_web",
    "ask_question",
    "invoke_subagent",
    "send_message",
    "define_subagent",
)
_DEPRECATED = {
    "grep_search",
    "multi_replace_file_content",
    "read_url_content",
    "list_dir",
    "find_by_name",
    "notebook_edit",
    "ask_permission",
}
_CLAUDE_TOKENS = {
    "Read",
    "Write",
    "Edit",
    "Glob",
    "Grep",
    "Bash",
    "TodoWrite",
    "AskUserQuestion",
    "WebFetch",
    "WebSearch",
    "Agent",
}

_SYNTHETIC_AGENT = (
    "---\n"
    "name: template-developer\n"
    'version: "0.1.0"\n'
    "description: synthetic\n"
    "tools:\n"
    + "".join(f"  - {token}\n" for token in (
        "Read", "Write", "Edit", "Glob", "Grep", "Bash",
        "WebFetch", "WebSearch", "TodoWrite", "AskUserQuestion", "Agent",
    ))
    + "---\n\nBody.\n"
)
_DEFAULT_TOOLS = [
    "view_file",
    "replace_file_content",
    "Edit",
    "Glob",
    "grep_search",
    "run_command",
    "WebFetch",
    "WebSearch",
    "AskUserQuestion",
]
_AGY_SYNTHETIC_TOOLS = [
    "view_file",
    "write_file",
    "edit_file",
    "run_command",
    "search_web",
    "manage_task",
    "ask_question",
    "invoke_subagent",
]


def _select(profile: str | None) -> dict:
    if profile is None:
        return {}
    return {"provider-options": {_PROVIDER: {"surface-profile": profile}}}


def _registry(profile: str | None = "antigravity") -> dict:
    return load_providers_config(_REPO_ROOT, _select(profile))


def _antigravity_transform() -> dict:
    return _registry("antigravity")[_PROVIDER]["agent-transform"]


def _render(
    content: str,
    *,
    role: str = "developer",
    profile: str | None = "antigravity",
    provider_config: dict | None = None,
    tmp_path: Path | None = None,
) -> tuple[str, SyncLog]:
    project_config = _select(profile)
    registry = (
        provider_config
        if provider_config is not None
        else load_providers_config(_REPO_ROOT, project_config)
    )
    log = SyncLog()
    root = tmp_path or _REPO_ROOT
    target = root / ".agents" / "agents" / f"{role}.md"
    text = transform_agent_content_for_provider(
        content,
        _PROVIDER,
        role,
        role,
        "desc",
        "1-generic/orchestrator.md@0.1.0",
        project_config,
        _REPO_ROOT,
        root,
        target,
        registry,
        log,
        provider_capabilities=_CAPS,
    )
    return text, log


def _template(role: str) -> str:
    return (_REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(encoding="utf-8")


def _tool_names(text: str) -> list:
    frontmatter = text.split("---", 2)[1]
    tools = yaml.safe_load(frontmatter).get("tools")
    if isinstance(tools, dict):
        return list(tools)
    return list(tools or [])


def _native_tools_outside_allowlist(allowlist: object, native) -> list:
    allowed = set(allowlist) if isinstance(allowlist, list) else set()
    return sorted(set(native) - allowed)


# ---------------------------------------------------------------------------
# Config contract
# ---------------------------------------------------------------------------

def test_effective_antigravity_map_and_allowlist() -> None:
    transform = _antigravity_transform()
    assert transform["tool-name-map"] == _AGY_MAP
    allowlist = transform["tool-allowlist"]
    assert isinstance(allowlist, list)
    assert set(allowlist) == set(_AGY_ALLOWLIST)
    assert len(allowlist) == len(_AGY_ALLOWLIST)


def test_antigravity_allowlist_has_no_deprecated_names() -> None:
    allowlist = _antigravity_transform()["tool-allowlist"]
    assert isinstance(allowlist, list)
    assert set(allowlist).isdisjoint(_DEPRECATED), sorted(set(allowlist) & _DEPRECATED)
    assert not any("*" in item for item in allowlist)


def test_antigravity_allowlist_covers_native_tools() -> None:
    allowlist = _antigravity_transform()["tool-allowlist"]
    dispatch = resolve_dispatch_view(
        _PROVIDER, _select("antigravity"), _registry("antigravity"), _CAPS,
    )["dispatch_tool"]
    capabilities = {
        *_CAPS[_PROVIDER].get("native_agent_tools", []),
        *_CAPS[_PROVIDER].get("worker_control_tools", []),
        *([dispatch] if dispatch else []),
        *_NATIVE_TOOLS,
    }
    assert _native_tools_outside_allowlist(allowlist, capabilities) == []
    missing = [name for name in _NATIVE_TOOLS if name not in allowlist]
    assert missing == []
    kept, dropped = apply_tool_allowlist(list(_NATIVE_TOOLS), allowlist)
    assert kept == list(_NATIVE_TOOLS) and dropped == []


def test_native_allowlist_negative_probe() -> None:
    allowlist = _antigravity_transform()["tool-allowlist"]
    assert isinstance(allowlist, list)
    incomplete = [name for name in allowlist if name != "invoke_subagent"]
    assert _native_tools_outside_allowlist(incomplete, _NATIVE_TOOLS) == ["invoke_subagent"]
    with pytest.raises(AssertionError):
        assert _native_tools_outside_allowlist(incomplete, _NATIVE_TOOLS) == []

    registry = copy.deepcopy(_registry("antigravity"))
    registry[_PROVIDER]["agent-transform"]["tool-allowlist"] = incomplete
    text, _log = _render(
        _template("orchestrator"),
        role="orchestrator",
        provider_config=registry,
    )
    assert "invoke_subagent" not in _tool_names(text)


# ---------------------------------------------------------------------------
# Render contract
# ---------------------------------------------------------------------------

def test_antigravity_render_has_no_claude_tokens() -> None:
    text, _log = _render(_SYNTHETIC_AGENT, role="developer")
    tools = _tool_names(text)
    assert tools == _AGY_SYNTHETIC_TOOLS
    assert set(tools).isdisjoint(_CLAUDE_TOKENS)
    for forbidden in ("grep_search", "Glob", "Grep", "web_fetch", "web_search", "WebFetch"):
        assert forbidden not in tools
    assert set(tools).isdisjoint(_DEPRECATED)


def test_antigravity_orchestrator_keeps_native_tools() -> None:
    text, _log = _render(_template("orchestrator"), role="orchestrator")
    tools = _tool_names(text)
    assert tools.count("invoke_subagent") == 1
    assert tools.count("send_message") == 1
    assert set(tools).isdisjoint(_CLAUDE_TOKENS)
    assert "TodoWrite" not in tools and "AskUserQuestion" not in tools
    assert "manage_task" in tools and "ask_question" in tools
    assert "define_subagent" in text  # registration body note stays


def test_antigravity_all_generic_agents_render_within_allowlist() -> None:
    allowlist = set(_antigravity_transform()["tool-allowlist"])
    checked = 0
    for path in sorted((_REPO_ROOT / "agents" / "1-generic").glob("*.md")):
        content = path.read_text(encoding="utf-8")
        if not content.startswith("---\n"):
            continue
        parsed = yaml.safe_load(content.split("---", 2)[1])
        if not isinstance(parsed, dict) or not parsed.get("tools"):
            continue
        text, _log = _render(content, role=path.stem)
        tools = _tool_names(text)
        assert set(tools) <= allowlist, (path.name, sorted(set(tools) - allowlist))
        assert set(tools).isdisjoint(_CLAUDE_TOKENS), (path.name, sorted(set(tools) & _CLAUDE_TOKENS))
        checked += 1
    assert checked > 0


# ---------------------------------------------------------------------------
# Default identity (no profile -> no opt-in)
# ---------------------------------------------------------------------------

def test_default_render_unchanged_without_profile() -> None:
    transform = _registry(None)[_PROVIDER]["agent-transform"]
    assert "tool-allowlist" not in transform
    assert transform["tool-name-map"] == {
        "Read": "view_file",
        "Write": "replace_file_content",
        "Grep": "grep_search",
        "Bash": "run_command",
    }

    text, _log = _render(_SYNTHETIC_AGENT, role="developer", profile=None)
    assert _tool_names(text) == _DEFAULT_TOOLS

    developer, _log = _render(_template("developer"), role="developer", profile=None)
    default_tools = _tool_names(developer)
    assert {"Edit", "Glob"} <= set(default_tools)
    # #1784: TodoWrite is silently dropped for Gemini (no Gemini todo tool).
    assert "TodoWrite" not in default_tools
