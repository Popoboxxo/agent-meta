"""#1411 (IC-1411, ADR-B): surface profiles ``gemini-cli`` / ``antigravity``.

SPEC-harness-compat-wave-2026-11-30, OF-1 = B: a project selects a profile via
``provider-options.Gemini.surface-profile``; without the key the output stays
byte-identical (legacy mixed state, AC-1411-0/-6). Precedence per value:
profile override > provider file > provider-block default; an explicit
``null`` unsets, a missing key inherits. One resolver
(``lib.surface_view``), no provider-name branch (AC-1411-5).

Renders run only in pytest ``tmp_path`` (isolation procedure (a), plan Task 6).

Run: python -m pytest tests/test_gemini_profiles.py -q
"""
from __future__ import annotations

import ast
import copy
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
from lib import providers as providers_lib  # noqa: E402
from lib import surface_view  # noqa: E402
from lib.consistency.surface_profiles import (  # noqa: E402
    CHECK_SURFACE_PROFILE,
    check_surface_profiles,
)
from lib.frontmatter import load_provider_tools_config  # noqa: E402
from lib.providers import (  # noqa: E402
    load_provider_capabilities,
    load_providers_config,
    validate_provider_registry,
)
from lib.surface_view import (  # noqa: E402
    UnknownSurfaceProfile,
    resolve_surface_view,
)

_PROVIDER = "Gemini"
_PROFILES = ("gemini-cli", "antigravity")


def _select(profile) -> dict:
    return {"provider-options": {_PROVIDER: {"surface-profile": profile}}}


