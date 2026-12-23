"""Issue #1683: standard placeholders in fresh/minimal configs.

Covers the variable defaults / derivations for PROJECT_DESCRIPTION,
TEST_COMMAND(S), PIPELINE_DETAIL_BLOCKS and RELEASE_CUSTOM_CHECKLIST_BLOCK,
the setup-wizard config builder, the D3(a) grace deadline, and the standalone
render path (no "Variable ... not in config" notices for standard variables).
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from lib.config import build_variables, strip_inactive_conditional_blocks  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.setup import build_setup_config  # noqa: E402
from lib import standalone as standalone_mod  # noqa: E402
from lib.variables import substitute  # noqa: E402

_STANDARD_TOKENS = (
    "PROJECT_DESCRIPTION",
    "TEST_COMMAND",
    "TEST_COMMANDS",
    "PIPELINE_DETAIL_BLOCKS",
    "RELEASE_CUSTOM_CHECKLIST_BLOCK",
)


def _minimal_config() -> dict:
    return {
        "ai-providers": ["Claude"],
        "roles": ["orchestrator", "developer", "tester", "documenter",
                  "agent-meta-manager"],
        "project": {"name": "smoke-test", "prefix": "sm", "short": "smoke-test"},
    }


def test_minimal_config_resolves_standard_placeholder_variables():
    variables, _ = build_variables(_minimal_config(), _REPO_ROOT)
    for key in _STANDARD_TOKENS:
        assert key in variables, f"{key} missing for minimal config"
    assert variables["PROJECT_DESCRIPTION"] == ""
    assert "variables.TEST_COMMAND" in variables["TEST_COMMAND"]
    assert "variables.TEST_COMMANDS" in variables["TEST_COMMANDS"]
    assert variables["PIPELINE_DETAIL_BLOCKS"] == ""
    assert variables["RELEASE_CUSTOM_CHECKLIST_BLOCK"] == ""


def test_setup_config_sets_description_and_both_test_command_aliases():
    config = build_setup_config(
        {"name": "my-proj", "prefix": "mp", "providers": ["Claude"],
         "git_platform": "GitHub"},
        _REPO_ROOT,
    )
    description = config["project"]["description"]
    assert description
    assert config["variables"]["TEST_COMMAND"] == config["variables"]["TEST_COMMANDS"]
    variables, _ = build_variables(config, _REPO_ROOT)
    assert variables["PROJECT_DESCRIPTION"] == description
    assert variables["TEST_COMMAND"] == "bun test"
    assert variables["TEST_COMMANDS"] == "bun test"


def test_test_command_aliases_mirror_each_other_and_explicit_values_win():
    only_singular = _minimal_config()
    only_singular["variables"] = {"TEST_COMMAND": "pytest -q"}
    variables, _ = build_variables(only_singular, _REPO_ROOT)
    assert variables["TEST_COMMAND"] == "pytest -q"
    assert variables["TEST_COMMANDS"] == "pytest -q"

    only_plural = _minimal_config()
    only_plural["variables"] = {"TEST_COMMANDS": "npm test"}
    variables, _ = build_variables(only_plural, _REPO_ROOT)
    assert variables["TEST_COMMAND"] == "npm test"
    assert variables["TEST_COMMANDS"] == "npm test"

    explicit = _minimal_config()
    explicit["project"]["description"] = "from project block"
    explicit["variables"] = {
        "PROJECT_DESCRIPTION": "from variables",
        "TEST_COMMAND": "",
    }
    variables, _ = build_variables(explicit, _REPO_ROOT)
    assert variables["PROJECT_DESCRIPTION"] == "from variables"
    assert variables["TEST_COMMAND"] == ""
    assert variables["TEST_COMMANDS"] == ""


def test_minimal_config_context_metadata_has_no_standard_tokens():
    from lib.context_templates.builder import TemplateBuilder

    variables, _ = build_variables(_minimal_config(), _REPO_ROOT)
    partials = _REPO_ROOT / "templates" / "context" / "partials"
    rendered = TemplateBuilder(partials).build("project-metadata", variables)
    for token in _STANDARD_TOKENS:
        assert "{{" + token + "}}" not in rendered, token
    assert "not configured" in rendered  # TEST_COMMAND marker is visible


def test_grace_deadline_does_not_abort_standard_variables(monkeypatch):
    monkeypatch.setattr(
        "lib.variables._UNRESOLVED_PLACEHOLDER_GRACE_UNTIL", (0, 0, 1))
    variables, _ = build_variables(_minimal_config(), _REPO_ROOT)
    template = " ".join("{{" + key + "}}" for key in _STANDARD_TOKENS)
    log = SyncLog()
    rendered = substitute(template, variables, "probe/minimal.md", log)
    assert "{{" not in rendered
    assert log.warnings == []


def test_minimal_config_templates_render_without_standard_placeholders():
    variables, _ = build_variables(_minimal_config(), _REPO_ROOT)
    log = SyncLog()
    for role in ("tester", "documenter", "orchestrator"):
        text = (_REPO_ROOT / "agents" / "1-generic" / f"{role}.md").read_text(
            encoding="utf-8")
        rendered = substitute(text, variables, f"1-generic/{role}.md", log)
        rendered = strip_inactive_conditional_blocks(rendered, variables, log=log)
        for token in _STANDARD_TOKENS:
            assert "{{" + token + "}}" not in rendered, f"{role}: {token}"
    unresolved_log = [
        w for w in log.warnings if any(f"Variable {key} not in config" in w
                                       for key in _STANDARD_TOKENS)
    ]
    assert unresolved_log == []


def test_standalone_render_emits_no_missing_config_messages(monkeypatch):
    shared = SyncLog()

    class _SharedLog:
        def __new__(cls, *args, **kwargs):
            return shared

    monkeypatch.setattr(standalone_mod, "SyncLog", _SharedLog)
    rendered = standalone_mod.render_all(_REPO_ROOT)
    missing = [w for w in shared.warnings if "not in config" in w]
    assert missing == []
    # The shared block snippets now render their real text (not the safety-net
    # "[OUTPUT_GUARD_BLOCK — not available ...]" placeholder).
    assert "<output-guard>" in rendered["developer"]
    assert "[OUTPUT_GUARD_BLOCK — not available outside a full agent-meta install]" not in rendered["developer"]


def test_standalone_personas_stay_project_neutral():
    """Review finding m2: the full empty-config baseline supplies keys (no
    missing-variable warnings) but must not leak concrete project/framework
    defaults into the project-agnostic standalone personas."""
    rendered = standalone_mod.render_all(
        _REPO_ROOT, roles=("git", "meta-feedback", "orchestrator")
    )
    assert "**Git platform:** GitHub" not in rendered["git"]
    assert "gh issue create --repo Popoboxxo/agent-meta" not in rendered["meta-feedback"]
    assert "**agent-meta repo:** Popoboxxo/agent-meta" not in rendered["meta-feedback"]
    assert "| `accessibility-specialist` | WCAG" not in rendered["orchestrator"]
    assert "Parallel: max 2" not in rendered["orchestrator"]
    assert "FANOUT>2" not in rendered["orchestrator"]
    assert "/home/" not in "".join(rendered.values())
