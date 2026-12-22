"""#1416 9b/9c/9e (IC-1416): Gemini MCP entry shape, skills path, tool vocabulary.

* 9b (AC-1416-2): the MCP format entry flag ``mcp-entry.omit-type: true``
  (``config/ai-providers.yaml``, Gemini ``mcp-config``) drops the ``type`` key
  of stdio entries -- ``gemini-settings`` stdio entries carry only
  ``command``/``args``/``env``. Remote entries keep the format's URL shape.
  The Antigravity discovery document (``.agents/mcp_config.json``) keeps its
  stdio ``type`` (explicit ``omit-type: false``) and follows the agy 1.5.30
  remote contract (#1578: ``url``, no ``type``).
  Data-driven: no format or provider name decides it.
* 9c (AC-1416-1) is deferred (orchestrator option C): ``.agents/skills`` is
  Codex's skills_dir and 4/23 SKILL.md bodies differ per provider; Gemini's
  ``skills_dir`` stays ``.gemini/skills``.
* 9e (AC-1416-3): the ``gemini-cli`` surface profile maps the template tools to
  the Gemini CLI vocabulary (``TodoWrite -> write_todos``) and declares
  ``agent-transform.tool-allowlist``; unmapped names are not passed through and
  ``--validate`` reports a rendered name outside the allow-list
  (``surface-tool-unmapped``, ERROR). The default profile has no allow-list and
  renders unchanged (OF-1 = B, default flip after #860); a fresh ``--init``
  project materializes ``surface-profile: gemini-cli`` (#1680).

Renders run only in pytest ``tmp_path`` (isolation procedure (a), plan Task 6).

Run: python -m pytest tests/test_gemini_surface_1416.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
for _path in (str(_TESTS_DIR), str(_REPO_ROOT / "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_ac01_render_identity as matrix  # noqa: E402
from lib import mcp_provider_config  # noqa: E402
from lib.consistency.surface_tool_names import (  # noqa: E402
    CHECK_SURFACE_TOOL_UNMAPPED,
    check_surface_tool_names,
)
from lib.log import SyncLog  # noqa: E402
from lib.mcp_provider_config import _build_mcp_entries, generate_provider_configs  # noqa: E402
from lib.providers import load_providers_config  # noqa: E402
from lib.sync_pipeline import resolve_discovery_paths  # noqa: E402
from lib.surface_view import apply_tool_allowlist  # noqa: E402

_PROVIDER = "Gemini"
_REGISTRATION_MARKER = "define_subagent"


def _select(profile) -> dict:
    return {"provider-options": {_PROVIDER: {"surface-profile": profile}}}


def _registry(config: dict | None = None) -> dict:
    return load_providers_config(_REPO_ROOT, config or {})


def _raw_entry() -> dict:
    raw = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    return raw["providers"][_PROVIDER]


# ---------------------------------------------------------------------------
# 9b -- MCP entry shape (AC-1416-2)
# ---------------------------------------------------------------------------

_STDIO = {"type": "stdio", "command": "npx", "args": ["-y", "srv"], "env": {"TOKEN": "{{SRV_TOKEN}}"}}
_SSE = {"type": "sse", "url": "https://example.test/sse", "headers": {"X-Key": "{{SRV_KEY}}"}}


def _entries(fmt: str, mcp_entry, conn: dict) -> dict:
    registry = {"srv": {"connection": conn}}
    return _build_mcp_entries(["srv"], registry, None, fmt=fmt, provider=_PROVIDER, mcp_entry=mcp_entry)


def test_gemini_mcp_format_entry_sets_omit_type():
    """9b data: the Gemini MCP format entry carries the flag; other providers do not."""
    registry = _registry()
    assert registry[_PROVIDER]["mcp-config"]["format"] == "gemini-settings"
    assert registry[_PROVIDER]["mcp-config"].get("mcp-entry") == {"omit-type": True}
    for provider, entry in registry.items():
        if provider == _PROVIDER or not isinstance(entry, dict):
            continue
        mcp_cfg = entry.get("mcp-config") or {}
        assert not (mcp_cfg.get("mcp-entry") or {}).get("omit-type"), provider


def test_gemini_settings_stdio_entry_is_golden():
    """AC-1416-2: stdio = only command/args/env (golden)."""
    assert _entries("gemini-settings", {"omit-type": True}, _STDIO) == {
        "srv": {"command": "npx", "args": ["-y", "srv"], "env": {"TOKEN": "${SRV_TOKEN}"}},
    }


def test_gemini_settings_remote_entry_keeps_format_shape():
    """Remote: `url` + `type: sse` stays (gemini-cli MCPServerConfig.type is 'sse'|'http')."""
    assert _entries("gemini-settings", {"omit-type": True}, _SSE) == {
        "srv": {"type": "sse", "url": "https://example.test/sse", "headers": {"X-Key": "${SRV_KEY}"}},
    }


def test_omit_type_default_false_keeps_type():
    """Without the flag every format keeps its `type` key (byte-identical default)."""
    for fmt in ("gemini-settings", "claude-settings", "antigravity-mcp-json"):
        assert _entries(fmt, None, _STDIO)["srv"]["type"] == "stdio", fmt
        assert _entries(fmt, {}, _STDIO)["srv"]["type"] == "stdio", fmt


def test_omit_type_is_format_agnostic():
    """The flag, not the format/provider name, decides (no name branch)."""
    entry = _entries("claude-settings", {"omit-type": True}, _STDIO)["srv"]
    assert "type" not in entry and entry["command"] == "npx"


def test_generate_provider_configs_writes_golden_gemini_settings(tmp_path, monkeypatch):
    """AC-1416-2 end to end: `.gemini/settings.json` mcpServers golden."""
    registry = {"srv": {"connection": dict(_STDIO)}, "remote": {"connection": dict(_SSE)}}
    monkeypatch.setattr(mcp_provider_config, "load_mcp_registry", lambda *a, **k: registry)
    monkeypatch.setattr(mcp_provider_config, "resolve_active_mcp_servers",
                        lambda *a, **k: ["srv", "remote"])
    generate_provider_configs(_REPO_ROOT, tmp_path, {}, _registry(), SyncLog(), False, _PROVIDER)
    written = json.loads((tmp_path / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    assert written["mcpServers"] == {
        "srv": {"command": "npx", "args": ["-y", "srv"], "env": {"TOKEN": "${SRV_TOKEN}"}},
        "remote": {"type": "sse", "url": "https://example.test/sse", "headers": {"X-Key": "${SRV_KEY}"}},
    }


def test_antigravity_mcp_document_keeps_type(tmp_path, monkeypatch):
    """F1: omit-type must not leak through the discovery overlay (AC-1416-6)."""
    registry = {"srv": {"connection": dict(_STDIO)}}
    monkeypatch.setattr(mcp_provider_config, "load_mcp_registry", lambda *a, **k: registry)
    monkeypatch.setattr(mcp_provider_config, "resolve_active_mcp_servers", lambda *a, **k: ["srv"])
    entry = resolve_discovery_paths(_registry(_select("antigravity"))[_PROVIDER])
    assert entry["mcp-config"]["format"] == "antigravity-mcp-json"
    generate_provider_configs(_REPO_ROOT, tmp_path, {}, {_PROVIDER: entry}, SyncLog(), False, _PROVIDER)
    written = json.loads((tmp_path / ".agents" / "mcp_config.json").read_text(encoding="utf-8"))
    assert written["mcpServers"]["srv"]["type"] == "stdio"
    for profile in (None, "gemini-cli"):
        cli = resolve_discovery_paths(_registry(_select(profile) if profile else {})[_PROVIDER])
        assert cli["mcp-config"]["mcp-entry"] == {"omit-type": True}, profile


# ---------------------------------------------------------------------------
# 9e -- tool vocabulary per surface (AC-1416-3)
# ---------------------------------------------------------------------------

# gemini-cli main 60f8082b / v0.71.1 (retrieved 2026-12-01):
# packages/core/src/tools/definitions/base-declarations.ts + tool-names.ts.
_CLI_MAP = {
    "Read": "read_file", "Write": "write_file", "Edit": "replace", "Glob": "glob",
    "Grep": "grep_search", "Bash": "run_shell_command", "WebFetch": "web_fetch",
    "WebSearch": "google_web_search", "TodoWrite": "write_todos",
    "AskUserQuestion": "ask_user",
}


def test_gemini_cli_profile_vocabulary_data():
    transform = _registry(_select("gemini-cli"))[_PROVIDER]["agent-transform"]
    assert transform["tool-name-map"] == _CLI_MAP
    assert set(_CLI_MAP.values()) <= set(transform["tool-allowlist"])
    assert "body-note" not in transform  # CLI auto-loads .gemini/agents (no define_subagent)


# #1577 (agy 1.5.30, measured 2026-12-14): Antigravity vocabulary + allow-list.
_AGY_ALLOWLIST = {
    "view_file", "write_file", "edit_file", "run_command", "manage_task",
    "search_web", "ask_question", "invoke_subagent", "send_message", "define_subagent",
}


def test_default_has_no_allowlist_and_antigravity_is_restricted():
    """Default (OF-1 = B) stays permissive; Antigravity is restricted (#1577)."""
    assert "tool-allowlist" not in _registry()[_PROVIDER]["agent-transform"]
    assert _registry()[_PROVIDER]["agent-transform"]["body-note"] == "gemini-registration"
    allowlist = _registry(_select("antigravity"))[_PROVIDER]["agent-transform"]["tool-allowlist"]
    assert isinstance(allowlist, list)
    assert set(allowlist) == _AGY_ALLOWLIST


def test_antigravity_block_references_measurement():
    text = (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8")
    block = text.split("      antigravity:", 1)[1].split("    context_file:", 1)[0]
    assert "no tool-allowlist until a live probe" not in block
    assert "docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md" in block
    assert "2026-12-14" in block
    transform = block.split("agent-transform:", 1)[1]
    assert "Grep: null" in transform
    assert not any(
        line.split(":", 1)[1].strip() in {"grep_search", "multi_replace_file_content"}
        for line in transform.splitlines() if ":" in line
    )
    assert "UNVERIFIED" in block and "#860" in block  # other axes stay marked


def test_apply_tool_allowlist_drops_unmapped():
    kept, dropped = apply_tool_allowlist(["read_file", "Glob", "send_message", "write_todos"],
                                         ["read_file", "write_todos", "mcp_*"])
    assert kept == ["read_file", "write_todos"] and dropped == ["Glob", "send_message"]
    assert apply_tool_allowlist(["x", "mcp_srv_t"], ["mcp_*"]) == (["mcp_srv_t"], ["x"])
    assert apply_tool_allowlist(["x"], None) == (["x"], [])


def _synthetic_registry(allowlist, tool_map) -> dict:
    return {"Fixture": {"agents_dir": ".fx/agents", "agent_ext": ".md",
                        "agent-transform": {"tool-allowlist": allowlist, "tool-name-map": tool_map}}}


def _write_agent(project: Path, tools: list) -> None:
    agents = project / ".fx" / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "dev.md").write_text(
        "---\nname: dev\ndescription: d\ntools:\n" + "".join(f"- {t}\n" for t in tools) + "---\nbody\n",
        encoding="utf-8")


def test_check_reports_rendered_unmapped_tool(tmp_path):
    registry = _synthetic_registry(["read_file", "write_todos"], {"Read": "read_file"})
    config = {"ai-providers": ["Fixture"]}
    _write_agent(tmp_path, ["read_file", "TodoWrite"])
    findings = check_surface_tool_names(tmp_path, config, registry)
    assert [(f.severity.name, f.check, f.file) for f in findings] == [
        ("ERROR", CHECK_SURFACE_TOOL_UNMAPPED, ".fx/agents/dev.md")]
    assert "TodoWrite" in findings[0].message
    _write_agent(tmp_path, ["read_file", "write_todos"])
    assert check_surface_tool_names(tmp_path, config, registry) == []


def test_check_reports_map_value_outside_allowlist(tmp_path):
    registry = _synthetic_registry(["read_file"], {"Read": "read_file", "Grep": "grep_search"})
    findings = check_surface_tool_names(tmp_path, {"ai-providers": ["Fixture"]}, registry)
    assert [(f.check, f.file) for f in findings] == [
        (CHECK_SURFACE_TOOL_UNMAPPED, "config/ai-providers.yaml")]
    assert "grep_search" in findings[0].message


def test_check_skips_providers_without_allowlist(tmp_path):
    registry = {"Fixture": {"agents_dir": ".fx/agents", "agent-transform": {"tool-name-map": {}}}}
    _write_agent(tmp_path, ["Anything"])
    assert check_surface_tool_names(tmp_path, {"ai-providers": ["Fixture"]}, registry) == []


def test_real_registry_profiles_are_consistent(tmp_path):
    """Every declared profile's map values lie in its allow-list (real config)."""
    for profile in (None, "gemini-cli", "antigravity"):
        config = {"ai-providers": [_PROVIDER], **(_select(profile) if profile else {})}
        assert check_surface_tool_names(tmp_path, config, _registry(), _registry(config)) == [], profile


def test_surface_tool_module_has_no_provider_names():
    source = (_REPO_ROOT / "scripts" / "lib" / "consistency" / "surface_tool_names.py").read_text(
        encoding="utf-8")
    for literal in ('"Gemini"', "'Gemini'", '"gemini-cli"', '"antigravity"', "provider =="):
        assert literal not in source, literal


# ---------------------------------------------------------------------------
# Real renders (tmp_path; 2 syncs + 1 --validate)
# ---------------------------------------------------------------------------

def _make(root: Path, name: str, profile: str | None) -> Path:
    project = root / name
    (project / ".meta-config").mkdir(parents=True)
    option = f"provider-options:\n  {_PROVIDER}:\n    surface-profile: {profile}\n" if profile else ""
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        f"ai-providers:\n- {_PROVIDER}\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        f"  AGENT_META_REPO: example/agent-meta\n{option}",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = matrix._run_sync(project, "--init")
    assert result.returncode == 0, f"{name}: sync failed\n{result.stdout[-1500:]}\n{result.stderr[-1500:]}"
    return project


@pytest.fixture(scope="module")
def projects(tmp_path_factory):
    root = tmp_path_factory.mktemp("t1416")
    return {
        "default": _make(root, "default", None),
        "gemini-cli": _make(root, "gemini-cli", "gemini-cli"),
    }


def _frontmatter(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8").split("---", 2)[1])


def test_render_materialized_default_uses_gemini_cli_profile(projects):
    """#1680: fresh ``--init`` materializes ``surface-profile: gemini-cli``, so
    the default render uses the CLI vocabulary and drops the registration note."""
    orchestrator = projects["default"] / ".gemini" / "agents" / "orchestrator.md"
    tools = _frontmatter(orchestrator)["tools"]
    assert "write_todos" in tools and "TodoWrite" not in tools
    assert _REGISTRATION_MARKER not in orchestrator.read_text(encoding="utf-8")
    config = yaml.safe_load(
        (projects["default"] / ".meta-config" / "project.yaml").read_text(encoding="utf-8"))
    assert config["provider-options"][_PROVIDER]["surface-profile"] == "gemini-cli"


def test_render_gemini_cli_tools_within_allowlist(projects):
    """AC-1416-3: every rendered `tools:` entry lies in the surface allow-list."""
    allowlist = set(_registry(_select("gemini-cli"))[_PROVIDER]["agent-transform"]["tool-allowlist"])
    agents = sorted((projects["gemini-cli"] / ".gemini" / "agents").glob("*.md"))
    assert agents
    for agent in agents:
        tools = _frontmatter(agent).get("tools") or []
        assert set(tools) <= allowlist, (agent.name, sorted(set(tools) - allowlist))
        assert _REGISTRATION_MARKER not in agent.read_text(encoding="utf-8"), agent.name
    orchestrator = _frontmatter(projects["gemini-cli"] / ".gemini" / "agents" / "orchestrator.md")
    assert "write_todos" in orchestrator["tools"] and "TodoWrite" not in orchestrator["tools"]
    assert orchestrator.get("model") == "inherit"


def test_validate_fails_on_unmapped_rendered_tool(projects):
    """AC-1416-3: `--validate` exits non-zero on an unmapped name (only that file)."""
    project = projects["gemini-cli"]
    agent = project / ".gemini" / "agents" / "developer.md"
    text = agent.read_text(encoding="utf-8")
    agent.write_text(text.replace("tools:\n", "tools:\n- TodoWrite\n", 1), encoding="utf-8")
    result = matrix._run_sync(project, "--validate")
    output = result.stdout + result.stderr
    assert result.returncode != 0, output[-2000:]
    lines = [line for line in output.splitlines() if f"{CHECK_SURFACE_TOOL_UNMAPPED}:" in line]
    assert len(lines) == 1, lines
    assert ".gemini/agents/developer.md" in lines[0] and "'TodoWrite'" in lines[0], lines
