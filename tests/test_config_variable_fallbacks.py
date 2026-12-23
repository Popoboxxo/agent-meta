"""Regression tests for build_variables() placeholder fallbacks.

PROJECT_CONTEXT, ARCHITECTURE and DEV_COMMANDS used to only ever be set by
the interactive `sync.py --setup` wizard (scripts/lib/setup.py), with no
fallback anywhere in the normal sync path. Any project whose
.meta-config/project.yaml was hand-written or predates these variables (or
simply never ran the wizard) got a literal unsubstituted `{{VAR}}` in every
template referencing them -- found live via agent-meta-test's sandbox sync
(agents/1-generic/openscad-developer.md's "Dev environment:" line).
"""

import subprocess
import sys
from pathlib import Path

import yaml

from scripts.lib.config import (
    build_variables,
    fill_defaults,
    strip_inactive_conditional_blocks,
)
from scripts.lib.log import SyncLog

# The real leaking set for a minimal hand-written project (issue #733),
# established empirically by syncing a config with only
# `project.name/prefix + ai-providers + roles: [developer]`: the five
# language variables plus PROJECT_GOAL / PROJECT_LANGUAGES / CODE_CONVENTIONS.
LEAKING_VARIABLES = (
    "COMMUNICATION_LANGUAGE",
    "USER_INPUT_LANGUAGE",
    "DOCS_LANGUAGE",
    "INTERNAL_DOCS_LANGUAGE",
    "CODE_LANGUAGE",
    "PROJECT_GOAL",
    "PROJECT_LANGUAGES",
    "CODE_CONVENTIONS",
)


def _minimal_config() -> dict:
    return {
        "project": {"name": "smoke-test", "prefix": "sm"},
        "ai-providers": ["Claude"],
        "roles": ["developer"],
    }


def test_project_context_falls_back_to_project_description():
    repo_root = Path(__file__).resolve().parents[1]
    config = {"variables": {"PROJECT_DESCRIPTION": "A test project."}}
    variables, _ = build_variables(config, repo_root)
    assert variables["PROJECT_CONTEXT"] == "A test project."


def test_architecture_and_dev_commands_default_to_empty_string_not_missing():
    repo_root = Path(__file__).resolve().parents[1]
    config = {}
    variables, _ = build_variables(config, repo_root)
    # Must be present (so substitute() never leaves {{ARCHITECTURE}}/
    # {{DEV_COMMANDS}} in generated output) -- empty is fine, missing is not.
    assert variables.get("ARCHITECTURE") == ""
    assert variables.get("DEV_COMMANDS") == ""


def test_explicit_project_context_wins_over_fallback():
    repo_root = Path(__file__).resolve().parents[1]
    config = {"variables": {
        "PROJECT_DESCRIPTION": "fallback text",
        "PROJECT_CONTEXT": "explicit text",
    }}
    variables, _ = build_variables(config, repo_root)
    assert variables["PROJECT_CONTEXT"] == "explicit text"


# ---------------------------------------------------------------------------
# Issue #733: the eight variables that leaked into generated rules/personas
# ---------------------------------------------------------------------------

def test_minimal_project_resolves_all_leaking_variables():
    """Every leaking variable must be present (so substitute() leaves no
    literal ``{{VAR}}`` behind) without any explicit ``variables:`` entry."""
    repo_root = Path(__file__).resolve().parents[1]
    variables, _ = build_variables(_minimal_config(), repo_root)
    missing = [v for v in LEAKING_VARIABLES if v not in variables]
    assert missing == [], f"still unresolved for a minimal project: {missing}"


def test_language_fallbacks_match_framework_conventions():
    """The language rule must stay usable, not render empty -- defaults mirror
    the framework's own Sprachregeln table (AGENTS.md)."""
    repo_root = Path(__file__).resolve().parents[1]
    variables, _ = build_variables(_minimal_config(), repo_root)
    assert variables["COMMUNICATION_LANGUAGE"] == "Deutsch"
    assert variables["USER_INPUT_LANGUAGE"] == "Deutsch"
    assert variables["DOCS_LANGUAGE"] == "Englisch"
    assert variables["INTERNAL_DOCS_LANGUAGE"] == "Deutsch"
    assert variables["CODE_LANGUAGE"] == "Englisch"