def _raw_registry() -> dict:
    doc = yaml.safe_load((_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8"))
    return doc["providers"]


def _view(config: dict) -> dict:
    return resolve_surface_view(
        _PROVIDER, config, load_providers_config(_REPO_ROOT, config),
        load_provider_tools_config(_REPO_ROOT), load_provider_capabilities(_REPO_ROOT))


# --------------------------------------------------------------------------
# Registry data + schema
# --------------------------------------------------------------------------

def test_gemini_declares_both_profiles():
    profiles = _raw_registry()[_PROVIDER]["surface-profiles"]
    assert tuple(profiles) == _PROFILES


def test_profile_agent_discovery_coupling():
    profiles = _raw_registry()[_PROVIDER]["surface-profiles"]
    assert profiles["antigravity"]["agent-discovery"] is True
    assert profiles["gemini-cli"]["agent-discovery"] is False


def test_gemini_cli_profile_unsets_dispatch_tool():
    """Spec rev 3.6 (#1395 option A): gemini-cli carries an explicit null."""
    profile = _raw_registry()[_PROVIDER]["surface-profiles"]["gemini-cli"]
    assert "dispatch_tool" in profile and profile["dispatch_tool"] is None


def test_registry_with_profiles_passes_provider_entry_schema():
    assert validate_provider_registry(_REPO_ROOT, document={"providers": _raw_registry()}) == []


def test_provider_entry_schema_rejects_unknown_profile_key():
    registry = copy.deepcopy(_raw_registry())
    registry[_PROVIDER]["surface-profiles"]["antigravity"]["no-such-key"] = 1
    messages = validate_provider_registry(_REPO_ROOT, document={"providers": registry})
    assert any("no-such-key" in message for message in messages), messages


def test_project_schema_enum_matches_declared_profiles():
    schema = json.loads((_REPO_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
    option = schema["properties"]["provider-options"]["properties"][_PROVIDER]["properties"]["surface-profile"]
    assert option["type"] == ["string", "null"]
    # null = no selection (runtime: selected_surface_profile -> None).
    assert option["enum"] == [*_raw_registry()[_PROVIDER]["surface-profiles"], None]


def test_project_schema_accepts_and_rejects_profile():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((_REPO_ROOT / "config" / "project-config.schema.json").read_text(encoding="utf-8"))
    base = {"project": {"name": "t", "prefix": "t", "short": "t"}, "ai-providers": [_PROVIDER]}
    for profile in (*_PROFILES, None):
        jsonschema.validate({**base, **_select(profile)}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({**base, **_select("nope")}, schema)


# --------------------------------------------------------------------------
# AC-1411-0 / AC-1411-6: unknown -> error, absent -> unchanged
# --------------------------------------------------------------------------

def test_unknown_profile_is_an_error():
    with pytest.raises(UnknownSurfaceProfile, match="nope"):
        load_providers_config(_REPO_ROOT, _select("nope"))
    with pytest.raises(UnknownSurfaceProfile):
        _view(_select(""))


@pytest.mark.parametrize("config", [{}, {"provider-options": {_PROVIDER: {}}}, _select(None)])
def test_absent_selection_leaves_registry_untouched(config, monkeypatch):
    with_hook = load_providers_config(_REPO_ROOT, config)
    monkeypatch.setattr(providers_lib, "apply_surface_profiles", lambda registry, _cfg: registry)
    without_hook = load_providers_config(_REPO_ROOT, config)
    assert with_hook == without_hook


def test_default_view_keeps_legacy_values():
    view = _view({})
    raw = _raw_registry()[_PROVIDER]
    tools = load_provider_tools_config(_REPO_ROOT)
    assert view["surface-profile"] is None
    assert view["agent-discovery"] is False
    assert view["agents_dir"] == raw["agents_dir"]
    assert view["skills_dir"] == raw["skills_dir"]
    assert view["mcp-config"]["committed-file"] == raw["mcp-config"]["committed-file"]
    assert view["bash_tool_name"] == raw["bash_tool_name"]
    assert view["terminal_tool"] == tools["terminal_tool"][_PROVIDER]
    assert view["tool-name-map"] == raw["agent-transform"]["tool-name-map"]
    assert view["dispatch_tool"] is None


def test_unknown_profile_fails_the_sync(tmp_path):
    project = tmp_path / "unknown"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        f"ai-providers:\n- {_PROVIDER}\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        "  AGENT_META_REPO: example/agent-meta\n"
        f"provider-options:\n  {_PROVIDER}:\n    surface-profile: nope\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = matrix._run_sync(project, "--init")
    assert result.returncode != 0
    assert "nope" in result.stdout + result.stderr
    assert not (project / ".gemini" / "agents").exists()


# --------------------------------------------------------------------------
# AC-1411-1 / AC-1411-2: profile paths (resolved view + real render)
# --------------------------------------------------------------------------

def test_view_paths_per_profile():
    antigravity = _view(_select("antigravity"))
    assert antigravity["agent-discovery"] is True
    assert antigravity["agents_dir"] == ".agents/agents"
    assert antigravity["skills_dir"] == ".agents/skills"
    assert antigravity["mcp-config"]["committed-file"] == ".agents/mcp_config.json"
    assert antigravity["mcp-config"]["format"] == "antigravity-mcp-json"
    cli = _view(_select("gemini-cli"))
    assert cli["agent-discovery"] is False
    assert cli["agents_dir"] == ".gemini/agents"
    assert cli["skills_dir"] == ".gemini/skills"
    assert cli["mcp-config"]["committed-file"] == ".gemini/settings.json"


def _render(root: Path, name: str, profile: str) -> Path:
    project = root / name
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        'agent-meta-version: "2.0.0-beta.1"\n'
        f"ai-providers:\n- {_PROVIDER}\n"
        "dod-preset: rapid-prototyping\n"
        "variables:\n  PROJECT_NAME: matrix\n  PROJECT_PREFIX: mx\n"
        "  AGENT_META_REPO: example/agent-meta\n"
        f"provider-options:\n  {_PROVIDER}:\n    surface-profile: {profile}\n"
        # One active MCP server so the MCP document of the surface is written.
        "plugins:\n  playwright:\n    enabled: true\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = matrix._run_sync(project, "--init")
    assert result.returncode == 0, f"{profile}: sync failed\n{result.stdout[-1500:]}\n{result.stderr[-1500:]}"
    return project


@pytest.fixture(scope="module")
def rendered_profiles(tmp_path_factory):
    root = tmp_path_factory.mktemp("t1411")
    return {profile: _render(root, profile, profile) for profile in _PROFILES}


def test_antigravity_profile_renders_discovery_surface(rendered_profiles):
    project = rendered_profiles["antigravity"]
    agents = sorted((project / ".agents" / "agents").glob("*.md"))
    assert agents, "no agents under .agents/agents"
    assert not (project / ".gemini" / "agents").exists()
    mcp = json.loads((project / ".agents" / "mcp_config.json").read_text(encoding="utf-8"))
    assert "playwright" in mcp.get("mcpServers", {})
    settings = project / ".gemini" / "settings.json"
    if settings.is_file():
        assert "playwright" not in json.loads(settings.read_text(encoding="utf-8")).get("mcpServers", {})


def test_gemini_cli_profile_renders_cli_surface(rendered_profiles):
    project = rendered_profiles["gemini-cli"]
    assert sorted((project / ".gemini" / "agents").glob("*.md"))
    assert not (project / ".agents" / "agents").exists()
    settings = json.loads((project / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    assert "playwright" in settings.get("mcpServers", {})
    assert not (project / ".agents" / "mcp_config.json").exists()


def test_gemini_cli_profile_view_exposes_settings_hook_target():
    """#1430 PR C: the selected profile overlays the settings.json hook target
    onto the registry entry (the shared overlay definition, surface_view)."""
    entry = surface_view.effective_entry(_raw_registry()[_PROVIDER], "gemini-cli")
    assert entry["hook_protocol"] == "gemini-cli-settings-json"
    assert entry["hooks_dir"] == ".gemini/hooks"
    assert "hooks_config_file" not in entry
    assert entry["hook-command-anchor"] == "${GEMINI_PROJECT_DIR}"
    assert entry["hook_event_map"] == {
        "PreToolUse": "BeforeTool",
        "PostToolUse": "AfterTool",
        "Stop": "AfterAgent",
    }


def test_gemini_cli_profile_render_registers_hooks_in_settings_json(rendered_profiles):
    """#1430 PR C: under gemini-cli the hook scripts go to .gemini/hooks and the
    registration into the event-keyed hooks block of .gemini/settings.json --
    the Antigravity artifact is not created at all."""
    project = rendered_profiles["gemini-cli"]
    assert (project / ".gemini" / "hooks" / "orchestrator-guard.sh").is_file()
    assert (project / ".gemini" / "hooks" / "gemini-cli-json-adapter.sh").is_file()
    settings = json.loads((project / ".gemini" / "settings.json").read_text(encoding="utf-8"))
    commands = [
        handler["command"]
        for entry in settings["hooks"]["BeforeTool"]
        for handler in entry["hooks"]
    ]
    assert any(
        "gemini-cli-json-adapter.sh orchestrator-guard.sh" in command
        for command in commands
    ), commands
    assert not (project / ".agents" / "hooks.json").exists()


# Golden of .agents/hooks.json for the fixed synthetic hook set the render
# produces (orchestrator-guard + repo-containment, both enabled_by_default,
# both PreToolUse). AC-1430-8: the antigravity surface stays byte-identical.
_ANTIGRAVITY_HOOKS_GOLDEN = """\
{
  "_agent-meta": {
    "managed": "agent-meta managed \u2014 do not edit manually"
  },
  "orchestrator-guard": {
    "PreToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "bash ./hooks/antigravity-json-adapter.sh orchestrator-guard.sh"
          }
        ]
      }
    ]
  },
  "repo-containment": {
    "PreToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "bash ./hooks/antigravity-json-adapter.sh repo-containment.sh"
          }
        ]
      }
    ]
  },
  "subagent-checkpoint": {
    "PostToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "bash ./hooks/antigravity-json-adapter.sh subagent-checkpoint.sh"
          }
        ]
      }
    ]
  }
}
"""


def test_antigravity_profile_render_is_byte_identical(rendered_profiles):
    """AC-1430-8: the antigravity surface and the unprofiled default keep the
    .agents/hooks.json registration byte-for-byte; .gemini/settings.json never
    receives a hook block there (no hash-fixture change is needed)."""
    project = rendered_profiles["antigravity"]
    assert (project / ".agents" / "hooks.json").read_text(
        encoding="utf-8") == _ANTIGRAVITY_HOOKS_GOLDEN
    settings = project / ".gemini" / "settings.json"
    assert settings.is_file()
    assert not json.loads(settings.read_text(encoding="utf-8")).get("hooks")


def test_validate_is_green_with_discovery_profile(rendered_profiles):
    """AC-1411-2: agent-discovery set by the profile passes --validate.

    Only the discovery profile is validated end-to-end (~90 s per run); the
    gemini-cli profile keeps the default surface paths.
    """
    result = matrix._run_sync(rendered_profiles["antigravity"], "--validate")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output[-2500:]
    assert "[surface-profile]" not in output


def test_profiles_render_identical_agent_set(rendered_profiles):
    cli = {p.name for p in (rendered_profiles["gemini-cli"] / ".gemini" / "agents").glob("*.md")}
    ag = {p.name for p in (rendered_profiles["antigravity"] / ".agents" / "agents").glob("*.md")}
    assert cli == ag


def test_gemini_cli_profile_renders_enforced_gate(rendered_profiles):
    """#1680/#1430 PR C: ``gemini-cli`` selects the verified settings.json hook
    contract, so ``runtime-gate-by-surface`` now declares ``hook`` like
    ``antigravity``. The rendered core must carry the enforced CRITICAL GATE
    block, never the advisory one."""
    cli = (rendered_profiles["gemini-cli"] / "AGENTS.md").read_text(encoding="utf-8")
    assert "# CRITICAL GATE" in cli
    assert "Keine Ausnahmen" in cli
    assert "# CRITICAL GATE (advisory)" not in cli

    antigravity = (rendered_profiles["antigravity"] / "AGENTS.md").read_text(encoding="utf-8")
    assert "# CRITICAL GATE" in antigravity
    assert "Keine Ausnahmen" in antigravity
    assert "# CRITICAL GATE (advisory)" not in antigravity


# --------------------------------------------------------------------------
# Precedence + null-unset (synthetic provider, no provider name)
# --------------------------------------------------------------------------

_FIXTURE = "FixtureProvider"


def _fixture_registry() -> dict:
    return {
        _FIXTURE: {
            "agents_dir": ".fx/agents",
            "skills_dir": ".fx/skills",
            "agent-discovery": False,
            "discovery": {"agents_dir": ".fxd/agents", "skills_dir": ".fxd/skills"},
            "bash_tool_name": "block_shell",
            "agent-transform": {"tool-name-map": {"Bash": "block_shell", "Read": "block_read"}},
            "surface-profiles": {
                "inherit": {},
                "override": {
                    "agent-discovery": True,
                    "bash_tool_name": "profile_shell",
                    "terminal_tool": "profile_term",
                    "dispatch_tool": "profile_dispatch",
                    "agent-transform": {"tool-name-map": {"Bash": "profile_shell"}},
                },
                "unset": {"terminal_tool": None, "dispatch_tool": None, "bash_tool_name": None},
            },
        }
    }


_TOOLS = {"terminal_tool": {_FIXTURE: "file_term"}}
_CAPS = {_FIXTURE: {"dispatch_tool": "file_dispatch"}}


def _fixture_view(profile, tools=_TOOLS, caps=_CAPS) -> dict:
    config = {"provider-options": {_FIXTURE: {"surface-profile": profile}}} if profile else {}
    return resolve_surface_view(_FIXTURE, config, _fixture_registry(), tools, caps)


def test_precedence_provider_file_over_block_default():
    view = _fixture_view(None)
    assert view["terminal_tool"] == "file_term"
    assert view["dispatch_tool"] == "file_dispatch"
    assert view["bash_tool_name"] == "block_shell"
    assert _fixture_view(None, tools={})["terminal_tool"] == "block_shell"
    assert _fixture_view(None, caps={})["dispatch_tool"] is None


def test_missing_profile_key_inherits():
    assert _fixture_view("inherit") == {**_fixture_view(None), "surface-profile": "inherit"}


def test_profile_override_wins():
    view = _fixture_view("override")
    assert view["terminal_tool"] == "profile_term"
    assert view["dispatch_tool"] == "profile_dispatch"
    assert view["bash_tool_name"] == "profile_shell"
    assert view["tool-name-map"] == {"Bash": "profile_shell", "Read": "block_read"}
    assert view["agents_dir"] == ".fxd/agents"
    assert view["skills_dir"] == ".fxd/skills"


def test_explicit_null_unsets():
    view = _fixture_view("unset")
    assert view["terminal_tool"] is None
    assert view["dispatch_tool"] is None
    assert view["bash_tool_name"] is None


def test_registry_overlay_skips_view_only_keys_and_removes_nulls():
    registry = _fixture_registry()
    surface_view.apply_surface_profiles(
        registry, {"provider-options": {_FIXTURE: {"surface-profile": "override"}}})
    entry = registry[_FIXTURE]
    assert entry["agent-discovery"] is True
    assert entry["bash_tool_name"] == "profile_shell"
    assert "terminal_tool" not in entry and "dispatch_tool" not in entry
    registry = _fixture_registry()
    surface_view.apply_surface_profiles(
        registry, {"provider-options": {_FIXTURE: {"surface-profile": "unset"}}})
    assert "bash_tool_name" not in registry[_FIXTURE]


def test_overlay_is_idempotent_for_the_view():
    config = {"provider-options": {_FIXTURE: {"surface-profile": "override"}}}
    overlaid = surface_view.apply_surface_profiles(_fixture_registry(), config)
    assert resolve_surface_view(_FIXTURE, config, overlaid, _TOOLS, _CAPS) == _fixture_view("override")


# --------------------------------------------------------------------------
# --validate profile consistency
# --------------------------------------------------------------------------

def test_real_config_profiles_are_consistent():
    for config in ({}, _select("gemini-cli"), _select("antigravity")):
        registry = load_providers_config(_REPO_ROOT, config)
        assert check_surface_profiles(config, registry) == []


def test_consistency_flags_malformed_profile_and_missing_discovery():
    registry = _fixture_registry()
    registry[_FIXTURE]["surface-profiles"]["broken"] = ["not", "a", "map"]
    del registry[_FIXTURE]["discovery"]
    findings = check_surface_profiles({}, registry)
    messages = " | ".join(f.message for f in findings)
    assert {f.check for f in findings} == {CHECK_SURFACE_PROFILE}
    assert "broken" in messages and "override" in messages, messages
    assert all(f.severity.value == "ERROR" for f in findings)


@pytest.mark.parametrize("key, value", [
    ("agents_dir", ".fx2/agents"), ("rules_dir", ".fx2/rules"),
    ("skills_dir", ".fx2/skills"), ("mcp-config", {"committed-file": ".fx2/mcp.json"}),
])
def test_consistency_flags_discovery_profile_with_top_level_paths(key, value):
    """F2: with agent-discovery: true the discovery map overrides top-level paths."""
    registry = _fixture_registry()
    registry[_FIXTURE]["discovery"].update(
        {"rules_dir": ".fxd/rules", "mcp-config": {"committed-file": ".fxd/mcp.json"}})
    assert check_surface_profiles({}, registry) == []
    registry[_FIXTURE]["surface-profiles"]["override"][key] = value
    findings = check_surface_profiles({}, registry)
    assert len(findings) == 1, [f.message for f in findings]
    assert key in findings[0].message and findings[0].severity.value == "ERROR"


def test_consistency_flags_explicit_option_conflicting_with_profile():
    config = {"provider-options": {_FIXTURE: {"surface-profile": "override", "agent-discovery": False}}}
    findings = check_surface_profiles(config, _fixture_registry())
    assert len(findings) == 1 and "agent-discovery" in findings[0].message


def test_consistency_reports_unknown_selection_as_finding():
    config = {"provider-options": {_FIXTURE: {"surface-profile": "nope"}}}
    findings = check_surface_profiles(config, _fixture_registry())
    assert len(findings) == 1 and "nope" in findings[0].message


# --------------------------------------------------------------------------
# AC-1411-3 / AC-1411-5
# --------------------------------------------------------------------------

def test_capability_comments_reference_1411_not_854():
    caps = yaml.safe_load((_REPO_ROOT / "config" / "provider-capabilities.yaml").read_text(encoding="utf-8"))
    notes = " ".join(caps["capabilities"][_PROVIDER]["special_notes"])
    assert "#1411" in notes and "#854" not in notes
    assert "#854" not in _gemini_block_comments()
    assert any("#1411" in line for line in _gemini_block_comments().splitlines())


def _gemini_block_comments() -> str:
    """Comment lines of the Gemini entry in ai-providers.yaml (2-space provider keys)."""
    lines = (_REPO_ROOT / "config" / "ai-providers.yaml").read_text(encoding="utf-8").splitlines()
    start = lines.index(f"  {_PROVIDER}:")
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("  ") and not lines[i].startswith("   ")
                and not lines[i].lstrip().startswith("#")), len(lines))
    return "\n".join(line for line in lines[start:end] if line.lstrip().startswith("#"))


@pytest.mark.parametrize("module", [
    "scripts/lib/surface_view.py",
    "scripts/lib/consistency/surface_profiles.py",
])
def test_resolver_has_no_provider_or_profile_literals(module):
    names = set(_raw_registry()) | set(_PROFILES)
    tree = ast.parse((_REPO_ROOT / module).read_text(encoding="utf-8"))
    docstrings = {
        id(node.body[0].value) for node in ast.walk(tree)
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
        and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
    }
    literals = {
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings
    }
    assert not literals & names, sorted(literals & names)
