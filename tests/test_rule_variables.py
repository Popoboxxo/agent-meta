import re
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from lib.config import build_variables  # noqa: E402
from lib.log import SyncLog  # noqa: E402
from lib.variables import strip_inactive_conditional_blocks, substitute  # noqa: E402

RULES_DIR = Path("rules/1-generic")

# Uppercase {{VAR}} tokens only -- conditional markers ({{#if X}}, {{else}},
# {{/if}}) are resolved separately by strip_inactive_conditional_blocks and
# are intentionally not matched here.
_UNRESOLVED_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")

REQUIRED_VARIABLES = {
    "a2a-delegation-gates.md": ["{{A2A_MAX_DEPTH}}", "{{A2A_T_SIZE_LIMIT}}"],
    "commit-conventions.md": ["{{CODE_LANGUAGE}}"],
    "dod-criteria.md": [
        "{{#if DOD_REQ_TRACEABILITY}}",
        "{{#if DOD_TESTS_REQUIRED}}",
        "{{#if DOD_CODEBASE_OVERVIEW}}",
        "{{#if DOD_SECURITY_AUDIT}}",
        "{{#if DOD_AI_SECURITY_REVIEW}}",
        "{{#if DOD_PROMPT_GOVERNANCE}}",
        "{{#if DOD_LIFECYCLE_OWNERSHIP}}"
    ],
    "language.md": [
        "{{COMMUNICATION_LANGUAGE}}",
        "{{USER_INPUT_LANGUAGE}}",
        "{{DOCS_LANGUAGE}}",
        "{{INTERNAL_DOCS_LANGUAGE}}",
        "{{CODE_LANGUAGE}}"
    ],
    "use-orchestrator.md": [
        "{{#if ORCH_MODE_STRICT}}",
        "{{#if ORCH_MODE_ADVISORY}}",
        "{{#if DIRECT_DISPATCH_ENABLED}}",
        "{{DIRECT_DISPATCH_SECTION}}",
        "{{#if ORCH_MODE_MAIN_CHAT}}",
        "{{INTENT_ROUTING_TABLE}}",
        "{{#if NATIVE_EXTENSIONS_ENABLED}}",
        "{{#if NATIVE_EXTENSIONS_WHITELIST_ACTIVE}}",
        "{{NATIVE_EXTENSIONS_WHITELIST_TABLE}}",
        "{{#unless NATIVE_EXTENSIONS_ENABLED}}",
        "{{#unless ORCH_MODE_MAIN_CHAT}}"
    ]
}

def test_rule_variables_present():
    """Ensure that all required variables and placeholders exist in the rule templates."""
    for filename, variables in REQUIRED_VARIABLES.items():
        filepath = RULES_DIR / filename
        assert filepath.exists(), f"Rule file {filename} is missing!"
        
        content = filepath.read_text(encoding="utf-8")
        for var in variables:
            assert var in content, f"Variable/Placeholder '{var}' missing in {filename}"


_PROVIDER_DIRS = (".claude/", ".codex/", ".gemini/", ".opencode/", ".continue/",
                  ".github/")


def test_lifecycle_tasks_rule_has_no_provider_scoped_pending_tasks_placeholder():
    """T8 (inverted, SPEC-shared-skills-1427 §A3.3): the shared rule body names
    no single provider's pending-tasks path.

    The concrete path stays discoverable per provider (context render and the
    native-rules channel keep the provider's own value); the shared *skill*
    body -- which two co-located providers render into one directory -- must not
    interpolate ``{{PENDING_TASKS_FILE}}`` or hardcode a provider path.
    """
    content = (REPO_ROOT / RULES_DIR / "lifecycle-tasks.md").read_text(encoding="utf-8")
    assert "{{PENDING_TASKS_FILE}}" not in content
    for provider_dir in _PROVIDER_DIRS:
        assert provider_dir not in content, provider_dir


def test_no_preset_skill_description_contains_a_provider_path():
    """T7 (§A3.2): a preset ``skill-description`` is emitted into the shared
    ``SKILL.md`` frontmatter for *every* provider, so it must not name one.

    Comment lines in the YAML are not values -- loading the file settles that.
    """
    presets_path = REPO_ROOT / "config" / "rules-presets.yaml"
    presets = yaml.safe_load(presets_path.read_text(encoding="utf-8"))["presets"]
    _provider_path_re = re.compile(
        r"\.(claude|codex|gemini|opencode|continue|github|mammoth|zcode|kimi)"
    )
    offenders = []
    for preset_name, rules in presets.items():
        if not isinstance(rules, dict):
            continue
        for rule_stem, opts in rules.items():
            if not isinstance(opts, dict):
                continue
            value = opts.get("skill-description")
            if isinstance(value, str) and _provider_path_re.search(value):
                offenders.append((preset_name, rule_stem, value))
    assert offenders == [], offenders


def test_rule_placeholders_resolve_in_minimal_project():
    """Issue #733: with only a minimal project.yaml, substituting the
    always-copied rule set must leave no literal ``{{VAR}}`` behind.

    ``--validate`` only scans agent templates, so this is the regression net
    that actually covers ``rules/1-generic/``.
    """
    config = {
        "project": {"name": "smoke-test", "prefix": "sm"},
        "ai-providers": ["Claude"],
        "roles": ["developer"],
    }
    variables, _ = build_variables(config, REPO_ROOT)
    for filename in ("language.md", "commit-conventions.md"):
        filepath = REPO_ROOT / RULES_DIR / filename
        rendered = substitute(
            filepath.read_text(encoding="utf-8"), variables, filename, SyncLog()
        )
        leftovers = _UNRESOLVED_RE.findall(rendered)
        assert leftovers == [], f"{filename} still leaks {leftovers}"


# ---------------------------------------------------------------------------
# #1593 -- exhaustion of the pass limit and orphan cleanup were silent
# ---------------------------------------------------------------------------

def test_pass_limit_exhaustion_is_logged_and_cleaned():
    # 12 nested blocks need 12 passes, but the engine stops after 10: the two
    # remaining levels are removed by the orphan cleanup. Both events used to
    # be silent; with a log they are reported, and the output is unchanged.
    depth = 12
    text = "{{#if ORCH_MODE_STRICT}}" * depth + "x" + "{{/if}}" * depth
    log = SyncLog()
    rendered = strip_inactive_conditional_blocks(
        text, {"ORCH_MODE_STRICT": "true"}, log=log
    )
    assert rendered == "x"
    assert any("pass limit" in w for w in log.warnings)
    assert any("orphaned template markers" in w for w in log.warnings)


def test_orphan_marker_removal_is_logged():
    log = SyncLog()
    rendered = strip_inactive_conditional_blocks(
        "a\n{{/if}}\nb", {"DOD_REQ_TRACEABILITY": "true"}, log=log
    )
    assert rendered == "a\n\nb"
    assert any("orphaned template markers" in w for w in log.warnings)


def test_no_warning_for_balanced_render():
    log = SyncLog()
    rendered = strip_inactive_conditional_blocks(
        "{{#if ORCH_MODE_STRICT}}kept{{/if}}", {"ORCH_MODE_STRICT": "true"}, log=log
    )
    assert rendered == "kept"
    assert log.warnings == []