def test_explicit_variable_wins_over_fallback():
    repo_root = Path(__file__).resolve().parents[1]
    config = _minimal_config()
    config["variables"] = {"CODE_LANGUAGE": "Français", "PROJECT_LANGUAGES": "Rust"}
    variables, _ = build_variables(config, repo_root)
    assert variables["CODE_LANGUAGE"] == "Français"
    assert variables["PROJECT_LANGUAGES"] == "Rust"


def test_project_goal_still_prefers_description_over_empty_fallback():
    repo_root = Path(__file__).resolve().parents[1]
    config = _minimal_config()
    config["variables"] = {"PROJECT_DESCRIPTION": "A test project."}
    variables, _ = build_variables(config, repo_root)
    assert variables["PROJECT_GOAL"] == "A test project."


# ---------------------------------------------------------------------------
# Issue #1517: variables rendered by the always-generated metadata partial
# ---------------------------------------------------------------------------

# The exact five variables the issue measured (1x each) in AGENTS.md of a
# minimal project (one provider, two roles, no optional variables).
METADATA_LEAKING_VARIABLES = (
    "PLATFORM",
    "BUILD_COMMAND",
    "DEV_STACK_RELOAD",
    "ENTRY_POINT_PATTERN",
    "KEY_PATTERNS",
)


def _render_project_metadata(variables: dict) -> str:
    """Render the real partial that produces the AGENTS.md header."""
    from scripts.lib.context_templates.builder import TemplateBuilder

    partials = Path(__file__).resolve().parents[1] / "templates" / "context" / "partials"
    return TemplateBuilder(partials).build("project-metadata", variables)


def _minimal_metadata_variables(repo_root: Path, mode: str) -> dict:
    config = _minimal_config()
    config["context_file"] = {"mode": mode}
    variables, _ = build_variables(config, repo_root)
    return variables


def test_minimal_project_resolves_metadata_variables():
    """#1517: an absent key survives as a literal ``{{VAR}}`` (D3(a) grace),
    so every token the metadata partial renders must be present."""
    repo_root = Path(__file__).resolve().parents[1]
    variables, _ = build_variables(_minimal_config(), repo_root)
    missing = [v for v in METADATA_LEAKING_VARIABLES if v not in variables]
    assert missing == [], f"still unresolved for a minimal project: {missing}"


def test_minimal_project_metadata_partial_has_no_literal_tokens():
    """The rendered AGENTS.md header carries no literal token for the five."""
    repo_root = Path(__file__).resolve().parents[1]
    for mode in ("compact", "full"):
        rendered = _render_project_metadata(_minimal_metadata_variables(repo_root, mode))
        for var in METADATA_LEAKING_VARIABLES:
            assert "{{" + var + "}}" not in rendered, f"{mode}: {{{{{var}}}}}"


def test_explicit_metadata_variables_win_and_render():
    """Positive control (issue #1517): explicit values still resolve verbatim."""
    repo_root = Path(__file__).resolve().parents[1]
    values = {
        "PLATFORM": "web",
        "BUILD_COMMAND": "make build",
        "DEV_STACK_RELOAD": "make reload",
        "ENTRY_POINT_PATTERN": "src/main.py",
        "KEY_PATTERNS": "- src/**",
    }
    config = _minimal_config()
    config["variables"] = dict(values)
    variables, _ = build_variables(config, repo_root)
    rendered = _render_project_metadata(variables)
    for var, value in values.items():
        assert variables[var] == value
        assert value in rendered, var


# ---------------------------------------------------------------------------
# Issue #737: --fill-defaults must populate the schema-required project.short
# ---------------------------------------------------------------------------

