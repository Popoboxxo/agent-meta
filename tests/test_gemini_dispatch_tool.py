"""#1395 (IC-1395, spec rev 3.6 option A): Gemini dispatch tool per surface profile.

* profile ``antigravity``: the primary role gets ``invoke_subagent`` in
  ``tools:`` (UNVERIFIED / [LIVE-OFFEN] until #860); other roles do not;
* profile ``gemini-cli`` and the default profile: NO dispatch tool injected;
  ``--validate`` prints the informational hint "Main-Session dispatcht" for the
  selected ``gemini-cli`` profile only (no finding, exit code unchanged);
* the injection is data-driven (``agent-transform.native-dispatch-tool: inject``
  + resolved ``dispatch_tool``), never a provider-name branch.

Renders run only in pytest ``tmp_path`` (isolation procedure (a), plan Task 6).

Run: python -m pytest tests/test_gemini_dispatch_tool.py -q
"""
from __future__ import annotations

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
from lib.consistency.dispatch_tool_contract import dispatch_hint_lines  # noqa: E402
from lib.frontmatter import load_provider_tools_config  # noqa: E402
from lib.providers import load_provider_capabilities, load_providers_config  # noqa: E402
from lib.surface_view import resolve_surface_view  # noqa: E402

_PROVIDER = "Gemini"
_DISPATCH = "invoke_subagent"
_HINT = "Main-Session dispatcht"


def _select(profile) -> dict:
    return {"provider-options": {_PROVIDER: {"surface-profile": profile}}}


def _render(root: Path, name: str, profile: str | None) -> tuple:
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
    return project, result


@pytest.fixture(scope="module")
def renders(tmp_path_factory):
    root = tmp_path_factory.mktemp("t1395")
    return {
        "default": _render(root, "default", None),
        "gemini-cli": _render(root, "gemini-cli", "gemini-cli"),
        "antigravity": _render(root, "antigravity", "antigravity"),
    }


@pytest.fixture(scope="module")
def projects(renders):
    return {name: project for name, (project, _result) in renders.items()}


def _tools(project: Path, agents_dir: str, role: str) -> list:
    text = (project / agents_dir / f"{role}.md").read_text(encoding="utf-8")
    frontmatter = yaml.safe_load(text.split("---", 2)[1])
    tools = frontmatter.get("tools")
    assert isinstance(tools, list), f"{role}: tools is {tools!r}"
    return tools


# --- AC-1395-1 / -2 / -5: profile antigravity -------------------------------

def test_antigravity_orchestrator_gets_the_dispatch_tool(projects):
    tools = _tools(projects["antigravity"], ".agents/agents", "orchestrator")
    assert tools.count(_DISPATCH) == 1
    # The injected name keeps the order of the template tools (appended last).
    assert tools[-1] == _DISPATCH


def test_antigravity_non_primary_roles_get_no_dispatch_tool(projects):
    for role in ("developer", "tester"):
        assert _DISPATCH not in _tools(projects["antigravity"], ".agents/agents", role)


def test_antigravity_render_has_no_unknown_tool_warning(renders):
    project, result = renders["antigravity"]
    needle = f"tool '{_DISPATCH}' not supported"
    assert needle not in result.stdout + result.stderr
    log = project / "sync.log"
    assert log.is_file()
    assert needle not in log.read_text(encoding="utf-8")


# --- AC-1395-3 / -6: default and gemini-cli stay without a dispatch tool ----

def test_default_and_gemini_cli_orchestrator_have_no_dispatch_tool(projects):
    for tool in (_DISPATCH, "invoke_agent"):
        assert tool not in _tools(projects["default"], ".gemini/agents", "orchestrator")
        assert tool not in _tools(projects["gemini-cli"], ".gemini/agents", "orchestrator")