def test_fill_defaults_populates_project_short_from_name(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    config_path = tmp_path / "project.yaml"
    config_path.write_text(
        "project:\n  name: smoke-test\n  prefix: sm\n", encoding="utf-8"
    )

    fill_defaults(config_path, repo_root, SyncLog(), dry_run=False)

    reloaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert reloaded["project"]["short"] == "smoke-test"


def test_fill_defaults_falls_back_to_prefix_without_name(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    config_path = tmp_path / "project.yaml"
    config_path.write_text("project:\n  prefix: sm\n", encoding="utf-8")

    fill_defaults(config_path, repo_root, SyncLog(), dry_run=False)

    reloaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert reloaded["project"]["short"] == "sm"


def test_fill_defaults_keeps_explicit_project_short(tmp_path):
    repo_root = Path(__file__).resolve().parents[1]
    config_path = tmp_path / "project.yaml"
    config_path.write_text(
        "project:\n  name: smoke-test\n  prefix: sm\n  short: custom\n",
        encoding="utf-8",
    )

    fill_defaults(config_path, repo_root, SyncLog(), dry_run=False)

    reloaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert reloaded["project"]["short"] == "custom"


def test_fill_defaults_project_short_is_reported(tmp_path):
    """The derived field must appear in the AUTO-FILL log, not silently."""
    repo_root = Path(__file__).resolve().parents[1]
    config_path = tmp_path / "project.yaml"
    config_path.write_text(
        "project:\n  name: smoke-test\n  prefix: sm\n", encoding="utf-8"
    )
    log = SyncLog()

    fill_defaults(config_path, repo_root, log, dry_run=False)

    assert any("project.short" in entry for entry in log.actions)


def test_gate_conditional_blocks_stripped():
    """AC-06: the three runtime-gate tier blocks are mutually exclusive.

    Exactly the active ``GATE_*`` block survives; the two inactive ones are
    removed by ``strip_inactive_conditional_blocks``.
    """
    template = (
        "start\n"
        "{{#if GATE_ENFORCED}}\nENFORCED\n{{/if}}\n"
        "{{#if GATE_PARTIAL}}\nPARTIAL\n{{/if}}\n"
        "{{#if GATE_ADVISORY}}\nADVISORY\n{{/if}}\n"
        "end\n"
    )
    rendered = strip_inactive_conditional_blocks(
        template,
        {"GATE_ENFORCED": "false", "GATE_PARTIAL": "true", "GATE_ADVISORY": "false"},
    )
    assert "PARTIAL" in rendered
    assert "ENFORCED" not in rendered
    assert "ADVISORY" not in rendered

    advisory = strip_inactive_conditional_blocks(
        template,
        {"GATE_ENFORCED": "false", "GATE_PARTIAL": "false", "GATE_ADVISORY": "true"},
    )
    assert "ADVISORY" in advisory
    assert "ENFORCED" not in advisory
    assert "PARTIAL" not in advisory


# ---------------------------------------------------------------------------
# Issue #1683: minimal hand-written project.yaml with --init sync
# ---------------------------------------------------------------------------

def test_minimal_init_sync_has_no_standard_placeholders(tmp_path):
    """Fresh --init with a minimal config must not leak the standard tokens
    (PROJECT_DESCRIPTION, TEST_COMMAND, TEST_COMMANDS, PIPELINE_DETAIL_BLOCKS,
    RELEASE_CUSTOM_CHECKLIST_BLOCK) or emit placeholder-remains warnings."""
    repo_root = Path(__file__).resolve().parents[1]
    project = tmp_path / "minimal-project"
    (project / ".meta-config").mkdir(parents=True)
    (project / ".meta-config" / "project.yaml").write_text(
        "ai-providers:\n- Claude\n"
        "roles:\n- orchestrator\n- developer\n- tester\n- documenter\n"
        "- agent-meta-manager\n"
        "project:\n  name: minimal-project\n  prefix: mp\n  short: minimal-project\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    result = subprocess.run(
        [sys.executable, str(repo_root / "scripts" / "sync.py"),
         "--config", str(project / ".meta-config" / "project.yaml"), "--init"],
        cwd=project, capture_output=True, text=True, timeout=300,
    )
    assert result.returncode == 0, result.stdout[-1500:] + result.stderr[-1500:]
    output = result.stdout + result.stderr
    assert "not in config — placeholder remains" not in output

    files = [project / "CLAUDE.md", *sorted((project / ".claude" / "agents").glob("*.md"))]
    tokens = (
        "{{PROJECT_DESCRIPTION}}", "{{TEST_COMMAND}}", "{{TEST_COMMANDS}}",
        "{{PIPELINE_DETAIL_BLOCKS}}", "{{RELEASE_CUSTOM_CHECKLIST_BLOCK}}",
    )
    offenders = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if token in text:
                offenders.append(f"{path.relative_to(project)}: {token}")
    assert offenders == []