def test_gemini_cli_orchestrator_tools_use_the_cli_vocabulary(projects):
    """#1416 9e supersedes the former default == gemini-cli identity pin: the
    `gemini-cli` tools are the default tools translated to the CLI vocabulary,
    minus the documented unmappable names, and still without a dispatch tool."""
    default_map = load_providers_config(_REPO_ROOT)[_PROVIDER]["agent-transform"]["tool-name-map"]
    cli = load_providers_config(_REPO_ROOT, _select("gemini-cli"))[_PROVIDER]["agent-transform"]
    to_claude = {value: key for key, value in default_map.items()}
    default = _tools(projects["default"], ".gemini/agents", "orchestrator")
    mapped = [cli["tool-name-map"].get(to_claude.get(t, t), to_claude.get(t, t)) for t in default]
    allow = set(cli["tool-allowlist"])
    assert {t for t in mapped if t not in allow} == {"send_message"}  # Antigravity-only
    assert _tools(projects["gemini-cli"], ".gemini/agents", "orchestrator") == [
        t for t in mapped if t in allow]


# --- hint "Main-Session dispatcht" (spec rev 3.6, AC-1395-6) ----------------

def _hint_lines(config: dict) -> list:
    registry = load_providers_config(_REPO_ROOT)
    return dispatch_hint_lines(config, registry)


def test_hint_only_for_selected_gemini_cli_profile():
    lines = _hint_lines({"ai-providers": [_PROVIDER], **_select("gemini-cli")})
    assert len(lines) == 1 and _HINT in lines[0] and _PROVIDER in lines[0]
    assert _hint_lines({"ai-providers": [_PROVIDER], **_select("antigravity")}) == []
    assert _hint_lines({"ai-providers": [_PROVIDER]}) == []
    assert _hint_lines({"ai-providers": [_PROVIDER], **_select(None)}) == []


def test_hint_ignores_inactive_provider_and_unknown_profile():
    assert _hint_lines({"ai-providers": ["Claude"], **_select("gemini-cli")}) == []
    assert _hint_lines({"ai-providers": [_PROVIDER], **_select("nope")}) == []


def test_view_sees_the_selected_profile():
    """Review F3/F4: view reads the overlaid registry; dispatch_tool is view-only."""
    def view(profile):
        config = _select(profile) if profile else {}
        return resolve_surface_view(
            _PROVIDER, config, load_providers_config(_REPO_ROOT, config),
            load_provider_tools_config(_REPO_ROOT), load_provider_capabilities(_REPO_ROOT))
    assert view("antigravity")["native-dispatch-tool"] == "inject"
    assert view("antigravity")["dispatch_tool"] == _DISPATCH
    assert view("gemini-cli")["native-dispatch-tool"] is None
    assert view("gemini-cli")["dispatch_tool"] is None
    assert view(None)["native-dispatch-tool"] is None
    assert view(None)["dispatch_tool"] is None


def test_whitelist_contains_dispatch_tool_and_default_registry_is_unchanged():
    tools = load_provider_tools_config(_REPO_ROOT)
    assert _DISPATCH in tools["gemini"]
    assert "native-dispatch-tool" not in (load_providers_config(_REPO_ROOT)[_PROVIDER]["agent-transform"])


def test_validate_prints_hint_for_gemini_cli_only(projects):
    cli = matrix._run_sync(projects["gemini-cli"], "--validate")
    default = matrix._run_sync(projects["default"], "--validate")
    cli_out, default_out = cli.stdout + cli.stderr, default.stdout + default.stderr
    assert _HINT in cli_out
    assert _HINT not in default_out
    # #1430 PR C: both surfaces pin the hook-target severity behaviour. The
    # selected gemini-cli profile is now consistent (it reads the hooks it
    # registers), so no ERROR appears and --validate keeps exit 0. The default
    # surface (no profile selection) still inherits the Antigravity protocol
    # while naming the gemini-cli product -> WARNING, which never changes the
    # exit code.
    assert "[ERR] [hook-target]" not in cli_out, cli_out[-1500:]
    assert cli.returncode == 0
    assert "[WRN] [hook-target]" in default_out, default_out[-1500:]
    assert default.returncode == 0
    assert "fanout.dispatch-tool-missing" not in cli_out + default_out
